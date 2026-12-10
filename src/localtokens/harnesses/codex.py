"""The `codex` (Codex CLI) harness.

All file locations and formats here are internal to Codex and can change.
`docs/roadmap.md` records what was verified and when.

- Running threads: `~/.codex/thread-writer-locks/{thread_id}.lock`. The Codex
  app server holds a `flock` lock on the file while the thread is open.
- Thread logs: `~/.codex/sessions/{YYYY}/{MM}/{DD}/rollout-{time}-{thread_id}.jsonl`.
  The first line is a `session_meta` record with `id`, `session_id`, `cwd`,
  and, for a thread that another thread started, `parent_thread_id`.
- Token usage: one `token_usage_record` line per API response.
"""

import fcntl
import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from localtokens.errors import SessionError
from localtokens.harnesses.base import in_range
from localtokens.harnesses.jsonl import MainLogClock, read_lines, read_timestamp
from localtokens.models import Key, TokenUsage


class _Usage(BaseModel):
    """The `payload.usage` object of a `token_usage_record` line.

    `total_tokens` is `input_tokens + output_tokens`. Cached input tokens are
    a part of `input_tokens`, and reasoning tokens are a part of
    `output_tokens`, so `total_tokens` is the sum of all tokens (D-013).
    """

    total_tokens: int


class _UsageRecord(BaseModel):
    """The payload of a `token_usage_record` line."""

    usage: _Usage
    model: str | None = None


class _Meta(BaseModel):
    """The payload of the `session_meta` line of a thread log."""

    id: str
    session_id: str
    cwd: str
    parent_thread_id: str | None = None


class _Response(BaseModel):
    line: int
    timestamp: datetime | None
    tokens: int
    model: str | None


def lock_is_held(path: Path) -> bool:
    """Return True if another process holds a `flock` lock on `path`."""
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except FileNotFoundError:
        return False  # The thread ended while localtokens listed the locks.
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        return False
    finally:
        os.close(descriptor)


def _read_meta(log: Path) -> _Meta:
    """Read the `session_meta` record, which is the first line of a log."""
    record: dict[str, Any] | None = None
    for _, record in read_lines(log):
        break
    if record is None:
        raise SessionError(f"Codex thread log {log} has no complete line yet.")
    if record.get("type") != "session_meta":
        raise SessionError(
            f"Codex thread log {log} does not start with a session_meta record."
        )
    try:
        return _Meta.model_validate(record.get("payload"))
    except ValidationError as error:
        raise SessionError(
            f"Codex thread log {log} has a session_meta record that "
            f"localtokens cannot read: {error}"
        ) from error


def _read_responses(path: Path) -> tuple[int, list[_Response], list[tuple[datetime, int]]]:
    """Read one thread log.

    Returns the number of complete lines, the API responses, and the
    `(timestamp, line_number)` of every line that has a timestamp.
    """
    count = 0
    responses: list[_Response] = []
    timestamps: list[tuple[datetime, int]] = []
    for number, record in read_lines(path):
        count = number
        timestamp = read_timestamp(record, path, number)
        if timestamp is not None:
            timestamps.append((timestamp, number))
        if record.get("type") != "token_usage_record":
            continue
        try:
            usage_record = _UsageRecord.model_validate(record.get("payload"))
        except ValidationError as error:
            raise SessionError(
                f"Session log {path} line {number} has a token_usage_record "
                f"that localtokens cannot read: {error}"
            ) from error
        responses.append(
            _Response(
                line=number,
                timestamp=timestamp,
                tokens=usage_record.usage.total_tokens,
                model=usage_record.model,
            )
        )
    return count, responses, timestamps


class CodexHarness:
    name = "codex"

    def __init__(
        self,
        cwd: Path,
        home: Path | None = None,
        is_locked: Callable[[Path], bool] = lock_is_held,
    ) -> None:
        self._cwd = cwd
        self._codex_dir = (home if home is not None else Path.home()) / ".codex"
        self._is_locked = is_locked
        self._session_id, self._log = self._resolve_session()

    def get_session_id(self) -> str:
        return self._session_id

    def get_now(self) -> Key:
        count, _, _ = _read_responses(self._log)
        return count

    def get_token_usages(
        self, after: Key | None = None, until: Key | None = None
    ) -> list[TokenUsage]:
        _, responses, timestamps = _read_responses(self._log)
        keyed = [(response.line, response) for response in responses]
        keyed.extend(self._child_thread_responses(timestamps))
        return [
            TokenUsage(
                harness=self.name, key=key, tokens=response.tokens, model=response.model
            )
            for key, response in sorted(keyed, key=lambda pair: pair[0])
            if in_range(key, after, until)
        ]

    def _all_logs(self) -> list[Path]:
        return sorted((self._codex_dir / "sessions").glob("*/*/*/rollout-*.jsonl"))

    def _child_thread_responses(
        self, main_timestamps: list[tuple[datetime, int]]
    ) -> list[tuple[Key, _Response]]:
        """Read the logs of the threads that the session started (subagents).

        A child thread has its own log. Its `session_meta` has the
        `session_id` of the session and a different `id`. Each response gets a
        main-log key by timestamp (D-017).
        """
        clock = MainLogClock(main_timestamps)
        keyed: list[tuple[Key, _Response]] = []
        for log in self._all_logs():
            if log == self._log:
                continue
            meta = _read_meta(log)
            if meta.session_id != self._session_id:
                continue
            _, responses, _ = _read_responses(log)
            for response in responses:
                if response.timestamp is None:
                    raise SessionError(
                        f"Codex thread log {log} line {response.line} has "
                        "token usage but no timestamp, so localtokens cannot "
                        "place it in the session."
                    )
                keyed.append((clock.key_for(response.timestamp), response))
        return keyed

    def _find_log(self, thread_id: str) -> Path:
        sessions_dir = self._codex_dir / "sessions"
        logs = sorted(sessions_dir.glob(f"*/*/*/rollout-*-{thread_id}.jsonl"))
        if not logs:
            raise SessionError(
                f"Codex thread {thread_id} is running but has no log in "
                f"{sessions_dir} yet, so localtokens cannot tell which "
                "directory it runs in."
            )
        if len(logs) > 1:
            listing = ", ".join(str(log) for log in logs)
            raise SessionError(
                f"More than one log found for codex thread {thread_id}: {listing}."
            )
        return logs[0]

    def _resolve_session(self) -> tuple[str, Path]:
        locks_dir = self._codex_dir / "thread-writer-locks"
        target = os.path.realpath(self._cwd)
        found: dict[str, Path] = {}
        for lock in sorted(locks_dir.glob("*.lock")):
            if lock.name.startswith(".") or not self._is_locked(lock):
                continue
            thread_id = lock.name.removesuffix(".lock")
            log = self._find_log(thread_id)
            meta = _read_meta(log)
            if meta.id != thread_id:
                raise SessionError(
                    f"Codex thread log {log} is for thread {meta.id}, not "
                    f"{thread_id}."
                )
            if meta.parent_thread_id is not None:
                continue  # A child thread; it counts through its session.
            if os.path.realpath(meta.cwd) == target:
                found[thread_id] = log
        if not found:
            raise SessionError(
                f"No running codex session found for {target} "
                f"(looked in {locks_dir})."
            )
        if len(found) > 1:
            listing = ", ".join(sorted(found))
            raise SessionError(
                f"More than one running codex session found for {target}: {listing}."
            )
        return next(iter(found.items()))
