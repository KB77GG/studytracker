"""Build a local, moveable, unpackaged Mac lab. No installs or network access."""

import ctypes
import hashlib
import json
import os
import platform
import signal
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import runtime_inputs as inputs
from runtime_inputs import COMMAND, PROJECT, plain, require

# Fixed hashes of the source runtimes, including paths, links and executable bits.
RUNTIMES = {
    "electron": "6032833e6214a82d63f5fba54bb267bceba9496309168bd8cd3d3fc1a6f2f781",
    "python": "ed551f88f13d29cedf4079908cbb0599e9606f4a3ef07b9acac76ac2194dc428",
}


def blob(obj):
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False).encode() + b"\n"


def inventory(root):
    entries = {}
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        st = path.lstat()
        if stat.S_ISLNK(st.st_mode):
            target = Path(os.readlink(path))
            require(
                name.startswith("electron/Electron.app/")
                and not target.is_absolute()
                and ".." not in target.parts
                and path.resolve(strict=True).is_relative_to(root / "electron/Electron.app"),
                "目录含越界或无效链接。",
            )
            entries[name] = dict(type="link", target=str(target))
        elif stat.S_ISDIR(st.st_mode):
            entries[name] = dict(type="dir")
        else:
            require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "发现非常规文件或硬链接。")
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            entries[name] = dict(type="file", sha256=digest, execute=bool(st.st_mode & 0o111))
    return entries


def runtime_hash(entries, name):
    return hashlib.sha256(
        blob({k: v for k, v in entries.items() if k.startswith(name + "/")})
    ).hexdigest()


def seal(root, version):
    entries = inventory(root)
    for name, digest in RUNTIMES.items():
        require(
            runtime_hash(entries, name) == digest,
            f"{name} 清单与本机核准输入不符，请检查版本、权限、依赖和链接。",
        )
    manifest = blob(
        dict(
            schema=1,
            architecture="macOS-arm64",
            python="3.12.13",
            electron="45.8.2",
            typescriptBuildOnly="7.1.2",
            desktop=version,
            packages=inputs.PURE | inputs.ARM,
            commandHashRule="normalize the pin line to pin=BUILD_REQUIRED before hashing",
            licenses=[
                p
                for p in sorted(entries)
                if entries[p]["type"] == "file"
                and ("license" in p.lower() or p.endswith("-OFL.txt"))
            ],
            entries=entries,
        )
    )
    inputs.put(root / "manifest.json", manifest)
    template = plain(root / COMMAND)
    marker = b"\npin=BUILD_REQUIRED\n"
    require(template.count(marker) == 1, "请检查启动入口的清单标记。")
    pin = hashlib.sha256(manifest).hexdigest()
    (root / COMMAND).write_bytes(template.replace(marker, f"\npin={pin}\n".encode()))
    return pin


def smoke(root, temp):
    # Verify the interpreter, private import roots and all required modules.
    # No service/app import, no launch of Electron, no network.
    script = """
import sys, os
sys.path.insert(0, os.path.abspath("desktop/lab"))
import prepare
prepare.preflight()
import guard, flask_login, flask_sqlalchemy, openpyxl, pypinyin, requests, websocket, jwt
import cryptography.x509, cffi, _cffi_backend, pycparser, sqlite3, ssl
from zoneinfo import ZoneInfo
ZoneInfo("Asia/Shanghai")
assert "app" not in sys.modules and "config" not in sys.modules
"""
    env = {"PATH": "/usr/bin:/bin", "HOME": str(temp), "TMPDIR": str(temp), "LC_ALL": "en_US.UTF-8"}
    subprocess.run(
        [root / "python/bin/python3.12", "-IB", "-c", script],
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        timeout=30,
    )
    # Deliberately unsupported option exercises the full disk check without
    # opening a terminal, a listener, or an Electron process.
    result = subprocess.run(
        [root / COMMAND, "--validate-build"], cwd=temp, env=env, capture_output=True, timeout=30
    )
    require(
        result.returncode == 2 and b"--hidden" in result.stdout and not result.stderr,
        "独立入口自检失败，请检查系统校验工具及文件完整性。",
    )


def rename_new(source, dest):
    # macOS renamex_np(RENAME_EXCL) is atomic even if another builder or the
    # operator creates an empty directory between the pre-check and publication.
    fn = ctypes.CDLL(None, use_errno=True).renamex_np
    fn.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
    fn.restype = ctypes.c_int
    if fn(os.fsencode(source), os.fsencode(dest), 4) != 0:
        raise OSError(ctypes.get_errno(), "无法独占创建目标目录")


def destination(raw):
    path = Path(raw)
    require(
        path.is_absolute()
        and ".." not in path.parts
        and path.parent.is_dir()
        and path.parent.resolve(strict=True) == path.parent
        and not os.path.lexists(path),
        "请指定不存在的绝对路径，父目录须已存在且不得经过符号链接。",
    )
    require(
        not any(
            path.is_relative_to(p)
            for p in (
                PROJECT,
                inputs.MODULES.parents[1],
                inputs.VENV.parent,
                inputs.NATIVE,
                inputs.PYTHON,
            )
        ),
        "请在项目和构建依赖目录之外选择新目录。",
    )
    return path


def build(raw):
    require(
        __debug__
        and sys.flags.isolated
        and sys.dont_write_bytecode
        and sys.platform == "darwin"
        and platform.machine() == "arm64"
        and Path(sys.prefix) == inputs.VENV
        and PROJECT == Path.cwd()
        and not any(os.path.lexists(PROJECT / p) for p in (".env", "instance", "app.db")),
        "请在独立工作树根使用指定的 Apple 芯片构建环境及 -IB。",
    )
    dest = destination(raw)
    inputs.check_local_binaries()
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".sage-build-") as d:
        temp = Path(d)
        root = temp / "candidate"
        root.mkdir(mode=0o700)
        inputs.service(root)
        version = inputs.desktop(root, temp)
        inputs.python_files(root)
        inputs.electron(root)
        digest = seal(root, version)
        smoke(root, temp)
        rename_new(root, dest)
        return digest


def interrupt(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    os.umask(0o077)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupt)
    try:
        require(len(sys.argv) == 2, "用法为 build_runtime.py 新目录绝对路径。")
        digest = build(sys.argv[1])
    except ValueError as error:
        sys.exit(f"构建失败。{error}")
    except KeyboardInterrupt:
        sys.exit("构建已中断。")
    except subprocess.SubprocessError:
        sys.exit("构建失败。请检查本机 TypeScript 编译、Python 依赖与系统工具。")
    except Exception:
        sys.exit("构建失败。请核对输入路径、目录权限、依赖版本和磁盘空间，勿覆盖已有目录。")
    print(f"本机内测目录已生成。清单 SHA-256 {digest}")
