from io import BytesIO

import pytest

from httpd.request import HTTPError, parse_headers, parse_request_line, read_request


def test_valid_request_line():
    assert parse_request_line(b"GET /hello HTTP/1.1\r\n") == ("GET", "/hello", "HTTP/1.1")


@pytest.mark.parametrize(("line", "status", "max_line"), [
    (b"get / HTTP/1.1\r\n", 400, 8192),
    (b"GET / HTTP/2.0\r\n", 505, 8192),
    (b"GET http://example.test/ HTTP/1.1\r\n", 400, 8192),
    (b"GET /" + b"a" * 20 + b" HTTP/1.1\r\n", 414, 16),
])
def test_request_line_rejections(line, status, max_line):
    with pytest.raises(HTTPError) as error:
        parse_request_line(line, max_request_line=max_line)
    assert error.value.status == status


def test_duplicate_and_missing_host():
    with pytest.raises(HTTPError) as duplicate:
        read_request(BytesIO(b"Host: a\r\nHost: b\r\n\r\n"), b"GET / HTTP/1.1\r\n", max_request_line=8192, max_header_count=100, max_header_bytes=16384, max_body=1024)
    assert duplicate.value.status == 400
    with pytest.raises(HTTPError) as missing:
        read_request(BytesIO(b"\r\n"), b"GET / HTTP/1.1\r\n", max_request_line=8192, max_header_count=100, max_header_bytes=16384, max_body=1024)
    assert missing.value.status == 400


@pytest.mark.parametrize("headers", [b" Folded: yes\r\n\r\n", b"Broken\r\n\r\n"])
def test_malformed_headers(headers):
    with pytest.raises(HTTPError) as error:
        parse_headers(BytesIO(headers))
    assert error.value.status == 400


@pytest.mark.parametrize("length", [b"abc", b"-5"])
def test_bad_content_length(length):
    raw = b"Host: a\r\nContent-Length: " + length + b"\r\n\r\n"
    with pytest.raises(HTTPError) as error:
        read_request(BytesIO(raw), b"POST / HTTP/1.1\r\n", max_request_line=8192, max_header_count=100, max_header_bytes=16384, max_body=1024)
    assert error.value.status == 400


def test_content_length_transfer_encoding_rejected():
    raw = b"Host: a\r\nContent-Length: 5\r\nTransfer-Encoding: chunked\r\n\r\n"
    with pytest.raises(HTTPError) as error:
        read_request(BytesIO(raw), b"POST / HTTP/1.1\r\n", max_request_line=8192, max_header_count=100, max_header_bytes=16384, max_body=1024)
    assert error.value.status == 400 and error.value.close


def test_header_count_limit():
    raw = b"".join(f"X-{i}: y\r\n".encode() for i in range(101)) + b"\r\n"
    with pytest.raises(HTTPError) as error:
        parse_headers(BytesIO(raw), max_header_count=100)
    assert error.value.status == 431


def test_very_large_content_length_is_413_without_integer_conversion():
    raw = b"Host: a\r\nContent-Length: " + b"9" * 5000 + b"\r\n\r\n"
    with pytest.raises(HTTPError) as error:
        read_request(BytesIO(raw), b"POST / HTTP/1.1\r\n", max_request_line=8192, max_header_count=100, max_header_bytes=16384, max_body=1024)
    assert error.value.status == 413 and error.value.close


def test_header_name_rejects_backslash():
    with pytest.raises(HTTPError) as error:
        parse_headers(BytesIO(b"Bad\\Name: x\r\n\r\n"))
    assert error.value.status == 400
