from pathlib import Path

import pytest

from localtokens.errors import SessionError
from localtokens.harnesses.jsonl import read_lines


def test_read_lines_yields_complete_lines_and_ignores_a_partial_character(tmp_path: Path) -> None:
    path = tmp_path / "log.jsonl"
    path.write_bytes(b'{"t": "ok"}\n{"t": "' + "€".encode("utf-8")[:2])
    assert list(read_lines(path)) == [(1, {"t": "ok"})]


def test_read_lines_keeps_line_numbers_with_multibyte_text(tmp_path: Path) -> None:
    path = tmp_path / "log.jsonl"
    path.write_bytes('{"t": "€"}\n{"t": "é"}\n'.encode("utf-8"))
    assert list(read_lines(path)) == [(1, {"t": "€"}), (2, {"t": "é"})]


def test_read_lines_raises_for_a_complete_line_that_is_not_utf8(tmp_path: Path) -> None:
    path = tmp_path / "log.jsonl"
    path.write_bytes(b'{"t": "ok"}\n{"t": "\xe2"}\n')
    with pytest.raises(SessionError, match="line 2 is not valid UTF-8"):
        list(read_lines(path))
