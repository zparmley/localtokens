"""Builders for synthetic Claude Code and Codex session data.

Tests never read the real `~/.claude` or `~/.codex`. `FakeClaude` and
`FakeCodex` write the same layouts under a temporary home directory.
"""

import fcntl
import json
import os
from pathlib import Path

import pytest

SESSION = "11111111-aaaa-4bbb-8ccc-000000000001"


def ts(second: int) -> str:
    return f"2026-12-10T10:00:{second:02d}.000Z"


def assistant(message_id: str, second: int, tokens: tuple[int, int, int, int], model: str = "claude-test") -> dict:
    """An assistant line. `tokens` is (input, cache write, cache read, output)."""
    return {
        "type": "assistant",
        "timestamp": ts(second),
        "message": {
            "id": message_id,
            "model": model,
            "usage": {
                "input_tokens": tokens[0],
                "cache_creation_input_tokens": tokens[1],
                "cache_read_input_tokens": tokens[2],
                "output_tokens": tokens[3],
            },
        },
    }


def user(second: int) -> dict:
    return {"type": "user", "timestamp": ts(second), "message": {"content": "hi"}}


class FakeClaude:
    def __init__(self, home: Path, cwd: Path) -> None:
        self.home = home
        self.cwd = cwd
        self.sessions = home / ".claude" / "sessions"
        self.project = home / ".claude" / "projects" / "-encoded-cwd"
        self.sessions.mkdir(parents=True)
        self.project.mkdir(parents=True)

    def add_running_session(self, session: str = SESSION, pid: int | None = None, cwd: Path | None = None) -> None:
        pid = os.getpid() if pid is None else pid
        record = {"pid": pid, "sessionId": session, "cwd": str(cwd or self.cwd)}
        (self.sessions / f"{pid}.json").write_text(json.dumps(record))

    def log_path(self, session: str = SESSION) -> Path:
        return self.project / f"{session}.jsonl"

    def write_log(self, records: list[dict], session: str = SESSION) -> None:
        self.log_path(session).write_text("".join(json.dumps(r) + "\n" for r in records))

    def append_log(self, records: list[dict], session: str = SESSION) -> None:
        with self.log_path(session).open("a") as log:
            log.writelines(json.dumps(r) + "\n" for r in records)

    def write_subagent_log(self, agent: str, records: list[dict], session: str = SESSION) -> None:
        directory = self.project / session / "subagents"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"agent-{agent}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A fake home and working directory; the process runs inside them."""
    home = tmp_path / "home"
    cwd = tmp_path / "work"
    home.mkdir()
    cwd.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(cwd)
    return home, cwd


@pytest.fixture
def fake(sandbox: tuple[Path, Path]) -> FakeClaude:
    return FakeClaude(*sandbox)


# A main log with 6 lines. Responses: m1 at line 3 (10 tokens, written on
# lines 2 and 3), m2 at line 5 (100 tokens), m3 at line 6 (1000 tokens).
MAIN_LOG = [
    user(1),
    assistant("m1", 2, (1, 2, 3, 4)),
    assistant("m1", 3, (1, 2, 3, 4)),
    user(4),
    assistant("m2", 5, (10, 20, 30, 40)),
    assistant("m3", 6, (100, 200, 300, 400), model="claude-other"),
]


@pytest.fixture
def session(fake: FakeClaude) -> FakeClaude:
    fake.add_running_session()
    fake.write_log(MAIN_LOG)
    return fake


THREAD = "01a00000-0000-7000-8000-000000000001"


def meta(thread: str, cwd: Path, second: int = 0, session: str | None = None) -> dict:
    """A `session_meta` line. `session` makes the thread a child of that session."""
    payload = {"id": thread, "session_id": session or thread, "cwd": str(cwd)}
    if session is not None:
        payload["parent_thread_id"] = session
    return {"type": "session_meta", "timestamp": ts(second), "payload": payload}


def usage_record(second: int, total: int, model: str = "gpt-test") -> dict:
    return {
        "type": "token_usage_record",
        "timestamp": ts(second),
        "payload": {
            "model": model,
            "usage": {
                "input_tokens": total - 1,
                "cached_input_tokens": total - 2,
                "output_tokens": 1,
                "reasoning_output_tokens": 1,
                "total_tokens": total,
            },
        },
    }


def event(second: int) -> dict:
    return {"type": "event_msg", "timestamp": ts(second), "payload": {"type": "token_count"}}


class FakeCodex:
    def __init__(self, home: Path, cwd: Path) -> None:
        self.home = home
        self.cwd = cwd
        self.locks = home / ".codex" / "thread-writer-locks"
        self.day = home / ".codex" / "sessions" / "2026" / "12" / "10"
        self.locks.mkdir(parents=True)
        self.day.mkdir(parents=True)
        (self.locks / ".coordination.lock").touch()
        self._held: list[int] = []

    def lock_path(self, thread: str = THREAD) -> Path:
        return self.locks / f"{thread}.lock"

    def add_running_thread(self, thread: str = THREAD) -> None:
        """Create the lock file and hold a real `flock` lock on it."""
        descriptor = os.open(self.lock_path(thread), os.O_CREAT | os.O_RDWR)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self._held.append(descriptor)

    def add_stale_lock(self, thread: str) -> None:
        self.lock_path(thread).touch()

    def log_path(self, thread: str = THREAD) -> Path:
        return self.day / f"rollout-2026-12-10T10-00-00-{thread}.jsonl"

    def write_log(self, records: list[dict], thread: str = THREAD) -> None:
        self.log_path(thread).write_text("".join(json.dumps(r) + "\n" for r in records))

    def append_log(self, records: list[dict], thread: str = THREAD) -> None:
        with self.log_path(thread).open("a") as log:
            log.writelines(json.dumps(r) + "\n" for r in records)

    def close(self) -> None:
        for descriptor in self._held:
            os.close(descriptor)


@pytest.fixture
def fake_codex(sandbox: tuple[Path, Path]):
    codex = FakeCodex(*sandbox)
    yield codex
    codex.close()


def codex_main_log(cwd: Path) -> list[dict]:
    """A main log with 6 lines. Usages: line 3 (10), line 5 (100), line 6 (1000)."""
    return [
        meta(THREAD, cwd, 1),
        event(2),
        usage_record(3, 10),
        event(4),
        usage_record(5, 100),
        usage_record(6, 1000, model="gpt-other"),
    ]


@pytest.fixture
def codex_session(fake_codex: FakeCodex) -> FakeCodex:
    fake_codex.add_running_thread()
    fake_codex.write_log(codex_main_log(fake_codex.cwd))
    return fake_codex
