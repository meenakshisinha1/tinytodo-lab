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

## Tests

```bash
python3 -m unittest discover -s tests -v
```
