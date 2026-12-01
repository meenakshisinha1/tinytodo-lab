"""Tests for tinytodo.cli."""

import contextlib
import datetime
import io
import json
import http.server
import os
import re
import socket
import tempfile
import unittest
from unittest import mock

from tinytodo import cli, tasks


class CliTestCase(unittest.TestCase):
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

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def run_usage_error(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                cli.main(list(argv))
        return cm.exception.code, err.getvalue()

    # --- add ---

    def test_add_prints_added_line(self):
        self.assertEqual(self.run_cli("add", "Buy milk"), (0, "Added 1: Buy milk\n", ""))

    def test_add_joins_unquoted_words(self):
        code, out, _ = self.run_cli("add", "Call", "the", "dentist")
        self.assertEqual((code, out), (0, "Added 1: Call the dentist\n"))

    def test_add_saves_to_temp_file(self):
        self.run_cli("add", "Buy milk")
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(
            data["tasks"], [{"id": 1, "title": "Buy milk", "done": False, "due": None}]
        )

    def test_add_empty_title_is_error(self):
        code, out, err = self.run_cli("add", "   ")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("Error: "))
        self.assertFalse(os.path.exists(self.path))

    # --- list ---

    def test_list_empty(self):
        self.assertEqual(self.run_cli("list"), (0, "No tasks yet.\n", ""))

    def test_list_formats_tasks(self):
        self.run_cli("add", "Buy milk")
        self.run_cli("add", "Call the dentist")
        self.run_cli("done", "1")
        code, out, err = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertEqual(out, "[x] 1  Buy milk\n[ ] 2  Call the dentist\n")
        self.assertEqual(err, "")

    # --- done ---

    def test_done(self):
        self.run_cli("add", "Buy milk")
        self.assertEqual(self.run_cli("done", "1"), (0, "Done 1: Buy milk\n", ""))

    def test_done_unknown_id(self):
        self.assertEqual(
            self.run_cli("done", "99"), (1, "", "Error: no task with id 99\n")
        )

    # --- delete ---

    def test_delete(self):
        self.run_cli("add", "Buy milk")
        self.run_cli("add", "Call the dentist")
        self.assertEqual(
            self.run_cli("delete", "2"), (0, "Deleted 2: Call the dentist\n", "")
        )
        self.assertEqual(self.run_cli("list")[1], "[ ] 1  Buy milk\n")

    def test_delete_unknown_id(self):
        self.assertEqual(
            self.run_cli("delete", "99"), (1, "", "Error: no task with id 99\n")
        )

    # --- corrupt file ---

    def test_corrupt_file_is_error(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{not json")
        for argv in (["list"], ["add", "x"], ["done", "1"], ["delete", "1"]):
            code, out, err = self.run_cli(*argv)
            self.assertEqual(code, 1, argv)
            self.assertEqual(out, "", argv)
            self.assertTrue(err.startswith("Error: "), argv)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{not json")

    # --- usage errors (argparse exits 2) ---

    def test_no_command_is_usage_error(self):
        code, err = self.run_usage_error()
        self.assertEqual(code, 2)
        self.assertIn("usage:", err)

    def test_unknown_command_is_usage_error(self):
        self.assertEqual(self.run_usage_error("frobnicate")[0], 2)

    def test_add_without_title_is_usage_error(self):
        self.assertEqual(self.run_usage_error("add")[0], 2)

    def test_non_integer_id_is_usage_error(self):
        self.assertEqual(self.run_usage_error("done", "abc")[0], 2)
        self.assertEqual(self.run_usage_error("delete", "abc")[0], 2)

    # --- full example session from the Product vision ---

    def test_example_session(self):
        steps = [
            (["add", "Buy milk"], 0, "Added 1: Buy milk\n", ""),
            (["add", "Call the dentist"], 0, "Added 2: Call the dentist\n", ""),
            (["list"], 0, "[ ] 1  Buy milk\n[ ] 2  Call the dentist\n", ""),
            (["done", "1"], 0, "Done 1: Buy milk\n", ""),
            (["list"], 0, "[x] 1  Buy milk\n[ ] 2  Call the dentist\n", ""),
            (["delete", "2"], 0, "Deleted 2: Call the dentist\n", ""),
            (["done", "99"], 1, "", "Error: no task with id 99\n"),
        ]
        for argv, code, out, err in steps:
            self.assertEqual(self.run_cli(*argv), (code, out, err), argv)


    # --- due dates (Chunk 4) ---

    def test_add_with_due_after_title(self):
        self.assertEqual(
            self.run_cli("add", "Pay rent", "--due", "2026-12-01"),
            (0, "Added 1: Pay rent (due 2026-12-01)\n", ""),
        )
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["tasks"][0]["due"], "2026-12-01")

    def test_add_with_due_before_title_words(self):
        self.assertEqual(
            self.run_cli("add", "--due", "2026-12-01", "Pay", "rent"),
            (0, "Added 1: Pay rent (due 2026-12-01)\n", ""),
        )

    def test_add_with_due_equals_form(self):
        code, out, _ = self.run_cli("add", "Pay", "rent", "--due=2026-12-01")
        self.assertEqual((code, out), (0, "Added 1: Pay rent (due 2026-12-01)\n"))

    def test_add_without_due_unchanged(self):
        self.assertEqual(self.run_cli("add", "Buy milk"), (0, "Added 1: Buy milk\n", ""))

    def test_add_invalid_due_is_error_and_saves_nothing(self):
        self.assertEqual(
            self.run_cli("add", "Pay rent", "--due", "01/12/2026"),
            (1, "", "Error: invalid due date '01/12/2026' (use YYYY-MM-DD)\n"),
        )
        self.assertFalse(os.path.exists(self.path))

    def test_add_invalid_due_keeps_next_id(self):
        self.run_cli("add", "Buy milk")
        with open(self.path, encoding="utf-8") as f:
            before = f.read()
        code, out, err = self.run_cli("add", "x", "--due", "2026-02-30")
        self.assertEqual(
            (code, out, err),
            (1, "", "Error: invalid due date '2026-02-30' (use YYYY-MM-DD)\n"),
        )
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(self.run_cli("add", "y")[1], "Added 2: y\n")

    def test_add_due_without_value_is_usage_error(self):
        self.assertEqual(self.run_usage_error("add", "x", "--due")[0], 2)

    def test_list_shows_due_dates(self):
        self.run_cli("add", "Buy milk")
        self.run_cli("add", "Pay rent", "--due", "2026-12-01")
        code, out, err = self.run_cli("list")
        self.assertEqual(
            (code, out, err),
            (0, "[ ] 1  Buy milk\n[ ] 2  Pay rent  (due 2026-12-01)\n", ""),
        )

    def test_list_old_file_without_due_fields(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({
                "next_id": 3,
                "tasks": [
                    {"id": 1, "title": "Buy milk", "done": True},
                    {"id": 2, "title": "Call the dentist", "done": False},
                ],
            }, f)
        self.assertEqual(
            self.run_cli("list"),
            (0, "[x] 1  Buy milk\n[ ] 2  Call the dentist\n", ""),
        )
        self.assertEqual(
            self.run_cli("add", "Pay rent", "--due", "2026-12-01")[1],
            "Added 3: Pay rent (due 2026-12-01)\n",
        )

    def test_due_example_session(self):
        # Chunk 4 example, after the Product vision session (1 done, 2 deleted).
        for argv in (["add", "Buy milk"], ["add", "Call the dentist"],
                     ["done", "1"], ["delete", "2"]):
            self.run_cli(*argv)
        steps = [
            (["add", "Pay rent", "--due", "2026-12-01"], 0,
             "Added 3: Pay rent (due 2026-12-01)\n", ""),
            (["list"], 0, "[x] 1  Buy milk\n[ ] 3  Pay rent  (due 2026-12-01)\n", ""),
            (["add", "Pay rent", "--due", "01/12/2026"], 1, "",
             "Error: invalid due date '01/12/2026' (use YYYY-MM-DD)\n"),
        ]
        for argv, code, out, err in steps:
            self.assertEqual(self.run_cli(*argv), (code, out, err), argv)


    # --- list --overdue (Chunk 5) ---

    def run_overdue(self, today=datetime.date(2026, 12, 5)):
        with mock.patch.object(tasks, "_today", return_value=today):
            return self.run_cli("list", "--overdue")

    def test_overdue_due_yesterday_shown(self):
        self.run_cli("add", "Pay rent", "--due", "2026-12-04")
        self.assertEqual(
            self.run_overdue(), (0, "[ ] 1  Pay rent  (due 2026-12-04)\n", "")
        )

    def test_overdue_due_today_not_shown(self):
        self.run_cli("add", "Today", "--due", "2026-12-05")
        self.assertEqual(self.run_overdue(), (0, "No overdue tasks.\n", ""))

    def test_overdue_due_tomorrow_not_shown(self):
        self.run_cli("add", "Tomorrow", "--due", "2026-12-06")
        self.assertEqual(self.run_overdue(), (0, "No overdue tasks.\n", ""))

    def test_overdue_done_and_past_due_not_shown(self):
        self.run_cli("add", "Late", "--due", "2026-12-01")
        self.run_cli("done", "1")
        self.assertEqual(self.run_overdue(), (0, "No overdue tasks.\n", ""))

    def test_overdue_no_due_date_not_shown(self):
        self.run_cli("add", "Whenever")
        self.assertEqual(self.run_overdue(), (0, "No overdue tasks.\n", ""))

    def test_overdue_empty_list_message(self):
        self.assertEqual(self.run_overdue(), (0, "No overdue tasks.\n", ""))

    def test_overdue_acceptance_scenario(self):
        today = datetime.date(2026, 12, 5)
        self.run_cli("add", "Late", "--due", "2026-12-04")
        self.run_cli("add", "Today", "--due", "2026-12-05")
        self.run_cli("add", "Late but done", "--due", "2026-12-04")
        self.run_cli("done", "3")
        self.run_cli("add", "Whenever")
        self.assertEqual(
            self.run_overdue(today), (0, "[ ] 1  Late  (due 2026-12-04)\n", "")
        )
        # plain list is unchanged and still shows everything
        self.assertEqual(
            self.run_cli("list"),
            (0, "[ ] 1  Late  (due 2026-12-04)\n"
                "[ ] 2  Today  (due 2026-12-05)\n"
                "[x] 3  Late but done  (due 2026-12-04)\n"
                "[ ] 4  Whenever\n", ""),
        )

    def test_overdue_old_file_without_due_fields(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({
                "next_id": 3,
                "tasks": [
                    {"id": 1, "title": "Buy milk", "done": True},
                    {"id": 2, "title": "Call the dentist", "done": False},
                ],
            }, f)
        self.assertEqual(self.run_overdue(), (0, "No overdue tasks.\n", ""))

    def test_list_empty_without_flag_unchanged(self):
        self.assertEqual(self.run_cli("list"), (0, "No tasks yet.\n", ""))


    # --- serve ---

    def test_serve_ctrl_c_stops_cleanly(self):
        with mock.patch.object(
            http.server.ThreadingHTTPServer, "serve_forever", side_effect=KeyboardInterrupt
        ):
            code, out, err = self.run_cli("serve", "--port", "0")
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertRegex(
            lines[0],
            r"^Serving tinytodo at http://127\.0\.0\.1:\d+/ \(press Ctrl\+C to stop\)$",
        )
        self.assertNotEqual(re.search(r":(\d+)/", lines[0]).group(1), "0")
        self.assertEqual(lines[1], "Stopped.")

    def test_serve_default_port_is_8765(self):
        with mock.patch("tinytodo.web.make_server") as make_server:
            make_server.return_value.server_address = ("127.0.0.1", 8765)
            make_server.return_value.serve_forever.side_effect = KeyboardInterrupt
            code, out, _ = self.run_cli("serve")
        make_server.assert_called_once_with(8765)
        make_server.return_value.server_close.assert_called_once_with()
        self.assertEqual(code, 0)
        self.assertEqual(
            out,
            "Serving tinytodo at http://127.0.0.1:8765/ (press Ctrl+C to stop)\nStopped.\n",
        )

    def test_serve_port_in_use(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen(1)
            port = sock.getsockname()[1]
            code, out, err = self.run_cli("serve", "--port", str(port))
        self.assertEqual(
            (code, out, err), (1, "", "Error: port {} is already in use\n".format(port))
        )

if __name__ == "__main__":
    unittest.main()
