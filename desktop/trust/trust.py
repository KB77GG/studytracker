"""D5.12 offline maintenance report. No success or release mode."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# D5.11's release blockers remain in force even during an incomplete inspection.
BLOCKED = (
    "upstream-provenance-pending",
    "redistribution-review-pending",
    "no-reviewed-hardened-build",
    "unresolved-helper-sandbox-warning",
    "no-verified-developer-id-release",
    "no-notarization-evidence",
    "no-approved-service",
    "no-second-mac-acceptance",
    "host-strict-signature-failed",
    "host-no-developer-id",
    "bundle-strict-signature-failed",
    "bundle-no-developer-id",
)
SUMMARY = {
    "not-provided": "未提供上游 ZIP 原件，仅核对了摘要声明。",
    "matched": "上游 ZIP 摘要和内含材料匹配，来源审查仍待完成。",
    "digest-mismatch": "所给 ZIP 与上游摘要不符，已停止解析。",
    "archive-mismatch": "所给 ZIP 内部结构或材料不符合基线。",
    "invalid-input": "所给 ZIP 缺失或不符合只读输入要求。",
}


def arguments(args):
    if not args or args[0].startswith("-"):
        raise ValueError
    root = Path(args[0])
    pending = iter(args[1:])
    path = None
    inventory = False
    for option in pending:
        if option == "--inventory" and not inventory:
            inventory = True
        elif option == "--zip" and path is None:
            value = next(pending, None)
            if not value or value.startswith("-"):
                raise ValueError
            path = Path(value)
        else:
            raise ValueError
    for p in (root, path):
        if p is not None and (
            not p.is_absolute()
            or ".." in p.parts
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in str(p))
        ):
            raise ValueError
    return root, path, inventory


def counts(entries, sizes):
    return dict(
        files=len(sizes),
        bytes=sum(sizes.values()),
        directories=sum(v[0] == "dir" for v in entries.values()),
        links=sum(v[0] == "link" for v in entries.values()),
    )


def inventory(entries, sizes):
    result = {}
    for name, (kind, mode, *details) in entries.items():
        row = dict(kind=kind, mode=f"{mode:04o}")
        if kind == "file":
            row.update(bytes=sizes[name], sha256=details[0])
        elif kind == "link":
            row.update(target=details[0])
        result[name] = row
    return result


def perform(args, report):
    report["step"] = "arguments"
    root, path, include = arguments(args)
    report["step"] = "environment"
    import materials as m
    import native
    import origin
    import policy
    import signatures

    try:
        m.stage.environment()
    except ValueError as exc:
        raise RuntimeError("environment") from exc

    report["upstream"] = upstream = dict(
        status="not-provided" if path is None else "not-checked",
        expectedSha256=m.ZIP_PIN,
        supplied=path is not None,
        digestMatched=False,
        treeMatched=False,
    )
    report["step"] = "host"
    dist, lengths = m.snapshot(m.DIST, host=True)
    report["host"] = dict(
        counts(dist, lengths),
        digest=m.legacy_digest(dist),
        modeAwareDigest=m.DIST_PIN,
        declarations=m.declarations(dist),
    )
    report["step"] = "bundle"
    app, sizes = m.snapshot(root)
    report["bundle"] = dict(counts(app, sizes), digest=m.audit.TREE_PIN)
    report["correspondence"] = m.correspondence(dist, app)
    report["step"] = "asar"
    report["asar"], client = m.client(root)
    report["step"] = "notices"
    report["licenses"], credits = policy.notices(root, app, dist)
    report["step"] = "native"
    report["native"] = components = native.inspect(root, app, dist)
    report["step"] = "signatures"
    for name, target in (("host", m.APP), ("bundle", root)):
        result = signatures.top(target)
        report[name].update(result)
        record = components["components"]["Contents/MacOS/Sage Path"]
        record[name + "Signature"] = {k: result[k] for k in ("strictExit", "strictReason")}
    report["identifiers"] = signatures.components(root, app, dist, components)
    for name in ("host", "bundle"):
        failures = sum(
            bool(v[name + "Signature"]["strictExit"]) for v in components["components"].values()
        )
        if failures != 9 or report[name]["identity"] != "adhoc":
            raise RuntimeError("inconsistent-signatures")
        report[name]["strictFailuresIncludingMain"] = failures
    report["sandbox"] = dict(
        emptyPrivateHelperResources=4,
        hostHelperResources=0,
        priorWarning="helper-resources-denied",
        status="unresolved",
        reproducedThisRun=False,
        rootCauseVerified=False,
        cacheLifecycleVerified=False,
        liveProfilesRead=False,
    )
    report["step"] = "upstream"
    origin.inspect(path, dist, lengths, upstream)
    report["step"] = "recheck"
    m.require(
        m.snapshot(m.DIST, host=True) == (dist, lengths)
        and m.snapshot(root) == (app, sizes)
        and m.declarations(dist) == report["host"]["declarations"],
        "drift",
    )
    if include:
        report["inventory"] = dict(
            host=inventory(dist, lengths),
            bundle=inventory(app, sizes),
            asar=client,
            notices=credits,
        )
    report.update(
        step="complete",
        status="blocked",
        summary="本机材料与 D5.11 一致。"
        + SUMMARY[upstream["status"]]
        + "宿主与应用严格验签均失败，许可、原生保护和沙箱等 12 项仍阻断分发。",
    )


def evaluate(args):
    report = dict(
        schema=1,
        phase="D5.12",
        scope="private-local-only",
        deliverable=False,
        blocked=list(BLOCKED),
        blockerBasis="D5.11-release-policy",
        step="startup",
    )
    try:
        perform(args, report)
        return 2, report
    except (ValueError, FileNotFoundError, NotADirectoryError):
        reason = "输入、权限或材料不符合基线。"
        if report["step"] == "arguments":
            reason = "用法为 trust.py 应用绝对路径 [--zip 原件绝对路径] [--inventory]。"
        if report["step"] == "upstream":
            reason = SUMMARY.get(report["upstream"]["status"], reason)
        report.update(status="invalid", summary=reason + "禁止分发，请保留原件与系统保护。")
        return 1, report
    except (Exception, KeyboardInterrupt):
        if report["step"] == "upstream":
            report["upstream"]["status"] = "check-error"
        report.update(
            status="error", summary="检查操作未完成，禁止分发。请核对维护环境，勿修改系统保护。"
        )
        return 3, report


if __name__ == "__main__":
    code, data = evaluate(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    sys.exit(code)
