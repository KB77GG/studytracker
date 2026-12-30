"""D5.14 frozen text only. Never evaluate the app, a release claim or a user path."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The inherited restrictions apply even if every file is missing.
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
PINS = {
    "desktop/compliance/HARDENING.md": "493456bd70af0a75e72d6de32172f8a668c894a6d5a01743bba1dcc4952cc2cf",
    "desktop/compliance/NOTICE.zh-CN.md": "7bc414c994741757ea12d45ddf5e70e8188af2776ee144fa1e894f31459bc9f2",
    "desktop/compliance/README.md": "b8aea5e366e635e25af7cdbc594f93b2fb3b3a5d0c956deeb9d95b8a2cca7211",
    "desktop/compliance/REBUILD.md": "004c684dc592f1f8aa4a8269190208cdd38cbeb6f924d0222d7c7a3509d4277d",
    "desktop/compliance/materials.json": "3a46bcc15f27abb0a1d71542e64f8c509df4246df1c0db902c0cd974d1790e18",
    "desktop/package.json": "b9232fd9789106d222987e6fc7921c40434df1bd9cfedbd39c4c014eb495a173",
    "desktop/package-lock.json": "db45ed9a27113b48f2472de80c4ce62345e705293c681a41c1d79f524ee006f4",
    "desktop/bundle/main.cjs": "a18ed15e0dfceeb9eb3ec4da9e7f65dfa7948886632ea56ae576bc93e6465e0d",
    "desktop/bundle/archive.py": "b982f5425a7c3eb5460ee0e6c336d36cdb7d538f038500895c79e843aa4ae791",
    "desktop/bundle/audit.py": "034a47194f10e8961b48abbed206243402f0683bfd7f43aba09fa4b1306b6d09",
    "desktop/bundle/bundle.py": "0020517b8d1b740eeddefd19c3d5cc786dd9e261c465d174e3c1eb5aa29bee31",
    "desktop/trust/trust.py": "005c2ed0cba3cea3f0e441489d22c3e5a263f3ed1e90fd64ded333b689cf0021",
    "desktop/trust/native.py": "b0329a86442361be011355193263d87d4f907f376f2945a18f058ba3c84b01d8",
    "desktop/media/README.md": "8cf5bf22ed26069716da2c03505bf50bd7914fb4f41f027757db96c368f5c9a5",
    "docs/reviews/student-practice-w6-20261218/d5-11/README.md": "dbe8e448f970dcd5ab580e7dde094463f27695bb7c3d355ced3603658c8fd7c2",
    "docs/reviews/student-practice-w6-20261218/d5-12/README.md": "b7b14d7103f6ed3e807f791087f15121b48d93d890b670a021ffd2b003ef7707",
    "docs/reviews/student-practice-w6-20261218/d5-13/README.md": "126989bef99ee3425351fb678f67a2aed1ce5c0918a20f8fa2e0f431cdffa596",
}


def matches():
    for name, expected in PINS.items():
        path = ROOT / name
        if path.resolve() != path or not path.is_file() or path.stat().st_size > 131072:
            return False
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            return False
    return True


def evaluate(args):
    report = dict(phase="D5.14", deliverable=False, blocked=list(BLOCKED), step="materials")
    try:
        if args or not matches():
            return 1, dict(report, status="invalid")
        return 2, dict(report, step="complete", status="blocked")
    except (Exception, KeyboardInterrupt):
        return 3, dict(report, status="error")


if __name__ == "__main__":
    code, result = evaluate(sys.argv[1:])
    print(json.dumps(result, separators=(",", ":")))
    sys.exit(code)
