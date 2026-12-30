"""Strict read-only verification on pinned targets. Do not relay codesign output."""

import os
import plistlib
import subprocess
from pathlib import Path

from materials import APP, APP_ID, HEADER, read, require

NO_RESOURCES = b"code has no resources but signature indicates they must be present"


def invoke(path, *args):
    try:
        result = subprocess.run(
            ["/usr/bin/codesign", *args, path],
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
        )
    except OSError as exc:
        raise RuntimeError("tool-unavailable") from exc
    if result.stdout:
        raise RuntimeError("unexpected-output")
    return result.returncode, result.stderr


def strict(path, bundle):
    rc, stderr = invoke(path, "--verify", "--deep", "--strict")
    # For this frozen baseline even an unexpected success needs investigation.
    if bundle and rc == 1 and stderr == os.fsencode(path) + b": " + NO_RESOURCES + b"\n":
        return dict(strictExit=rc, strictReason="missing-resource-seal")
    if not bundle and rc == 0 and not stderr:
        return dict(strictExit=rc, strictReason="adhoc-file-only")
    raise RuntimeError("unexpected-verification")


def top(root):
    result = strict(root, True)
    rc, stderr = invoke(root, "-dvvv")
    lines = set(stderr.splitlines())
    expected = {
        b"Identifier=Electron",
        b"Info.plist=not bound",
        b"Signature=adhoc",
        b"TeamIdentifier=not set",
        b"Sealed Resources=none",
        b"Internal requirements=none",
    }
    if rc or not expected <= lines or any(line.startswith(b"Authority=") for line in lines):
        raise RuntimeError("unexpected-details")
    return dict(
        result,
        detailExit=rc,
        identity="adhoc",
        codeIdentifier="Electron",
        teamIdentifierPresent=False,
        plistBound=False,
        resourcesSealed=False,
    )


def metadata(root, name, entries, host):
    prefix = "Electron.app/" if host else ""
    package = root / name
    if package.suffix == ".app" or name == ".":
        info = package / "Contents/Info.plist"
    else:
        info = package / "Versions/A/Resources/Info.plist"
    record = entries[prefix + info.relative_to(root).as_posix()]
    data = plistlib.loads(read(info, record[2]))
    return dict(
        identifier=data["CFBundleIdentifier"],
        name=data["CFBundleName"],
        executable=data.get("CFBundleExecutable"),
        build=data.get("CFBundleVersion"),
        version=data.get("CFBundleShortVersionString"),
    ), data


def components(root, records, host, native):
    main, plist = metadata(root, ".", records, False)
    source, before = metadata(APP, ".", host, True)
    require(
        main["identifier"] == APP_ID
        and main["version"] == "0.5.11"
        and main["build"] == "511"
        and main["executable"] == "Sage Path"
        and source["identifier"] == "com.github.Electron"
        and source["version"] == source["build"] == "45.8.2"
        and before["LSMinimumSystemVersion"] == plist["LSMinimumSystemVersion"] == "13.0"
        and "NSAppTransportSecurity" not in plist
        and not any(k.endswith("UsageDescription") for k in plist)
        and plist["ElectronAsarIntegrity"]
        == {"Resources/app.asar": dict(algorithm="SHA256", hash=HEADER)},
        "identity",
    )
    ids = {main["identifier"]}
    helpers = frameworks = 0
    for name, component in native["components"].items():
        path = Path(name)
        if path.parent.as_posix() == "Contents/MacOS":
            continue
        helper = path.parents[2].suffix == ".app"
        framework = path.parents[2].suffix == ".framework"
        packaged = helper or framework
        dest = path.parents[2] if packaged else path
        original = Path(component["hostPath"])
        src = original.parents[2] if packaged else original
        if packaged:
            bundle, _ = metadata(root, dest, records, False)
            installed, _ = metadata(APP, src, host, True)
            require(
                bundle["executable"] == path.name and bundle["identifier"] not in ids,
                "component-id",
            )
            ids.add(bundle["identifier"])
            component.update(bundleInfo=bundle, hostInfo=installed)
            if helper:
                role = path.name.partition("(")[2].rstrip(")").lower()
                expected = APP_ID + ".helper" + ("." + role if role else "")
                resources = (dest / "Contents/Resources").as_posix()
                require(
                    bundle["identifier"] == expected
                    and bundle["build"] == "511"
                    and bundle["version"] == "0.5.11"
                    and installed["identifier"] == "com.github.Electron.helper"
                    and records[resources] == ["dir", 0o700]
                    and not any(n.startswith(resources + "/") for n in records)
                    and "Electron.app/" + (src / "Contents/Resources").as_posix() not in host,
                    "helper",
                )
                helpers += 1
            else:
                require(bundle == installed, "framework")
                if path.name == "Electron Framework":
                    require(bundle["build"] == "45.8.2", "runtime")
                frameworks += 1
        component["hostSignature"] = strict(APP / src, packaged)
        component["bundleSignature"] = strict(root / dest, packaged)
    require((helpers, frameworks, len(ids)) == (4, 4, 9), "packages")
    return dict(
        bundle=main,
        host=source,
        helpers=helpers,
        frameworks=frameworks,
        uniqueBundleIdentifiers=len(ids),
        hostHelperIdentifierShared=True,
    )
