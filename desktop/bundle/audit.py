"""Read-only validation. The trust anchors live outside the candidate."""

import ctypes
import errno
import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path

import stage
from stage import APP, DIST, lab, plain, require, sha

HOST_PIN = "6032833e6214a82d63f5fba54bb267bceba9496309168bd8cd3d3fc1a6f2f781"
ZIP_DECLARED = "4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e"
TREE_PIN = "b136c2615bc1d005aa74d1cdff24635696a7292092e7284865e3d7e54e835595"
ASAR_PIN = "44a9158392556e4c1e73a655965b2da60a4917f00317a69ebe138b85acfcc286"
NOTICES = ("LICENSE", "LICENSES.chromium.html")
LIBC = ctypes.CDLL(None, use_errno=True)
LIBC.listxattr.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
LIBC.listxattr.restype = ctypes.c_ssize_t
LIBC.acl_get_link_np.restype = ctypes.c_void_p
LIBC.acl_free.argtypes = [ctypes.c_void_p]


def metadata(path):
    raw = os.fsencode(path)
    st = path.lstat()
    # Darwin XATTR_NOFOLLOW, ACL_TYPE_EXTENDED. Never strip metadata, even on a copy.
    require(
        st.st_uid == os.getuid() and not st.st_flags and LIBC.listxattr(raw, None, 0, 1) == 0,
        "所有权、文件标记或扩展属性异常。",
    )
    ctypes.set_errno(0)
    acl = LIBC.acl_get_link_np(raw, 256)
    if acl:
        LIBC.acl_free(acl)
        raise ValueError("不接受附加访问控制列表。")
    require(ctypes.get_errno() == errno.ENOENT, "无法确认权限。")
    return st


def records(root, host=False):
    """Never descend into a link or open a device. Match every path, even empty dirs."""
    records = {}
    pending = [root]
    while pending:
        path = pending.pop()
        name = path.relative_to(root).as_posix()
        st = metadata(path)
        mode = stat.S_IMODE(st.st_mode)
        if stat.S_ISLNK(st.st_mode):
            target = os.readlink(path)
            require(
                mode == (0o755 if host else 0o700)
                and st.st_nlink == 1
                and name.startswith("Contents/Frameworks/")
                and not os.path.isabs(target)
                and ".." not in Path(target).parts,
                "框架链接异常。",
            )
            records[name] = ["link", mode, target]
        elif stat.S_ISDIR(st.st_mode):
            require(mode == (0o755 if host else 0o700), "目录权限异常。")
            records[name] = ["dir", mode]
            pending.extend(path.iterdir())
        else:
            require(
                stat.S_ISREG(st.st_mode)
                and st.st_nlink == 1
                and mode in ((0o644, 0o755) if host else (0o600, 0o700))
                and st.st_size <= 320 * 1024 * 1024,
                "文件类型、权限或大小异常。",
            )
            with path.open("rb") as stream:
                if mode & 0o111:
                    require(stream.read(8) == bytes.fromhex("cffaedfe0c000001"), "非 arm64 原件。")
                    stream.seek(0)
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            records[name] = ["file", mode, digest]
    return records


def native(entries):
    binaries = sorted(v[2] for v in entries.values() if v[0] == "file" and v[1] & 0o111)
    require(len(binaries) == 14, "原生组件数量异常。")
    return binaries


def host():
    require(DIST.resolve(strict=True) == DIST, "宿主路径异常。")
    require(metadata(DIST).st_mode == stat.S_IFDIR | 0o755, "宿主目录模式变化。")
    for name in (*NOTICES, "version"):
        require(metadata(DIST / name).st_mode == stat.S_IFREG | 0o644, "宿主声明模式变化。")
    entries = records(APP, host=True)
    native(entries)
    require(stage.host() == HOST_PIN, "宿主来源变化。")
    npm = DIST.parent
    declarations = {
        "package.json": "1699ad458e65a2e1354a234f49e83ce09c1ea328bf8a8002f36d79d00976acb7",
        "checksums.json": "065d5be75e95cd6ebb47fbc1aad96e5c449d5f0c7b56a51e39f22388617be532",
    }
    for name, digest in declarations.items():
        metadata(npm / name)
        require(sha(plain(npm / name)) == digest, "依赖声明不符。")
    checks = json.loads(plain(npm / "checksums.json"))
    require(
        checks["electron-v45.8.2-darwin-arm64.zip"] == ZIP_DECLARED
        and plain(npm / "LICENSE") == plain(DIST / "LICENSE"),
        "来源声明或许可不符。",
    )
    return entries


def workspace(parent):
    stage.physical(parent)
    metadata(parent)
    require(
        not any(
            s.lower().endswith((".app", ".asar")) or s.lower() == "applications"
            for s in parent.parts
        ),
        "请在应用及安装目录外操作。",
    )


def layout(root):
    workspace(root.parent)
    require(
        root.suffix == ".app" and root.stem.strip() and ".." not in root.parts,
        "请使用私有物理路径及 .app 后缀。",
    )


def verify(root):
    layout(root)
    stage.physical(root)
    entries = records(root)
    native(entries)
    require(sha(lab.blob(entries)) == TREE_PIN, "内容、资源、链接或权限变化。")
    return TREE_PIN


def signing(app):
    def inspect(*args):
        return subprocess.run(
            ["/usr/bin/codesign", *args, app],
            capture_output=True,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
            timeout=20,
        )

    strict = inspect("--verify", "--deep", "--strict")
    info = inspect("-dvvv")
    identity = "unknown"
    if info.returncode == 0:
        lines = info.stderr.splitlines()
        if b"Signature=adhoc" in lines:
            identity = "adhoc"
        elif any(line.startswith(b"Authority=Developer ID Application:") for line in lines):
            identity = "developer-id-label"
    return dict(strictExit=strict.returncode, detailExit=info.returncode, identity=identity)


def gate(root):
    blocked = [
        "upstream-provenance-pending",
        "redistribution-review-pending",
        "no-reviewed-hardened-build",
        "unresolved-helper-sandbox-warning",
        "no-verified-developer-id-release",
        "no-notarization-evidence",
        "no-approved-service",
        "no-second-mac-acceptance",
    ]
    report = dict(deliverable=False, scope="private-local-only", blocked=blocked)
    for name, path, check, digest in (
        ("host", APP, host, HOST_PIN),
        ("bundle", root, lambda: verify(root), TREE_PIN),
    ):
        try:
            check()
            report[name] = dict(digest=digest)
            result = signing(path)
            report[name].update(result)
            if result["strictExit"] != 0:
                blocked.append(name + "-strict-signature-failed")
            if result["identity"] != "developer-id-label":
                blocked.append(name + "-no-developer-id")
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            blocked.append("unverified-" + name)
    return report
