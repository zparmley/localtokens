import json
from pathlib import Path

import pytest

from localtokens.errors import SessionError
from localtokens.harnesses.agy import AgyHarness
from localtokens.harnesses.protobuf import ProtobufError, read_fields

from conftest import CONVERSATION, FakeAgy, pb_bytes, pb_int

OTHER = "a0000000-0000-4000-8000-000000000002"
CHILD = "a0000000-0000-4000-8000-000000000003"


def harness(fake: FakeAgy) -> AgyHarness:
    return AgyHarness(fake.cwd, home=fake.home)


def total(fake: FakeAgy, **range_) -> int:
    return sum(usage.tokens for usage in harness(fake).get_token_usages(**range_))


def test_counts_input_output_and_cache_tokens_of_each_step(agy_session: FakeAgy) -> None:
    usages = harness(agy_session).get_token_usages()
    assert [(u.key, u.tokens, u.harness) for u in usages] == [
        (2, 10, "agy"),
        (4, 100, "agy"),
        (5, 1000, "agy"),
    ]


def test_now_is_the_last_step_index(agy_session: FakeAgy) -> None:
    assert harness(agy_session).get_now() == 5
    assert harness(agy_session).get_session_id() == CONVERSATION


def test_after_excludes_the_key_and_until_includes_it(agy_session: FakeAgy) -> None:
    assert total(agy_session, after=4) == 1000
    assert total(agy_session, until=4) == 110
    for key in range(0, 6):
        assert total(agy_session, after=key) + total(agy_session, until=key) == 1110


def test_steps_in_the_write_ahead_log_count(agy_session: FakeAgy) -> None:
    import sqlite3

    writer = sqlite3.connect(agy_session.database())
    writer.execute("PRAGMA wal_autocheckpoint=0")
    writer.execute("INSERT INTO steps VALUES (6, 15, ?)", (pb_bytes(9, pb_int(2, 7)),))
    writer.commit()
    try:
        assert harness(agy_session).get_now() == 6
        assert total(agy_session) == 1117
    finally:
        writer.close()


def test_a_conversation_without_steps_has_no_current_key(fake_agy: FakeAgy) -> None:
    fake_agy.add_presence()
    fake_agy.add_summary()
    fake_agy.create_database()
    with pytest.raises(SessionError, match="has no steps yet"):
        harness(fake_agy).get_now()


def test_metadata_that_is_not_protobuf_is_an_error(agy_session: FakeAgy) -> None:
    agy_session.add_step(6, metadata=b"\x4a\x7f\x01")
    with pytest.raises(SessionError, match="step 6 has metadata"):
        harness(agy_session).get_token_usages()


def test_presence_file_that_no_process_holds_is_not_a_running_session(fake_agy: FakeAgy) -> None:
    fake_agy.add_presence(held=False)
    fake_agy.add_summary()
    fake_agy.create_database()
    with pytest.raises(SessionError, match="No running agy session"):
        harness(fake_agy)


def test_a_session_in_another_directory_does_not_match(fake_agy: FakeAgy, tmp_path: Path) -> None:
    fake_agy.add_presence()
    fake_agy.add_summary(cwd=tmp_path / "elsewhere")
    fake_agy.create_database()
    with pytest.raises(SessionError, match="No running agy session"):
        harness(fake_agy)


def test_any_workspace_of_the_conversation_matches(fake_agy: FakeAgy, tmp_path: Path) -> None:
    fake_agy.add_presence()
    uris = json.dumps([(tmp_path / "elsewhere").as_uri(), fake_agy.cwd.as_uri()])
    fake_agy.add_summary(workspace_uris=uris)
    fake_agy.create_database()
    assert harness(fake_agy).get_session_id() == CONVERSATION


def test_two_running_sessions_is_an_error(agy_session: FakeAgy) -> None:
    agy_session.add_presence(OTHER)
    agy_session.add_summary(OTHER)
    with pytest.raises(SessionError, match="More than one running agy session") as error:
        harness(agy_session)
    assert CONVERSATION in str(error.value) and OTHER in str(error.value)


def test_a_running_conversation_that_is_not_in_the_index_is_an_error(agy_session: FakeAgy) -> None:
    agy_session.add_presence(OTHER)
    with pytest.raises(SessionError, match="is not in"):
        harness(agy_session)


def test_a_running_conversation_without_a_database_is_an_error(fake_agy: FakeAgy) -> None:
    fake_agy.add_presence()
    fake_agy.add_summary()
    with pytest.raises(SessionError, match="has no database"):
        harness(fake_agy)


def test_a_running_child_conversation_is_not_a_second_session(agy_session: FakeAgy) -> None:
    # The child is running in the same directory, but its parent is another
    # conversation, so it does not belong to this session.
    agy_session.add_presence(CHILD)
    agy_session.add_summary(CHILD, parent=OTHER)
    assert harness(agy_session).get_session_id() == CONVERSATION


def test_a_session_with_child_conversations_is_an_error(agy_session: FakeAgy) -> None:
    agy_session.add_summary(CHILD, parent=CONVERSATION)
    with pytest.raises(SessionError, match="cannot count the tokens of agy child"):
        harness(agy_session)


def test_a_workspace_that_is_not_a_file_uri_is_an_error(fake_agy: FakeAgy) -> None:
    fake_agy.add_presence()
    fake_agy.add_summary(workspace_uris='["ssh://host/work"]')
    with pytest.raises(SessionError, match="not a file URI"):
        harness(fake_agy)


def test_read_fields_reads_each_wire_type() -> None:
    message = pb_int(1, 300) + pb_bytes(2, b"abc") + b"\x1d" + b"\x01\x02\x03\x04" + b"\x21" + bytes(8)
    assert list(read_fields(message)) == [
        (1, 0, 300),
        (2, 2, b"abc"),
        (3, 5, b"\x01\x02\x03\x04"),
        (4, 1, bytes(8)),
    ]


@pytest.mark.parametrize("message", [b"\x08", b"\x12\x05ab", b"\x0b", b"\x00\x01", b"\x1d\x01"])
def test_read_fields_rejects_bytes_that_are_not_a_message(message: bytes) -> None:
    with pytest.raises(ProtobufError):
        list(read_fields(message))


def test_usage_has_the_four_categories(agy_session: FakeAgy) -> None:
    usage = harness(agy_session).get_token_usages(after=4)[0]
    # Step 5 is (input, output, cache write, cache read) = (100, 200, 300, 400).
    assert (usage.input_tokens, usage.cache_read_tokens, usage.cache_write_tokens, usage.output_tokens) == (100, 400, 300, 200)
    assert usage.tokens == 1000
