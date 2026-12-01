"""Task operations (add, list, done, delete) on top of tinytodo.storage."""

import datetime
import re

from tinytodo import storage

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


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


def _invalid_due(value):
    return ValueError("invalid due date '{}' (use YYYY-MM-DD)".format(value))


def normalize_due(due):
    """Return due as a "YYYY-MM-DD" string, or None.

    Accepts a datetime.date, an ISO "YYYY-MM-DD" string, or None.
    Raises ValueError for anything else (past dates are fine).
    """
    if due is None:
        return None
    if isinstance(due, datetime.datetime):
        due = due.date()
    if isinstance(due, datetime.date):
        return due.isoformat()
    if isinstance(due, str) and _ISO_DATE.fullmatch(due):
        try:
            return datetime.date(int(due[0:4]), int(due[5:7]), int(due[8:10])).isoformat()
        except ValueError:
            pass
    raise _invalid_due(due)


def add_task(title, due=None):
    """Add a task with the given title and optional due date; return it."""
    title = (title or "").strip()
    if not title:
        raise ValueError("task title cannot be empty")
    due = normalize_due(due)
    data = storage.load()
    task = {"id": data["next_id"], "title": title, "done": False, "due": due}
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


def _today():
    """Return today's date (a separate function so tests can patch it)."""
    return datetime.date.today()


def _due_date(task):
    """Return the task's due date as a datetime.date, or None if it has none."""
    due = task.get("due")
    if not due:
        return None
    try:
        return datetime.date.fromisoformat(due)
    except (TypeError, ValueError):
        return None


def is_overdue(task, today=None):
    """Return True if the task is not done and its due date is strictly before today."""
    if today is None:
        today = _today()
    due = _due_date(task)
    return not task.get("done") and due is not None and due < today


def overdue_tasks(today=None):
    """Return tasks not done whose due date is strictly before today, in id order."""
    if today is None:
        today = _today()
    return [task for task in list_tasks() if is_overdue(task, today)]
