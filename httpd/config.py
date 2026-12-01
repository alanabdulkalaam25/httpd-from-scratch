from __future__ import annotations

import argparse
from dataclasses import dataclass


@dataclass(frozen=True)
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8080
    root: str = "www"
    workers: int = 16
    timeout: float = 10.0
    keepalive_timeout: float = 5.0
    max_keepalive_requests: int = 100
    max_request_line: int = 8192
    max_header_count: int = 100
    max_header_bytes: int = 16384
    max_body: int = 1024 * 1024
    log_file: str = "logs/access.log"
    enable_stats: bool = False


def parse_args(argv: list[str] | None = None) -> ServerConfig:
    parser = argparse.ArgumentParser(description="stdlib-only raw-socket HTTP/1.1 server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--root", default="www")
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--keepalive-timeout", type=float, default=5.0)
    parser.add_argument("--max-keepalive-requests", type=int, default=100)
    parser.add_argument("--max-request-line", type=int, default=8192)
    parser.add_argument("--max-header-count", type=int, default=100)
    parser.add_argument("--max-header-bytes", type=int, default=16384)
    parser.add_argument("--max-body", type=int, default=1024 * 1024)
    parser.add_argument("--log-file", default="logs/access.log")
    parser.add_argument("--enable-stats", action="store_true")
    args = parser.parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost", "0.0.0.0"}:
        parser.error("host must be loopback; 0.0.0.0 is reserved for the documented container command")
    if not 0 <= args.port <= 65535 or args.workers < 1:
        parser.error("port must be 0..65535 and workers must be positive")
    if min(args.timeout, args.keepalive_timeout) <= 0:
        parser.error("timeouts must be positive")
    if min(args.max_request_line, args.max_header_count, args.max_header_bytes, args.max_body, args.max_keepalive_requests) < 1:
        parser.error("limits must be positive")
    return ServerConfig(**vars(args))
