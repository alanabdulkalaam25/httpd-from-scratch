# Benchmark methodology and measured results

The tests use ApacheBench 2.3 because wrk is unavailable on Windows. The managed runner (`scripts/run_benchmarks.ps1` → `scripts/benchmark_runner.py`) warms each scenario with `ab -n 200 -c 10 -k`, records three measured repetitions, and saves raw ApacheBench output to `benchmarks/raw/`. It starts the HTTPD with the requested worker count in a managed thread and drains it cleanly between cases. `benchmarks/commands.txt` records exact measured commands and exit codes; `scripts/benchmark_report.py` parses the root-level raw set.

The required scenarios include direct HTTPD keep-alive and no-keep-alive, concurrency 1/10/50/100, worker counts 4/16/32 at c=50, plain Nginx proxy, Nginx TLS, Nginx disk static versus Python direct static using `/static/app.js`, the `/limited/` rate-limit proof, and a two-worker saturation attempt. Supplementary c=10 worker and low-load static A/B cases were added after ApacheBench aborted at high concurrency. A generated 5 MiB static file was measured at `/static/large.bin` on both tiers and removed afterward.

**single machine, loopback, client and server share 8 logical cores; these are comparative measurements, not capacity claims.** The machine is Windows 11 with a 12th Gen Intel Core i3-1215U and Python 3.14.10. Nginx 1.28.0 serves with one Windows worker and `FD_SETSIZE=1024`. No published Nginx benchmark comparison is made.

## Full median table

The complete per-scenario table includes median req/s and run spread, mean and p50/p90/p99 latency, non-2xx, failed requests, and keep-alive counts: [`benchmarks/RESULTS.md`](benchmarks/RESULTS.md). All numbers are computed from the root-level final raw files; the first two attempts are retained separately in `benchmarks/raw/attempt-1/` and `benchmarks/raw/attempt-2/`.

The most important result limitations are explicit in the report: ApacheBench's binary lacks SSL (`SSL not compiled in; no https support`), so TLS is verified by curl/OpenSSL but not benchmarked; high-concurrency direct HTTPD and two-worker saturation runs abort with Windows socket resets; Nginx's high-load general rate limit returns many 429s, making attempted req/s different from successful response throughput. Rate-limit status deltas and queue-overload 503 counters are recorded separately.

No benchmark result is a production capacity claim. The single-machine loopback client and server share the same 8 logical processors; Nginx is a one-worker Windows build. Docker is unavailable and was not run.

## Full measured table

| Scenario (three runs each) | Median req/s [min-max] | Mean ms | p50 / p90 / p99 ms | Non-2xx | Failed | Keep-alive requests |
|---|---:|---:|---:|---:|---:|---:|
| HTTPD `/`, `-n 2000 -c 10 -k` | 2,094.46 [2,087.65-2,094.86] | 4.78 | 4 / 10 / 17 | 0 | 0 | 1,984 |
| HTTPD `/`, `-n 1000 -c 10` (no keep-alive) | 1,386.84 [1,348.73-1,607.99] | 7.21 | 7 / 10 / 18 | 0 | 0 | 0 |
| HTTPD concurrency `-n 2000 -c 1 -k` | 965.39 [809.21-970.23] | 1.04 | 1 / 2 / 11 | 0 | 0 | 1,980 |
| HTTPD concurrency `-n 2000 -c 10 -k` | 2,035.39 [1,457.45-2,082.48] | 4.91 | 5 / 10 / 18 | 0 | 0 | 1,983 |
| HTTPD concurrency `-n 2000 -c 50 -k` | AB aborted after 16/2,000 | — | — | — | — | — |
| HTTPD concurrency `-n 2000 -c 100 -k` | AB aborted after 16/2,000 | — | — | — | — | — |
| HTTPD workers=4, `-n 2000 -c 50 -k` | AB aborted after 4/2,000 | — | — | — | — | — |
| HTTPD workers=16, `-n 2000 -c 50 -k` | AB aborted after 16/2,000 | — | — | — | — | — |
| HTTPD workers=32, `-n 2000 -c 50 -k` | 333.11 [324.48-333.42] | 150.10 | 16 / 22 / 31 | 0 | 19 | 1,982 |
| HTTPD workers=4, `-n 2000 -c 10 -k` (supplement) | 332.70 [332.36-333.56] | 30.06 | 2 / 4 / 202 | 0 | 4 | 1,978 |
| HTTPD workers=16, `-n 2000 -c 10 -k` (supplement) | 1,897.16 [1,803.67-2,080.10] | 5.27 | 5 / 9 / 17 | 0 | 0 | 1,984 |
| HTTPD workers=32, `-n 2000 -c 10 -k` (supplement) | 2,013.32 [1,989.29-2,253.57] | 4.97 | 5 / 12 / 18 | 0 | 0 | 1,984 |
| Nginx proxy `/`, `-n 2000 -c 10 -k` | 49,962.53 [44,566.26-52,321.78] | 0.20 | 0 / 0 / 6 | 1,993 | 1,993 | 2,000 |
| Nginx TLS `/`, `-n 2000 -c 10 -k` | Not measured: installed `ab` says `SSL not compiled in; no https support` | — | — | — | — | — |
| Nginx disk `/static/app.js`, `-n 5000 -c 50 -k` | 43,867.35 [43,414.46-50,361.60] | 1.14 | 0 / 3 / 13 | 4,987 | 4,987 | 5,000 |
| Python direct `/static/app.js`, `-n 5000 -c 50 -k` | AB aborted after 39/5,000 | — | — | — | — | — |
| Nginx disk `/static/app.js`, `-n 100 -c 10 -k` (supplement) | 7,024.45 [3,878.68-9,948.27] | 1.42 | 0 / 6 / 8 | 0 | 0 | 100 |
| Python direct `/static/app.js`, `-n 100 -c 10 -k` (supplement) | 2,563.64 [1,972.35-3,882.14] | 3.90 | 0 / 14 / 18 | 0 | 0 | 100 |
| Nginx `/limited/index.html`, `-n 300 -c 20` | 7,198.21 [4,422.43-7,296.25] | 2.78 | 0 / 9 / 16 | 300 | 1 | 0 |
| HTTPD workers=2 saturation, `/`, `-n 2000 -c 50 -k` | AB aborted after 2/2,000 | — | — | — | — | — |
| Nginx disk `/static/large.bin` (5 MiB), `-n 20 -c 5 -k` | 203.43 [149.51-894.69] | 24.58 | 24 / 38 / 55 | 0 | 0 | 20 |
| Python direct `/static/large.bin` (5 MiB), `-n 20 -c 5 -k` | 192.90 [177.64-215.65] | 25.92 | 21 / 30 / 45 | 0 | 0 | 20 |
