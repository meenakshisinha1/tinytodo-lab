"""Command-line interface for tinytodo: python3 -m tinytodo <command> ..."""

import argparse
import errno
import sys

from tinytodo import storage, tasks, web


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="tinytodo", description="A tiny command-line to-do list."
    )
    sub = parser.add_subparsers(dest="command", metavar="command")
    sub.required = True

    p_add = sub.add_parser("add", help="add a task")
    p_add.add_argument("title", nargs="+", help="task title (quotes optional)")
    p_add.add_argument(
        "--due", metavar="YYYY-MM-DD", help="optional due date, e.g. 2026-12-01"
    )

    p_list = sub.add_parser("list", help="list all tasks")
    p_list.add_argument(
        "--overdue",
        action="store_true",
        help="only show tasks past their due date that are not done",
    )

    p_done = sub.add_parser("done", help="mark a task done")
    p_done.add_argument("id", type=int, help="task id")

    p_delete = sub.add_parser("delete", help="delete a task")
    p_delete.add_argument("id", type=int, help="task id")

    p_serve = sub.add_parser("serve", help="run the local web server")
    p_serve.add_argument(
        "--port",
        type=int,
        default=web.DEFAULT_PORT,
        help="port to listen on (default {})".format(web.DEFAULT_PORT),
    )

    return parser


def _format_line(task):
    mark = "x" if task.get("done") else " "
    line = "[{}] {}  {}".format(mark, task["id"], task["title"])
    if task.get("due"):
        line += "  (due {})".format(task["due"])
    return line


def _serve(port):
    """Run the web server on 127.0.0.1:port until Ctrl+C. Returns an exit code."""
    try:
        server = web.make_server(port)
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            print("Error: port {} is already in use".format(port), file=sys.stderr)
        else:
            print("Error: cannot listen on port {} ({})".format(port, exc), file=sys.stderr)
        return 1
    except OverflowError:
        print("Error: invalid port {} (use 0-65535)".format(port), file=sys.stderr)
        return 1
    try:
        print(
            "Serving tinytodo at http://{}:{}/ (press Ctrl+C to stop)".format(
                web.HOST, server.server_address[1]
            ),
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Stopped.", flush=True)
    finally:
        server.server_close()
    return 0


def main(argv=None):
    """Run the CLI with the given arguments. Returns an exit code."""
    args = _build_parser().parse_args(argv)
    if args.command == "serve":
        return _serve(args.port)
    try:
        if args.command == "add":
            task = tasks.add_task(" ".join(args.title), due=args.due)
            if task.get("due"):
                print("Added {}: {} (due {})".format(task["id"], task["title"], task["due"]))
            else:
                print("Added {}: {}".format(task["id"], task["title"]))
        elif args.command == "list" and args.overdue:
            items = tasks.overdue_tasks()
            if not items:
                print("No overdue tasks.")
            for task in items:
                print(_format_line(task))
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
