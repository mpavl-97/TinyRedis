import pytest

from main import PARSING_ERROR, RedisHandlers


@pytest.fixture
def handlers():
    return RedisHandlers()


def test_ping(handlers):
    assert handlers.handle([b"PING"], None) == b"+PONG\r\n"


@pytest.mark.parametrize(
    "data, expected",
    [
        (b"", b"$0\r\n\r\n"),
        (b"hello\r\nworld", b"$12\r\nhello\r\nworld\r\n"),
        (b"\x00\xff", b"$2\r\n\x00\xff\r\n"),
    ],
)
def test_echo(handlers, data, expected):
    response = handlers.handle([b"ECHO", data], None)

    assert response == expected


def test_set_then_get(handlers):
    assert handlers.handle([b"SET", b"name", b"Alice"], None) == b"+OK\r\n"
    assert handlers.handle([b"GET", b"name"], None) == b"$5\r\nAlice\r\n"


def test_set_overwrites_previous_value(handlers):
    handlers.handle([b"SET", b"name", b"Alice"], None)
    handlers.handle([b"SET", b"name", b"Bob"], None)

    assert handlers.handle([b"GET", b"name"], None) == b"$3\r\nBob\r\n"


def test_get_missing_key(handlers):
    assert handlers.handle([b"GET", b"missing"], None) == b"$-1\r\n"


def test_del_removes_key(handlers):
    handlers.handle([b"SET", b"name", b"Alice"], None)

    assert handlers.handle([b"DEL", b"name"], None) == b"+OK\r\n"
    assert handlers.handle([b"GET", b"name"], None) == b"$-1\r\n"


def test_set_with_ex(handlers):
    assert (
        handlers.handle([b"SET", b"key", b"value", b"EX", b"10"], None)
        == b"+OK\r\n"
    )
    assert handlers.handle([b"GET", b"key"], None) == b"$5\r\nvalue\r\n"


@pytest.mark.parametrize(
    "message",
    [
        [b"SET", b"key"],
        [b"GET"],
        [b"ECHO", b"one", b"two"],
        [b"SET", b"key", b"value", b"EX", b"bad"],
    ],
)
def test_invalid_command_arguments(handlers, message):
    assert handlers.handle(message, None) == PARSING_ERROR


def test_key_expires(handlers, monkeypatch):
    now = [1000]
    monkeypatch.setattr("main.time.time", lambda: now[0])

    assert handlers.handle(
        [b"SET", b"key", b"value", b"EX", b"10"], None
    ) == b"+OK\r\n"

    now[0] = 1009
    assert handlers.handle([b"GET", b"key"], None) == b"$5\r\nvalue\r\n"

    now[0] = 1010
    assert handlers.handle([b"GET", b"key"], None) == b"$-1\r\n"
