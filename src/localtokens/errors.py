"""Errors that `localtokens` reports to the user.

Every error here ends the command with exit status 1. `localtokens` has no
fallback behaviors (D-004): when a request cannot be done exactly, raise.
"""


class LocalTokensError(Exception):
    """Base class for all errors that `localtokens` reports."""


class UnknownHarnessError(LocalTokensError):
    """The `--harness` name is not registered."""


class SessionError(LocalTokensError):
    """The harness cannot resolve exactly one session, or cannot read it."""


class RangeError(LocalTokensError):
    """The `--after` / `--until` range is not valid for the session."""


class MarkError(LocalTokensError):
    """The mark file is missing, not valid, or does not fit the session."""
