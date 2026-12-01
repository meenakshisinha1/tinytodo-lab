"""Command-line interface for tinytodo: python3 -m tinytodo <command> ..."""

import argparse
import sys

from tinytodo import storage, tasks


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="tinytodo", description="A tiny command-line to-do list."
    )
    sub = parser.add_subparsers(dest="command", metavar="command")
    sub.required = True

    p_add = sub.add_parser("add", help="add a task")
    p_add.add_argument("title", nargs="+", help="task title (quotes optional)")

    sub.add_parser("list", help="list all tasks")

    p_done = sub.add_parser("done", help="mark a task done")
    p_done.add_argument("id", type=int, help="task id")

    p_delete = sub.add_parser("delete", help="delete a task")
    p_delete.add_argument("id", type=int, help="task id")

    return parser


def _format_line(task):
    mark = "x" if task.get("done") else " "
    return "[{}] {}  {}".format(mark, task["id"], task["title"])


def main(argv=None):
    """Run the CLI with the given arguments. Returns an exit code."""
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "add":
            task = tasks.add_task(" ".join(args.title))
            print("Added {}: {}".format(task["id"], task["title"]))
        elif args.command == "list":
            items = tasks.list_tasks()
            if not items:
                print("No tasks yet.")
            for task in items:
                print(_format_line(task))
        elif args.command == "done":
            task = tasks.mark_done(args.id)
            print("Done {}: {}".format(task["id"], task["title"]))
        elif args.command == "delete":
            task = tasks.delete_task(args.id)
            print("Deleted {}: {}".format(task["id"], task["title"]))
    except (tasks.TaskNotFound, ValueError, storage.StorageError) as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 1
    return 0
