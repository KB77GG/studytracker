"""Check the documented proxy fragment and boot/stop the throwaway preview twice."""

import re
import signal
import subprocess
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

here = Path(__file__).resolve().parent
snippet = (here / "practice-proxy.conf").read_text()
for prefix in ("/static/", "/practice/sprint/assets/"):
    fragment = snippet.split("location ^~ " + prefix + " {", 1)[1].split("}", 1)[0]
    assert all(
        item in fragment
        for item in (
            "proxy_pass http://127.0.0.1:5002;",
            "proxy_cache off;",
            "access_log off;",
            "proxy_set_header Cookie $http_cookie;",
            "proxy_set_header Authorization $http_authorization;",
            "proxy_set_header Range $http_range;",
            "proxy_set_header If-Range $http_if_range;",
        )
    )
    assert not re.search(r"\b(?:alias|try_files|root|rewrite)\b", fragment)
print("代理示例两段静态核对通过，未加载到 Nginx")
for _ in range(2):
    proc = subprocess.Popen([here / "w2", "serve"], stdout=subprocess.PIPE, text=True)
    try:
        url = proc.stdout.readline().strip()
        assert re.fullmatch(r"http://127[.]0[.]0[.]1:\d+/w0", url)
        local = build_opener(ProxyHandler({}))
        with local.open(url, timeout=10) as entry:
            assert "进入林同学的练习" in entry.read().decode()
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:
                extra, _ = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            assert proc.returncode == 0 and not extra
print("两次独立临时预览启动、入口与 Ctrl+C 退出码 0 通过")
