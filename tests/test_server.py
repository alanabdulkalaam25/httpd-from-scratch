import socket
import threading
import time

import pytest

from httpd.config import ServerConfig
from httpd.server import HTTPServer


@pytest.fixture
def running_server(tmp_path):
    root = tmp_path / "www"
    root.mkdir()
    (root / "index.html").write_text("hello world")
    (root / "404.html").write_text("<!doctype html><h1>missing</h1>")
    server = HTTPServer(ServerConfig(port=0, root=str(root), workers=2, timeout=1.5,
                                     keepalive_timeout=1.0, log_file=str(tmp_path / "access.log")))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    deadline = time.monotonic() + 3
    while server.bound_address is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.bound_address is not None
    yield server, server.bound_address
    server.stop()
    thread.join(timeout=5)
    assert not thread.is_alive()


def exchange(address, request):
    with socket.create_connection(address, timeout=2) as client:
        client.sendall(request)
        client.shutdown(socket.SHUT_WR)
        stream = client.makefile("rb")
        status = stream.readline().decode().strip()
        headers = {}
        while line := stream.readline():
            if line == b"\r\n":
                break
            name, value = line.decode().split(":", 1)
            headers[name.lower()] = value.strip()
        body = stream.read(int(headers.get("content-length", "0")))
        return status, headers, body


def test_get_and_head(running_server):
    _, address = running_server
    status, headers, body = exchange(address, b"GET / HTTP/1.1\r\nHost: local\r\nConnection: close\r\n\r\n")
    assert status.startswith("HTTP/1.1 200") and int(headers["content-length"]) == len(body) == 11
    status, head_headers, body = exchange(address, b"HEAD / HTTP/1.1\r\nHost: local\r\nConnection: close\r\n\r\n")
    assert status.startswith("HTTP/1.1 200") and not body and head_headers["content-length"] == headers["content-length"]


def test_method_error_and_404(running_server):
    _, address = running_server
    status, headers, _ = exchange(address, b"POST / HTTP/1.1\r\nHost: local\r\nConnection: close\r\n\r\n")
    assert status.startswith("HTTP/1.1 405") and headers["allow"] == "GET, HEAD"
    status, _, body = exchange(address, b"GET /nope HTTP/1.1\r\nHost: local\r\nConnection: close\r\n\r\n")
    assert status.startswith("HTTP/1.1 404") and b"html" in body


def test_keepalive_and_pipeline(running_server):
    _, address = running_server
    with socket.create_connection(address, timeout=2) as client:
        stream = client.makefile("rb")
        client.sendall(b"GET / HTTP/1.1\r\nHost: local\r\n\r\nGET / HTTP/1.1\r\nHost: local\r\nConnection: close\r\n\r\n")
        assert stream.readline().startswith(b"HTTP/1.1 200")
        while stream.readline() != b"\r\n":
            pass
        assert len(stream.read(11)) == 11
        assert stream.readline().startswith(b"HTTP/1.1 200")


def test_oversized_body(running_server):
    server, address = running_server
    server.config = ServerConfig(port=0, root=server.config.root, workers=2, timeout=1.5, max_body=8,
                                 log_file=server.config.log_file)
    status, _, _ = exchange(address, b"POST / HTTP/1.1\r\nHost: local\r\nContent-Length: 9\r\nConnection: close\r\n\r\n")
    assert status.startswith("HTTP/1.1 413")


def test_full_pool_returns_503(tmp_path):
    root = tmp_path / "www"
    root.mkdir()
    (root / "index.html").write_text("x")
    server = HTTPServer(ServerConfig(port=0, root=str(root), workers=1, timeout=3,
                                     log_file=str(tmp_path / "access.log")))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    deadline = time.monotonic() + 3
    while server.bound_address is None and time.monotonic() < deadline:
        time.sleep(0.01)
    sockets = []
    try:
        first = socket.create_connection(server.bound_address, timeout=2)
        sockets.append(first)
        first.sendall(b"GET / HTTP/1.1")
        time.sleep(0.1)
        for _ in range(3):
            client = socket.create_connection(server.bound_address, timeout=2)
            sockets.append(client)
            time.sleep(0.05)
        sockets[-1].settimeout(1)
        data = sockets[-1].recv(1024)
        assert b"503 Service Unavailable" in data
    finally:
        for client in sockets:
            client.close()
        server.stop()
        thread.join(timeout=6)
        assert not thread.is_alive()


def test_partial_request_timeout_is_408(running_server):
    _, address = running_server
    with socket.create_connection(address, timeout=2) as client:
        client.settimeout(3)
        client.sendall(b"GET / HTTP/1.1\r\nHost: local\r\nX-Incomplete:")
        response = client.recv(4096)
        assert response.startswith(b"HTTP/1.1 408 Request Timeout")


def test_body_is_consumed_before_pipelined_request(running_server):
    _, address = running_server
    with socket.create_connection(address, timeout=2) as client:
        stream = client.makefile("rb")
        first = (b"POST / HTTP/1.1\r\nHost: local\r\nContent-Length: 5\r\n\r\nHELLO")
        second = b"GET / HTTP/1.1\r\nHost: local\r\nConnection: close\r\n\r\n"
        client.sendall(first + second)
        assert stream.readline().startswith(b"HTTP/1.1 405")
        headers = {}
        while line := stream.readline():
            if line == b"\r\n":
                break
            name, value = line.decode().split(":", 1)
            headers[name.lower()] = value.strip()
        assert len(stream.read(int(headers["content-length"]))) == int(headers["content-length"])
        assert stream.readline().startswith(b"HTTP/1.1 200")
