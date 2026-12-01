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
        self.assertEqual(task, {"id": 1, "title": "Buy milk", "done": False})
        self.assertEqual(
            storage.load(self.path),
            {"next_id": 2, "tasks": [{"id": 1, "title": "Buy milk", "done": False}]},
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
        self.assertEqual(task, {"id": 1, "title": "Buy milk", "done": True})
        self.assertTrue(storage.load(self.path)["tasks"][0]["done"])
        # already done is fine
        self.assertTrue(tasks.mark_done(1)["done"])

    def test_delete_task(self):
        tasks.add_task("a")
        tasks.add_task("b")
        removed = tasks.delete_task(1)
        self.assertEqual(removed, {"id": 1, "title": "a", "done": False})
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


if __name__ == "__main__":
    unittest.main()
