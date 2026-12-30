"""Read only physically located D5.11 inputs. No candidate-supplied loaders."""

import hashlib
import json
import os
import stat
import sys
from contextlib import contextmanager
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(DESKTOP / "bundle"), str(DESKTOP / "delivery")]

import archive
import audit
import stage
from stage import APP as APP
from stage import DIST, lab, require, sha

# Reviewed outside both the submitted bundle and the installed npm package.
DIST_PIN = "f3edc06fd980f0725eeab3e7af46a7e1c71d1e29110937aded7e49bafde26751"
LOCK = "db45ed9a27113b48f2472de80c4ce62345e705293c681a41c1d79f524ee006f4"
ZIP_NAME = "electron-v45.8.2-darwin-arm64.zip"
ZIP_PIN = "4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e"
MAX_BYTES = 320 * 1024 * 1024
HEADER = "c4f38a56ab66a4b589e049c2226f5b0bd7de6c27e0aff624cd96591eb275e1b7"
APP_ID = "local.studytracker.sagepath.preflight.d511"


def physical(path):
    require(path.is_absolute() and path.anchor == "/" and ".." not in path.parts, "absolute")
    for item in (*reversed(path.parents), path):
        require(not stat.S_ISLNK(item.lstat().st_mode), "alias")


def stamp(st):
    return st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_ctime_ns, st.st_mtime_ns


@contextmanager
def regular(path, before, limit):
    require(
        stat.S_ISREG(before.st_mode)
        and before.st_nlink == 1
        and before.st_uid == os.getuid()
        and before.st_size <= limit,
        "regular",
    )
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        require(stamp(os.fstat(fd)) == stamp(before), "replaced")
        yield stream
        require(stamp(os.fstat(fd)) == stamp(before) == stamp(path.lstat()), "changed")


def read(path, pin, limit=8 << 20, modes=(0o600, 0o644)):
    st = audit.metadata(path)
    require(stat.S_IMODE(st.st_mode) in modes, "mode")
    with regular(path, st, limit) as stream:
        raw = stream.read(limit + 1)
    require(len(raw) == st.st_size and sha(raw) == pin, "digest")
    return raw


def snapshot(root, host=False):
    """D5.11 record format with bounded reads, raw link targets and empty directories."""
    physical(root)
    require(stat.S_ISDIR(root.lstat().st_mode), "root")
    if not host:
        audit.layout(root)
    directory, data = (0o755, 0o644) if host else (0o700, 0o600)
    records, sizes, pending = {}, {}, [root]
    budget = MAX_BYTES
    while pending:
        path = pending.pop()
        name = path.relative_to(root).as_posix()
        st = audit.metadata(path)
        mode = stat.S_IMODE(st.st_mode)
        if stat.S_ISDIR(st.st_mode):
            require(mode == directory, "directory")
            if path != root or not host:
                records[name] = ["dir", mode]
            with os.scandir(path) as items:
                for item in items:
                    require(len(records) + len(pending) < 600, "count")
                    pending.append(path / item.name)
        elif stat.S_ISLNK(st.st_mode):
            target = os.readlink(path)
            require(
                st.st_nlink == 1
                and mode == directory
                and name.startswith(("Electron.app/" if host else "") + "Contents/Frameworks/")
                and not os.path.isabs(target)
                and ".." not in Path(target).parts,
                "link",
            )
            records[name] = ["link", mode, target]
        else:
            require(mode in (directory, data), "file-mode")
            with regular(path, st, budget) as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            records[name] = ["file", mode, digest]
            sizes[name] = st.st_size
            budget -= st.st_size
    pin = DIST_PIN if host else audit.TREE_PIN
    require(sha(lab.blob(records)) == pin, "tree")
    return records, sizes


def legacy_digest(records):
    entries = {}
    for name, (kind, mode, *value) in records.items():
        item = dict(type=kind)
        if kind == "file":
            item.update(sha256=value[0], execute=bool(mode & 0o111))
        elif kind == "link":
            item.update(target=value[0])
        entries["electron/" + name] = item
    digest = lab.runtime_hash(entries, "electron")
    require(digest == audit.HOST_PIN, "legacy")
    return digest


def declarations(records):
    npm = DIST.parent
    modules = npm.parent
    project = json.loads(
        read(
            DESKTOP / "package.json",
            "b9232fd9789106d222987e6fc7921c40434df1bd9cfedbd39c4c014eb495a173",
        )
    )
    lock = json.loads(read(DESKTOP / "package-lock.json", LOCK))
    read(modules.parent / "package-lock.json", LOCK, modes=(0o644,))
    installed = json.loads(
        read(
            modules / ".package-lock.json",
            "f22ad441a263619b0acb34507d24f8bbbd6c4f3060ee074079b6feb3a4d0e69d",
            modes=(0o644,),
        )
    )
    package = json.loads(
        read(
            npm / "package.json",
            "1699ad458e65a2e1354a234f49e83ce09c1ea328bf8a8002f36d79d00976acb7",
            modes=(0o644,),
        )
    )
    checks = json.loads(
        read(
            npm / "checksums.json",
            "065d5be75e95cd6ebb47fbc1aad96e5c449d5f0c7b56a51e39f22388617be532",
            modes=(0o644,),
        )
    )
    abi = read(
        npm / "abi_version",
        "9ae2bdd7beedc2e766c6b76585530e16925115707dc7a06ab5ee4aa2776b2c7b",
        modes=(0o644,),
    )
    version = read(DIST / "version", records["version"][2]).decode()
    dep = lock["packages"]["node_modules/electron"]
    require(
        dep == installed["packages"]["node_modules/electron"]
        and package["license"] == dep["license"] == "MIT"
        and version
        == dep["version"]
        == package["version"]
        == project["devDependencies"]["electron"]
        == "45.8.2"
        and checks[ZIP_NAME] == ZIP_PIN
        and abi == b"150",
        "declarations",
    )
    return dict(
        electron=version,
        abiDeclaration=abi.decode(),
        lockSha256=LOCK,
        npmIntegrityDeclaration=dep["integrity"],
        npmLicense=dep["license"],
        zipName=ZIP_NAME,
        zipSha256Declaration=checks[ZIP_NAME],
    )


def client(root):
    raw = read(root / archive.ARCHIVE_PATH, audit.ASAR_PIN)
    files = archive.unpack(raw)
    header = archive.pack(files)[1]
    package = json.loads(files["package.json"])
    manifest = json.loads(files["manifest.json"])
    require(
        header == HEADER
        and manifest["phase"] == "D5.11"
        and manifest["appVersion"] == package["version"] == "0.5.11"
        and manifest["electronHost"] == "45.8.2"
        and manifest["clientVersion"] == package["clientVersion"] == stage.VERSION
        and package["main"] == "main.cjs"
        and package["private"] is True,
        "package",
    )
    entry = files["main.cjs"]
    marker = archive.STAMP.replace(b"BUNDLE_REQUIRED", sha(files["manifest.json"]).encode())
    require(entry.count(marker) == 1, "entry")
    restored = files | {"main.cjs": entry.replace(marker, archive.STAMP)}
    require(
        manifest["files"] == {k: sha(v) for k, v in restored.items() if k != "manifest.json"},
        "manifest",
    )
    require(
        all(
            s in entry
            for s in (
                b"app.enableSandbox();",
                b"sandbox: true",
                b"contextIsolation: true",
                b"nodeIntegration: false",
                b"javascript: false",
                b"devTools: false",
                b"session.fromPartition('sage-preflight', { cache: false })",
                b"fs.mkdtempSync(join(tmpdir(), 'sage-path-d511-'))",
            )
        ),
        "static-controls",
    )
    return dict(
        sha256=sha(raw),
        headerSha256=header,
        entries=len(files),
        clientModules=len(stage.MODULE_FILES),
        phase=manifest["phase"],
        version=package["version"],
        protocol=package["clientVersion"],
        manifestVerified=True,
        staticControlsPresent=True,
        nativeIntegrityEnforced=False,
        asarOnly=False,
    ), {k: sha(v) for k, v in files.items()}


def correspondence(host, bundle):
    """Account for all runtime items, including data files, links and exclusions."""
    omitted = {"Contents/Resources/default_app.asar", "Contents/Resources/electron.icns", "version"}
    added = {
        "Contents/Resources/SagePath.icns",
        archive.ARCHIVE_PATH,
        "Contents/Resources/Licenses",
    }
    pending = set(bundle)
    counts = {"file": 0, "dir": 0, "link": 0}
    changed = []
    for name, (kind, mode, *details) in sorted(host.items()):
        source = name.removeprefix("Electron.app/")
        if source in omitted:
            continue
        if name == "Electron.app":
            dest = "."
        elif name in audit.NOTICES:
            dest = "Contents/Resources/Licenses/" + name
        elif source == "Contents/MacOS/Electron":
            dest = "Contents/MacOS/Sage Path"
        else:
            dest = source.replace("Electron Helper", "Sage Path Helper")
        pending.remove(dest)
        expected = [kind, mode & 0o700, *details]
        if bundle[dest] == expected:
            counts[kind] += 1
            continue
        require(
            kind == "file"
            and bundle[dest][:2] == expected[:2]
            and dest.endswith("Contents/Info.plist")
            and (
                dest == "Contents/Info.plist"
                or dest.startswith("Contents/Frameworks/Sage Path Helper")
            ),
            "correspondence",
        )
        changed.append(dest)
        if dest != "Contents/Info.plist":
            added.add(dest.removesuffix("Info.plist") + "Resources")
    require(pending == added and len(changed) == 5, "coverage")
    return dict(matched=counts, changedPlists=changed, added=sorted(added), omitted=sorted(omitted))
