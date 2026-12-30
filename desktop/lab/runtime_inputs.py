"""Local, versioned build inputs. This module never ships in the lab directory."""

import ast
import base64
import hashlib
import importlib.metadata as metadata
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

LAB = Path(__file__).resolve().parent
PROJECT = LAB.parents[1]
HOME = Path("/Users/REVIEW_USER")
VENV = HOME / "Desktop/studytracker/.venv"
MODULES = HOME / ".codex/worktrees/sage-claude-review-20261222/studytracker/desktop/node_modules"
PYTHON = HOME / ".local/share/uv/python/cpython-3.12.13-macos-aarch64-none"
SITE = Path("lib/python3.12/site-packages")
NATIVE = HOME / ".cache/codex-runtimes/codex-primary-runtime/dependencies/python" / SITE
COMMAND = "Sage Path.command"
CLIENT = "exam-journal exam index offline policy preload secure session window".split()
LAB_FILES = "launch guard prepare transport probe speech".split()

# Distribution name, import package (when different), version. No resolving,
# running setup hooks, installed scripts, optional accelerators or .pth files.
PURE = {
    "blinker": "1.9.0",
    "certifi": "2025.11.12",
    "charset_normalizer": "3.4.4",
    "click": "8.1.8",
    "et_xmlfile": "2.0.0",
    "flask": "3.1.2",
    "flask_login": "0.6.3",
    "flask_sqlalchemy": "3.1.1",
    "idna": "3.11",
    "itsdangerous": "2.2.0",
    "jinja2": "3.1.6",
    "markupsafe": "3.0.3",
    "openpyxl": "3.1.5",
    "pyjwt": "2.10.1",
    "pypinyin": "0.55.0",
    "requests": "2.32.5",
    "sqlalchemy": "2.0.44",
    "typing_extensions": "4.15.0",
    "urllib3": "2.5.0",
    "websocket_client": "1.9.0",
    "werkzeug": "3.1.3",
}
ARM = {"cryptography": "50.0.2", "cffi": "2.1.1", "pycparser": "3.12"}
IMPORTS = {
    "pyjwt": "jwt",
    "websocket_client": "websocket",
    "typing_extensions": "typing_extensions.py",
}
# The two signed local Mach-O files differ from the wheel RECORD. Pin the
# actual, unchanged arm64 inputs separately. This is NOT distribution clearance.
BINARIES = {
    "cryptography/hazmat/bindings/_rust.abi3.so": "0651b329e51dff5de89d55ad4a42896af981c5e36794025fd5bf69fb9fa377cb",
    "_cffi_backend.cpython-312-darwin.so": "81a96c0a6098ee7e53f3c5e78da771d39904dd6a5364af3a6a3dd9e1434cbeeb",
}
DATA = {
    "certifi/cacert.pem",
    "pypinyin/phrases_dict.json",
    "pypinyin/pinyin_dict.json",
    *BINARIES,
}
EXCLUDE = {
    "__pycache__",
    "test",
    "tests",
    "testing",
    "site-packages",
    "idlelib",
    "lib-dynload",
    "lib2to3",
    "ensurepip",
    "venv",
    "tkinter",
    "turtledemo",
    "turtle.py",
    "pydoc_data",
    "_sysconfigdata__darwin_darwin.py",
    "sitecustomize.py",
    "usercustomize.py",
}
PRIVATE = re.compile(
    rb"/Users/[^/\s]+/|-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:sk-|AKID)[a-zA-Z0-9]{16,}|wx[0-9a-f]{16}\b"
    rb"|(?im:^\s*[a-z0-9_]*(?:api_key|app_?id|secret|password|passcode|access_token|secret_key)"
    rb"\s*[:=]\s*[\"'][a-z0-9_.+-]{6,}[\"'])"
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plain(path):
    require(
        path.resolve(strict=True) == path and path.is_file(),
        "输入缺失或经过链接，请核对本机构建目录。",
    )
    return path.read_bytes()


def checked(path, digest=None):
    raw = plain(path)
    if digest:
        require(hashlib.sha256(raw).hexdigest() == digest, f"输入摘要不符，请核对 {path.name}。")
    require(not PRIVATE.search(raw), f"输入可能含私有配置，已停止导出 {path.name}。")
    return raw


def put(dest, raw, executable=False):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as stream:
        stream.write(raw)
    if executable:
        dest.chmod(0o700)


def arm64(path):
    # Mach-O 64-bit little-endian, CPU_TYPE_ARM64. No binary patching.
    with path.open("rb") as stream:
        require(
            stream.read(8) == bytes.fromhex("cffaedfe0c000001"),
            f"架构不符，请检查 {path.name} 的 arm64 原件。",
        )


def packages(output, site, versions):
    for name, version in versions.items():
        info = site / f"{name}-{version}.dist-info"
        plain(info / "METADATA")
        plain(info / "RECORD")
        dist = metadata.Distribution.at(info)
        require(
            dist.version == version and dist.name.lower().replace("-", "_") == name,
            f"请检查本机依赖 {name} {version}。",
        )
        base = IMPORTS.get(name, name)
        for rel in dist.files:
            if (
                ".." in rel.parts
                or rel.is_absolute()
                or any(p in ("tests", "testing", "__pycache__") for p in rel.parts)
            ):
                continue
            top = rel.parts[0]
            is_license = rel.name.lower().startswith(
                ("license", "copying", "notice", "icon_license")
            )
            if top.lower() == info.name.lower():
                if not is_license and rel.name != "METADATA":
                    continue
            elif str(rel) not in DATA and not (top == base and (rel.suffix == ".py" or is_license)):
                continue
            raw = plain(site / rel)
            digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode()
            if rel.suffix == ".so":
                require(
                    name in ARM and hashlib.sha256(raw).hexdigest() == BINARIES[str(rel)],
                    "原生依赖摘要或来源错误。",
                )
                arm64(site / rel)
            else:
                require(
                    rel.hash and rel.hash.mode == "sha256" and rel.hash.value == digest,
                    f"本机依赖 {name} 文件与安装记录不符。",
                )
            put(output / rel, raw)


def check_local_binaries():
    # Never strip quarantine metadata or use a build as a workaround for an
    # OS trust decision. Only the designated already-local inputs are valid.
    sources = [
        MODULES / "electron/dist",
        PYTHON / "bin/python3.12",
        *(NATIVE / name for name in BINARIES),
    ]
    result = subprocess.run(
        ["/usr/bin/xattr", "-r", *sources],
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        check=True,
        timeout=15,
    )
    require(
        b"com.apple.quarantine" not in result.stdout,
        "构建输入带有系统隔离标记，请停止并联系维护者。",
    )


def python_files(root):
    output = root / "python"
    binary = PYTHON / "bin/python3.12"
    arm64(binary)
    put(
        output / "bin/python3.12",
        checked(binary, "71720f1fc66989ebd691e81c96111b47ae6ff3f1a478666084d1cacbf0fccbf2"),
        True,
    )
    std = SITE.parent
    for directory, folders, files in os.walk(PYTHON / std):
        folders[:] = [f for f in folders if f not in EXCLUDE and not f.startswith(".")]
        for name in files:
            if (name.endswith(".py") and name not in EXCLUDE) or name == "LICENSE.txt":
                src = Path(directory) / name
                put(output / src.relative_to(PYTHON), plain(src))
    # SQLAlchemy queries sysconfig. Keep just ABI facts, not uv's user paths,
    # original installation prefixes or build flags. Never evaluate that module.
    filename = std / "_sysconfigdata__darwin_darwin.py"
    original = ast.literal_eval(ast.parse(plain(PYTHON / filename)).body[0].value)
    names = "SOABI EXT_SUFFIX MULTIARCH MACOSX_DEPLOYMENT_TARGET VERSION LDVERSION ABIFLAGS SIZEOF_VOID_P Py_ENABLE_SHARED PYTHONFRAMEWORK HOST_GNU_TYPE Py_GIL_DISABLED"
    facts = {k: original[k] for k in names.split() if k in original}
    require("/" not in repr(facts), "Python ABI 配置异常。")
    facts["TZPATH"] = "/usr/share/zoneinfo"
    put(output / filename, f"build_time_vars = {facts!r}\n".encode())
    # The portable executable has sqlite, ssl, ctypes, codecs, etc. built in.
    (output / std / "lib-dynload").mkdir()
    packages(output / SITE, VENV / "lib/python3.13/site-packages", PURE)
    packages(output / SITE, NATIVE, ARM)


def desktop(root, temp):
    desktop = PROJECT / "desktop"
    require(
        plain(desktop / "package-lock.json") == plain(MODULES.parent / "package-lock.json"),
        "桌面依赖锁文件不匹配。",
    )
    package = json.loads(plain(desktop / "package.json"))
    require(package["private"] and package["main"] == "dist/main/index.js", "请检查客户端入口。")
    for name, version in {
        "typescript": "7.1.2",
        "electron": "45.8.2",
        "@types/node": "24.19.5",
        "@typescript/typescript-darwin-arm64": "7.1.2",
    }.items():
        declared = package["devDependencies"].get(name, package["devDependencies"]["typescript"])
        require(
            version == declared == json.loads(plain(MODULES / name / "package.json"))["version"],
            f"请核对本机桌面依赖 {name} 的版本。",
        )
    tsc = MODULES / "@typescript/typescript-darwin-arm64/lib/tsc"
    checked(tsc, "e3da09cd5f0df936cc6d15af4ec891be4cddcfe1787d4657afd576847cf45d29")
    arm64(tsc)
    require(os.access(tsc, os.X_OK), "请检查 TypeScript 编译器权限。")
    with tempfile.TemporaryDirectory(dir=temp) as d:
        app = Path(d)
        for name in ("tsconfig.json", "package.json", *(f"src/main/{n}.ts" for n in CLIENT)):
            put(app / name, checked(desktop / name))
        (app / "node_modules").symlink_to(MODULES)
        subprocess.run(
            [tsc, "-p", app / "tsconfig.json", "--typeRoots", MODULES / "@types"],
            cwd=app,
            env={"HOME": d, "TMPDIR": d, "PATH": "/usr/bin:/bin"},
            check=True,
            timeout=60,
            capture_output=True,
        )
        for name in CLIENT:
            path = f"dist/main/{name}.js"
            put(root / "desktop" / path, checked(app / path))
    slim = {k: package[k] for k in ("name", "version", "productName", "private", "main")}
    put(root / "desktop/package.json", json.dumps(slim, sort_keys=True).encode())
    return slim["version"]


def service(root):
    review = "docs/reviews/student-practice-w6-20261218"
    tools = {
        "docs/reviews/student-practice-pwa1-20261219/pwa1_child.py": "edc521a128b393a323b0ce3f4aeb4c750f26d8363a527b4adbe1a09d16f37f46",
        f"{review}/d0/isolated_env.py": "d103a086545b4acf13ff61d1bd8fa92495d843effd8f25dc3494ce52f2e5a6ba",
        f"{review}/d0/checkout_guard.py": "70e05c649adae52c5a4f5662261e1d244c62bc719ea60ba442032b117caf4732",
        f"{review}/d1-12/acceptance/scenarios.py": "f853a7911b084174e9b04bc2db841815f1ad88609b5d8f7c17e98fc9c4590a50",
        "tests/desktop_reading_fixture.py": "8b011069da13c31ca668c0cc40a4cd886837a05d8cd08ba755d65417bf86dc8c",
        "tests/desktop_listening_fixture.py": "471eaf3880747bb63035811ce0ee5c3026ab7a090693a8897f656b3c2efebadc",
    }
    for name, digest in tools.items():
        put(root / name, checked(PROJECT / name, digest))
    allowlist = checked(
        LAB / "export.sha256", "09d9c1373227fbcabb585f3b1810e657d0baace48ffffe77bafe1be94006817e"
    )
    for row in allowlist.decode().splitlines():
        digest, name = row.split("  ")
        rel = Path(name)
        require(
            not rel.is_absolute()
            and ".." not in rel.parts
            and name not in ("config.py", "api/tts.py", "api/azure_tts.py")
            and re.fullmatch("[a-f0-9]{64}", digest),
            "导出清单包含非法条目。",
        )
        put(root / "export" / rel, checked(PROJECT / rel, digest))
    for name in LAB_FILES:
        put(root / f"desktop/lab/{name}.py", checked(LAB / f"{name}.py"))
    put(root / "README.md", checked(LAB / "USAGE.md"))
    put(root / COMMAND, checked(LAB / COMMAND), True)


def electron(root):
    dist = MODULES / "electron/dist"
    require(plain(dist / "version").strip() == b"45.8.2", "请核对 Electron 原件的版本。")
    for directory, folders, files in os.walk(dist, followlinks=False):
        for name in folders + files:
            path = Path(directory) / name
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                link = Path(os.readlink(path))
                require(
                    not link.is_absolute()
                    and ".." not in link.parts
                    and path.resolve(strict=True).is_relative_to(dist / "Electron.app"),
                    "Electron 原件含越界链接。",
                )
            else:
                require(stat.S_ISREG(mode) or stat.S_ISDIR(mode), "Electron 原件含异常文件。")
    arm64(dist / "Electron.app/Contents/MacOS/Electron")
    shutil.copytree(dist, root / "electron", symlinks=True, copy_function=shutil.copy)
