"""A minimal reader for the Protocol Buffers wire format.

`agy` stores step metadata as protobuf messages. `localtokens` reads a few
integer fields from them, so it does not need the message definitions or a
protobuf library.
"""

from collections.abc import Iterator

VARINT = 0
FIXED64 = 1
LENGTH_DELIMITED = 2
FIXED32 = 5


class ProtobufError(ValueError):
    """The bytes are not a valid protobuf message."""


def _read_varint(data: bytes, position: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while True:
        if position >= len(data) or shift > 63:
            raise ProtobufError("A varint is cut off or too long.")
        byte = data[position]
        position += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, position
        shift += 7


def read_fields(data: bytes) -> Iterator[tuple[int, int, int | bytes]]:
    """Yield `(field_number, wire_type, value)` for each field of a message.

    The value is an `int` for a varint field and `bytes` for the other types.
    """
    position = 0
    while position < len(data):
        tag, position = _read_varint(data, position)
        number, wire_type = tag >> 3, tag & 7
        if number == 0:
            raise ProtobufError("Field number 0 is not valid.")
        if wire_type == VARINT:
            value, position = _read_varint(data, position)
            yield number, wire_type, value
            continue
        if wire_type == LENGTH_DELIMITED:
            length, position = _read_varint(data, position)
        elif wire_type == FIXED64:
            length = 8
        elif wire_type == FIXED32:
            length = 4
        else:
            raise ProtobufError(f"Wire type {wire_type} is not supported.")
        end = position + length
        if end > len(data):
            raise ProtobufError("A field is longer than the message.")
        yield number, wire_type, data[position:end]
        position = end
