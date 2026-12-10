"""localtokens: count the tokens that a coding agent session has used."""

import sys


def main() -> None:
    from localtokens.cli import main as cli_main

    sys.exit(cli_main())
