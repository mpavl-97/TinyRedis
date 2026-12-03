# Docker usage

All commands below are run from the repository root with Docker available.

## Start the server

```shell
docker build -t tinyredis .
docker run --rm --name tinyredis -p 127.0.0.1:6379:6379 tinyredis
```

The server listens on port `6379` inside the container. Host port `6379` is exposed only on the local loopback interface. If the host port is occupied, use `-p 127.0.0.1:6380:6379` instead.

Stop the container with `Ctrl+C` in the attached terminal, or run:

```shell
docker stop tinyredis
```

The key–value database is in memory; stopping the container discards its contents.

## Run the test suite

The `test` build stage contains pytest and Ruff; the default runtime image does not install these development tools.

```shell
docker build --target test -t tinyredis-tests .
docker run --rm tinyredis-tests
```

Run Ruff against the copied source and tests:

```shell
docker run --rm tinyredis-tests ruff check .
```

Building the `test` image requires access to the Python package index to install development dependencies. The runtime image has no third-party Python dependencies.

**Scope:** Docker commands describe the provided configuration; automated Docker build verification is not included in the repository's pytest suite.
