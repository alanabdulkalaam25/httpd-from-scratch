from __future__ import annotations

import argparse
import socket
import time


def main() -> int:
    parser = argparse.ArgumentParser(description="Defensive slow-client check for the local server only")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--wait", type=float, default=11.0)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost"}:
        parser.error("this probe is restricted to loopback")
    with socket.create_connection((args.host, args.port), timeout=2) as client:
        client.settimeout(args.wait + 2)
        client.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\nX-Incomplete:")
        start = time.monotonic()
        try:
            data = client.recv(4096)
            elapsed = time.monotonic() - start
            status_line = data.split(b"\r\n", 1)[0].decode("latin-1", errors="replace") if data else "EOF"
            print(f"response={status_line} elapsed_seconds={elapsed:.2f} bytes={len(data)}")
            return 0 if not data or status_line.startswith("HTTP/1.1 408 ") else 1
        except (ConnectionResetError, socket.timeout) as exc:
            print(f"connection_ended={type(exc).__name__} elapsed_seconds={time.monotonic()-start:.2f}")
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
