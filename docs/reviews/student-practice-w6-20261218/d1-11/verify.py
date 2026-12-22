"""Verify saved UI evidence against current product and isolation checks. No service starts."""

import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lab import PATCHES, ROOT, sources  # noqa: E402

assert __debug__ and sys.flags.isolated and sys.dont_write_bytecode and Path.cwd() == ROOT
sources()
pictures = set()
sessions = checks = reduced = children = 0
for name in ("desk", "reading", "listening", "words", "words-correct"):
    base = name.split("-")[0]
    steps = []
    for suffix in ("", "-reduced") if base == name else ("",):
        report = json.loads((HERE / f"evidence-{name}{suffix}.json").read_bytes())
        assert report["mode"] == base and report["removed"]
        assert report["variant"] == (
            "reduced" if suffix else "normal" if base == name else "correct"
        )
        assert (
            report["worktreeDigest"] == PATCHES["export"]
            and report["desktopPatch"] == PATCHES["changes"]
        )
        cleanup = report["cleanup"]["lab"]
        assert cleanup["ok"] and cleanup["temp_root_removed"] and cleanup["ports_closed"]
        assert not any(
            cleanup[key]
            for key in (
                "leftover_processes",
                "repo_state_changed",
                "non_loopback_attempts",
                "wechat_mock_calls",
                "wechat_token_requests",
                "children_with_missing_report",
            )
        )
        children += cleanup["children"]
        client = report["client"]
        assert client["windows"] == 1 and not client["errors"] and not client["focus"]
        assert client["manualRequests"] == int(base in ("reading", "listening"))
        if base == "words":
            assert client["writes"]["answers"] == client["writes"]["settle"] == 1
            assert client["writes"].get("corrections", 0) == (0 if name.endswith("correct") else 2)
        if base in ("reading", "listening"):
            assert (
                "return-focus" in client["interactions"]
                and "reopen-clean" in client["interactions"]
            )
        sessions += 1
        states = []
        for ui in client["checks"]:
            assert not ui["collision"] and not ui["overflow"] and not ui["scrollX"]
            assert (ui["width"], ui["height"]) in ((1024, 668), (1280, 808))
            key = ui["step"], ui["width"]
            states.append(key)
            checks += 1
            if suffix:
                assert ui["reduce"] and not ui["motion"]
                reduced += 1
                continue
            image = HERE / "screens" / base / f"{key[0]}-{key[1]}.png"
            assert image not in pictures and image.resolve() == image
            png = image.read_bytes()
            assert png.startswith(b"\x89PNG\r\n\x1a\n")
            width, height = struct.unpack(">II", png[16:24])
            assert (
                width in (ui["width"], 2 * ui["width"])
                and height * ui["width"] == ui["height"] * width
            )
            pictures.add(image)
        if suffix:
            assert states == steps
        else:
            steps = states
assert pictures == set((HERE / "screens").rglob("*.png"))
assert (sessions, children, checks, reduced, len(pictures)) == (9, 23, 102, 48, 54)
print("D111_EVIDENCE_OK", sessions, children, checks, reduced, len(pictures))
