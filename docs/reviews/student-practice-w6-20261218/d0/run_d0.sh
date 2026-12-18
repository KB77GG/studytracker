#!/usr/bin/env bash
# W6 D0 reproduction: every PASS item in D0_REPORT.md, synthetic data only.
#
#   TMPDIR=<scratch dir> bash docs/reviews/student-practice-w6-20261218/d0/run_d0.sh [EVIDENCE_DIR]
#
# Temporary SQLite, injected config, loopback-only network, mocked WeChat. Never reads .env,
# app.db, a real account, key or domain; writes only under TMPDIR / EVIDENCE_DIR. The last
# step proves the checkout (tracked, untracked and ignored files) is unchanged.
set -u
cd "$(git rev-parse --show-toplevel)"
PY=${PRACTICE_PYTHON:-.venv/bin/python}
D0=docs/reviews/student-practice-w6-20261218/d0
RUN=docs/reviews/practice-web-batch1-20261126/run_tests.py
OUT=${1:-$(mktemp -d "${TMPDIR:-/tmp}/w6-d0-evidence-XXXXXX")}
mkdir -p "$OUT"
export PYTHONDONTWRITEBYTECODE=1
failed=0
snapshot() {
  git status --porcelain=v1 --untracked-files=all --ignored=matching
  for f in app.db .env; do [ -e "$f" ] && sha256sum "$f" && stat -c '%n %s %Y' "$f"; done
  git rev-parse HEAD
}
step() {  # step NAME EXPECTED_RC COMMAND...
  local name=$1 want=$2
  shift 2
  "$@" >"$OUT/$name.log" 2>&1
  local rc=$?
  if [ "$rc" = "$want" ]; then echo "PASS $name (rc=$rc)"; else echo "FAIL $name (rc=$rc, want $want)"; failed=1; fi
}
snapshot >"$OUT/repo_before.txt"
echo "head $(git rev-parse --short HEAD), evidence $OUT"

step isolated_env_selfcheck_worktree 0 "$PY" -B "$D0/isolated_env.py" selfcheck --worktree
step isolated_env_selfcheck_main 0 "$PY" -B "$D0/isolated_env.py" selfcheck --ref 675e942
# 2 = only KNOWN_ISSUE rows (C1); becomes 0 once C1 is fixed, then change the expectation.
step compat_main_vs_candidate 2 "$PY" -B "$D0/compat_baseline.py" --worktree --out "$OUT/compat"
step d0_new_tests 0 "$PY" -B "$RUN" \
  tests.test_practice_channel_isolation_app \
  tests.test_practice_cross_device_rounds_app \
  tests.test_practice_install_gaps_app
step w0_w5_related_tests 0 "$PY" -B "$RUN" \
  tests.test_practice_install_app tests.test_miniprogram_web_practice \
  tests.test_practice_qr_login_app tests.test_cambridge_self_practice_app \
  tests.test_jijing_draft_scope_app tests.test_jijing_attempt_history_app \
  tests.test_practice_student_identity tests.test_practice_owner_filter \
  tests.test_study_desk_recent tests.test_mock_exam_runtime_routes \
  tests.test_practice_vocabulary_review_routes tests.test_staff_task_preview_app \
  tests.test_practice_task_links_app tests.test_parent_report_links_app
step client_js_tests 0 node --test tests/test_practice_qr_login_client.js \
  tests/test_practice_center_identity.js tests/test_jijing_page_drafts.js
# Mutations must be caught (non-zero exit).
step mutation_naive_desktop_list 1 env PYTHONPATH="$D0/mutations" "$PY" -B "$RUN" mut_channel_naive
step mutation_spoofed_desktop_header 1 env PYTHONPATH="$D0/mutations" "$PY" -B "$RUN" mut_channel_marker

snapshot >"$OUT/repo_after.txt"
if cmp -s "$OUT/repo_before.txt" "$OUT/repo_after.txt"; then
  echo "PASS checkout_unchanged"
else
  echo "FAIL checkout_unchanged"; diff "$OUT/repo_before.txt" "$OUT/repo_after.txt" | head; failed=1
fi
grep -h "PRIVATE_CONFIG_OK\|^Ran \|^OK\|^FAILED" "$OUT"/d0_new_tests.log "$OUT"/w0_w5_related_tests.log
grep -h "W6_D0_\|KNOWN_COMPAT" "$OUT"/*.log
[ "$failed" = 0 ] && echo "W6_D0_ALL_PASS" || echo "W6_D0_SOME_FAILED"
exit $failed
