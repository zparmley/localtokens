"""Data models shared by the CLI, the mark file, and the harnesses."""

from pydantic import BaseModel, ConfigDict, RootModel

# A key identifies a point in a session. `Harness.get_now()` returns the key
# for the current end of the session. For line-based session logs the key is a
# 1-based line number. Keep all uses behind this alias: a later harness can
# need a wider type.
type Key = int


class TokenUsage(BaseModel):
    """One token spend in a session."""

    model_config = ConfigDict(frozen=True)

    harness: str
    key: Key
    tokens: int
    cost: float | None = None
    model: str | None = None


class MarkEntry(BaseModel):
    """The mark of one harness: the session and the key when `--mark` ran."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    session: str
    key: Key


class MarkFile(RootModel[dict[str, MarkEntry]]):
    """The contents of `.localtokens-mark`: harness name -> mark."""
