# localtokens

A CLI to determine how many tokens a `claude`, `codex`, or `agy` session has
used, with options to count only the tokens used before or after specific
points.

Run `localtokens` in the directory where the agent harness runs. `localtokens`
finds the session of the harness for that directory and prints the number of
tokens the session used.

## Usage

`localtokens` supports the `claude` harness. Exactly one `claude` session must
run in the current directory; in any other case `localtokens` prints an error
and exits with a non-zero status.

```sh
localtokens --harness=claude                # all tokens the session has used
localtokens --harness=claude --now          # print the current key (a line number)
localtokens --harness=claude --after=120    # tokens after key 120
localtokens --harness=claude --until=120    # tokens up to and including key 120
localtokens --harness=claude --mark         # record the current key
localtokens --harness=claude --after-mark   # tokens used since --mark
localtokens --harness=claude --until-mark   # tokens used up to --mark
```

- The number is the sum of input, cache write, cache read, and output tokens,
  with the tokens of subagents included.
- `--mark` writes `.localtokens-mark` in the current directory. A mark is
  valid only for the session that was running when `--mark` ran.
- On success, stdout holds only the number. Errors go to stderr. Exit status:
  `0` success, `1` error, `2` usage error.

## Development

```sh
uv sync
uv run pytest
uv run localtokens
```

- [docs/roadmap.md](docs/roadmap.md): the roadmap, with phase 1 in detail.
- [BuildLog.md](BuildLog.md): the session-by-session build log. Agents read
  [BuildLogGuidelines.md](BuildLogGuidelines.md) first.
