"""Check the frozen local inputs before executing any application code."""

import hashlib
import json
import os
import platform
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
LOCAL = Path("/Users/REVIEW_USER/.local/share/studytracker")
Q = LOCAL / "sage-playback-20261228"
DIST = Path(
    "/Users/REVIEW_USER/.codex/worktrees/sage-claude-review-20261222/studytracker/desktop/node_modules/electron/dist"
)
ZIP = LOCAL / "sage-trust-20261227/official-20261227/electron-v45.8.2-darwin-arm64.zip"
EXE = "Contents/MacOS/Electron"
INVENTORY = "6ffac1f8eb6ef5c40a57d7a374c545f31b6929751e4ba542238c9c1956ee2a5c"
SCRIPTS = {
    "listening_clip_player.js": "0c8d199b6e6b93f3dd304689a17cda57fd968b8482be12bb64902f9ded5b1cbe",
    "simulation_audio.js": "fa560bb31c04da7cc2f6c192147d2c464d126adb5d57f33ae34e003af926d100",
}


def require(test, message):
    if not test:
        raise ValueError(message)


def regular(path):
    require(path == path.resolve() and path.is_file(), "regular input required")
    return path


def digest(path):
    with regular(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checked(path, expected):
    data = regular(path).read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, "input digest")
    return data


def baseline():
    require(sys.platform == "darwin" and platform.machine() == "arm64", "host architecture")
    inv = json.loads(checked(PROJECT / "desktop/sourcing/inventory.json", INVENTORY))
    materials = "desktop/compliance/materials.json"
    observed = json.loads(checked(PROJECT / materials, inv["evidenceSha256"][materials]))[
        "observed"
    ]
    ref = inv["priorStatic"]
    require(ref["host"] == observed["host"] and ref["ffmpeg"] == observed["ffmpeg"], "records")
    require(observed["application"]["architecture"] == "arm64", "architecture")
    require(ref["ffmpeg"]["sha256"] == ref["nativeSha256"]["libffmpeg.dylib"], "library record")
    return ref


def match_tree(directory, archive):
    paths = {p.relative_to(directory).as_posix(): p for p in directory.rglob("*")}
    require(len(paths) == len(archive.infolist()) == 584, "tree size")
    for item in archive.infolist():
        path = paths.pop(item.filename.rstrip("/"))
        mode = path.lstat().st_mode
        require(mode == item.external_attr >> 16, "tree mode")
        if stat.S_ISLNK(mode):
            require(os.fsencode(os.readlink(path)) == archive.read(item), "tree link")
        elif stat.S_ISREG(mode):
            with archive.open(item) as src:
                require(hashlib.file_digest(src, "sha256").hexdigest() == digest(path), "tree file")
        else:
            require(stat.S_ISDIR(mode), "tree type")


def stage(root, env, chromium):
    ref = baseline()
    host = ref["host"]
    require(DIST.resolve() == DIST and digest(ZIP) == host["zipSha256"], "frozen sources")
    # ditto preserves the original bundle, including extended attributes.
    copy = DIST if chromium else root / "dist"
    with zipfile.ZipFile(ZIP) as archive:
        match_tree(DIST, archive)
        if not chromium:
            subprocess.run(
                ["/usr/bin/ditto", DIST, copy],
                env=env,
                cwd=root,
                check=True,
                timeout=25,
                capture_output=True,
            )
            match_tree(copy, archive)
    app = copy / "Electron.app"
    natives = {
        "Sage Path": EXE,
        "Electron Framework": ref["linkage"]["framework"],
        "libffmpeg.dylib": ref["ffmpeg"]["path"],
    }
    hashes = {}
    for key, path in natives.items():
        obj = app / path
        hashes[obj.name] = digest(obj)
        require(hashes[obj.name] == ref["nativeSha256"][key], "native digest")
        with obj.open("rb") as source:
            require(source.read(8) == bytes.fromhex("cffaedfe0c000001"), "Mach-O arm64")
    page = root / "page"
    page.mkdir()
    for name, sha in SCRIPTS.items():
        (page / name).write_bytes(checked(PROJECT / "static/js" / name, sha))
    for name in ("index.html", "probe.js"):
        (page / name).write_bytes(regular(HERE / name).read_bytes())
    driver = "chromium.cjs" if chromium else "main.cjs"
    (root / driver).write_bytes(regular(HERE / driver).read_bytes())
    return {
        "electronStaticOnly": chromium,
        "host": host,
        "nativeSha256": hashes,
        "scriptSha256": SCRIPTS,
    }


CHROME = Path(
    "/Users/REVIEW_USER/Library/Caches/ms-playwright/chromium_headless_shell-1228/chrome-headless-shell-mac-arm64/chrome-headless-shell"
)
CHROME_SHA = "11e393326c7d20a7c56641a7c65def33ea9c280da3b0b74cf8563b07989a0ee3"
NODE_PATH = (
    "/Users/REVIEW_USER/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
)


def browser_env(env):
    require(
        os.environ.get("GALLERY_CHROMIUM") == str(CHROME)
        and os.environ.get("NODE_PATH") == NODE_PATH,
        "browser inputs",
    )
    require(digest(CHROME) == CHROME_SHA, "browser executable")
    # Route Playwright's child stderr to our private pipe for immediate denial handling.
    env.update(GALLERY_CHROMIUM=str(CHROME), NODE_PATH=NODE_PATH, DEBUG="pw:browser")
    return CHROME_SHA
