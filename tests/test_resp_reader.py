from io import BytesIO

import pytest

from main import RespMessageReader


@pytest.mark.parametrize(
    "raw, expected",
    [
        (b"*2\r\n$4\r\nECHO\r\n$5\r\nhello\r\n", [b"ECHO", b"hello"]),
        (b"$3\r\n\x00\r\n\r\n", b"\x00\r\n"),
        (b"$-1\r\n", None),
    ],
)
def test_read_valid_message(raw, expected):
    reader = RespMessageReader(BytesIO(raw))

    assert reader.read() == expected


def test_read_two_messages_from_one_stream():
    raw = b"*1\r\n$4\r\nPING\r\n*1\r\n$4\r\nEXIT\r\n"
    reader = RespMessageReader(BytesIO(raw))

    assert reader.read() == [b"PING"]
    assert reader.read() == [b"EXIT"]


@pytest.mark.parametrize(
    "raw",
    [
        b"?3\r\n",  # Unsupported type
        b"*bad\r\n",  # Invalid array length
        b"*2\r\n$4\r\nPING\r\n",  # Incomplete array
        b"$5\r\nabc",  # Incomplete bulk string
        b"$3\r\nabc!!",  # Invalid line ending
    ],
)
def test_read_invalid_message(raw):
    reader = RespMessageReader(BytesIO(raw))

    with pytest.raises(ValueError):
        reader.read()


def test_read_closed_stream():
    reader = RespMessageReader(BytesIO(b""))

    with pytest.raises(EOFError, match="Connection closed"):
        reader.read()
