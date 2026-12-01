import pytest

from httpd.config import parse_args


def test_defaults_are_loopback():
    config = parse_args([])
    assert config.host == "127.0.0.1" and config.port == 8080


def test_container_host_is_permitted():
    assert parse_args(["--host", "0.0.0.0"]).host == "0.0.0.0"


def test_other_public_bind_address_rejected():
    with pytest.raises(SystemExit):
        parse_args(["--host", "192.0.2.10"])
