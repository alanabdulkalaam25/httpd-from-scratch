from __future__ import annotations

import mimetypes
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import formatdate, parsedate_to_datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .request import HTTPError
from .response import Response

OVERRIDES = {
    ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8",
    ".json": "application/json", ".svg": "image/svg+xml", ".md": "text/markdown",
}


@dataclass(frozen=True)
class StaticResource:
    path: str
    stat: os.stat_result
    etag: str
    last_modified: str
    content_type: str


def resolve_path(root: str | os.PathLike[str], target: str) -> str:
    root_value = os.fspath(root)
    root_real = root_value if os.path.isabs(root_value) else os.path.realpath(root_value)
    raw_path = urlsplit(target).path
    try:
        decoded = unquote(raw_path, encoding="utf-8", errors="strict")
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPError(400, "invalid URL encoding") from exc
    if "\x00" in decoded or "\\" in decoded or decoded.startswith("//"):
        raise HTTPError(400, "invalid path")
    relative = decoded.lstrip("/")
    drive, _ = os.path.splitdrive(relative)
    if drive or (len(relative) >= 2 and relative[1] == ":"):
        raise HTTPError(400, "drive path rejected")
    candidate = os.path.realpath(os.path.join(root_real, relative))
    try:
        if os.path.commonpath((root_real, candidate)) != root_real:
            raise HTTPError(404, "not found")
    except ValueError as exc:
        raise HTTPError(400, "invalid path") from exc
    if ":" in os.path.basename(candidate):
        raise HTTPError(400, "alternate data stream rejected")
    if os.path.isdir(candidate):
        candidate = os.path.realpath(os.path.join(candidate, "index.html"))
        if os.path.commonpath((root_real, candidate)) != root_real:
            raise HTTPError(404, "not found")
        if not os.path.isfile(candidate):
            raise HTTPError(403, "directory listing disabled")
    if not os.path.isfile(candidate):
        raise HTTPError(404, "not found")
    return candidate


def inspect_file(root: str | os.PathLike[str], target: str) -> StaticResource:
    path = resolve_path(root, target)
    stat = os.stat(path)
    etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
    extension = Path(path).suffix.lower()
    content_type = OVERRIDES.get(extension) or mimetypes.guess_type(path)[0] or "application/octet-stream"
    if extension not in OVERRIDES and content_type.startswith("text/"):
        content_type += "; charset=utf-8"
    return StaticResource(path, stat, etag, formatdate(stat.st_mtime, usegmt=True), content_type)


def serve_static(root: str | os.PathLike[str], target: str, headers: dict[str, str]) -> Response:
    resource = inspect_file(root, target)
    etag_header = headers.get("if-none-match")
    not_modified = False
    if etag_header is not None:
        not_modified = any(token.strip() in {resource.etag, "*"} for token in etag_header.split(","))
    elif "if-modified-since" in headers:
        try:
            since = parsedate_to_datetime(headers["if-modified-since"])
            if since.tzinfo is None:
                since = since.replace(tzinfo=timezone.utc)
            not_modified = int(resource.stat.st_mtime) <= int(since.timestamp())
        except (TypeError, ValueError, OverflowError):
            not_modified = False
    if not_modified:
        return Response(304, b"", None, [("ETag", resource.etag), ("Last-Modified", resource.last_modified)], length=0)
    with open(resource.path, "rb") as file:
        body = file.read()
    return Response(200, body, resource.content_type,
                    [("ETag", resource.etag), ("Last-Modified", resource.last_modified)])
