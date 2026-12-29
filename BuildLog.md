# localtokens Build Log

This is the build log for localtokens.

**Stop!** Before contributing to this file, **read and understand**
`BuildLogGuidelines.md`. Reading `BuildLogGuidelines.md` also explains how to
interpret this file.

## Current State

### Baseline

Phases 1, 2, and 3 are implemented: `localtokens` counts tokens for the
`claude`, `codex`, and `agy` harnesses, with `--after`, `--until`, `--now`,
`--mark`, `--clear-mark`, `--after-mark`, `--until-mark`, and `--breakdown`.
A session is selected by directory (`--harness`), by ID (`--session`), or by
the process that runs the command (`--auto-select-by-pid`). `uv run pytest`
passes (130 tests). The documentation change of `2026-12-10.12` is not
committed; all other work is committed on `main` and pushed to `origin`
(`git@github.com:zparmley/localtokens.git`). `zparmley` wants commits directly
on `main`, without branches, for now.

### Living Docs

- [README.md](README.md) — Install, usage, key and mark rules, what the
  number includes, errors, and limits.
- [docs/roadmap.md](docs/roadmap.md) — Roadmap; the specifications of phases
  1 to 3, their status, and verified log format facts.

### Active Open Questions

- **Q-012**: How does `localtokens` count the tokens of `agy` child
  conversations (subagents)? `conversation_summaries.db` has
  `parent_conversation_id`, but no child conversation exists in the inspected
  data, so the format is not verified. Until this is resolved, `AgyHarness`
  fails for a session that has child conversations (D-038). A proposal: read
  the `steps` of each child database and give each usage a key by timestamp,
  as in D-017 (field 1 of `steps.metadata` looks like a timestamp).

### Next Steps

- Commit and push the documentation change of this entry when `zparmley`
  asks.
- `zparmley` decides what is next. The agent proposed, in this order: check
  the count for a real `claude` session that used subagents; phase 4
  (`--model`, `list-models`) in `docs/roadmap.md`; add a license file, because
  the repository is public.
- Resolve Q-012 when an `agy` session with child conversations exists to
  inspect.
- `zparmley`: review the agent decisions D-035 through D-039, D-041, and D-047
  through D-049.

## 2026-12-10.0 Initial session

Author: zparmley
Areas: cli, harness, docs

### Summary

Added a build log (`BuildLogGuidelines.md` and `BuildLog.md`) to the existing
localtokens project to track development across sessions. A CLI to determine how
many tokens a `claude`, `codex`, or `agy` session has used, with options to
count only the tokens used before or after specific points.

### Outcomes

- Created the build log (`BuildLog.md`) and added the build log guidelines
  (`BuildLogGuidelines.md`).
- Documented the initial localtokens concept.
- Verification: Fresh `uv init --package` scaffold:
  `src/localtokens/__init__.py` has a `main()` that prints a greeting, exposed
  as the `localtokens` script. No tests and no dependencies exist. `README.md`
  is empty.

### Decisions

- **D-001**: Use Python 3.12 or later — Established by the existing scaffold
  (`pyproject.toml`, `.python-version`).
- **D-002**: Use `uv` for packaging, with the `uv_build` build backend and a
  `src/` layout that exposes the `localtokens` console script — Established by
  the existing scaffold.
- **D-003**: Use Pydantic models for data structures — Chosen by `zparmley`
  before the first work session; rationale not recorded.
- **D-004**: Explicit, not implicit: `localtokens` does exactly what the user
  says, and fails if it cannot or if the request is ambiguous. Do not add
  fallback behaviors — Project-wide principle set by `zparmley`.
- **D-005**: Use a pluggable harness architecture: one `Harness` implementation
  holds all harness-specific knowledge and is selected by name with `--harness`
  — Prepares for per-model filters and commands such as `list-models`.
- **D-006**: The default command prints only the number of tokens; other
  behavior goes in subcommands — Keeps the common case short.

### Open Questions

- **Q-001**: Can `localtokens` count tokens for `agy` at all? `zparmley` expects
  yes, but this is not verified.
- **Q-002**: How does `localtokens` find the `codex` session for the current
  directory? `codex` stores session logs by date
  (`~/.codex/sessions/2026/12/10/`), not by directory. The rule "run
  `localtokens` in the directory where `codex` runs and it finds that session"
  must hold. For `claude`, `~/.claude/projects/.../{session_key}.jsonl` seems to
  contain what is needed.
- **Q-003**: What happens when two `claude` sessions exist for the same path?
  `zparmley` leans towards an error, if `localtokens` can detect the condition
  correctly.

### Next Steps

- Complete the project scaffold.
- Make `BuildLog.md` correct and active, with the details future sessions need.
- Write the living doc `docs/roadmap.md` with a detailed roadmap for phase 1.

### Changelog

- `BuildLogGuidelines.md` — Added the build log format, language, and workflow
  guidelines.
- `BuildLog.md` — Created the localtokens build log and recorded the initial
  session.

### Additional Details

#### Initial Concept

`localtokens` runs in the same directory where the user runs a coding agent
harness (`claude`, `codex`, or `agy`). `localtokens` finds the session of that
harness for the directory and prints the number of tokens the session used.

- `--before` and `--after` bound the count to a range of the session log, by
  line number.
- `localtokens --mark` writes a small `.localtokens-mark` file that records the
  line where the session log currently ends.
- `localtokens --after-mark` counts only the tokens used after the line in
  `.localtokens-mark`.
- `--harness` selects the harness (`claude`, `codex`, `agy`).
- The default command prints only the number of tokens. Subcommands such as
  `localtokens other-command` can exist.

Design principle: explicit, not implicit. `localtokens` does exactly what the
user says. If `localtokens` cannot do that, or the request is ambiguous,
`localtokens` fails. Fallback behaviors are not the pattern in this project.

#### Harness Architecture Sketch

The architecture is pluggable. One harness implementation holds all
harness-specific knowledge. The sketch below is from `zparmley`. The sketch
shows intent and is not a fixed specification. The sketch is more than phase 1
needs, but prepares for later commands such as `localtokens --since-mark
--harness=codex --model=gpt-6.1-terra` and `localtokens list-models --since-mark
--harness=codex`.

```python
class Harness(Protocol):
    name: str  # claude | codex | agy | ...; the value of --harness on the CLI

    def get_now(self) -> int | str:
        """Return the key for 'now', e.g. the line number for claude sessions."""

    def get_token_usages(
        self, before: int | str | None = None, after: int | str | None = None
    ) -> list[TokenUsage]:
        """Return each token spend, optionally between before and after.

        before and after can be the output of get_now(). The int | str type
        needs a better definition.
        """


@dataclasses.dataclass
class TokenUsage:
    harness: str
    tokens: int  # number of tokens used
    cost: float | None  # cost of the token use, if available
    model: str | None  # the model associated with the usage, if needed
```

#### User Story 1

The exploratory user story below illustrates the intended utility of localtokens
as envisioned during this first session. Do not treat this user story as a fixed
specification.

1. A user opens terminal tabs in the same directory.
2. In tab 1, the user runs `claude` and interacts with it a little.
3. In tab 2, the user runs `codex` and interacts with it a little.
4. In tab 3, the user runs `localtokens --mark --harness=claude`.
5. In tab 3, the user runs `localtokens --mark --harness=codex`.
6. The user does some work in the `claude` and `codex` tabs.
7. In tab 3, the user runs `localtokens --since-mark --harness=claude`.
8. `localtokens` prints the tokens that the local `claude` session used since
   `--mark` was run for the `claude` harness.

## 2026-12-10.1 Scaffold the project and write the phase 1 roadmap

Author: zparmley, claude-code/claude-fable-5-2
Areas: docs, harness, cli

### Summary

Installed the build log, completed the project scaffold, and wrote
`docs/roadmap.md` with a detailed plan for phase 1. Inspected the local session
data of `claude`, `codex`, and `agy` to ground the roadmap. No token counting
code exists yet.

### Outcomes

- Installed `BuildLogGuidelines.md` and `BuildLog.md` with `buildlog init`, and
  added `CLAUDE.md` to point agents at the build log.
- Completed the scaffold: `pydantic` dependency, `pytest` dev dependency, one
  smoke test, project description in `pyproject.toml`, and `README.md` content.
- Wrote `docs/roadmap.md`: four phases, with phase 1 (core architecture and the
  `claude` harness) specified in detail.
- Verification: `uv run pytest` passes (1 passed). `uv run localtokens` prints
  the scaffold greeting.
- The new and changed files are not committed.

### Decisions

- **D-007**: Phase 1 covers the core architecture and the `claude` harness
  only. `codex` is phase 2, `agy` is phase 3, per-model features are phase 4 —
  The `claude` log format is verified to hold the necessary data, and Q-001
  and Q-002 then do not block phase 1. Made by the agent; `zparmley` has not
  reviewed this decision. (Rejected: `claude` and `codex` together in phase 1,
  which completes User Story 1 sooner but depends on Q-002)
- **D-008**: Use `pytest` for tests, with synthetic session logs as fixtures —
  Tests must not read the real `~/.claude` directory.
- **D-009**: `TokenUsage` is a Pydantic model, not a dataclass as in the
  sketch in the initial entry — Follows D-003.

### Findings

Verified on 2026-12-10 on macOS. All formats are internal to the harnesses and
can change.

- `claude` session logs are in
  `~/.claude/projects/{encoded-cwd}/{session_id}.jsonl`. `{encoded-cwd}` is
  the absolute path with `/` replaced by `-`. The directory keeps one file per
  session, including ended sessions. Therefore "more than one session log for
  the path" is the normal condition and is not the same as Q-003.
- `~/.claude/sessions/{pid}.json` records each running `claude` process, with
  `pid`, `sessionId`, and `cwd`. These records make it possible to detect two
  running sessions in one directory (Q-003).
- In the `claude` log, lines with `"type": "assistant"` hold `message.usage`,
  `message.model`, and `message.id`. One API response appears on more than one
  line with the same `message.id` and the same usage (22 lines for 11
  responses in the inspected log). A sum over all lines counts tokens twice.
- `codex` session logs are
  `~/.codex/sessions/{YYYY}/{MM}/{DD}/rollout-{timestamp}-{id}.jsonl`. The
  `session_meta` line holds `payload.cwd`, so a search by directory is
  possible (Q-002). `event_msg` lines with `payload.type == "token_count"`
  hold `info.last_token_usage` and the cumulative `info.total_token_usage`.
  `turn_context` lines hold `payload.model`.
- `agy` (version 1.5.26) keeps data in `~/.gemini/antigravity-cli/`, with one
  SQLite file per conversation in `conversations/{id}.db`.
  `~/.gemini/projects.json` maps directories to project names. The contents of
  the SQLite files were not inspected (Q-001).
- The initial concept and User Story 1 use different names for the same flag
  (`--after-mark` and `--since-mark`). See Q-004.

### Open Questions

- **Q-004**: Is the mark-relative flag named `--after-mark` or `--since-mark`?
  The initial concept uses `--after-mark`. User Story 1 and the later examples
  use `--since-mark`. `docs/roadmap.md` uses `--since-mark` until this is
  decided.
- **Q-005**: What is the format of `.localtokens-mark`? User Story 1 marks
  `claude` and `codex` in the same directory, so one line number is not
  enough. Proposal in `docs/roadmap.md`: one JSON file with an entry per
  harness that holds `session_id` and `position`.
- **Q-006**: Is `--harness` required? The initial concept says `localtokens`
  finds the session automatically. D-004 points towards a required flag.
  Proposal: required.
- **Q-007**: Which token fields does the printed number include? The `claude`
  log has `input_tokens`, `cache_creation_input_tokens`,
  `cache_read_input_tokens`, and `output_tokens`. Cache reads are much larger
  than the other fields. Proposal: the sum of all four. Related: do tokens of
  subagents (`{session_id}/subagents/` logs) count?
- **Q-008**: Which CLI library does `localtokens` use (`argparse`, `typer`,
  `click`)? The default command with flags and later subcommands must both
  work.
- **Q-009**: What does `localtokens` do when the directory has `claude` session
  logs but no running `claude` session? Proposal: error, with a later
  `--session ID` flag to select a log explicitly.

### Next Steps

- Ask `zparmley` to review `docs/roadmap.md`, in particular the phase split
  (D-007) and the proposals for Q-003 through Q-009.
- Resolve the questions that shape phase 1: Q-003, Q-004, Q-005, Q-006, Q-007,
  Q-008, Q-009.
- Start the phase 1 tasks in `docs/roadmap.md` (task 2 onwards).

### Changelog

- `BuildLogGuidelines.md`, `BuildLog.md` — Added by `buildlog init`.
- `CLAUDE.md` — Added the build log pointer for agents.
- `docs/roadmap.md` — Added the roadmap and the phase 1 specification.
- `README.md` — Added the project description and development commands.
- `pyproject.toml`, `uv.lock` — Added `pydantic` and `pytest`; set the
  description.
- `tests/test_smoke.py` — Added a smoke test so `uv run pytest` has a baseline.

## 2026-12-10.2 Resolve the phase 1 CLI questions

Author: zparmley, claude-code/claude-fable-5-2
Areas: cli, harness, docs

### Summary

`zparmley` answered Q-004 through Q-009. Updated `docs/roadmap.md` to match
and added the `cyclopts` dependency. The requirement to count subagent tokens
raised a new question about keys for subagent usages (Q-011).

### Outcomes

- `docs/roadmap.md` now specifies the final flag names, the range rules, the
  mark file format, the token count definition, and the CLI library.
- Added the `cyclopts` dependency.
- Verification: `uv run pytest` passes (1 passed). No token counting code
  exists yet. The files are not committed.

### Decisions

All decisions in this entry are by `zparmley`.

- **D-010**: The range flags are `--after` and `--until`, and the mark forms
  are `--after-mark` and `--until-mark`. Use these two words consistently in
  the whole application. `--after=N` selects everything after line `N`, not
  including line `N`. `--until=N` selects everything up to and including line
  `N` — One consistent vocabulary. (Rejected: `--before`, `--since-mark`;
  Resolves Q-004)
- **D-011**: `.localtokens-mark` is a JSON object `{harness: key}`. The
  harness is `claude`, `codex`, `agy`, or any later harness. The key is the
  value that `localtokens --now --harness=NAME` prints. A new session between
  `--mark` and `--after-mark` is a user error — The format is easy to reason
  about. Session ID tracking is open as Q-010. (Resolves Q-005)
- **D-012**: `--harness` is required. (Resolves Q-006)
- **D-013**: The printed number is the sum of all token fields, and tokens of
  subagents count — The contract of the CLI is: in this directory, where one
  instance of the harness runs, `localtokens` tells you how many tokens were
  used. (Resolves Q-007)
- **D-014**: Use `cyclopts` for the CLI. (Rejected: `argparse`, `typer`,
  `click`; Resolves Q-008)
- **D-015**: If the directory has `claude` session logs but no running
  `claude` session, `localtokens` fails with an error. (Resolves Q-009)

### Findings

- `claude` writes each subagent to its own log:
  `~/.claude/projects/{encoded-cwd}/{session_id}/subagents/agent-{id}.jsonl`,
  next to an `agent-{id}.meta.json` file. The lines have
  `"isSidechain": true`, `agentId`, `timestamp`, and `message.usage`. The
  main session log does not repeat these usages, so a line number of the main
  log does not locate a subagent usage (Q-011).
- The terms changed in `docs/roadmap.md`: "position" is now "key", to match
  the wording of D-011.

### Open Questions

- **Q-010**: Does `.localtokens-mark` also record the session ID of each mark?
  With the session ID, `--after-mark` can fail fast when the mark is from an
  earlier session. Without the session ID, the format stays `{harness: key}`
  (D-011). `zparmley` is open to discussion. Agent recommendation: record the
  session ID, because D-004 asks `localtokens` to fail when a request cannot
  be done correctly, and a mark from another session gives a wrong count
  without an error.
- **Q-011**: Which key does a `claude` subagent usage get? Subagent usages are
  in separate log files, but `--after` and `--until` use line numbers of the
  main session log. Proposal in `docs/roadmap.md`: the line number of the last
  main-log line whose `timestamp` is not later than the `timestamp` of the
  usage.

### Next Steps

- Resolve Q-003, Q-010, and Q-011 with `zparmley`.
- Start the phase 1 tasks in `docs/roadmap.md` (task 2 onwards).

### Changelog

- `docs/roadmap.md` — Applied D-010 through D-015; added the subagent log
  facts and the `--now` flag.
- `pyproject.toml`, `uv.lock` — Added `cyclopts`.

## 2026-12-10.3 Resolve the last phase 1 questions

Author: zparmley, claude-code/claude-fable-5-2
Areas: cli, harness, docs

### Summary

`zparmley` answered Q-003, Q-010, and Q-011. Updated `docs/roadmap.md` to
match. No open question blocks phase 1.

### Outcomes

- `docs/roadmap.md` specifies the final mark file format, the key rule for
  subagent usages, and the error for two running sessions.
- Verification: `uv run pytest` passes (1 passed). No token counting code
  exists yet. The files are not committed.

### Decisions

All decisions in this entry are by `zparmley`.

- **D-016**: `.localtokens-mark` records the session ID with each key:
  `{harness: {"session": ID, "key": KEY}}`. `--after-mark` and `--until-mark`
  fail if the session ID of the mark is not the resolved session — A mark
  from another session gives a wrong count without an error, which conflicts
  with D-004. (Rejected: the flat `{harness: key}` format; Resolves Q-010;
  Supersedes the file format in D-011. The rest of D-011 stays valid.)
- **D-017**: The key of a `claude` subagent usage is the line number of the
  last main-log line whose `timestamp` is earlier than or equal to the
  `timestamp` of the usage. `--until` and `--after` then apply to that key as
  for any other usage. (Resolves Q-011)
- **D-018**: If more than one `claude` session runs in the directory,
  `localtokens` fails with an error, for now. (Resolves Q-003)

### Findings

- Known limit of D-017: a subagent usage that occurs after main-log line `N`
  and before line `N + 1` gets key `N`. If `--mark` runs while a subagent
  works and the main log is idle, `--after-mark` does not count the subagent
  usages between the mark and the next main-log line. An exact result needs a
  key that holds a time, not only a line number.
- D-016 needs the session ID from the harness. `docs/roadmap.md` adds
  `get_session_id()` to the `Harness` protocol.

### Next Steps

- Start the phase 1 tasks in `docs/roadmap.md` at task 2 (`errors.py` and
  `models.py`). No open question blocks phase 1.

### Changelog

- `docs/roadmap.md` — Applied D-016, D-017, and D-018; added
  `get_session_id()` to the `Harness` protocol.

## 2026-12-10.4 Implement phase 1: the `claude` harness and the CLI

Author: zparmley, claude-code/claude-fable-5-2
Areas: cli, harness, marks, tests

### Summary

Implemented phase 1 of `docs/roadmap.md`: the `Harness` protocol, the `claude`
harness with subagent logs, the mark file, and the `cyclopts` CLI. All tests
pass, and the CLI total for a real session matched an independent sum.

### Outcomes

- `localtokens --harness=claude` prints the token count of the one `claude`
  session that runs in the working directory, subagents included.
- `--after`, `--until`, `--now`, `--mark`, `--after-mark`, and `--until-mark`
  work as specified in D-010, D-011, and D-016.
- Each ambiguous or impossible request gives an error on stderr: exit status
  `1` for a `LocalTokensError`, `2` for a usage error.
- Verification: `uv run pytest` passes (46 passed). Against the real `claude`
  session of this work, the CLI total (1862101 at key 322) was equal to an
  independent sum, and `--until=100` plus `--after=100` was equal to the total.
- Not verified: subagent logs of a real session (that session had no
  subagents), and User Story 1 from a separate terminal tab.
- The files are not committed.

### Decisions

All decisions in this entry are by the agent. `zparmley` has not reviewed
them.

- **D-019**: `ClaudeHarness` finds the session log with the glob
  `~/.claude/projects/*/{session_id}.jsonl`, and fails unless exactly one file
  matches — `localtokens` then does not depend on the rules that encode the
  working directory into a directory name. (Rejected: compute the encoded
  name)
- **D-020**: A last log line with no newline has no key and is not read. A
  complete line that is not valid JSON is an error — The harness can be in the
  middle of a write when `localtokens` reads the log.
- **D-021**: A `claude` session is running if `~/.claude/sessions/{pid}.json`
  names a live `pid` (`os.kill(pid, 0)`) and its `cwd` is equal to the working
  directory after `os.path.realpath`. A session record that cannot be read is
  an error.
- **D-022**: A subagent usage that is earlier than every main-log line gets
  key `0` — Follows from D-017; key `0` is before line 1.
- **D-023**: `--after-mark` with `--until-mark` is a usage error, and an
  unknown `--harness` name is a `LocalTokensError` (exit status `1`).
- **D-024**: Tests build synthetic session data in `tmp_path` with the
  `FakeClaude` helper in `tests/conftest.py`, and set `HOME` to a temporary
  directory — Each test shows its data. (Rejected: static files in
  `tests/fixtures/claude/`; Supersedes the fixture part of D-008)

### Findings

- `cyclopts` 5.7.4: `app(argv, exit_on_error=False, print_error=False)` raises
  `CycloptsError` subclasses for usage errors, but still raises `SystemExit`
  after a command returns or after `--help`. `main()` in
  `src/localtokens/cli.py` handles both.
- `cyclopts` adds a `--no-...` form for each `bool` flag unless the parameter
  has `Parameter(negative="")`.
- When `--harness` is missing, the `cyclopts` message is "Parameter --harness
  requires an argument."
- `~/.claude/sessions/{pid}.json` also has a `procStart` field. D-021 does not
  use this field, so a reused `pid` can make an ended session look alive.
- `--after-mark` directly after `--mark` can print `0` while the harness
  works: the harness writes a response to the log only when the response is
  complete.

### Next Steps

- `zparmley`: run the `claude` steps of User Story 1 from a separate terminal
  tab, and check the count for a session that used subagents (phase 1 task 7
  in `docs/roadmap.md`).
- Start phase 2 (the `codex` harness): resolve Q-002 first, and find how to
  tell a running `codex` session from an ended one.

### Changelog

- `src/localtokens/errors.py` — Added `LocalTokensError` and its subclasses.
- `src/localtokens/models.py` — Added `Key`, `TokenUsage`, `MarkEntry`,
  `MarkFile`.
- `src/localtokens/harnesses/base.py` — Added the `Harness` protocol,
  `validate_range()`, and `in_range()`.
- `src/localtokens/harnesses/__init__.py` — Added the `HARNESSES` registry and
  `get_harness()`.
- `src/localtokens/harnesses/claude.py` — Added `ClaudeHarness`.
- `src/localtokens/marks.py` — Added `write_mark()` and `read_mark()`.
- `src/localtokens/cli.py` — Added the `cyclopts` app and `main()`.
- `src/localtokens/__init__.py` — `main()` now runs the CLI.
- `tests/conftest.py`, `tests/test_claude_harness.py`, `tests/test_cli.py` —
  Added the tests. Removed `tests/test_smoke.py`.
- `.gitignore` — Added `.localtokens-mark`.
- `README.md`, `docs/roadmap.md` — Added usage and the phase 1 status.

## 2026-12-10.5 Implement phase 2: the `codex` harness

Author: zparmley, claude-code/claude-fable-5-2
Areas: harness, tests, docs

### Summary

Committed phase 1, then implemented the `codex` harness. Found how `codex`
marks a running thread and where it records the token usage of each response.
The `codex` total for a real session was equal to the cumulative total that
`codex` itself records.

### Outcomes

- Committed the phase 1 work on the new branch `phase-1-claude-harness`.
- `localtokens --harness=codex` prints the token count of the one `codex`
  session that runs in the working directory, child threads included. All
  range and mark flags work for `codex`.
- Moved the JSONL reader and the timestamp-to-key rule to
  `src/localtokens/harnesses/jsonl.py`, shared by both harnesses.
- Verification: `uv run pytest` passes (61 passed), with a test for User
  Story 1 on synthetic data. Against the real `codex` session in this
  directory, the CLI total at key 133 (491674) was equal to the cumulative
  `total_token_usage.total_tokens` of `codex` at that line. `--mark` then
  `--after-mark` ran for both harnesses in this directory with one mark file.
- Not verified on real data: child threads of a running `codex` session, and
  `codex resume`.
- The phase 2 files are not committed.

### Decisions

D-025 through D-028 are by the agent. `zparmley` has not reviewed them.

- **D-025**: A `codex` thread is running if another process holds a `flock`
  lock on `~/.codex/thread-writer-locks/{thread_id}.lock`. The session for a
  directory is the one running thread that has no `parent_thread_id` and whose
  `session_meta` `cwd` is the working directory. `localtokens` tests the lock
  with a non-blocking shared `flock` and releases it at once — The lock shows
  the live state without a process ID, and a lock file that a crash left
  behind does not count. (Rejected: the newest log for the directory, which
  is a fallback; lock file existence only; Resolves Q-002)
- **D-026**: For `codex`, `tokens` is `payload.usage.total_tokens` of each
  `token_usage_record` line — `total_tokens` is input plus output, and the
  cached and reasoning fields are parts of those, so a sum of all fields
  counts tokens twice. This is the `codex` form of D-013. (Rejected: the
  `token_count` events, which can repeat)
- **D-027**: Tokens of `codex` child threads (same `session_id`, other `id`)
  count, and each usage gets a main-log key by timestamp — Applies D-013 and
  D-017 to `codex`.
- **D-028**: A running `codex` thread that has no log yet is an error for
  every directory — Without the log, `localtokens` cannot tell which directory
  the thread runs in, so "exactly one session here" cannot be established.
- **D-029**: By `zparmley`: commit phase 1 before phase 2 starts. The agent
  made the branch `phase-1-claude-harness` and did not commit on `main`.

### Findings

Verified on 2026-12-10 with `codex` 0.175.0 on macOS. `docs/roadmap.md` has the
full list of format facts.

- The `codex` terminal program is a client. The process
  `codex app-server` writes the thread logs and holds the thread locks, so the
  working directory of a process does not identify a session.
- The thread lock stays held while the session is idle (checked after a
  `task_complete` event), and no lock file exists for ended threads (1 lock
  file for 11 logs).
- `~/.codex/thread-writer-locks/.coordination.lock` is not a thread lock.
  `Path.glob("*.lock")` matches it; `CodexHarness` skips names that start
  with `.`.
- `flock` locks conflict between two open file descriptions in one process.
  `FakeCodex.add_running_thread()` in `tests/conftest.py` uses this to hold a
  real lock in tests.
- In all 11 logs, the sum of `token_usage_record` `usage.total_tokens` was
  equal to the last `thread_token_usage.total_tokens`. `CodexHarness` does not
  check this at run time.
- `CodexHarness` does not read `$CODEX_HOME`, and `ClaudeHarness` does not
  read `$CLAUDE_CONFIG_DIR`. Both use the default directory under the home
  directory.

### Next Steps

- `zparmley`: run User Story 1 by hand from a separate terminal tab, and
  check the count for a `claude` session that used subagents.
- Decide whether to commit the phase 2 work (not committed).
- Phase 3 (the `agy` harness): resolve Q-001. A `codex` session in this
  directory researched where `agy` keeps token counts and prices on
  2026-12-10; ask `zparmley` for the result before a new investigation.

### Changelog

- `src/localtokens/harnesses/codex.py` — Added `CodexHarness` and
  `lock_is_held()`.
- `src/localtokens/harnesses/jsonl.py` — Added `read_lines()`,
  `read_timestamp()`, and `MainLogClock`, moved from `claude.py`.
- `src/localtokens/harnesses/claude.py` — Now uses `jsonl.py`.
- `src/localtokens/harnesses/__init__.py` — Registered `codex`.
- `tests/conftest.py` — Added `FakeCodex` and the `sandbox` fixture.
- `tests/test_codex_harness.py`, `tests/test_cli.py` — Added the `codex` tests
  and the User Story 1 test.
- `README.md`, `docs/roadmap.md` — Added `codex` usage and the phase 2
  specification.

## 2026-12-10.6 Add `--clear-mark`

Author: zparmley, claude-code/claude-fable-5-2
Areas: cli, marks

### Summary

Committed phase 2 and merged the branch into `main`. Added
`localtokens --clear-mark --harness=NAME`, which removes the mark of one
harness from `.localtokens-mark`.

### Outcomes

- Phases 1 and 2 are on `main`. The branch `phase-1-claude-harness` is
  deleted.
- `--clear-mark` removes the mark of the selected harness and keeps the marks
  of other harnesses.
- Verification: `uv run pytest` passes (70 passed). `--mark` then
  `--clear-mark` ran for `claude` and `codex` in this directory.
- The `--clear-mark` files are not committed.

### Decisions

- **D-030**: By `zparmley`: add `localtokens --clear-mark --harness=NAME` to
  clear a mark.
- **D-031**: By `zparmley`: commit directly on `main`, without branches, for
  now. (Supersedes the branch part of D-029)
- **D-032**: By the agent, not reviewed: `--clear-mark` does not resolve a
  session, and checks only that the harness name is known — A user clears a
  mark most often after the session ended. (Rejected: require a running
  session)
- **D-033**: By the agent, not reviewed: `--clear-mark` fails if there is no
  mark file or no mark for the harness, and removes the mark file when no
  mark remains — Follows D-004: there is nothing to clear, so the request
  cannot be done. A mark file with no marks has no use. (Rejected: succeed
  silently; keep an empty `{}` file)
- **D-034**: By the agent, not reviewed: `--clear-mark` cannot be combined
  with `--now`, `--mark`, or a range flag (usage error, exit status `2`).

### Findings

- A `cyclopts` parameter can have a Python name that differs from its flag:
  `Parameter(name="--clear-mark")` on the `clear_mark_` argument of `count()`
  in `src/localtokens/cli.py`. The argument name avoids a clash with the
  imported `clear_mark()` function.

### Next Steps

- `zparmley`: run User Story 1 by hand from a separate terminal tab, and
  check the count for a `claude` session that used subagents.
- Commit the `--clear-mark` work when `zparmley` asks.
- Phase 3 (the `agy` harness): resolve Q-001. A `codex` session in this
  directory researched where `agy` keeps token counts and prices on
  2026-12-10; ask `zparmley` for the result before a new investigation.

### Changelog

- `src/localtokens/marks.py` — Added `clear_mark()`; moved the atomic write to
  `_write()`.
- `src/localtokens/cli.py` — Added `--clear-mark` and one check for the three
  action flags.
- `src/localtokens/harnesses/__init__.py` — Added `require_known_harness()`.
- `tests/test_cli.py` — Added the `--clear-mark` tests.
- `README.md`, `docs/roadmap.md` — Documented `--clear-mark`.

## 2026-12-10.7 Implement phase 3: the `agy` harness

Author: zparmley, claude-code/claude-fable-5-2
Areas: harness, tests, docs

### Summary

Committed `--clear-mark`, then implemented the `agy` harness. `zparmley` gave
the result of a `codex` investigation: `agy` keeps token usage in the protobuf
column `steps.metadata`. The agent verified this, found how `agy` marks a
running conversation, and checked the total against a real `agy` session.

### Outcomes

- `localtokens --harness=agy` prints the token count of the one `agy` session
  that runs in the working directory. All range and mark flags work for
  `agy`.
- `localtokens` reads protobuf with its own small reader,
  `src/localtokens/harnesses/protobuf.py`, and has no protobuf dependency.
- Moved `lock_is_held()` to `src/localtokens/harnesses/locks.py`, shared by
  `codex` and `agy`.
- Verification: `uv run pytest` passes (92 passed). Against the real `agy`
  session in another project directory, the CLI total at key 3215 (297209760)
  was equal to an independent sum over the same database, and `--until=1000`
  plus `--after=1000` was equal to the total. From this directory, where no
  `agy` session runs, the CLI gave the "No running agy session" error.
- Not verified on real data: `--mark` with `agy`, child conversations, and
  `cache_write_tokens` (no step in the data has this field).
- The phase 3 files are not committed.

### Decisions

D-035 through D-039 are by the agent. `zparmley` has not reviewed them.

- **D-035**: An `agy` conversation is running if another process holds a
  `flock` lock on `~/.gemini/antigravity-cli/presence/{conversation_id}.lock`.
  The session for a directory is the one running conversation that has no
  `parent_conversation_id` and whose `workspace_uris` in
  `conversation_summaries.db` contain the working directory — The same method
  as D-025. (Rejected: `cache/last_conversations.json`, which maps a directory
  to its last conversation whether or not it runs; Resolves Q-001)
- **D-036**: For `agy`, `tokens` is `input_tokens + output_tokens +
  cache_write_tokens + cache_read_tokens` from field 9 of `steps.metadata` —
  The `agy` form of D-013. Thinking and response output tokens are parts of
  `output_tokens` and are not added again. (Rejected: the `gen_metadata`
  table, which misses the usage of some steps)
- **D-037**: The `agy` key is `steps.idx`, which is 0-based. `--now` prints
  the highest `idx` — The key is then the value that a user sees in the
  database. `claude` and `codex` keys stay 1-based line numbers. (Rejected:
  `idx + 1`)
- **D-038**: `AgyHarness` fails if the session has child conversations — D-013
  says that subagent tokens count, and the format of child conversations is
  not verified, so a count without them can be wrong without an error (D-004).
  See Q-012.
- **D-039**: `AgyHarness` opens the SQLite databases with `mode=ro`, not
  `immutable=1` — Only `mode=ro` reads the write-ahead log, which holds the
  newest steps of a running conversation. The cost: SQLite creates empty
  `-shm` and `-wal` files next to a database that has none.

### Findings

Verified on 2026-12-10 with `agy` 1.5.26 on macOS. `docs/roadmap.md` has the
full list of format facts.

- The `agy` process does not keep the conversation database open, so open
  files do not identify the conversation. The presence lock does.
- The field numbers of the usage message are in the `agy` binary as a protobuf
  descriptor: a search for `thinking_output_tokens` in the binary gives the
  field names with their numbers.
- `gen_metadata` and `steps` gave equal sums in 9 of 10 databases. In the
  tenth, steps with `step_type` 23 had usage with no `gen_metadata` row.
- The usage message has a model cost field, but no database has a non-zero
  value. `TokenUsage.cost` and `TokenUsage.model` are `None` for `agy`.
- During the check, `localtokens` created
  `7c8af214-3788-45a4-8737-f773c8628a14.db-shm` and `.db-wal` in
  `~/.gemini/antigravity-cli/conversations/` (D-039).
- Step timestamps (field 1 of `steps.metadata`) were not in ascending order
  in one database. A timestamp rule for child conversations (Q-012) must not
  assume order.

### Open Questions

- **Q-012**: How does `localtokens` count the tokens of `agy` child
  conversations (subagents)? `conversation_summaries.db` has
  `parent_conversation_id`, but no child conversation exists in the inspected
  data, so the format is not verified. Until this is resolved, `AgyHarness`
  fails for a session that has child conversations (D-038). A proposal: read
  the `steps` of each child database and give each usage a key by timestamp,
  as in D-017 (field 1 of `steps.metadata` looks like a timestamp).

### Next Steps

- `zparmley`: run User Story 1 by hand from a separate terminal tab, check
  the count for a `claude` session that used subagents, and review the agent
  decisions D-035 through D-039.
- Commit the phase 3 work when `zparmley` asks.
- Resolve Q-012 when an `agy` session with child conversations exists to
  inspect.
- Phase 4 (per-model features) in `docs/roadmap.md`.

### Changelog

- `src/localtokens/harnesses/agy.py` — Added `AgyHarness`.
- `src/localtokens/harnesses/protobuf.py` — Added `read_fields()`.
- `src/localtokens/harnesses/locks.py` — Added `lock_is_held()`, moved from
  `codex.py`.
- `src/localtokens/harnesses/__init__.py` — Registered `agy`.
- `tests/conftest.py` — Added `FakeAgy` and the protobuf builders.
- `tests/test_agy_harness.py`, `tests/test_cli.py` — Added the `agy` tests.
  The unknown harness name in tests is now `cursor`.
- `README.md`, `docs/roadmap.md` — Added `agy` usage and the phase 3
  specification.

## 2026-12-10.8 Rewrite `README.md` and push to `origin`

Author: zparmley, claude-code/claude-fable-5-2
Areas: docs

### Summary

Committed phase 3, rewrote `README.md` so that it is accurate for all three
harnesses, and pushed `main` to `origin`.

### Outcomes

- `README.md` now has install steps, the key and range rules, the mark rules,
  a table of what the number includes for each harness, the error cases, and
  a `Limits` section.
- `main` is pushed to `origin` (`git@github.com:zparmley/localtokens.git`).
- Verification: `uv run pytest` passes (92 passed). The `uv tool install`
  commands in `README.md` were not run.

### Findings

- The repository has the remote `origin`; `zparmley` added it during the day.
  Before this session, `origin/main` was at the `--clear-mark` commit.
- Errors that the earlier `README.md` had: the development command
  `uv run localtokens` had no `--harness` and is a usage error; the text said
  that stdout always holds the number, but `--mark` and `--clear-mark` print
  nothing; the roadmap link described phase 1 only.

### Next Steps

- `zparmley`: run User Story 1 by hand from a separate terminal tab, check
  the count for a `claude` session that used subagents, and review the agent
  decisions D-035 through D-039.
- Resolve Q-012 when an `agy` session with child conversations exists to
  inspect.
- Phase 4 (per-model features) in `docs/roadmap.md`.

### Changelog

- `README.md` — Rewritten.

## 2026-12-10.9 Add token categories and `--breakdown`

Author: zparmley, claude-code/claude-fable-5-2
Areas: cli, harness, models

### Summary

Added four token categories to `TokenUsage` for all three harnesses, and the
`--breakdown` flag that prints them. The total that the CLI prints did not
change for any real session.

### Outcomes

- `TokenUsage` carries `input_tokens`, `cache_read_tokens`,
  `cache_write_tokens`, and `output_tokens`. `tokens` is now a property: the
  sum of the four.
- `localtokens --breakdown` prints the four categories and the total, for the
  selected range.
- Verification: `uv run pytest` passes (104 passed). Against real sessions:
  for `claude`, the `--breakdown` total was equal to the plain count for the
  same range; for `codex`, each category was equal to the value derived from
  the cumulative `thread_token_usage` of `codex` (input 489238 - 464768 =
  24470); for `agy`, the total was 297209760, as before the change.
- The files are not committed.

### Decisions

- **D-040**: By `zparmley`: report token use in four normalized categories
  (input, cache read, cache write, output), as an option. The plain count
  stays the default.
- **D-041**: By the agent, not reviewed: for `codex`, `cache_write_input_tokens`
  is a part of `input_tokens`, like `cached_input_tokens`. The `input` category
  is `input_tokens` minus both — `total_tokens` is `input_tokens +
  output_tokens` in all 223 inspected records, so a field outside
  `input_tokens` would not be in the total. No record has a non-zero
  `cache_write_input_tokens`, so this is not verified. The total is correct
  in both cases; only the split between `input` and `cache_write` can be
  wrong.
- **D-042**: By the agent, not reviewed: the flag is `--breakdown`. The output
  is five lines, `name number`, in the order `input`, `cache_read`,
  `cache_write`, `output`, `total`. `--breakdown` with `--now`, `--mark`, or
  `--clear-mark` is a usage error. (Rejected: JSON output; a thinking
  sub-figure of output, which `zparmley` did not ask for)
- **D-043**: By the agent: `CodexHarness` fails if a usage record has
  `input_tokens + output_tokens` not equal to `total_tokens`, or cached tokens
  greater than `input_tokens` — The category arithmetic depends on these
  rules (D-004).

### Findings

- All three harnesses report thinking or reasoning tokens as a part of output:
  `usage.output_tokens_details.thinking_tokens` (`claude`, seen in one
  session), `reasoning_output_tokens` (`codex`), `thinking_output_tokens`
  (`agy`).
- `claude` and `agy` report input and cache tokens as separate numbers.
  `codex` nests the cached tokens inside `input_tokens`.
- In real sessions, cache read tokens are most of the total (for example,
  `claude`: 2656614 of 2827510).

### Next Steps

- Commit and push the `--breakdown` work when `zparmley` asks.
- `zparmley`: run User Story 1 by hand from a separate terminal tab, check
  the count for a `claude` session that used subagents, and review the agent
  decisions D-035 through D-039, D-041, and D-042.
- Resolve Q-012 when an `agy` session with child conversations exists to
  inspect.
- Phase 4 (per-model features) in `docs/roadmap.md`.

### Changelog

- `src/localtokens/models.py` — `TokenUsage` has four category fields;
  `tokens` is a property; added `CATEGORIES`.
- `src/localtokens/harnesses/claude.py`, `codex.py`, `agy.py` — Fill the
  category fields. `codex.py` validates the usage record.
- `src/localtokens/cli.py` — Added `--breakdown`.
- `tests/` — Added category and `--breakdown` tests for each harness.
- `README.md`, `docs/roadmap.md` — Documented the categories and
  `--breakdown`.

## 2026-12-10.10 Make `--breakdown` print JSON

Author: zparmley, claude-code/claude-fable-5-2
Areas: cli

### Summary

Changed the output of `--breakdown` from text lines to JSON, as `zparmley`
asked.

### Outcomes

- `localtokens --breakdown` prints one JSON object on one line:
  `{"input": N, "cache_read": N, "cache_write": N, "output": N, "total": N}`.
- Verification: `uv run pytest` passes (104 passed). The JSON output was
  checked against the real `claude` and `codex` sessions in this directory.
- The `--breakdown` files are not committed.

### Decisions

- **D-044**: By `zparmley`: `--breakdown` prints JSON by default, not text.
  The agent chose one object on one line, with the keys in the order `input`,
  `cache_read`, `cache_write`, `output`, `total`. No text format exists.
  (Supersedes the output format in D-042; the flag name and the flag
  combinations of D-042 stay valid.)

### Next Steps

- Commit and push the `--breakdown` work when `zparmley` asks.
- `zparmley`: run User Story 1 by hand from a separate terminal tab, check
  the count for a `claude` session that used subagents, and review the agent
  decisions D-035 through D-039 and D-041.
- Resolve Q-012 when an `agy` session with child conversations exists to
  inspect.
- Phase 4 (per-model features) in `docs/roadmap.md`.

### Changelog

- `src/localtokens/cli.py` — `--breakdown` prints JSON.
- `tests/test_cli.py`, `README.md`, `docs/roadmap.md` — Updated for JSON.

## 2026-12-10.11 Add `--session` and `--auto-select-by-pid`

Author: zparmley, claude-code/claude-fable-5-2
Areas: cli, harness

### Summary

Added two more ways to select a session: by ID with `--session`, and by the
process that runs the command with `--auto-select-by-pid`. The selection by
directory did not change. `--auto-select-by-pid` is verified on a real session
for `claude` only.

### Outcomes

- `localtokens --harness=NAME --session=ID` selects the session with that ID
  for each harness, also if the session is ended or from another directory.
- `localtokens --auto-select-by-pid` selects the harness and the session that
  started the command.
- The error for more than one running session now points to `--session=ID`.
- Verification: `uv run pytest` passes (130 passed). Real checks: from inside
  the `claude` session of this work, `--auto-select-by-pid --now` selected
  that session (through `uv run`); `--session` gave the known totals for an
  ended `codex` session (57657) and an ended `agy` session (227459).
- Not verified: `--auto-select-by-pid` from inside `codex` or `agy` (Q-013).
- The files are not committed.

### Decisions

- **D-045**: By `zparmley`: `--session=ID` selects a session by ID. Without
  it, one running session in the directory is selected, and more than one is
  an error that lists the session IDs (as D-018).
- **D-046**: By `zparmley`: `--auto-select-by-pid` links the `localtokens`
  process to the running harness that started it, and selects the harness and
  the session, also if more than one session runs. `--harness` is then not
  given. (Amends D-012)
- **D-047**: By the agent, not reviewed: `--session=ID` checks only that the
  session exists. The session can be ended and can be from another directory
  — `zparmley` wrote "if session uuid exists, selects that one", and an
  explicit ID leaves nothing to resolve. D-015 and D-018 apply only without
  `--session`.
- **D-048**: By the agent, not reviewed: the link for `claude` is the nearest
  parent process with a session record. The link for `codex` is
  `$CODEX_THREAD_ID`, and for `agy` `$ANTIGRAVITY_CONVERSATION_ID`; the named
  session must hold its lock. Exactly one harness must give a link —
  A parent process ID identifies a `claude` session but not a `codex` thread.
  (Rejected: `$CLAUDE_CODE_SESSION_ID` for `claude`, because the process
  ladder is verified and gives the nearest session; a guess from the working
  directory, which is a fallback)
- **D-049**: By the agent: a session ID must match
  `[A-Za-z0-9][A-Za-z0-9_-]*`, and `--auto-select-by-pid` cannot be combined
  with `--harness` or `--session`. `--session` cannot be combined with
  `--clear-mark`.

### Findings

- Claude Code runs commands as child processes of the `claude` process, whose
  process ID names `~/.claude/sessions/{pid}.json`. It also sets
  `CLAUDE_CODE_SESSION_ID`, `CLAUDE_PID`, and `CLAUDECODE=1` for commands.
- One `codex app-server` process holds the lock of every thread and has the
  `codex-code-mode-host` child process. The process ladder of a command
  therefore cannot identify the thread.
- The `codex` binary contains the names `CODEX_THREAD_ID` and
  `CODEX_TOOL_CALL_ID`. The `agy` binary contains
  `ANTIGRAVITY_CONVERSATION_ID`.
- The `agy` process itself holds the presence lock of its conversation
  (`lsof` on the lock file shows the `agy` process ID). A link from a parent
  `agy` process ID to its conversation is possible with `lsof`, if Q-013 has
  the answer "no" for `agy`.
- `ancestor_pids()` in `src/localtokens/processes.py` reads parent process IDs
  with `ps -o ppid= -p PID`, which works on macOS and Linux.
- `ClaudeHarness.session_from_process()` does not compare the `procStart`
  field of the session record with the start time of the process.

### Open Questions

- **Q-013**: Do `codex` and `agy` set `CODEX_THREAD_ID` and
  `ANTIGRAVITY_CONVERSATION_ID` for the commands that they run? The names are
  in the binaries, but no command was run inside these harnesses to check.
  `--auto-select-by-pid` for `codex` and `agy` depends on the answer. To
  check: ask each harness to run `localtokens --auto-select-by-pid --now`.

### Next Steps

- Commit and push the `--breakdown` and session selection work when
  `zparmley` asks.
- Resolve Q-013: run `localtokens --auto-select-by-pid --now` from inside a
  `codex` session and an `agy` session.
- `zparmley`: run User Story 1 by hand from a separate terminal tab, check
  the count for a `claude` session that used subagents, and review the agent
  decisions D-035 through D-039, D-041, and D-047 through D-049.
- Resolve Q-012 when an `agy` session with child conversations exists to
  inspect.
- Phase 4 (per-model features) in `docs/roadmap.md`.

### Changelog

- `src/localtokens/processes.py` — Added `ancestor_pids()`.
- `src/localtokens/harnesses/base.py` — Added `session_from_process()` to the
  `Harness` protocol, and `validate_session_id()`.
- `src/localtokens/harnesses/__init__.py` — Added `auto_select()`;
  `get_harness()` takes a session ID.
- `src/localtokens/harnesses/claude.py`, `codex.py`, `agy.py` — The
  constructors take a session ID; added `session_from_process()`.
- `src/localtokens/cli.py` — Added `--session` and `--auto-select-by-pid`;
  `--harness` is optional at the parser level.
- `tests/test_session_selection.py` — Added.
- `README.md`, `docs/roadmap.md` — Documented session selection.

## 2026-12-10.12 Record the `--auto-select-by-pid` check for `codex` and `agy`

Author: zparmley, claude-code/claude-fable-5-2
Areas: docs, harness

### Summary

`zparmley` verified `--auto-select-by-pid` from inside `codex` and `agy`.
Removed the "not verified" notes from `README.md` and `docs/roadmap.md`. No
code changed.

### Outcomes

- `--auto-select-by-pid` is verified on real sessions for all three
  harnesses.
- Verification: `uv run pytest` passes (130 passed).
- The documentation change is not committed.

### Decisions

- **D-050**: `codex` sets `CODEX_THREAD_ID` and `agy` sets
  `ANTIGRAVITY_CONVERSATION_ID` for the commands that they run, so the links
  of D-048 stay as they are — `zparmley` reported that
  `--auto-select-by-pid` works from inside both harnesses. The agent did not
  see the output. (Resolves Q-013)

### Next Steps

- Commit and push the documentation change of this entry when `zparmley`
  asks.
- `zparmley` decides what is next. The agent proposed, in this order: check
  the count for a real `claude` session that used subagents; phase 4
  (`--model`, `list-models`) in `docs/roadmap.md`; add a license file, because
  the repository is public.
- Resolve Q-012 when an `agy` session with child conversations exists to
  inspect.
- `zparmley`: review the agent decisions D-035 through D-039, D-041, and D-047
  through D-049.

### Changelog

- `README.md`, `docs/roadmap.md` — Removed the notes that said
  `--auto-select-by-pid` is not verified for `codex` and `agy`.
