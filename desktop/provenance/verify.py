"""D5.17. Verify one frozen Electron ZIP offline. Never authorize distribution."""

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

GH = Path("/opt/homebrew/Cellar/gh/2.87.3/bin/gh")
GH_SHA = "67b51ba8ca861e0fcd4749d47eba740e8db8c799a8b18645833e904e09f7fb70"
ZIP_NAME = "electron-v45.8.2-darwin-arm64.zip"
ZIP_SHA = "4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e"
BUNDLE_SHA = "6b00c4d4fd802de00aa56252fec0a2064d907d068c66354248136782a49a78eb"
ROOT_SHA = "3c2cc7f357dc064ec527fdcd78da6e9245c21a381e1abaa0f2b62b186bcac1a1"
RELEASE_SHA = "eb1e6153acd0918a18e4ec7e68d38ba250b7ae88110cfe760656181968f989d7"
INVENTORY = Path(__file__).resolve().parents[1] / "sourcing/inventory.json"
INVENTORY_SHA = "6ffac1f8eb6ef5c40a57d7a374c545f31b6929751e4ba542238c9c1956ee2a5c"

REPO = "electron/electron"
URL = "https://github.com/" + REPO
REF = "refs/tags/v45.8.2"
COMMIT = "829b69e8cb3579771a0412e5ba35f46aabc55de8"
ISSUER = "https://token.actions.githubusercontent.com"
WORKFLOW = ".github/workflows/macos-publish.yml"
SIGNER = URL + "/.github/workflows/pipeline-segment-electron-publish.yml@" + REF
RUN = URL + "/actions/runs/50204567296/attempts/1"
PREDICATE = "https://slsa.dev/provenance/v1"
WITNESS = dict(type="Tlog", uri="https://rekor.sigstore.dev", timestamp="2026-12-18T03:21:24Z")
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


def require(condition):
    if not condition:
        raise ValueError("evidence mismatch")


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def parse(data):
    return json.loads(data, object_pairs_hook=unique)


def regular(path, limit):
    absolute = Path(os.path.abspath(path))
    require(path.is_absolute() and path.resolve(strict=True) == absolute)
    require(absolute.is_file() and absolute.stat().st_size <= limit)
    return absolute


def pinned(path, digest):
    raw = regular(path, 100_000).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest)
    return raw


def check_binary(path, digest):
    path = regular(path, 121_176_633)
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == digest)
    return path


def reconcile(inventory, release):
    host = inventory["priorStatic"]["host"]
    require(host["zipName"] == ZIP_NAME and host["zipSha256"] == ZIP_SHA)
    require(inventory["deliverable"] is False and inventory["blocked"] == BLOCKED)
    for section, count in (("builderRequests", 5), ("recipientDraft", 8)):
        fields = inventory[section]
        require(len(fields) == count and all(v is None for v in fields.values()))
    prior = release["provenance"]
    require(prior["signatureVerifiedLocally"] is False)  # D5.16 was inconclusive.
    require(prior["attestation"] == URL + "/attestations/83247560")
    require(prior["subjects"][ZIP_NAME] == release["assets"][ZIP_NAME] == ZIP_SHA)
    require(len(prior["subjects"]) == 8 and prior["subjects"].items() <= release["assets"].items())


def certificate():
    return dict(
        certificateIssuer="CN=sigstore-intermediate,O=sigstore.dev",
        subjectAlternativeName=SIGNER,
        issuer=ISSUER,
        githubWorkflowTrigger="workflow_dispatch",
        githubWorkflowSHA=COMMIT,
        githubWorkflowName="Publish MacOS",
        githubWorkflowRepository=REPO,
        githubWorkflowRef=REF,
        buildSignerURI=SIGNER,
        buildSignerDigest=COMMIT,
        runnerEnvironment="github-hosted",
        sourceRepositoryURI=URL,
        sourceRepositoryDigest=COMMIT,
        sourceRepositoryRef=REF,
        sourceRepositoryIdentifier="9384267",
        sourceRepositoryOwnerURI="https://github.com/electron",
        sourceRepositoryOwnerIdentifier="13409222",
        buildConfigURI=URL + "/" + WORKFLOW + "@" + REF,
        buildConfigDigest=COMMIT,
        buildTrigger="workflow_dispatch",
        runInvocationURI=RUN,
        sourceRepositoryVisibilityAtSigning="public",
    )


def check_statement(statement, prior):
    require(statement["_type"] == "https://in-toto.io/Statement/v1")
    require(statement["predicateType"] == prior["predicate"] == PREDICATE)
    subjects = statement["subject"]
    require(len(subjects) == 8)
    require(
        {s["name"]: s["digest"] for s in subjects}
        == {name: {"sha256": digest} for name, digest in prior["subjects"].items()}
    )
    build = statement["predicate"]["buildDefinition"]
    run = statement["predicate"]["runDetails"]
    require(build["buildType"] == "https://actions.github.io/buildtypes/workflow/v1")
    require(
        build["externalParameters"]["workflow"]
        == prior["workflow"]
        == dict(repository=URL, ref=REF, path=WORKFLOW)
    )
    require(
        build["resolvedDependencies"]
        == prior["dependencies"]
        == [dict(uri="git+" + URL + "@" + REF, digest=dict(gitCommit=COMMIT))]
    )
    require(run["builder"]["id"] == prior["builder"] == SIGNER)
    require(run["metadata"]["invocationId"] == prior["run"] == RUN)


def check_verified(output, bundle, prior):
    rows = parse(output)
    require(isinstance(rows, list) and len(rows) == 1)
    result = rows[0]["verificationResult"]
    require(
        result["mediaType"] == "application/vnd.dev.sigstore.verificationresult+json;version=0.1"
    )
    # verifiedIdentity describes a matcher, not the actual X.509 values.
    require(result["signature"]["certificate"] == certificate())
    require(result["verifiedTimestamps"] == [WITNESS])
    statement = result["statement"]
    check_statement(statement, prior)

    # Bind the verified statement to the exact D5.16 payload, including all nested fields.
    original = parse(bundle)
    require(rows[0]["attestation"]["bundle"] == original)
    payload = base64.b64decode(original["dsseEnvelope"]["payload"], validate=True)
    require(hashlib.sha256(payload).hexdigest() == prior["payloadSha256"])
    require(statement == parse(payload))


def command(artifact, home):
    policy = '(version 1)(allow default)(deny network*)(deny file-write* (require-not (literal "/dev/null")))'
    return [
        "/usr/bin/sandbox-exec",
        "-p",
        policy,
        str(GH),
        "attestation",
        "verify",
        str(artifact),
        "--bundle",
        str(home / "bundle.jsonl"),
        "--custom-trusted-root",
        str(home / "public-good.jsonl"),
        "--repo",
        REPO,
        "--source-ref",
        REF,
        "--source-digest",
        COMMIT,
        "--cert-identity",
        SIGNER,
        "--cert-oidc-issuer",
        ISSUER,
        "--signer-digest",
        COMMIT,
        "--deny-self-hosted-runners",
        "--predicate-type",
        PREDICATE,
        "--format",
        "json",
    ]


def invoke(artifact, bundle, root):
    # No inherited credentials, PATH lookup, persistent gh config or online fallback.
    tmp = Path(os.environ["TMPDIR"])
    require(tmp.is_absolute() and tmp.is_dir() and tmp.resolve() == tmp)
    with tempfile.TemporaryDirectory(dir=tmp) as name:
        home = Path(name)
        (home / "bundle.jsonl").write_bytes(bundle)
        (home / "public-good.jsonl").write_bytes(root)
        env = dict(
            HOME=name,
            TMPDIR=name,
            GH_CONFIG_DIR=name,
            XDG_CACHE_HOME=name,
            PATH="/usr/bin:/bin",
            GH_NO_UPDATE_NOTIFIER="1",
            GH_PROMPT_DISABLED="1",
            TZ="UTC",
        )
        result = subprocess.run(
            command(artifact, home),
            env=env,
            cwd=home,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
        )
        result.check_returncode()
        return result.stdout


def main(args):
    report = dict(
        phase="D5.17",
        scope="electron-zip-sigstore-only",
        status="invalid",
        zipProvenanceVerified=False,
        deliverable=False,
        blocked=BLOCKED,
        builderMissing=5,
        recipientMissing=8,
    )
    stage = "inputs"
    try:
        require(len(args) == 4)
        artifact, bundle_file, root_file, release_file = map(Path, args)
        require(artifact.name == ZIP_NAME)
        release = parse(pinned(release_file, RELEASE_SHA))
        reconcile(parse(pinned(INVENTORY, INVENTORY_SHA)), release)
        bundle = pinned(bundle_file, BUNDLE_SHA)
        root = pinned(root_file, ROOT_SHA)
        before = regular(artifact, 121_176_633).stat()
        artifact = check_binary(artifact, ZIP_SHA)
        stage = "verifier"
        check_binary(GH, GH_SHA)
        output = invoke(artifact, bundle, root)
        after = artifact.stat()
        require(os.path.samestat(before, after) and before.st_ctime_ns == after.st_ctime_ns)
        stage = "verified-claims"
        check_verified(output, bundle, release["provenance"])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError):
        return 1, dict(report, failedAt=stage)
    return 2, dict(
        report,
        status="blocked",
        zipProvenanceVerified=True,
        artifact=ZIP_NAME,
        sha256=ZIP_SHA,
        signer=SIGNER,
        commit=COMMIT,
        run=RUN,
        verifiedTimestamp=WITNESS,
        matchedSubjects=8,
        artifactsChecked=1,
    )


if __name__ == "__main__":
    code, result = main(sys.argv[1:])
    print(json.dumps(result, separators=(",", ":")))
    sys.exit(code)
