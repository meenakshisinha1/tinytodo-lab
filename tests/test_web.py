"""Tests for tinytodo.web (the JSON API) and the `serve` CLI command."""

import contextlib
import datetime
import io
import json
import os
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from tinytodo import cli, tasks, web

TODAY = datetime.date(2026, 12, 5)

# Talk to the local server directly, never through an HTTP proxy from the environment.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class EnvTestCase(unittest.TestCase):
    """Points TINYTODO_FILE at a temp file and fixes "today" to TODAY."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "tasks.json")
        self._old_env = os.environ.get("TINYTODO_FILE")
        os.environ["TINYTODO_FILE"] = self.path
        patcher = mock.patch.object(tasks, "_today", return_value=TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        if self._old_env is None:
            os.environ.pop("TINYTODO_FILE", None)
        else:
            os.environ["TINYTODO_FILE"] = self._old_env
        self._tmp.cleanup()


class WebApiTest(EnvTestCase):
    def setUp(self):
        super().setUp()
        self.server = web.make_server(0)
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

    def request(self, method, path, body=None, content_type="application/json"):
        """Send a request; return (status, parsed JSON body, Content-Type)."""
        url = "http://127.0.0.1:{}{}".format(self.port, path)
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        data = body.encode("utf-8") if isinstance(body, str) else body
        req = urllib.request.Request(url, data=data, method=method)
        if content_type is not None:
            req.add_header("Content-Type", content_type)
        try:
            with _OPENER.open(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read()), resp.headers["Content-Type"]
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read()), exc.headers["Content-Type"]

    # --- binding ---

    def test_binds_to_localhost_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertNotEqual(self.port, 0)

    # --- GET /api/tasks ---

    def test_get_empty_list(self):
        status, body, ctype = self.request("GET", "/api/tasks")
        self.assertEqual((status, body), (200, {"tasks": []}))
        self.assertTrue(ctype.startswith("application/json"))

    def test_get_lists_tasks_with_due_and_overdue(self):
        tasks.add_task("Late", due="2026-12-04")
        tasks.add_task("Today", due="2026-12-05")
        tasks.add_task("No date")
        tasks.add_task("Late but done", due="2026-12-01")
        tasks.mark_done(4)
        status, body, _ = self.request("GET", "/api/tasks")
        self.assertEqual(status, 200)
        self.assertEqual(
            body["tasks"],
            [
                {"id": 1, "title": "Late", "done": False, "due": "2026-12-04", "overdue": True},
                {"id": 2, "title": "Today", "done": False, "due": "2026-12-05", "overdue": False},
                {"id": 3, "title": "No date", "done": False, "due": None, "overdue": False},
                {"id": 4, "title": "Late but done", "done": True, "due": "2026-12-01", "overdue": False},
            ],
        )

    def test_get_handles_old_tasks_without_due_field(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"next_id": 2, "tasks": [{"id": 1, "title": "Old", "done": False}]}, f)
        status, body, _ = self.request("GET", "/api/tasks")
        self.assertEqual(status, 200)
        self.assertEqual(
            body["tasks"],
            [{"id": 1, "title": "Old", "done": False, "due": None, "overdue": False}],
        )

    def test_task_added_via_tasks_module_appears(self):
        status, body, _ = self.request("GET", "/api/tasks")
        self.assertEqual(body["tasks"], [])
        tasks.add_task("Added from CLI")
        status, body, _ = self.request("GET", "/api/tasks")
        self.assertEqual(status, 200)
        self.assertEqual([t["title"] for t in body["tasks"]], ["Added from CLI"])

    # --- POST /api/tasks ---

    def test_post_creates_task(self):
        status, body, _ = self.request("POST", "/api/tasks", {"title": "  Buy milk  "})
        self.assertEqual(status, 201)
        self.assertEqual(
            body, {"id": 1, "title": "Buy milk", "done": False, "due": None, "overdue": False}
        )
        self.assertEqual(tasks.list_tasks()[0]["title"], "Buy milk")

    def test_post_creates_task_with_due(self):
        status, body, _ = self.request(
            "POST", "/api/tasks", {"title": "Pay rent", "due": "2026-12-01"}
        )
        self.assertEqual(status, 201)
        self.assertEqual(body["due"], "2026-12-01")
        self.assertTrue(body["overdue"])
        self.assertEqual(tasks.list_tasks()[0]["due"], "2026-12-01")

    def test_post_accepts_content_type_with_charset(self):
        status, _, _ = self.request(
            "POST", "/api/tasks", {"title": "x"}, content_type="application/json; charset=utf-8"
        )
        self.assertEqual(status, 201)

    def test_post_null_due_means_no_due(self):
        status, body, _ = self.request("POST", "/api/tasks", {"title": "x", "due": None})
        self.assertEqual((status, body["due"]), (201, None))

    # --- POST /api/tasks/<id>/done ---

    def test_post_done_marks_task(self):
        tasks.add_task("Buy milk")
        status, body, _ = self.request("POST", "/api/tasks/1/done", "")
        self.assertEqual(status, 200)
        self.assertEqual(
            body, {"id": 1, "title": "Buy milk", "done": True, "due": None, "overdue": False}
        )
        self.assertTrue(tasks.list_tasks()[0]["done"])

    def test_done_clears_overdue(self):
        tasks.add_task("Late", due="2026-12-01")
        status, body, _ = self.request("POST", "/api/tasks/1/done", "{}")
        self.assertEqual(status, 200)
        self.assertFalse(body["overdue"])

    # --- DELETE /api/tasks/<id> ---

    def test_delete_removes_task(self):
        tasks.add_task("Buy milk")
        tasks.add_task("Call the dentist")
        status, body, _ = self.request("DELETE", "/api/tasks/2", content_type=None)
        self.assertEqual(status, 200)
        self.assertEqual(body["id"], 2)
        self.assertEqual(body["title"], "Call the dentist")
        self.assertEqual([t["id"] for t in tasks.list_tasks()], [1])

    # --- 400 ---

    def test_empty_title_is_400(self):
        status, body, _ = self.request("POST", "/api/tasks", {"title": "   "})
        self.assertEqual((status, body), (400, {"error": "task title cannot be empty"}))
        self.assertFalse(os.path.exists(self.path))

    def test_missing_title_is_400(self):
        status, body, _ = self.request("POST", "/api/tasks", {})
        self.assertEqual((status, body), (400, {"error": "task title cannot be empty"}))

    def test_non_string_title_is_400(self):
        status, body, _ = self.request("POST", "/api/tasks", {"title": 5})
        self.assertEqual(status, 400)
        self.assertIn("error", body)
        self.assertFalse(os.path.exists(self.path))

    def test_invalid_due_is_400(self):
        status, body, _ = self.request(
            "POST", "/api/tasks", {"title": "Pay rent", "due": "01/12/2026"}
        )
        self.assertEqual(
            (status, body),
            (400, {"error": "invalid due date '01/12/2026' (use YYYY-MM-DD)"}),
        )
        self.assertFalse(os.path.exists(self.path))

    def test_invalid_json_body_is_400(self):
        status, body, _ = self.request("POST", "/api/tasks", "{not json")
        self.assertEqual((status, body), (400, {"error": "request body is not valid JSON"}))

    def test_empty_body_is_400(self):
        status, body, _ = self.request("POST", "/api/tasks", b"")
        self.assertEqual(status, 400)

    def test_non_object_body_is_400(self):
        status, body, _ = self.request("POST", "/api/tasks", ["Buy milk"])
        self.assertEqual((status, body), (400, {"error": "request body must be a JSON object"}))

    # --- 404 ---

    def test_done_unknown_id_is_404(self):
        status, body, _ = self.request("POST", "/api/tasks/99/done", "")
        self.assertEqual((status, body), (404, {"error": "no task with id 99"}))

    def test_delete_unknown_id_is_404(self):
        status, body, _ = self.request("DELETE", "/api/tasks/99", content_type=None)
        self.assertEqual((status, body), (404, {"error": "no task with id 99"}))

    def test_unknown_paths_are_404(self):
        for method, path in [
            ("GET", "/nope"),
            ("GET", "/index.html"),
            ("GET", "/api/tasks/1"),
            ("POST", "/api/nope"),
            ("POST", "/api/tasks/abc/done"),
            ("DELETE", "/api/tasks"),
            ("DELETE", "/api/tasks/abc"),
        ]:
            with self.subTest(method=method, path=path):
                body = "{}" if method == "POST" else None
                status, payload, _ = self.request(method, path, body)
                self.assertEqual(status, 404)
                self.assertIn("error", payload)

    # --- the page (GET /) ---

    def get_raw(self, path):
        """GET a path; return (status, body text, Content-Type)."""
        url = "http://127.0.0.1:{}{}".format(self.port, path)
        try:
            with _OPENER.open(url, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8"), resp.headers["Content-Type"]
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.read().decode("utf-8"), exc.headers["Content-Type"]

    def test_get_root_serves_page_with_add_form(self):
        status, body, ctype = self.get_raw("/")
        self.assertEqual(status, 200)
        self.assertEqual(ctype, "text/html; charset=utf-8")
        self.assertIn("<form", body)
        self.assertIn('id="title"', body)
        self.assertIn('type="date"', body)
        self.assertIn("Show overdue only", body)

    def test_page_has_no_external_urls(self):
        _, body, _ = self.get_raw("/")
        self.assertNotIn("http://", body)
        self.assertNotIn("https://", body)

    def test_get_root_with_query_string_serves_page(self):
        status, _, ctype = self.get_raw("/?x=1")
        self.assertEqual(status, 200)
        self.assertEqual(ctype, "text/html; charset=utf-8")

    def test_get_unknown_path_is_404(self):
        status, body, _ = self.get_raw("/nope")
        self.assertEqual(status, 404)
        self.assertIn("error", json.loads(body))

    # --- 415 ---

    def test_post_without_json_content_type_is_415(self):
        for ctype in [None, "application/x-www-form-urlencoded", "text/plain"]:
            with self.subTest(content_type=ctype):
                status, body, _ = self.request(
                    "POST", "/api/tasks", "title=Buy+milk", content_type=ctype
                )
                self.assertEqual(status, 415)
                self.assertIn("error", body)
        self.assertFalse(os.path.exists(self.path))

    def test_post_done_without_json_content_type_is_415(self):
        tasks.add_task("Buy milk")
        status, _, _ = self.request("POST", "/api/tasks/1/done", "", content_type="text/plain")
        self.assertEqual(status, 415)
        self.assertFalse(tasks.list_tasks()[0]["done"])

    # --- 500 ---

    def test_corrupt_data_file_is_500(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{ this is not json")
        for method, path, body in [
            ("GET", "/api/tasks", None),
            ("POST", "/api/tasks", {"title": "x"}),
            ("POST", "/api/tasks/1/done", ""),
            ("DELETE", "/api/tasks/1", None),
        ]:
            with self.subTest(method=method, path=path):
                status, payload, _ = self.request(method, path, body)
                self.assertEqual(status, 500)
                self.assertIn("not valid JSON", payload["error"])
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{ this is not json")


class ServeCommandTest(EnvTestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def _free_port(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def test_serve_prints_banner_and_stops_on_ctrl_c(self):
        port = self._free_port()
        closed = []
        real_close = web.ThreadingHTTPServer.server_close

        def record_close(server):
            closed.append(server.server_address)
            real_close(server)

        with mock.patch.object(
            web.ThreadingHTTPServer, "serve_forever", side_effect=KeyboardInterrupt
        ), mock.patch.object(web.ThreadingHTTPServer, "server_close", record_close):
            code, out, err = self.run_cli("serve", "--port", str(port))
        self.assertEqual(code, 0)
        self.assertEqual(
            out,
            "Serving tinytodo at http://127.0.0.1:{}/ (press Ctrl+C to stop)\n"
            "Stopped.\n".format(port),
        )
        self.assertEqual(err, "")
        self.assertEqual(len(closed), 1)

    def test_serve_default_port(self):
        server = mock.Mock(server_address=("127.0.0.1", 8765))
        server.serve_forever.side_effect = KeyboardInterrupt
        with mock.patch.object(web, "make_server", return_value=server) as make:
            code, out, _ = self.run_cli("serve")
        make.assert_called_once_with(8765)
        self.assertEqual(code, 0)
        self.assertIn("http://127.0.0.1:8765/", out)
        server.server_close.assert_called_once_with()

    def test_serve_port_in_use(self):
        with socket.socket() as holder:
            holder.bind(("127.0.0.1", 0))
            holder.listen(1)
            port = holder.getsockname()[1]
            code, out, err = self.run_cli("serve", "--port", str(port))
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertEqual(err, "Error: port {} is already in use\n".format(port))


if __name__ == "__main__":
    unittest.main()
