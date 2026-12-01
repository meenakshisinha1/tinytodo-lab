"""Load and save the tinytodo JSON data file."""

import json
import os
import tempfile

ENV_VAR = "TINYTODO_FILE"
DEFAULT_FILENAME = "tinytodo.json"


class StorageError(Exception):
    """Raised when the data file exists but cannot be read as valid JSON."""


def data_path():
    """Return the data file path: $TINYTODO_FILE, else ./tinytodo.json."""
    env = os.environ.get(ENV_VAR)
    if env:
        return env
    return os.path.join(os.getcwd(), DEFAULT_FILENAME)


def _empty():
    return {"next_id": 1, "tasks": []}


def load(path=None):
    """Load the data file. Returns a fresh empty structure if it does not exist."""
    if path is None:
        path = data_path()
    if not os.path.exists(path):
        return _empty()
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except ValueError as exc:
        raise StorageError(
            "data file {!r} is not valid JSON ({}); fix or move it".format(path, exc)
        ) from exc


def save(data, path=None):
    """Write data as pretty JSON, atomically (temp file + os.replace)."""
    if path is None:
        path = data_path()
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(
        prefix=".tinytodo-", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise
