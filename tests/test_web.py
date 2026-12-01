"""Tests for tinytodo.web (JSON API) and the `serve` command."""

import contextlib
import errno
import io
import json
import os
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from tinytodo import cli, tasks, web

PAST = "2000-01-01"
FUTURE = "2999-12-31"


class TempDataFileMixin:
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "tasks.json")
        self._old_env = os.environ.get("TINYTODO_FILE")
        self._old_cwd = os.getcwd()
        os.environ["TINYTODO_FILE"] = self.path
        os.chdir(self._tmp.name)

    def tearDown(self):
        os.chdir(self._old_cwd)
        if self._old_env is None:
            os.environ.pop("TINYTODO_FILE", None)
        else:
            os.environ["TINYTODO_FILE"] = self._old_env
        self._tmp.cleanup()


class WebApiTestCase(TempDataFileMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.server = web.make_server(port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        super().tearDown()

    def request(self, method, path, body=None, content_type="application/json", raw=None):
        """Send a request; return (status, parsed JSON body, headers)."""
        data = raw
        if body is not None:
            data = json.dumps(body).encode("utf-8")
        if data is None and method == "POST":
            data = b""
        req = urllib.request.Request(
            "http://127.0.0.1:{}{}".format(self.port, path), data=data, method=method
        )
        if content_type is not None:
            req.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8")), resp.headers
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read().decode("utf-8")), exc.headers

    # --- server setup ---

    def test_make_server_type_and_host(self):
        self.assertIsInstance(self.server, ThreadingHTTPServer)
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertNotEqual(self.port, 0)

    def test_responses_are_json(self):
        _, _, headers = self.request("GET", "/api/tasks")
        self.assertEqual(headers["Content-Type"], "application/json")
        _, _, headers = self.request("GET", "/nope")
        self.assertEqual(headers["Content-Type"], "application/json")

    # --- GET /api/tasks ---

    def test_get_empty(self):
        self.assertEqual(self.request("GET", "/api/tasks")[:2], (200, {"tasks": []}))

    def test_get_lists_tasks_with_due_and_overdue(self):
        tasks.add_task("Late", due=PAST)
        tasks.add_task("Later", due=FUTURE)
        tasks.add_task("No date")
        tasks.add_task("Late but done", due=PAST)
        tasks.mark_done(4)
        status, body, _ = self.request("GET", "/api/tasks")
        self.assertEqual(status, 200)
        self.assertEqual(
            body["tasks"],
            [
                {"id": 1, "title": "Late", "done": False, "due": PAST, "overdue": True},
                {"id": 2, "title": "Later", "done": False, "due": FUTURE, "overdue": False},
                {"id": 3, "title": "No date", "done": False, "due": None, "overdue": False},
                {"id": 4, "title": "Late but done", "done": True, "due": PAST, "overdue": False},
            ],
        )

    def test_task_added_via_tasks_module_appears(self):
        self.assertEqual(self.request("GET", "/api/tasks")[1], {"tasks": []})
        tasks.add_task("Buy milk")
        _, body, _ = self.request("GET", "/api/tasks")
        self.assertEqual([t["title"] for t in body["tasks"]], ["Buy milk"])

    def test_old_file_without_due_field(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(
                {"next_id": 2, "tasks": [{"id": 1, "title": "Old", "done": False}]}, f
            )
        _, body, _ = self.request("GET", "/api/tasks")
        self.assertEqual(
            body["tasks"],
            [{"id": 1, "title": "Old", "done": False, "due": None, "overdue": False}],
        )

    def test_get_with_query_string_and_trailing_slash(self):
        tasks.add_task("x")
        self.assertEqual(self.request("GET", "/api/tasks/?a=1")[0], 200)

    # --- POST /api/tasks ---

    def test_post_creates_task(self):
        status, body, _ = self.request("POST", "/api/tasks", {"title": "  Buy milk  "})
        self.assertEqual(status, 201)
        self.assertEqual(body, {"id": 1, "title": "Buy milk", "done": False, "due": None})
        self.assertEqual(tasks.list_tasks()[0]["title"], "Buy milk")

    def test_post_creates_task_with_due(self):
        status, body, _ = self.request(
            "POST", "/api/tasks", {"title": "Pay rent", "due": "2026-12-01"}
        )
        self.assertEqual(status, 201)
        self.assertEqual(body["due"], "2026-12-01")
        self.assertEqual(tasks.list_tasks()[0]["due"], "2026-12-01")

    def test_post_accepts_charset_in_content_type(self):
        status, _, _ = self.request(
            "POST", "/api/tasks", {"title": "x"},
            content_type="application/json; charset=utf-8",
        )
        self.assertEqual(status, 201)

    def test_post_empty_title_is_400(self):
        for body in ({"title": "   "}, {"title": ""}, {}):
            status, resp, _ = self.request("POST", "/api/tasks", body)
            self.assertEqual(status, 400)
            self.assertEqual(resp, {"error": "task title cannot be empty"})
        self.assertEqual(tasks.list_tasks(), [])

    def test_post_non_string_title_is_400(self):
        status, resp, _ = self.request("POST", "/api/tasks", {"title": 5})
        self.assertEqual(status, 400)
        self.assertIn("error", resp)
        self.assertEqual(tasks.list_tasks(), [])

    def test_post_invalid_due_is_400(self):
        status, resp, _ = self.request(
            "POST", "/api/tasks", {"title": "Pay rent", "due": "01/12/2026"}
        )
        self.assertEqual(status, 400)
        self.assertEqual(resp, {"error": "invalid due date '01/12/2026' (use YYYY-MM-DD)"})
        self.assertEqual(tasks.list_tasks(), [])

    def test_post_invalid_json_is_400(self):
        status, resp, _ = self.request("POST", "/api/tasks", raw=b"{not json")
        self.assertEqual(status, 400)
        self.assertEqual(resp, {"error": "request body is not valid JSON"})

    def test_post_empty_body_is_400(self):
        self.assertEqual(self.request("POST", "/api/tasks", raw=b"")[0], 400)

    def test_post_non_object_json_is_400(self):
        status, resp, _ = self.request("POST", "/api/tasks", ["Buy milk"])
        self.assertEqual(status, 400)
        self.assertIn("error", resp)

    def test_post_without_json_content_type_is_415(self):
        for ctype in (None, "application/x-www-form-urlencoded", "text/plain"):
            status, resp, _ = self.request(
                "POST", "/api/tasks", raw=b"title=x", content_type=ctype
            )
            self.assertEqual(status, 415, ctype)
            self.assertIn("error", resp)
        self.assertEqual(tasks.list_tasks(), [])

    # --- POST /api/tasks/<id>/done ---

    def test_done_marks_task(self):
        tasks.add_task("Buy milk", due=PAST)
        status, body, _ = self.request("POST", "/api/tasks/1/done")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"id": 1, "title": "Buy milk", "done": True, "due": PAST})
        self.assertTrue(tasks.list_tasks()[0]["done"])
        _, listing, _ = self.request("GET", "/api/tasks")
        self.assertFalse(listing["tasks"][0]["overdue"])

    def test_done_twice_is_fine(self):
        tasks.add_task("x")
        self.request("POST", "/api/tasks/1/done")
        self.assertEqual(self.request("POST", "/api/tasks/1/done")[0], 200)

    def test_done_unknown_id_is_404(self):
        status, resp, _ = self.request("POST", "/api/tasks/99/done")
        self.assertEqual((status, resp), (404, {"error": "no task with id 99"}))

    def test_done_without_json_content_type_is_415(self):
        tasks.add_task("x")
        status, _, _ = self.request("POST", "/api/tasks/1/done", content_type="text/plain")
        self.assertEqual(status, 415)
        self.assertFalse(tasks.list_tasks()[0]["done"])

    # --- DELETE /api/tasks/<id> ---

    def test_delete_removes_task(self):
        tasks.add_task("Buy milk")
        tasks.add_task("Call the dentist")
        status, body, _ = self.request("DELETE", "/api/tasks/2")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"id": 2, "title": "Call the dentist", "done": False, "due": None})
        self.assertEqual([t["id"] for t in tasks.list_tasks()], [1])

    def test_delete_unknown_id_is_404(self):
        status, resp, _ = self.request("DELETE", "/api/tasks/99")
        self.assertEqual((status, resp), (404, {"error": "no task with id 99"}))

    # --- unknown paths ---

    def test_unknown_paths_are_404(self):
        cases = [
            ("GET", "/"),
            ("GET", "/api/nope"),
            ("GET", "/api/tasks/1"),
            ("POST", "/api/tasks/abc/done"),
            ("POST", "/api/tasks/1"),
            ("DELETE", "/api/tasks"),
            ("DELETE", "/api/tasks/abc"),
        ]
        for method, path in cases:
            status, resp, _ = self.request(method, path)
            self.assertEqual(status, 404, (method, path))
            self.assertIn("error", resp)

    # --- storage errors ---

    def test_corrupt_file_is_500(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{not json")
        for method, path, body in (
            ("GET", "/api/tasks", None),
            ("POST", "/api/tasks", {"title": "x"}),
            ("POST", "/api/tasks/1/done", None),
            ("DELETE", "/api/tasks/1", None),
        ):
            status, resp, _ = self.request(method, path, body)
            self.assertEqual(status, 500, (method, path))
            self.assertIn("not valid JSON", resp["error"])

    # --- reads fresh each request ---

    def test_reads_file_fresh_each_request(self):
        self.request("POST", "/api/tasks", {"title": "From web"})
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["add", "From CLI"])
            cli.main(["done", "1"])
        _, body, _ = self.request("GET", "/api/tasks")
        self.assertEqual(
            [(t["title"], t["done"]) for t in body["tasks"]],
            [("From web", True), ("From CLI", False)],
        )


class ServeCommandTestCase(TempDataFileMixin, unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_serve_prints_banner_then_stopped_on_ctrl_c(self):
        with mock.patch.object(
            web._Server, "serve_forever", side_effect=KeyboardInterrupt
        ), mock.patch.object(
            web._Server, "server_close", autospec=True,
            side_effect=ThreadingHTTPServer.server_close,
        ) as close:
            code, out, err = self.run_cli("serve", "--port", "0")
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        lines = out.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertRegex(
            lines[0],
            r"^Serving tinytodo at http://127\.0\.0\.1:\d+/ \(press Ctrl\+C to stop\)$",
        )
        self.assertNotIn(":0/", lines[0])
        self.assertEqual(lines[1], "Stopped.")
        close.assert_called_once()

    def test_serve_default_port_is_8765(self):
        with mock.patch.object(web, "make_server") as make:
            make.return_value.server_address = ("127.0.0.1", 8765)
            make.return_value.serve_forever.side_effect = KeyboardInterrupt
            code, out, _ = self.run_cli("serve")
        make.assert_called_once_with(8765)
        self.assertEqual(code, 0)
        self.assertEqual(
            out,
            "Serving tinytodo at http://127.0.0.1:8765/ (press Ctrl+C to stop)\nStopped.\n",
        )

    def test_serve_port_in_use(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
            busy.bind(("127.0.0.1", 0))
            busy.listen(1)
            port = busy.getsockname()[1]
            code, out, err = self.run_cli("serve", "--port", str(port))
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertEqual(err, "Error: port {} is already in use\n".format(port))

    def test_serve_port_in_use_via_errno(self):
        error = OSError(errno.EADDRINUSE, "Address already in use")
        with mock.patch.object(web, "make_server", side_effect=error):
            code, out, err = self.run_cli("serve", "--port", "9999")
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err, "Error: port 9999 is already in use\n")


if __name__ == "__main__":
    unittest.main()
