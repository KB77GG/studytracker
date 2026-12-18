#!/bin/bash
# Only local synthetic checks. Run via bash, with the repository's existing dependencies.
set -euo pipefail
cd "$(dirname "$0")/../../.."
H=docs/reviews/student-practice-w5-20261218
P=${PRACTICE_PYTHON:-"$PWD/.venv/bin/python"}
RUN=docs/reviews/practice-web-batch1-20261126/run_tests.py
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
E=(env -i PATH="$PATH" HOME="$HOME" TMPDIR="$T" LANG=en_US.UTF-8 TZ=UTC)
if [[ -n "${PLAYWRIGHT_BROWSERS_PATH:-}" ]]; then
  E+=(PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH")
fi
B=("${E[@]}" NODE_PATH="${NODE_PATH:-$PWD/node_modules}" "$P" -B)

run_install_checks() {
  "${B[@]}" "$RUN" tests.test_practice_install_app
  for browser in chrome webkit; do
    "${B[@]}" "$H/run.py" w5 --browser "$browser"
  done
  "${B[@]}" "$H/run.py" install
}

run_prior_checks() {
  for browser in chrome webkit; do
    "${B[@]}" "$H/run.py" w43 --browser "$browser"
    "${B[@]}" "$H/run.py" compat --browser "$browser"
  done
  for suite in w41 w42 upgrade; do
    "${B[@]}" "$H/run.py" "$suite"
  done
}

run_regression_checks() {
  "${B[@]}" "$RUN" \
    tests.test_exam_integrity_service tests.test_exam_integrity_routes \
    tests.test_exam_integrity_adversarial tests.test_exam_integrity_e2e \
    tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes
  "${B[@]}" "$RUN" \
    tests.test_reading_study_app \
    tests.test_reading_study_tasks_app \
    tests.test_reading_study_task_ownership \
    tests.test_practice_task_links_app \
    tests.test_staff_task_preview_app \
    tests.test_jijing_draft_scope_app \
    tests.test_jijing_self_practice_app \
    tests.test_parent_report_links_app \
    tests.test_cambridge_self_practice_app \
    tests.test_jijing_attempt_history_app \
    tests.test_practice_qr_login_app \
    tests.test_exam_sprint_store \
    tests.test_practice_history \
    tests.test_role_attempt_history \
    tests.test_cambridge_review_delivery \
    tests.test_listening_test_index_workspace \
    tests.test_reading_test_index_workspace \
    tests.test_mock_exam_template_isolation \
    tests.test_mock_exam_review \
    tests.test_mock_exam_review_workflow \
    tests.test_mock_exam_student_review \
    tests.test_mock_exam_runtime \
    tests.test_mock_exam_runtime_routes \
    tests.test_study_desk_recent \
    tests.test_practice_owner_filter
  "${B[@]}" "$RUN" \
    tests.test_practice_center_batch1 \
    tests.test_reading_study \
    tests.test_practice_navigation \
    tests.test_practice_navigation_routes \
    tests.test_practice_navigation_batch2 \
    tests.test_auth_entry_pages \
    tests.test_practice_workspace_regression \
    tests.test_practice_portal_catalog_grouping \
    tests.test_practice_catalog \
    tests.test_reading_practice_layout \
    tests.test_classroom_passcode_app \
    tests.test_practice_vocabulary_tasks \
    tests.test_practice_vocabulary_routes \
    tests.test_practice_vocabulary_review_routes \
    tests.test_miniprogram_vocabulary_learning \
    tests.test_mock_sprint_creation \
    tests.test_exam_sprint_assignments \
    tests.test_exam_sprint_student
  "${E[@]}" node --test --test-reporter=tap \
    tests/test_jijing_page_drafts.js \
    tests/test_practice_qr_login_client.js \
    tests/test_cambridge_task_lock_client.js \
    tests/test_practice_task_lists.js \
    tests/test_practice_shell.js \
    tests/test_mock_exam_review_frames.js \
    tests/test_practice_redo.js
  "${E[@]}" node --test --test-reporter=tap \
    tests/test_practice_vocabulary_core.js \
    tests/test_practice_vocabulary_timing.js \
    tests/test_practice_vocabulary_answer_contracts.js \
    tests/test_practice_vocabulary_review_client.js \
    tests/test_mock_review_paper.js \
    tests/test_mock_sprint_picker.js \
    tests/test_exam_sprint_assignment_picker.js
}

case "${1:-all}" in
  portable)
    echo "Local Python/Node regression and database rollback only. Browser and install checks excluded."
    "${B[@]}" "$RUN" tests.test_practice_install_app
    run_regression_checks
    "${B[@]}" "$H/run.py" upgrade
    ;;
  w5) run_install_checks ;;
  prior) run_prior_checks ;;
  regression) run_regression_checks ;;
  all) run_install_checks; run_regression_checks; run_prior_checks ;;
  *) echo "Usage: bash $H/check.sh [portable|w5|prior|regression|all]" >&2; exit 2 ;;
esac
echo "PASS ${1:-all}"
