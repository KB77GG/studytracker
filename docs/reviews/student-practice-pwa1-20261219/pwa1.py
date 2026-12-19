"""PWA-1 isolated pilot runner (synthetic data, temporary SQLite, loopback, mocked WeChat).

    P=<python 3.13>  # e.g. .venv/bin/python
    $P -B docs/reviews/student-practice-pwa1-20261219/pwa1.py selfcheck --out <new dir outside the checkout>
    $P -B .../pwa1.py serve --profile install --duration 1800 --out <new dir> [--port 8765]
    $P -B .../pwa1.py switch --out <serve dir> --profile off       # from a second terminal
    $P -B .../pwa1.py check --worktree --out <new dir>             # or: check --ref <commit>

selfcheck  isolation proof before anything else: export, seed, readiness on the temporary
           database, simulated WeChat sign-in, normal stop, killed child, a start that fails
           half way, timed exit, Ctrl-C of ``serve``, fresh identities per run, residue, and
           the HTTPS pre-start refusals. Prints PWA1_SELFCHECK_OK.
serve      manual re-verification only, in the foreground: one isolated backend on a fixed
           loopback port with profile off | desk | install | qr (= F0 | F2 | F3 | F5). Writes
           OPERATOR.md and status.json (no credentials) to --out; credentials are shown only
           on an interactive terminal. Stops at --duration or on Ctrl-C, then checks residue.
           Never installs anything on the system.
switch     asks a running ``serve`` to restart its backend with another preset (same port,
           database and secret), e.g. to rehearse revoking the pilot (F6-revoke-a, F6-all-off).
check      everything the local machine must pass: selfcheck, the original D0/D1-0
           acceptance (run_d0.sh), PWA-1 server tests, Chromium (and WebKit when present)
           browser cases, the 2f3b106 -> candidate comparison in F0 and F5, the counterexamples,
           cleanup and an evidence scan. Exit 0 and PWA1_LOCAL_PASS only when all of it passed;
           1 test failure, 2 environment blocked (or interrupted, or --skip), 3 cleanup or
           evidence failure. Device rows and a missing HTTPS test site or WebKit stay 待验 and
           are listed; they are never counted as passed. Details: pwa1_check.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("selfcheck")
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--ref", default=None)
    v = sub.add_parser("serve")
    v.add_argument("--profile", choices=("off", "desk", "install", "qr"), required=True)
    v.add_argument("--duration", type=float, required=True, help="seconds; the backend stops by itself")
    v.add_argument("--out", type=Path, required=True)
    v.add_argument("--port", type=int, help="explicit loopback port (refused if busy)")
    v.add_argument("--ref", default=None, help="serve a commit instead of the working tree")
    w = sub.add_parser("switch")
    w.add_argument("--out", type=Path, required=True)
    w.add_argument("--profile", required=True, help="off|desk|install|qr or a preset such as F6-revoke-a")
    c = sub.add_parser("check")
    mode = c.add_mutually_exclusive_group(required=True)
    mode.add_argument("--worktree", action="store_true")
    mode.add_argument("--ref")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--skip", action="append", default=[], help="debug only: never yields PWA1_LOCAL_PASS")
    c.add_argument("--require-webkit", action="store_true",
                   help="WebKit that cannot launch blocks the run (rc 2) instead of staying 待验")
    b = sub.add_parser("browser", help="browser cases only, against the working tree (development)")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--engine", choices=("chromium", "webkit"), default="chromium")
    b.add_argument("--only", default="", help="comma-separated case prefixes")
    args = parser.parse_args(argv)
    if args.command == "selfcheck":
        import pwa1_selfcheck

        return pwa1_selfcheck.run(args.out, ref=args.ref)
    if args.command in ("serve", "switch"):
        import pwa1_serve

        return pwa1_serve.serve(args) if args.command == "serve" else pwa1_serve.switch(args)
    if args.command == "browser":
        import pwa1_browser

        return pwa1_browser.standalone(args)
    import pwa1_check

    return pwa1_check.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
