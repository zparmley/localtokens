import json

import pytest

from localtokens.cli import main

from conftest import CONVERSATION, SESSION, THREAD, FakeAgy, FakeClaude, FakeCodex, assistant, usage_record

OTHER = "22222222-aaaa-4bbb-8ccc-000000000002"
C = "--harness=claude"


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    status = main(list(argv))
    captured = capsys.readouterr()
    return status, captured.out, captured.err


def test_default_command_prints_only_the_number(session: FakeClaude, capsys) -> None:
    assert run(capsys, C) == (0, "1110\n", "")


def test_harness_value_can_be_a_separate_argument(session: FakeClaude, capsys) -> None:
    assert run(capsys, "--harness", "claude") == (0, "1110\n", "")


def test_after_and_until(session: FakeClaude, capsys) -> None:
    assert run(capsys, C, "--after=5")[1] == "1000\n"
    assert run(capsys, C, "--until=5")[1] == "110\n"
    assert run(capsys, C, "--after=3", "--until", "5")[1] == "100\n"


def test_now_prints_the_key(session: FakeClaude, capsys) -> None:
    assert run(capsys, C, "--now") == (0, "6\n", "")


def test_mark_then_after_mark_and_until_mark(session: FakeClaude, capsys) -> None:
    assert run(capsys, C, "--mark") == (0, "", "")
    marks = json.loads((session.cwd / ".localtokens-mark").read_text())
    assert marks == {"claude": {"session": SESSION, "key": 6}}
    assert run(capsys, C, "--after-mark")[1] == "0\n"

    session.append_log([assistant("m4", 7, (1, 1, 1, 1))])
    assert run(capsys, C, "--after-mark")[1] == "4\n"
    assert run(capsys, C, "--until-mark")[1] == "1110\n"
    assert run(capsys, C)[1] == "1114\n"
    assert run(capsys, C, "--after-mark", "--until=7")[1] == "4\n"


def test_mark_keeps_the_marks_of_other_harnesses(session: FakeClaude, capsys) -> None:
    path = session.cwd / ".localtokens-mark"
    path.write_text(json.dumps({"codex": {"session": "x", "key": 87}}))
    assert run(capsys, C, "--mark")[0] == 0
    assert json.loads(path.read_text()) == {
        "codex": {"session": "x", "key": 87},
        "claude": {"session": SESSION, "key": 6},
    }


def test_after_mark_without_a_mark_file_is_an_error(session: FakeClaude, capsys) -> None:
    status, out, err = run(capsys, C, "--after-mark")
    assert (status, out) == (1, "")
    assert "No mark file" in err


def test_after_mark_without_a_mark_for_the_harness_is_an_error(session: FakeClaude, capsys) -> None:
    (session.cwd / ".localtokens-mark").write_text(json.dumps({"codex": {"session": "x", "key": 1}}))
    status, out, err = run(capsys, C, "--until-mark")
    assert (status, out) == (1, "")
    assert "no mark for harness 'claude'" in err


def test_a_mark_from_another_session_is_an_error(session: FakeClaude, capsys) -> None:
    (session.cwd / ".localtokens-mark").write_text(json.dumps({"claude": {"session": OTHER, "key": 2}}))
    status, out, err = run(capsys, C, "--after-mark")
    assert (status, out) == (1, "")
    assert OTHER in err and SESSION in err


def test_a_mark_file_that_is_not_valid_is_an_error(session: FakeClaude, capsys) -> None:
    (session.cwd / ".localtokens-mark").write_text('{"claude": 6}')
    assert run(capsys, C, "--after-mark")[0] == 1
    assert run(capsys, C, "--mark")[0] == 1
    assert (session.cwd / ".localtokens-mark").read_text() == '{"claude": 6}'


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--after=7"], "past the end"),
        (["--until=7"], "past the end"),
        (["--after=-1"], "negative"),
        (["--after=5", "--until=5"], "Empty range"),
        (["--after=5", "--until=4"], "Empty range"),
    ],
)
def test_range_errors(session: FakeClaude, capsys, argv: list[str], message: str) -> None:
    status, out, err = run(capsys, C, *argv)
    assert (status, out) == (1, "")
    assert message in err


@pytest.mark.parametrize(
    "argv",
    [
        [],
        [C, "--now", "--mark"],
        [C, "--clear-mark", "--mark"],
        [C, "--now", "--breakdown"],
        [C, "--mark", "--breakdown"],
        [C, "--clear-mark", "--breakdown"],
        [C, "--clear-mark", "--now"],
        [C, "--clear-mark", "--after=1"],
        [C, "--clear-mark", "--until-mark"],
        [C, "--now", "--after=1"],
        [C, "--mark", "--until=1"],
        [C, "--mark", "--after-mark"],
        [C, "--after=1", "--after-mark"],
        [C, "--until=1", "--until-mark"],
        [C, "--after-mark", "--until-mark"],
        [C, "--after=x"],
        [C, "--bogus"],
        [C, "extra"],
    ],
)
def test_usage_errors_exit_with_status_2(session: FakeClaude, capsys, argv: list[str]) -> None:
    status, out, err = run(capsys, *argv)
    assert (status, out) == (2, "")
    assert err.startswith("localtokens: usage error:")
    assert not (session.cwd / ".localtokens-mark").exists()


def test_unknown_harness_lists_the_known_names(session: FakeClaude, capsys) -> None:
    status, out, err = run(capsys, "--harness=cursor")
    assert (status, out) == (1, "")
    assert "Unknown harness 'cursor'. Known harnesses: agy, claude, codex." in err


def test_no_running_session_is_an_error(fake: FakeClaude, capsys) -> None:
    status, out, err = run(capsys, C)
    assert (status, out) == (1, "")
    assert "No running claude session" in err


def test_help_exits_with_status_0(capsys) -> None:
    status, out, _ = run(capsys, "--help")
    assert status == 0
    assert "--after-mark" in out


def test_user_story_1_marks_two_harnesses_in_one_directory(
    session: FakeClaude, codex_session: FakeCodex, capsys
) -> None:
    X = "--harness=codex"
    assert run(capsys, C, "--mark") == (0, "", "")
    assert run(capsys, X, "--mark") == (0, "", "")
    marks = json.loads((session.cwd / ".localtokens-mark").read_text())
    assert marks == {
        "claude": {"session": SESSION, "key": 6},
        "codex": {"session": THREAD, "key": 6},
    }

    session.append_log([assistant("m4", 7, (1, 1, 1, 1))])
    codex_session.append_log([usage_record(20, 70)])
    assert run(capsys, C, "--after-mark") == (0, "4\n", "")
    assert run(capsys, X, "--after-mark") == (0, "70\n", "")
    assert run(capsys, X, "--until-mark") == (0, "1110\n", "")
    assert run(capsys, X) == (0, "1180\n", "")
    assert run(capsys, X, "--now") == (0, "7\n", "")


MARKS = {"claude": {"session": SESSION, "key": 6}, "codex": {"session": THREAD, "key": 6}}


def test_clear_mark_removes_only_the_mark_of_the_harness(session: FakeClaude, capsys) -> None:
    path = session.cwd / ".localtokens-mark"
    path.write_text(json.dumps(MARKS))
    assert run(capsys, C, "--clear-mark") == (0, "", "")
    assert json.loads(path.read_text()) == {"codex": MARKS["codex"]}
    status, _, err = run(capsys, C, "--after-mark")
    assert status == 1 and "no mark for harness 'claude'" in err


def test_clear_mark_removes_the_file_when_no_mark_remains(session: FakeClaude, capsys) -> None:
    assert run(capsys, C, "--mark") == (0, "", "")
    assert run(capsys, C, "--clear-mark") == (0, "", "")
    assert not (session.cwd / ".localtokens-mark").exists()
    assert list(session.cwd.iterdir()) == []


def test_clear_mark_does_not_need_a_running_session(sandbox, capsys) -> None:
    _, cwd = sandbox
    (cwd / ".localtokens-mark").write_text(json.dumps(MARKS))
    assert run(capsys, "--harness=codex", "--clear-mark") == (0, "", "")
    assert json.loads((cwd / ".localtokens-mark").read_text()) == {"claude": MARKS["claude"]}


def test_clear_mark_without_a_mark_is_an_error(sandbox, capsys) -> None:
    _, cwd = sandbox
    status, out, err = run(capsys, C, "--clear-mark")
    assert (status, out) == (1, "") and "No mark file" in err

    (cwd / ".localtokens-mark").write_text(json.dumps({"codex": MARKS["codex"]}))
    status, out, err = run(capsys, C, "--clear-mark")
    assert (status, out) == (1, "") and "no mark for harness 'claude' to clear" in err
    assert json.loads((cwd / ".localtokens-mark").read_text()) == {"codex": MARKS["codex"]}


def test_clear_mark_with_an_unknown_harness_is_an_error(sandbox, capsys) -> None:
    _, cwd = sandbox
    (cwd / ".localtokens-mark").write_text(json.dumps({"cursor": {"session": "x", "key": 1}}))
    status, out, err = run(capsys, "--harness=cursor", "--clear-mark")
    assert (status, out) == (1, "") and "Unknown harness 'cursor'" in err
    assert (cwd / ".localtokens-mark").exists()


def test_agy_commands(agy_session: FakeAgy, capsys) -> None:
    A = "--harness=agy"
    assert run(capsys, A) == (0, "1110\n", "")
    assert run(capsys, A, "--now") == (0, "5\n", "")
    assert run(capsys, A, "--until=0") == (0, "0\n", "")
    assert run(capsys, A, "--mark") == (0, "", "")
    marks = json.loads((agy_session.cwd / ".localtokens-mark").read_text())
    assert marks == {"agy": {"session": CONVERSATION, "key": 5}}
    agy_session.add_step(6, usage=(1, 1, 1, 1))
    assert run(capsys, A, "--after-mark") == (0, "4\n", "")
    assert run(capsys, A, "--until-mark") == (0, "1110\n", "")


def test_breakdown_prints_four_categories_and_the_total(session: FakeClaude, capsys) -> None:
    # MAIN_LOG tokens are (input, cache write, cache read, output).
    assert run(capsys, C, "--breakdown") == (
        0,
        '{"input": 111, "cache_read": 333, "cache_write": 222, "output": 444, "total": 1110}\n',
        "",
    )


def test_breakdown_applies_to_the_range(session: FakeClaude, capsys) -> None:
    assert run(capsys, C, "--breakdown", "--after=3", "--until=5")[1] == (
        '{"input": 10, "cache_read": 30, "cache_write": 20, "output": 40, "total": 100}\n'
    )
    assert run(capsys, C, "--mark")[0] == 0
    assert run(capsys, C, "--breakdown", "--after-mark")[1] == (
        '{"input": 0, "cache_read": 0, "cache_write": 0, "output": 0, "total": 0}\n'
    )


def test_breakdown_for_codex(codex_session: FakeCodex, capsys) -> None:
    # Each usage_record(total) has 1 uncached input token, total - 2 cached
    # input tokens, and 1 output token.
    assert run(capsys, "--harness=codex", "--breakdown")[1] == (
        '{"input": 3, "cache_read": 1104, "cache_write": 0, "output": 3, "total": 1110}\n'
    )


def test_breakdown_for_agy(agy_session: FakeAgy, capsys) -> None:
    # Step usages are (input, output, cache write, cache read).
    assert run(capsys, "--harness=agy", "--breakdown")[1] == (
        '{"input": 111, "cache_read": 444, "cache_write": 333, "output": 222, "total": 1110}\n'
    )
