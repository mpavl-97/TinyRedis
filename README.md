# TinyRedis

TinyRedis is a compact, in-memory key–value TCP server implemented in Python. It supports a subset of the Redis Serialization Protocol (RESP2), key expiration, multiple client connections, and channel-based publish/subscribe messaging.

This implementation is **not a drop-in replacement for Redis**. The supported commands and intentional protocol differences are documented below.

## Features

- In-memory key–value storage with overwrite semantics
- Optional expiration for keys using `SET ... EX`
- Concurrent TCP client connections
- Channel subscriptions and message publication
- Per-client bounded outgoing message queues
- Unit and TCP integration tests with pytest

## Supported commands

Commands are sent as RESP arrays of bulk strings.

| Command | Behavior |
| --- | --- |
| `PING` | Returns `+PONG` |
| `ECHO message` | Returns `message` as a bulk string |
| `SET key value` | Creates or overwrites a key; returns `+OK` |
| `SET key value EX seconds` | Sets a key with a positive integer expiration time in seconds; returns `+OK` |
| `GET key` | Returns a bulk string or a null bulk string for a missing or expired key |
| `DEL key` | Removes the key if present; returns `+OK` |
| `SUBSCRIBE channel [channel ...]` | Subscribes the connection to one or more channels; returns `+OK` |
| `PUBLISH channel message` | Sends a notification to currently subscribed clients; no publisher acknowledgment |
| `EXIT` | Requests shutdown of the entire server; no response |

Notifications are RESP arrays of three bulk strings: `message`, the channel name, and the published payload. Invalid command formatting returns `-Parsing error!`.

**Protocol differences:** Unlike Redis, `DEL` returns `+OK`; `SUBSCRIBE` returns `+OK`; `PUBLISH` does not return a subscriber count; and `EXIT` shuts down the server. Only a subset of RESP2 data types and commands is supported.

## Requirements

- Python 3.10 or later
- Docker (optional)

No third-party packages are required to run the server.

## Run locally

From the repository root:

```shell
python main.py
```

The server listens on `0.0.0.0:6379` by default. It does **not** implement authentication or transport encryption. Run it only in a controlled environment and do not expose port 6379 to untrusted networks.

To stop the process, press `Ctrl+C` or send the `EXIT` command.

### RESP example

The following shows the byte stream with `\r\n` escaped for readability:

```text
Client: *3\r\n$3\r\nSET\r\n$4\r\nname\r\n$5\r\nAlice\r\n
Server: +OK\r\n
Client: *2\r\n$3\r\nGET\r\n$4\r\nname\r\n
Server: $5\r\nAlice\r\n
```

## Run with Docker

```shell
docker build -t tinyredis .
docker run --rm --name tinyredis -p 127.0.0.1:6379:6379 tinyredis
```

The port is published on the host's loopback interface only. See [DOCKER.md](DOCKER.md) for running checks inside a container and changing the host port.

## Tests and linting

Create a virtual environment and install development dependencies:

```shell
python -m venv .venv
```

On Windows (PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\ruff.exe check .
```

On Linux/macOS:

```shell
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest -v
.venv/bin/ruff check .
```

The tests cover command handling, RESP parsing, and basic TCP and Pub/Sub integration. They do not constitute load or security testing.

## Limitations

- Data exists only in memory and is lost when the process exits.
- Expired keys are removed lazily when accessed.
- The RESP implementation is partial and is not compatible with every Redis client or command.
- Each client has a queue of up to 100 outbound messages. Slow recipients may be disconnected when their queue fills; the limit is based on message count rather than total bytes.
- Server shutdown does not guarantee graceful completion of active client threads.
- There is no authentication, TLS, persistence, or request-size limit.

## Repository structure

```text
main.py                 TCP server, RESP parser, commands, and Pub/Sub
pyproject.toml          Package metadata, development dependencies, and Ruff settings
tests/                  Unit and TCP integration tests
Dockerfile              Runtime and test images
DOCKER.md               Container build and usage instructions
```
