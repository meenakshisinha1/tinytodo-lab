import json
import os
import tempfile
import unittest

from tinytodo import storage


class StorageTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = self._tmp.name
        self._old_env = os.environ.pop(storage.ENV_VAR, None)
        self._old_cwd = os.getcwd()
        os.chdir(self.tmpdir)

    def tearDown(self):
        os.chdir(self._old_cwd)
        if self._old_env is None:
            os.environ.pop(storage.ENV_VAR, None)
        else:
            os.environ[storage.ENV_VAR] = self._old_env
        self._tmp.cleanup()

    def test_default_path_is_cwd_tinytodo_json(self):
        self.assertEqual(
            os.path.realpath(storage.data_path()),
            os.path.realpath(os.path.join(self.tmpdir, "tinytodo.json")),
        )

    def test_missing_file_returns_empty(self):
        path = os.path.join(self.tmpdir, "nope.json")
        self.assertEqual(storage.load(path), {"next_id": 1, "tasks": []})
        self.assertEqual(storage.load(), {"next_id": 1, "tasks": []})

    def test_save_then_load_round_trip(self):
        data = {"next_id": 2, "tasks": [{"id": 1, "title": "x", "done": False}]}
        storage.save(data)
        path = os.path.join(self.tmpdir, "tinytodo.json")
        self.assertTrue(os.path.exists(path))
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('\n  "next_id": 2', text)  # indent 2
        self.assertEqual(json.loads(text), data)
        self.assertEqual(storage.load(), data)
        # no temp files left behind
        self.assertEqual(os.listdir(self.tmpdir), ["tinytodo.json"])

    def test_save_overwrites_existing(self):
        storage.save({"next_id": 1, "tasks": []})
        data = {"next_id": 5, "tasks": [{"id": 4, "title": "y", "done": True}]}
        storage.save(data)
        self.assertEqual(storage.load(), data)

    def test_env_override(self):
        other = os.path.join(self.tmpdir, "sub", "custom.json")
        os.makedirs(os.path.dirname(other))
        os.environ[storage.ENV_VAR] = other
        self.assertEqual(storage.data_path(), other)
        data = {"next_id": 3, "tasks": []}
        storage.save(data)
        self.assertTrue(os.path.exists(other))
        self.assertFalse(os.path.exists(os.path.join(self.tmpdir, "tinytodo.json")))
        self.assertEqual(storage.load(), data)

    def test_corrupt_file_raises_and_is_not_wiped(self):
        path = os.path.join(self.tmpdir, "tinytodo.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{not json")
        with self.assertRaises(storage.StorageError):
            storage.load()
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{not json")


if __name__ == "__main__":
    unittest.main()
