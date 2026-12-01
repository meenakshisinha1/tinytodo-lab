"""Tests for tinytodo.web (the JSON API)."""

import datetime
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from tinytodo import tasks, web


class WebTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "tasks.json")
        self._old_env = os.environ.get("TINYTODO_FILE")
        os.environ["TINYTODO_FILE"] = self.path
        self.server = web.make_server(0)
        self.base = "http://127.0.0.1:{}".format(self.server.server_address[1])
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        if self._old_env is None:
            os.environ.pop("TINYTODO_FILE", None)
        else:
            os.environ["TINYTODO_FILE"] = self._old_env
        self._tmp.cleanup()

    def request(self, method, path, body=None, content_type="application/json", raw=None):
        """Send a request; return (status, content_type, parsed JSON body)."""
        data = raw
        if body is not None:
            data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if content_type is not None and method == "POST":
            req.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.headers.get("Content-Type"), json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.headers.get("Content-Type"), json.loads(exc.read())

    def assertError(self, result, status, message):
        self.assertEqual(result, (status, "application/json", {"error": message}))

    # --- server ---

    def test_binds_localhost_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertNotEqual(self.server.server_address[1], 0)

    # --- GET /api/tasks ---

    def test_get_empty(self):
        self.assertEqual(self.request("GET", "/api/tasks"), (200, "application/json", {"tasks": []}))

    def test_get_lists_tasks_in_id_order_with_fields(self):
        tasks.add_task("Buy milk")
        tasks.add_task("Pay rent", due="2026-12-01")
        tasks.mark_done(1)
        with mock.patch.object(tasks, "_today", return_value=datetime.date(2026, 12, 5)):
            status, ctype, body = self.request("GET", "/api/tasks")
        self.assertEqual((status, ctype), (200, "application/json"))
        self.assertEqual(
            body,
            {
                "tasks": [
                    {"id": 1, "title": "Buy milk", "done": True, "due": None, "overdue": False},
                    {"id": 2, "title": "Pay rent", "done": False, "due": "2026-12-01", "overdue": True},
                ]
            },
        )

    def test_get_overdue_flag_rules(self):
        today = datetime.date(2026, 12, 5)
        tasks.add_task("yesterday", due=today - datetime.timedelta(days=1))
        tasks.add_task("today", due=today)
        tasks.add_task("done late", due=today - datetime.timedelta(days=1))
        tasks.mark_done(3)
        tasks.add_task("no due")
        with mock.patch.object(tasks, "_today", return_value=today):
            _, _, body = self.request("GET", "/api/tasks")
        self.assertEqual([t["overdue"] for t in body["tasks"]], [True, False, False, False])

    def test_task_added_via_tasks_module_appears(self):
        self.assertEqual(self.request("GET", "/api/tasks")[2], {"tasks": []})
        tasks.add_task("From the CLI side")
        _, _, body = self.request("GET", "/api/tasks")
        self.assertEqual([t["title"] for t in body["tasks"]], ["From the CLI side"])

    def test_old_file_without_due_fields(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"next_id": 2, "tasks": [{"id": 1, "title": "old", "done": False}]}, f)
        _, _, body = self.request("GET", "/api/tasks")
        self.assertEqual(
            body["tasks"], [{"id": 1, "title": "old", "done": False, "due": None, "overdue": False}]
        )

    # --- POST /api/tasks ---

    def test_post_creates_task(self):
        result = self.request("POST", "/api/tasks", {"title": "  Test  "})
        self.assertEqual(
            result,
            (201, "application/json",
             {"id": 1, "title": "Test", "done": False, "due": None, "overdue": False}),
        )
        self.assertEqual(tasks.list_tasks(), [{"id": 1, "title": "Test", "done": False, "due": None}])

    def test_post_with_due(self):
        with mock.patch.object(tasks, "_today", return_value=datetime.date(2026, 12, 5)):
            status, _, body = self.request(
                "POST", "/api/tasks", {"title": "Pay rent", "due": "2026-12-01"}
            )
        self.assertEqual(status, 201)
        self.assertEqual(body["due"], "2026-12-01")
        self.assertTrue(body["overdue"])

    def test_post_allows_charset_parameter(self):
        status, _, _ = self.request(
            "POST", "/api/tasks", {"title": "x"}, content_type="application/json; charset=utf-8"
        )
        self.assertEqual(status, 201)

    def test_post_empty_title_400(self):
        self.assertError(
            self.request("POST", "/api/tasks", {"title": "   "}), 400, "task title cannot be empty"
        )
        self.assertError(self.request("POST", "/api/tasks", {}), 400, "task title cannot be empty")
        self.assertEqual(tasks.list_tasks(), [])

    def test_post_invalid_due_400(self):
        self.assertError(
            self.request("POST", "/api/tasks", {"title": "x", "due": "01/12/2026"}),
            400,
            "invalid due date '01/12/2026' (use YYYY-MM-DD)",
        )
        self.assertEqual(tasks.list_tasks(), [])

    def test_post_invalid_json_400(self):
        self.assertError(
            self.request("POST", "/api/tasks", raw=b"{not json"), 400, "request body is not valid JSON"
        )

    def test_post_json_not_object_400(self):
        self.assertError(
            self.request("POST", "/api/tasks", ["x"]), 400, "request body must be a JSON object"
        )

    def test_post_without_json_content_type_415(self):
        result = self.request(
            "POST", "/api/tasks", raw=b"title=x", content_type="application/x-www-form-urlencoded"
        )
        self.assertError(result, 415, "Content-Type must be application/json")
        self.assertEqual(tasks.list_tasks(), [])

    def test_post_default_urllib_content_type_415(self):
        # urllib sends application/x-www-form-urlencoded when no type is given.
        result = self.request("POST", "/api/tasks", raw=b'{"title": "x"}', content_type=None)
        self.assertEqual(result[0], 415)

    # --- POST /api/tasks/<id>/done ---

    def test_done(self):
        tasks.add_task("Buy milk")
        result = self.request("POST", "/api/tasks/1/done", {})
        self.assertEqual(
            result,
            (200, "application/json",
             {"id": 1, "title": "Buy milk", "done": True, "due": None, "overdue": False}),
        )
        self.assertTrue(tasks.list_tasks()[0]["done"])

    def test_done_unknown_id_404(self):
        self.assertError(self.request("POST", "/api/tasks/99/done", {}), 404, "no task with id 99")

    def test_done_requires_json_content_type_415(self):
        tasks.add_task("Buy milk")
        result = self.request("POST", "/api/tasks/1/done", raw=b"", content_type="text/plain")
        self.assertEqual(result[0], 415)
        self.assertFalse(tasks.list_tasks()[0]["done"])

    # --- DELETE /api/tasks/<id> ---

    def test_delete(self):
        tasks.add_task("Buy milk")
        tasks.add_task("Call the dentist")
        result = self.request("DELETE", "/api/tasks/2")
        self.assertEqual(
            result,
            (200, "application/json",
             {"id": 2, "title": "Call the dentist", "done": False, "due": None, "overdue": False}),
        )
        self.assertEqual([t["id"] for t in tasks.list_tasks()], [1])

    def test_delete_unknown_id_404(self):
        self.assertError(self.request("DELETE", "/api/tasks/7"), 404, "no task with id 7")

    # --- unknown paths ---

    def test_unknown_path_404(self):
        self.assertError(self.request("GET", "/api/nope"), 404, "not found: GET /api/nope")
        self.assertEqual(self.request("POST", "/api/tasks/abc/done", {})[0], 404)
        self.assertEqual(self.request("DELETE", "/api/tasks")[0], 404)

    # --- storage errors ---

    def test_corrupt_file_500(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{oops")
        status, ctype, body = self.request("GET", "/api/tasks")
        self.assertEqual((status, ctype), (500, "application/json"))
        self.assertIn("not valid JSON", body["error"])
        self.assertEqual(self.request("POST", "/api/tasks", {"title": "x"})[0], 500)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{oops")


if __name__ == "__main__":
    unittest.main()
