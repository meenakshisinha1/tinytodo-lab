"""Local web server exposing the task operations as a small JSON API.

All task logic lives in tinytodo.tasks; this module only translates HTTP
requests into calls to it and results into JSON responses.
"""

import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tinytodo import storage, tasks

HOST = "127.0.0.1"
DEFAULT_PORT = 8765

_PAGE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "index.html")
_TASKS_PATH = "/api/tasks"
_TASK_RE = re.compile(r"/api/tasks/(\d+)")
_TASK_DONE_RE = re.compile(r"/api/tasks/(\d+)/done")


class ApiError(Exception):
    """An error that becomes a JSON {"error": message} response."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _not_found():
    return ApiError(404, "not found")


def _overdue_ids():
    return {task["id"] for task in tasks.overdue_tasks()}


def _to_json(task, overdue_ids):
    """Return the API shape of a task: id, title, done, due, overdue."""
    return {
        "id": task["id"],
        "title": task["title"],
        "done": bool(task.get("done")),
        "due": task.get("due") or None,
        "overdue": task["id"] in overdue_ids,
    }


class TinytodoHandler(BaseHTTPRequestHandler):
    """Request handler for the tinytodo JSON API."""

    # --- plumbing ---

    def log_message(self, format, *args):  # noqa: A002 (matches base signature)
        """Stay quiet: no per-request lines on stderr."""

    def _path(self):
        return self.path.split("?", 1)[0].split("#", 1)[0]

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_page(self):
        with open(_PAGE_FILE, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        """Read the raw request body (empty bytes if there is none)."""
        length = self.headers.get("Content-Length")
        if not length:
            return b""
        try:
            length = int(length)
        except ValueError:
            raise ApiError(400, "invalid Content-Length header")
        if length < 0:
            raise ApiError(400, "invalid Content-Length header")
        return self.rfile.read(length)

    def _require_json_content_type(self):
        content_type = self.headers.get("Content-Type", "")
        media_type = content_type.split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            raise ApiError(415, "Content-Type must be application/json")

    def _json_body(self):
        raw = self._read_body()
        try:
            body = json.loads(raw)
        except ValueError:
            raise ApiError(400, "request body is not valid JSON")
        if not isinstance(body, dict):
            raise ApiError(400, "request body must be a JSON object")
        return body

    def _handle(self, route):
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

    # --- HTTP methods ---

    def do_GET(self):
        if self._path() == "/":
            self._send_page()
            return
        self._handle(self._route_get)

    def do_POST(self):
        self._handle(self._route_post)

    def do_DELETE(self):
        self._handle(self._route_delete)

    # --- routes ---

    def _route_get(self):
        if self._path() == _TASKS_PATH:
            overdue_ids = _overdue_ids()
            items = [_to_json(task, overdue_ids) for task in tasks.list_tasks()]
            return 200, {"tasks": items}
        raise _not_found()

    def _route_post(self):
        path = self._path()
        done_match = _TASK_DONE_RE.fullmatch(path)
        if path != _TASKS_PATH and not done_match:
            raise _not_found()
        self._require_json_content_type()
        if done_match:
            self._read_body()  # drain any body; it is not used
            task = tasks.mark_done(int(done_match.group(1)))
            return 200, _to_json(task, _overdue_ids())
        body = self._json_body()
        title = body.get("title")
        if title is not None and not isinstance(title, str):
            raise ApiError(400, "task title must be a string")
        task = tasks.add_task(title, due=body.get("due"))
        return 201, _to_json(task, _overdue_ids())

    def _route_delete(self):
        match = _TASK_RE.fullmatch(self._path())
        if not match:
            raise _not_found()
        task = tasks.delete_task(int(match.group(1)))
        return 200, _to_json(task, set())


def make_server(port=DEFAULT_PORT):
    """Return a ThreadingHTTPServer for the API, bound to 127.0.0.1:port.

    Port 0 picks a free port (see server.server_address[1]).
    Raises OSError if the port cannot be bound (e.g. already in use).
    """
    server = ThreadingHTTPServer((HOST, port), TinytodoHandler)
    server.daemon_threads = True
    return server
