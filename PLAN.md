# tinytodo — PLAN

> The living spec and single source of truth. If it isn't in this file, it doesn't get built.

## Product vision

`tinytodo` is a tiny command-line to-do list for one person. You can add a task, list tasks,
mark one done, and delete one. Tasks are saved in a local JSON file so they survive between runs.
No accounts, no sync, no dependencies — just Python 3.
There is also a small local web page (`python3 -m tinytodo serve`) for people who prefer
clicking to typing. It works on the same `tinytodo.json` file as the command line.

Example session:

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

## Ground rules (apply to every chunk)

- **Language:** Python 3 (3.8+), **standard library only**. No third-party packages, no `requirements.txt`.
- **Folders:**
  - `tinytodo/` — the package (`__init__.py`, `storage.py`, `tasks.py`, `cli.py`, `__main__.py`).
  - `tests/` — `unittest` tests, one file per module (`test_storage.py`, `test_tasks.py`, `test_cli.py`), plus `tests/__init__.py`.
  - From Chunk 6: `tinytodo/web.py` (web server) and `tests/test_web.py`. From Chunk 7: `tinytodo/static/index.html` (the page).
- **Web UI rules:** standard library only (`http.server`, `json`, `urllib` in tests). No JavaScript frameworks, no CDNs or
  other external URLs: the page must work offline. The server listens on `127.0.0.1` only, never on all interfaces.
  All task logic stays in `tasks.py`; the web layer only calls it.
- **Data file:** `tinytodo.json` in the current working directory, unless the `TINYTODO_FILE`
  environment variable gives another path. Format:
  `{"next_id": 3, "tasks": [{"id": 1, "title": "Buy milk", "done": false}]}`.
  Ids are positive integers and are never reused, even after a delete.
  Later chunks may add **optional** task fields (Chunk 4 adds `"due"`); a task missing such a
  field must still load and work, so older data files keep working.
- **Tests never touch the real data file:** they use `tempfile` directories / `TINYTODO_FILE`.
- **Exact test command** (run from the repo root):

  ```bash
  python3 -m unittest discover -s tests -v
  ```

- **All tests must pass** before a chunk can be marked DONE. A chunk with failing tests stays IN PROGRESS or becomes BLOCKED.
- Keep it small: no features beyond what the current chunk asks for.

## Status board

| # | Chunk | Status | Depends on |
|---|-------|--------|------------|
| 1 | Storage: load and save the JSON file | DONE | — |
| 2 | Task operations: add, list, done, delete | DONE | 1 |
| 3 | Command-line interface | DONE | 2 |
| 4 | Optional due dates | DONE | 3 |
| 5 | `list --overdue` | DONE | 4 |
| 6 | Web server and JSON API (`serve`) | DONE | 5 |
| 7 | Web page UI | DONE | 6 |

## Chunks

### Chunk 1 — Storage: load and save the JSON file

**Status:** DONE

**Goal:** A small storage module that reads and writes the task file safely, so later chunks never deal with JSON directly.

- [x] Create `tinytodo/__init__.py` and `tests/__init__.py`.
- [x] In `tinytodo/storage.py`, add `data_path()` returning the path from `TINYTODO_FILE` or `./tinytodo.json`.
- [x] Add `load(path=None)` that returns `{"next_id": 1, "tasks": []}` when the file does not exist.
- [x] Add `save(data, path=None)` that writes pretty-printed JSON (indent 2) by writing a temp file and replacing the original, so a crash can't leave a half-written file.
- [x] If the file exists but is not valid JSON, raise a clear `StorageError` (don't silently wipe the user's tasks).
- [x] Write `tests/test_storage.py`: missing file, save-then-load round trip, `TINYTODO_FILE` override, corrupt file raises `StorageError`.

**Acceptance:** Running the test command shows all storage tests passing; and in a Python shell, `save({"next_id": 2, "tasks": [{"id": 1, "title": "x", "done": False}]})` creates a readable `tinytodo.json` that `load()` returns unchanged.

### Chunk 2 — Task operations: add, list, done, delete

**Status:** DONE

**Goal:** The four to-do operations as plain functions on top of storage, with no printing or argument parsing.

- [x] In `tinytodo/tasks.py`, add `add_task(title)` → returns the new task; strips whitespace; rejects an empty title with `ValueError`; uses and increments `next_id`.
- [x] Add `list_tasks()` → returns all tasks in id order.
- [x] Add `mark_done(task_id)` → sets `done` to `true` and returns the task; marking an already-done task is fine (no error).
- [x] Add `delete_task(task_id)` → removes the task and returns it; ids are not reused afterwards.
- [x] Unknown ids raise `TaskNotFound` (a custom exception) in `mark_done` and `delete_task`.
- [x] Every operation that changes data saves it via `storage.save`.
- [x] Write `tests/test_tasks.py` covering each function, empty title, unknown id, and "delete then add gets a fresh id".

**Acceptance:** Test command passes; in a Python shell, `add_task("Buy milk")`, `mark_done(1)`, then `list_tasks()` shows the task with `done: True`, and `tinytodo.json` on disk matches.

### Chunk 3 — Command-line interface

**Status:** DONE

**Goal:** A `python3 -m tinytodo` command that matches the example session in the Product vision exactly.

- [x] In `tinytodo/cli.py`, add `main(argv=None)` using `argparse` with subcommands `add <title...>`, `list`, `done <id>`, `delete <id>`; return an exit code.
- [x] `add` joins all remaining words into the title, so quotes are optional.
- [x] Output formats exactly as in the vision: `Added N: title`, `[ ] N  title` / `[x] N  title`, `Done N: title`, `Deleted N: title`.
- [x] `list` with no tasks prints `No tasks yet.`
- [x] Errors (unknown id, empty title, corrupt file) print `Error: ...` to stderr and exit with code 1; bad usage is argparse's normal exit code 2.
- [x] Add `tinytodo/__main__.py` that calls `sys.exit(main())`.
- [x] Write `tests/test_cli.py` that calls `main([...])` with captured stdout/stderr and a temp `TINYTODO_FILE`, covering every subcommand and the error cases.
- [x] Add a short `README.md` with usage copied from the example session.

**Acceptance:** In an empty folder, typing the example session from the Product vision produces the same output line for line, and the test command passes.

### Chunk 4 — Optional due dates

**Status:** DONE

**Goal:** Let a task have an optional due date, set when adding it and shown when listing.

```text
$ python3 -m tinytodo add "Pay rent" --due 2026-12-01
Added 3: Pay rent (due 2026-12-01)
$ python3 -m tinytodo list
[x] 1  Buy milk
[ ] 3  Pay rent  (due 2026-12-01)
$ python3 -m tinytodo add "Pay rent" --due 01/12/2026
Error: invalid due date '01/12/2026' (use YYYY-MM-DD)
```

- [x] Tasks gain an optional `"due"` field: an ISO date string `"YYYY-MM-DD"` or `null`. Tasks saved without the field (older files) load as having no due date.
- [x] In `tinytodo/tasks.py`, `add_task(title, due=None)` accepts a `datetime.date`, an ISO string, or `None`; stores it as `"YYYY-MM-DD"` or `null`; an invalid date raises `ValueError`. Past dates are allowed.
- [x] In `tinytodo/cli.py`, `add` takes an optional `--due YYYY-MM-DD`. It may appear before or after the title words.
- [x] Output: `Added N: title (due YYYY-MM-DD)` when a due date is given; unchanged otherwise.
- [x] `list` appends `  (due YYYY-MM-DD)` (two spaces) to tasks that have one; tasks without a due date print exactly as before.
- [x] Invalid `--due` prints `Error: invalid due date '<value>' (use YYYY-MM-DD)` to stderr and exits 1, and nothing is saved.
- [x] Add tests to `tests/test_tasks.py` and `tests/test_cli.py`: add with/without due, invalid date, a data file with no `"due"` fields still lists correctly.
- [x] Update `README.md` with a `--due` example.

**Acceptance:** The example above works line for line, the Product vision example session still produces exactly the same output, and the test command passes.

### Chunk 5 — `list --overdue`

**Status:** DONE

**Goal:** Show only the tasks that are past their due date and not done yet.

```text
$ python3 -m tinytodo list --overdue      # today is 2026-12-05
[ ] 3  Pay rent  (due 2026-12-01)
$ python3 -m tinytodo list --overdue      # nothing late
No overdue tasks.
```

- [x] In `tinytodo/tasks.py`, add `overdue_tasks(today=None)`: tasks that are **not done** and whose due date is **strictly before** `today` (default `datetime.date.today()`), in id order. Tasks due today, without a due date, or already done are not overdue. The `today` parameter exists so tests don't depend on the real date.
- [x] In `tinytodo/cli.py`, add a `--overdue` flag to `list`, using the same line format as `list`.
- [x] When nothing is overdue, print `No overdue tasks.` and exit 0.
- [x] Plain `list` (without the flag) is unchanged.
- [x] Add tests: due yesterday (overdue), due today (not), due tomorrow (not), done and past due (not), no due date (not), empty list message. Tests pass a fixed `today` or patch the date. They never rely on the real clock.
- [x] Update `README.md` with a `list --overdue` example.

**Acceptance:** Add one task due yesterday, one due today, one due yesterday then marked done, and one with no due date. `list --overdue` shows only the first one, and the test command passes.

### Chunk 6 — Web server and JSON API (`serve`)

**Status:** DONE

**Goal:** A local web server that exposes the task operations as a small JSON API, so a page (Chunk 7) can use them. No HTML yet.

```text
$ python3 -m tinytodo serve
Serving tinytodo at http://127.0.0.1:8765/ (press Ctrl+C to stop)
$ curl -s http://127.0.0.1:8765/api/tasks          # in another terminal
{"tasks": [{"id": 1, "title": "Buy milk", "done": true, "due": null, "overdue": false}]}
```

- [x] In `tinytodo/web.py`, add `make_server(port=8765)` returning an `http.server.ThreadingHTTPServer` bound to `127.0.0.1` with a request handler. Port `0` must work (picks a free port, for tests).
- [x] API, all bodies JSON (`Content-Type: application/json`):
  - `GET /api/tasks` → 200 `{"tasks": [...]}` in id order; each task has `id`, `title`, `done`, `due` (string or `null`) and `overdue` (bool, from `tasks.overdue_tasks()`).
  - `POST /api/tasks` with `{"title": "...", "due": "YYYY-MM-DD"}` (`due` optional) → 201 with the new task.
  - `POST /api/tasks/<id>/done` → 200 with the task.
  - `DELETE /api/tasks/<id>` → 200 with the deleted task.
- [x] Errors return JSON `{"error": "<message>"}`: 400 for empty title, invalid due date or a body that isn't valid JSON; 404 for an unknown task id or unknown path; 415 if a `POST` doesn't send `Content-Type: application/json` (this stops other websites from posting to it with a plain form); 500 for `StorageError`. Messages match the CLI's wording where one exists.
- [x] Every request reads the data file fresh (through `tasks.py`), so changes made with the CLI while the server runs show up on the next request.
- [x] In `tinytodo/cli.py`, add `serve [--port N]` (default 8765). It prints the line shown above, runs until Ctrl+C, then prints `Stopped.` and exits 0. A port that's already in use prints `Error: port N is already in use` and exits 1.
- [x] Write `tests/test_web.py`: start the server on port 0 in a background thread with a temp `TINYTODO_FILE`, call it with `urllib.request`, and cover every endpoint, every error code above, and "a task added via `tasks.add_task` appears in `GET /api/tasks`". Shut the server down in `tearDown`.
- [x] Update `README.md` with a short "Web API" section.

**Acceptance:** Run `python3 -m tinytodo serve`; in a second terminal, `curl` adds a task (`curl -s -X POST -H 'Content-Type: application/json' -d '{"title":"Test"}' http://127.0.0.1:8765/api/tasks`), and `python3 -m tinytodo list` then shows it. Ctrl+C stops the server cleanly. The test command passes.

### Chunk 7 — Web page UI

**Status:** DONE

**Goal:** A single, simple page at `http://127.0.0.1:8765/` that does everything the command line does, using the Chunk 6 API.

- [x] Add `tinytodo/static/index.html`: one file with its HTML, CSS and plain JavaScript inline. `GET /` serves it as `text/html; charset=utf-8`. Any other non-API path returns 404.
- [x] The page shows the task list: a checkbox, the id, the title, the due date (if any) and a **Delete** button on each row. Titles are inserted as text, never as HTML, so a title like `<b>hi</b>` shows literally.
- [x] Ticking the checkbox marks the task done. Done tasks are shown struck through and dimmed, with the checkbox ticked and disabled (un-doing is not supported, same as the CLI).
- [x] Overdue tasks are highlighted in red **and** carry the word "overdue", so the highlight doesn't rely on colour alone.
- [x] An add form at the top has a title box, an optional date picker (`<input type="date">`) and an **Add** button. Pressing Enter in the title box also adds. After adding, the form clears and the list refreshes.
- [x] A **Show overdue only** toggle filters the list in the page.
- [x] Empty states: `No tasks yet.`, and `No overdue tasks.` when the filter is on and nothing is late.
- [x] API errors (e.g. empty title) are shown as a visible message on the page, not only in the browser console.
- [x] The page is usable at phone width and with the keyboard alone (tab to each control, labels on inputs).
- [x] Tests in `tests/test_web.py`: `GET /` returns 200 HTML containing the add form; the page contains no `http://` or `https://` URLs (offline rule); unknown path returns 404.
- [x] Update `README.md`: how to start the page, with a one-line description of what it does.

**Acceptance:** Run `python3 -m tinytodo serve` and open `http://127.0.0.1:8765/`. Add a task with a due date of yesterday: it shows in red marked "overdue". Tick it: it turns struck through and stops being overdue. Delete it: it disappears. Add a task with the CLI and reload the page: it appears. The test command passes.

## Open questions / ideas

- Should `list` hide done tasks by default (with `--all` to show them)?
- An `undo`/`reopen` command to un-mark a done task?
- Editing a task's title (`edit <id> <new title>`)?
- Priorities — probably out of scope for "tiny".
- Colours in the **terminal** someday? (The web page in Chunk 7 has its own colours.) e.g. overdue tasks in red, done tasks dimmed. Open points: only when output is a terminal (`sys.stdout.isatty()`), respect the `NO_COLOR` environment variable, and whether to add a `--no-color` flag. Windows terminals may need extra care.
- Web UI extras, not planned yet: editing a title on the page, live refresh when the CLI changes the file (today you reload), a dark theme, opening the browser automatically on `serve`.
- Relative due dates (`--due tomorrow`, `--due +3d`)? Changing or clearing a due date on an existing task?
- Installing as a real `tinytodo` command (a `pyproject.toml` entry point) instead of `python3 -m tinytodo`.

## Progress log

<!-- LOG START -->
- 2026-12-01 16:45 — Chunk 1 DONE — storage module (data_path, load, save with atomic replace, StorageError on corrupt JSON) + tests; reviewer PASS (tests: 6 passed)
- 2026-12-01 16:52 — Chunk 2 DONE — tasks module (add_task, list_tasks, mark_done, delete_task, TaskNotFound; ids never reused) + tests; reviewer PASS (tests: 14 passed)
- 2026-12-01 16:55 — Chunk 3 DONE — argparse CLI (add/list/done/delete, errors to stderr exit 1), __main__.py, README; example session matches line for line; reviewer PASS (tests: 30 passed)
- 2026-12-01 17:03 — Chunk 4 DONE — optional "due" field, add_task(title, due), `add --due` before/after title, due shown in add/list, invalid date errors without saving, README; vision session unchanged; reviewer PASS (tests: 47 passed)
- 2026-12-01 17:27 — Chunk 5 DONE — overdue_tasks(today=None) (not done, due strictly before today, id order), `list --overdue` with `No overdue tasks.`, plain list unchanged, README; acceptance scenario verified; reviewer PASS (tests: 64 passed)
- 2026-12-01 17:38 — Chunk 6 DONE — tinytodo/web.py JSON API (GET/POST /api/tasks, POST /api/tasks/<id>/done, DELETE /api/tasks/<id>; JSON errors 400/404/415/500) on 127.0.0.1, `serve [--port N]` with Stopped./port-in-use handling, README Web API section; acceptance verified with curl + CLI; reviewer PASS (tests: 92 passed)
- 2026-12-01 17:49 — Chunk 7 DONE — tinytodo/static/index.html (inline HTML/CSS/JS: add form with date picker, rows with checkbox/id/title/due/Delete, done struck+disabled, overdue red + "overdue", overdue-only filter, empty states, on-page errors, phone/keyboard friendly), GET / serves it, README Web page section; acceptance verified in Chromium; reviewer PASS (tests: 96 passed)
<!-- LOG END -->
