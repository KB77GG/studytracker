"""Emit the local D5.15 reading copy on stdout. Never load an HTML document in a browser."""

import base64
import hashlib
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIVATE = Path.home() / ".local/share/studytracker"
INPUTS = PRIVATE / "sage-notices-20261227/inputs"
CATALOG = PRIVATE / "sage-compliance-20261227/qa/catalog.json"
BASE = HERE.parent / "compliance/materials.json"
BASE_SHA = "3a46bcc15f27abb0a1d71542e64f8c509df4246df1c0db902c0cd974d1790e18"
CATALOG_SHA = "ce0f95f0a5dd014b9b82a593dc73b7cecaa4cc3a082347dc80506b41938eec1b"


def check(ok):
    if not ok:
        raise ValueError("基线、索引或声明不符")


def read_fixed(path, digest, size):
    check(path.is_file() and path.resolve() == path and path.stat().st_size == size)
    data = path.read_bytes()
    check(len(data) == size and hashlib.sha256(data).hexdigest() == digest)
    return data


def extract(credits, index):
    blocks = credits.split(b'<div class="product">')[1:]
    check(len(blocks) == len(index) == 501)
    rows = []
    for n, (block, expected) in enumerate(zip(blocks, index, strict=True), 1):
        (title,) = re.findall(rb'<span class="title">([^<]+)</span>', block)
        (raw,) = re.findall(rb"<pre>(.*?)</pre>", block, re.S)
        name = html.unescape(title.decode())
        check(expected["no"] == n and expected["title"] == name)
        check(hashlib.sha256(raw).hexdigest() == expected["sha256"])
        rows.append({"no": n, "title": name, "text": html.unescape(raw.decode())})
    return rows


def payload():
    materials = json.loads(read_fixed(BASE, BASE_SHA, 19502))
    catalog = json.loads(read_fixed(CATALOG, CATALOG_SHA, 138394))
    copies = materials["observed"]["copies"]
    check(copies == catalog["rootNotice"])
    files = {
        name: read_fixed(INPUTS / name, pin["sha256"], pin["bytes"]) for name, pin in copies.items()
    }
    check(materials["status"] == "blocked" and materials["deliverable"] is False)
    check(len(materials["blockers"]) == 12)
    return {
        "status": "blocked",
        "deliverable": False,
        "blockers": [{"id": b["id"], "gap": b["gap"]} for b in materials["blockers"]],
        "mit": files["LICENSE"].decode(),
        "rows": extract(files["LICENSES.chromium.html"], catalog["rows"]),
    }


def json_text(data):
    # This inert script body must have no HTML delimiters, even in quoted legal text.
    raw = json.dumps(data, separators=(",", ":"))
    return raw.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")


def csp_hash(text):
    return "sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def render():
    page = (HERE / "page.html").read_text(encoding="utf-8")
    css = (HERE / "page.css").read_text(encoding="utf-8")
    js = "\n".join((HERE / f).read_text(encoding="utf-8") for f in ("drill.js", "reader.js"))
    check("</script" not in js.lower() and "</style" not in css.lower())
    parts = {
        "STYLE_HASH": csp_hash(css),
        "SCRIPT_HASH": csp_hash(js),
        "STYLE": css,
        "SCRIPT": js,
        "DATA": json_text(payload()),
    }
    check(all(page.count("@@" + key + "@@") == 1 for key in parts))
    return re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], page).encode()


if __name__ == "__main__":
    try:
        check(len(sys.argv) == 1)
        output = render()
    except (OSError, ValueError, KeyError):
        sys.exit("未生成。请核对固定输入、模板与调用方式，不接受额外参数。")
    sys.stdout.buffer.write(output)
