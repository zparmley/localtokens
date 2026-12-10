"""The harness registry: `--harness` name -> implementation."""

from collections.abc import Callable
from pathlib import Path

from localtokens.errors import UnknownHarnessError
from localtokens.harnesses.base import Harness
from localtokens.harnesses.claude import ClaudeHarness
from localtokens.harnesses.codex import CodexHarness

HARNESSES: dict[str, Callable[[Path], Harness]] = {
    ClaudeHarness.name: ClaudeHarness,
    CodexHarness.name: CodexHarness,
}


def get_harness(name: str, cwd: Path) -> Harness:
    """Construct the harness `name` for the working directory `cwd`."""
    try:
        factory = HARNESSES[name]
    except KeyError:
        known = ", ".join(sorted(HARNESSES))
        raise UnknownHarnessError(
            f"Unknown harness {name!r}. Known harnesses: {known}."
        ) from None
    return factory(cwd)
