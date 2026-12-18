"""W6 D0 compatibility baseline: confirmed main vs the W0-W5 candidate, synthetic data only.

    TMPDIR=<scratch> .venv/bin/python -B docs/reviews/student-practice-w6-20261218/d0/compat_baseline.py \
        [--main 675e942] [--candidate HEAD | --worktree] [--out DIR]

1. ``main`` (default 675e942 = origin/main = merge-base, the newest commit that can be
   confirmed from Git; the commit actually running in production and the mini program
   version actually published are NOT confirmed here, see D0_REPORT.md) seeds one temporary
   SQLite with synthetic rows through its own models.
2. Byte-identical copies of that database are opened by main and by the candidate. The
   candidate's import runs its own schema upgrade on its copy, as a deployment would.
3. ``compat_probe.py`` sends the same requests, in the same order, to each:
   * ``main``            - the baseline,
   * ``candidate``       - W0-W5 with every W5 flag at its production default (off),
   * ``candidate_w5_on`` - desk, install and QR login on, desk list = students w5 and both.
4. Differences main -> candidate are matched against EXPECTED (each with the W0-W5 change
   that causes it). candidate -> candidate_w5_on may differ only for the listed student.
   Anything else is UNEXPECTED. Exit 0: clean; 2: only KNOWN_ISSUE rows (listed, e.g. C1);
   1: anything unexpected, a W5-flag leak or residue.

Each run goes through isolated_env.Environment: temporary roots, empty environment, injected
config, loopback-only network, mocked WeChat, and a residue check (exit 1 on residue).
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import isolated_env  # noqa: E402

PROBE = HERE / "compat_probe.py"
W5_FLAGS = (
    "PRACTICE_DESK_ENABLED=1",
    "PRACTICE_INSTALL_ENABLED=1",
    "PRACTICE_QR_LOGIN_ENABLED=1",
)

# Scenario pattern -> (why it differs from main, W-stage). Every entry was checked against
# the code; see D0_REPORT.md section 2 for the evidence per line.
EXPECTED = {
    "anon.login_page": ("W3 login page redesign (templates/login.html, login-atlas)", "W3"),
    "anon.static_*_json": ("W0 material gate: raw JSON under static material dirs denied", "W0"),
    "*.web.static_reading_json": ("W0 material gate: raw JSON denied to signed-in students too", "W0"),
    "*.mp.bearer_static_reading_json": ("W0 material gate: raw JSON denied with Bearer too", "W0"),
    "anon.reading_paper": ("W0 material gate: anonymous paper page needs sign-in/classroom", "W0"),
    "anon.reading_paper_api": ("W0 material gate: anonymous paper API denied", "W0"),
    "anon.listening_paper_api": ("W0 material gate: anonymous paper API denied", "W0"),
    "anon.reading_tests": ("W0 material gate: anonymous library needs sign-in/classroom", "W0"),
    "anon.listening_tests": ("W0 material gate: anonymous library needs sign-in/classroom", "W0"),
    "anon.practice": ("W0 material gate / practice shell for anonymous visitors", "W0"),
    "anon.root": ("W3 sign-in redirect keeps next / login page shell", "W3"),
    "anon.bad_token_link": ("W0 material gate: invalid task link denied before page renders", "W0"),
    "anon.legacy_*_link": ("W0-W2 token links: page shell + account bar (practice/_account.html)", "W0-W2"),
    "anon.legacy_reading_link_api": ("W1 task-link API answers through the material gate", "W1"),
    "anon.practice_install_manifest": ("W5 install route exists (404 while flag off)", "W5"),
    "classroom.*": ("W0 classroom room: DB-backed grant, rate limit, 180-day cookie retired", "W0"),
    "*.web.login_post": ("W4 web_session.start: redirect target / cookie handling", "W4"),
    "*.web.root": ("W3/W4 practice shell and account include on student pages", "W3"),
    "*.web.today": ("W3 account include on student pages (templates/base.html)", "W3"),
    "*.web.after.today": ("W3 account include on student pages (templates/base.html)", "W3"),
    "*.web.practice": ("W2/W3 practice library shell + account bar", "W2"),
    "*.web.practices": ("W2/W3 practice library shell + account bar", "W2"),
    "*.web.*_tests": ("W2/W3 library pages: account bar, status maps", "W2"),
    "*.web.*_jijing": ("W2/W3 library pages: account bar, status maps", "W2"),
    "*.web.reading_paper": ("W1 paper shell (paper.js / practice_resume.js)", "W1"),
    "*.web.listening_paper": ("W1 paper shell (paper.js / practice_resume.js)", "W1"),
    "*.web.jijing_part": ("W1/W4.1 jijing page: drafts per account/task, paper shell", "W1"),
    "*.web.legacy_*_link": ("W1/W4.2 assignment page shell, rounds, account bar", "W1"),
    "*.web.*_paper_api": ("W0 private()/no-store + W1 round/version fields", "W0-W1"),
    "*.web.*submission": ("W1 rounds: receipts carry round/attempt fields", "W1"),
    "*.web.after.reading_submission": ("W1 rounds: receipts carry round/attempt fields", "W1"),
    "*.web.submit_*": ("W1 rounds/receipts + W4.3 free practice never completes assignments", "W1-W4.3"),
    "*.web.practice_identity": ("W2 practice identity: owner key / no-store", "W2"),
    "*.web.practice_me": ("W2 practice identity: owner key / no-store", "W2"),
    "*.web.practice_tasks": ("W2 practice task list fields / no-store", "W2"),
    "*.web.after.practice_tasks": ("W2 practice task list fields / no-store", "W2"),
    "*.web.practices_today": ("W2 owner filter (practice_student_id)", "W2"),
    "*.web.history": ("W4.3 per-attempt history fields", "W4.3"),
    "*.web.after.history": ("W4.3 per-attempt history fields", "W4.3"),
    "*.web.mock_exams": ("W2 mock review list fields", "W2"),
    "*.web.vocab_*": ("W3 account include on practice pages", "W3"),
    "*.web.desk_library": ("W5 desk API (404 on main, 403/404 for non-participants)", "W5"),
    "*.web.desk_recent": ("W5 desk API (404 on main, 403/404 for non-participants)", "W5"),
    "*.web.install_*": ("W5 install routes (404 while flag off)", "W5"),
    "*.web.logout": ("W4 web_session.end: logout no longer requires login, clears room cookie", "W4"),
    "*.web.after_logout_today": ("W4 web_session.end", "W4"),
    "*.mp.bearer_reading_paper_api": ("W0 material gate: Bearer goes through require_api_user", "W0"),
    "*.mp.reading_cambridge": ("W0/W4.2 mini program Cambridge payload: signed media / no creds", "W0-W4.2"),
    "*.mp.listening_cambridge": ("W0/W4.2 mini program Cambridge payload: signed media / no creds", "W0-W4.2"),
    "*.mp.tasks_today": ("W4 tasks/today adds practice_qr_login capability field", "W4"),
    "*.mp.after.tasks_today": ("W4 tasks/today adds practice_qr_login capability field", "W4"),
    "*.mp.task_*": ("W1/W4.2 task detail: web links relative/no student credentials", "W1-W4.2"),
    "teacher.web.task_*": ("W3.1/W4.1 staff detail pages read-only + preview", "W3.1-W4.1"),
    "teacher.web.opens_student_*_link": ("W4.2-3 staff opening a student link gets read-only preview", "W4.2"),
    "teacher.web.tasks": ("W3.1 teacher preview buttons on task list", "W3.1"),
    "teacher.web.reading_*": ("W2/W3 library shell for staff", "W2"),
    "teacher.web.attempt_history": ("W4.3 per-attempt history fields", "W4.3"),
    "plain.exam.*": ("W2 mock exam pages: signed mock assets / no-store", "W2"),
    "anon.login_wrong_password": ("W3 login page redesign (same template as anon.login_page)", "W3"),
    "*.mp.practice_catalog": ("W0 material gate lists the catalog: private, no-store header", "W0"),
    "*.mp.submit_listening_first": ("W1 receipts: additive attempt_id; round-less submit kept", "W1"),
    "*.mp.resubmit_reading_after_web": ("W1 receipts: additive attempt_id; round-less submit kept", "W1"),
    "teacher.mp.homework_result": ("P0-2 additive blank_count keys (values: see semantic C1)", "W3"),
}
# Value-level checks (compat_probe.Probe.semantic). The web teacher page was changed in the
# same branch to show blanks separately; the published mini program was not.
SEMANTIC_EXPECTED = {
    "teacher.web.attempt_history.first_attempt": (
        "web tasks.html renders wrong + blank separately since 3ee26af",
        "W0-W3",
    ),
}
SEMANTIC_KNOWN_ISSUES = {
    "teacher.mp.*": (
        "C1: wrong_count now excludes unanswered questions; the published mini program "
        "(teacher homework, parent task detail) only renders wrong_count/wrong_details",
        "W0-W3",
    ),
}
# candidate -> candidate_w5_on may differ only here (the listed student's own desk/install).
W5_ON_ALLOWED = ("w5.*", "anon.practice_install_manifest")


def expectation(name):
    for pattern, info in EXPECTED.items():
        if fnmatch.fnmatchcase(name, pattern):
            return pattern, info
    return None, None


def diff(left, right):
    fields = sorted(set(left) | set(right))
    return [f for f in fields if left.get(f) != right.get(f)]


def compare(base, other, allowed=None):
    rows = []
    for name in sorted(set(base) | set(other)):
        a, b = base.get(name, {"missing": True}), other.get(name, {"missing": True})
        if a == b:
            continue
        fields = diff(a, b)
        row = {
            "scenario": name,
            "fields": fields,
            "base": {f: a.get(f) for f in fields if f not in ("json",)},
            "other": {f: b.get(f) for f in fields if f not in ("json",)},
        }
        if "json" in fields:
            ja, jb = a.get("json"), b.get("json")
            if isinstance(ja, dict) and isinstance(jb, dict):
                row["json_keys_removed"] = sorted(set(ja) - set(jb))
                row["json_keys_added"] = sorted(set(jb) - set(ja))
                row["json_literals_changed"] = {
                    k: [ja[k], jb[k]]
                    for k in set(ja) & set(jb)
                    if ja[k] != jb[k] and not isinstance(ja[k], (dict, list))
                }
        if allowed is None:
            pattern, info = expectation(name)
            row["class"] = "EXPECTED" if pattern else "UNEXPECTED"
            row["reason"] = info[0] if info else ""
            row["stage"] = info[1] if info else ""
        else:
            ok = any(fnmatch.fnmatchcase(name, p) for p in allowed)
            row["class"] = "EXPECTED" if ok else "UNEXPECTED"
            row["reason"] = "listed W5 student only" if ok else "non-listed user changed by W5 flags"
        rows.append(row)
    return rows


def run_probe(env, flags, label, manifest, out_dir):
    env.flags = list(flags)
    target = env.data / f"{label}.json"
    env.run("probe", "--probe", str(PROBE), "--out", str(target), "--manifest", str(manifest))
    result = json.loads(target.read_text())
    shutil.copy(target, out_dir / f"compat_{label}.json")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--main", default="675e942")
    parser.add_argument("--candidate", default="HEAD")
    parser.add_argument("--worktree", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    out_dir = args.out or Path(tempfile.mkdtemp(prefix="w6-d0-compat-out-"))
    out_dir.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_urlsafe(32)
    base = cand = None
    residues = {}
    try:
        base = isolated_env.Environment(ref=args.main, secret=secret)
        base.run("seed")
        manifest_path = base.data / "seed.json"
        manifest = json.loads(manifest_path.read_text())
        pristine = base.data / "pristine.sqlite"
        shutil.copy(base.data / "app.sqlite", pristine)
        cand = isolated_env.Environment(ref=args.candidate, worktree=args.worktree, secret=secret)
        shutil.copy(manifest_path, cand.data / "seed.json")
        listed = ",".join(str(manifest["users"][k]["id"]) for k in ("w5", "both"))
        results = {}
        for label, env, flags in (
            ("main", base, ()),
            ("candidate", cand, ()),
            ("candidate_w5_on", cand, (*W5_FLAGS, f"PRACTICE_DESK_USER_IDS={listed}")),
        ):
            shutil.copy(pristine, env.data / "app.sqlite")
            results[label] = run_probe(env, flags, label, env.data / "seed.json", out_dir)
        labels = {"main": base.label, "candidate": cand.label}
    finally:
        for name, env in (("main", base), ("candidate", cand)):
            if env is not None:
                residues[name] = env.close()
    main_vs_candidate = compare(results["main"]["responses"], results["candidate"]["responses"])
    flags_rows = compare(
        results["candidate"]["responses"], results["candidate_w5_on"]["responses"], W5_ON_ALLOWED
    )
    db_rows = {
        k: [results["main"]["db"].get(k), results["candidate"]["db"].get(k)]
        for k in sorted(set(results["main"]["db"]) | set(results["candidate"]["db"]))
        if results["main"]["db"].get(k) != results["candidate"]["db"].get(k)
    }
    db_flags = {
        k: [results["candidate"]["db"].get(k), results["candidate_w5_on"]["db"].get(k)]
        for k in results["candidate"]["db"]
        if results["candidate"]["db"].get(k) != results["candidate_w5_on"]["db"].get(k)
    }
    semantic_rows = []
    sa, sb = results["main"].get("semantic", {}), results["candidate"].get("semantic", {})
    for name in sorted(set(sa) | set(sb)):
        if sa.get(name) == sb.get(name):
            continue
        row = {"scenario": name, "main": sa.get(name), "candidate": sb.get(name)}
        for table, label in ((SEMANTIC_EXPECTED, "EXPECTED"), (SEMANTIC_KNOWN_ISSUES, "KNOWN_ISSUE")):
            hit = next((v for p, v in table.items() if fnmatch.fnmatchcase(name, p)), None)
            if hit:
                row.update({"class": label, "reason": hit[0], "stage": hit[1]})
                break
        else:
            row.update({"class": "UNEXPECTED", "reason": "", "stage": ""})
        semantic_rows.append(row)
    sw = results["candidate_w5_on"].get("semantic", {})
    semantic_flags = sorted(
        k for k in set(sb) | set(sw) if sb.get(k) != sw.get(k) and not k.startswith("w5.")
    )
    summary = {
        "snapshots": labels,
        "scenarios": len(results["main"]["responses"]),
        "identical_main_vs_candidate": len(results["main"]["responses"]) - len(main_vs_candidate),
        "main_vs_candidate_expected": sum(r["class"] == "EXPECTED" for r in main_vs_candidate),
        "main_vs_candidate_unexpected": [r["scenario"] for r in main_vs_candidate if r["class"] != "EXPECTED"],
        "w5_flags_rows": len(flags_rows),
        "w5_flags_unexpected": [r["scenario"] for r in flags_rows if r["class"] != "EXPECTED"],
        "semantic_checked": len(sa),
        "semantic_main_vs_candidate": [
            f"{r['class']}: {r['scenario']}" for r in semantic_rows
        ],
        "semantic_w5_flags_non_listed_changed": semantic_flags,
        "db_main_vs_candidate": db_rows,
        "db_candidate_vs_w5_on": db_flags,
        "residue": residues,
    }
    (out_dir / "compat_diff.json").write_text(
        json.dumps(
            {
                "summary": summary,
                "main_vs_candidate": main_vs_candidate,
                "semantic": semantic_rows,
                "w5_flags": flags_rows,
            },
            ensure_ascii=False,
            indent=1,
            sort_keys=True,
        )
    )
    print(json.dumps(summary, ensure_ascii=False, indent=1, sort_keys=True))
    print(f"evidence: {out_dir}")
    known = [r["scenario"] for r in semantic_rows if r["class"] == "KNOWN_ISSUE"]
    if known:
        print("KNOWN_COMPAT_ISSUES (must be fixed before main): " + ", ".join(known))
    ok = (
        not known
        and not any(r["class"] == "UNEXPECTED" for r in semantic_rows)
        and not semantic_flags
        and not summary["main_vs_candidate_unexpected"]
        and not summary["w5_flags_unexpected"]
        and not db_flags
        and all(r["ok"] for r in residues.values())
    )
    only_known = bool(known) and not any(
        r["class"] == "UNEXPECTED" for r in semantic_rows
    ) and not (
        semantic_flags
        or summary["main_vs_candidate_unexpected"]
        or summary["w5_flags_unexpected"]
        or db_flags
        or not all(r["ok"] for r in residues.values())
    )
    if ok:
        print("W6_D0_COMPAT_OK")
        return 0
    print("W6_D0_COMPAT_KNOWN_ISSUES_ONLY" if only_known else "W6_D0_COMPAT_UNEXPECTED")
    return 2 if only_known else 1


if __name__ == "__main__":
    raise SystemExit(main())
