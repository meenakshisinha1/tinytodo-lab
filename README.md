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

### Web API

`serve` starts a small JSON API on your own computer only (`127.0.0.1`, default port 8765;
change it with `--port N`). Press Ctrl+C to stop it. It uses the same data file as the
command line, so changes from either side show up in the other.

```text
$ python3 -m tinytodo serve
Serving tinytodo at http://127.0.0.1:8765/ (press Ctrl+C to stop)
```

| Request | Result |
|---------|--------|
| `GET /api/tasks` | 200 `{"tasks": [...]}`, each with `id`, `title`, `done`, `due`, `overdue` |
| `POST /api/tasks` with `{"title": "...", "due": "YYYY-MM-DD"}` (`due` optional) | 201 with the new task |
| `POST /api/tasks/<id>/done` | 200 with the task |
| `DELETE /api/tasks/<id>` | 200 with the deleted task |

`POST` requests must send `Content-Type: application/json` (otherwise 415). Errors come back
as `{"error": "..."}`: 400 for an empty title, an invalid due date or invalid JSON; 404 for an
unknown id or path; 500 if the data file can't be read.

```bash
curl -s -X POST -H 'Content-Type: application/json' -d '{"title":"Test"}' http://127.0.0.1:8765/api/tasks
```

Tasks are saved in `tinytodo.json` in the current directory, or in the file named by the
`TINYTODO_FILE` environment variable.

## Tests

```bash
python3 -m unittest discover -s tests -v
```
