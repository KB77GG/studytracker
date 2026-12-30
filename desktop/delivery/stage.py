"""D5.10 local client staging. No installer, runtime copy, lab ticket or publish operation."""

import hashlib
import json
import os
import platform
import plistlib
import signal
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lab"))

import build_runtime as lab
from runtime_inputs import MODULES, PROJECT, VENV, arm64, checked, desktop, plain, put, require

VERSION = "0.1.0-d17.0"
ELECTRON = "45.8.2"
DIST = MODULES / "electron/dist"
APP = DIST / "Electron.app"
BINARY = APP / "Contents/MacOS/Electron"
TSC = MODULES / "@typescript/typescript-darwin-arm64/lib/tsc"
CLIENT = "exam-journal exam offline policy preload secure session window".split()
MODULE_FILES = {f"dist/main/{name}.js" for name in CLIENT}
FILES = MODULE_FILES | {"先读我.html", "package.json", "main.cjs"}
FOLDERS = {"dist", "dist/main"}
MARK = b"const pin = 'STAGE_REQUIRED';"
# Reviewed independently of any manifest supplied by the candidate.
PIN = "f06d2a305676e96e08af66869eb4d44f6ed4106ae23db095cc6f9727ea84e344"
SOURCE_PIN = "462afce4621e2d8b10845dd4da6dbf0cf36f1c9ee4ce8b830dc5fc848dba831d"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def environment():
    require(
        __debug__
        and sys.flags.isolated
        and sys.dont_write_bytecode
        and sys.platform == "darwin"
        and platform.machine() == "arm64"
        and Path(sys.prefix) == VENV
        and PROJECT == Path.cwd()
        and not any(os.path.lexists(PROJECT / p) for p in (".env", "instance", "app.db")),
        "请在独立工作树根使用指定的 Apple 芯片构建环境及 -IB。",
    )


def private(path, folder):
    st = path.lstat()
    require(
        st.st_uid == os.getuid()
        and (
            (stat.S_ISDIR(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o700)
            if folder
            else (
                stat.S_ISREG(st.st_mode)
                and st.st_nlink == 1
                and stat.S_IMODE(st.st_mode) == 0o600
                and 0 < st.st_size < 256 * 1024
            )
        ),
        "目录或文件类型、所有权、权限或大小不符。",
    )


def physical(path):
    require(
        path.is_absolute() and path.resolve(strict=True) == path,
        "请使用本机物理绝对路径。",
    )
    private(path, True)


def check_attributes(*paths, plain_stage=False):
    result = subprocess.run(
        ["/usr/bin/xattr", "-r", *paths],
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        check=True,
        timeout=15,
    )
    require(b"com.apple.quarantine" not in result.stdout, "系统隔离标记，已停止。")
    if plain_stage:
        require(not result.stdout, "暂存目录含附加元数据。")


def host():
    """Reproduce D5.9's runtime digest in place. Never copy or re-sign Electron."""
    require(DIST.resolve(strict=True) == DIST, "宿主目录异常。")
    entries = {}
    for directory, folders, files in os.walk(DIST, onerror=raise_io):
        for name in folders + files:
            path = Path(directory) / name
            key = "electron/" + path.relative_to(DIST).as_posix()
            st = path.lstat()
            if stat.S_ISLNK(st.st_mode):
                target = path.readlink()
                require(
                    path.is_relative_to(APP)
                    and not target.is_absolute()
                    and ".." not in target.parts
                    and path.resolve(strict=True).is_relative_to(APP),
                    "宿主链接异常。",
                )
                entries[key] = dict(type="link", target=str(target))
            elif stat.S_ISDIR(st.st_mode):
                entries[key] = dict(type="dir")
            else:
                require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "宿主文件类型异常。")
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                entries[key] = dict(type="file", sha256=digest, execute=bool(st.st_mode & 0o111))
    digest = lab.runtime_hash(entries, "electron")
    require(digest == lab.RUNTIMES["electron"], "宿主摘要不匹配。")
    check_attributes(DIST)
    arm64(BINARY)
    require(
        plain(DIST / "version").strip().decode() == ELECTRON
        and plistlib.loads(plain(APP / "Contents/Info.plist"))["LSMinimumSystemVersion"] == "13.0",
        "宿主版本不匹配。",
    )
    return digest


def raise_io(error):
    raise error


def sources():
    names = [
        "package.json",
        "package-lock.json",
        "tsconfig.json",
        *(f"src/main/{name}.ts" for name in sorted([*CLIENT, "index"])),
    ]
    return sha(lab.blob({name: sha(checked(HERE.parent / name)) for name in names}))


def manifest(root, marker):
    hashes = {}
    for name in FILES:
        raw = checked(root / name)
        if name == "main.cjs":
            require(raw.count(marker) == 1, "入口清单标记异常。")
            raw = raw.replace(marker, MARK)
        hashes[name] = sha(raw)
    return lab.blob(
        dict(
            schema=1,
            scope="private-local-preflight",
            architecture="macOS-arm64",
            minimumOS="13.0",
            electronHost=ELECTRON,
            clientVersion=VERSION,
            hashRule="SHA-256; restore main.cjs pin value to STAGE_REQUIRED",
            files=hashes,
        )
    )


def stamped(pin):
    return MARK.replace(b"STAGE_REQUIRED", pin.encode("ascii"))


def verify(root):
    physical(root)
    actual = set()
    for directory, folders, files in os.walk(root, onerror=raise_io):
        for name in folders + files:
            path = Path(directory) / name
            key = path.relative_to(root).as_posix()
            require(key in FOLDERS | FILES | {"manifest.json"}, "目录含额外条目。")
            private(path, key in FOLDERS)
            actual.add(key)
    require(actual == FOLDERS | FILES | {"manifest.json"}, "目录缺件。")
    raw = plain(root / "manifest.json")
    require(sha(raw) == PIN and raw == manifest(root, stamped(PIN)), "客户端或清单摘要异常。")
    check_attributes(root, plain_stage=True)
    return PIN


def assemble(root, temp):
    require(sources() == SOURCE_PIN, "请重新审阅客户端输入。")
    check_attributes(TSC, HERE / "main.cjs", HERE / "guide.html")
    version = desktop(temp, temp)
    require(version == VERSION, "客户端版本不匹配。")
    for name in MODULE_FILES:
        put(root / name, checked(temp / "desktop" / name))
    package = dict(name="sage-path-check", version=version, private=True, main="main.cjs")
    put(root / "package.json", lab.blob(package))
    put(root / "先读我.html", checked(HERE / "guide.html"))
    put(root / "main.cjs", checked(HERE / "main.cjs"))
    raw = manifest(root, MARK)
    put(root / "manifest.json", raw)
    entry = root / "main.cjs"
    entry.write_bytes(plain(entry).replace(MARK, stamped(sha(raw))))


def build(dest):
    environment()
    dest = lab.destination(dest)
    physical(dest.parent)
    require(
        not any(part.lower().endswith((".app", ".asar")) for part in dest.parts),
        "只接受普通暂存目录。",
    )
    host()
    with tempfile.TemporaryDirectory(prefix=".d510-", dir=dest.parent) as folder:
        temp = Path(folder)
        root = temp / "candidate"
        root.mkdir(mode=0o700)
        assemble(root, temp)
        digest = verify(root)
        lab.rename_new(root, dest)
        return digest


def signing():
    def inspect(*args):
        return subprocess.run(
            ["/usr/bin/codesign", *args, APP],
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
            capture_output=True,
            timeout=15,
        )

    strict = inspect("--verify", "--deep", "--strict")
    info = inspect("-dvvv")
    identity = "unknown"
    if info.returncode == 0:
        if b"Signature=adhoc" in info.stderr:
            identity = "adhoc"
        elif b"Authority=Developer ID Application:" in info.stderr:
            identity = "developer-id-label"
    return {"strictExit": strict.returncode, "hostIdentity": identity}


def gate(root):
    # No config, switches or user-supplied attestations can turn this into a release path.
    blocked = [
        "no-installable-app",
        "no-signed-developer-id-client",
        "no-notarization-evidence",
        "redistribution-review-pending",
        "no-approved-service",
        "no-second-mac-acceptance",
    ]
    report = dict(deliverable=False, blocked=blocked, stage="invalid", scope="private-local-only")
    try:
        report["manifest"] = verify(root)
        report["stage"] = "verified"
    except (OSError, ValueError, subprocess.SubprocessError):
        blocked.append("invalid-stage")
    try:
        report["hostDigest"] = host()
        report.update(signing())
        if report["strictExit"] != 0:
            blocked.append("host-strict-signature-failed")
        if report["hostIdentity"] != "developer-id-label":
            blocked.append("host-no-developer-id")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        blocked.append("unverified-host")
    return report


def main(args):
    os.umask(0o077)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lab.interrupt)
    if len(args) != 2 or args[0] not in ("build", "verify", "gate"):
        sys.exit("用法为 stage.py build|verify|gate 私有目录绝对路径")
    task, root = args[0], Path(args[1])
    try:
        environment()
        if task == "gate":
            report = gate(root)
            print(json.dumps(report, sort_keys=True))
            return 2 if report["stage"] == "verified" else 1
        digest = build(root) if task == "build" else verify(root)
    except (Exception, KeyboardInterrupt):
        sys.exit("已停止。请核对独立环境、私有目录、完整性及宿主，保留系统保护。")
    print(f"仅本机，禁止分发。清单 SHA-256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
