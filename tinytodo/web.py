"""Local web server exposing the task operations as a small JSON API.

All task logic lives in tinytodo.tasks; this module only translates HTTP
requests into calls to it. Every request re-reads the data file.
"""

import http.server
import json
import re

from tinytodo import storage, tasks

HOST = "127.0.0.1"
DEFAULT_PORT = 8765

_TASK_DONE = re.compile(r"/api/tasks/(\d+)/done")
_TASK = re.compile(r"/api/tasks/(\d+)")


class ApiError(Exception):
    """An error that becomes a JSON {"error": ...} response with a status code."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _task_json(task, overdue):
    return {
        "id": task["id"],
        "title": task["title"],
        "done": bool(task.get("done")),
        "due": task.get("due") or None,
        "overdue": bool(overdue),
    }


def _single(task):
    return _task_json(task, tasks.is_overdue(task))


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "tinytodo"

    def log_message(self, format, *args):  # noqa: A002 - signature from base class
        """Keep the terminal (and test output) quiet: no per-request logging."""

    # --- helpers ---

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _path(self):
        return self.path.split("?", 1)[0]

    def _require_json(self):
        ctype = self.headers.get("Content-Type", "")
        if ctype.split(";", 1)[0].strip().lower() != "application/json":
            raise ApiError(415, "Content-Type must be application/json")

    def _read_json_object(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length > 0 else b""
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ApiError(400, "request body is not valid JSON")
        if not isinstance(body, dict):
            raise ApiError(400, "request body must be a JSON object")
        return body

    def _dispatch(self, route):
        try:
            status, payload = route()
        except ApiError as exc:
            status, payload = exc.status, {"error": exc.message}
        except tasks.TaskNotFound as exc:
            status, payload = 404, {"error": str(exc)}
        except ValueError as exc:
            status, payload = 400, {"error": str(exc)}
        except storage.StorageError as exc:
            status, payload = 500, {"error": str(exc)}
        self._send_json(status, payload)

    def _not_found(self):
        raise ApiError(404, "not found: {} {}".format(self.command, self._path()))

    # --- routes ---

    def _get(self):
        if self._path() == "/api/tasks":
            overdue_ids = {t["id"] for t in tasks.overdue_tasks()}
            items = [_task_json(t, t["id"] in overdue_ids) for t in tasks.list_tasks()]
            return 200, {"tasks": items}
        self._not_found()

    def _post(self):
        path = self._path()
        if path == "/api/tasks":
            self._require_json()
            body = self._read_json_object()
            title = body.get("title")
            if title is not None and not isinstance(title, str):
                raise ApiError(400, "title must be a string")
            task = tasks.add_task(title, due=body.get("due"))
            return 201, _single(task)
        match = _TASK_DONE.fullmatch(path)
        if match:
            self._require_json()
            return 200, _single(tasks.mark_done(int(match.group(1))))
        self._not_found()

    def _delete(self):
        match = _TASK.fullmatch(self._path())
        if match:
            return 200, _single(tasks.delete_task(int(match.group(1))))
        self._not_found()

    def do_GET(self):
        self._dispatch(self._get)

    def do_POST(self):
        self._dispatch(self._post)

    def do_DELETE(self):
        self._dispatch(self._delete)


def make_server(port=DEFAULT_PORT):
    """Return a ThreadingHTTPServer bound to 127.0.0.1:port (0 picks a free port)."""
    return http.server.ThreadingHTTPServer((HOST, port), Handler)
