"""The few protobuf wire-format pieces needed to write the Antigravity IDE's saved login.

The IDE keeps its state in `state.vscdb` as base64 protobuf "topics": a list of entries, each
a sentinel key and a row whose payload is itself base64 protobuf. Only string, bytes and
varint fields occur, so no protobuf library is needed.

[INPUT] 无项目内依赖
[OUTPUT]
- string_field / varint_field / message_field: 编码字段
- fields: 解码一层消息的字段
- topic_entry / replace_topic_entry / topic_row: 统一状态主题条目的编码、替换与读取
- b64 / unb64: 行值的 base64 编解码
[POS] 协议缓冲编码。为 IDE 账号注入提供最小的 protobuf 读写。
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Iterator

_VARINT, _LENGTH = 0, 2


class WireError(ValueError):
    """The bytes are not a protobuf message of the expected shape."""


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        low, value = value & 0x7F, value >> 7
        out.append(low | (0x80 if value else 0))
        if not value:
            return bytes(out)


def _read_varint(data: bytes, offset: int) -> tuple[int, int]:
    result = shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, offset
        shift += 7
    raise WireError("truncated varint")


def message_field(number: int, payload: bytes) -> bytes:
    return _varint(number << 3 | _LENGTH) + _varint(len(payload)) + payload


def string_field(number: int, value: str) -> bytes:
    return message_field(number, value.encode())


def varint_field(number: int, value: int) -> bytes:
    return _varint(number << 3 | _VARINT) + _varint(value)


def fields(data: bytes) -> Iterator[tuple[int, int | bytes, bytes]]:
    """`(number, value, raw)` per field; `raw` is the field's exact encoding."""
    offset = 0
    while offset < len(data):
        start = offset
        tag, offset = _read_varint(data, offset)
        number, wire = tag >> 3, tag & 7
        value: int | bytes
        if wire == _VARINT:
            value, offset = _read_varint(data, offset)
        elif wire == _LENGTH:
            size, offset = _read_varint(data, offset)
            if offset + size > len(data):
                raise WireError("truncated field")
            value, offset = data[offset : offset + size], offset + size
        else:
            raise WireError(f"unsupported wire type {wire}")
        yield number, value, data[start:offset]


def _first(data: bytes, number: int) -> bytes | None:
    for found, value, _raw in fields(data):
        if found == number and isinstance(value, bytes):
            return value
    return None


def topic_entry(sentinel_key: str, row_value: str) -> bytes:
    """One entry of a topic: field 1 { 1: key, 2: { 1: row value } }.

    The row value is a string: base64 protobuf for most keys, plain text for some.
    """
    row = string_field(1, row_value)
    return message_field(1, string_field(1, sentinel_key) + message_field(2, row))


def b64(payload: bytes) -> str:
    return base64.b64encode(payload).decode()


def _entry_key(entry: bytes) -> str | None:
    key = _first(entry, 1)
    return key.decode("utf-8", "replace") if key is not None else None


def replace_topic_entry(topic: bytes, sentinel_key: str, row_value: str) -> bytes:
    """`topic` with the entry for `sentinel_key` replaced (or added); other entries kept."""
    kept = b"".join(
        raw
        for number, value, raw in fields(topic)
        if not (number == 1 and isinstance(value, bytes) and _entry_key(value) == sentinel_key)
    )
    return kept + topic_entry(sentinel_key, row_value)


def topic_row(topic: bytes, sentinel_key: str) -> str | None:
    """The row value stored under `sentinel_key`; None when there is none."""
    for number, value, _raw in fields(topic):
        if number != 1 or not isinstance(value, bytes) or _entry_key(value) != sentinel_key:
            continue
        row = _first(value, 2)
        found = _first(row, 1) if row is not None else None
        return found.decode("utf-8", "replace") if found is not None else None
    return None


def unb64(text: str) -> bytes | None:
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        return None
