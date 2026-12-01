# Measured benchmark results

## Machine and tooling

- Windows 11; 12th Gen Intel(R) Core(TM) i3-1215U; 8 logical processors.
- Python 3.14.10, Nginx 1.28.0, ApacheBench 2.3.
- All targets are loopback. Nginx is the Windows build with one serving worker and `FD_SETSIZE=1024`.
- The final measured Nginx configuration was explicitly bound to `127.0.0.1:8081` and `127.0.0.1:8443`. A pre-final bring-up check caught wildcard listeners; the config was narrowed and reloaded before the final measurements. The earlier attempts remain archived under `benchmarks/raw/attempt-1/` and `benchmarks/raw/attempt-2/`; the table below uses only the final root-level raw run.

**single machine, loopback, client and server share 8 logical cores; these are comparative measurements, not capacity claims.** No comparison is made to published Nginx numbers.

## Method

The harness warms each scenario with `ab -n 200 -c 10 -k`, then performs three measured runs. Raw stdout/stderr is saved verbatim in `benchmarks/raw/`; `benchmarks/commands.txt` records the exact measured command and process exit code. The table reports median request rate, min-max spread, ApacheBench mean time per request, p50/p90/p99, non-2xx count, failed-request count, and keep-alive request count. Percentiles have ApacheBench's millisecond granularity; small values can display as zero. Large-file tests used a temporary 5 MiB file and removed it after the run.

Primary command shapes were:

```text
ab -n 2000 -c 10 -k http://127.0.0.1:8080/
ab -n 1000 -c 10 http://127.0.0.1:8080/
ab -n 2000 -c {1,10,50,100} -k http://127.0.0.1:8080/
ab -n 2000 -c 50 -k http://127.0.0.1:8080/         # workers 4, 16, 32
ab -n 2000 -c 10 -k http://127.0.0.1:8081/
ab -n 2000 -c 10 -k https://127.0.0.1:8443/
ab -n 5000 -c 50 -k http://127.0.0.1:8081/static/app.js
ab -n 5000 -c 50 -k http://127.0.0.1:8080/static/app.js
ab -n 300 -c 20 http://127.0.0.1:8081/limited/index.html
ab -n 2000 -c 50 -k http://127.0.0.1:8080/         # workers 2 saturation
ab -n 20 -c 5 -k http://127.0.0.1:8081/static/large.bin
ab -n 20 -c 5 -k http://127.0.0.1:8080/static/large.bin
```

Supplementary worker-sweep and low-load static A/B commands are in the manifest. The same small and large static paths were used at the Nginx disk URL (`:8081/static/...`) and the Python direct URL (`:8080/static/...`). The high-load Nginx locations deliberately retain the configured 100-request/second general rate limit and burst; their request rates include fast 429 responses and must not be interpreted as successful static-file throughput.

## Median table

All rows contain three measured runs. Incomplete runs are explicitly reported as ApacheBench aborts, not converted into zero-throughput measurements.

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

## Findings and caveats

- In the direct `workers=16`, `c=10` case, keep-alive measured 2,094.46 req/s versus 1,386.84 req/s without keep-alive (medians). These are this loopback run's measurements, not capacity estimates.
- The `c=50` and `c=100` direct requests repeatedly ended with ApacheBench's `apr_socket_recv: An existing connection was forcibly closed by the remote host. (730054)` after only 16 completed requests (workers=4 ended after 4); the raw files preserve each failure. The bounded pool did emit overload responses, but Windows ApacheBench did not complete these high-concurrency runs.
- The two-worker saturation run similarly aborted after 2 of 2,000 requests. Its per-measurement overload counter deltas were 44, 44, and 42 503s (`benchmarks/saturation-counters.txt`); the final server shutdown counter was 141, including warm-up overloads. This is evidence of overload handling, not a complete throughput result.
- The Nginx plain proxy and high-load static RPS values are dominated by throttling. The proxy run had 1,993 non-2xx responses out of 2,000; the Nginx static run had 4,987 non-2xx out of 5,000. Those figures cannot establish backend or static success throughput. A separate 100-request, `c=10` static sample completed with all 2xx responses, but has wide run-to-run spread and is too small to support a broad speed claim.
- The 5 MiB test completed all 20 requests on both tiers: Nginx disk median 203.43 req/s (range 149.51-894.69) and Python direct median 192.90 req/s (177.64-215.65). The small sample and Nginx spread do not support a general performance conclusion.
- The rate-limit run produced 300/300 HTTP 429s once and 299 HTTP 429s plus one upstream 404 on each of the other measured runs. These are exact deltas from the Nginx access log after excluding the warm-up (`benchmarks/rate-limit-counts.txt`).
- ApacheBench's installed binary printed `SSL not compiled in; no https support` for all three TLS attempts (`benchmarks/raw/s06_nginx_tls_r*.txt`). TLS was still verified functionally: `curl --cacert` returned 200 for both `localhost` and `127.0.0.1`, and OpenSSL negotiated TLS 1.3. There is no ApacheBench TLS performance number.
- The 100-request small-static sample showed higher Nginx req/s than Python direct on this run, while the large-file medians were close. This does not justify a claim that either implementation is generally faster; the controlled comparison is limited by the tiny sample, rate limits, shared loopback client/server, and Windows build.

## Raw evidence index

- HTTPD direct keep-alive/no-keep-alive: `raw/s01_httpd_keepalive_r{1,2,3}.txt`, `raw/s02_httpd_no_keepalive_r{1,2,3}.txt`.
- HTTPD concurrency: `raw/s03_httpd_concurrency_c*_r*.txt`.
- Worker sweeps: `raw/s04_httpd_workers_*_r*.txt` (c=50) and `raw/s13_httpd_workers_*_c10_r*.txt` (supplement).
- Nginx proxy/TLS/static and Python static: `raw/s05_*` through `raw/s08_*`, plus `raw/s14_*` and `raw/s15_*` low-load static comparisons.
- Rate-limit and saturation: `raw/s09_*`, `raw/s10_*`, `rate-limit-counts.txt`, and `saturation-counters.txt`.
- 5 MiB static files: `raw/s11_*` and `raw/s12_*`.
- First and second harness passes are retained under `raw/attempt-1/` and `raw/attempt-2/`; the final table uses root-level raw outputs only.

See [`../BENCHMARKS.md`](../BENCHMARKS.md) for the measurement protocol. Docker was not available and was not built or run.
