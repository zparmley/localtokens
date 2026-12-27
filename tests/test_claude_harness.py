import subprocess
import sys
from pathlib import Path

import pytest

from localtokens.errors import SessionError
from localtokens.harnesses.claude import ClaudeHarness

from conftest import SESSION, FakeClaude, assistant, user

OTHER = "22222222-aaaa-4bbb-8ccc-000000000002"


def harness(fake: FakeClaude) -> ClaudeHarness:
    return ClaudeHarness(fake.cwd, home=fake.home)


def total(fake: FakeClaude, **range_) -> int:
    return sum(usage.tokens for usage in harness(fake).get_token_usages(**range_))


def dead_pid() -> int:
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    return process.pid


def test_counts_each_response_once_and_sums_all_token_fields(session: FakeClaude) -> None:
    usages = harness(session).get_token_usages()
    assert [(u.key, u.tokens, u.model) for u in usages] == [
        (3, 10, "claude-test"),
        (5, 100, "claude-test"),
        (6, 1000, "claude-other"),
    ]
    assert all(u.harness == "claude" for u in usages)


def test_now_is_the_last_line_number(session: FakeClaude) -> None:
    assert harness(session).get_now() == 6
    assert harness(session).get_session_id() == SESSION


def test_after_excludes_the_key_and_until_includes_it(session: FakeClaude) -> None:
    assert total(session, after=5) == 1000
    assert total(session, until=5) == 110
    assert total(session, after=3, until=5) == 100
    for key in range(0, 7):
        assert total(session, after=key) + total(session, until=key) == 1110


def test_duplicate_lines_of_a_response_count_at_the_last_line(session: FakeClaude) -> None:
    # m1 is on lines 2 and 3; a range that ends at line 2 does not hold it.
    assert total(session, until=2) == 0
    assert total(session, after=2) == 1110


def test_a_line_without_a_newline_is_not_a_line_yet(session: FakeClaude) -> None:
    with session.log_path().open("a") as log:
        log.write('{"type": "assistant", "message": {"id": "m4", "usa')
    assert harness(session).get_now() == 6
    assert total(session) == 1110


def test_a_complete_line_that_is_not_json_is_an_error(session: FakeClaude) -> None:
    with session.log_path().open("a") as log:
        log.write("not json\n")
    with pytest.raises(SessionError, match="line 7 is not valid JSON"):
        harness(session).get_now()


def test_a_usage_without_required_fields_is_an_error(session: FakeClaude) -> None:
    session.append_log([{"type": "assistant", "message": {"id": "m9", "usage": {"output_tokens": 1}}}])
    with pytest.raises(SessionError, match="line 7 has a usage object"):
        harness(session).get_token_usages()


def test_subagent_usage_gets_the_key_of_the_last_earlier_or_equal_main_line(session: FakeClaude) -> None:
    session.write_subagent_log(
        "a1",
        [
            user(4),
            assistant("s1", 4, (5, 0, 0, 0)),  # equal to main line 4 -> key 4
            assistant("s2", 5, (0, 0, 0, 1)),  # written on two lines
            assistant("s2", 5, (0, 0, 0, 50)),  # equal to main line 5 -> key 5
            assistant("s3", 30, (500, 0, 0, 0)),  # later than every main line -> key 6
        ],
    )
    usages = harness(session).get_token_usages()
    assert [(u.key, u.tokens) for u in usages] == [
        (3, 10), (4, 5), (5, 100), (5, 50), (6, 1000), (6, 500),
    ]
    assert total(session, until=4) == 15
    assert total(session, after=4) == 1650
    assert total(session, after=5) == 1500


def test_subagent_usage_earlier_than_every_main_line_gets_key_zero(session: FakeClaude) -> None:
    session.write_subagent_log("a1", [assistant("s1", 0, (7, 0, 0, 0))])
    assert harness(session).get_token_usages()[0].key == 0
    assert total(session, until=1) == 7


def test_subagent_usage_without_timestamp_is_an_error(session: FakeClaude) -> None:
    record = assistant("s1", 4, (5, 0, 0, 0))
    del record["timestamp"]
    session.write_subagent_log("a1", [record])
    with pytest.raises(SessionError, match="no timestamp"):
        harness(session).get_token_usages()


def test_no_running_session_is_an_error_even_if_logs_exist(fake: FakeClaude) -> None:
    fake.write_log([user(1)])
    with pytest.raises(SessionError, match="No running claude session"):
        harness(fake)


def test_a_session_record_of_a_dead_process_is_not_a_running_session(fake: FakeClaude) -> None:
    fake.add_running_session(pid=dead_pid())
    fake.write_log([user(1)])
    with pytest.raises(SessionError, match="No running claude session"):
        harness(fake)


def test_a_session_in_another_directory_does_not_match(fake: FakeClaude, tmp_path: Path) -> None:
    fake.add_running_session(cwd=tmp_path / "elsewhere")
    fake.write_log([user(1)])
    with pytest.raises(SessionError, match="No running claude session"):
        harness(fake)


def test_two_running_sessions_is_an_error(fake: FakeClaude) -> None:
    fake.write_log([user(1)])
    fake.write_log([user(1)], session=OTHER)
    always_running = lambda pid: True
    fake.add_running_session(pid=1001)
    fake.add_running_session(session=OTHER, pid=1002)
    with pytest.raises(SessionError, match="More than one running claude session") as error:
        ClaudeHarness(fake.cwd, home=fake.home, is_running=always_running)
    assert SESSION in str(error.value) and OTHER in str(error.value)


def test_logs_of_ended_sessions_are_ignored(session: FakeClaude) -> None:
    session.write_log([assistant("old", 1, (9999, 0, 0, 0))], session=OTHER)
    assert total(session) == 1110


def test_a_running_session_without_a_log_is_an_error(fake: FakeClaude) -> None:
    fake.add_running_session()
    with pytest.raises(SessionError, match="has no session log"):
        harness(fake)


def test_a_session_record_that_is_not_valid_is_an_error(session: FakeClaude) -> None:
    (session.sessions / "77.json").write_text("{broken")
    with pytest.raises(SessionError, match="Cannot read claude session record"):
        harness(session)


def test_usage_has_the_four_categories(session: FakeClaude) -> None:
    usage = harness(session).get_token_usages(after=5)[0]
    # m3 is (input, cache write, cache read, output) = (100, 200, 300, 400).
    assert (usage.input_tokens, usage.cache_read_tokens, usage.cache_write_tokens, usage.output_tokens) == (100, 300, 200, 400)
    assert usage.tokens == 1000


def test_a_main_log_that_ends_mid_character_is_read(session: FakeClaude) -> None:
    partial = '{"type": "assistant", "note": "'.encode() + "€".encode("utf-8")[:2]
    with session.log_path().open("ab") as log:
        log.write(partial)
    assert harness(session).get_now() == 6
    assert total(session) == 1110
