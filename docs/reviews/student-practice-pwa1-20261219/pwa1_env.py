"""PWA-1 isolation layer (supervisor side), built on the W6 D0 runner.

Reuses ``isolated_env.Environment`` (export to a temporary root, emptied child environment,
injected config, loopback-only network, mocked WeChat, residue report) and
``checkout_guard`` (snapshot of every path of the checkout, export, process lookup). Adds:

* the controlled flag presets F0-F6 and the four ``serve`` profiles (off, desk, install, qr);
* validation of every flag key, value and user id before a child starts;
* output directories that must be outside the checkout and fresh (never reused);
* synthetic media written into the exported tree (never into the checkout);
* readiness proof: the child reports the database it opened, the supervisor checks that it
  is the run's temporary SQLite and signs in as a seeded synthetic user over loopback;
* a secrets list (password, task tokens, owner keys) used to prove that no evidence file
  contains login material.

Standard library only. Nothing here reads ``.env``, ``app.db``, a real account or a domain.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import queue
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
D0 = ROOT / "docs" / "reviews" / "student-practice-w6-20261218" / "d0"
sys.path.insert(0, str(D0))
import checkout_guard  # noqa: E402
import isolated_env  # noqa: E402

CHILD = HERE / "pwa1_child.py"
PREFIX = "pwa1_"
FLAG_KEYS = (
    "PRACTICE_DESK_ENABLED",
    "PRACTICE_DESK_USER_IDS",
    "PRACTICE_INSTALL_ENABLED",
    "PRACTICE_QR_LOGIN_ENABLED",
)
# Extra keys a preset may set. Anything else is refused before a child starts.
EXTRA_KEYS = ("SESSION_COOKIE_SECURE", "PREFERRED_URL_SCHEME")
# D / L / I / Q as in PWA_1_PLAN.md section 4. L names synthetic roles, resolved to real
# User.id values from the seed; "malformed" is a list the server must treat as empty.
PRESETS = {
    "F0": (False, (), False, False),
    "F1-desk-off": (False, ("a",), True, True),
    "F1-empty-list": (True, (), True, True),
    "F1-malformed-list": (True, "malformed", True, True),
    "F2": (True, ("a",), False, False),
    "F3": (True, ("a",), True, False),
    "F4": (True, ("a",), False, True),
    "F5": (True, ("a",), True, True),
    "F6": (True, ("a", "b"), True, True),
    "F6-revoke-a": (True, ("b",), True, True),
    "F6-no-list": (True, (), True, True),
    "F6-all-off": (False, (), False, False),
    # L6: every special account and every staff role listed; none of them may get the desk.
    "F5-roles": (True, ("a", "unbound", "disabled", "noprofile", "deleted", "teacher", "admin", "parent"), True, True),
}
PROFILES = {"off": "F0", "desk": "F2", "install": "F3", "qr": "F5"}
STUDENTS = ("a", "b", "c")  # a, b: pilot candidates; c: valid student never listed
SPECIAL = ("unbound", "disabled", "noprofile", "deleted")
DEVICE_ROWS = ("mac_chrome", "windows_chrome_or_edge", "ipad_safari", "wechat_test_build")


class IsolationError(SystemExit):
    """Raised before anything starts when isolation cannot be proven."""


# --------------------------------------------------------------------------- paths


def inside(path: Path, root: Path) -> bool:
    path, root = Path(path).resolve(), Path(root).resolve()
    return path == root or root in path.parents


def fresh_output(path: Path, *, root: Path = ROOT) -> Path:
    """An evidence directory outside the checkout that has never been used."""
    path = Path(path).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    if inside(path, root):
        raise IsolationError(f"refusing an output directory inside the checkout: {path}")
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise IsolationError(f"refusing to reuse a non-empty output directory: {path}")
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def temp_outside(root: Path = ROOT) -> Path:
    import tempfile

    base = Path(tempfile.gettempdir()).resolve()
    if inside(base, root):
        raise IsolationError(f"system temporary directory is inside the checkout: {base}")
    return base


def write_private(path: Path, text: str) -> None:
    """A file only the operator can read (credentials for the interactive terminal)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(text)


# --------------------------------------------------------------------------- flags


def flag_values(preset: str, ids: dict) -> dict:
    if preset not in PRESETS:
        raise IsolationError(f"unknown preset {preset!r}; known: {', '.join(PRESETS)}")
    desk, listed, install, qr = PRESETS[preset]
    if listed == "malformed":
        users = f"{ids['a']},x{ids['b']}"
    else:
        users = ",".join(str(ids[key]) for key in listed)
    return {
        "PRACTICE_DESK_ENABLED": desk,
        "PRACTICE_DESK_USER_IDS": users,
        "PRACTICE_INSTALL_ENABLED": install,
        "PRACTICE_QR_LOGIN_ENABLED": qr,
    }


def validate_flags(values: dict, ids: dict) -> list[str]:
    """``KEY=VALUE`` strings for the child, after checking every key, value and id."""
    synthetic = {str(v) for v in ids.values()}
    out = []
    for key, value in values.items():
        if key not in FLAG_KEYS + EXTRA_KEYS:
            raise IsolationError(f"flag {key} is not one PWA-1 may set")
        if key == "PRACTICE_DESK_USER_IDS":
            for item in filter(None, str(value).split(",")):
                if item.isdecimal() and item not in synthetic:
                    raise IsolationError("desk list names a user id that is not synthetic")
            out.append(f"{key}={value}")
        elif key == "PREFERRED_URL_SCHEME":
            if value not in ("http", "https"):
                raise IsolationError("PREFERRED_URL_SCHEME must be http or https")
            out.append(f"{key}={value}")
        else:
            if not isinstance(value, bool):
                raise IsolationError(f"{key} must be a boolean")
            out.append(f"{key}={'1' if value else '0'}")
    return out


def describe(preset: str) -> str:
    desk, listed, install, qr = PRESETS[preset]
    users = "malformed" if listed == "malformed" else ("+".join(listed) or "empty")
    on = lambda v: "on" if v else "off"  # noqa: E731
    return f"{preset}: D={on(desk)} L={users} I={on(install)} Q={on(qr)}"


# --------------------------------------------------------------------------- media


def silent_mp3(seconds: float = 4.0) -> bytes:
    """Valid MPEG-1 Layer III frames (128 kbit/s, 44.1 kHz, mono) with all-zero side
    information, which every decoder plays as silence. Generated, never real audio."""
    header = bytes((0xFF, 0xFB, 0x90, 0xC4))  # sync, MPEG-1 L3, no CRC, 128k, 44.1k, mono
    frame = header + bytes(417 - len(header))
    return frame * max(1, int(seconds * 44100 / 1152))


def write_media(tree: Path) -> list[str]:
    """Synthetic listening audio inside the exported tree (static/listening/*.mp3 is ignored
    by Git, so an export never carries real recordings)."""
    folder = tree / "static" / "listening"
    folder.mkdir(parents=True, exist_ok=True)
    data = silent_mp3()
    written = []
    for section in (1, 2, 3, 4):
        name = f"ielts10_test1_s{section}.mp3"
        (folder / name).write_bytes(data)
        written.append(name)
    return written


# --------------------------------------------------------------------------- environment


class Run(isolated_env.Environment):
    """One PWA-1 temporary root. ``spawn`` starts ``pwa1_child.py`` instead of the D0 child,
    with the same emptied environment, injected config and network guard."""

    def __init__(self, *, ref=None, worktree=False, keep=False, secret=None):
        temp_outside()
        super().__init__(ref=ref, worktree=worktree, keep=keep, secret=secret)
        if inside(self.root, ROOT):
            raise IsolationError("temporary root is inside the checkout")
        self.media = write_media(self.tree)
        self.seed_manifest: dict | None = None
        self.mutation_module: Path | None = None

    def spawn(self, mode: str, *extra: str, db: Path | None = None, port: int | None = None):
        args = [
            sys.executable,
            "-B",
            str(CHILD),
            mode,
            "--tree",
            str(self.tree),
            "--data",
            str(self.data),
            "--db",
            str(db or self.data / "app.sqlite"),
        ]
        for flag in self.flags:
            args += ["--flag", flag]
        if self.mutation and mode == "probe":
            args += ["--mutation", self.mutation]
            if self.mutation_module:
                args += ["--mutation-module", str(self.mutation_module)]
        if port:
            args += ["--port", str(port)]
            self.ports.append(port)
        child = subprocess.Popen(
            [*args, *extra],
            cwd=str(self.tree),
            env=self.child_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,  # Ctrl-C in the operator's terminal reaches the supervisor only
        )
        self.children.append(child)
        return child

    def seed(self) -> dict:
        self.flags = []
        self.run("seed")
        self.seed_manifest = json.loads((self.data / "seed.json").read_text())
        ids = self.ids()
        if len(set(ids.values())) != len(ids) or not all(isinstance(v, int) for v in ids.values()):
            raise IsolationError("seed did not resolve distinct synthetic user ids")
        for key, user in self.seed_manifest["pwa1"]["users"].items():
            if not user["username"].startswith(PREFIX):
                raise IsolationError(f"seeded user {key} is not synthetic")
        return self.seed_manifest

    def ids(self) -> dict:
        users = self.seed_manifest["pwa1"]["users"]
        ids = {key: users[key]["id"] for key in users}
        ids.update({key: self.seed_manifest["users"][key]["id"] for key in ("teacher", "admin", "parent")})
        return ids

    def use_preset(self, preset: str) -> dict:
        values = flag_values(preset, self.ids())
        self.flags = validate_flags(values, self.ids())
        return values

    def secrets(self) -> list[str]:
        """Strings that must never appear in evidence."""
        m = self.seed_manifest or {}
        found = [m.get("password"), m.get("classroom_passcode"), self.secret]
        exam = m.get("mock_exam") or {}
        found.append(exam.get("pincode"))
        for group in (m.get("tasks") or {}).values():
            for task in group.values():
                found += [v for k, v in task.items() if "token" in k]
        for group in ((m.get("pwa1") or {}).get("tasks") or {}).values():
            for task in group.values():
                found += [v for k, v in task.items() if "token" in k]
        for user in ((m.get("pwa1") or {}).get("users") or {}).values():
            if user.get("profile"):
                data = f"ordinary-paper:{user['id']}:{user['profile']}".encode()
                found.append(hmac.new(self.secret.encode(), data, hashlib.sha256).hexdigest()[:32])
        return [s for s in found if isinstance(s, str) and len(s) >= 6]


def _ready_line(child, deadline: float, cancel=None) -> tuple[str | None, str]:
    """Wait for the child's ``READY`` line until ``deadline`` (time.monotonic()).

    Returns (line, "") or (None, reason). A daemon thread does the blocking reads, so the
    deadline, ``cancel`` and signals all take effect while the child is silent. The deadline is
    checked again after a line arrives, so a late READY never counts."""
    lines: queue.Queue = queue.Queue()

    def pump():
        try:
            for raw in iter(child.stdout.readline, ""):
                lines.put(raw)
                if raw.startswith("READY "):
                    return
        except (OSError, ValueError):
            pass
        lines.put(None)

    threading.Thread(target=pump, daemon=True, name="ready-reader").start()
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return None, "no READY before the deadline"
        if cancel is not None and cancel():
            return None, "start cancelled"
        try:
            raw = lines.get(timeout=min(left, 0.1))
        except queue.Empty:
            continue
        if raw is None:
            return None, "the child exited before READY"
        if raw.startswith("READY "):
            if time.monotonic() > deadline:
                return None, "READY arrived after the deadline"
            return raw, ""


class Server:
    """A serving child on a fixed loopback port. Restarting keeps the database, the secret
    and the port, as a real restart of the one production worker would."""

    def __init__(self, run: Run, port: int | None = None):
        self.run, self.port = run, port or isolated_env.free_port()
        self.child = None
        self.ready: dict = {}
        self.preset = None

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self, preset: str, *, duration: float = 0, timeout: float = 90, cancel=None) -> dict:
        """Start one serving child and wait for its READY line, at most ``timeout`` seconds.

        The wait is a real deadline: a reader thread hands lines over and a READY that arrives
        after the deadline is refused, even if the child prints it a moment later. ``cancel``
        (a callable) ends the wait early. Whatever ends the wait other than a valid READY, only
        this child is stopped; a port that is already taken is never touched."""
        if isolated_env.port_open(self.port):
            raise IsolationError(f"port {self.port} is already in use; nothing was stopped")
        self.run.use_preset(preset)
        self.preset = preset
        self.child = self.run.spawn("serve", "--duration", str(duration), port=self.port)
        deadline = time.monotonic() + timeout
        try:
            line, why = _ready_line(self.child, deadline, cancel)
        except BaseException:
            self._discard()
            raise
        if line is None:
            err = self._discard()
            raise IsolationError(f"server did not become ready ({preset}): {why}\n{err}")
        self.ready = json.loads(line[6:])
        db = Path(self.ready["database"]).resolve()
        if not inside(db, self.run.data) or self.ready.get("port") != self.port:
            self.stop()
            raise IsolationError("server is not using this run's temporary database and port")
        return self.ready

    def _discard(self) -> str:
        """Kill this run's own child after a failed start and keep its last error lines."""
        child, self.child = self.child, None
        if child is None:
            return ""
        if child.poll() is None:
            child.kill()
        try:
            _, err = child.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            err = ""
        err = (err or "")[-3000:]
        self.run.collect(child.returncode, err)
        return err

    def stop(self, sig=signal.SIGTERM, timeout: float = 30) -> int:
        if self.child is None:
            return 0
        if self.child.poll() is None:
            self.child.send_signal(sig)
            try:
                self.child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait(timeout=10)
        err = self.child.stderr.read() if self.child.stderr else ""
        for stream in (self.child.stdout, self.child.stderr):
            if stream:
                stream.close()
        self.run.collect(self.child.returncode, err)
        code, self.child = self.child.returncode, None
        deadline = time.monotonic() + 10
        while isolated_env.port_open(self.port) and time.monotonic() < deadline:
            time.sleep(0.1)
        return code

    def restart(self, preset: str) -> dict:
        self.stop()
        return self.start(preset)


def interrupt_on_signals() -> None:
    """SIGTERM and SIGHUP unwind like Ctrl-C, so every ``finally`` (backend, browser, temporary
    root) runs. A supervisor killed without this leaves its backend and browser orphaned."""

    def handler(signum, _frame):
        raise KeyboardInterrupt(f"signal {signum}")

    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, handler)


def wait_port_closed(port: int, seconds: float = 10) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not isolated_env.port_open(port):
            return True
        time.sleep(0.1)
    return not isolated_env.port_open(port)


def port_taken(port: int) -> bool:
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


# --------------------------------------------------------------------------- evidence


def scan_evidence(folder: Path, secrets_: list[str]) -> list[str]:
    """Every file under the evidence folder, checked for login material. Returns findings
    (file and kind only, never the matched value)."""
    # The index says which entry of the list matched (Run.secrets() order); never the value.
    patterns = [(f"secret#{i}", s.encode()) for i, s in enumerate(secrets_)]
    patterns += [("qr-content", b"sp-qr-login:1:"), ("bearer", b"Bearer ey")]
    # Mock exam session tokens are made during the run, so they are matched by shape, plain
    # or percent-encoded (inside practice_return).
    session = re.compile(rb"(?:/|%2F)session(?:/|%2F)[A-Za-z0-9_-]{16,}", re.IGNORECASE)
    findings = []
    for path in sorted(Path(folder).rglob("*")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        for kind, needle in patterns:
            if needle and needle in data:
                findings.append(f"{path.relative_to(folder)}: {kind}")
        if session.search(data):
            findings.append(f"{path.relative_to(folder)}: mock-session-token")
    return findings


def input_manifest(root: Path, *, ref: str | None, worktree: bool, required: list[str]) -> dict:
    """What is under test: commit, mode and, for a working tree, every changed, new or
    deleted file with its SHA-256. A required file that is missing fails here."""
    git = lambda *a: subprocess.run(  # noqa: E731
        ["git", "-C", str(root), *a], capture_output=True, text=True, check=True
    ).stdout
    head = git("rev-parse", "HEAD").strip()
    result = {"head": head, "mode": "worktree" if worktree else "ref"}
    missing = []
    if worktree:
        status = git("status", "--porcelain=v1", "--untracked-files=all").splitlines()
        files = {}
        for line in status:
            path = line[3:].split(" -> ")[-1].strip('"')
            target = root / path
            files[path] = (
                hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else "<deleted>"
            )
        result["changed_files"] = dict(sorted(files.items()))
        for rel in required:
            if not (root / rel).is_file():
                missing.append(rel)
    else:
        commit = git("rev-parse", "--verify", f"{ref}^{{commit}}").strip()
        result["commit"] = commit
        for rel in required:
            probe = subprocess.run(
                ["git", "-C", str(root), "cat-file", "-e", f"{commit}:{rel}"], capture_output=True
            )
            if probe.returncode != 0:
                missing.append(rel)
    result["required"] = required
    result["missing"] = missing
    return result


def remove_tree(path: Path) -> bool:
    shutil.rmtree(path, ignore_errors=True)
    return not Path(path).exists()


def snapshot(root: Path = ROOT) -> dict:
    return checkout_guard.checkout_state(root, hash_files=False)


def compare(before: dict, after: dict) -> list[str]:
    return checkout_guard.compare_states(before, after)


def leftover(marker: str) -> list[int]:
    return checkout_guard.processes_matching(marker)
