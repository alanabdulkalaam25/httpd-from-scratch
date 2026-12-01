# HTTP protocol decisions

This server implements a deliberately narrow HTTP/1.1 origin server. It is not a general-purpose proxy or application server.

## Request parsing and framing

- A request line is `METHOD SP request-target SP HTTP-version CRLF`. The implementation accepts only uppercase alphabetic method tokens and HTTP/1.0 or HTTP/1.1. It serves origin-form targets beginning with `/`; a forward proxy would accept absolute-form targets such as `http://host/path`, but this server is not one. Authority-form and `*` are rejected.
- Header names are normalized to lowercase. Obsolete line folding is rejected (RFC 7230 §3.2.4), and request/header byte/count limits bound parser work (431 is defined by RFC 6585).
- The body is read as exactly the declared `Content-Length` before another request is parsed. This matters on keep-alive connections: unread bytes would otherwise become a fake next request and desynchronize the stream. `Content-Length` combined with `Transfer-Encoding` is rejected and the connection is closed (RFC 7230 §3.3.3).
- Chunked request bodies are not implemented. Non-identity transfer encodings are rejected with 501. No range requests are implemented in v1, so 206 is not emitted.

## Method semantics and versions

GET and HEAD are served. A recognized but unsupported method (POST, PUT, DELETE, PATCH, OPTIONS, TRACE, CONNECT) gets 405 plus `Allow: GET, HEAD`: the method is understood but not allowed for this resource. An unknown method token such as FROB gets 501 because the server does not implement that method. HTTP/1.1 is persistent by default; HTTP/1.0 closes by default unless the client explicitly requests keep-alive. HTTP/2 is not implemented by the Python server; HTTP/2 uses a binary framed protocol and requires a different parser and connection model.

## Validators and response framing

ETags are strong, metadata-derived values of `st_mtime_ns` and file size. They are efficient but are not a cryptographic digest of file contents. `If-None-Match` takes precedence over `If-Modified-Since` as specified by RFC 7232 §6. A matching validator produces 304 with an empty body and `Content-Length: 0`. HEAD sends no body while retaining the GET representation length.

## Nginx deployment decisions

- Upstream `keepalive 32` takes effect only with `proxy_http_version 1.1` and `proxy_set_header Connection ""`; otherwise each request opens a new backend connection.
- `sendfile` is omitted: it is not a useful performance switch on Windows, where file transfer uses the Windows `TransmitFile` path rather than Unix `sendfile` semantics.
- HSTS is deliberately short (`max-age=300`) because this lab uses a self-signed certificate. A real deployment should verify HTTPS first, then choose a long policy (often 6–12 months) and a certificate/renewal plan.
- Nginx defaults `limit_req_status` to 503. This configuration uses 429 because the request is valid but being throttled.
- This Nginx build serves traffic with one worker on Windows and has a `FD_SETSIZE=1024` ceiling; results here are not representative of a Linux production deployment.

The Windows Nginx server blocks bind explicitly to `127.0.0.1:8081` and `127.0.0.1:8443`. The separate Docker config listens on the container ports; Compose publishes them on host loopback only.
