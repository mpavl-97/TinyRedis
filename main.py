import math
import socket
import time
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread

PARSING_ERROR = b"-Parsing error!\r\n"


def bulk_string(data):
    return b"$" + str(len(data)).encode() + b"\r\n" + data + b"\r\n"


class Record:
    def __init__(self, content, expire=math.inf):
        self._content = content
        self._expire = expire
        self._creation_time = time.time()

    def get(self):
        return self._content

    def expired(self):
        return time.time() >= self._creation_time + self._expire


class ClientSession:
    def __init__(self, client_socket):
        self.socket = client_socket
        self.outbox = Queue(maxsize=100)
        self.closed = Event()
        self.state_lock = Lock()

        Thread(target=self._send_loop, daemon=True).start()

    def send(self, data, wait=False):
        done = Event() if wait else None

        try:
            with self.state_lock:
                if self.closed.is_set():
                    return False

                self.outbox.put_nowait((data, done))
        except Full:
            self.close()
            return False

        if done is not None:
            done.wait()

        return not self.closed.is_set()

    def _send_loop(self):
        try:
            while not self.closed.is_set():
                try:
                    data, done = self.outbox.get(timeout=0.5)
                except Empty:
                    continue

                try:
                    self.socket.sendall(data)
                except OSError:
                    self.close()

                    if done is not None:
                        done.set()

                    break
                else:
                    if done is not None:
                        done.set()
        finally:
            self.close()

            while True:
                try:
                    _, done = self.outbox.get_nowait()
                except Empty:
                    break

                if done is not None:
                    done.set()

    def close(self):
        with self.state_lock:
            if self.closed.is_set():
                return

            self.closed.set()

        try:
            self.socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


class PubSub:
    def __init__(self):
        self.channels = {}
        self.lock = Lock()

    def subscribe(self, channels, client):
        with self.lock:
            if client.send(b"+OK\r\n"):
                for channel in channels:
                    self.channels.setdefault(channel, set()).add(client)

    def publish(self, channel, data):
        message = (
            b"*3\r\n"
            + bulk_string(b"message")
            + bulk_string(channel)
            + bulk_string(data)
        )

        with self.lock:
            subscribers = list(self.channels.get(channel, ()))

        for client in subscribers:
            client.send(message)

    def disconnect(self, client):
        with self.lock:
            for channel, subscribers in list(self.channels.items()):
                subscribers.discard(client)

                if not subscribers:
                    del self.channels[channel]


class RedisHandlers:
    def __init__(self):
        self.db = {}
        self.lock = Lock()
        self.pubsub = PubSub()

        self.handlers = {
            b"PING": self._handle_ping,
            b"EXIT": self._handle_exit,
            b"ECHO": self._handle_echo,
            b"GET": self._get,
            b"SET": self._set,
            b"DEL": self._del,
            b"SUBSCRIBE": self._subscribe,
            b"PUBLISH": self._publish,
        }

    def _del(self, args, client):
        if len(args) != 1:
            return PARSING_ERROR

        with self.lock:
            self.db.pop(args[0], None)

        return b"+OK\r\n"

    def _get(self, args, client):
        if len(args) != 1:
            return PARSING_ERROR

        with self.lock:
            record = self.db.get(args[0])

            if record is None:
                return b"$-1\r\n"

            if record.expired():
                self.db.pop(args[0], None)
                return b"$-1\r\n"

            data = record.get()

        return bulk_string(data)

    def _set(self, args, client):
        if len(args) == 2:
            key, value = args
            expire = math.inf

        elif len(args) == 4 and args[2].upper() == b"EX":
            key, value, _, seconds = args

            try:
                expire = int(seconds)
            except ValueError:
                return PARSING_ERROR

            if expire <= 0:
                return PARSING_ERROR

        else:
            return PARSING_ERROR

        with self.lock:
            self.db[key] = Record(value, expire)

        return b"+OK\r\n"

    def _handle_echo(self, args, client):
        if len(args) != 1:
            return PARSING_ERROR

        return bulk_string(args[0])

    def _handle_ping(self, args, client):
        if args:
            return PARSING_ERROR

        return b"+PONG\r\n"

    def _handle_exit(self, args, client):
        if args:
            return PARSING_ERROR

        return True

    def _handle_unknown(self, args, client):
        return b"-ERR unknown command\r\n"

    def _subscribe(self, args, client):
        if not args:
            return PARSING_ERROR

        self.pubsub.subscribe(args, client)
        return None

    def _publish(self, args, client):
        if len(args) != 2:
            return PARSING_ERROR

        self.pubsub.publish(args[0], args[1])
        return None

    def handle(self, message, client):
        if (
            not isinstance(message, list)
            or not message
            or not all(isinstance(item, bytes) for item in message)
        ):
            return PARSING_ERROR

        command, *args = message
        handler = self.handlers.get(command.upper(), self._handle_unknown)

        return handler(args, client)


class Server:
    def __init__(self, host="0.0.0.0", port=6379, response_table=None):
        self.host = host
        self.port = port
        self.response_table = (
            response_table if response_table is not None else RedisHandlers()
        )
        self.socket = None
        self.exit_event = Event()

    def start(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind((self.host, self.port))
        self.socket.settimeout(0.5)
        self.socket.listen(5)


class RespMessageReader:
    def __init__(self, client_stream):
        self.client_stream = client_stream
        self.handlers = {
            b"*": self.array_handler,
            b"$": self.bulk_string_handler,
        }

    def array_handler(self, line):
        array_length = int(line[1:-2])

        if array_length < 0:
            raise ValueError("Invalid RESP array length")

        result = []

        try:
            for _ in range(array_length):
                result.append(self.read())
        except EOFError:
            raise ValueError("Incomplete RESP array") from None

        return result

    def bulk_string_handler(self, line):
        string_length = int(line[1:-2])

        if string_length == -1:
            return None

        if string_length < -1:
            raise ValueError("Invalid RESP bulk string length")

        data = self.client_stream.read(string_length)

        if len(data) != string_length:
            raise ValueError("Incomplete RESP bulk string")

        if self.client_stream.read(2) != b"\r\n":
            raise ValueError("Invalid RESP line ending")

        return data

    def read(self):
        line = self.client_stream.readline()

        if not line:
            raise EOFError("Connection closed")

        if not line.endswith(b"\r\n"):
            raise ValueError("Invalid RESP line ending")

        handler = self.handlers.get(line[:1])

        if handler is None:
            raise ValueError("Unsupported RESP type")

        return handler(line)


class TcpServer(Server):
    def serve_client(self, client_socket):
        client = ClientSession(client_socket)

        try:
            with client_socket, client_socket.makefile("rb") as client_stream:
                reader = RespMessageReader(client_stream)

                while not self.exit_event.is_set():
                    try:
                        message = reader.read()
                    except EOFError:
                        break
                    except ValueError:
                        client.send(PARSING_ERROR, wait=True)
                        break
                    except OSError:
                        break

                    response = self.response_table.handle(message, client)

                    if response is True:
                        self.exit_event.set()
                        break

                    if response is not None:
                        if not client.send(response, wait=True):
                            break

        finally:
            self.response_table.pubsub.disconnect(client)
            client.close()

    def accept(self):
        while not self.exit_event.is_set():
            try:
                client_socket, _ = self.socket.accept()
            except socket.timeout:
                continue

            Thread(
                target=self.serve_client,
                args=(client_socket,),
                daemon=True,
            ).start()


if __name__ == "__main__":
    server = TcpServer()

    try:
        server.start()
        server.accept()
    finally:
        if server.socket is not None:
            server.socket.close()