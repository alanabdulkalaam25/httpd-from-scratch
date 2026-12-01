from __future__ import annotations

import json
import logging
import os
import socket
import sys
import threading
from typing import TextIO
from pathlib import Path

from .config import ServerConfig
from .log import AccessLogger, Counters
from .pool import BoundedWorkerPool
from .request import HTTPError, Request, read_request
from .response import Response, error_response
from .static import serve_static

KNOWN_METHODS = {"POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "CONNECT"}
OVERLOAD = (b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n"
            b"Content-Length: 0\r\n\r\n")


class HTTPServer:
    def __init__(self, config: ServerConfig, log_stdout: TextIO | None = None):
        self.config = config
        self.root = os.path.realpath(config.root)
        self.output = log_stdout if log_stdout is not None else sys.stdout
        self.logger = AccessLogger(config.log_file, self.output)
        self.counters = Counters()
        self.stopping = threading.Event()
        self.listener: socket.socket | None = None
        self.pool: BoundedWorkerPool | None = None
        self.bound_address: tuple[str, int] | None = None

    def serve_forever(self) -> None:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((self.config.host, self.config.port))
        listener.listen(128)
        listener.settimeout(0.5)
        self.listener = listener
        self.bound_address = listener.getsockname()
        self.pool = BoundedWorkerPool(self.config.workers, self._handle_connection, self._reject_overload)
        print(f"Serving {self.root} on http://{self.bound_address[0]}:{self.bound_address[1]} with {self.config.workers} workers", file=self.output, flush=True)
        try:
            while not self.stopping.is_set():
                try:
                    conn, address = listener.accept()
                except socket.timeout:
                    continue
                except OSError:
                    if self.stopping.is_set():
                        break
                    raise
                self.counters.connection(1)
                assert self.pool is not None
                self.pool.submit(conn, address)
        except KeyboardInterrupt:
            self.stop()
        finally:
            self.stopping.set()
            listener.close()
            if self.pool is not None:
                self.pool.shutdown()
            print("Shutdown counters: " + json.dumps(self.counters.snapshot(), sort_keys=True), file=self.output, flush=True)
            self.logger.close()

    def stop(self) -> None:
        self.stopping.set()
        if self.listener is not None:
            try:
                self.listener.close()
            except OSError:
                pass

    def _reject_overload(self, conn: socket.socket, address: tuple) -> None:
        try:
            conn.settimeout(2.0)
            conn.sendall(OVERLOAD)
        except (OSError, socket.timeout):
            pass
        finally:
            conn.close()
            self.counters.connection(-1)
            with self.counters.lock:
                self.counters.overloaded += 1
                self.counters.total += 1
                self.counters.classes["5xx"] = self.counters.classes.get("5xx", 0) + 1
            self.logger.log(str(address[0]), "-", 503, 0, {})

    def _error_page(self, status: int) -> Response:
        try:
            page = Path(self.root, "404.html").read_bytes()
        except OSError:
            page = None
        return error_response(status, page)

    def _response_for(self, request: Request) -> Response:
        if request.method not in {"GET", "HEAD"}:
            if request.method in KNOWN_METHODS:
                response = self._error_page(405)
                response.headers.append(("Allow", "GET, HEAD"))
                return response
            return self._error_page(501)
        if self.config.enable_stats and request.method == "GET" and request.target == "/__stats":
            body = json.dumps(self.counters.snapshot(), sort_keys=True).encode("utf-8")
            return Response(200, body, "application/json")
        try:
            return serve_static(self.root, request.target, request.headers)
        except HTTPError:
            raise

    def _handle_connection(self, conn: socket.socket, address: tuple) -> None:
        request_count = 0
        request_line = "-"
        headers: dict[str, str] = {}
        current_status = 500
        try:
            conn.settimeout(self.config.timeout)
            with conn.makefile("rb") as stream:
                while request_count < self.config.max_keepalive_requests:
                    conn.settimeout(self.config.timeout if request_count == 0 else self.config.keepalive_timeout)
                    try:
                        raw_line = stream.readline(self.config.max_request_line + 1)
                    except socket.timeout:
                        if request_count == 0:
                            break
                        break
                    if not raw_line:
                        break
                    request_line = raw_line.rstrip(b"\r\n").decode("latin-1", errors="replace")
                    headers = {}
                    close = False
                    try:
                        if len(raw_line) > self.config.max_request_line:
                            raise HTTPError(414, "request line too long")
                        request = read_request(stream, raw_line,
                            max_request_line=self.config.max_request_line,
                            max_header_count=self.config.max_header_count,
                            max_header_bytes=self.config.max_header_bytes,
                            max_body=self.config.max_body)
                        headers = request.headers
                        request_count += 1
                        keep_requested = "close" not in {v.strip().lower() for v in headers.get("connection", "").split(",")}
                        keep_allowed = request.version == "HTTP/1.1" or "keep-alive" in {v.strip().lower() for v in headers.get("connection", "").split(",")}
                        close = not keep_requested or not keep_allowed or request_count >= self.config.max_keepalive_requests
                        response = self._response_for(request)
                        current_status = response.status
                    except HTTPError as exc:
                        current_status = exc.status
                        close = exc.close or exc.status in {400, 413, 414, 431, 501, 505}
                        response = self._error_page(exc.status)
                        request_count += 1
                    except socket.timeout:
                        current_status = 408
                        close = True
                        response = self._error_page(408)
                        request_count += 1
                    except Exception:
                        current_status = 500
                        close = True
                        logging.exception("Unhandled request exception")
                        response = self._error_page(500)
                        request_count += 1
                    response_bytes = response.to_bytes(head=(request_line.startswith("HEAD ")), close=close)
                    conn.sendall(response_bytes)
                    body_sent = 0 if request_line.startswith("HEAD ") else len(response.body)
                    self.logger.log(str(address[0]), request_line, current_status, body_sent, headers)
                    self.counters.record(current_status, body_sent)
                    if close:
                        break
        except (BrokenPipeError, ConnectionResetError, socket.timeout, UnicodeDecodeError):
            pass
        except OSError:
            logging.exception("Socket or access-log failure")
        finally:
            try:
                conn.close()
            finally:
                self.counters.connection(-1)
