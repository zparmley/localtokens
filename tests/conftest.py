"""Builders for synthetic Claude Code session data.

Tests never read the real `~/.claude`. `FakeClaude` writes the same layout
under a temporary home directory.
"""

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
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    """A fake home and working directory; the process runs inside them."""
    home = tmp_path / "home"
    cwd = tmp_path / "work"
    home.mkdir()
    cwd.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(cwd)
    return FakeClaude(home, cwd)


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
