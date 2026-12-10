"""`--session` and `--auto-select-by-pid`."""

import json
import os

import pytest

from localtokens.cli import main
from localtokens.processes import ancestor_pids

from conftest import (
    CONVERSATION,
    SESSION,
    THREAD,
    FakeAgy,
    FakeClaude,
    FakeCodex,
    assistant,
    codex_main_log,
    meta,
    usage_record,
)

OTHER_SESSION = "22222222-aaaa-4bbb-8ccc-000000000002"
OTHER_THREAD = "01a00000-0000-7000-8000-000000000002"
OTHER_CONVERSATION = "a0000000-0000-4000-8000-000000000002"
AUTO = "--auto-select-by-pid"


def run(capsys, *argv: str) -> tuple[int, str, str]:
    status = main(list(argv))
    captured = capsys.readouterr()
    return status, captured.out, captured.err


@pytest.fixture(autouse=True)
def no_harness_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """The tests can run inside a harness; remove its links to this process."""
    monkeypatch.delenv("CODEX_THREAD_ID", raising=False)
    monkeypatch.delenv("ANTIGRAVITY_CONVERSATION_ID", raising=False)


# --session


def test_session_selects_an_ended_claude_session(fake: FakeClaude, capsys) -> None:
    fake.write_log([assistant("m1", 1, (1, 2, 3, 4))])
    assert run(capsys, "--harness=claude", f"--session={SESSION}") == (0, "10\n", "")
    assert run(capsys, "--harness=claude")[0] == 1


def test_session_selects_one_of_two_running_claude_sessions(session: FakeClaude, capsys) -> None:
    session.write_log([assistant("x1", 1, (7, 0, 0, 0))], session=OTHER_SESSION)
    session.add_running_session(session=OTHER_SESSION, pid=os.getppid())
    status, out, err = run(capsys, "--harness=claude")
    assert (status, out) == (1, "")
    assert SESSION in err and OTHER_SESSION in err and "--session=ID" in err
    assert run(capsys, "--harness=claude", f"--session={OTHER_SESSION}") == (0, "7\n", "")
    assert run(capsys, "--harness=claude", f"--session={SESSION}") == (0, "1110\n", "")


def test_session_selects_an_ended_codex_session_from_another_directory(
    fake_codex: FakeCodex, tmp_path, capsys
) -> None:
    fake_codex.write_log(codex_main_log(tmp_path / "elsewhere"))
    assert run(capsys, "--harness=codex", f"--session={THREAD}") == (0, "1110\n", "")


def test_session_selects_an_ended_agy_session(fake_agy: FakeAgy, capsys) -> None:
    fake_agy.create_database()
    fake_agy.add_step(0, usage=(1, 2, 3, 4))
    assert run(capsys, "--harness=agy", f"--session={CONVERSATION}") == (0, "10\n", "")


@pytest.mark.parametrize("harness", ["claude", "codex", "agy"])
def test_a_session_that_does_not_exist_is_an_error(
    fake: FakeClaude, fake_codex: FakeCodex, fake_agy: FakeAgy, capsys, harness: str
) -> None:
    status, out, err = run(capsys, f"--harness={harness}", "--session=aaaa-bbbb")
    assert (status, out) == (1, "")
    assert f"No {harness} session aaaa-bbbb found" in err


@pytest.mark.parametrize("bad", ["../x", "*", "a/b", "a b", "-x"])
def test_a_session_id_with_unsafe_characters_is_an_error(session: FakeClaude, capsys, bad: str) -> None:
    status, out, err = run(capsys, "--harness=claude", f"--session={bad}")
    assert (status, out) == (1, "")
    assert "is not a valid claude session ID" in err


def test_a_mark_is_bound_to_the_selected_session(session: FakeClaude, capsys) -> None:
    session.write_log([assistant("x1", 1, (7, 0, 0, 0))], session=OTHER_SESSION)
    assert run(capsys, "--harness=claude", f"--session={OTHER_SESSION}", "--mark")[0] == 0
    marks = json.loads((session.cwd / ".localtokens-mark").read_text())
    assert marks == {"claude": {"session": OTHER_SESSION, "key": 1}}
    assert run(capsys, "--harness=claude", f"--session={OTHER_SESSION}", "--after-mark")[1] == "0\n"
    # The running session of the directory is another session.
    status, _, err = run(capsys, "--harness=claude", "--after-mark")
    assert status == 1 and OTHER_SESSION in err and SESSION in err


# --auto-select-by-pid


def test_ancestor_pids_start_at_the_parent_and_stop_before_process_1() -> None:
    ancestors = ancestor_pids()
    assert ancestors[0] == os.getppid()
    assert 1 not in ancestors and os.getpid() not in ancestors
    assert len(set(ancestors)) == len(ancestors)


def test_auto_select_finds_the_claude_session_of_a_parent_process(fake: FakeClaude, capsys) -> None:
    # The session record names a real parent process of the test. Another
    # claude session also runs in the directory; auto-select is not confused.
    fake.write_log([assistant("m1", 1, (1, 2, 3, 4))])
    fake.add_running_session(pid=ancestor_pids()[-1])
    fake.write_log([assistant("x1", 1, (7, 0, 0, 0))], session=OTHER_SESSION)
    fake.add_running_session(session=OTHER_SESSION, pid=os.getpid())
    assert run(capsys, "--harness=claude")[0] == 1
    assert run(capsys, AUTO) == (0, "10\n", "")
    assert run(capsys, AUTO, "--now") == (0, "1\n", "")


def test_auto_select_takes_the_nearest_claude_parent(fake: FakeClaude, capsys) -> None:
    ancestors = ancestor_pids()
    fake.write_log([assistant("m1", 1, (1, 2, 3, 4))])
    fake.add_running_session(pid=ancestors[-1])
    fake.write_log([assistant("x1", 1, (7, 0, 0, 0))], session=OTHER_SESSION)
    fake.add_running_session(session=OTHER_SESSION, pid=ancestors[0])
    assert run(capsys, AUTO) == (0, "7\n", "")


def test_auto_select_finds_the_codex_thread_in_the_environment(
    codex_session: FakeCodex, monkeypatch, capsys
) -> None:
    codex_session.add_running_thread(OTHER_THREAD)
    codex_session.write_log(
        [meta(OTHER_THREAD, codex_session.cwd), usage_record(1, 70)], thread=OTHER_THREAD
    )
    monkeypatch.setenv("CODEX_THREAD_ID", OTHER_THREAD)
    assert run(capsys, "--harness=codex")[0] == 1  # two running sessions
    assert run(capsys, AUTO) == (0, "70\n", "")


def test_auto_select_finds_the_agy_conversation_in_the_environment(
    agy_session: FakeAgy, monkeypatch, capsys
) -> None:
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", CONVERSATION)
    assert run(capsys, AUTO) == (0, "1110\n", "")
    assert run(capsys, AUTO, "--mark") == (0, "", "")
    marks = json.loads((agy_session.cwd / ".localtokens-mark").read_text())
    assert marks == {"agy": {"session": CONVERSATION, "key": 5}}
    assert run(capsys, AUTO, "--clear-mark") == (0, "", "")


@pytest.mark.parametrize(
    "variable, value, message",
    [
        ("CODEX_THREAD_ID", OTHER_THREAD, "that thread is not running"),
        ("ANTIGRAVITY_CONVERSATION_ID", OTHER_CONVERSATION, "that conversation is not running"),
    ],
)
def test_auto_select_fails_if_the_environment_names_a_session_that_does_not_run(
    fake_codex: FakeCodex, fake_agy: FakeAgy, monkeypatch, capsys, variable, value, message
) -> None:
    monkeypatch.setenv(variable, value)
    status, out, err = run(capsys, AUTO)
    assert (status, out) == (1, "")
    assert message in err


def test_auto_select_without_a_link_is_an_error(session: FakeClaude, capsys) -> None:
    # A claude session runs in the directory, but no parent process is claude.
    fake_pid = 4_000_000
    (session.sessions / f"{os.getpid()}.json").unlink()
    session.add_running_session(pid=fake_pid)
    status, out, err = run(capsys, AUTO)
    assert (status, out) == (1, "")
    assert "Cannot link this process to a running harness session" in err


def test_auto_select_with_links_to_two_harnesses_is_an_error(
    fake: FakeClaude, codex_session: FakeCodex, monkeypatch, capsys
) -> None:
    fake.write_log([assistant("m1", 1, (1, 2, 3, 4))])
    fake.add_running_session(pid=os.getppid())
    monkeypatch.setenv("CODEX_THREAD_ID", THREAD)
    status, out, err = run(capsys, AUTO)
    assert (status, out) == (1, "")
    assert "links to more than one harness session" in err
    assert f"claude {SESSION}" in err and f"codex {THREAD}" in err


@pytest.mark.parametrize(
    "argv",
    [
        [AUTO, "--harness=claude"],
        [AUTO, f"--session={SESSION}"],
        [f"--session={SESSION}"],
        ["--harness=claude", f"--session={SESSION}", "--clear-mark"],
    ],
)
def test_selection_usage_errors(session: FakeClaude, capsys, argv: list[str]) -> None:
    status, out, err = run(capsys, *argv)
    assert (status, out) == (2, "")
    assert err.startswith("localtokens: usage error:")
