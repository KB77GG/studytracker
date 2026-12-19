"""Isolate I3 on macOS WebKit. Change one expectation in a transient test copy only."""

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

root = Path.cwd().resolve()
sys.path.insert(0, str(root / "docs/reviews/student-practice-pwa1-20261219"))
import pwa1_browser as browser

out = Path(sys.argv[1]).resolve()
if out.is_relative_to(root) or out.exists():
    raise SystemExit("Expected a new directory outside the checkout")
source = browser.DRIVER.read_text()
old = "assert.match(await page.locator('#installHint').textContent(), /浏览器菜单|地址栏|安装/);"
new = """assert.match(await page.evaluate(() => navigator.userAgent), /Macintosh.*Version\\/.*Safari\\//);
    assert.match(await page.locator('#installHint').textContent(), /Safari.*文件.*添加到程序坞.*网页版/);"""
assert source.count(old) == 1
with tempfile.TemporaryDirectory(prefix="i3-check-") as tmp:
    browser.DRIVER = Path(tmp) / "webkit_hint.cjs"
    browser.DRIVER.write_text(source.replace(old, new))
    sys.exit(browser.standalone(SimpleNamespace(out=out, engine="webkit", only="I3")))
