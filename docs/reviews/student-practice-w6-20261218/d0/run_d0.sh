#!/usr/bin/env bash
# W6 D0 / D0.1 one-shot reproduction, synthetic data only. Linux and macOS (bash 3.2).
#
#   TMPDIR=<scratch dir> bash docs/reviews/student-practice-w6-20261218/d0/run_d0.sh [EVIDENCE_DIR]
#
# Temporary SQLite, injected config, loopback-only network, mocked WeChat. Never reads .env,
# app.db, a real account, key or domain. Nothing runs inside the checkout:
#   * isolated_env / compat_baseline export the code into their own temporary roots;
#   * the unittest, node and mutation steps run in ONE exported sandbox tree
#     ($WORK/tree, HOME and TMPDIR inside $WORK) that is deleted at the end. Product code
#     that writes next to itself at import (api/tts.py and api/azure_tts.py create
#     static/tts_cache/ and static/azure_tts_cache/) writes there; the sandbox report lists it.
# The checkout is snapshotted before and after by checkout_guard.py: every path except .git
# (empty directories, ignored files, sizes, mtimes, SHA-256 of every file) plus HEAD, status,
# stash and worktrees. Any difference fails the run; nothing is excluded or ignored.
set -u
ROOT=$(git rev-parse --show-toplevel) || exit 1
cd "$ROOT" || exit 1
PY=${PRACTICE_PYTHON:-$ROOT/.venv/bin/python}
case $PY in
  /*) ;;
  */*) PY=$ROOT/$PY ;;
  *) PY=$(command -v "$PY") ;;
esac
NODE=${PRACTICE_NODE:-node}
D0=docs/reviews/student-practice-w6-20261218/d0
RUN=docs/reviews/practice-web-batch1-20261126/run_tests.py
GUARD=$D0/checkout_guard.py
OUT=${1:-$(mktemp -d "${TMPDIR:-/tmp}/w6-d0-evidence-XXXXXX")}
mkdir -p "$OUT" && OUT=$(cd "$OUT" && pwd -P)
"$PY" -B "$GUARD" outside --root "$ROOT" "$OUT" || exit 1
WORK=$(mktemp -d "${TMPDIR:-/tmp}/w6-d0-sandbox-XXXXXX") && WORK=$(cd "$WORK" && pwd -P)
export PYTHONDONTWRITEBYTECODE=1
failed=0

step() {  # step NAME EXPECTED_RC COMMAND...   (runs from the checkout root, read-only use)
  local name=$1 want=$2
  shift 2
  "$@" >"$OUT/$name.log" 2>&1
  local rc=$?
  if [ "$rc" = "$want" ]; then echo "PASS $name (rc=$rc)"; else echo "FAIL $name (rc=$rc, want $want)"; failed=1; fi
}
sandboxed() {  # COMMAND... inside the exported sandbox tree, with its own HOME and TMPDIR
  (cd "$WORK/tree" && HOME="$WORK/home" TMPDIR="$WORK/tmp" "$@")
}
must_log() {  # must_log NAME FILE PATTERN : the step's log must contain PATTERN (grep -E)
  if grep -Eq -- "$3" "$2"; then echo "PASS $1"; else echo "FAIL $1 (missing: $3)"; failed=1; fi
}

"$PY" -B "$GUARD" snapshot --root "$ROOT" --out "$OUT/checkout_before.json" || exit 1
echo "head $(git rev-parse --short HEAD), evidence $OUT"
mkdir "$WORK/home" "$WORK/tmp"
"$PY" -B "$GUARD" export --worktree --source "$ROOT" --dest "$WORK/tree" >"$OUT/sandbox_label.txt" || exit 1
"$PY" -B "$GUARD" snapshot --fast --root "$WORK/tree" --out "$OUT/sandbox_before.json" >/dev/null || exit 1

step portability_lint 0 "$PY" -B "$GUARD" portability "$D0/isolated_env.py" "$D0/compat_baseline.py" \
  "$D0/compat_probe.py" "$D0/compat_rules.py" "$D0/run_d0.sh" "$D0/mutations/mut_channel_naive.py" \
  "$D0/mutations/mut_channel_marker.py" "$D0/mutations/compat_mutations.py" \
  "$D0/mutations/c1_fix_preview.py" "$D0/mutations/mut_c1_fix_preview.py"
step isolated_env_selfcheck_worktree 0 "$PY" -B "$D0/isolated_env.py" selfcheck --worktree
step isolated_env_selfcheck_main 0 "$PY" -B "$D0/isolated_env.py" selfcheck --ref 675e942
# 2 = only KNOWN_ISSUE rows (C1); becomes 0 once C1 is fixed, then change the expectation.
step compat_main_vs_candidate 2 "$PY" -B "$D0/compat_baseline.py" --worktree --out "$OUT/compat"
# Exactly these known issues, nothing more (all are C1, see C1_FIX_PROPOSAL.md):
must_log compat_c1_is_the_only_known "$OUT/compat_main_vs_candidate.log" \
  '^KNOWN_COMPAT_ISSUES \(must be fixed before main\): semantic teacher\.mp\.homework_result\.attempt_history\.first_attempt, c1 blank, c1 listening_mixed, c1 mixed, c1 redo$'
# Counterexamples: each one alone must turn the result into 1 (unexpected), although C1 is
# still present in the same run; the log must name the scenario that caught it.
step counterexample_web_submit_500 1 "$PY" -B "$D0/compat_baseline.py" --worktree \
  --mutation web_submit_500 --out "$OUT/cx_web_submit_500"
must_log counterexample_web_submit_500_caught "$OUT/counterexample_web_submit_500.log" \
  '^UNEXPECTED response [a-z0-9]+\.web\.submit_reading_assignment_legacy_page: status 200 -> 500'
step counterexample_mp_today_drops_tasks 1 "$PY" -B "$D0/compat_baseline.py" --worktree \
  --mutation mp_today_drops_tasks --out "$OUT/cx_mp_today_drops_tasks"
must_log counterexample_mp_today_drops_tasks_caught "$OUT/counterexample_mp_today_drops_tasks.log" \
  '^UNEXPECTED response [a-z0-9]+\.mp\.tasks_today: json- \$\.tasks'
step counterexample_teacher_total_plus_one 1 "$PY" -B "$D0/compat_baseline.py" --worktree \
  --mutation teacher_total_plus_one --out "$OUT/cx_teacher_total_plus_one"
must_log counterexample_teacher_total_plus_one_caught "$OUT/counterexample_teacher_total_plus_one.log" \
  '^UNEXPECTED (semantic|c1) [^:]+: value~ [^ ]*total_count: 13 -> 14'
step counterexample_reading_submission_plus_one 1 "$PY" -B "$D0/compat_baseline.py" --worktree \
  --mutation reading_submission_plus_one --out "$OUT/cx_reading_submission_plus_one"
must_log counterexample_reading_submission_plus_one_caught "$OUT/counterexample_reading_submission_plus_one.log" \
  '^UNEXPECTED db count:reading_test_submission: db~ \$: [0-9]+ -> [0-9]+'
# C1_PRESENT: the C1 values themselves are still in the candidate of that run (checked per
# case, even where the injected fault also touches that response and makes it UNEXPECTED).
for cx in web_submit_500 mp_today_drops_tasks teacher_total_plus_one reading_submission_plus_one; do
  for case in blank listening_mixed mixed redo; do
    must_log "counterexample_${cx}_with_c1_${case}_present" "$OUT/counterexample_$cx.log" "^C1_PRESENT ${case}\$"
  done
done
# The proposed C1 fix (C1_FIX_PROPOSAL.md), patched in for this run only: the baseline must be
# clean (0) once the fix and its listed rule additions are in.
step c1_fix_preview_compat 0 "$PY" -B "$D0/compat_baseline.py" --worktree \
  --mutation c1_fix_preview --out "$OUT/c1_fix_preview"

step d0_new_tests 0 sandboxed "$PY" -B "$RUN" \
  tests.test_practice_channel_isolation_app \
  tests.test_practice_cross_device_rounds_app \
  tests.test_practice_install_gaps_app \
  tests.test_practice_c1_legacy_contract_app
must_log c1_contract_expected_failures "$OUT/d0_new_tests.log" "^OK \(skipped=[0-9]+, expected failures=4\)$"
# Same C1 tests with the proposed fix patched in: the 4 expected failures must turn into
# unexpected successes (so the markers cannot outlive the fix), nothing else may fail.
step c1_fix_preview_tests 1 sandboxed env PYTHONPATH="$D0/mutations" "$PY" -B "$RUN" mut_c1_fix_preview
must_log c1_fix_preview_flips_exactly_the_c1_markers "$OUT/c1_fix_preview_tests.log" \
  "^FAILED \(unexpected successes=4\)$"
step w0_w5_related_tests 0 sandboxed "$PY" -B "$RUN" \
  tests.test_practice_install_app tests.test_miniprogram_web_practice \
  tests.test_practice_qr_login_app tests.test_cambridge_self_practice_app \
  tests.test_jijing_draft_scope_app tests.test_jijing_attempt_history_app \
  tests.test_practice_student_identity tests.test_practice_owner_filter \
  tests.test_study_desk_recent tests.test_mock_exam_runtime_routes \
  tests.test_practice_vocabulary_review_routes tests.test_staff_task_preview_app \
  tests.test_practice_task_links_app tests.test_parent_report_links_app
step client_js_tests 0 sandboxed "$NODE" --test tests/test_practice_qr_login_client.js \
  tests/test_practice_center_identity.js tests/test_jijing_page_drafts.js
# Channel mutations must be caught (non-zero exit).
step mutation_naive_desktop_list 1 sandboxed env PYTHONPATH="$D0/mutations" "$PY" -B "$RUN" mut_channel_naive
step mutation_spoofed_desktop_header 1 sandboxed env PYTHONPATH="$D0/mutations" "$PY" -B "$RUN" mut_channel_marker

"$PY" -B "$GUARD" sandbox-report --before "$OUT/sandbox_before.json" --root "$WORK/tree" >"$OUT/sandbox_side_effects.txt"
echo "sandbox side effects (deleted with the sandbox, never in the checkout):"
sed 's/^/  /' "$OUT/sandbox_side_effects.txt"
step no_leftover_processes 0 "$PY" -B "$GUARD" processes --marker "$WORK"
rm -rf "$WORK"
if [ -e "$WORK" ]; then echo "FAIL sandbox_removed"; failed=1; else echo "PASS sandbox_removed"; fi
"$PY" -B "$GUARD" snapshot --root "$ROOT" --out "$OUT/checkout_after.json" >/dev/null
step checkout_unchanged 0 "$PY" -B "$GUARD" compare "$OUT/checkout_before.json" "$OUT/checkout_after.json"
sed 's/^/  /' "$OUT/checkout_unchanged.log" | head -20

grep -h "PRIVATE_CONFIG_OK\|^Ran \|^OK\|^FAILED" "$OUT"/d0_new_tests.log "$OUT"/w0_w5_related_tests.log
grep -h "W6_D0_\|KNOWN_COMPAT" "$OUT"/*.log
if [ "$failed" = 0 ]; then echo "W6_D0_ALL_PASS"; else echo "W6_D0_SOME_FAILED"; fi
exit $failed
