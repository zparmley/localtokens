"""The interface between `localtokens` and one coding agent harness."""

from typing import Protocol

from localtokens.errors import RangeError
from localtokens.models import Key, TokenUsage


class Harness(Protocol):
    """All harness-specific knowledge lives behind this protocol (D-005).

    An implementation is constructed with the working directory and resolves
    exactly one session for that directory, or raises `SessionError`.
    """

    name: str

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
