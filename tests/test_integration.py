import socket
from threading import Thread

import pytest

from main import PARSING_ERROR, TcpServer


@pytest.fixture
def running_server():
    server = TcpServer(host="127.0.0.1", port=0)
    server.start()
    thread = Thread(target=server.accept, daemon=True)
    thread.start()

    try:
        yield server.socket.getsockname()
    finally:
        server.exit_event.set()
        thread.join(timeout=2)
        server.socket.close()
        assert not thread.is_alive(), "Server did not stop"


def send_command(client, *parts):
    request = b"*" + str(len(parts)).encode() + b"\r\n"
    for part in parts:
        request += b"$" + str(len(part)).encode() + b"\r\n" + part + b"\r\n"
    client.sendall(request)


def test_two_clients_share_data(running_server):
    with (
        socket.create_connection(running_server, timeout=2) as first,
        socket.create_connection(running_server, timeout=2) as second,
        first.makefile("rb") as first_stream,
        second.makefile("rb") as second_stream,
    ):
        send_command(first, b"SET", b"name", b"Alice")
        assert first_stream.readline() == b"+OK\r\n"

        send_command(second, b"GET", b"name")
        assert second_stream.read(len(b"$5\r\nAlice\r\n")) == b"$5\r\nAlice\r\n"


def test_publish_reaches_subscriber(running_server):
    with (
        socket.create_connection(running_server, timeout=2) as subscriber,
        socket.create_connection(running_server, timeout=2) as publisher,
        subscriber.makefile("rb") as subscriber_stream,
    ):
        send_command(subscriber, b"SUBSCRIBE", b"news")
        assert subscriber_stream.readline() == b"+OK\r\n"

        send_command(publisher, b"PUBLISH", b"news", b"hello")
        expected = b"*3\r\n$7\r\nmessage\r\n$4\r\nnews\r\n$5\r\nhello\r\n"
        assert subscriber_stream.read(len(expected)) == expected


def test_invalid_resp_returns_parsing_error(running_server):
    with (
        socket.create_connection(running_server, timeout=2) as client,
        client.makefile("rb") as stream,
    ):
        client.sendall(b"*1\r\n$-2\r\n")
        assert stream.readline() == PARSING_ERROR
