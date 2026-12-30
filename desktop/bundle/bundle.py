"""D5.11 private, offline Apple Silicon preflight. No installer or signing path."""

import json
import os
import plistlib
import shutil
import signal
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "delivery")]

import archive
import audit
import icon
import stage
from stage import APP, DIST, lab, plain, put, require, sha

NAME = "Sage Path"
IDENTIFIER = "local.studytracker.sagepath.preflight.d511"
EXECUTABLE = "Contents/MacOS/" + NAME
RESOURCES = "Contents/Resources/"
SKIP = {RESOURCES + "default_app.asar", RESOURCES + "electron.icns"}


def branded(name):
    if name == "Contents/MacOS/Electron":
        return EXECUTABLE
    if name.startswith("Contents/Frameworks/Electron Helper"):
        return name.replace("Electron Helper", NAME + " Helper")
    return name


def plist(source, header_hash):
    info = plistlib.loads(plain(source))
    info["CFBundleShortVersionString"] = archive.APP_VERSION
    info["CFBundleVersion"] = "511"
    if source == APP / "Contents/Info.plist":
        for key in list(info):
            if key.endswith("UsageDescription") or key == "NSAppTransportSecurity":
                del info[key]
        info.update(
            CFBundleIdentifier=IDENTIFIER,
            CFBundleName=NAME,
            CFBundleExecutable=NAME,
            CFBundleDisplayName="Sage Path 学习桌",
            CFBundleIconFile="SagePath.icns",
            LSApplicationCategoryType="public.app-category.education",
            LSUIElement=True,
            ElectronAsarIntegrity={
                "Resources/app.asar": dict(algorithm="SHA256", hash=header_hash)
            },
        )
    else:
        helper = info["CFBundleName"].replace("Electron Helper", NAME + " Helper")
        suffix = helper.partition("(")[2].rstrip(")").lower()
        info.update(
            CFBundleName=helper,
            CFBundleDisplayName=helper,
            CFBundleExecutable=helper,
            CFBundleIdentifier=IDENTIFIER + ".helper" + ("." + suffix if suffix else ""),
        )
    return plistlib.dumps(info)


def copy_runtime(root, entries, header_hash):
    for name, (kind, mode, *details) in sorted(entries.items()):
        if name == "." or name in SKIP:
            continue
        dest = root / branded(name)
        source = APP / name
        if kind == "dir":
            dest.mkdir(mode=0o700)
        elif kind == "link":
            dest.symlink_to(details[0])
        elif name == "Contents/Info.plist" or (
            name.startswith("Contents/Frameworks/Electron Helper")
            and name.endswith("/Contents/Info.plist")
        ):
            put(dest, plist(source, header_hash))
            # Chromium may look for the helper's own resources while sandboxed.
            # The stock helper lacks this directory. Package it empty and private.
            if name.startswith("Contents/Frameworks/"):
                (dest.parent / "Resources").mkdir(mode=0o700)
        else:
            with source.open("rb") as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            if mode & 0o111:
                dest.chmod(0o700)
    for name in audit.NOTICES:
        put(root / RESOURCES / "Licenses" / name, plain(DIST / name))


def assemble(root, temp, entries):
    prepared = temp / "client"
    stage.build(prepared)
    stage.verify(prepared)
    audit.metadata(HERE / "main.cjs")
    raw, header_hash = archive.pack(archive.contents(prepared))
    root.mkdir(mode=0o700)
    copy_runtime(root, entries, header_hash)
    put(root / RESOURCES / "SagePath.icns", icon.icns())
    put(root / archive.ARCHIVE_PATH, raw)


def build(dest):
    stage.environment()
    dest = lab.destination(dest)
    audit.layout(dest)
    entries = audit.host()
    with tempfile.TemporaryDirectory(prefix=".d511-", dir=dest.parent) as directory:
        temp = Path(directory)
        root = temp / "Sage Path.app"
        assemble(root, temp, entries)
        require(audit.native(audit.records(root)) == audit.native(entries), "原生组件字节变化。")
        raw = plain(root / archive.ARCHIVE_PATH)
        require(sha(raw) == audit.ASAR_PIN, "客户端封装摘要变化。")
        archive.unpack(raw)
        digest = audit.verify(root)
        lab.rename_new(root, dest)
        return digest


def main(args):
    os.umask(0o077)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lab.interrupt)
    if len(args) != 2 or args[0] not in ("build", "verify", "gate"):
        sys.exit("用法为 bundle.py build|verify|gate 私有应用绝对路径")
    task, root = args[0], Path(args[1])
    try:
        stage.environment()
        if task == "gate":
            report = audit.gate(root)
            print(json.dumps(report, sort_keys=True))
            return 1 if any(s.startswith("unverified-") for s in report["blocked"]) else 2
        digest = build(root) if task == "build" else audit.verify(root)
        print(f"仅供本机预检，禁止分发。应用树 SHA-256 {digest}")
        return 0
    except (Exception, KeyboardInterrupt):
        if task == "gate":
            print(json.dumps(dict(deliverable=False, blocked=["verification-incomplete"])))
        else:
            print("已停止。请核对构建环境、文件、权限及目标位置，保留系统保护。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
