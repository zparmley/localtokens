"""The harness registry: `--harness` name -> implementation."""

from collections.abc import Callable
from pathlib import Path

from localtokens.errors import UnknownHarnessError
from localtokens.harnesses.agy import AgyHarness
from localtokens.harnesses.base import Harness
from localtokens.harnesses.claude import ClaudeHarness
from localtokens.harnesses.codex import CodexHarness

HARNESSES: dict[str, Callable[[Path], Harness]] = {
    AgyHarness.name: AgyHarness,
    ClaudeHarness.name: ClaudeHarness,
    CodexHarness.name: CodexHarness,
}


def require_known_harness(name: str) -> None:
    """Raise `UnknownHarnessError` unless `name` is a registered harness."""
    if name not in HARNESSES:
        known = ", ".join(sorted(HARNESSES))
        raise UnknownHarnessError(
            f"Unknown harness {name!r}. Known harnesses: {known}."
        )


def get_harness(name: str, cwd: Path) -> Harness:
    """Construct the harness `name` for the working directory `cwd`."""
    require_known_harness(name)
    return HARNESSES[name](cwd)
