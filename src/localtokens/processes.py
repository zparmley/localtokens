"""The parent processes of `localtokens`, for `--auto-select-by-pid`."""

import os
import subprocess

from localtokens.errors import SessionError


def _parent_pid(pid: int) -> int | None:
    try:
        result = subprocess.run(
            ["ps", "-o", "ppid=", "-p", str(pid)],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise SessionError(f"Cannot run `ps` to find parent processes: {error}") from error
    text = result.stdout.strip()
    if result.returncode != 0 or not text:
        return None  # The process ended.
    try:
        return int(text)
    except ValueError:
        raise SessionError(
            f"`ps` gave a parent process ID that is not a number: {text!r}"
        ) from None


def ancestor_pids() -> list[int]:
    """Return the process IDs above `localtokens`, nearest parent first.

    The list stops before process 1.
    """
    ancestors: list[int] = []
    pid: int | None = os.getppid()
    while pid is not None and pid > 1 and pid not in ancestors:
        ancestors.append(pid)
        pid = _parent_pid(pid)
    return ancestors
