from __future__ import annotations

import sys
import threading
from datetime import datetime
from typing import TextIO


def escape_log(value: str) -> str:
    result = []
    for char in value:
        code = ord(char)
        if char == "\\":
            result.append("\\\\")
        elif char == '"':
            result.append('\\"')
        elif code < 32 or code == 127:
            result.append(f"\\x{code:02x}")
        else:
            result.append(char)
    return "".join(result)


class AccessLogger:
    def __init__(self, path: str, stream: TextIO | None = None):
        import os
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.file = open(path, "a", encoding="utf-8", buffering=1)
        self.stream = stream if stream is not None else sys.stdout
        self.lock = threading.Lock()

    def log(self, address: str, request_line: str, status: int, bytes_sent: int,
            headers: dict[str, str]) -> None:
        stamp = datetime.now().astimezone().strftime("%d/%b/%Y:%H:%M:%S %z")
        length = "-" if status == 304 else str(bytes_sent)
        line = (f'{address} - - [{stamp}] "{escape_log(request_line)}" {status} {length} '
                f'"{escape_log(headers.get("referer", "-"))}" '
                f'"{escape_log(headers.get("user-agent", "-"))}"')
        with self.lock:
            print(line, file=self.stream, flush=True)
            self.file.write(line + "\n")

    def close(self) -> None:
        with self.lock:
            self.file.close()


class Counters:
    def __init__(self):
        self.lock = threading.Lock()
        self.total = self.bytes = self.active = self.overloaded = 0
        self.classes: dict[str, int] = {}

    def connection(self, delta: int) -> None:
        with self.lock:
            self.active += delta

    def record(self, status: int, body_bytes: int) -> None:
        with self.lock:
            self.total += 1
            self.bytes += body_bytes
            key = f"{status // 100}xx"
            self.classes[key] = self.classes.get(key, 0) + 1

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            return {"total_requests": self.total, "by_status_class": dict(self.classes),
                    "bytes_sent": self.bytes, "active_connections": self.active,
                    "overload_503s": self.overloaded}
