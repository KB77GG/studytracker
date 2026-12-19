"""Independent functional probes. From the clean PWA-1 checkout, pass a NEW output
directory outside the repository. Uses its temporary seed and offline browser driver.
Never opens a production address or changes the checkout.
"""

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

here = Path(__file__).resolve().parent
root = Path.cwd().resolve()
tools = root / "docs/reviews/student-practice-pwa1-20261219"
sys.path.insert(0, str(tools))
import pwa1_browser as browser
import pwa1_compare as compare
import pwa1_probe as probe


def contract():
    p = probe.Probe(None, {"pwa1": {"tasks": {}}})
    checks = {
        "removed_empty_list": bool(compare.differences({"tasks": []}, {}, "today")),
        "wrong_container": bool(compare.differences({"tasks": []}, {"tasks": {}}, "today")),
        "missing_nonempty_list": bool(compare.differences({"tasks": [1]}, {}, "today")),
        "fragment": p.canon("/practice/app/#install") != p.canon("/practice/app/"),
        "absolute_origin": p.canon("https://example.invalid/practice") != p.canon("/practice"),
    }
    for key, detected in checks.items():
        print("DETECTED" if detected else "MISSED", key, flush=True)
    return all(checks.values())


if __name__ == "__main__":
    if sys.argv[1:] == ["contract"]:
        sys.exit(0 if contract() else 1)
    out = Path(sys.argv[1]).resolve()
    if out.is_relative_to(root) or out.exists():
        raise SystemExit("Expected a new output directory outside the checkout")
    source = browser.DRIVER.read_text()
    anchor = "async function main() {"
    assert source.count(anchor) == 1
    additions = (here / "flows.cjs").read_text()
    with tempfile.TemporaryDirectory(prefix="additional-pwa1-") as d:
        browser.DRIVER = Path(d) / "review.cjs"
        browser.DRIVER.write_text(source.replace(anchor, additions + "\n" + anchor))
        args = SimpleNamespace(out=out, engine="chromium", only="CX")
        result = browser.standalone(args)
        rows = (out / "browser-chromium.progress.jsonl").read_text().splitlines()
        if len(rows) != additions.count("test('CX"):
            raise SystemExit("Review cases were missing")
        if result:
            sys.exit(result)
        events = {row["id"]: row for row in map(json.loads, rows)}
        if set(events) != {"CX1", "CX2", "CX3", "CX4"}:
            raise SystemExit("Unexpected case set")
        observation = events["CX4"]["observed"]["after_30s"]
        print("CX4 after 30 seconds:", observation)
        if not (observation["retry"] or observation["visible"]):
            raise SystemExit("REVIEW: no tasks and no retry before the injected network timeout")
