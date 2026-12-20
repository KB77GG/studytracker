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

import contextlib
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


class Cancelled(IsolationError):
    """A preparation, start or switch ended because the caller asked it to (Ctrl-C, SIGTERM). Every
    child it had started was stopped and its report collected or counted as missing."""


# Stopping one child (PWA-1.2): SIGTERM first, so it can write its outbound report; the child reads its
# stop record at least every few seconds before READY and every pwa1_child.POLL while serving. Only
# after STOP_GRACE seconds is it killed (this run's own child only), and the report then counts as missing.
STOP_GRACE = 30.0
REAP_LIMIT = 10.0  # after SIGKILL
HTTPS_CONFIG_ENV = "PRACTICE_PWA1_HTTPS_CONFIG"
HTTPS_RESULT_ENV = "PRACTICE_PWA1_HTTPS_RESULT"
HTTPS_ENV = (HTTPS_CONFIG_ENV, HTTPS_RESULT_ENV)


def claim_https_environment(environ=None) -> dict:
    """Take the HTTPS test-site inputs out of this process's environment and return them.

    Only ``pwa1.py check`` uses them (its own pre-start check, or the result its outer --ref process
    handed over). Every entry point calls this first, so no ordinary process it starts, Git, the
    dependency probe, Node, a step, a backend or a browser, can inherit a config path or a result."""
    environ = os.environ if environ is None else environ
    return {key: environ.pop(key, None) or None for key in HTTPS_ENV}


STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT)


def spawn_stoppable(cmd, **kwargs) -> subprocess.Popen:
    """Start a pwa1_child with SIGTERM and SIGINT blocked (the mask is inherited across fork and exec;
    this thread's own mask is restored at once). The child unblocks them in StopRequest.install once
    its handler is in place, so a stop sent during its start-up is kept for the handler instead of
    killing the interpreter before it can write its report."""
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
    try:
        return subprocess.Popen(cmd, **kwargs)
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def ordinary_env(base=None, **extra) -> dict:
    """An environment for an ordinary child process: the given one (default: this process's) without
    the HTTPS inputs, plus ``extra``."""
    env = {k: v for k, v in (os.environ if base is None else base).items() if k not in HTTPS_ENV}
    env.update({k: str(v) for k, v in extra.items()})
    return env


def stop_child(child: subprocess.Popen, *, grace: float = STOP_GRACE, sig=signal.SIGTERM):
    """Ask one child of this run to stop, wait at most ``grace`` seconds, then kill it.

    Returns (what happened, interrupt): {"signal", "exit", "forced", "seconds"} measured on the monotonic
    clock, and the KeyboardInterrupt that cut the wait short, if any. A second interrupt while waiting
    kills at once; the caller records the child first and then raises it, so an impatient Ctrl-C never
    leaves the child behind or its missing report uncounted."""
    started = time.monotonic()
    forced, again = False, None
    sent = None
    if child.poll() is None:
        sent = signal.Signals(sig).name
        with contextlib.suppress(ProcessLookupError):
            child.send_signal(sig)
        try:
            child.wait(timeout=max(0.0, grace))
        except subprocess.TimeoutExpired:
            forced = True
        except KeyboardInterrupt as error:
            forced, again = True, error
        if forced and child.poll() is None:
            with contextlib.suppress(ProcessLookupError):
                child.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                child.wait(timeout=REAP_LIMIT)
    result = {"signal": sent, "exit": child.returncode, "forced": forced,
              "seconds": round(time.monotonic() - started, 2)}
    return result, again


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
        self.serve_mutation: str | None = None  # a browser counterexample, applied to serving children only
        self.stops: list[dict] = []  # how each child that had to be stopped ended (stop_child results)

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
        elif self.serve_mutation and mode == "serve":
            args += ["--mutation", self.serve_mutation, "--mutation-module", str(HERE / "pwa1_mutations.py")]
        if port:
            args += ["--port", str(port)]
            self.ports.append(port)
        child = spawn_stoppable(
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

    def seed(self, *, cancel=None, timeout: float = 600, on_spawn=None) -> dict:
        """Seed the temporary database in one child, at most ``timeout`` seconds (monotonic clock).

        ``cancel`` (a callable) is read every 0.2 s: when it answers true, nothing is spawned if no child
        exists yet; otherwise the child is asked to stop, its report is collected, and ``Cancelled`` is
        raised. A timeout or an interrupt stops the child the same way before raising."""
        self.flags = []
        if cancel is not None and cancel():
            raise Cancelled("preparation cancelled before the seed child was started")
        child = self.spawn("seed")
        if on_spawn is not None:
            on_spawn(child)
        deadline = time.monotonic() + timeout
        out = err = ""
        why = None
        try:
            while True:
                try:
                    out, err = child.communicate(timeout=0.2)
                    break
                except subprocess.TimeoutExpired:
                    if cancel is not None and cancel():
                        why = "cancelled"
                    elif time.monotonic() >= deadline:
                        why = "timed out"
                    if why:
                        break
        except BaseException:
            self._stop_and_collect(child, "seed interrupted")
            raise
        if why:
            stopped = self._stop_and_collect(child, f"seed {why}")
            if why == "cancelled":
                raise Cancelled(f"preparation cancelled while seeding (child exit {stopped['exit']}, "
                                f"forced {stopped['forced']})")
            raise IsolationError(f"seed child {why} after {timeout:.0f}s")
        self.collect(child.returncode, err)
        if child.returncode != 0:
            sys.stderr.write((err or "")[-6000:])
            raise SystemExit(f"child seed failed with {child.returncode}")
        self.seed_manifest = json.loads((self.data / "seed.json").read_text())
        ids = self.ids()
        if len(set(ids.values())) != len(ids) or not all(isinstance(v, int) for v in ids.values()):
            raise IsolationError("seed did not resolve distinct synthetic user ids")
        for key, user in self.seed_manifest["pwa1"]["users"].items():
            if not user["username"].startswith(PREFIX):
                raise IsolationError(f"seeded user {key} is not synthetic")
        return self.seed_manifest

    def _stop_and_collect(self, child, why: str, grace: float = STOP_GRACE) -> dict:
        """Stop one child of this run (stop_child), keep its last error lines and its outbound report
        (or count it as missing), and remember how it ended in ``self.stops``."""
        result, again = stop_child(child, grace=grace)
        try:
            _, err = child.communicate(timeout=REAP_LIMIT)
        except (subprocess.TimeoutExpired, ValueError, OSError):
            err = ""
        report = self.collect(child.returncode, (err or "")[-3000:])
        result.update(why=why, report=not report.get("missing"))
        self.stops.append(result)
        if again is not None:
            raise again
        return result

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

    def start(self, preset: str, *, duration: float = 0, timeout: float = 90, cancel=None, on_spawn=None) -> dict:
        """Start one serving child and wait for its READY line, at most ``timeout`` seconds.

        The wait is a real deadline: a reader thread hands lines over and a READY that arrives
        after the deadline is refused, even if the child prints it a moment later. ``cancel``
        (a callable) ends the wait early and raises ``Cancelled``; asked before anything started, no
        child is created at all. Whatever ends the wait other than a valid READY, only this child is
        stopped, first with SIGTERM so it can write its report (``stop_child``); a port that is
        already taken is never touched. ``on_spawn(child)`` runs once the child exists."""
        if isolated_env.port_open(self.port):
            raise IsolationError(f"port {self.port} is already in use; nothing was stopped")
        if cancel is not None and cancel():
            raise Cancelled(f"start cancelled before the backend was started ({preset})")
        self.run.use_preset(preset)
        self.preset = preset
        self.child = self.run.spawn("serve", "--duration", str(duration), port=self.port)
        deadline = time.monotonic() + timeout
        try:
            if on_spawn is not None:
                on_spawn(self.child)
            line, why = _ready_line(self.child, deadline, cancel)
        except BaseException:
            self._discard("start interrupted")
            raise
        if line is None:
            stopped = self._discard(why)
            err = stopped.get("stderr", "")
            if why == "start cancelled":
                raise Cancelled(f"start cancelled ({preset}): backend exit {stopped['exit']}, forced {stopped['forced']}, "
                                f"report {'kept' if stopped.get('report', True) else 'missing'}")
            raise IsolationError(f"server did not become ready ({preset}): {why}\n{err}")
        self.ready = json.loads(line[6:])
        db = Path(self.ready["database"]).resolve()
        if not inside(db, self.run.data) or self.ready.get("port") != self.port:
            self.stop()
            raise IsolationError("server is not using this run's temporary database and port")
        return self.ready

    def _finish(self, child, why: str, grace: float, sig=signal.SIGTERM) -> dict:
        """Stop this run's own child (stop_child), collect its report, record how it ended."""
        result, again = stop_child(child, grace=grace, sig=sig)
        try:
            _, err = child.communicate(timeout=REAP_LIMIT)
        except (subprocess.TimeoutExpired, ValueError, OSError):
            err = ""
        err = (err or "")[-3000:]
        report = self.run.collect(child.returncode, err)
        result.update(why=why, report=not (report or {}).get("missing"))
        stops = getattr(self.run, "stops", None)
        if isinstance(stops, list):
            stops.append(dict(result))
        result["stderr"] = err
        if again is not None:
            raise again
        return result

    def _discard(self, why: str = "start failed", grace: float | None = None) -> dict:
        """Stop this run's own child after a failed or cancelled start: SIGTERM, at most ``grace``
        seconds for its report, then kill. Keeps its last error lines."""
        child, self.child = self.child, None
        if child is None:
            return {"signal": None, "exit": None, "forced": False, "seconds": 0, "stderr": ""}
        return self._finish(child, why, STOP_GRACE if grace is None else grace)

    def stop(self, sig=signal.SIGTERM, timeout: float | None = None) -> int:
        """Planned stop: ``sig``, at most ``timeout`` (default STOP_GRACE) seconds, then kill. Returns the
        child's exit code (negative when it was killed); the port is given 10 s to close."""
        if self.child is None:
            return 0
        child, self.child = self.child, None
        result = self._finish(child, "stop", STOP_GRACE if timeout is None else timeout, sig=sig)
        deadline = time.monotonic() + 10
        while isolated_env.port_open(self.port) and time.monotonic() < deadline:
            time.sleep(0.1)
        return result["exit"]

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
        ["git", "-C", str(root), *a], capture_output=True, text=True, check=True, env=ordinary_env()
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
                ["git", "-C", str(root), "cat-file", "-e", f"{commit}:{rel}"], capture_output=True, env=ordinary_env()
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
