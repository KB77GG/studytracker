#!/usr/bin/env bash
# Run at repository root with project Python. Only controls should be entirely green on the reviewed version.
set -eu -o pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
python=${PRACTICE_PYTHON:-"$PWD/.venv/bin/python"}
ref=${2:-2f389aa2}
root=$(mktemp -d "${TMPDIR:-/tmp}/sage-review6.XXXXXXXX")
root=$(cd "$root" && pwd -P)
trap 'rm -r -- "$root"' EXIT
case "$1" in
  receipts|baseline)
    pattern='listening|reading|desktop'
    if [[ "$1" == baseline ]]; then ref=f1160de9; pattern='listening|reading'; fi
    git archive "$ref" templates static/js 'tests/*.js' 'tests/*.cjs' | tar -xf - -C "$root"
    cp "$here/review6_delayed_receipts.js" "$root"
    cd "$root"
    HOME="$root" TMPDIR="$root" node --test --test-name-pattern="$pattern" review6_delayed_receipts.js
    ;;
  controls|preflight|dev-controls|recording-and-void)
    test -x "$python"
    git archive "$ref" '*.py' templates static/js static/css docs/reviews/web-practice-release-20261224/README.md docs/reviews/web-mock-exam-release-20261223/README.md 'tests/*.js' 'tests/*.cjs' | tar -xf - -C "$root"
    cp "$here"/review6_*.py "$here/preflight.py" "$root"
    cd "$root"
    run_python() { env -i HOME="$root" TMPDIR="$root" PATH="$PATH" "$python" -IB "$@"; }
    run_python -c "from pathlib import Path; import runpy; runpy.run_path('tests/desktop_exam_fixture.py')['corrections'](Path.cwd())"
    if [[ $1 == dev-controls ]]; then
      run_python docs/reviews/practice-web-batch1-20261126/run_tests.py \
        tests.test_desktop_exam_last_seconds tests.test_mock_exam_last_seconds \
        tests.test_mock_exam_imported_recordings tests.test_check_listening_recordings \
        tests.test_mock_exam_duplicates tests.test_mock_exam_replacement tests.test_mock_exam_replacement_desktop
      exit
    fi
    if [[ $1 == controls ]]; then
      run_python "$here/synthetic_library.py"
      run_python docs/reviews/practice-web-batch1-20261126/run_tests.py \
        tests.test_practice_owner_filter tests.test_practice_student_identity \
        tests.test_teacher_practice_access tests.test_parent_web_practice_report \
        tests.test_parent_stats_route tests.test_practice_task_links_app tests.test_wechat_unreachable \
        tests.test_mock_exam_paper_copy tests.test_exam_integrity_e2e tests.test_mock_exam_last_seconds
      run_python docs/reviews/practice-web-batch1-20261126/run_tests.py \
        tests.test_check_practice_release tests.test_check_mock_exam_release tests.test_audit_practice_task_visibility
      exit
    fi
    if [[ $1 == preflight ]]; then
      run_python docs/reviews/practice-web-batch1-20261126/run_tests.py \
        preflight.Window.test_two_sections preflight.Window.test_no_recent_log \
        preflight.Window.test_no_log preflight.Window.test_no_referrer \
        preflight.Window.test_other_paper_control
      exit
    fi
    run_python docs/reviews/practice-web-batch1-20261126/run_tests.py \
      review6_partial_timing.Replacement.test_incomplete_timing_preserves_original \
      review6_partial_timing.Desktop.test_incomplete_timing_does_not_start \
      review6_duplicate_change.ChangeAndReturn.test_two_writes \
      review6_duplicate_change.ChangeAndReturn.test_two_arrivals_waiting_to_be_written
    ;;
  *) echo "usage: bash timing.sh {baseline|receipts|controls|dev-controls|preflight|recording-and-void} [commit]" >&2; exit 2 ;;
esac
