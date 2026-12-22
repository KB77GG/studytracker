"""Re-pin edited desktop files after reviewing the changes and compiling."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab import HERE, ORIGINAL, REFERENCE, ROOT, manifest, prev  # noqa: E402

assert __debug__ and sys.flags.isolated and Path.cwd() == ROOT and sys.argv[1:] == ["--write"]
assert manifest.git("branch", "--show-current").strip() == "codex/sage-d111-desk-20261221"
names = manifest.git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")
files = {n: manifest.sha(ROOT / n) for n in names if prev.SOURCES.fullmatch(n)}
files.update(REFERENCE["temporaryUiAssets"])
compiled = {p.name: manifest.sha(p) for p in (ROOT / "desktop/dist/main").glob("*.js")}


def sha(o):
    return prev.digest(json.dumps(o, sort_keys=True).encode())


changes = {}
paths = {r[3:] for r in manifest.git("status", "--porcelain=v1", "-z", "-uall").split("\0") if r}
for n in sorted(paths):
    if not n.startswith("docs/"):
        h = manifest.sha(ROOT / n)
        if h != ORIGINAL.get(n):
            changes[n] = h
data = dict(changes=changes, count=len(files), compiled=sha(compiled), export=sha(files))
print(*changes)
(HERE / "pins.json").write_text(json.dumps(data, indent=2) + "\n")
