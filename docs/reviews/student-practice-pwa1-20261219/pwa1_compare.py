"""PWA-1 incremental comparison: 2f3b106 (D1-0, the accepted base) -> candidate.

    TMPDIR=<scratch> .venv/bin/python -B docs/reviews/student-practice-pwa1-20261219/pwa1_compare.py \
        [--base 2f3b106e...] (--worktree | --candidate REF) --out DIR [--mutation NAME]

1. The base tree seeds one temporary SQLite (D0 seed + PWA-1 synthetic accounts) with one run
   secret; the candidate reuses that seed manifest and secret, so both trees see the same ids,
   owner keys, business date and data.
2. For each preset in F0 and F5, every tree opens its own byte-identical copy of that database
   and runs the same probes in the same order: D0's ``compat_probe.py`` (the shapes of every
   ordinary web, classroom, mini program, teacher and mock exam request, the C1 matrix with
   exact values, and a digest of the database after the writes) and ``pwa1_probe.py`` (exact
   values on the pilot surfaces, old-link returns, mini program payloads, link inventories).
3. F0 is compared with F0 and F5 with F5. This comparison has NO allow-list: base and candidate
   must be equal after the probes' own normalisation of random values. Any difference is
   UNEXPECTED. (The D0 rules in compat_rules.py describe main -> W0-W5 and are not reused
   here; the task book forbids pointing them at a new base.)

Exit codes: 0 no difference; 1 an unexpected difference (or residue, or a counterexample was
not caught as expected); 3 the environment could not run the comparison (export, seed or a
probe child failed): never reported as a pass.

``--mutation NAME`` injects one counterexample from pwa1_mutations.py into the candidate only.
The run must then exit 1 with the difference in the scenario that pwa1_mutations.EXPECT names.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pwa1_env as E  # noqa: E402
import pwa1_mutations  # noqa: E402

BASE = "2f3b106eafc90452ce3c8c8827a75ff6a99d3e11"
D0_PROBE = E.D0 / "compat_probe.py"
PWA_PROBE = HERE / "pwa1_probe.py"
PRESETS = ("F0", "F5")


class EnvironmentBlocked(Exception):
    pass


class _Absent:
    def __repr__(self):
        return "<absent>"


ABSENT = _Absent()  # a path one side does not have; never equal to null, "" or "<absent>"


def flatten(value, path):
    """Every node with its path. Containers are nodes too: an object records its sorted keys and
    a list its length, so an empty list, an object that replaced a list, a key that disappeared
    or a list that got shorter are differences even where no leaf below them differs."""
    if isinstance(value, dict):
        yield path, ("<object>", tuple(sorted(value)))
        for key in sorted(value):
            yield from flatten(value[key], f"{path}.{key}")
    elif isinstance(value, list):
        yield path, ("<array>", len(value))
        for index, item in enumerate(value):
            yield from flatten(item, f"{path}[{index}]")
    else:
        yield path, value


def short(value) -> str:
    if value is ABSENT:
        return "<absent>"
    if isinstance(value, tuple) and value and value[0] == "<object>":
        text = "{" + ", ".join(value[1]) + "}"
    elif isinstance(value, tuple) and value and value[0] == "<array>":
        text = f"[{value[1]} items]"
    else:
        text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 120 else text[:117] + "..."


def differences(base: dict, cand: dict, prefix: str) -> list[dict]:
    """Every node that differs (value, type, container kind, keys or length), with its path."""
    fa, fb = dict(flatten(base, prefix)), dict(flatten(cand, prefix))
    out = []
    for path in sorted(set(fa) | set(fb)):
        a, b = fa.get(path, ABSENT), fb.get(path, ABSENT)
        if a is ABSENT or b is ABSENT or a != b or type(a) is not type(b):
            out.append({"path": path, "base": short(a), "candidate": short(b)})
    return out


def scenario(path: str) -> str:
    # compat_probe.responses.<name>.field / compat_probe.c1.<case>... / pwa1_probe.<name>...
    parts = path.split(".")
    if parts[0] == "compat_probe" and len(parts) > 2:
        return ".".join(parts[:3]) if parts[1] != "responses" else "compat_probe." + parts[2].split("[")[0]
    return ".".join(parts[:4]) if parts[0] == "pwa1_probe" else ".".join(parts[:2])


def probe(run: E.Run, preset: str, pristine: Path, out: Path, label: str) -> dict:
    shutil.copy(pristine, run.data / "app.sqlite")
    run.use_preset(preset)
    target = run.data / f"{label}-{preset}.json"
    try:
        run.run("probe", "--probe", str(D0_PROBE), "--probe", str(PWA_PROBE), "--out", str(target),
                "--manifest", str(run.data / "seed.json"), timeout=900)
    except SystemExit as error:
        raise EnvironmentBlocked(f"{label} {preset} probe child failed: {error}") from None
    result = json.loads(target.read_text())
    (out / f"{label}-{preset}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
    return result


def collect(base_ref, cand_ref, worktree, mutation, out: Path, base_results=None) -> tuple[dict, dict, dict]:
    secret = secrets.token_urlsafe(32)
    base = cand = None
    results, residues = {"base": base_results or {}, "candidate": {}}, {}
    try:
        try:
            base = E.Run(ref=base_ref, secret=secret)
            base.seed()
            cand = E.Run(ref=cand_ref, worktree=worktree, secret=secret)
        except SystemExit as error:
            raise EnvironmentBlocked(f"export or seed failed: {error}") from None
        pristine = out.parent / f".{out.name}-pristine.sqlite"
        shutil.copy(base.data / "app.sqlite", pristine)
        shutil.copy(base.data / "seed.json", cand.data / "seed.json")
        cand.seed_manifest = base.seed_manifest
        if mutation:
            cand.mutation = mutation
            cand.mutation_module = HERE / "pwa1_mutations.py"
        try:
            for preset in PRESETS:
                if preset not in results["base"]:
                    results["base"][preset] = probe(base, preset, pristine, out, "base")
                results["candidate"][preset] = probe(cand, preset, pristine, out, "candidate")
        finally:
            pristine.unlink(missing_ok=True)
        secrets_ = sorted(set(base.secrets() + [secret]))
    finally:
        for name, run in (("base", base), ("candidate", cand)):
            if run is not None:
                residues[name] = run.close()
    return results, residues, {"secrets": secrets_, "base_label": base.label, "candidate_label": cand.label}


def evaluate(results: dict, residues: dict) -> dict:
    report = {"presets": {}, "unexpected": 0, "residue_ok": all(r.get("ok") for r in residues.values())}
    for preset in PRESETS:
        diffs = differences(results["base"][preset], results["candidate"][preset], "")
        for d in diffs:
            d["path"] = d["path"].lstrip(".")
            d["scenario"] = scenario(d["path"])
        by = {}
        for d in diffs:
            by.setdefault(d["scenario"], []).append(d)
        report["presets"][preset] = {"unexpected": len(by), "scenarios": by}
        report["unexpected"] += len(by)
    return report


def judge(report: dict, mutation: str | None) -> tuple[int, str]:
    if not report["residue_ok"]:
        return 1, "RESIDUE"
    if not mutation:
        return (0, "PWA1_COMPARE_CLEAN") if report["unexpected"] == 0 else (1, "PWA1_COMPARE_UNEXPECTED")
    preset, pattern = pwa1_mutations.EXPECT[mutation]
    caught = [s for s in report["presets"][preset]["scenarios"] if re.search(pattern, s)]
    if report["unexpected"] and caught:
        return 1, f"PWA1_COUNTEREXAMPLE_CAUGHT {mutation} in {preset}: {caught[0]}"
    if report["unexpected"]:
        return 3, f"PWA1_COUNTEREXAMPLE_WRONG_REASON {mutation}: differences elsewhere, none matching {pattern}"
    return 3, f"PWA1_COUNTEREXAMPLE_MISSED {mutation}"


def write_report(out: Path, report: dict, verdict: str, labels: dict) -> None:
    lines = [f"# PWA-1 comparison {labels.get('base_label')} -> {labels.get('candidate_label')}", "", verdict, ""]
    for preset, data in report["presets"].items():
        lines.append(f"## {preset} vs {preset}: {data['unexpected']} scenario(s) differ")
        for name, items in sorted(data["scenarios"].items()):
            lines.append(f"- UNEXPECTED `{name}`")
            for d in items[:6]:
                lines.append(f"  - `{d['path']}`: {d['base']} -> {d['candidate']}")
        lines.append("")
    (out / "compare.md").write_text("\n".join(lines))
    (out / "compare.json").write_text(json.dumps({"verdict": verdict, **report}, ensure_ascii=False, indent=1))


def compare(args, base_results=None) -> tuple[int, str, dict]:
    out = E.fresh_output(args.out)
    try:
        results, residues, meta = collect(args.base, args.candidate, args.worktree, args.mutation, out, base_results)
    except EnvironmentBlocked as error:
        verdict = f"PWA1_COMPARE_BLOCKED {error}"
        (out / "compare.md").write_text(verdict + "\n")
        return 3, verdict, {}
    report = evaluate(results, residues)
    code, verdict = judge(report, args.mutation)
    write_report(out, report, verdict, meta)
    findings = E.scan_evidence(out, meta["secrets"])
    if findings:
        code, verdict = 1, verdict + f" | EVIDENCE_LEAK {findings}"
    return code, verdict, results["base"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default=BASE)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--worktree", action="store_true")
    group.add_argument("--candidate")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mutation", choices=sorted(pwa1_mutations.MUTATIONS))
    args = parser.parse_args(argv)
    E.interrupt_on_signals()
    code, verdict, _ = compare(args)
    print(verdict)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
