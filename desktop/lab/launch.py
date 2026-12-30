"""Foreground process. Only this process ever talks to the operator's terminal."""

import contextlib
import ctypes
import errno
import fcntl
import json
import os
import secrets
import select
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent
LIMIT = 3600
MESSAGES = {
    "LAB_START": "正在检查本机隔离环境…",
    "LAB_BUILD": "正在准备预编译客户端…",
    "LAB_SEED": "正在生成本次合成练习…",
    "LAB_SERVICE_READY": "本机 HTTPS 服务已通过预检。",
    "LAB_CLIENT_START": "正在打开内测客户端…",
    "LAB_READY": "登录页已响应。请保留终端，按 ⌘Q 结束内测。",
    "LAB_RESTARTING": "本机服务中断，正在恢复。请先不要重复提交。",
    "LAB_RECOVERED": "本机服务已恢复。请在应用内手动重试，提交前先核对成绩。",
    "LAB_CHECK_OK": "已验证合成登录、阅读、听力、词汇和退出。",
    "LAB_STOPPED": "本次内测已结束，临时目录已清理。",
    "LAB_BUSY": "已有内测正在运行或清理中。请先退出原应用并稍候。",
    "LAB_ERROR": "内测异常中止，请等待清理后重新打开。",
}
FAILURES = {
    "VOICE_ERROR": "无法生成听力朗读。请核对本机已有的 Daniel 英音、say 和 afconvert。",
    "LAB_START": "请核对 Apple 芯片、内测目录完整性和临时目录权限。",
    "LAB_BUILD": "请检查临时空间和预编译客户端，必要时重新复制整个目录。",
    "LAB_SEED": "请检查临时目录可用空间及合成服务，必要时重新复制整个目录。",
    "LAB_SERVICE_READY": "本机 HTTPS 自检未完成，请检查临时回环连接和合成材料。",
    "LAB_CLIENT_START": "未能打开内测登录页，请检查本机 Electron 后重开。",
    "LAB_RESTARTING": "本机服务未能恢复，请重新打开内测。",
}
stopping = 0


def request_stop(sig, _frame):
    global stopping
    stopping = sig


def report(event, message=None):
    try:
        os.write(1, f"{event} {message or MESSAGES[event]}\n".encode())
    except OSError:
        request_stop(signal.SIGHUP, None)


def interactive():
    return (
        all(os.isatty(fd) for fd in (0, 1, 2))
        and len({os.fstat(fd).st_rdev for fd in (0, 1, 2)}) == 1
        and os.tcgetpgrp(0) == os.getpgrp()
    )


def show_login(root):
    if not interactive():
        raise RuntimeError
    seed = json.loads((root / "w6-d0-env-lab/data/seed.json").read_bytes())
    name = seed["pwa1"]["users"]["b"]["username"]
    with open("/dev/tty", "w", encoding="utf-8") as tty:
        tty.write(
            f"最长 60 分钟，退出应用即清空临时数据。请勿分享或使用真实账号。\n账号  {name}\n口令  {seed['password']}\n"
        )


def remove_owned(root, identity):
    if not os.path.lexists(root):
        return
    current = root.lstat()
    if (
        identity is None
        or not os.path.samestat(identity, current)
        or not stat.S_ISDIR(current.st_mode)
        or current.st_uid != os.getuid()
    ):
        raise RuntimeError
    shutil.rmtree(root)


def exited(child):
    # Keep the session leader unreaped until the last group signal. A reused
    # PID, a file on disk or somebody else's process listing is never a target.
    flags = os.WEXITED | os.WNOHANG | os.WNOWAIT
    if hasattr(os, "waitid"):
        return os.waitid(os.P_PID, child.pid, flags) is not None
    # The portable macOS CPython 3.12 lacks os.waitid. Use the same Darwin
    # syscall, not Popen.poll() (which reaps the leader). siginfo_t starts
    # with int si_signo. A nonblocking call with no event leaves it zero.
    waitid = ctypes.CDLL(None, use_errno=True).waitid
    waitid.argtypes = (ctypes.c_int, ctypes.c_uint, ctypes.c_void_p, ctypes.c_int)
    waitid.restype = ctypes.c_int
    info = (ctypes.c_int * 256)()
    while waitid(os.P_PID, child.pid, info, flags):
        err = ctypes.get_errno()
        if err != errno.EINTR:
            raise OSError(err, os.strerror(err))
    return info[0] == signal.SIGCHLD


def supervise(mode, lock):
    root = Path("/private/tmp") / ("spd17." + secrets.token_hex(12))
    child = subprocess.Popen(
        [sys.executable, "-IB", LAB / "guard.py", root, mode, str(lock)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=dict(os.environ, HOME=str(root / "home"), TMPDIR=str(root / "tmp")),
        cwd=LAB.parents[1],
        start_new_session=True,
        pass_fds=(lock,),
        bufsize=0,
    )
    identity = None
    stage = "LAB_START"
    overall = time.monotonic() + LIMIT + 10
    end = time.monotonic() + 180
    poller = select.poll()
    poller.register(child.stdout, select.POLLIN)
    # A reader may go away long after our last line, when no write would raise EPIPE.
    poller.register(1, 0)
    try:
        while True:
            if stopping and not child.stdin.closed:
                child.stdin.close()
                end = min(end, time.monotonic() + 8)
            if time.monotonic() >= end:
                raise TimeoutError
            if not poller.poll(100):
                if exited(child):
                    break
                continue
            if any(fd == 1 for fd, _ in poller.poll(0)):
                request_stop(signal.SIGHUP, None)
                poller.unregister(1)
            if not select.select([child.stdout], [], [], 0)[0]:
                continue
            record = child.stdout.readline(64).decode("ascii").strip()
            if not record:
                break
            if record == "CREATED":
                identity = root.lstat()
                report(stage)
            elif record == "VOICE_ERROR":
                stage = record
            elif record in MESSAGES:
                stage = record
                report(stage)
                if stage == "LAB_READY" and not stopping:
                    end = overall
                    if mode == "manual":
                        show_login(root)
            else:
                raise RuntimeError
    finally:
        child.stdin.close()
        child.stdout.close()
        deadline = time.monotonic() + 6
        while not exited(child) and time.monotonic() < deadline:
            time.sleep(0.05)
        # G and all jobs share this fresh session. Also catches an unexpected
        # death of G itself and residual Chromium helpers after a client crash.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(child.pid, signal.SIGKILL)
        code = child.wait(timeout=4)
        remove_owned(root, identity)
    if code and not stopping:
        report("LAB_ERROR", FAILURES.get(stage))
    report("LAB_STOPPED")
    return 128 + stopping if stopping else (1 if code else 0)


def main(args):
    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, request_stop)
    if args not in ([], ["--hidden"], ["--check"]):
        report("LAB_ERROR", "请选择双击启动、--check 或 --hidden。")
        return 2
    if not args and not interactive():
        report("LAB_ERROR", "请从本机交互终端或访达双击启动，非交互自检请用 --check。")
        return 2
    lock = os.open(LAB, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            report("LAB_BUSY")
            return 3
        return supervise(args[0] if args else "manual", lock)
    finally:
        os.close(lock)


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except Exception:
        report("LAB_ERROR", "启动或回收失败，请核对内测目录、依赖和临时目录权限。")
        raise SystemExit(1) from None
