# tinytodo

A tiny command-line to-do list for one person. Python 3 standard library only.

## Usage

```text
$ python3 -m tinytodo add "Buy milk"
Added 1: Buy milk
$ python3 -m tinytodo add "Call the dentist"
Added 2: Call the dentist
$ python3 -m tinytodo list
[ ] 1  Buy milk
[ ] 2  Call the dentist
$ python3 -m tinytodo done 1
Done 1: Buy milk
$ python3 -m tinytodo list
[x] 1  Buy milk
[ ] 2  Call the dentist
$ python3 -m tinytodo delete 2
Deleted 2: Call the dentist
$ python3 -m tinytodo done 99
Error: no task with id 99
```

Quotes around the title are optional: `python3 -m tinytodo add Buy milk` works too.

### Due dates

Give a task an optional due date with `--due YYYY-MM-DD` (before or after the title):

```text
$ python3 -m tinytodo add "Pay rent" --due 2026-12-01
Added 3: Pay rent (due 2026-12-01)
$ python3 -m tinytodo list
[x] 1  Buy milk
[ ] 3  Pay rent  (due 2026-12-01)
$ python3 -m tinytodo add "Pay rent" --due 01/12/2026
Error: invalid due date '01/12/2026' (use YYYY-MM-DD)
```

### Overdue tasks

`list --overdue` shows only tasks that are not done and whose due date is before today:

```text
$ python3 -m tinytodo list --overdue      # today is 2026-12-05
[ ] 3  Pay rent  (due 2026-12-01)
$ python3 -m tinytodo list --overdue      # nothing late
No overdue tasks.
```

Tasks are saved in `tinytodo.json` in the current directory, or in the file named by the
`TINYTODO_FILE` environment variable.

## Web page

`python3 -m tinytodo serve` also serves a small page at <http://127.0.0.1:8765/> where you can
add tasks (with an optional due date), tick them done, delete them and show only overdue ones.
It uses the same data file as the command line (reload the page to see CLI changes) and works offline.

## Web API

`python3 -m tinytodo serve [--port N]` starts a small local JSON API on `127.0.0.1`
(default port 8765) that works on the same data file as the command line. Ctrl+C stops it.

```text
$ python3 -m tinytodo serve
Serving tinytodo at http://127.0.0.1:8765/ (press Ctrl+C to stop)
$ curl -s -X POST -H 'Content-Type: application/json' -d '{"title":"Test"}' http://127.0.0.1:8765/api/tasks
{"id": 1, "title": "Test", "done": false, "due": null, "overdue": false}
$ curl -s http://127.0.0.1:8765/api/tasks
{"tasks": [{"id": 1, "title": "Test", "done": false, "due": null, "overdue": false}]}
```

| Request | Result |
|---------|--------|
| `GET /api/tasks` | 200 `{"tasks": [...]}` in id order |
| `POST /api/tasks` with `{"title": "...", "due": "YYYY-MM-DD"}` (`due` optional) | 201 with the new task |
| `POST /api/tasks/<id>/done` | 200 with the task |
| `DELETE /api/tasks/<id>` | 200 with the deleted task |

`POST` requests must send `Content-Type: application/json`. Errors come back as
`{"error": "<message>"}`: 400 (empty title, invalid due date, bad JSON), 404 (unknown id or path),
415 (wrong Content-Type), 500 (unreadable data file).

## Tests

```bash
python3 -m unittest discover -s tests -v
```
