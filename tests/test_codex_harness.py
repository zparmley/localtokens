from pathlib import Path

import pytest

from localtokens.errors import SessionError
from localtokens.harnesses.codex import CodexHarness

from conftest import THREAD, FakeCodex, codex_main_log, event, meta, usage_record

OTHER = "01a00000-0000-7000-8000-000000000002"
CHILD = "01a00000-0000-7000-8000-000000000003"


def harness(fake: FakeCodex) -> CodexHarness:
    return CodexHarness(fake.cwd, home=fake.home)


def total(fake: FakeCodex, **range_) -> int:
    return sum(usage.tokens for usage in harness(fake).get_token_usages(**range_))


def test_counts_total_tokens_of_each_usage_record(codex_session: FakeCodex) -> None:
    usages = harness(codex_session).get_token_usages()
    assert [(u.key, u.tokens, u.model) for u in usages] == [
        (3, 10, "gpt-test"),
        (5, 100, "gpt-test"),
        (6, 1000, "gpt-other"),
    ]
    assert all(u.harness == "codex" for u in usages)


def test_now_and_session_id(codex_session: FakeCodex) -> None:
    assert harness(codex_session).get_now() == 6
    assert harness(codex_session).get_session_id() == THREAD


def test_after_excludes_the_key_and_until_includes_it(codex_session: FakeCodex) -> None:
    assert total(codex_session, after=5) == 1000
    assert total(codex_session, until=5) == 110
    for key in range(0, 7):
        assert total(codex_session, after=key) + total(codex_session, until=key) == 1110


def test_child_thread_usage_counts_with_a_key_from_its_timestamp(codex_session: FakeCodex) -> None:
    codex_session.write_log(
        [
            meta(CHILD, codex_session.cwd, 4, session=THREAD),
            usage_record(4, 5),  # equal to main line 4 -> key 4
            usage_record(30, 500),  # later than every main line -> key 6
        ],
        thread=CHILD,
    )
    usages = harness(codex_session).get_token_usages()
    assert [(u.key, u.tokens) for u in usages] == [
        (3, 10), (4, 5), (5, 100), (6, 1000), (6, 500),
    ]
    assert total(codex_session, until=4) == 15
    assert total(codex_session, after=4) == 1600


def test_a_running_child_thread_is_not_a_second_session(codex_session: FakeCodex) -> None:
    codex_session.write_log(
        [meta(CHILD, codex_session.cwd, 4, session=THREAD), usage_record(4, 5)],
        thread=CHILD,
    )
    codex_session.add_running_thread(CHILD)
    assert harness(codex_session).get_session_id() == THREAD
    assert total(codex_session) == 1115


def test_logs_of_other_sessions_are_ignored(codex_session: FakeCodex) -> None:
    codex_session.write_log([meta(OTHER, codex_session.cwd), usage_record(1, 9999)], thread=OTHER)
    codex_session.write_log(
        [meta(CHILD, codex_session.cwd, session=OTHER), usage_record(1, 7777)], thread=CHILD
    )
    assert total(codex_session) == 1110


def test_no_lock_file_is_no_running_session(fake_codex: FakeCodex) -> None:
    fake_codex.write_log(codex_main_log(fake_codex.cwd))
    with pytest.raises(SessionError, match="No running codex session"):
        harness(fake_codex)


def test_a_lock_file_that_no_process_holds_is_not_a_running_session(fake_codex: FakeCodex) -> None:
    fake_codex.write_log(codex_main_log(fake_codex.cwd))
    fake_codex.add_stale_lock(THREAD)
    with pytest.raises(SessionError, match="No running codex session"):
        harness(fake_codex)


def test_a_session_in_another_directory_does_not_match(fake_codex: FakeCodex, tmp_path: Path) -> None:
    fake_codex.add_running_thread()
    fake_codex.write_log(codex_main_log(tmp_path / "elsewhere"))
    with pytest.raises(SessionError, match="No running codex session"):
        harness(fake_codex)


def test_two_running_sessions_is_an_error(codex_session: FakeCodex) -> None:
    codex_session.add_running_thread(OTHER)
    codex_session.write_log([meta(OTHER, codex_session.cwd)], thread=OTHER)
    with pytest.raises(SessionError, match="More than one running codex session") as error:
        harness(codex_session)
    assert THREAD in str(error.value) and OTHER in str(error.value)


def test_a_running_thread_without_a_log_is_an_error(codex_session: FakeCodex) -> None:
    codex_session.add_running_thread(OTHER)
    with pytest.raises(SessionError, match="has no log"):
        harness(codex_session)


def test_a_log_that_does_not_start_with_session_meta_is_an_error(fake_codex: FakeCodex) -> None:
    fake_codex.add_running_thread()
    fake_codex.write_log([event(1)])
    with pytest.raises(SessionError, match="does not start with a session_meta"):
        harness(fake_codex)


def test_a_usage_record_without_total_tokens_is_an_error(codex_session: FakeCodex) -> None:
    codex_session.append_log(
        [{"type": "token_usage_record", "timestamp": "2026-12-10T10:00:09Z", "payload": {"usage": {}}}]
    )
    with pytest.raises(SessionError, match="line 7 has a token_usage_record"):
        harness(codex_session).get_token_usages()


def test_a_line_without_a_newline_is_not_a_line_yet(codex_session: FakeCodex) -> None:
    with codex_session.log_path().open("a") as log:
        log.write('{"type": "token_usage_record", "payl')
    assert harness(codex_session).get_now() == 6
    assert total(codex_session) == 1110


def test_categories_do_not_overlap(codex_session: FakeCodex) -> None:
    record = usage_record(7, 0)
    record["payload"]["usage"] = {
        "input_tokens": 100,
        "cached_input_tokens": 60,
        "cache_write_input_tokens": 15,
        "output_tokens": 30,
        "reasoning_output_tokens": 20,
        "total_tokens": 130,
    }
    codex_session.append_log([record])
    usage = harness(codex_session).get_token_usages(after=6)[0]
    assert (usage.input_tokens, usage.cache_read_tokens, usage.cache_write_tokens, usage.output_tokens) == (25, 60, 15, 30)
    assert usage.tokens == 130


@pytest.mark.parametrize(
    "usage",
    [
        {"input_tokens": 10, "output_tokens": 5, "total_tokens": 16},
        {"input_tokens": 10, "cached_input_tokens": 11, "output_tokens": 5, "total_tokens": 15},
    ],
)
def test_a_usage_record_with_parts_that_do_not_add_up_is_an_error(codex_session: FakeCodex, usage: dict) -> None:
    record = usage_record(7, 0)
    record["payload"]["usage"] = usage
    codex_session.append_log([record])
    with pytest.raises(SessionError, match="line 7 has a token_usage_record"):
        harness(codex_session).get_token_usages()


def test_an_empty_sibling_thread_log_is_skipped(codex_session: FakeCodex) -> None:
    # A thread that has just started has a log with no line yet.
    codex_session.log_path(CHILD).write_text("")
    assert total(codex_session) == 1110
