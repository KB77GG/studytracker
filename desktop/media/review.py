"""D5.13 maintenance-only review of a single frozen Mac package. Never releases."""

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "trust")]
import trust

# D5.12-origin independently reviewed stdout, including its final newline.
# Recompute from this process's fresh result. No path or switch for loading reports.
REFERENCE = "b586155bb5dd8edae829c4d82b5b03a986fb9417de64d58a14ae7cae44a4d012"


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def inputs(args):
    if len(args) != 3 or args[1] != "--zip" or not all(type(arg) is str for arg in args):
        raise ValueError
    root, archive, _ = trust.arguments(args)
    for path, value, suffix in ((root, args[0], ".app"), (archive, args[2], ".zip")):
        if (
            str(path) != value
            or path.anchor != "/"
            or not value.isprintable()
            or path.suffix != suffix
            or len(value.encode()) >= 1024
        ):
            raise ValueError
    return root, archive


def inspect(args, report):
    root, archive = inputs(args)
    report["step"] = "environment"
    import materials as m

    try:
        m.stage.environment()
    except ValueError as exc:
        raise RuntimeError("environment") from exc
    report["step"] = "upstream"
    m.physical(archive)
    original = m.stamp(archive.lstat())
    report["step"] = "trust"
    code, data = trust.evaluate([*args, "--inventory"])
    if code == 1:
        if data["step"] in {
            "host",
            "bundle",
            "asar",
            "notices",
            "native",
            "signatures",
            "upstream",
            "recheck",
        }:
            report["step"] = "trust." + data["step"]
        status = data.get("upstream", {}).get("status")
        if status in {"invalid-input", "archive-mismatch", "digest-mismatch"}:
            report["upstream"] = dict(status=status)
        raise ValueError
    if code != 2 or hashlib.sha256(encode(data).encode()).hexdigest() != REFERENCE:
        raise RuntimeError("incomplete or changed auditor")

    import controls
    import credits
    import linkage

    report["step"] = "notices"
    licenses = credits.inspect(root, data)
    report["step"] = "controls"
    controls_report = controls.inspect(root, data)
    report["step"] = "linkage"
    native = linkage.inspect(root, data)
    report["step"] = "recheck"
    m.snapshot(root)
    dist, _ = m.snapshot(m.DIST, host=True)
    m.physical(archive)
    m.require(
        original == m.stamp(archive.lstat())
        and m.declarations(dist) == data["host"]["declarations"],
        "changed",
    )
    return dict(
        trustInventorySha256=REFERENCE,
        upstream=data["upstream"],
        bundle=data["bundle"],
        host=data["host"],
        identifiers=data["identifiers"],
        mediaNotices=licenses,
        controls=controls_report,
        linkage=native,
        status="blocked",
        step="complete",
        summary="固定原件、宿主、应用静态核对完成。媒体许可、加载保护、辅助进程警告等 12 项仍阻断分发。",
    )


def evaluate(args):
    report = dict(
        schema=1,
        phase="D5.13",
        scope="private-local-only",
        step="arguments",
        deliverable=False,
        blocked=list(trust.BLOCKED),
        blockerBasis="D5.11-release-policy",
    )
    try:
        report.update(inspect(args, report))
        return 2, report
    except (ValueError, FileNotFoundError, NotADirectoryError):
        report.update(status="invalid", summary="参数或材料缺失、不符或有变化，禁止分发。")
        return 1, report
    except (Exception, KeyboardInterrupt):
        report.update(status="error", summary="检查未完成或维护基线异常，禁止分发。")
        return 3, report


if __name__ == "__main__":
    code, report = evaluate(sys.argv[1:])
    sys.stdout.buffer.write(encode(report).encode())
    sys.exit(code)
