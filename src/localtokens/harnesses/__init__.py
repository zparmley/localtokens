"""The harness registry: `--harness` name -> implementation."""

import os
from collections.abc import Callable
from pathlib import Path

from localtokens.errors import SessionError, UnknownHarnessError
from localtokens.harnesses.agy import AgyHarness
from localtokens.harnesses.base import Harness
from localtokens.harnesses.claude import ClaudeHarness
from localtokens.harnesses.codex import CodexHarness
from localtokens.processes import ancestor_pids

HARNESSES: dict[str, type[Harness]] = {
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


def get_harness(name: str, cwd: Path, session: str | None = None) -> Harness:
    """Construct the harness `name` for the working directory `cwd`.

    With `session`, the harness selects that session; without, the one
    session that runs in `cwd`.
    """
    require_known_harness(name)
    return HARNESSES[name](cwd, session)


def auto_select() -> tuple[str, str]:
    """Return the `(harness, session)` that started this process.

    Each harness looks for its own link from this process to a running
    session. Exactly one harness must find a link.
    """
    ancestors = ancestor_pids()
    links = {
        name: session
        for name, harness in HARNESSES.items()
        if (session := harness.session_from_process(ancestors, os.environ)) is not None
    }
    if not links:
        raise SessionError(
            "Cannot link this process to a running harness session: no "
            f"{', '.join(sorted(HARNESSES))} session started it."
        )
    if len(links) > 1:
        listing = ", ".join(f"{name} {session}" for name, session in sorted(links.items()))
        raise SessionError(
            f"This process links to more than one harness session: {listing}. "
            "Select one with --harness and --session."
        )
    return next(iter(links.items()))
