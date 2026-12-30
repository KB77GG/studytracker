"""Build the single-file offline preview on stdout, using only frozen local inputs."""

import base64
import hashlib
import os
import re
import stat
import subprocess
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path.home() / ".local/share/studytracker/sage-selfcheck-20261228/work"
NOTICES = HERE.parent / "notices/generate.py"
FIXTURES = HERE.parent / "playback/fixtures.py"
PINS = {
    NOTICES: "98c345806c6e25d8cd03fbe6c9006ecd6a8e978d23e6a413057943e630c9b19c",
    FIXTURES: "c291c3bd94e6d82747daff9385003165bb3a7f2723b84c9d4075e934cb019f4d",
}
TRACKS = {
    "VBR": ("seek.mp3", "cf51cba7b9e30c3438b2dc68e76daa725df7977456eb014a42c8b8a1431b7d5d"),
    "CBR": ("control.mp3", "d495211e97c0de31ce96e9253b937fa7d849ac43a64544b91042a8c1747542ca"),
}


def checked(path, expected):
    if not path.is_file() or path.resolve() != path:
        raise ValueError("regular file required")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("unexpected input")
    return data


def pinned(path):
    # Run exactly the source we hashed, with no second read or import from a stale pyc.
    module = types.ModuleType(path.stem)
    module.__file__ = str(path)
    exec(compile(checked(path, PINS[path]), str(path), "exec"), vars(module))
    return module


def samples():
    fixture = pinned(FIXTURES)
    if (
        WORK.resolve() != WORK
        or not WORK.is_dir()
        or WORK.stat().st_uid != os.getuid()
        or stat.S_IMODE(WORK.stat().st_mode) != 0o700
    ):
        raise ValueError("private workspace required")
    with tempfile.TemporaryDirectory(dir=WORK, prefix="pulses-") as folder:
        env = {
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "LANG": "en_US.UTF-8",
            "HOME": folder,
            "CFFIXED_USER_HOME": folder,
            "TMPDIR": folder,
        }
        page = Path(folder) / "page"
        page.mkdir(mode=0o700)
        fixture.synthesize(page, env)  # Same PCM, frame-size checks and linear decode as D5.19.
        return {
            key: base64.b64encode(checked(page / name, digest)).decode("ascii")
            for key, (name, digest) in TRACKS.items()
        }


def render():
    notices = pinned(NOTICES)
    data = notices.payload()
    reading = notices.json_text({"mit": data["mit"], "rows": data["rows"]})
    page = (HERE / "page.html").read_text(encoding="utf-8")
    css = (HERE / "page.css").read_text(encoding="utf-8")
    scripts = ("measure.js", "reader.js", "check.js")
    js = "\n".join((HERE / name).read_text(encoding="utf-8") for name in scripts)
    pins = notices.json_text({key.lower(): digest for key, (_, digest) in TRACKS.items()})
    js = '(() => {\n"use strict";\nconst pins = ' + pins + ";\n" + js + "\n})();"
    if "</script" in js.lower() or "</style" in css.lower():
        raise ValueError("unsafe template")
    parts = {
        "SCRIPT_HASH": notices.csp_hash(js),
        "STYLE_HASH": notices.csp_hash(css),
        "SCRIPT": js,
        "STYLE": css,
        "DATA": reading,
        **samples(),
    }
    if sorted(re.findall(r"@@(\w+)@@", page)) != sorted(parts):
        raise ValueError("bad template")
    return re.sub(r"@@(\w+)@@", lambda match: parts[match[1]], page).encode()


if __name__ == "__main__":
    try:
        if len(sys.argv) != 1:
            raise ValueError("no arguments")
        output = render()
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
        sys.exit("未生成。请核对本机固定输入、工具、模板与私有目录，不接受额外参数。")
    sys.stdout.buffer.write(output)
