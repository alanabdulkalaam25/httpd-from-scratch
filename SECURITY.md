# Security notes

## Threat model and scope

If exposed publicly, this server would receive arbitrary request lines, headers, bodies, paths, and slow connections from untrusted clients. The controls below reduce common parser, path, resource-exhaustion, and disclosure risks; they do not make this a production server. The project is unaudited, has no authentication or WAF, and must remain loopback-only for this lab. The final Windows Nginx config binds only `127.0.0.1:8081` and `127.0.0.1:8443`, and Compose publishes to host loopback only. An initial listener check caught wildcard binds during bring-up; they were corrected and reloaded before the final test and benchmark runs.

## Path traversal and filesystem disclosure

The server URL-decodes the path exactly once, rejects NUL and every backslash, rejects drive/UNC forms, joins to the canonical document root, resolves symlinks with `realpath`, and checks `commonpath` containment before opening the file. It also rejects a final path component containing `:` to block Windows alternate data streams. Decoding after a containment check is a bug: `%2e%2e` could become `..` only after the check. Traversal attempts return a generic 400/404 body without a filesystem path. `secret.txt` is a harmless marker outside `www/` used only by the local conformance checks.

Directories serve `index.html` when present; otherwise the server returns 403 and never lists contents. This avoids revealing file names and directory structure.

## Request smuggling and exact framing

Requests containing both `Content-Length` and `Transfer-Encoding` receive 400 and the connection closes (RFC 7230 §3.3.3). Conflicting lengths are rejected. The server reads exactly the declared body length before parsing a subsequent keep-alive request; failing to consume exactly that length can make front and back ends disagree about message boundaries. Chunked request bodies are out of scope.

## Log injection

Combined log fields (`%r`, Referer, User-Agent) escape quotes, backslashes, C0 control bytes, and DEL. This prevents a malicious CR/LF from creating a forged second log line. The conformance probe sends a percent-encoded CRLF attempt and verifies it occupies one line; direct unit coverage also exercises control-byte escaping. Header parsing rejects literal control bytes before normal request logging.

## Slow clients and resource limits

Each socket has a read timeout; keep-alive idle reads use a shorter timeout. Request-line, header-count, header-byte, and body-size limits cap per-request work. The queue is bounded at twice the worker count and overload receives a best-effort 503 instead of creating unbounded threads. `scripts/slowloris_probe.py` is a defensive, localhost-only check against this project's own server; its observed result is recorded in `docs/slowloris-result.txt` after the run. These controls are not DDoS protection.

## Information disclosure and TLS

The Python `Server` banner is fixed to `httpd-scratch/1.0` and does not disclose Python or OS versions. Nginx has `server_tokens off`. Error pages are generic and do not include resolved paths or tracebacks; unexpected exceptions are logged to stderr. `/__stats` is disabled unless `--enable-stats` is explicitly used and is for development only.

The TLS certificate is self-signed and for local testing only; HSTS is only 300 seconds. A real deployment needs a publicly trusted certificate and automated renewal (for example ACME), a reviewed cipher/protocol policy, appropriate monitoring/OCSP handling, and HSTS only after HTTPS and all subdomains are verified.

## Explicit non-claims

This code has not been security-audited and is not production-ready. It has no WAF, authentication, rate limiting at the Python layer, HTTP/2, compression, range requests, or chunked request bodies. The nginx tier demonstrates basic controls only; it is not a substitute for deployment hardening.
