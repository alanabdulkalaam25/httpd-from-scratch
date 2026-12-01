from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable
from typing import TextIO

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from httpd.config import ServerConfig
from httpd.server import HTTPServer

AB = Path(r"C:\Apache24\bin\ab.exe")
RAW = ROOT / "benchmarks" / "raw"
TMP = ROOT / "benchmarks" / "tmp"
BASE_URL = "http://127.0.0.1:8080/"


@dataclass
class ManagedServer:
    instance: HTTPServer
    thread: threading.Thread
    output: TextIO
    output_path: Path


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        return False


def start_server(workers: int) -> ManagedServer:
    output_path = TMP / f"httpd-workers-{workers}.log"
    output = output_path.open("w", encoding="utf-8", buffering=1)
    config = ServerConfig(host="127.0.0.1", port=8080, root="www", workers=workers,
                         timeout=10.0, log_file="logs/access.log")
    instance = HTTPServer(config, log_stdout=output)
    thread = threading.Thread(target=instance.serve_forever, name=f"httpd-benchmark-{workers}", daemon=True)
    managed = ManagedServer(instance, thread, output, output_path)
    thread.start()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if not thread.is_alive():
            output.close()
            raise RuntimeError(f"HTTPD with {workers} workers exited early; see {output_path}")
        if instance.bound_address is not None and port_open(8080):
            time.sleep(0.25)
            return managed
        time.sleep(0.1)
    instance.stop()
    thread.join(timeout=30)
    output.close()
    raise TimeoutError(f"HTTPD with {workers} workers did not bind 127.0.0.1:8080")


def stop_server(server: ManagedServer) -> None:
    server.instance.stop()
    server.thread.join(timeout=30)
    if server.thread.is_alive():
        raise TimeoutError(f"HTTPD worker pool did not drain; inspect {server.output_path}")
    server.output.close()


def invoke_ab(name: str, url: str, n: int, concurrency: int, keepalive: bool,
              repeat: int, warmup: bool = True, settle_seconds: float = 0.0,
              after_warmup: Callable[[], None] | None = None) -> tuple[str, int]:
    if not AB.is_file():
        raise FileNotFoundError(f"ApacheBench not found: {AB}")
    prefix = [str(AB), "-n", str(n), "-c", str(concurrency)]
    if keepalive:
        prefix.append("-k")
    command = prefix + [url]
    label = f"{name}_r{repeat}"
    if warmup:
        warm = [str(AB), "-n", "200", "-c", "10", "-k", url]
        subprocess.run(warm, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                       timeout=60, check=False)
        if settle_seconds:
            time.sleep(settle_seconds)
        if after_warmup is not None:
            after_warmup()
    raw_path = RAW / f"{label}.txt"
    print("RUN " + subprocess.list2cmdline(command), flush=True)
    with raw_path.open("wb") as raw:
        result = subprocess.run(command, cwd=ROOT, stdout=raw, stderr=subprocess.STDOUT,
                                timeout=240, check=False)
    with (ROOT / "benchmarks" / "commands.txt").open("a", encoding="utf-8") as manifest:
        manifest.write(f"{label}: {subprocess.list2cmdline(command)} [exit={result.returncode}]\n")
    return str(raw_path.relative_to(ROOT)), result.returncode


def nginx_status_totals() -> dict[int, int]:
    log_path = ROOT / "deploy" / "logs" / "access.log"
    totals: dict[int, int] = {}
    if not log_path.exists():
        return totals
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = re.search(r'"\s(\d{3})\s', line)
        if match:
            status = int(match.group(1))
            totals[status] = totals.get(status, 0) + 1
    return totals


def group(name: str, url: str, n: int, c: int, keepalive: bool = True,
          repeats: int = 3, warmup: bool = True, settle_seconds: float = 0.0,
          stats_server: ManagedServer | None = None) -> None:
    rate_counts = ROOT / "benchmarks" / "rate-limit-counts.txt"
    saturation_counts = ROOT / "benchmarks" / "saturation-counters.txt"
    for repetition in range(1, repeats + 1):
        before_http = 0
        before_nginx: dict[int, int] = {}

        def capture_baseline() -> None:
            nonlocal before_http, before_nginx
            if stats_server and name == "s10_httpd_saturation_workers2":
                before_http = int(stats_server.instance.counters.snapshot()["overload_503s"])
            if name == "s09_nginx_rate_limit":
                before_nginx = nginx_status_totals()

        if not warmup:
            capture_baseline()
        invoke_ab(name, url, n, c, keepalive, repetition, warmup=warmup,
                  settle_seconds=settle_seconds, after_warmup=capture_baseline)
        if name == "s09_nginx_rate_limit":
            after = nginx_status_totals()
            delta = {str(code): after.get(code, 0) - before_nginx.get(code, 0)
                     for code in sorted(set(before_nginx) | set(after))
                     if after.get(code, 0) != before_nginx.get(code, 0)}
            with rate_counts.open("a", encoding="utf-8") as report:
                report.write(f"run={repetition} statuses=" + json.dumps(delta, sort_keys=True) + "\n")
        if stats_server and name == "s10_httpd_saturation_workers2":
            after_http = int(stats_server.instance.counters.snapshot()["overload_503s"])
            with saturation_counts.open("a", encoding="utf-8") as report:
                report.write(f"run={repetition} overload_503_delta={after_http - before_http}\n")


def ensure_large_file() -> Path:
    path = ROOT / "www" / "static" / "large.bin"
    chunk = b"httpd-from-scratch benchmark payload 0123456789\n"
    with path.open("wb") as file:
        while file.tell() < 5 * 1024 * 1024:
            file.write(chunk[:min(len(chunk), 5 * 1024 * 1024 - file.tell())])
    return path


def main() -> int:
    if not AB.is_file():
        raise FileNotFoundError(f"ApacheBench not found: {AB}")
    if port_open(8080):
        raise RuntimeError("Port 8080 is already occupied; stop the project server before running the managed benchmark harness")
    if not port_open(8081) or not port_open(8443):
        raise RuntimeError("Project nginx must be running on 127.0.0.1:8081 and :8443")
    RAW.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    run_stamp = time.strftime("%Y%m%d-%H%M%S")
    previous_outputs = list(RAW.glob("*.txt"))
    if previous_outputs:
        archive = RAW / f"previous-{run_stamp}"
        archive.mkdir()
        for previous in previous_outputs:
            previous.replace(archive / previous.name)
        for manifest_name in ("commands.txt", "rate-limit-counts.txt", "saturation-counters.txt"):
            manifest_path = ROOT / "benchmarks" / manifest_name
            if manifest_path.exists():
                manifest_path.replace(ROOT / "benchmarks" / f"{manifest_path.stem}-{run_stamp}.txt")
    commands = ROOT / "benchmarks" / "commands.txt"
    commands.write_text("ApacheBench measurement command log (raw ab stdout is stored separately).\n", encoding="utf-8")
    (ROOT / "benchmarks" / "rate-limit-counts.txt").write_text("Nginx access-log status deltas for measured rate-limit runs.\n", encoding="utf-8")
    (ROOT / "benchmarks" / "saturation-counters.txt").write_text("Per-run HTTPD overload 503 counter deltas.\n", encoding="utf-8")
    large = ensure_large_file()
    server: ManagedServer | None = None
    try:
        server = start_server(16)
        group("s01_httpd_keepalive", BASE_URL, 2000, 10)
        group("s02_httpd_no_keepalive", BASE_URL, 1000, 10, keepalive=False)
        for c in (1, 10, 50, 100):
            group(f"s03_httpd_concurrency_c{c}", BASE_URL, 2000, c)

        stop_server(server)
        server = None
        for workers in (4, 16, 32):
            server = start_server(workers)
            group(f"s04_httpd_workers_{workers}", BASE_URL, 2000, 50)
            stop_server(server)
            server = None
        for workers in (4, 16, 32):
            server = start_server(workers)
            group(f"s13_httpd_workers_{workers}_c10", BASE_URL, 2000, 10)
            stop_server(server)
            server = None

        server = start_server(16)
        group("s05_nginx_proxy_plain", "http://127.0.0.1:8081/", 2000, 10)
        group("s06_nginx_tls", "https://127.0.0.1:8443/", 2000, 10)
        group("s07_nginx_static_app_js", "http://127.0.0.1:8081/static/app.js", 5000, 50)
        group("s08_python_static_app_js", "http://127.0.0.1:8080/static/app.js", 5000, 50)
        group("s14_nginx_static_app_js_c10", "http://127.0.0.1:8081/static/app.js", 100, 10, settle_seconds=2.5)
        group("s15_python_static_app_js_c10", "http://127.0.0.1:8080/static/app.js", 100, 10)
        group("s09_nginx_rate_limit", "http://127.0.0.1:8081/limited/index.html", 300, 20, keepalive=False)
        stop_server(server)
        server = start_server(2)
        group("s10_httpd_saturation_workers2", BASE_URL, 2000, 50, stats_server=server)
        stop_server(server)
        server = start_server(16)
        group("s11_nginx_static_large_5mb", "http://127.0.0.1:8081/static/large.bin", 20, 5)
        group("s12_python_static_large_5mb", "http://127.0.0.1:8080/static/large.bin", 20, 5)
    finally:
        if server is not None:
            stop_server(server)
        if large.exists():
            large.unlink()
    print("Benchmark runs complete; parse benchmarks/raw/*.txt into RESULTS.md.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
