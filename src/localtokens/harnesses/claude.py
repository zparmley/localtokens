"""The `claude` (Claude Code) harness.

All file locations and formats here are internal to Claude Code and can
change. `docs/roadmap.md` records what was verified and when.

- Running sessions: `~/.claude/sessions/{pid}.json` with `pid`, `sessionId`,
  and `cwd`.
- Main session log: `~/.claude/projects/{encoded-cwd}/{session_id}.jsonl`.
- Subagent logs:
  `~/.claude/projects/{encoded-cwd}/{session_id}/subagents/agent-{id}.jsonl`.
"""

import json
import os
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from localtokens.errors import SessionError
from localtokens.harnesses.base import in_range, validate_session_id
from localtokens.harnesses.jsonl import MainLogClock, read_lines, read_timestamp
from localtokens.models import Key, TokenUsage


class _Usage(BaseModel):
    """The `message.usage` object of an assistant line."""

    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


class _Response(BaseModel):
    """One API response, after duplicate lines are merged."""

    line: int
    timestamp: datetime | None
    usage: _Usage
    model: str | None


def pid_is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _read_responses(path: Path) -> tuple[int, list[_Response], list[tuple[datetime, int]]]:
    """Read one log.

    Returns the number of complete lines, the API responses, and the
    `(timestamp, line_number)` of every line that has a timestamp.

    Claude Code writes one API response on more than one line (one line per
    content block), each with the same `message.id`. Each response counts one
    time, at its last line.
    """
    count = 0
    by_id: dict[str, _Response] = {}
    timestamps: list[tuple[datetime, int]] = []
    for number, record in read_lines(path):
        count = number
        timestamp = read_timestamp(record, path, number)
        if timestamp is not None:
            timestamps.append((timestamp, number))
        if record.get("type") != "assistant":
            continue
        message = record.get("message")
        if not isinstance(message, dict) or message.get("usage") is None:
            continue
        try:
            usage = _Usage.model_validate(message["usage"])
        except ValidationError as error:
            raise SessionError(
                f"Session log {path} line {number} has a usage object that "
                f"localtokens cannot read: {error}"
            ) from error
        message_id = message.get("id")
        response_id = message_id if isinstance(message_id, str) else f"line:{number}"
        model = message.get("model")
        by_id[response_id] = _Response(
            line=number,
            timestamp=timestamp,
            usage=usage,
            model=model if isinstance(model, str) else None,
        )
    return count, list(by_id.values()), timestamps


class ClaudeHarness:
    name = "claude"

    def __init__(
        self,
        cwd: Path,
        session: str | None = None,
        home: Path | None = None,
        is_running: Callable[[int], bool] = pid_is_running,
    ) -> None:
        self._cwd = cwd
        self._claude_dir = (home if home is not None else Path.home()) / ".claude"
        self._is_running = is_running
        self._selected = session is not None
        self._session_id = (
            validate_session_id(self.name, session)
            if session is not None
            else self._resolve_session_id()
        )
        self._log = self._resolve_log()

    @classmethod
    def session_from_process(
        cls,
        ancestors: list[int],
        environ: Mapping[str, str],
        home: Path | None = None,
    ) -> str | None:
        """Find the nearest parent process that has a claude session record.

        Claude Code writes `~/.claude/sessions/{pid}.json` for its own process
        and runs commands as child processes.
        """
        sessions_dir = (home if home is not None else Path.home()) / ".claude" / "sessions"
        for pid in ancestors:
            record_path = sessions_dir / f"{pid}.json"
            try:
                record = json.loads(record_path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as error:
                raise SessionError(
                    f"Cannot read claude session record {record_path}: {error!r}"
                ) from error
            session_id = record.get("sessionId") if isinstance(record, dict) else None
            if not isinstance(record, dict) or record.get("pid") != pid or not isinstance(session_id, str):
                raise SessionError(
                    f"Claude session record {record_path} does not name "
                    f"process {pid} and a session ID."
                )
            return session_id
        return None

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
        keyed.extend(self._subagent_responses(timestamps))
        return [
            TokenUsage(
                harness=self.name,
                key=key,
                input_tokens=response.usage.input_tokens,
                cache_read_tokens=response.usage.cache_read_input_tokens,
                cache_write_tokens=response.usage.cache_creation_input_tokens,
                output_tokens=response.usage.output_tokens,
                model=response.model,
            )
            for key, response in sorted(keyed, key=lambda pair: pair[0])
            if in_range(key, after, until)
        ]

    def _subagent_responses(
        self, main_timestamps: list[tuple[datetime, int]]
    ) -> list[tuple[Key, _Response]]:
        """Read the subagent logs and give each response a main-log key.

        D-017: the key is the line number of the last main-log line whose
        timestamp is earlier than or equal to the timestamp of the response.
        """
        subagents_dir = self._log.with_suffix("") / "subagents"
        logs = sorted(subagents_dir.glob("agent-*.jsonl"))
        if not logs:
            return []
        clock = MainLogClock(main_timestamps)
        keyed: list[tuple[Key, _Response]] = []
        for log in logs:
            _, responses, _ = _read_responses(log)
            for response in responses:
                if response.timestamp is None:
                    raise SessionError(
                        f"Subagent log {log} line {response.line} has token "
                        "usage but no timestamp, so localtokens cannot place "
                        "it in the session."
                    )
                keyed.append((clock.key_for(response.timestamp), response))
        return keyed

    def _resolve_session_id(self) -> str:
        sessions_dir = self._claude_dir / "sessions"
        target = os.path.realpath(self._cwd)
        found: dict[str, int] = {}
        for record_path in sorted(sessions_dir.glob("*.json")):
            try:
                record = json.loads(record_path.read_text(encoding="utf-8"))
                pid = record["pid"]
                session_id = record["sessionId"]
                cwd = record["cwd"]
            except FileNotFoundError:
                continue  # The session ended while localtokens listed the records.
            except (OSError, ValueError, KeyError, TypeError) as error:
                raise SessionError(
                    f"Cannot read claude session record {record_path}: {error!r}"
                ) from error
            if not (
                isinstance(pid, int)
                and isinstance(session_id, str)
                and isinstance(cwd, str)
            ):
                raise SessionError(
                    f"Claude session record {record_path} has fields of an "
                    "unexpected type."
                )
            if os.path.realpath(cwd) == target and self._is_running(pid):
                found[session_id] = pid
        if not found:
            raise SessionError(
                f"No running claude session found for {target} "
                f"(looked in {sessions_dir})."
            )
        if len(found) > 1:
            listing = ", ".join(
                f"{session_id} (pid {pid})" for session_id, pid in sorted(found.items())
            )
            raise SessionError(
                f"More than one running claude session found for {target}: "
                f"{listing}. Select one with --session=ID."
            )
        return next(iter(found))

    def _resolve_log(self) -> Path:
        # The log directory name is an encoding of the working directory.
        # Find the log by session ID instead, so that localtokens does not
        # depend on the encoding rules.
        projects_dir = self._claude_dir / "projects"
        logs = sorted(projects_dir.glob(f"*/{self._session_id}.jsonl"))
        if not logs and self._selected:
            raise SessionError(
                f"No claude session {self._session_id} found: no session log "
                f"in {projects_dir}."
            )
        if not logs:
            raise SessionError(
                f"Claude session {self._session_id} is running but has no "
                f"session log in {projects_dir} yet."
            )
        if len(logs) > 1:
            listing = ", ".join(str(log) for log in logs)
            raise SessionError(
                f"More than one session log found for claude session "
                f"{self._session_id}: {listing}."
            )
        return logs[0]
