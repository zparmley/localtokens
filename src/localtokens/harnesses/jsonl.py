"""Helpers for harnesses that keep a session in JSONL log files."""

import bisect
import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from localtokens.errors import SessionError
from localtokens.models import Key


def read_lines(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    """Yield `(line_number, record)` for each complete line of a JSONL log.

    A last line with no newline is a line that the harness is still writing.
    That line does not exist yet: it gets no line number (D-020).
    """
    try:
        data = path.read_bytes()
    except OSError as error:
        raise SessionError(f"Cannot read session log {path}: {error}") from error
    # Split on the raw bytes: the unfinished last piece may end in the middle
    # of a multibyte UTF-8 character, so it is dropped before decoding.
    lines = data.split(b"\n")[:-1]
    for number, raw in enumerate(lines, start=1):
        try:
            line = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise SessionError(
                f"Session log {path} line {number} is not valid UTF-8: {error}"
            ) from error
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise SessionError(
                f"Session log {path} line {number} is not valid JSON: {error}"
            ) from error
        if not isinstance(record, dict):
            raise SessionError(
                f"Session log {path} line {number} is not a JSON object."
            )
        yield number, record


def read_timestamp(record: dict[str, Any], path: Path, number: int) -> datetime | None:
    """Return the `timestamp` of a log line, or None if the line has none."""
    raw = record.get("timestamp")
    if raw is None:
        return None
    try:
        return datetime.fromisoformat(raw)
    except (TypeError, ValueError) as error:
        raise SessionError(
            f"Session log {path} line {number} has a timestamp that is not "
            f"valid: {raw!r}"
        ) from error


class MainLogClock:
    """Gives a key in the main session log to a usage from another log.

    D-017: the key is the line number of the last main-log line whose
    timestamp is earlier than or equal to the timestamp of the usage. A usage
    earlier than every main-log line gets key 0 (D-022).
    """

    def __init__(self, timestamps: list[tuple[datetime, int]]) -> None:
        ordered = sorted(timestamps)
        self._times = [timestamp for timestamp, _ in ordered]
        self._last_line_until: list[int] = []
        highest = 0
        for _, line in ordered:
            highest = max(highest, line)
            self._last_line_until.append(highest)

    def key_for(self, timestamp: datetime) -> Key:
        index = bisect.bisect_right(self._times, timestamp)
        return self._last_line_until[index - 1] if index else 0
