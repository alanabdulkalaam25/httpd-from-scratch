from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "deploy" / "nginx.conf"


def test_nginx_directives_present():
    text = CONFIG.read_text(encoding="utf-8")
    for directive in ["limit_req_zone", "limit_conn_zone", "proxy_http_version 1.1",
                      'proxy_set_header Connection ""', "keepalive 32", "ssl_protocols",
                      "add_header X-Content-Type-Options"]:
        assert directive in text


NGINX = Path(r"C:\nginx\nginx.exe")
CERT = ROOT / "deploy" / "certs" / "localhost.crt"
KEY = ROOT / "deploy" / "certs" / "localhost.key"


@pytest.mark.skipif(not NGINX.exists() or not CERT.exists() or not KEY.exists(), reason="nginx or generated lab certificate is unavailable")
def test_nginx_config_validates():
    (ROOT / "deploy" / "logs").mkdir(parents=True, exist_ok=True)
    (ROOT / "deploy" / "temp").mkdir(parents=True, exist_ok=True)
    prefix = str(ROOT / "deploy").replace("\\", "/") + "/"
    result = subprocess.run([str(NGINX), "-p", prefix, "-c", "nginx.conf", "-t"],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
