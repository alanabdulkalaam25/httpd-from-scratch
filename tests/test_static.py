import os
import time

import pytest

from httpd.request import HTTPError
from httpd.static import inspect_file, resolve_path, serve_static


def test_resolve_and_unknown_type(tmp_path):
    (tmp_path / "index.html").write_text("hello")
    (tmp_path / "thing.unknown").write_text("x")
    assert resolve_path(tmp_path, "/") == os.path.realpath(tmp_path / "index.html")
    assert inspect_file(tmp_path, "/thing.unknown").content_type == "application/octet-stream"


@pytest.mark.parametrize(("name", "content_type"), [
    ("a.js", "text/javascript; charset=utf-8"), ("a.css", "text/css; charset=utf-8"),
    ("a.json", "application/json"), ("a.svg", "image/svg+xml"),
])
def test_content_type_overrides(tmp_path, name, content_type):
    (tmp_path / name).write_text("x")
    assert inspect_file(tmp_path, "/" + name).content_type == content_type


def test_etag_stable_and_changes(tmp_path):
    file = tmp_path / "index.html"
    file.write_text("one")
    first = inspect_file(tmp_path, "/index.html").etag
    assert inspect_file(tmp_path, "/index.html").etag == first
    time.sleep(0.002)
    file.write_text("longer")
    assert inspect_file(tmp_path, "/index.html").etag != first


@pytest.mark.parametrize("target", ["/../secret.txt", "/%2e%2e/secret.txt", "/..\\secret.txt", "/C:\\Windows\\win.ini", "/foo.txt::$DATA"])
def test_unsafe_paths_rejected(tmp_path, target):
    with pytest.raises(HTTPError):
        resolve_path(tmp_path, target)


def test_outside_symlink_rejected(tmp_path):
    outside = tmp_path.parent / (tmp_path.name + "-outside")
    outside.write_text("outside")
    try:
        (tmp_path / "link.txt").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted")
    with pytest.raises(HTTPError):
        resolve_path(tmp_path, "/link.txt")


def test_conditional_requests_and_precedence(tmp_path):
    (tmp_path / "index.html").write_text("payload")
    metadata = inspect_file(tmp_path, "/index.html")
    not_match = serve_static(tmp_path, "/index.html", {"if-none-match": metadata.etag})
    assert not_match.status == 304
    ims = serve_static(tmp_path, "/index.html", {"if-modified-since": metadata.last_modified})
    assert ims.status == 304
    precedence = serve_static(tmp_path, "/index.html", {"if-none-match": '"not-this"', "if-modified-since": metadata.last_modified})
    assert precedence.status == 200
