"""The `localtokens` command line interface."""

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter
from cyclopts.exceptions import CycloptsError

from localtokens.errors import LocalTokensError
from localtokens.harnesses import get_harness, require_known_harness
from localtokens.harnesses.base import validate_range
from localtokens.marks import clear_mark, read_mark, write_mark

EXIT_ERROR = 1
EXIT_USAGE = 2


class UsageError(Exception):
    """A combination of flags that `localtokens` does not accept."""


app = App(
    name="localtokens",
    help="Print how many tokens the agent session in this directory has used.",
    version_flags=[],
)

Flag = Annotated[bool, Parameter(negative="")]


@app.default
def count(
    *,
    harness: str,
    after: int | None = None,
    until: int | None = None,
    after_mark: Flag = False,
    until_mark: Flag = False,
    now: Flag = False,
    mark: Flag = False,
    clear_mark_: Annotated[bool, Parameter(name="--clear-mark", negative="")] = False,
) -> None:
    """Print the number of tokens the session has used.

    Parameters
    ----------
    harness
        The agent harness that runs in this directory: agy, claude, or
        codex.
    after
        Count only tokens after this key (the key itself is not included).
    until
        Count only tokens up to and including this key.
    after_mark
        Like --after, with the key that --mark recorded.
    until_mark
        Like --until, with the key that --mark recorded.
    now
        Print the current key of the session, and count nothing.
    mark
        Record the current key in .localtokens-mark, and count nothing.
    clear_mark_
        Remove the mark of the harness from .localtokens-mark. This does not
        need a running session.
    """
    range_flags = {
        "--after": after is not None,
        "--until": until is not None,
        "--after-mark": after_mark,
        "--until-mark": until_mark,
    }
    used_range_flags = [flag for flag, used in range_flags.items() if used]
    actions = {"--now": now, "--mark": mark, "--clear-mark": clear_mark_}
    used_actions = [flag for flag, used in actions.items() if used]
    if len(used_actions) > 1:
        raise UsageError(f"{' and '.join(used_actions)} cannot be combined.")
    if used_actions and used_range_flags:
        raise UsageError(
            f"{used_actions[0]} cannot be combined with "
            f"{', '.join(used_range_flags)}."
        )
    if after is not None and after_mark:
        raise UsageError("--after cannot be combined with --after-mark.")
    if until is not None and until_mark:
        raise UsageError("--until cannot be combined with --until-mark.")
    if after_mark and until_mark:
        raise UsageError(
            "--after-mark cannot be combined with --until-mark: the range is empty."
        )

    cwd = Path.cwd()
    if clear_mark_:
        require_known_harness(harness)
        clear_mark(cwd, harness)
        return
    session = get_harness(harness, cwd)

    if now:
        print(session.get_now())
        return
    if mark:
        write_mark(cwd, harness, session.get_session_id(), session.get_now())
        return

    if after_mark:
        after = read_mark(cwd, harness, session.get_session_id())
    if until_mark:
        until = read_mark(cwd, harness, session.get_session_id())
    validate_range(after, until, session.get_now())
    usages = session.get_token_usages(after=after, until=until)
    print(sum(usage.tokens for usage in usages))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the exit status."""
    try:
        app(argv, exit_on_error=False, print_error=False)
    except SystemExit as exit_request:
        # cyclopts exits after it runs a command or prints the help.
        code = exit_request.code
        return code if isinstance(code, int) else EXIT_ERROR if code else 0
    except (CycloptsError, UsageError) as error:
        print(f"localtokens: usage error: {error}", file=sys.stderr)
        return EXIT_USAGE
    except LocalTokensError as error:
        print(f"localtokens: error: {error}", file=sys.stderr)
        return EXIT_ERROR
    return 0
