from __future__ import annotations

from dataclasses import dataclass, field
from email.utils import formatdate

REASONS = {
    200: "OK", 206: "Partial Content", 304: "Not Modified", 400: "Bad Request",
    403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed", 408: "Request Timeout",
    413: "Payload Too Large", 414: "URI Too Long", 431: "Request Header Fields Too Large",
    500: "Internal Server Error", 501: "Not Implemented", 503: "Service Unavailable",
    505: "HTTP Version Not Supported",
}


@dataclass
class Response:
    status: int
    body: bytes = b""
    content_type: str | None = "text/html; charset=utf-8"
    headers: list[tuple[str, str]] = field(default_factory=list)
    length: int | None = None

    def to_bytes(self, *, head: bool = False, close: bool = False) -> bytes:
        length = len(self.body) if self.length is None else self.length
        lines = [f"HTTP/1.1 {self.status} {REASONS[self.status]}",
                 f"Date: {formatdate(usegmt=True)}", "Server: httpd-scratch/1.0",
                 f"Content-Length: {length}"]
        if self.content_type is not None:
            lines.append(f"Content-Type: {self.content_type}")
        lines.append(f"Connection: {'close' if close else 'keep-alive'}")
        lines.extend(f"{name}: {value}" for name, value in self.headers)
        return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + (b"" if head else self.body)


def error_response(status: int, page: bytes | None = None) -> Response:
    reasons = REASONS[status]
    body = page or f"<!doctype html><title>{status} {reasons}</title><h1>{reasons}</h1>\n".encode()
    return Response(status, body, "text/html; charset=utf-8")
