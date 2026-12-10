# localtokens

A CLI that prints how many tokens a `claude`, `codex`, or `agy` session has
used, with options to count only the tokens before or after a specific point.

Run `localtokens` in the directory where the agent harness runs. `localtokens`
finds the running session of that harness for the directory and prints one
number.

```console
$ localtokens --harness=claude
1862101
```

## Install

Requires Python 3.12 or later and [uv](https://docs.astral.sh/uv/). macOS and
Linux only (`localtokens` uses `flock`); it is tested on macOS.

```sh
# From a clone of this repository:
uv tool install .

# Or directly from GitHub:
uv tool install git+https://github.com/zparmley/localtokens
```

## Usage

The harnesses are `claude` (Claude Code), `codex` (Codex CLI), and `agy`
(Antigravity CLI). Every command below works for each harness. `--harness` is
required, unless `--auto-select-by-pid` is used.

```sh
localtokens --harness=claude                # all tokens the session has used
localtokens --harness=claude --after=120    # tokens after key 120
localtokens --harness=claude --until=120    # tokens up to and including key 120
localtokens --harness=claude --after=100 --until=120
localtokens --harness=claude --breakdown    # the count in four categories

localtokens --harness=claude --now          # print the current key
localtokens --harness=claude --mark         # record the current key
localtokens --harness=claude --after-mark   # tokens used since --mark
localtokens --harness=claude --until-mark   # tokens used up to --mark
localtokens --harness=claude --clear-mark   # remove the recorded mark
```

A typical use: run `--mark`, do some work in the agent, then run
`--after-mark` to see what that work cost.

### Which session

There are three ways to select the session. Every other flag works with each
of them.

```sh
localtokens --harness=claude                 # the one session in this directory
localtokens --harness=claude --session=ID    # the session with this ID
localtokens --auto-select-by-pid             # the session that runs this command
```

- `--harness=NAME` alone: exactly one session of the harness must run in the
  current directory. With none, `localtokens` fails. With more than one,
  `localtokens` fails and lists the session IDs.
- `--session=ID`: selects that session if it exists. The session can be ended
  and can be from another directory.
- `--auto-select-by-pid`: for when the harness itself runs `localtokens` (for
  example, an agent that reports its own token use). `localtokens` links its
  own process to the session that started it, and selects that harness and
  session, also when other sessions run in the same directory.
  - `claude`: the nearest parent process that is a Claude Code session.
  - `codex`: the thread in `$CODEX_THREAD_ID`.
  - `agy`: the conversation in `$ANTIGRAVITY_CONVERSATION_ID`.

### Keys and ranges

A key is a point in a session. `--now` prints the key for the current end of
the session.

- For `claude` and `codex`, a key is a 1-based line number of the session log.
- For `agy`, a key is a 0-based step index.
- `--after=N` counts everything after key `N`, not including `N`.
- `--until=N` counts everything up to and including key `N`.
- So `--until=N` plus `--after=N` is always the total.

### Marks

`--mark` writes `.localtokens-mark` in the current directory. The file holds
one mark per harness: the session ID and the key at the time `--mark` ran.

- A mark is valid only for the session that was running when `--mark` ran.
  `--after-mark` and `--until-mark` fail for any other session.
- `--clear-mark` removes the mark of one harness. It does not need a running
  session. When no mark remains, it removes the file.

### What the number includes

The number is the sum of all tokens the session used:

| Harness | Tokens counted per response |
|---|---|
| `claude` | input + cache write + cache read + output |
| `codex` | `total_tokens` (input + output; cached and reasoning tokens are already part of those) |
| `agy` | input + output + cache write + cache read |

Tokens of subagents count for `claude` (subagent logs) and `codex` (child
threads). A subagent's tokens are placed in a range by their timestamp.

### Breakdown

`--breakdown` prints the count in four categories and the total, as one JSON
object on one line. It works with every range flag.

```console
$ localtokens --harness=codex --breakdown
{"input": 24470, "cache_read": 464768, "cache_write": 0, "output": 2436, "total": 491674}
```

The categories do not overlap, so they add up to the total:

| Category | `claude` | `codex` | `agy` |
|---|---|---|---|
| `input` | `input_tokens` | `input_tokens` minus the two cache fields | `input_tokens` |
| `cache_read` | `cache_read_input_tokens` | `cached_input_tokens` | `cache_read_tokens` |
| `cache_write` | `cache_creation_input_tokens` | `cache_write_input_tokens` | `cache_write_tokens` |
| `output` | `output_tokens` | `output_tokens` | `output_tokens` |

`output` includes thinking or reasoning tokens for every harness.

### Output and errors

- The count commands and `--now` print one integer to stdout; with
  `--breakdown`, a count command prints one JSON object. `--mark` and
  `--clear-mark` print nothing.
- Errors go to stderr. Exit status: `0` success, `1` error, `2` usage error.
- `localtokens` is explicit, not implicit: it has no fallback behaviors. It
  fails when:
  - no session of the harness runs in the current directory, even if logs of
    ended sessions exist (use `--session=ID` for an ended session);
  - more than one session of the harness runs in the current directory (use
    `--session=ID`);
  - `--auto-select-by-pid` finds no link to a running session, or links to
    more than one harness;
  - a key is past the end of the session, or the range is empty;
  - a mark is missing or is from another session;
  - a log or database has a format that `localtokens` cannot read.

## Limits

- `localtokens` reads internal files of each harness (`~/.claude`, `~/.codex`,
  `~/.gemini/antigravity-cli`). These formats are not public and can change.
  The formats were verified on 2026-12-10 with `codex` 0.175.0 and `agy`
  1.5.26; see [docs/roadmap.md](docs/roadmap.md).
- `--auto-select-by-pid` is verified with real sessions only for `claude`.
  The `codex` and `agy` variables are named in their programs, but it is not
  verified that the harnesses set them for the commands that they run. If a
  variable is not set, `localtokens` fails.
- The directory must match exactly: `localtokens` does not find a session that
  runs in a parent or child directory. For `agy`, the directory is the
  workspace of the conversation.
- `$CLAUDE_CONFIG_DIR` and `$CODEX_HOME` are not read.
- `agy`: `localtokens` fails for a session that started child conversations
  (subagents); it cannot count them yet.
- `agy`: reading a session creates empty `-shm` and `-wal` files next to the
  `agy` SQLite databases, as any SQLite reader does.
- If `--mark` runs while a subagent works, `--after-mark` can miss the
  subagent tokens used between the mark and the next line of the main log.
- `cache_write` is verified with real data only for `claude`. No `codex` or
  `agy` session in the inspected data has cache write tokens.
- No cost output and no per-model filter yet.

## Development

```sh
uv sync
uv run pytest
uv run localtokens --harness=claude
```

- [docs/roadmap.md](docs/roadmap.md): the roadmap, the specification of each
  phase, and the verified facts about each harness's files.
- [BuildLog.md](BuildLog.md): the session-by-session build log. Agents read
  [BuildLogGuidelines.md](BuildLogGuidelines.md) first.
