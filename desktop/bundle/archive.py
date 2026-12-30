"""Only the twelve reviewed small files, with canonical Electron ASAR headers."""

import json
import struct
from pathlib import Path

from stage import MODULE_FILES, VERSION, checked, lab, require, sha

HERE = Path(__file__).resolve().parent
APP_VERSION = "0.5.11"
STAMP = b"const pin = 'BUNDLE_REQUIRED';"
ARCHIVE_PATH = "Contents/Resources/app.asar"
NAMES = MODULE_FILES | {"main.cjs", "guide.html", "package.json", "manifest.json"}


def contents(stage_dir):
    files = {name: checked(stage_dir / name) for name in MODULE_FILES}
    files["package.json"] = lab.blob(
        dict(
            name="sage-path-preflight-d511",
            productName="Sage Path",
            private=True,
            main="main.cjs",
            version=APP_VERSION,
            clientVersion=VERSION,
        )
    )
    # Keep the offline D5.10 layout, without reusing its phase or packaging claims.
    guide = checked(stage_dir / "先读我.html").decode()
    guide = guide.replace("D5.10", "D5.11").replace("Mac 检查版", "Mac 预检版")
    guide = guide.replace("打开前检查", "内部预检 · D5.11").replace(
        "本机预检 · 请勿转发", "内部预检 · 请勿转发"
    )
    guide = guide.replace(
        "外层文件夹可以改名，内部文件请保持原样。", "请保留 .app 后缀，内部文件保持原样。"
    )
    guide = guide.replace(
        "如果你在浏览器里看说明，只要关闭这个标签页即可。",
        "也可以点“退出检查”。本次预检不会保存账号或学习记录。",
    )
    files["guide.html"] = guide.encode()
    files["main.cjs"] = checked(HERE / "main.cjs")
    require(files["main.cjs"].count(STAMP) == 1, "入口标记错误。")
    files["manifest.json"] = lab.blob(
        dict(
            schema=1,
            phase="D5.11",
            scope="private-local-preflight",
            architecture="macOS-arm64",
            minimumOS="13.0",
            electronHost="45.8.2",
            clientVersion=VERSION,
            appVersion=APP_VERSION,
            hashRule="SHA-256; restore main.cjs pin value to BUNDLE_REQUIRED",
            files={name: sha(raw) for name, raw in files.items()},
        )
    )
    pin = sha(files["manifest.json"]).encode()
    files["main.cjs"] = files["main.cjs"].replace(STAMP, STAMP.replace(b"BUNDLE_REQUIRED", pin))
    return files


def pack(files):
    require(set(files) == NAMES, "封装范围异常。")
    header = {"files": {}}
    data = bytearray()
    for name, raw in sorted(files.items()):
        require(0 < len(raw) < 262144, "只支持已审阅的单块客户端文件。")
        folder = header
        for part in name.split("/")[:-1]:
            folder = folder["files"].setdefault(part, {"files": {}})
        digest = sha(raw)
        folder["files"][Path(name).name] = dict(
            size=len(raw),
            offset=str(len(data)),
            integrity=dict(algorithm="SHA256", hash=digest, blockSize=4194304, blocks=[digest]),
        )
        data.extend(raw)
    # Chromium Pickle: 32-bit size of header pickle, then a padded UTF-8 string.
    text = json.dumps(header, sort_keys=True, separators=(",", ":")).encode()
    padded = text + b"\0" * (-len(text) % 4)
    prefix = struct.pack("<4I", 4, len(padded) + 8, len(padded) + 4, len(text))
    return prefix + padded + data, sha(text)


def unpack(blob):
    """Only call on an already pinned archive. Re-encode to reject gaps and extras."""
    size = struct.unpack_from("<I", blob, 12)[0]
    header = json.loads(blob[16 : 16 + size])
    data = blob[16 + size + (-size % 4) :]
    files = {}
    for name in NAMES:
        record = header
        for part in name.split("/"):
            record = record["files"][part]
        start = int(record["offset"])
        files[name] = data[start : start + record["size"]]
    require(pack(files)[0] == blob, "ASAR 结构或内容异常。")
    return files
