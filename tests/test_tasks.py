import datetime
import os
import tempfile
import unittest

from tinytodo import storage, tasks


class TasksTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = self._tmp.name
        self._old_env = os.environ.get(storage.ENV_VAR)
        self._old_cwd = os.getcwd()
        os.chdir(self.tmpdir)
        self.path = os.path.join(self.tmpdir, "tasks.json")
        os.environ[storage.ENV_VAR] = self.path

    def tearDown(self):
        os.chdir(self._old_cwd)
        if self._old_env is None:
            os.environ.pop(storage.ENV_VAR, None)
        else:
            os.environ[storage.ENV_VAR] = self._old_env
        self._tmp.cleanup()

    def test_add_task_returns_task_and_saves(self):
        task = tasks.add_task("  Buy milk  ")
        self.assertEqual(task, {"id": 1, "title": "Buy milk", "done": False, "due": None})
        self.assertEqual(
            storage.load(self.path),
            {"next_id": 2, "tasks": [{"id": 1, "title": "Buy milk", "done": False, "due": None}]},
        )
        self.assertEqual(tasks.add_task("Call the dentist")["id"], 2)

    def test_add_empty_title_raises(self):
        for title in ["", "   ", "\t\n"]:
            with self.assertRaises(ValueError):
                tasks.add_task(title)
        self.assertFalse(os.path.exists(self.path))

    def test_list_tasks_empty_and_in_id_order(self):
        self.assertEqual(tasks.list_tasks(), [])
        storage.save({
            "next_id": 4,
            "tasks": [
                {"id": 3, "title": "c", "done": False},
                {"id": 1, "title": "a", "done": True},
            ],
        })
        self.assertEqual([t["id"] for t in tasks.list_tasks()], [1, 3])

    def test_mark_done(self):
        tasks.add_task("Buy milk")
        task = tasks.mark_done(1)
        self.assertEqual(task, {"id": 1, "title": "Buy milk", "done": True, "due": None})
        self.assertTrue(storage.load(self.path)["tasks"][0]["done"])
        # already done is fine
        self.assertTrue(tasks.mark_done(1)["done"])

    def test_delete_task(self):
        tasks.add_task("a")
        tasks.add_task("b")
        removed = tasks.delete_task(1)
        self.assertEqual(removed, {"id": 1, "title": "a", "done": False, "due": None})
        self.assertEqual([t["id"] for t in tasks.list_tasks()], [2])
        self.assertEqual(storage.load(self.path)["next_id"], 3)

    def test_unknown_id_raises(self):
        tasks.add_task("a")
        with self.assertRaises(tasks.TaskNotFound):
            tasks.mark_done(99)
        with self.assertRaises(tasks.TaskNotFound):
            tasks.delete_task(99)
        self.assertEqual(len(tasks.list_tasks()), 1)

    def test_delete_then_add_gets_fresh_id(self):
        tasks.add_task("a")
        tasks.add_task("b")
        tasks.delete_task(2)
        self.assertEqual(tasks.add_task("c")["id"], 3)

    def test_default_path_used_without_env(self):
        os.environ.pop(storage.ENV_VAR, None)
        tasks.add_task("x")
        self.assertTrue(os.path.exists(os.path.join(self.tmpdir, "tinytodo.json")))


    # --- due dates (Chunk 4) ---

    def test_add_with_due_iso_string(self):
        task = tasks.add_task("Pay rent", due="2026-12-01")
        self.assertEqual(task["due"], "2026-12-01")
        self.assertEqual(storage.load(self.path)["tasks"][0]["due"], "2026-12-01")

    def test_add_with_due_date_object(self):
        task = tasks.add_task("Pay rent", due=datetime.date(2026, 12, 1))
        self.assertEqual(task["due"], "2026-12-01")
        self.assertEqual(storage.load(self.path)["tasks"][0]["due"], "2026-12-01")

    def test_add_without_due_stores_null(self):
        self.assertIsNone(tasks.add_task("Buy milk")["due"])
        self.assertIsNone(storage.load(self.path)["tasks"][0]["due"])

    def test_add_past_due_is_allowed(self):
        self.assertEqual(tasks.add_task("Old", due="2000-01-01")["due"], "2000-01-01")

    def test_add_invalid_due_raises_and_saves_nothing(self):
        for bad in ["01/12/2026", "2026-13-01", "2026-02-30", "2026-1-1",
                    "20261201", "2026-12-01\n", "", "tomorrow", 20261201]:
            with self.assertRaises(ValueError, msg=repr(bad)):
                tasks.add_task("Pay rent", due=bad)
        self.assertFalse(os.path.exists(self.path))

    def test_invalid_due_does_not_change_existing_data(self):
        tasks.add_task("a")
        before = storage.load(self.path)
        with self.assertRaises(ValueError) as cm:
            tasks.add_task("b", due="01/12/2026")
        self.assertEqual(
            str(cm.exception), "invalid due date '01/12/2026' (use YYYY-MM-DD)"
        )
        self.assertEqual(storage.load(self.path), before)

    def test_old_file_without_due_field_still_works(self):
        storage.save({
            "next_id": 3,
            "tasks": [
                {"id": 1, "title": "a", "done": True},
                {"id": 2, "title": "b", "done": False},
            ],
        })
        self.assertEqual([t["id"] for t in tasks.list_tasks()], [1, 2])
        self.assertEqual(tasks.mark_done(2)["done"], True)
        self.assertEqual(tasks.add_task("c", due="2026-12-01")["id"], 3)
        self.assertEqual(tasks.delete_task(1)["title"], "a")


if __name__ == "__main__":
    unittest.main()
