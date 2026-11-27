"""Every test in tests/eval runs with sockets blocked: the eval's model behaviour comes from a scripted stub."""
import socket

import pytest


@pytest.fixture(autouse=True)
def no_sockets(monkeypatch):
    opened = []

    class Blocked(socket.socket):  # still a class, so `class SSLSocket(socket)` in a late `import ssl` works
        def __init__(self, *args, **kwargs):
            opened.append(args)
            raise AssertionError("a test in tests/eval tried to open a socket")

    def refuse(*args, **kwargs):
        opened.append(args)
        raise AssertionError("a test in tests/eval tried to open a connection")

    monkeypatch.setattr(socket, "socket", Blocked)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    yield opened
    assert not opened
