"""Local web server exposing tinytodo's task operations as a small JSON API.

All task logic lives in tinytodo.tasks; this module only translates HTTP
requests into calls to it. The server listens on 127.0.0.1 only.
"""

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tinytodo import storage, tasks

HOST = "127.0.0.1"
DEFAULT_PORT = 8765

_TASK_DONE = re.compile(r"/api/tasks/(\d+)/done")
_TASK_ITEM = re.compile(r"/api/tasks/(\d+)")


class ApiError(Exception):
    """An error to send back as {"error": message} with the given status."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _public(task, overdue_ids=None):
    """Return the task as sent over the API (due always present)."""
    result = {
        "id": task["id"],
        "title": task["title"],
        "done": bool(task.get("done")),
        "due": task.get("due") or None,
    }
    if overdue_ids is not None:
        result["overdue"] = task["id"] in overdue_ids
    return result


class Handler(BaseHTTPRequestHandler):
    """Routes /api/... requests to tinytodo.tasks."""

    server_version = "tinytodo"

    def log_message(self, format, *args):  # noqa: A002 - signature from base class
        """Stay quiet: don't log every request to stderr."""

    # --- helpers ---

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _path(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if len(path) > 1:
            path = path.rstrip("/")
        return path

    def _require_json(self):
        content_type = self.headers.get("Content-Type", "")
        if content_type.split(";", 1)[0].strip().lower() != "application/json":
            raise ApiError(415, "Content-Type must be application/json")

    def _read_body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        return self.rfile.read(length) if length > 0 else b""

    def _json_object(self):
        raw = self._read_body()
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
        except storage.StorageError as exc:
            status, payload = 500, {"error": str(exc)}
        self._send_json(status, payload)

    # --- routes ---

    def _not_found(self):
        raise ApiError(404, "not found")

    def _get(self):
        if self._path() == "/api/tasks":
            overdue_ids = {t["id"] for t in tasks.overdue_tasks()}
            items = [_public(t, overdue_ids) for t in tasks.list_tasks()]
            return 200, {"tasks": items}
        self._not_found()

    def _post(self):
        path = self._path()
        if path == "/api/tasks":
            self._require_json()
            body = self._json_object()
            title = body.get("title")
            if title is not None and not isinstance(title, str):
                raise ApiError(400, "task title must be a string")
            try:
                task = tasks.add_task(title or "", due=body.get("due"))
            except ValueError as exc:
                raise ApiError(400, str(exc))
            return 201, _public(task)
        match = _TASK_DONE.fullmatch(path)
        if match:
            self._require_json()
            self._read_body()  # body is not needed; drain it
            return 200, _public(tasks.mark_done(int(match.group(1))))
        self._not_found()

    def _delete(self):
        match = _TASK_ITEM.fullmatch(self._path())
        if match:
            return 200, _public(tasks.delete_task(int(match.group(1))))
        self._not_found()

    def do_GET(self):
        self._dispatch(self._get)

    def do_POST(self):
        self._dispatch(self._post)

    def do_DELETE(self):
        self._dispatch(self._delete)


class _Server(ThreadingHTTPServer):
    daemon_threads = True


def make_server(port=DEFAULT_PORT):
    """Return a ThreadingHTTPServer bound to 127.0.0.1:port (0 picks a free port)."""
    return _Server((HOST, port), Handler)
