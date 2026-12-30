"""Expose static helper and ASAR evidence that the pinned audit verified."""

from materials import APP_ID, archive, audit, read, require, sha

ORDER = (
    "app.enableSandbox();",
    "scratch();",
    "await app.whenReady();",
    "session.fromPartition('sage-preflight', { cache: false })",
    "restrict(session.defaultSession, () => false);",
    "restrict(isolated,",
    "new BrowserWindow({",
    "sandbox: true, contextIsolation: true, webSecurity: true",
    "nodeIntegration: false",
    "javascript: false, devTools: false",
    "wc.setAudioMuted(true);",
    "  refresh();",
    "start().catch(fail);",
)


def entry_check(entry):
    # Line evidence in this pinned source only, not a JS control-flow analyzer.
    text = entry.decode()
    require(all(text.count(key) == 1 for key in ORDER), "occurrences")
    positions = [text.index(key) for key in ORDER]
    require(
        positions == sorted(positions)
        and text.index("html = files();") < text.index("    client();")
        and "app.getAppPath() === archive" in text
        and "setDisplayMediaRequestHandler((_request, answer) => answer(null))" in text
        and "setPermissionRequestHandler((_contents, _permission, answer) => answer(false))"
        in text,
        "entry",
    )
    return dict(
        sha256=sha(entry),
        sourceOrder=[
            dict(marker=key.strip(), line=text.count("\n", 0, pos) + 1)
            for key, pos in zip(ORDER, positions, strict=True)
        ],
        permissionsAndDisplayCaptureDeniedInSource=True,
        runtimeVerified=False,
    )


def helpers(data):
    inventory = data["inventory"]
    rows = []
    for role in ("", "GPU", "Plugin", "Renderer"):
        name = "Sage Path Helper" + (f" ({role})" if role else "")
        folder = f"Contents/Frameworks/{name}.app/Contents"
        binary = folder + "/MacOS/" + name
        resources = folder + "/Resources"
        info = data["native"]["components"][binary]
        host_name = name.replace("Sage Path", "Electron")
        host_folder = folder.replace("Sage Path", "Electron")
        expected = APP_ID + ".helper" + ("." + role.lower() if role else "")
        require(
            info["bundleInfo"]["identifier"] == expected
            and info["bundleInfo"]["executable"] == info["bundleInfo"]["name"] == name
            and info["hostPath"] == host_folder + "/MacOS/" + host_name
            and info["hostInfo"]["executable"] is None
            and info["codeIdentifier"] == info["hostInfo"]["name"] == host_name
            and "Electron.app/" + host_folder + "/Resources" not in inventory["host"]
            and inventory["bundle"][resources] == dict(kind="dir", mode="0700")
            and not any(k.startswith(resources + "/") for k in inventory["bundle"]),
            "helper",
        )
        rows.append(
            dict(
                roleLabel=role or "base",
                path=binary,
                plist=folder + "/Info.plist",
                resources=resources,
                emptyMode="0700",
                hostResourcesPresent=False,
                **{
                    k: info[k]
                    for k in ("hostPath", "codeIdentifier", "bundleInfo", "hostInfo", "sha256")
                },
            )
        )
    return rows


def inspect(root, data):
    blob = read(root / archive.ARCHIVE_PATH, audit.ASAR_PIN)
    entry = archive.unpack(blob)["main.cjs"]
    return dict(
        asar=data["asar"],
        fuses=data["native"]["fuses"],
        entry=entry_check(entry),
        helpers=helpers(data),
        sandbox=data["sandbox"],
        warningEvidence="D5.11-observation-copy-only",
        callerIdentified=False,
        retryAttempted=False,
        appleAppSandboxEntitlementPresent=False,
    )
