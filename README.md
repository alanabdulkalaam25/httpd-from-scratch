# httpd-from-scratch

A small HTTP/1.1 static file server implemented directly on Python raw sockets, with an Nginx front tier for proxying, TLS, and rate limits.

## What I actually built

`httpd/` parses HTTP/1.0 and HTTP/1.1 requests itself using `socket` and `makefile`; it does not import `http.server`. The server has no runtime dependencies beyond the Python standard library. It serves GET/HEAD static files with MIME overrides, ETags, conditional requests, a bounded worker pool, connection reuse, strict request limits, traversal defenses, and escaped Apache combined logs.

The Nginx tier serves `/static/` directly from disk, proxies other requests, terminates a self-signed lab TLS certificate, and applies request/connection limits. Both Windows Nginx listeners and the Python process default to loopback (`127.0.0.1:8081/8443` and `127.0.0.1:8080`); only the documented container command binds inside its container to `0.0.0.0`.

## Architecture

```mermaid
flowchart LR
    C[Client] -->|Direct A/B :8080| H[Raw-socket Python HTTPD]
    C -->|:8081 HTTP or :8443 TLS| N[Nginx: proxy, TLS, rate limits]
    N -->|keep-alive upstream| H
    N -->|/static/* from disk| F[www filesystem]
    H --> F
```

## Quickstart (PowerShell)

```powershell
cd A:\PROJECTS\httpd-from-scratch
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m httpd --root www --port 8080
```

In another PowerShell window, generate the local-only cert and start the project-scoped Nginx instance:

```powershell
.\scripts\make_certs.ps1
New-Item -ItemType Directory -Force deploy\logs,deploy\temp | Out-Null
& 'C:\nginx\nginx.exe' -p 'A:/PROJECTS/httpd-from-scratch/deploy/' -c 'nginx.conf' -t
& 'C:\nginx\nginx.exe' -p 'A:/PROJECTS/httpd-from-scratch/deploy/' -c 'nginx.conf'
```

Run protocol proofs and tests from the project root:

```powershell
python scripts\conformance.py http://127.0.0.1:8080 | Tee-Object docs\conformance-httpd.txt
python scripts\conformance.py http://127.0.0.1:8081 | Tee-Object docs\conformance-nginx.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The benchmark harness expects Nginx on 8081/8443 and a free 8080; it starts and gracefully stops its own Python worker configurations:

```powershell
.\scripts\run_benchmarks.ps1
python scripts\benchmark_report.py
```

For a trusted local TLS check, use `curl.exe -v --cacert deploy\certs\localhost.crt https://localhost:8443/`. To stop Nginx without touching the stock installation configuration:

```powershell
& 'C:\nginx\nginx.exe' -p 'A:/PROJECTS/httpd-from-scratch/deploy/' -c 'nginx.conf' -s stop
```

## Results

The raw conformance outputs are committed in `docs/conformance-httpd.txt` and `docs/conformance-nginx.txt`; each records **28/28 passing checks**. Test result: **40 passed** (`pytest -q`). See [`benchmarks/RESULTS.md`](benchmarks/RESULTS.md) for machine details, exact commands, repeated-run medians, percentiles, raw-output filenames, and observed failures. Values below come only from the final root-level ApacheBench raw files.

| Local observation | Measured result |
|---|---|
| Direct HTTPD keep-alive vs no keep-alive | 2,094 vs 1,387 median req/s (`-n 2000 -c 10 -k` vs `-n 1000 -c 10`) |
| Nginx rate-limit proof | 299–300 HTTP 429 responses per measured 300-request run; one run had 300/300 429s |
| Nginx TLS | `curl --cacert` returned 200 for localhost and 127.0.0.1; OpenSSL negotiated TLS 1.3. No `ab` number: this ApacheBench binary lacks SSL |
| Small static A/B, 100 requests at c=10 | Nginx 7,024 vs Python direct 2,564 median req/s; short run with wide spread, not a general speed claim |
| 5 MiB static A/B, 20 requests at c=5 | Nginx 203 vs Python direct 193 median req/s; small sample and wide Nginx spread |
| Two-worker saturation | 44, 44, and 42 queue-overload 503s during measured runs; ApacheBench aborted after 2/2,000 requests |
| Slow partial request | 408 after 10.01 seconds with the default 10-second timeout (`docs/slowloris-result.txt`) |

**Benchmark caveat:** single machine, loopback, client and server share 8 logical cores; these are comparative measurements, not capacity claims. Nginx 1.28.0 is a Windows build with one serving worker and `FD_SETSIZE=1024`. wrk is not available on Windows; ApacheBench 2.3 was used. ApacheBench's installed binary reports no SSL support, so TLS was verified with curl/OpenSSL but could not be benchmarked with `ab`; the raw failed attempts are preserved.

## What the proxy buys you

Nginx provides TLS termination (the lab certificate was trusted via `--cacert` for both DNS and IP SAN checks), direct-from-disk static delivery, and request throttling. The 429 and static observations are quantified above and fully detailed in [`benchmarks/RESULTS.md`](benchmarks/RESULTS.md). At high offered load, the configured rate limiter caused most Nginx requests to be 429s, so those RPS figures are not successful throughput. The direct Python high-concurrency ApacheBench cases also reset before completion. These are demonstrations of behavior, not production capacity or DDoS claims.

## Correctness highlights

| Behavior | Conformance check |
|---|---:|
| GET framing and MIME; HEAD body suppression with GET length | 1–2 |
| Recognized 405 vs unknown 501 methods | 3–4 |
| HTTP/1.1 Host validation and duplicate Host rejection | 5–6 |
| HTML 404 and traversal defenses, including encoded/backslash paths | 7–10 |
| Dot-segment static asset and request-line limit | 11–12 |
| Header-count limit | 13 |
| Persistent, pipelined, close, and HTTP/1.0 connection rules | 14–18 |
| ETag / Last-Modified conditional responses | 19–20 |
| CL+TE smuggling defense and body-size limit | 21–22 |
| Malformed header and obsolete folding rejection | 23–24 |
| Query lookup behavior, log-injection check, header order, Server banner | 25–28 |

## Limitations

- No range requests, chunked request bodies, compression, directory listing, authentication, or HTTP/2 in the Python server.
- `/__stats` is disabled unless explicitly enabled and is development-only.
- Self-signed TLS is for this local lab only. HSTS is deliberately short.
- The bounded worker pool and single-process design are educational, not a production substitute for a maintained server/runtime.
- Benchmarks are local loopback comparisons, affected by shared CPU, Windows client limits, synchronous logging, and nginx's Windows worker/connection limits.
- **Docker is not installed on the build machine. These files are provided for reproducibility and have NOT been built or run locally.**

## Repository layout

- `httpd/` — raw-socket HTTP parser, response/static handlers, access logging, bounded pool, server.
- `www/` — demo site and the static A/B asset; `secret.txt` is an outside-root traversal marker.
- `scripts/` — conformance, certificate generation, local slow-client probe, and ApacheBench runner/report parser.
- `deploy/` — project-local Windows nginx config, copied MIME map, and Docker-specific nginx config.
- `tests/` — parser, path, logging, live socket, and nginx config tests.
- `docs/` — protocol/security notes and saved conformance/TLS/slow-client evidence.
- `benchmarks/` — raw `ab` output, reproducible command manifest, and measured reports.
