"""Detached lifetime owner. EOF on stdin means the terminal supervisor is gone."""

import contextlib
import json
import os
import re
import select
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB))

import launch
import prepare
import speech
import transport
from probe import Probe


class Cancelled(Exception):
    pass


def emit(event):
    os.write(1, (event + "\n").encode("ascii"))


def client_command(root, hidden):
    flags = ["--lab-hidden", "--mute-audio"] if hidden else []
    return [
        str(prepare.ELECTRON),
        "--enable-sandbox",
        "--disable-background-networking",
        *flags,
        f"--user-data-dir={root}/home/profile",
        str(root / "app"),
    ]


def spawn(command, *, cwd, env=None):
    return subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def stop(child):
    if child is None or child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=1.5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=2)


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((prepare.HOST, 0))
        return sock.getsockname()[1]


class Run:
    def __init__(self, root, mode):
        self.root, self.mode = root, mode
        self.deadline = time.monotonic() + launch.LIMIT
        self.client = self.server = None
        self.restarts = 0

    def tick(self, delay=0):
        if launch.stopping or select.select([0], [], [], delay)[0]:
            raise Cancelled
        if time.monotonic() >= self.deadline:
            raise TimeoutError
        if self.client is not None and self.client.poll() is not None:
            if self.client.returncode or not (self.root / "entered").exists():
                raise RuntimeError
            raise Cancelled

    def job(self, command, **options):
        self.tick()
        child = spawn(command, **options)
        try:
            end = time.monotonic() + (
                12 if command[0] in ("/usr/bin/say", "/usr/bin/afconvert") else 60
            )
            while child.poll() is None:
                self.tick(0.08)
                if time.monotonic() > end:
                    raise TimeoutError
            if child.returncode:
                raise RuntimeError
        finally:
            stop(child)

    def start_service(self):
        self.tick()
        bound = self.root / "bound"
        bound.unlink(missing_ok=True)
        (self.service.data / "outbound.json").unlink(missing_ok=True)
        self.server = spawn(self.service.serve(), cwd=self.service.tree, env=self.service.env)
        end = time.monotonic() + 25
        while not bound.exists():
            self.tick(0.08)
            if self.server.poll() is not None or time.monotonic() >= end:
                raise RuntimeError
        self.probe.ready()
        self.tick()
        if self.server.poll() is not None:
            raise RuntimeError

    def recover(self):
        if self.restarts >= 2:
            raise RuntimeError
        self.restarts += 1
        emit("LAB_RESTARTING")
        stop(self.server)
        self.start_service()
        emit("LAB_RECOVERED")

    def monitor(self):
        end = time.monotonic() + 30
        heartbeat = time.monotonic() + 15
        entered = False
        while True:
            self.tick(0.15)
            now = time.monotonic()
            if self.server.poll() is not None:
                self.recover()
                heartbeat = time.monotonic() + 15
            elif now >= heartbeat:
                try:
                    self.probe.ready()
                except OSError:
                    self.recover()
                heartbeat = time.monotonic() + 15
            if not entered:
                if (self.root / "entered").exists():
                    emit("LAB_READY")
                    entered = True
                elif now > end:
                    raise TimeoutError

    def prepare_service(self, version):
        self.service = prepare.Service(self.root, free_port())
        self.service.seed(self.job)
        self.tick()
        try:
            speech.render(self.service.tree, self.job)
        except (RuntimeError, OSError, subprocess.SubprocessError, TimeoutError):
            emit("VOICE_ERROR")
            raise
        self.ca, leaf = transport.issue(self.root)
        self.probe = Probe(self.service.port, version, self.ca, leaf)
        self.start_service()

    def run(self):
        self.tick()
        version = prepare.preflight()
        emit("LAB_BUILD")
        prepare.build(self.root)
        self.tick()
        emit("LAB_SEED")
        self.prepare_service(version)
        emit("LAB_SERVICE_READY")
        if self.mode == "--check":
            self.probe.check(self.service.data)
            self.tick()
            stop(self.server)
            if self.server.returncode != 0:
                raise RuntimeError
            self.service.audit()
            emit("LAB_CHECK_OK")
            return
        ticket = dict(parent=os.getpid(), labCaPem=self.ca, origin=self.service.origin)
        with (self.root / "approved-origin").open("x") as stream:
            json.dump(ticket, stream)
        self.tick()
        emit("LAB_CLIENT_START")
        command = client_command(self.root, self.mode == "--hidden")
        self.client = spawn(command, cwd=self.root, env=dict(os.environ, TZ="Asia/Shanghai"))
        self.monitor()

    def close(self):
        try:
            stop(self.client)
        finally:
            stop(self.server)


def main(root, mode, lock):
    if (
        os.getsid(0) != os.getpid()
        or mode not in ("manual", "--check", "--hidden")
        or not os.path.samestat(os.fstat(lock), LAB.stat())
        or not re.fullmatch(r"/private/tmp/spd17\.[0-9a-f]{24}", str(root))
        or Path(os.environ["HOME"]) != root / "home"
        or Path(os.environ["TMPDIR"]) != root / "tmp"
    ):
        raise RuntimeError
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, launch.request_stop)
    os.umask(0o077)
    run = Run(root, mode)
    root.mkdir(mode=0o700)
    identity = root.lstat()
    try:
        emit("CREATED")
        (root / "home/profile").mkdir(parents=True)
        (root / "tmp").mkdir()
        with contextlib.suppress(Cancelled):
            run.run()
    finally:
        try:
            run.close()
        finally:
            launch.remove_owned(root, identity)
            if os.getppid() == 1:
                # There is no S to reap straggling helpers. This is our own
                # isolated group, including this guard, after cleanup.
                os.killpg(os.getpgrp(), signal.SIGKILL)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]))
