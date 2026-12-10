"""The interface between `localtokens` and one coding agent harness."""

import re
from collections.abc import Mapping
from typing import Protocol

from localtokens.errors import RangeError, SessionError
from localtokens.models import Key, TokenUsage


class Harness(Protocol):
    """All harness-specific knowledge lives behind this protocol (D-005).

    An implementation is constructed with the working directory and,
    optionally, a session ID.

    - Without a session ID, it resolves the one session of the harness that
      runs in the working directory, or raises `SessionError`.
    - With a session ID (`--session`), it selects that session if it exists,
      running or not, in any directory, or raises `SessionError`.
    """

    name: str

    @classmethod
    def session_from_process(
        cls, ancestors: list[int], environ: Mapping[str, str]
    ) -> str | None:
        """Return the ID of the session that started this process, if any.

        `ancestors` are the parent process IDs, nearest first. Return None if
        this harness did not start the process. Used by
        `--auto-select-by-pid`.
        """
        ...

    def get_session_id(self) -> str:
        """Return the ID of the resolved session."""
        ...

    def get_now(self) -> Key:
        """Return the key for the current end of the session."""
        ...

    def get_token_usages(
        self, after: Key | None = None, until: Key | None = None
    ) -> list[TokenUsage]:
        """Return the token spends with `after < key <= until`."""
        ...


_SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


def validate_session_id(harness: str, session: str) -> str:
    """Return `session`, or raise if it cannot be a session ID.

    Session IDs become parts of file names and glob patterns.
    """
    if not _SESSION_ID.fullmatch(session):
        raise SessionError(f"{session!r} is not a valid {harness} session ID.")
    return session


def validate_range(after: Key | None, until: Key | None, now: Key) -> None:
    """Raise `RangeError` unless the range is valid for a session at `now`."""
    for flag, key in (("--after", after), ("--until", until)):
        if key is None:
            continue
        if key < 0:
            raise RangeError(f"{flag} key {key} is negative.")
        if key > now:
            raise RangeError(
                f"{flag} key {key} is past the end of the session (now: {now})."
            )
    if after is not None and until is not None and after >= until:
        raise RangeError(
            f"Empty range: --after key {after} is not before --until key {until}."
        )


def in_range(key: Key, after: Key | None, until: Key | None) -> bool:
    """`--after` excludes its key; `--until` includes its key (D-010)."""
    return (after is None or key > after) and (until is None or key <= until)
