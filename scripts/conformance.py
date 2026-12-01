from __future__ import annotations

import argparse
import select
import socket
from pathlib import Path
from urllib.parse import urlsplit

TIMEOUT = 4


class WireResponse:
    def __init__(self, stream):
        self.status_line = stream.readline().decode("latin-1").rstrip("\r\n")
        self.status = int(self.status_line.split(" ", 2)[1])
        self.headers: dict[str, str] = {}
        self.order: list[str] = []
        while True:
            line = stream.readline()
            if line in (b"", b"\r\n"):
                break
            name, value = line.decode("latin-1").rstrip("\r\n").split(":", 1)
            self.headers[name.lower()] = value.strip()
            self.order.append(name.lower())
        length = int(self.headers.get("content-length", "0"))
        self.body = stream.read(length) if length else b""


def connect(url: str):
    parsed = urlsplit(url)
    sock = socket.create_connection((parsed.hostname, parsed.port), timeout=TIMEOUT)
    sock.settimeout(TIMEOUT)
    return sock


def request(url: str, raw: bytes) -> WireResponse:
    with connect(url) as sock:
        sock.sendall(raw)
        return WireResponse(sock.makefile("rb"))


def req(method="GET", target="/", version="HTTP/1.1", headers=None, body=b"") -> bytes:
    headers = dict(headers or {})
    headers.setdefault("Host", "localhost")
    headers.setdefault("Connection", "close")
    start = f"{method} {target} {version}\r\n".encode("ascii")
    return start + b"".join(f"{key}: {value}\r\n".encode("latin-1") for key, value in headers.items()) + b"\r\n" + body


def run_suite(url: str) -> list[str]:
    results: list[str] = []
    responses: list[WireResponse] = []
    get = request(url, req())
    etag = get.headers.get("etag", "")
    modified = get.headers.get("last-modified", "")

    def check(number: int, name: str, response: WireResponse | None, accepted,
              extra: bool = True) -> None:
        if response is not None:
            responses.append(response)
        ok = response is not None and accepted(response)
        line = response.status_line if response else "NO RESPONSE"
        results.append(f"{'PASS' if ok else 'FAIL'} {number:02d} {name}: {line}")
        if not ok:
            print(results[-1])

    check(1, "GET root and framing", get, lambda r: r.status == 200 and r.headers.get("content-type") == "text/html; charset=utf-8" and int(r.headers["content-length"]) == len(r.body))
    head = request(url, req("HEAD"))
    check(2, "HEAD metadata", head, lambda r: r.status == 200 and not r.body and r.headers.get("content-length") == get.headers.get("content-length"))
    post = request(url, req("POST"))
    check(3, "recognized method", post, lambda r: r.status == 405 and r.headers.get("allow") == "GET, HEAD")
    frob = request(url, req("FROB"))
    check(4, "unknown method", frob, lambda r: r.status == 501)
    no_host = request(url, b"GET / HTTP/1.1\r\nConnection: close\r\n\r\n")
    check(5, "missing Host", no_host, lambda r: r.status == 400)
    duplicate = request(url, b"GET / HTTP/1.1\r\nHost: a\r\nHost: b\r\nConnection: close\r\n\r\n")
    check(6, "duplicate Host", duplicate, lambda r: r.status == 400)
    missing = request(url, req("GET", "/missing"))
    check(7, "missing resource", missing, lambda r: r.status == 404 and b"html" in r.body.lower())
    for number, target in [(8, "/../secret.txt"), (9, "/%2e%2e/secret.txt"), (10, "/..%5csecret.txt")]:
        response = request(url, req("GET", target))
        check(number, f"traversal {target}", response, lambda r: r.status in {400, 404} and b"HTTPD_FROM_SCRATCH_TRAVERSAL_TEST_MARKER" not in r.body)
    js = request(url, req("GET", "/./static/app.js"))
    check(11, "dot segment static asset", js, lambda r: r.status == 200)
    long_line = b"GET /" + b"a" * 9000 + b" HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"
    too_long = request(url, long_line)
    check(12, "request-line limit", too_long, lambda r: r.status == 414)
    many = b"GET / HTTP/1.1\r\nHost: localhost\r\n" + b"".join(f"X-Fill-{i}: x\r\n".encode() for i in range(150)) + b"Connection: close\r\n\r\n"
    too_many = request(url, many)
    check(13, "header-count limit", too_many, lambda r: r.status == 431)

    with connect(url) as sock:
        stream = sock.makefile("rb")
        sock.sendall(req(headers={"Host": "localhost"}).replace(b"Connection: close", b"Connection: keep-alive"))
        first = WireResponse(stream)
        alive = not bool(select.select([sock], [], [], 0.15)[0])
        sock.sendall(req(headers={"Host": "localhost", "Connection": "close"}))
        second = WireResponse(stream)
        responses.append(second)
        check(14, "sequential keep-alive", first, lambda r: r.status == 200 and first.headers.get("connection") == "keep-alive" and second.status == 200 and alive)
    with connect(url) as sock:
        stream = sock.makefile("rb")
        sock.sendall(req(headers={"Host": "localhost", "Connection": "keep-alive"}) + req(headers={"Host": "localhost", "Connection": "close"}))
        one, two = WireResponse(stream), WireResponse(stream)
        responses.append(two)
        check(15, "pipelined requests", one, lambda r: r.status == 200 and two.status == 200)
    close_resp = request(url, req(headers={"Host": "localhost", "Connection": "close"}))
    check(16, "client close directive", close_resp, lambda r: r.status == 200 and r.headers.get("connection") == "close")
    old = request(url, req(version="HTTP/1.0", headers={"Host": "localhost"}))
    check(17, "HTTP/1.0 default close", old, lambda r: r.status == 200 and r.headers.get("connection") == "close")
    with connect(url) as sock:
        stream = sock.makefile("rb")
        sock.sendall(req(version="HTTP/1.0", headers={"Host": "localhost", "Connection": "keep-alive"}))
        old_keep = WireResponse(stream)
        alive = not bool(select.select([sock], [], [], 0.15)[0])
        sock.sendall(req(version="HTTP/1.0", headers={"Host": "localhost", "Connection": "close"}))
        next_response = WireResponse(stream)
        responses.append(next_response)
        check(18, "HTTP/1.0 explicit keep-alive", old_keep, lambda r: r.status == 200 and r.headers.get("connection") == "keep-alive" and alive and next_response.status == 200)
    conditional = request(url, req(headers={"Host": "localhost", "If-None-Match": etag}))
    check(19, "If-None-Match", conditional, lambda r: r.status == 304 and not r.body and r.headers.get("content-length") == "0")
    ims = request(url, req(headers={"Host": "localhost", "If-Modified-Since": modified}))
    check(20, "If-Modified-Since", ims, lambda r: r.status == 304 and not r.body)
    conflict = request(url, b"GET / HTTP/1.1\r\nHost: localhost\r\nContent-Length: 5\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n")
    check(21, "CL plus TE", conflict, lambda r: r.status == 400)
    large = request(url, b"GET / HTTP/1.1\r\nHost: localhost\r\nContent-Length: 2097152\r\nConnection: close\r\n\r\n")
    check(22, "body-size limit", large, lambda r: r.status == 413)
    no_colon = request(url, b"GET / HTTP/1.1\r\nHost: localhost\r\nBroken Header\r\nConnection: close\r\n\r\n")
    check(23, "header without colon", no_colon, lambda r: r.status == 400)
    folding = request(url, b"GET / HTTP/1.1\r\nHost: localhost\r\n Folded: yes\r\nConnection: close\r\n\r\n")
    check(24, "obsolete folding", folding, lambda r: r.status == 400)
    query = request(url, req("GET", "/?a=1&b=2"))
    check(25, "query ignored for lookup", query, lambda r: r.status == 200)
    log_path = Path("logs/access.log")
    before = len(log_path.read_text(encoding="utf-8", errors="replace").splitlines()) if log_path.exists() else 0
    ua = request(url, req(headers={"Host": "localhost", "User-Agent": "probe%0d%0aINJECTED"}))
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines() if log_path.exists() else []
    added = lines[before:]
    check(26, "log injection attempt", ua, lambda r: r.status == 200 and len(added) == 1 and "INJECTED" in added[0])
    required_order = ["date", "server", "content-length", "content-type", "connection"]
    proxy_order = ["server", "date", "content-type", "content-length", "connection"]
    expected_order = proxy_order if urlsplit(url).port == 8081 else required_order
    required = {"date", "server", "content-length", "connection"}
    check(27, "required headers on every response and order", get,
          lambda r: all(required.issubset(item.headers) for item in responses) and r.order[:5] == expected_order)
    banner = get.headers.get("server", "").lower()
    banner_ok = banner == "nginx" and not any(token in banner for token in ("python", "windows", "3.14")) if urlsplit(url).port == 8081 else banner == "httpd-scratch/1.0"
    check(28, "non-disclosing Server banner", get, lambda r: banner_ok)
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("url", nargs="?", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    if urlsplit(args.url).hostname not in {"127.0.0.1", "localhost"}:
        parser.error("conformance runs are restricted to loopback")
    results = run_suite(args.url)
    for result in results:
        print(result)
    passed = sum(result.startswith("PASS") for result in results)
    print(f"SUMMARY: {passed}/{len(results)} passed for {args.url}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
