"""Only launch the pinned local client under an external hidden, muted observer."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage
from stage import put, require


def exercise(source, temp):
    stage.environment()
    stage.host()
    stage.verify(source)
    stage.physical(temp)
    home, tmp, observer = (temp / name for name in ("home", "tmp", "observer"))
    for folder in (home, tmp, observer, home / "profile"):
        folder.mkdir(mode=0o700)
    client = temp / "client"
    shutil.copytree(source, client, symlinks=True)
    stage.verify(client)
    put(client / ".DS_Store", b"metadata")
    put(observer / "package.json", b'{"name":"check-observer","main":"observe.cjs"}')
    put(observer / "observe.cjs", stage.plain(stage.HERE / "observe.cjs"))
    process = subprocess.run(
        [
            stage.BINARY,
            "--enable-sandbox",
            "--disable-background-networking",
            "--mute-audio",
            f"--user-data-dir={home}/profile",
            observer,
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        cwd=temp,
        env=dict(PATH="/usr/bin:/bin", HOME=str(home), TMPDIR=str(tmp)),
        timeout=30,
    )
    result = observer / "result.json"
    require(process.returncode == 0 and result.is_file(), "隐藏窗口异常。")
    data = json.loads(result.read_bytes())
    require(
        data
        == dict(
            states=["SP-10", "SP-13", "SP-10", "SP-13", "SP-10"],
            shown=False,
            unexpected=0,
            clientWindows=1,
            guideWindows=1,
        )
        and len(list(tmp.glob("sage-check-*"))) == 1,
        "预检流程或回收异常。",
    )
    (client / ".DS_Store").unlink()
    stage.verify(client)
    stage.verify(source)
    return data


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 2:
        sys.exit("用法为 smoke.py 已核对的暂存目录绝对路径")
    try:
        with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve()) as folder:
            print(json.dumps(exercise(Path(sys.argv[1]), Path(folder))))
    except (Exception, KeyboardInterrupt):
        sys.exit("预检未通过。请核对私有目录、宿主、窗口与退出回收。")
