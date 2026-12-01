"""Tests for tinytodo.cli."""

import contextlib
import io
import json
import os
import tempfile
import unittest

from tinytodo import cli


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
        self.assertEqual(data["tasks"], [{"id": 1, "title": "Buy milk", "done": False}])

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


if __name__ == "__main__":
    unittest.main()
