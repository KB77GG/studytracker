"""Run the original verified app once, muted and invisible. No JS injection."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bundle import EXECUTABLE, audit, require, stage


def exercise(root):
    stage.environment()
    audit.host()
    audit.verify(root)
    parent = Path(os.environ["TMPDIR"])
    audit.workspace(parent)
    with tempfile.TemporaryDirectory(prefix="d511-", dir=parent) as folder:
        temp = Path(folder)
        home, tmp = temp / "home", temp / "tmp"
        home.mkdir(mode=0o700)
        tmp.mkdir(mode=0o700)
        proc = subprocess.run(
            [root / EXECUTABLE, "--no-startup-window", "--mute-audio"],
            cwd=temp,
            env=dict(PATH="/usr/bin:/bin", HOME=str(home), TMPDIR=str(tmp)),
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=25,
        )
        require(proc.returncode == 0, "预检或系统启动异常，请停止。")
        if proc.stderr:
            print("隐藏进程有诊断输出，请保留保护并停止，勿外发本机日志。", file=sys.stderr)
            raise ValueError("预检需进一步核查。")
        status = json.loads(proc.stdout)
        require(
            status == dict(code="SP-10", isPackaged=True, visible=False, muted=True),
            "预检状态异常。",
        )
        profiles = list(tmp.glob("sage-path-d511-*"))
        require(len(profiles) == 1, "预检目录异常。")
        for name in ("userData", "sessionData", "logs", "crashDumps", "downloads", "appData"):
            stage.physical(profiles[0] / name)
        audit.verify(root)
    require(not temp.exists(), "临时目录未回收。")
    return status


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 2:
        sys.exit("用法为 smoke.py 私有应用绝对路径")
    try:
        print(json.dumps(exercise(Path(sys.argv[1]))))
    except (Exception, KeyboardInterrupt):
        sys.exit("隐藏预检未通过。请停止并核对环境、应用完整性和退出状态。")
