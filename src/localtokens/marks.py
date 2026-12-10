"""Read and write `.localtokens-mark` in the working directory.

The file maps each harness name to the session ID and the key at the time
`localtokens --mark` ran (D-011, D-016).
"""

import os
from pathlib import Path

from pydantic import ValidationError

from localtokens.errors import MarkError
from localtokens.models import Key, MarkEntry, MarkFile

MARK_FILE_NAME = ".localtokens-mark"


def _read(path: Path) -> MarkFile | None:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as error:
        raise MarkError(f"Cannot read mark file {path}: {error}") from error
    try:
        return MarkFile.model_validate_json(text)
    except ValidationError as error:
        raise MarkError(f"Mark file {path} is not valid: {error}") from error


def _write(path: Path, marks: dict[str, MarkEntry]) -> None:
    temporary = path.with_name(f"{MARK_FILE_NAME}.{os.getpid()}.tmp")
    try:
        temporary.write_text(
            MarkFile(marks).model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        temporary.replace(path)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise MarkError(f"Cannot write mark file {path}: {error}") from error


def write_mark(cwd: Path, harness: str, session: str, key: Key) -> None:
    """Write or replace the mark of `harness`. Marks of other harnesses stay."""
    path = cwd / MARK_FILE_NAME
    existing = _read(path)
    marks = dict(existing.root) if existing is not None else {}
    marks[harness] = MarkEntry(session=session, key=key)
    _write(path, marks)


def clear_mark(cwd: Path, harness: str) -> None:
    """Remove the mark of `harness`. Marks of other harnesses stay.

    When no mark remains, the mark file is removed. A missing mark is an
    error: there is nothing to clear.
    """
    path = cwd / MARK_FILE_NAME
    existing = _read(path)
    if existing is None:
        raise MarkError(f"No mark file {path}: there is no {harness} mark to clear.")
    marks = dict(existing.root)
    if harness not in marks:
        raise MarkError(
            f"Mark file {path} has no mark for harness {harness!r} to clear."
        )
    del marks[harness]
    if marks:
        _write(path, marks)
        return
    try:
        path.unlink()
    except OSError as error:
        raise MarkError(f"Cannot remove mark file {path}: {error}") from error


def read_mark(cwd: Path, harness: str, session: str) -> Key:
    """Return the marked key of `harness`, which must be from `session`."""
    path = cwd / MARK_FILE_NAME
    marks = _read(path)
    if marks is None:
        raise MarkError(
            f"No mark file {path}. Run `localtokens --mark --harness={harness}` first."
        )
    entry = marks.root.get(harness)
    if entry is None:
        raise MarkError(
            f"Mark file {path} has no mark for harness {harness!r}. "
            f"Run `localtokens --mark --harness={harness}` first."
        )
    if entry.session != session:
        raise MarkError(
            f"The {harness} mark in {path} is from session {entry.session}, "
            f"but the running session is {session}."
        )
    return entry.key
