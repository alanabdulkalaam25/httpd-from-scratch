from __future__ import annotations

from dataclasses import dataclass
from typing import BinaryIO

INVALID_HEADER_NAME_BYTES = set(b'()<>@,;:"/[]?={}') | {92}


@dataclass
class HTTPError(Exception):
    status: int
    message: str = ""
    close: bool = True


@dataclass
class Request:
    method: str
    target: str
    version: str
    headers: dict[str, str]
    body: bytes


def parse_request_line(line: bytes, max_request_line: int = 8192) -> tuple[str, str, str]:
    if len(line) > max_request_line:
        raise HTTPError(414, "request line too long")
    if not line.endswith(b"\r\n"):
        raise HTTPError(400, "malformed request line")
    try:
        text = line[:-2].decode("ascii")
    except UnicodeDecodeError as exc:
        raise HTTPError(400, "non-ASCII request line") from exc
    parts = text.split(" ")
    if len(parts) != 3 or not all(parts):
        raise HTTPError(400, "malformed request line")
    method, target, version = parts
    if not method.isascii() or not method.isalpha() or not method.isupper():
        raise HTTPError(400, "invalid method")
    if version not in {"HTTP/1.0", "HTTP/1.1"}:
        raise HTTPError(505, "unsupported HTTP version")
    if not target.startswith("/") or target.startswith("//"):
        raise HTTPError(400, "origin-form target required")
    return method, target, version


def parse_headers(stream: BinaryIO, max_header_count: int = 100,
                  max_header_bytes: int = 16384) -> dict[str, str]:
    headers: dict[str, str] = {}
    count = total = 0
    while True:
        remaining = max_header_bytes - total
        line = stream.readline(min(remaining + 1, 65537))
        if not line:
            raise HTTPError(400, "incomplete headers")
        total += len(line)
        if total > max_header_bytes:
            raise HTTPError(431, "headers too large")
        if line == b"\r\n":
            break
        count += 1
        if count > max_header_count:
            raise HTTPError(431, "too many headers")
        if not line.endswith(b"\r\n"):
            raise HTTPError(400, "malformed header")
        raw = line[:-2]
        if raw.startswith((b" ", b"\t")):
            raise HTTPError(400, "obsolete line folding")
        if b":" not in raw:
            raise HTTPError(400, "header missing colon")
        name, value = raw.split(b":", 1)
        if not name or any(byte <= 32 or byte >= 127 or byte in INVALID_HEADER_NAME_BYTES for byte in name):
            raise HTTPError(400, "invalid header name")
        if any((byte < 32 and byte != 9) or byte == 127 for byte in value):
            raise HTTPError(400, "invalid header value")
        key = name.decode("ascii").lower()
        val = value.strip(b" \t").decode("latin-1")
        if key == "host" and key in headers:
            raise HTTPError(400, "duplicate Host")
        if key == "content-length" and key in headers and headers[key] != val:
            raise HTTPError(400, "conflicting Content-Length")
        if key in headers and key not in {"content-length"}:
            headers[key] += ", " + val
        else:
            headers[key] = val
    return headers


def read_request(stream: BinaryIO, first_line: bytes, *, max_request_line: int,
                 max_header_count: int, max_header_bytes: int, max_body: int) -> Request:
    method, target, version = parse_request_line(first_line, max_request_line)
    headers = parse_headers(stream, max_header_count, max_header_bytes)
    if version == "HTTP/1.1" and "host" not in headers:
        raise HTTPError(400, "Host required for HTTP/1.1")
    if "content-length" in headers and "transfer-encoding" in headers:
        raise HTTPError(400, "ambiguous request framing", close=True)
    transfer_encoding = headers.get("transfer-encoding", "").lower().strip()
    if transfer_encoding and transfer_encoding != "identity":
        raise HTTPError(501, "transfer encoding not implemented")
    length = 0
    if "content-length" in headers:
        value = headers["content-length"]
        if not value.isascii() or not value.isdecimal():
            raise HTTPError(400, "invalid Content-Length")
        normalized_length = value.lstrip("0") or "0"
        max_body_text = str(max_body)
        if (len(normalized_length) > len(max_body_text) or
                (len(normalized_length) == len(max_body_text) and normalized_length > max_body_text)):
            raise HTTPError(413, "request body too large", close=True)
        length = int(normalized_length)
    body = stream.read(length) if length else b""
    if len(body) != length:
        raise HTTPError(400, "incomplete request body", close=True)
    return Request(method, target, version, headers, body)
