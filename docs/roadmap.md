# localtokens Roadmap

This document is the plan for `localtokens`. Phase 1 is specified in detail.
Later phases are outlines. Decision IDs (`D-NNN`) and question IDs (`Q-NNN`)
refer to [BuildLog.md](../BuildLog.md).

## Principles

- **Explicit, not implicit (D-004)**: `localtokens` does exactly what the user
  says. If `localtokens` cannot do that, or the request is ambiguous,
  `localtokens` prints an error to stderr and exits with a non-zero status.
  `localtokens` has no fallback behaviors.
- **Harness-specific knowledge stays in the harness (D-005)**: The CLI, the
  mark file, and the counting code do not know log paths or log formats.
- **Pydantic models for data structures (D-003)**.
- **Script-friendly output (D-006)**: The default command prints one integer
  and a newline to stdout. Nothing else goes to stdout.

## Phases

| Phase | Goal | Status |
|---|---|---|
| 1 | Core architecture and the `claude` harness, end to end | Implemented; manual check open |
| 2 | The `codex` harness (completes User Story 1) | Implemented; manual check open |
| 3 | The `agy` harness | Implemented; child conversations open (Q-012) |
| 4 | Per-model features: `--model`, `list-models`, cost | Not started |

## Phase 1: Core Architecture and the `claude` Harness

### Status

Implemented on 2026-12-10 (`2026-12-10.4` entry in `BuildLog.md`). `uv run
pytest` passes. Open: the manual check in task 7.

### Goal

The contract of the CLI: in a directory where one `claude` session runs,
`localtokens --harness=claude` prints how many tokens that session used,
subagents included (D-013). These commands work:

```sh
localtokens --harness=claude                 # all tokens of the session
localtokens --harness=claude --after=120     # tokens after key 120
localtokens --harness=claude --until=120     # tokens up to and including key 120
localtokens --harness=claude --now           # print the current key
localtokens --harness=claude --mark          # record the current key
localtokens --harness=claude --after-mark    # tokens after the recorded mark
localtokens --harness=claude --until-mark    # tokens up to the recorded mark
```

The flag names are fixed by D-010: `--after` and `--until`, with the same two
words for the mark forms.

### Out of Scope for Phase 1

- The `codex` and `agy` harnesses.
- `--model`, `list-models`, and cost output. The data model carries `model` and
  `cost` from the start so that phase 4 needs no model change.
- Any output format other than one integer.

### Module Layout

```text
src/localtokens/
  __init__.py          # main() entry point; calls cli
  cli.py               # cyclopts app, exit codes, output
  models.py            # Key, TokenUsage, MarkEntry, MarkFile (Pydantic)
  errors.py            # LocalTokensError and subclasses
  marks.py             # read and write .localtokens-mark
  harnesses/
    __init__.py        # registry: name -> Harness; get_harness(name)
    base.py            # Harness protocol, validate_range(), in_range()
    claude.py          # ClaudeHarness
tests/
  conftest.py          # FakeClaude: builds synthetic session data in tmp_path
```

### Data Model

The types below are the phase 1 target. They refine the sketch in the initial
entry of `BuildLog.md`.

```python
Key = int  # phase 1: a 1-based line number in the main session log

class TokenUsage(BaseModel):
    harness: str
    key: Key                  # where in the session the spend occurred
    tokens: int               # see "Token Count Definition"; since D-040 the
                              # sum of four category fields
    cost: float | None = None
    model: str | None = None

class Harness(Protocol):
    name: str                 # the value of --harness

    def get_session_id(self) -> str: ...
    def get_now(self) -> Key: ...
    def get_token_usages(
        self, after: Key | None = None, until: Key | None = None
    ) -> list[TokenUsage]: ...
```

- A key identifies a point in a session. `get_now()` returns the key for the
  current end of the session. `localtokens --now` prints that key, and the
  mark file stores that key (D-011).
- `Key` is `int` in phase 1. The `codex` log is also line-based. `agy` stores
  each conversation in a SQLite file, so `Key` can need a wider type in
  phase 3. Keep all uses of `Key` behind the alias.
- A harness is constructed with the working directory. The constructor, or the
  first call, resolves the session and raises if resolution fails.

### Range Semantics

Fixed by D-010.

- `get_now()` returns the key of the last line of the main session log.
- `--after=N` selects usages with `key > N`: everything after line `N`, not
  including line `N`.
- `--until=N` selects usages with `key <= N`: everything up to and including
  line `N`.
- Therefore `--until=N` plus `--after=N` equals the total, and `--after-mark`
  counts exactly the tokens used since `--mark`.
- `--after` and `--until` can be combined. `after >= until` is an error.
- A key greater than `get_now()` is an error.

### Token Count Definition

Fixed by D-013.

- `tokens` is the sum of all token fields of a response. For `claude`:
  `input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`,
  and `output_tokens`.
- Tokens used by subagents of the session count.
- `TokenUsage` can later gain the components as separate fields if a command
  needs them.

### `claude` Harness

Facts verified on 2026-12-10 with local `claude` logs on macOS (see the
`2026-12-10.1` entry in `BuildLog.md`). These formats are internal to `claude`
and can change.

- **Session logs**: `~/.claude/projects/{encoded-cwd}/{session_id}.jsonl`,
  where `{encoded-cwd}` is the absolute working directory with `/` replaced by
  `-`. The directory keeps one file per session, including ended sessions.
- **Live sessions**: `~/.claude/sessions/{pid}.json` holds `pid`, `sessionId`,
  and `cwd` for each running `claude` process.
- **Usage records**: lines with `"type": "assistant"` have `message.usage`,
  `message.model`, and `message.id`.
- **Duplicates**: one API response can appear on more than one line (one line
  per content block), each with the same `message.id` and the same usage.
  Count each `message.id` one time, at the key of its last line.
- **Subagents**: each subagent has its own log,
  `~/.claude/projects/{encoded-cwd}/{session_id}/subagents/agent-{id}.jsonl`.
  The main session log has no lines for these responses. The subagent lines
  have `"isSidechain": true`, `message.usage`, and `timestamp`.

Subagent usages need a key in the main session log so that `--after` and
`--until` apply to them. Fixed by D-017: the key of a subagent usage is the
line number of the last main-log line whose `timestamp` is earlier than or
equal to the `timestamp` of the usage. `--until=N` then includes the usage if
that line number is `N` or less, and `--after=N` includes the usage if that
line number is greater than `N`.

Known limit of this rule: a subagent usage that occurs after main-log line `N`
and before line `N + 1` gets key `N`. If `--mark` runs while a subagent works
and the main log is idle, `--after-mark` does not count the subagent usages
between the mark and the next main-log line.

Session resolution (step 3 is fixed by D-018; step 4 is fixed by D-015):

1. Read the live session records and keep those whose `cwd` equals the current
   working directory and whose `pid` is a running process.
2. Exactly one match: use its `sessionId` to find the log file.
3. More than one match: error that lists the session IDs.
4. No match: error. Do not pick the most recent log file.

### Mark File

Fixed by D-011 and D-016. `.localtokens-mark` lives in the working directory.
The file is a JSON object, validated by a Pydantic model, that maps each
harness name to the session ID and the key at the time `--mark` ran. The key
is the value that `localtokens --now --harness=NAME` prints.

```json
{
  "claude": {"session": "f09c6407-...", "key": 142},
  "codex": {"session": "01a260d5-...", "key": 87}
}
```

- `--mark` writes or replaces only the entry for the selected harness.
- `--after-mark` and `--until-mark` fail if the file is missing, if the file
  has no entry for the harness, or if the `session` of the entry is not the
  resolved session.
- `--clear-mark` removes only the entry for the selected harness (D-030). It
  does not resolve a session, so it also works after the session ended. It
  fails if the file is missing or has no entry for the harness. When no entry
  remains, `--clear-mark` removes the file.

### CLI

- Library: `cyclopts` (D-014). The token count is the default command
  (`@app.default`); later subcommands such as `list-models` are
  `@app.command` functions.
- `localtokens --harness NAME [--after N | --after-mark] [--until N | --until-mark]`
- `localtokens --harness NAME --now`
- `localtokens --harness NAME --mark`
- `localtokens --harness NAME --clear-mark`
- `--harness` is required (D-012), unless `--auto-select-by-pid` is used
  (D-046). See [Session Selection](#session-selection).
- `--now`, `--mark`, and `--clear-mark` cannot be combined with each other or
  with any range flag.
- `--after` cannot be combined with `--after-mark`. `--until` cannot be
  combined with `--until-mark`.
- `--mark` and `--clear-mark` print nothing to stdout on success.
- Exit status: `0` success, `1` a `LocalTokensError` (message on stderr), `2`
  a usage error.

### Tasks

1. Done: the open questions that shape phase 1 are resolved (D-010 through
   D-018).
2. Done: `errors.py` and `models.py`.
3. Done: `harnesses/base.py` and the registry.
4. Done: `ClaudeHarness`.
5. Done: `marks.py`.
6. Done: `cli.py` and `main()`.
7. Partly done: the agent ran every command against the real `claude` session
   that it worked in, and the total matched an independent sum. Open:
   `zparmley` runs the `claude` steps of User Story 1 from a separate terminal
   tab, and checks a session that used subagents.
8. Done: `README.md` usage.

Implementation rules that the code adds to this document:

- `ClaudeHarness` finds the log with the glob
  `~/.claude/projects/*/{session_id}.jsonl` and does not compute the encoded
  directory name (D-019).
- A last log line with no newline is still being written and has no key. A
  complete line that is not valid JSON is an error (D-020).
- A session record counts as running if its `pid` is a live process and its
  `cwd` is the working directory after symlinks are resolved. The `procStart`
  field is not checked, so a reused `pid` can make an ended session look
  alive.
- `--after-mark` with `--until-mark` is a usage error. `--version` does not
  exist.

### Exit Criteria

- `uv run pytest` passes.
- The `claude` steps of User Story 1 work against a real session.
- Each ambiguous or impossible request in this document produces an error and
  a non-zero exit status.

## Phase 2: The `codex` Harness

### Status

Implemented on 2026-12-10 (`2026-12-10.5` entry in `BuildLog.md`). `uv run
pytest` passes. `CodexHarness` in `src/localtokens/harnesses/codex.py` follows
the same protocol, range rules, and mark file as phase 1. Open: `zparmley`
runs User Story 1 by hand.

### `codex` Harness

Facts verified on 2026-12-10 with `codex` 0.175.0 on macOS, on 11 thread logs.
These formats are internal to `codex` and can change.

- **Terms**: `codex` calls a conversation a thread. A session is a root thread
  plus the threads that it started.
- **Thread logs**:
  `~/.codex/sessions/{YYYY}/{MM}/{DD}/rollout-{time}-{thread_id}.jsonl`. The
  first line has `"type": "session_meta"`. Its `payload` has `id` (the thread
  ID), `session_id`, and `cwd`. Every line has a `timestamp`.
- **Running threads**: `~/.codex/thread-writer-locks/{thread_id}.lock` exists
  while a thread is open, and the `codex` app server holds a `flock` lock on
  the file, also while the session is idle. The file is removed when the
  session ends.
- **Usage records**: one line with `"type": "token_usage_record"` per API
  response. `payload.usage.total_tokens` is `input_tokens + output_tokens`.
  `cached_input_tokens` is a part of `input_tokens`, and
  `reasoning_output_tokens` is a part of `output_tokens`. `payload.model` is
  the model. In all 11 logs, the sum of `payload.usage.total_tokens` was equal
  to the last cumulative `thread_token_usage.total_tokens`.
- **Do not use `token_count` events for the sum**: `event_msg` lines with
  `payload.type == "token_count"` can repeat (one log had 75 events for 74
  responses).
- **Child threads (subagents)**: a thread that the session started, for
  example a guardian review, has its own log. Its `session_meta` has the
  `session_id` of the session, a different `id`, and `parent_thread_id`.

Session resolution (D-025):

1. List `thread-writer-locks/*.lock` and keep the files on which another
   process holds a `flock` lock. The file name gives the thread ID.
2. Find the log of each thread with the glob `rollout-*-{thread_id}.jsonl` and
   read its `session_meta`. A running thread with no log is an error, because
   its directory is not known.
3. Drop threads that have a `parent_thread_id`. Keep threads whose `cwd` is the
   working directory after symlinks are resolved.
4. Exactly one thread: that is the session. None, or more than one: error.

Token count (D-026, D-027): `tokens` is `payload.usage.total_tokens` of each
`token_usage_record`. The key is the line number in the log of the root
thread. A usage in a child thread gets its key by timestamp, as in D-017.

### Open Items

- `$CODEX_HOME` is not read; `CodexHarness` always uses `~/.codex`.
- What `codex resume` does to the log and the lock is not known.
- To find child threads, `CodexHarness` reads the first line of every thread
  log. This can become slow with many logs.

## Phase 3: The `agy` Harness

### Status

Implemented on 2026-12-10 (`2026-12-10.7` entry in `BuildLog.md`). `uv run
pytest` passes. `AgyHarness` in `src/localtokens/harnesses/agy.py` follows the
same protocol, range rules, and mark file as the other harnesses. Open: child
conversations (Q-012).

### `agy` Harness

Facts verified on 2026-12-10 with `agy` 1.5.26 on macOS, on 10 conversation
databases. These formats are internal to `agy` and can change.

- **Data directory**: `~/.gemini/antigravity-cli/`.
- **Running conversations**: `presence/{conversation_id}.lock`. The `agy`
  process holds a `flock` lock on the file while the conversation is open,
  also while idle. The file stays after the conversation ends, with no lock.
- **Conversation index**: `conversation_summaries.db` (SQLite). The table
  `conversation_summaries` has `conversation_id`, `workspace_uris` (a JSON
  list of `file://` URIs), and `parent_conversation_id` (empty for a root
  conversation).
- **Conversation data**: `conversations/{conversation_id}.db` (SQLite, WAL
  journal mode). The table `steps` has one row per step: `idx` (0-based, no
  gaps in the inspected databases), `step_type`, and `metadata` (a protobuf
  message).
- **Usage**: field 9 of `steps.metadata` is the model usage of the API
  response that produced the step. Its fields, from the message descriptor in
  the `agy` binary: `model` 1 (an enum number), `input_tokens` 2,
  `output_tokens` 3, `cache_write_tokens` 4, `cache_read_tokens` 5,
  `api_provider` 6, `message_id` 7, `thinking_output_tokens` 9,
  `response_output_tokens` 10. Fields 9 and 10 add up to field 3. Field 5 is
  not a part of field 2 (a step had `input_tokens` 3196 and
  `cache_read_tokens` 8929).
- **No duplicates**: across 1725 step usages, no `message_id` appears twice.
- **Do not use `gen_metadata` for the sum**: the table has one row per
  generation with the same usage, but it has no row for the usage of steps
  with `step_type` 23. In one database the `steps` sum was 297209760 and the
  `gen_metadata` sum was 293030863.
- **Not seen in the data**: `cache_write_tokens`, a non-zero model cost, and
  child conversations.

Session resolution (D-035):

1. List `presence/*.lock` and keep the files on which another process holds a
   `flock` lock. The file name gives the conversation ID.
2. Read the row of each conversation from `conversation_summaries.db`. A
   running conversation with no row is an error.
3. Drop conversations that have a `parent_conversation_id`. Keep conversations
   whose `workspace_uris` contain the working directory, after symlinks are
   resolved.
4. Exactly one conversation: that is the session. None, or more than one:
   error.

Token count (D-036, D-037): `tokens` is `input_tokens + output_tokens +
cache_write_tokens + cache_read_tokens` of each step that has a usage. The key
is `steps.idx`, so `agy` keys are 0-based and `--now` prints the highest
`idx`.

### Open Items

- Child conversations (Q-012): `AgyHarness` fails if the session has child
  conversations in `conversation_summaries.db`.
- `TokenUsage.model` is `None` for `agy`. The usage has only an enum number;
  the model name (for example `gemini-4-neon`) is in `gen_metadata`. Phase 4
  needs the name.
- The workspace of a conversation is not always the directory where `agy`
  runs: one conversation was continued from a subdirectory of its workspace.
  `localtokens` finds that session only from the workspace directory.
- `AgyHarness` opens the databases with `mode=ro`. SQLite then creates empty
  `-shm` and `-wal` files next to a database that has none.

## Session Selection

Implemented on 2026-12-10 (`2026-12-10.11` entry in `BuildLog.md`), by D-045
through D-049. Three ways select the session:

1. `--harness=NAME`: the one session of the harness that runs in the working
   directory. None is an error. More than one is an error that lists the
   session IDs.
2. `--harness=NAME --session=ID`: the session with that ID, if it exists. The
   harness does not check that the session runs or that it belongs to the
   working directory. Existence means: for `claude`, one log
   `~/.claude/projects/*/{ID}.jsonl`; for `codex`, one thread log
   `rollout-*-{ID}.jsonl` whose `session_meta` has that `id`; for `agy`, the
   database `conversations/{ID}.db`. A session ID must match
   `[A-Za-z0-9][A-Za-z0-9_-]*`, because it becomes a part of a glob pattern.
3. `--auto-select-by-pid`: the harness and session that started the
   `localtokens` process. `Harness.session_from_process(ancestors, environ)`
   gives the link for each harness. Exactly one harness must give a link.
   - `claude`: the nearest parent process ID that has a session record
     `~/.claude/sessions/{pid}.json`. Verified on a real session, also through
     `uv run`.
   - `codex`: `$CODEX_THREAD_ID`, and the thread lock must be held. One
     `codex` app server process runs the commands of all threads, so a parent
     process ID cannot identify the thread.
   - `agy`: `$ANTIGRAVITY_CONVERSATION_ID`, and the presence lock must be
     held.

Verified on 2026-12-10 for all three harnesses: for `claude` by the agent, and
for `codex` and `agy` by `zparmley`, who ran `--auto-select-by-pid` from
inside each harness (Q-013, D-050).

Other facts: Claude Code sets `CLAUDE_CODE_SESSION_ID` and `CLAUDE_PID` for
its commands; `localtokens` does not use them. A harness that runs inside a
command of another harness gives two links for `codex` or `agy`, which is an
error.

## Token Categories and `--breakdown`

Implemented on 2026-12-10 (`2026-12-10.9` entry in `BuildLog.md`), by D-040.

- `TokenUsage` has four categories that do not overlap: `input_tokens`,
  `cache_read_tokens`, `cache_write_tokens`, `output_tokens`. `tokens` is
  their sum. `output_tokens` includes thinking or reasoning tokens.
- `claude`: `input_tokens`, `cache_read_input_tokens`,
  `cache_creation_input_tokens`, `output_tokens` map directly.
- `codex`: `cached_input_tokens` and `cache_write_input_tokens` are treated as
  parts of `input_tokens`, so the `input` category is `input_tokens` minus
  both (D-041). `CodexHarness` fails if `input_tokens + output_tokens` is not
  `total_tokens`, or if the `input` category is negative. Verified on 223
  usage records; `cache_write_input_tokens` was 0 in all of them.
- `agy`: fields 2, 5, 4, and 3 of the usage message map directly.
- `localtokens --breakdown` prints one JSON object on one line, with the keys
  `input`, `cache_read`, `cache_write`, `output`, and `total` (D-042, D-044). The flag works
  with the range flags and not with `--now`, `--mark`, or `--clear-mark`.
- Not done: a thinking or reasoning sub-figure of `output`. All three
  harnesses record it.

## Phase 4: Per-Model Features

- `--model NAME` filters usages by model.
- `localtokens list-models` prints the models in the selected range.
- Cost output, if the harness logs or a price table make it available.
