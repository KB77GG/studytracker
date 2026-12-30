"""Reconcile only the frozen D5.13/14 records. No release or approval path."""

import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    "desktop/compliance/materials.json": "3a46bcc15f27abb0a1d71542e64f8c509df4246df1c0db902c0cd974d1790e18",
    "M/qa/independent.json": "f914aaa4a11dfc6f52db2ed372ad11f1d7748f43b78edc542aa945b2bea1e057",
    "C/qa/upstream14.json": "d78654adaaf9daa2f4c1fcc582e300b77977de99d1f465751263a4940871fe8f",
    "C/qa/catalog.json": "ce0f95f0a5dd014b9b82a593dc73b7cecaa4cc3a082347dc80506b41938eec1b",
}
BLOCKED = [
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
]


def require(ok):
    if not ok:
        raise ValueError("inconsistent evidence")


def read(path, digest=None):
    require(
        path.is_absolute()
        and path.resolve() == path
        and path.is_file()
        and path.stat().st_size < 160000
    )
    raw = path.read_bytes()
    if digest:
        require(hashlib.sha256(raw).hexdigest() == digest)
    return raw


def verify_local(seen, v, independent, catalog, rows):
    host, app, lib = seen["host"], seen["application"], seen["ffmpeg"]
    link, zip_info = v["linkage"], v["upstream"]
    chain, native = link["chain"], independent["components"]
    framework = native["Electron Framework"]
    require(zip_info["sha256"] == host["zipSha256"] == independent["officialZip"])
    require(zip_info["entries"] == host["zipMatchedEntries"] and zip_info["treeMatched"])
    require(host["treeWithModesSha256"] == v["host"]["modeAwareDigest"])
    require({Path(k).name for k in link["components"]} == set(native))
    require(app["architecture"] == link["architecture"] and link["allMatchHost"])
    require(app["treeSha256"] == v["bundle"]["digest"] == independent["app"])
    require(seen["asar"]["sha256"] == v["controls"]["asar"]["sha256"])
    require(lib["versionMarker"] == link["ffmpeg"]["versionInfoConstant"] == independent["version"])
    require(
        lib["path"] == chain["resolved"] and lib["sha256"] == chain["sha256"] == independent["lib"]
    )
    require(native["libffmpeg.dylib"]["sha256"] == lib["sha256"])
    require([chain["loadCommand"], chain["request"]] in framework["link"]["loads"])
    require(independent["imports"] == chain["matchingUndefinedAndChainedImports"])
    require(
        len(independent["imports"])
        == lib["matchedImports"]
        == chain["matchedLibraryTextDefinitions"]
    )
    require(catalog["rootNotice"] == seen["copies"] == v["mediaNotices"]["copies"])
    for item in v["mediaNotices"]["selected"]:
        row = rows[item["ordinal"]]
        require((item["title"], item["preHtmlSha256"]) == (row["title"], row["sha256"]))
    return chain, native


def verify_leads(seen, lead, upstream, web, refs, independent, rows):
    host, lib = seen["host"], seen["ffmpeg"]
    ff, sym = lead["ffmpeg"], lead["symphonia"]
    require(ff["revision"] == upstream["rev"] and host["chromium"] == upstream["ee"]["chromium"])
    require(ff["ffmpeg_branding"] == web["ffmpeg_branding"])
    require(ff["proprietary_codecs"] is web["proprietary_codecs"])
    require([p["file"] for p in ff["patches"]] == web["patches"] == upstream["patches"])
    require(lib["preHtmlSha256"] == rows[108]["sha256"])
    require(
        ff["creditsSha256"]
        == refs["ff/CREDITS.chromium"]["sha256"]
        == independent["notices"]["108"]["sha256"]
    )
    config = "ff/chromium/config/Chrome/mac/arm64/"
    require(ff["configSha256"] == refs[config + "config.h"]["sha256"])
    require(
        lib["decoderTable"] == [d.lower() for d in refs[config + "config_components.h"]["decoders"]]
    )
    require(ff["patchList"] == web["patchList"] and sym["lockFile"] == web["lockFile"])
    packages = {}
    for p, lock, meta in zip(sym["packages"], web["packages"], upstream["sym"], strict=True):
        name, n = p["name"], p["notice"]
        require([name, p["version"], p["lockLine"]] == lock)
        require(name == meta["name"] == rows[n]["title"] and p["version"] == meta["version"])
        require(meta["shipped"] == "yes" and rows[n]["sha256"] == rows[398]["sha256"])
        require(meta["revision"] == upstream["sym"][0]["revision"] and meta["license"] == "MPL-2.0")
        packages[str(n)] = dict(
            name=name, version=p["version"], coveredFiles=p["coveredFiles"], changes=p["changes"]
        )
    return packages


def expected():
    key = "desktop/compliance/materials.json"
    doc = json.loads(read(HERE.parents[1] / key, PINS[key]))
    pins = {**PINS, **{"M/qa/" + k: h for k, h in doc["basis"]["receiptsSha256"].items()}}

    def record(name):
        root, tail = name.split("/", 1)
        return json.loads(read(Path(os.environ[root]) / tail, pins[name]))

    v, independent = record("M/qa/verified.json"), record("M/qa/independent.json")
    refs, web = record("M/qa/public-references.json"), record("M/qa/web-index.json")
    upstream, catalog = record("C/qa/upstream14.json"), record("C/qa/catalog.json")
    seen, lead = doc["observed"], doc["upstreamLeads"]
    require(not doc["deliverable"] and not v["deliverable"] and not catalog["eligible"])
    require(v["blocked"] == BLOCKED == [r["id"] for r in doc["blockers"]])
    rows = {r["no"]: r for r in catalog["rows"]}
    chain, native = verify_local(seen, v, independent, catalog, rows)
    packages = verify_leads(seen, lead, upstream, web, refs, independent, rows)
    host, app, lib = seen["host"], seen["application"], seen["ffmpeg"]
    ff, sym = lead["ffmpeg"], lead["symphonia"]
    cues = [
        n
        for n, r in rows.items()
        if "源码取得" in r["cues"] and n != 108 and str(n) not in packages
    ]
    more = [68, 69, 257, 284, 338, 341, 389, 397, 450]
    return dict(
        phase="D5.16",
        scope="internal-static-assessment-only",
        status="blocked",
        deliverable=False,
        blocked=BLOCKED,
        evidenceSha256=pins,
        priorStatic=dict(
            host=host,
            trustInventorySha256=v["trustInventorySha256"],
            preflight=app,
            asarSha256=seen["asar"]["sha256"],
            asarHeaderSha256=seen["asar"]["headerSha256"],
            nativeSha256={k: x["sha256"] for k, x in native.items()},
            linkage={
                k: chain[k]
                for k in (
                    "framework",
                    "request",
                    "resolved",
                    "zipMember",
                    "installName",
                    "directDependencies",
                )
            },
            ffmpeg=lib,
            uniqueExports=independent["uniqueExports"],
            runtime=seen["runtime"],
            notices=dict(
                copies=seen["copies"],
                entries=len(rows),
                otherMedia=seen["otherMediaNotices"],
                symphoniaPreHtmlSha256=rows[398]["sha256"],
                otherScope={str(n): rows[n]["title"] for n in more},
                extraSourceCues={str(n): rows[n]["title"] for n in cues},
            ),
        ),
        upstreamOnly=dict(
            electronDeps=lead["electronDeps"],
            chromiumDeps=lead["chromiumDeps"],
            frameworks=lead["frameworks"],
            ffmpeg=ff,
            symphonia=dict(
                lockFile=sym["lockFile"],
                revision=upstream["sym"][0]["revision"],
                license=upstream["sym"][0]["license"],
                shipped=upstream["sym"][0]["shipped"],
                packages=packages,
            ),
        ),
        builderRequests={k: r["evidence"] for k, r in doc["builderRequests"].items()},
        recipientDraft={k: x for k, x in doc["recipientDraft"].items() if k != "document"},
        untested=[
            "recipientAccess",
            "cleanRebuild",
            "modifiedRelink",
            "runtimeBinding",
            "playbackSeekLong",
            "examOffline",
            "signedLibraryValidation",
            "secondMac",
        ],
    )


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def compare(raw, reference):
    # Typed comparison: Python equality alone treats false and 0 as identical.
    candidate = json.loads(raw, object_pairs_hook=unique)
    require(json.dumps(candidate, sort_keys=True) == json.dumps(reference, sort_keys=True))


def main(args):
    report = dict(phase="D5.16", deliverable=False, blocked=BLOCKED)
    try:
        require(not args)
        reference = expected()
        compare(read(HERE / "inventory.json"), reference)
    except (ValueError, KeyError, OSError, RuntimeError):
        return 1, dict(report, status="invalid")
    return 2, dict(
        report,
        status="blocked",
        builderMissing=len(reference["builderRequests"]),
        recipientMissing=len(reference["recipientDraft"]),
    )


if __name__ == "__main__":
    code, result = main(sys.argv[1:])
    print(json.dumps(result, separators=(",", ":")))
    sys.exit(code)
