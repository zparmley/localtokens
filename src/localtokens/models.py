"""Data models shared by the CLI, the mark file, and the harnesses."""

from pydantic import BaseModel, ConfigDict, Field, RootModel

# A key identifies a point in a session. `Harness.get_now()` returns the key
# for the current end of the session. For line-based session logs the key is a
# 1-based line number. Keep all uses behind this alias: a later harness can
# need a wider type.
type Key = int


# The four token categories, in the order that the CLI prints them. The
# categories do not overlap: their sum is the total of a usage.
CATEGORIES = ("input", "cache_read", "cache_write", "output")


class TokenUsage(BaseModel):
    """One token spend in a session, in four categories that do not overlap.

    - `input_tokens`: input that was not read from a cache and not written to
      a cache.
    - `cache_read_tokens`: input read from a cache.
    - `cache_write_tokens`: input written to a cache.
    - `output_tokens`: all output, with thinking or reasoning tokens included.
    """

    model_config = ConfigDict(frozen=True)

    harness: str
    key: Key
    input_tokens: int = Field(ge=0)
    cache_read_tokens: int = Field(ge=0)
    cache_write_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost: float | None = None
    model: str | None = None

    @property
    def tokens(self) -> int:
        """The total: the sum of the four categories."""
        return (
            self.input_tokens
            + self.cache_read_tokens
            + self.cache_write_tokens
            + self.output_tokens
        )

    def category(self, name: str) -> int:
        """Return the token count of one of `CATEGORIES`."""
        return getattr(self, f"{name}_tokens")


class MarkEntry(BaseModel):
    """The mark of one harness: the session and the key when `--mark` ran."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    session: str
    key: Key


class MarkFile(RootModel[dict[str, MarkEntry]]):
    """The contents of `.localtokens-mark`: harness name -> mark."""
