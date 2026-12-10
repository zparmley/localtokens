"""The `localtokens` command line interface."""

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter
from cyclopts.exceptions import CycloptsError

from localtokens.errors import LocalTokensError
from localtokens.harnesses import auto_select, get_harness, require_known_harness
from localtokens.harnesses.base import validate_range
from localtokens.marks import clear_mark, read_mark, write_mark
from localtokens.models import CATEGORIES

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
    harness: str | None = None,
    session: str | None = None,
    auto_select_by_pid: Flag = False,
    after: int | None = None,
    until: int | None = None,
    after_mark: Flag = False,
    until_mark: Flag = False,
    now: Flag = False,
    mark: Flag = False,
    clear_mark_: Annotated[bool, Parameter(name="--clear-mark", negative="")] = False,
    breakdown: Flag = False,
) -> None:
    """Print the number of tokens the session has used.

    Parameters
    ----------
    harness
        The agent harness: agy, claude, or codex. Required, unless
        --auto-select-by-pid is used. Without --session, exactly one session
        of the harness must run in this directory.
    session
        The ID of the session to count. The session can be ended, and can be
        from another directory.
    auto_select_by_pid
        Select the harness and the session that started this command. Use
        this when the harness itself runs localtokens.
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
    breakdown
        Print the count in categories as one JSON object with the keys
        input, cache_read, cache_write, output, and total.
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
    if used_actions and breakdown:
        raise UsageError(f"{used_actions[0]} cannot be combined with --breakdown.")
    if after is not None and after_mark:
        raise UsageError("--after cannot be combined with --after-mark.")
    if until is not None and until_mark:
        raise UsageError("--until cannot be combined with --until-mark.")
    if after_mark and until_mark:
        raise UsageError(
            "--after-mark cannot be combined with --until-mark: the range is empty."
        )

    if auto_select_by_pid and (harness is not None or session is not None):
        raise UsageError(
            "--auto-select-by-pid cannot be combined with --harness or --session."
        )
    if not auto_select_by_pid and harness is None:
        raise UsageError("--harness is required, unless --auto-select-by-pid is used.")
    if session is not None and clear_mark_:
        raise UsageError("--session cannot be combined with --clear-mark.")

    cwd = Path.cwd()
    if auto_select_by_pid:
        harness, session = auto_select()
    assert harness is not None
    if clear_mark_:
        require_known_harness(harness)
        clear_mark(cwd, harness)
        return
    resolved = get_harness(harness, cwd, session)

    if now:
        print(resolved.get_now())
        return
    if mark:
        write_mark(cwd, harness, resolved.get_session_id(), resolved.get_now())
        return

    if after_mark:
        after = read_mark(cwd, harness, resolved.get_session_id())
    if until_mark:
        until = read_mark(cwd, harness, resolved.get_session_id())
    validate_range(after, until, resolved.get_now())
    usages = resolved.get_token_usages(after=after, until=until)
    total = sum(usage.tokens for usage in usages)
    if not breakdown:
        print(total)
        return
    counts = {
        name: sum(usage.category(name) for usage in usages) for name in CATEGORIES
    }
    print(json.dumps(counts | {"total": total}))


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
