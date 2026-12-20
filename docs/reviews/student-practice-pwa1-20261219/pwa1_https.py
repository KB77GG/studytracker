"""HTTPS channel contract for device verification, and the check that runs before it starts.

Nothing here opens a listening socket or sends a request. A device run over HTTPS needs a
separately approved test site (its own process, database, secret, cookies, media and
storage); this module only decides whether a given configuration may be used for one.

Contract (JSON file passed with ``--https-config``; all paths absolute, outside the checkout):

    {
      "purpose": "pwa1-isolated-test",
      "origin": "https://<test host>[:port]",
      "test_hosts": ["<test host>"],
      "certificate": "/abs/leaf-and-chain.pem",
      "private_key": "/abs/key.pem",
      "trust_anchor": "/abs/test-ca.pem",
      "isolated_backend": true
    }

The check refuses, with a reason per item: a missing file or key, another purpose, a
non-HTTPS or path-carrying origin, a host not listed as a test host, any production domain
(``studytracker.xin``, ``9fnnn.com`` and their subdomains), a certificate that does not
cover the host or is outside its validity window, a key that does not match, a chain that
does not verify against the given test trust anchor (an in-memory TLS handshake), the
system trust store used as the anchor, or a world-readable key.

Passing the check never marks a device row as verified: only an operator's filled-in
``DEVICE_CHECK.md`` row can do that (see ``device_status``).
"""

from __future__ import annotations

import json
import os
import ssl
import stat
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

PURPOSE = "pwa1-isolated-test"
PRODUCTION = ("studytracker.xin", "9fnnn.com")
REQUIRED = ("purpose", "origin", "test_hosts", "certificate", "private_key", "trust_anchor", "isolated_backend")
DEVICE_ROWS = ("mac_chrome", "windows_chrome_or_edge", "ipad_safari", "wechat_test_build")


FIELD_KINDS = {"purpose": "text", "origin": "text", "test_hosts": "list of text", "certificate": "text",
               "private_key": "text", "trust_anchor": "text", "isolated_backend": "true/false"}


def _json_kind(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, list):
        return "an array"
    return type(value).__name__


def _typed(field: str, value) -> bool:
    kind = FIELD_KINDS[field]
    if kind == "text":
        return isinstance(value, str) and value.strip() != ""
    if kind == "list of text":
        return isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value)
    return isinstance(value, bool)


def production_host(host: str) -> bool:
    host = (host or "").lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in PRODUCTION)


def _cert_info(path: Path) -> dict:
    return ssl._ssl._test_decode_cert(str(path))  # stdlib, no third-party parser


def _covers(info: dict, host: str) -> bool:
    for kind, value in info.get("subjectAltName", ()):
        value = value.lower()
        if kind == "DNS" and (value == host or (value.startswith("*.") and host.split(".", 1)[-1] == value[2:])):
            return True
        if kind == "IP Address" and value == host:
            return True
    return False


def _handshake(cert: Path, key: Path, anchor: Path, host: str) -> str | None:
    """Verify chain and host name with an in-memory TLS handshake. None means verified."""
    try:
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(str(cert), str(key))
        client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        client.load_verify_locations(cafile=str(anchor))
        s_in, s_out, c_in, c_out = ssl.MemoryBIO(), ssl.MemoryBIO(), ssl.MemoryBIO(), ssl.MemoryBIO()
        srv = server.wrap_bio(s_in, s_out, server_side=True)
        cli = client.wrap_bio(c_in, c_out, server_hostname=host)
        done = {"c": False, "s": False}
        for _ in range(20):
            for name, side in (("c", cli), ("s", srv)):
                if done[name]:
                    continue
                try:
                    side.do_handshake()
                    done[name] = True
                except ssl.SSLWantReadError:
                    pass
            s_in.write(c_out.read())
            c_in.write(s_out.read())
            if all(done.values()):
                return None
        return "handshake did not complete"
    except (ssl.SSLError, OSError, ValueError) as error:
        message = str(error)
        for path in (cert, key, anchor):  # a reason never carries an input path
            message = message.replace(str(path), "<path>")
        return f"{type(error).__name__}: {message[:120]}"


def preflight(config_path: Path | None, *, checkout: Path | None = None) -> dict:
    """{"verdict": "READY" | "REFUSED", "reasons": [...], "checks": {...}}; no secret values."""
    reasons, checks = [], {}

    def need(name, ok, reason):
        checks[name] = bool(ok)
        if not ok:
            reasons.append(reason)
        return ok

    def refused() -> dict:
        return {"verdict": "REFUSED", "reasons": reasons, "checks": checks}

    # Each stage is judged before the next one reads anything: present, readable, UTF-8, JSON, a JSON
    # object, every field present, every field of its type. Reasons name the stage or the field, never
    # the path or a value from the file.
    try:
        present = config_path is not None and Path(config_path).is_file()
    except (OSError, ValueError):
        present = False
    if not need("config_present", present, "HTTPS configuration missing: HTTPS mode does not start"):
        return refused()
    try:
        raw = Path(config_path).read_bytes()
    except (OSError, ValueError) as error:
        need("config_readable", False, f"HTTPS configuration cannot be read ({type(error).__name__})")
        return refused()
    checks["config_readable"] = True
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        need("config_decodes", False, "HTTPS configuration is not UTF-8 text")
        return refused()
    checks["config_decodes"] = True
    try:
        config = json.loads(text)
    except (ValueError, RecursionError):
        need("config_parses", False, "HTTPS configuration is not JSON")
        return refused()
    checks["config_parses"] = True
    if not need("config_object", isinstance(config, dict),
                f"HTTPS configuration is not a JSON object (it is {_json_kind(config)})"):
        return refused()
    missing = [k for k in REQUIRED if k not in config]
    if not need("fields_present", not missing, f"missing fields: {', '.join(missing)}"):
        return refused()
    wrong = [k for k in REQUIRED if not _typed(k, config[k])]
    if not need("field_types", not wrong, f"fields of the wrong type: {', '.join(wrong)}"):
        return refused()
    need("purpose", config["purpose"] == PURPOSE, "purpose is not the PWA-1 isolated test")
    need("isolated_backend", config["isolated_backend"] is True, "backend not declared isolated")
    parts = urlsplit(str(config["origin"]))
    host = (parts.hostname or "").lower()
    need("https_origin", parts.scheme == "https" and host, "origin must be https://host[:port]")
    need("origin_only", parts.path in ("", "/") and not parts.query and not parts.fragment, "origin carries a path")
    hosts = [str(h).lower() for h in config.get("test_hosts") or []]
    need("listed_test_host", host in hosts, "origin host is not a listed test host")
    need("not_production", not production_host(host) and not any(production_host(h) for h in hosts),
         "production domain refused")
    paths = {k: Path(str(config[k])) for k in ("certificate", "private_key", "trust_anchor")}
    for name, path in paths.items():
        ok = path.is_absolute() and path.is_file()
        need(f"{name}_file", ok, f"{name} file missing")
        if ok and checkout is not None:
            inside = Path(checkout).resolve() in path.resolve().parents
            need(f"{name}_outside_checkout", not inside, f"{name} is inside the checkout")
    if not all(checks.get(f"{n}_file") for n in paths):
        return {"verdict": "REFUSED", "reasons": reasons, "checks": checks}
    mode = paths["private_key"].stat().st_mode
    need("key_not_world_readable", not mode & stat.S_IROTH, "private key is world-readable")
    defaults = ssl.get_default_verify_paths()
    system = {p for p in (defaults.cafile, defaults.openssl_cafile) if p}
    need("own_trust_anchor", str(paths["trust_anchor"].resolve()) not in system,
         "the system trust store is not a test trust anchor")
    try:
        info = _cert_info(paths["certificate"])
    except (ssl.SSLError, OSError, ValueError):
        info = None
    if need("certificate_parses", info is not None, "certificate cannot be read"):
        need("certificate_covers_host", _covers(info, host), "certificate does not cover the host")
        now = time.time()
        start = ssl.cert_time_to_seconds(info["notBefore"])
        end = ssl.cert_time_to_seconds(info["notAfter"])
        need("certificate_valid_now", start <= now <= end, "certificate outside its validity window")
        checks["certificate_not_after"] = datetime.fromtimestamp(end, UTC).date().isoformat()
    error = _handshake(paths["certificate"], paths["private_key"], paths["trust_anchor"], host)
    need("chain_and_host_verify", error is None, f"TLS verification failed ({error})")
    return {"verdict": "READY" if not reasons else "REFUSED", "reasons": reasons, "checks": checks}


def device_status(manual_rows: dict | None = None) -> dict:
    """Device rows: only an operator's DEVICE_CHECK.md result can set one; local automation,
    a passing preflight or a loopback server never does."""
    rows = {name: "待验（未测）" for name in DEVICE_ROWS}
    for name, value in (manual_rows or {}).items():
        if name in rows and value in ("已测通过", "已测失败", "环境阻塞"):
            rows[name] = value
    return rows


def env_config_path() -> Path | None:
    """The config path still in this process's environment, if any. ``pwa1.py`` takes it out at its
    entry (pwa1_env.claim_https_environment); ``check`` then uses the claimed value instead."""
    value = os.environ.get("PRACTICE_PWA1_HTTPS_CONFIG")
    return Path(value) if value else None
