"""Lock probes for harnesses that mark a running session with a lock file."""

import fcntl
import os
from pathlib import Path


def lock_is_held(path: Path) -> bool:
    """Return True if another process holds a `flock` lock on `path`.

    The probe takes a non-blocking shared lock and releases it at once
    (D-025). A lock file that no process holds is a file that an ended
    session left behind.
    """
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except FileNotFoundError:
        return False  # The session ended while localtokens listed the locks.
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        return False
    finally:
        os.close(descriptor)
