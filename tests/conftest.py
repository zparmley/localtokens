"""Builders for synthetic Claude Code, Codex, and agy session data.

Tests never read the real `~/.claude`, `~/.codex`, or `~/.gemini`.
`FakeClaude`, `FakeCodex`, and `FakeAgy` write the same layouts under a
temporary home directory.
"""

import fcntl
import json
import os
import sqlite3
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


CONVERSATION = "a0000000-0000-4000-8000-000000000001"


def pb_varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def pb_int(number: int, value: int) -> bytes:
    return pb_varint(number << 3) + pb_varint(value)


def pb_bytes(number: int, value: bytes) -> bytes:
    return pb_varint(number << 3 | 2) + pb_varint(len(value)) + value


def agy_metadata(usage: tuple[int, int, int, int] | None) -> bytes:
    """Step metadata. `usage` is (input, output, cache write, cache read)."""
    metadata = pb_bytes(1, pb_int(1, 1796900000)) + pb_int(3, 2)
    if usage is not None:
        model_usage = (
            pb_int(1, 1532)  # model enum: not a token count
            + pb_int(2, usage[0])
            + pb_int(3, usage[1])
            + pb_int(4, usage[2])
            + pb_int(5, usage[3])
            + pb_int(6, 24)  # API provider: not a token count
            + pb_bytes(7, b"message-id")
            + pb_int(9, usage[1])  # thinking tokens: a part of output tokens
            + pb_int(10, 0)
        )
        metadata += pb_bytes(9, model_usage)
    return metadata + pb_int(11, 1532)


class FakeAgy:
    def __init__(self, home: Path, cwd: Path) -> None:
        self.home = home
        self.cwd = cwd
        self.root = home / ".gemini" / "antigravity-cli"
        self.presence = self.root / "presence"
        self.conversations = self.root / "conversations"
        self.presence.mkdir(parents=True)
        self.conversations.mkdir()
        self.index = self.root / "conversation_summaries.db"
        with sqlite3.connect(self.index) as db:
            db.execute(
                "CREATE TABLE conversation_summaries (conversation_id text, "
                "workspace_uris text NOT NULL, "
                "parent_conversation_id text NOT NULL DEFAULT '')"
            )
        self._held: list[int] = []

    def add_summary(self, conversation: str = CONVERSATION, cwd: Path | None = None, parent: str = "", workspace_uris: str | None = None) -> None:
        uris = workspace_uris or json.dumps([(cwd or self.cwd).as_uri()])
        with sqlite3.connect(self.index) as db:
            db.execute("INSERT INTO conversation_summaries VALUES (?, ?, ?)", (conversation, uris, parent))

    def add_presence(self, conversation: str = CONVERSATION, held: bool = True) -> None:
        """Create the presence lock file; `held` holds a real `flock` lock on it."""
        path = self.presence / f"{conversation}.lock"
        descriptor = os.open(path, os.O_CREAT | os.O_RDWR)
        if held:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._held.append(descriptor)
        else:
            os.close(descriptor)

    def database(self, conversation: str = CONVERSATION) -> Path:
        return self.conversations / f"{conversation}.db"

    def create_database(self, conversation: str = CONVERSATION) -> None:
        with sqlite3.connect(self.database(conversation)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE steps (idx integer PRIMARY KEY, step_type integer, metadata blob)")

    def add_step(self, idx: int, usage: tuple[int, int, int, int] | None = None, metadata: bytes | None = None, conversation: str = CONVERSATION) -> None:
        blob = metadata if metadata is not None else agy_metadata(usage)
        with sqlite3.connect(self.database(conversation)) as db:
            db.execute("INSERT INTO steps VALUES (?, ?, ?)", (idx, 15 if usage else 14, blob))

    def close(self) -> None:
        for descriptor in self._held:
            os.close(descriptor)


@pytest.fixture
def fake_agy(sandbox: tuple[Path, Path]):
    agy = FakeAgy(*sandbox)
    yield agy
    agy.close()


@pytest.fixture
def agy_session(fake_agy: FakeAgy) -> FakeAgy:
    """Steps 0 to 5. Usages: step 2 (10), step 4 (100), step 5 (1000)."""
    fake_agy.add_presence()
    fake_agy.add_summary()
    fake_agy.create_database()
    fake_agy.add_step(0)
    fake_agy.add_step(1)
    fake_agy.add_step(2, usage=(1, 2, 3, 4))
    fake_agy.add_step(3)
    fake_agy.add_step(4, usage=(10, 20, 30, 40))
    fake_agy.add_step(5, usage=(100, 200, 300, 400))
    return fake_agy
