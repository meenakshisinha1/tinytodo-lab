"""Task operations (add, list, done, delete) on top of tinytodo.storage."""

from tinytodo import storage


class TaskNotFound(Exception):
    """Raised when no task has the given id."""

    def __init__(self, task_id):
        super().__init__("no task with id {}".format(task_id))
        self.task_id = task_id


def _find(data, task_id):
    for task in data["tasks"]:
        if task["id"] == task_id:
            return task
    raise TaskNotFound(task_id)


def add_task(title):
    """Add a task with the given title and return it."""
    title = (title or "").strip()
    if not title:
        raise ValueError("task title cannot be empty")
    data = storage.load()
    task = {"id": data["next_id"], "title": title, "done": False}
    data["tasks"].append(task)
    data["next_id"] += 1
    storage.save(data)
    return task


def list_tasks():
    """Return all tasks in id order."""
    return sorted(storage.load()["tasks"], key=lambda t: t["id"])


def mark_done(task_id):
    """Mark a task done and return it. Already-done tasks are fine."""
    data = storage.load()
    task = _find(data, task_id)
    task["done"] = True
    storage.save(data)
    return task


def delete_task(task_id):
    """Remove a task and return it. Its id is never reused."""
    data = storage.load()
    task = _find(data, task_id)
    data["tasks"].remove(task)
    storage.save(data)
    return task
