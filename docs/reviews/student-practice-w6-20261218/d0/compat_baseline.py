"""W6 D0.1 compatibility baseline: confirmed main vs the W0-W5 candidate, synthetic data only.

    TMPDIR=<scratch> .venv/bin/python -B docs/reviews/student-practice-w6-20261218/d0/compat_baseline.py \
        [--main 675e942] [--candidate HEAD | --worktree] [--out DIR] [--mutation NAME]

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
4. Every difference is cut into atomic changes and each change must be listed, exactly, by a
   rule in ``compat_rules.py`` (D0.1; D0 matched scenario names only):
   * responses: ``status 200 -> 403``, ``location ...``, ``no_store ...``, ``title``, ``forms``,
     ``json+ / json- / json~ <path>`` with the exact type or literal on both sides, a whole
     replaced JSON body by its exact content (or hash), ``html markup changed`` only where a
     rule names it. A change no rule lists is UNEXPECTED, whatever the scenario is called.
   * semantic values and the C1 matrix: exact values. Since the D1-0 fix a C1 case is
     EXPECTED only where the candidate equals ``c1_fix_model(main)``: main's values unchanged
     plus exactly the documented additive keys, computed from the raw answers the probe sent.
   * database (exact rows read with main's columns: tasks, reading / listening submissions
     with scores, answers and per-question results, attempt snapshots, every table count):
     any main -> candidate difference without an exact DB rule is UNEXPECTED.
   * candidate -> candidate_w5_on: only the listed students' rows, by exact rule.
   Exit 0: clean; 2: only KNOWN_ISSUE rows (a SEMANTIC rule of that class; none is left
   since C1 was fixed in D1-0); 1: anything unexpected, a W5-flag leak, residue, or the C1
   defect back (``C1_PRESENT``).
5. ``--mutation NAME`` injects one counterexample (mutations/compat_mutations.py) into the
   candidate's child process only, to prove that the run then exits 1.

Each run goes through isolated_env.Environment: temporary roots, empty environment, injected
config, loopback-only network, mocked WeChat, and a residue check (exit 1 on residue).
"""

from __future__ import annotations

import argparse
import copy
import fnmatch
import hashlib
import json
import re
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compat_probe as probe  # noqa: E402  (stdlib only at import: the C1 inputs)
import compat_rules as rules  # noqa: E402
import isolated_env  # noqa: E402

PROBE = HERE / "compat_probe.py"
W5_FLAGS = (
    "PRACTICE_DESK_ENABLED=1",
    "PRACTICE_INSTALL_ENABLED=1",
    "PRACTICE_QR_LOGIN_ENABLED=1",
)
SCALAR_FIELDS = ("status", "type", "location", "no_store", "title", "forms", "exception", "found", "missing")


# --------------------------------------------------------------------------- atomic changes


def fmt(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def flatten(value, path="$", indexed=False):
    """Leaves of a JSON tree. Shapes keep one list element (``[]``); values keep every index."""
    if isinstance(value, dict):
        if not value:
            yield path, {}
        for key in sorted(value):
            yield from flatten(value[key], f"{path}.{key}", indexed)
    elif isinstance(value, list):
        if not value:
            yield path, []
            return
        items = enumerate(value) if indexed else [(None, value[0])]
        for index, item in items:
            yield from flatten(item, f"{path}[{'' if index is None else index}]", indexed)
    else:
        yield path, value


def body_sig(value) -> str:
    leaves = list(flatten(value))
    if len(leaves) <= 8:
        return "{" + ", ".join(f"{p}={fmt(v)}" for p, v in leaves) + "}"
    return "sha:" + hashlib.sha256(fmt(value).encode()).hexdigest()[:12]


def path_changes(a, b, *, indexed: bool, prefix="json") -> list[str]:
    fa, fb = dict(flatten(a, indexed=indexed)), dict(flatten(b, indexed=indexed))
    out = []
    for path in sorted(set(fa) | set(fb)):
        if path not in fa:
            out.append(f"{prefix}+ {path}: {fmt(fb[path])}")
        elif path not in fb:
            out.append(f"{prefix}- {path}: {fmt(fa[path])}")
        elif fa[path] != fb[path] or type(fa[path]) is not type(fb[path]):
            out.append(f"{prefix}~ {path}: {fmt(fa[path])} -> {fmt(fb[path])}")
    return out


def atomic(a: dict, b: dict) -> list[str]:
    changes = []
    for field in SCALAR_FIELDS:
        if a.get(field) != b.get(field):
            changes.append(f"{field} {fmt(a.get(field))} -> {fmt(b.get(field))}")
    if a.get("tags") != b.get("tags"):
        changes.append("html markup changed")
    if "json" in a or "json" in b:
        ja, jb = a.get("json", "<absent>"), b.get("json", "<absent>")
        if ja != jb:
            replaced = a.get("status") != b.get("status") or not (isinstance(ja, dict) and isinstance(jb, dict))
            if replaced:
                changes.append(f"json body {body_sig(ja)} -> {body_sig(jb)}")
            else:
                changes.extend(path_changes(ja, jb, indexed=False))
    return changes


STUDENT_KEYS = ("plain", "w5", "desktop")


def generic(name: str) -> str:
    """``plain.web.today`` -> ``student.web.today``: rules are written once for the three
    probed students (identical seeds); every other part of the name is matched exactly."""
    head, _, rest = name.partition(".")
    return f"student.{rest}" if head in STUDENT_KEYS else name


def find_rule(table, name):
    for rule in table:
        if rule["scenario"] in (name, generic(name)) or fnmatch.fnmatchcase(name, rule["scenario"]):
            return rule
    return None


def classify(base: dict, other: dict, table: list[dict], used: dict) -> list[dict]:
    """One row per differing scenario. EXPECTED only if a rule matches the scenario and lists
    every one of its atomic changes."""
    rows = []
    for name in sorted(set(base) | set(other)):
        a, b = base.get(name, {"missing": True}), other.get(name, {"missing": True})
        if a == b:
            continue
        changes = atomic(a, b)
        rule = find_rule(table, name)
        allowed = set(rule["changes"]) if rule else set()
        unexplained = [c for c in changes if c not in allowed]
        if rule:
            used.setdefault(rule["scenario"], set()).update(c for c in changes if c in allowed)
        rows.append(
            {
                "scenario": name,
                "changes": changes,
                "rule": rule["scenario"] if rule else None,
                "reason": rule["reason"] if rule else "",
                "stage": rule["stage"] if rule else "",
                "class": "EXPECTED" if rule and not unexplained else "UNEXPECTED",
                "unexplained": unexplained,
            }
        )
    return rows


def stale_rule_items(table, used) -> dict:
    stale = {}
    for rule in table:
        unused = sorted(set(rule["changes"]) - used.get(rule["scenario"], set()))
        if unused:
            stale[rule["scenario"]] = unused
    return stale


# --------------------------------------------------------------------------- semantic + C1


def classify_values(main: dict, cand: dict, table: dict) -> list[dict]:
    """Exact-value rule per name: {name: {"class", "reason", "stage", "changes": [...]}}."""
    rows = []
    for name in sorted(set(main) | set(cand)):
        if main.get(name) == cand.get(name):
            continue
        changes = path_changes(main.get(name), cand.get(name), indexed=True, prefix="value")
        rule = table.get(name)
        unexplained = [c for c in changes if not rule or c not in rule["changes"]]
        rows.append(
            {
                "scenario": name,
                "changes": changes,
                "class": rule["class"] if rule and not unexplained else "UNEXPECTED",
                "reason": rule["reason"] if rule else "",
                "stage": rule["stage"] if rule else "",
                "unexplained": unexplained,
            }
        )
    return rows


def _blank_marks(details) -> int:
    return sum(int(d.get("marks") or 1) for d in details or [] if d.get("student_answer") == "未作答")


def c1_defect_model(case: dict) -> dict:
    """What the C1 defect (D0.1, fixed in D1-0) did to main's output, kept to detect it coming
    back (``C1_PRESENT``; the case is then UNEXPECTED):

    * every attempt summary (``_attempt_summary``: has ``is_first`` and no ``kind``) got
      ``blank_count`` = marks of its unanswered questions and ``wrong_count`` minus that;
    * every detailed attempt (``build_detailed_attempt_history``) numbered its details
      (``order``), turned unanswered ones into ``status: blank`` / ``未作答`` and moved them from
      ``wrong_details`` to ``blank_details``.

    Unanswered = main's own wrong detail with ``student_answer == "未作答"``: the defect keyed
    on that, so its model does too. Everything else stays exactly as main returns it."""
    out = copy.deepcopy(case)
    teacher = (out.get("teacher_result") or [None, {}])[1] or {}
    blanks = {}
    for attempt in ((teacher.get("attempt_history") or {}).get("attempts")) or []:
        blanks[attempt.get("attempt_number")] = _blank_marks(attempt.get("wrong_details"))

    def visit(node):
        if isinstance(node, dict):
            if "is_first" in node and "kind" not in node and "wrong_count" in node:
                blank = blanks.get(node.get("attempt_number"), 0)
                if "wrong_details" in node:
                    details = node["wrong_details"]
                    blank = _blank_marks(details)
                    for index, detail in enumerate(details):
                        detail["order"] = index
                        if detail.get("student_answer") == "未作答":
                            detail.update(status="blank", status_label="未作答")
                    node["blank_details"] = [d for d in details if d.get("status") == "blank"]
                    node["wrong_details"] = [d for d in details if d.get("status") != "blank"]
                node["blank_count"] = blank
                node["wrong_count"] = max(0, node["wrong_count"] - blank)
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    for key in ("teacher_result", "teacher_list", "parent_detail"):
        if out.get(key):
            visit(out[key][1])
    return out


def _raw_blank(value) -> bool:
    """The oracle's own definition of unanswered: nothing sent, or only whitespace. Written
    here, not imported from the code under test, and never read from display text."""
    return not str(value if value is not None else "").strip()


def c1_blank_units(case_name: str) -> dict:
    """{attempt_number: {question numbers of an unanswered unit: its marks}} from the raw
    answers compat_probe.C1_CASES sends. Reading passage 2 = Q14-26, one mark each; listening
    section 2 = Q11-20, where Q11-12 is one choose-two unit worth 2 (answered when either id
    holds a non-blank value, as the grader reads it)."""
    kind, rounds = probe.C1_CASES[case_name]
    if kind == "reading":
        ids, units = probe.READING_IDS, [((n,), 1) for n in range(14, 27)]
    else:
        ids, units = probe.LISTENING_IDS, [((11, 12), 2), *(((n,), 1) for n in range(13, 21))]
    return {
        number: {nums: marks for nums, marks in units if all(_raw_blank(answers.get(ids[n])) for n in nums)}
        for number, answers in enumerate(rounds, start=1)
    }


def _detail_numbers(detail) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", str(detail.get("question_label") or "")))


def c1_fix_model(case_name: str, case: dict) -> dict:
    """Main's output after the D1-0 fix, exactly (C1_FIX_PROPOSAL.md):

    * main's values unchanged: wrong_count (unanswered included), wrong_details (unanswered
      included, question order), every detail field, the legacy teacher attempt rows;
    * every attempt summary gains ``blank_count`` (marks of its unanswered units) and
      ``answered_wrong_count`` = wrong_count - blank_count;
    * every detailed attempt gains, per wrong detail, ``order`` (0-based, as listed) and
      ``is_blank``, plus ``blank_details`` = the unanswered details again, each a copy with
      ``status: blank`` / ``status_label: 未作答``.

    Unanswered comes from the raw answers sent (``c1_blank_units``), never from
    ``student_answer``: a typed 未作答 is an answer."""
    out = copy.deepcopy(case)
    blank_units = c1_blank_units(case_name)

    def visit(node):
        if isinstance(node, dict):
            if "is_first" in node and "kind" not in node and "wrong_count" in node:
                units = blank_units.get(node.get("attempt_number"), {})
                blank = sum(units.values())
                node["blank_count"] = blank
                node["answered_wrong_count"] = max(0, node["wrong_count"] - blank)
                if "wrong_details" in node:
                    for index, detail in enumerate(node["wrong_details"]):
                        detail["order"] = index
                        detail["is_blank"] = _detail_numbers(detail) in units and not detail.get("awarded")
                    node["blank_details"] = [
                        {**d, "status": "blank", "status_label": "未作答"} for d in node["wrong_details"] if d["is_blank"]
                    ]
                return
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    for key in ("teacher_result", "teacher_list", "parent_detail"):
        if out.get(key):
            visit(out[key][1])
    return out


def classify_c1(main: dict, cand: dict) -> list[dict]:
    """EXPECTED only where the candidate is exactly ``c1_fix_model(main)``; anything else,
    the C1 defect included, is UNEXPECTED."""
    rows = []
    for case in sorted(set(main) | set(cand)):
        a, b = main.get(case), cand.get(case)
        fixed = c1_fix_model(case, a) if a and case in probe.C1_CASES else None
        delta = path_changes(a, b, indexed=True, prefix="value")
        if fixed is not None and b == fixed:
            row = {"case": case, "class": "EXPECTED", "reason": rules.C1_FIX_REASON, "changes": delta}
        else:
            row = {
                "case": case,
                "class": "UNEXPECTED",
                "changes": delta,
                "unexplained": path_changes(fixed, b, indexed=True, prefix="value") or ["(no C1 model)"],
            }
        row["c1_present"] = c1_present(a, b, c1_defect_model(a) if a else None)
        row["c1_fix_present"] = c1_fix_present(a, b, fixed)
        rows.append(row)
    return rows


def c1_present(main_case, cand_case, model) -> bool:
    """True when every value the C1 defect changes (main -> c1_defect_model(main)) is in the
    candidate, i.e. the defect is back (even next to an injected fault in the same response)."""
    if not main_case or not cand_case or model is None:
        return False
    c1_delta = {c for c in path_changes(main_case, model, indexed=True, prefix="value") if not c.startswith("value+ ")}
    return bool(c1_delta) and c1_delta <= set(path_changes(main_case, cand_case, indexed=True, prefix="value"))


def c1_fix_present(main_case, cand_case, fixed) -> bool:
    """True when every value the fix adds (main -> c1_fix_model(main)) is in the candidate.

    Lets a counterexample run prove that the fixed C1 values were there next to the injected
    fault, even when the fault touches the same response and the case is UNEXPECTED."""
    if not main_case or not cand_case or fixed is None:
        return False
    fix_delta = set(path_changes(main_case, fixed, indexed=True, prefix="value"))
    return bool(fix_delta) and fix_delta <= set(path_changes(main_case, cand_case, indexed=True, prefix="value"))


# --------------------------------------------------------------------------- database


def classify_db(main: dict, cand: dict, table: dict, new_tables: set) -> list[dict]:
    rows = []
    for key in sorted(set(main) | set(cand)):
        a, b = main.get(key, "<absent>"), cand.get(key, "<absent>")
        if a == b:
            continue
        if key not in main and key.startswith("count:") and key[6:] in new_tables:
            continue  # a table the candidate adds (listed exactly in compat_rules.NEW_TABLES)
        changes = path_changes(a, b, indexed=True, prefix="db")
        rule = table.get(key)
        unexplained = [c for c in changes if not rule or c not in rule["changes"]]
        rows.append(
            {
                "key": key,
                "changes": changes,
                "class": "EXPECTED" if rule and not unexplained else "UNEXPECTED",
                "reason": rule["reason"] if rule else "",
                "unexplained": unexplained,
            }
        )
    return rows


# --------------------------------------------------------------------------- driver


def run_probe(env, flags, label, manifest, out_dir):
    env.flags = list(flags)
    target = env.data / f"{label}.json"
    env.run("probe", "--probe", str(PROBE), "--out", str(target), "--manifest", str(manifest))
    result = json.loads(target.read_text())
    shutil.copy(target, out_dir / f"compat_{label}.json")
    return result


def collect(args, out_dir):
    secret = secrets.token_urlsafe(32)
    base = cand = None
    residues, results = {}, {}
    try:
        base = isolated_env.Environment(ref=args.main, secret=secret)
        base.run("seed")
        manifest_path = base.data / "seed.json"
        manifest = json.loads(manifest_path.read_text())
        pristine = base.data / "pristine.sqlite"
        shutil.copy(base.data / "app.sqlite", pristine)
        cand = isolated_env.Environment(ref=args.candidate, worktree=args.worktree, secret=secret)
        cand.mutation = args.mutation
        shutil.copy(manifest_path, cand.data / "seed.json")
        listed = ",".join(str(manifest["users"][k]["id"]) for k in ("w5", "both"))
        for label, env, flags in (
            ("main", base, ()),
            ("candidate", cand, ()),
            ("candidate_w5_on", cand, (*W5_FLAGS, f"PRACTICE_DESK_USER_IDS={listed}")),
        ):
            shutil.copy(pristine, env.data / "app.sqlite")
            results[label] = run_probe(env, flags, label, env.data / "seed.json", out_dir)
        labels = {"main": base.label, "candidate": cand.label, "mutation": args.mutation}
    finally:
        for name, env in (("main", base), ("candidate", cand)):
            if env is not None:
                residues[name] = env.close()
    return results, labels, residues


def evaluate(results, labels, residues):
    main, cand, w5on = results["main"], results["candidate"], results["candidate_w5_on"]
    used, used_w5 = {}, {}
    table = rules.RESPONSES
    responses = classify(main["responses"], cand["responses"], table, used)
    flags = classify(cand["responses"], w5on["responses"], rules.W5_ON_RESPONSES, used_w5)
    semantic = classify_values(main.get("semantic", {}), cand.get("semantic", {}), rules.SEMANTIC)
    semantic_flags = [
        r for r in classify_values(cand.get("semantic", {}), w5on.get("semantic", {}), rules.W5_ON_SEMANTIC)
        if r["class"] == "UNEXPECTED"
    ]
    c1 = classify_c1(main.get("c1", {}), cand.get("c1", {}))
    db = classify_db(main["db"], cand["db"], rules.DB, rules.NEW_TABLES)
    db_flags = classify_db(cand["db"], w5on["db"], rules.W5_ON_DB, set())
    unexpected = []
    for section, rows, key in (
        ("response", responses, "scenario"),
        ("w5_flags", flags, "scenario"),
        ("semantic", semantic, "scenario"),
        ("w5_flags_semantic", semantic_flags, "scenario"),
        ("c1", c1, "case"),
        ("db", db, "key"),
        ("w5_flags_db", db_flags, "key"),
    ):
        for row in rows:
            if row["class"] == "UNEXPECTED":
                for change in row.get("unexplained") or row.get("changes") or ["(no detail)"]:
                    unexpected.append(f"UNEXPECTED {section} {row[key]}: {change}")
    known = [f"KNOWN_ISSUE semantic {r['scenario']}" for r in semantic if r["class"] == "KNOWN_ISSUE"]
    known += [f"KNOWN_ISSUE c1 {r['case']}" for r in c1 if r["class"] == "KNOWN_ISSUE"]
    c1_present_cases = sorted(r["case"] for r in c1 if r.get("c1_present"))
    c1_fix_present_cases = sorted(r["case"] for r in c1 if r.get("c1_fix_present"))
    residue_ok = all(r["ok"] for r in residues.values()) and set(residues) == {"main", "candidate"}
    if not residue_ok:
        unexpected.append("UNEXPECTED residue: see summary.residue")
    summary = {
        "snapshots": labels,
        "scenarios": len(main["responses"]),
        "identical_main_vs_candidate": len(main["responses"]) - len(responses),
        "main_vs_candidate_expected": sum(r["class"] == "EXPECTED" for r in responses),
        "main_vs_candidate_unexpected": sorted({r["scenario"] for r in responses if r["class"] != "EXPECTED"}),
        "atomic_changes_checked": sum(len(r["changes"]) for r in responses),
        "w5_flags_rows": len(flags),
        "w5_flags_unexpected": sorted({r["scenario"] for r in flags if r["class"] != "EXPECTED"}),
        "semantic_checked": len(main.get("semantic", {})),
        "semantic_rows": [f"{r['class']}: {r['scenario']}" for r in semantic],
        "c1_cases": {r["case"]: r["class"] for r in c1},
        "c1_present": c1_present_cases,
        "c1_fix_present": c1_fix_present_cases,
        "db_keys_checked": len(main["db"]),
        "db_main_vs_candidate": [f"{r['class']}: {r['key']}" for r in db],
        "db_candidate_vs_w5_on": [f"{r['class']}: {r['key']}" for r in db_flags],
        "stale_rule_items": stale_rule_items(table, used),
        "stale_w5_rule_items": stale_rule_items(rules.W5_ON_RESPONSES, used_w5),
        "residue": residues,
    }
    detail = {
        "summary": summary,
        "main_vs_candidate": responses,
        "semantic": semantic,
        "c1": c1,
        "db": db,
        "w5_flags": flags,
        "w5_flags_db": db_flags,
        "unexpected": unexpected,
        "known": known,
    }
    return detail, unexpected, known


def draft_rules(detail):
    """Group the observed changes by scenario, for a human to audit into compat_rules.py."""
    drafts = {}
    for row in detail["main_vs_candidate"]:
        drafts.setdefault(generic(row["scenario"]), set()).update(row["changes"])
    return {k: sorted(v) for k, v in sorted(drafts.items())}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--main", default="675e942")
    parser.add_argument("--candidate", default="HEAD")
    parser.add_argument("--worktree", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--mutation", help="counterexample from mutations/compat_mutations.py")
    parser.add_argument("--draft-rules", action="store_true", help="also write rules_draft.json")
    parser.add_argument("--reevaluate", type=Path, help="rule authoring only: re-judge saved results")
    args = parser.parse_args(argv)
    out_dir = args.out or Path(tempfile.mkdtemp(prefix="w6-d0-compat-out-"))
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.reevaluate:  # never a verdict: residue is unknown, so the exit code is at least 1
        results = {k: json.loads((args.reevaluate / f"compat_{k}.json").read_text()) for k in ("main", "candidate", "candidate_w5_on")}
        labels = {"reevaluated": str(args.reevaluate), "mutation": args.mutation}
        residues = {"main": {"ok": False}, "candidate": {"ok": False}}
    else:
        results, labels, residues = collect(args, out_dir)
    detail, unexpected, known = evaluate(results, labels, residues)
    (out_dir / "compat_diff.json").write_text(json.dumps(detail, ensure_ascii=False, indent=1, sort_keys=True))
    if args.draft_rules:
        (out_dir / "rules_draft.json").write_text(json.dumps(draft_rules(detail), ensure_ascii=False, indent=1))
    print(json.dumps(detail["summary"], ensure_ascii=False, indent=1, sort_keys=True))
    print(f"evidence: {out_dir}")
    for line in known:
        print(line)
    for case in detail["summary"]["c1_present"]:
        print(f"C1_PRESENT {case}")
    for case in detail["summary"]["c1_fix_present"]:
        print(f"C1_FIX_PRESENT {case}")
    for line in unexpected:  # all of them: run_d0.sh greps this log for the line that must be there
        print(line)
    if known:
        print("KNOWN_COMPAT_ISSUES (must be fixed before main): " + ", ".join(k.split(" ", 1)[1] for k in known))
    if unexpected:
        print(f"W6_D0_COMPAT_UNEXPECTED ({len(unexpected)} unexplained changes)")
        return 1
    if known:
        print("W6_D0_COMPAT_KNOWN_ISSUES_ONLY")
        return 2
    print("W6_D0_COMPAT_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
