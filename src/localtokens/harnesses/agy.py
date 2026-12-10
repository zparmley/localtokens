"""The `agy` (Antigravity CLI) harness.

All file locations and formats here are internal to `agy` and can change.
`docs/roadmap.md` records what was verified and when.

- Data directory: `~/.gemini/antigravity-cli/`.
- Running conversations: `presence/{conversation_id}.lock`. The `agy` process
  holds a `flock` lock on the file while the conversation is open. The file
  stays after the conversation ends.
- Conversation index: `conversation_summaries.db` (SQLite), table
  `conversation_summaries`, with `conversation_id`, `workspace_uris` (a JSON
  list of `file://` URIs), and `parent_conversation_id`.
- Conversation data: `conversations/{conversation_id}.db` (SQLite). Table
  `steps` has one row per step, with `idx` (0-based) and `metadata` (a
  protobuf message). Field 9 of the metadata is the model usage of the API
  response that produced the step.
"""

import json
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from localtokens.errors import SessionError
from localtokens.harnesses.base import in_range
from localtokens.harnesses.locks import lock_is_held
from localtokens.harnesses.protobuf import (
    LENGTH_DELIMITED,
    VARINT,
    ProtobufError,
    read_fields,
)
from localtokens.models import Key, TokenUsage

# Field numbers, read from the message descriptor in the agy 1.5.26 binary.
_STEP_METADATA_MODEL_USAGE = 9
_USAGE_TOKEN_FIELDS = {
    2: "input_tokens",
    3: "output_tokens",  # thinking (9) plus response (10) output tokens
    4: "cache_write_tokens",
    5: "cache_read_tokens",
}


def _connect(path: Path) -> sqlite3.Connection:
    """Open a SQLite database read-only.

    `mode=ro` (not `immutable=1`) lets SQLite read the write-ahead log, which
    holds the newest steps of a running conversation.
    """
    if not path.is_file():
        raise SessionError(f"Agy database {path} does not exist.")
    try:
        return sqlite3.connect(f"file:{quote(str(path))}?mode=ro", uri=True)
    except sqlite3.Error as error:
        raise SessionError(f"Cannot open agy database {path}: {error}") from error


def _usage_tokens(metadata: bytes) -> int | None:
    """Return the token count in a step's metadata, or None if it has none."""
    tokens: int | None = None
    for number, wire_type, value in read_fields(metadata):
        if number != _STEP_METADATA_MODEL_USAGE or wire_type != LENGTH_DELIMITED:
            continue
        assert isinstance(value, bytes)
        tokens = tokens or 0
        for usage_number, usage_wire_type, usage_value in read_fields(value):
            if usage_number in _USAGE_TOKEN_FIELDS and usage_wire_type == VARINT:
                assert isinstance(usage_value, int)
                tokens += usage_value
    return tokens


class AgyHarness:
    name = "agy"

    def __init__(
        self,
        cwd: Path,
        home: Path | None = None,
        is_locked: Callable[[Path], bool] = lock_is_held,
    ) -> None:
        self._cwd = cwd
        self._agy_dir = (
            (home if home is not None else Path.home()) / ".gemini" / "antigravity-cli"
        )
        self._index = self._agy_dir / "conversation_summaries.db"
        self._is_locked = is_locked
        self._session_id = self._resolve_session_id()
        self._database = self._agy_dir / "conversations" / f"{self._session_id}.db"
        if not self._database.is_file():
            raise SessionError(
                f"Agy conversation {self._session_id} is running but has no "
                f"database {self._database} yet."
            )
        self._refuse_child_conversations()

    def get_session_id(self) -> str:
        return self._session_id

    def get_now(self) -> Key:
        rows = self._query(self._database, "SELECT max(idx) FROM steps")
        now = rows[0][0]
        if now is None:
            raise SessionError(
                f"Agy conversation {self._session_id} has no steps yet, so it "
                "has no current key."
            )
        return now

    def get_token_usages(
        self, after: Key | None = None, until: Key | None = None
    ) -> list[TokenUsage]:
        rows = self._query(
            self._database,
            "SELECT idx, metadata FROM steps WHERE metadata IS NOT NULL ORDER BY idx",
        )
        usages: list[TokenUsage] = []
        for key, metadata in rows:
            if not in_range(key, after, until):
                continue
            try:
                tokens = _usage_tokens(metadata)
            except ProtobufError as error:
                raise SessionError(
                    f"Agy database {self._database} step {key} has metadata "
                    f"that localtokens cannot read: {error}"
                ) from error
            if tokens is not None:
                usages.append(TokenUsage(harness=self.name, key=key, tokens=tokens))
        return usages

    def _query(self, path: Path, sql: str, parameters: tuple = ()) -> list[tuple]:
        try:
            with closing(_connect(path)) as connection:
                return connection.execute(sql, parameters).fetchall()
        except sqlite3.Error as error:
            raise SessionError(f"Cannot read agy database {path}: {error}") from error

    def _workspaces(self, conversation_id: str, raw: str) -> set[str]:
        try:
            uris = json.loads(raw)
            if not isinstance(uris, list) or not all(isinstance(uri, str) for uri in uris):
                raise ValueError("not a list of strings")
        except ValueError as error:
            raise SessionError(
                f"Agy conversation {conversation_id} has workspace_uris that "
                f"localtokens cannot read: {raw!r} ({error})"
            ) from error
        workspaces = set()
        for uri in uris:
            parsed = urlparse(uri)
            if parsed.scheme != "file":
                raise SessionError(
                    f"Agy conversation {conversation_id} has a workspace that "
                    f"is not a file URI: {uri!r}"
                )
            workspaces.add(os.path.realpath(unquote(parsed.path)))
        return workspaces

    def _resolve_session_id(self) -> str:
        presence_dir = self._agy_dir / "presence"
        target = os.path.realpath(self._cwd)
        found: list[str] = []
        for lock in sorted(presence_dir.glob("*.lock")):
            if lock.name.startswith(".") or not self._is_locked(lock):
                continue
            conversation_id = lock.name.removesuffix(".lock")
            rows = self._query(
                self._index,
                "SELECT workspace_uris, parent_conversation_id "
                "FROM conversation_summaries WHERE conversation_id = ?",
                (conversation_id,),
            )
            if not rows:
                raise SessionError(
                    f"Agy conversation {conversation_id} is running but is not "
                    f"in {self._index} yet, so localtokens cannot tell which "
                    "directory it runs in."
                )
            workspace_uris, parent = rows[0]
            if parent:
                continue  # A child conversation; it belongs to its parent.
            if target in self._workspaces(conversation_id, workspace_uris):
                found.append(conversation_id)
        if not found:
            raise SessionError(
                f"No running agy session found for {target} "
                f"(looked in {presence_dir})."
            )
        if len(found) > 1:
            raise SessionError(
                f"More than one running agy session found for {target}: "
                f"{', '.join(found)}."
            )
        return found[0]

    def _refuse_child_conversations(self) -> None:
        """Fail if the session started child conversations (subagents).

        The tokens of child conversations must count (D-013), but their
        format is not verified, so localtokens cannot count them yet.
        """
        rows = self._query(
            self._index,
            "SELECT conversation_id FROM conversation_summaries "
            "WHERE parent_conversation_id = ? ORDER BY conversation_id",
            (self._session_id,),
        )
        if rows:
            listing = ", ".join(row[0] for row in rows)
            raise SessionError(
                f"Agy conversation {self._session_id} has child conversations "
                f"({listing}). localtokens cannot count the tokens of agy "
                "child conversations yet."
            )
