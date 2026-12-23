#!/usr/bin/env bash
set -euo pipefail
umask 077
suite=$(cd "$(dirname "$0")" && pwd -P)
: "${P:?provide absolute Python path}"
test -x "$P"
K=$(mktemp -d "${TMPDIR:-/tmp}/sage-readonly.XXXXXXXX")
K=$(cd "$K" && pwd -P)
trap 'rm -r -- "$K"' EXIT
mkdir "$K"/{tree,home,tmp}
git archive c03a0c42 -- docs/reviews/web-mock-exam-release-20261223/README.md app.py models.py 'models_*.py' dictation_answers.py dictation_numeric.py practice_tables.py toefl_practice.py 'api/*.py' 'services/*.py' 'templates/*.html' 'static/js/*.js' 'static/css/*.css' 'tests/*.py' 'tests/*.js' .github/workflows/ci.yml 'static/reading_tests/*.json' 'static/listening_tests/*.json' 'static/reading_jijing/*.json' 'static/writing_tests/*.json' 'data/cambridge_content_corrections/*.json' 'static/listening/ielts10_test1_s*.json' data/listening_audio_timeline_overrides.json scripts/build_reading_test_practice.py scripts/create_exam_integrity_tables.py scripts/check_mock_exam_release.py scripts/create_mock_exam_paper_tables.py docs/reviews/practice-web-batch1-20261126/run_tests.py |tar -xf - -C "$K/tree"
cp "$suite/"*.py "$K/tree/tests/"
for arg in 675e9426:base c03a0c42:new;do git show "${arg%:*}:static/reading_jijing/reading_jijing_92_test_58.json" > "$K/tree/tests/${arg#*:}.json";done
cd "$K/tree"
run_group() {
    env -i PATH="$PATH" HOME="$K/home" TMPDIR="$K/tmp" PYTHONUTF8=1 "$P" -IB docs/reviews/practice-web-batch1-20261126/run_tests.py "$@"
}
if [[ "${1:-}" == full ]]; then
    node --test tests/test_practice_shell.js tests/test_practice_server_draft.js tests/test_listening_draft_restore.js tests/test_exam_reading_restore.js tests/test_exam_hand_in.js tests/test_mock_exam_clock.js tests/test_practice_redo.js tests/test_mock_review_paper.js
    run_group tests.test_check_mock_exam_release
    run_group tests.test_mock_exam_student_review tests.test_mock_exam_review_workflow tests.test_mock_exam_paper_copy tests.test_mock_exam_paper_check tests.test_mock_exam_review_versions tests.test_mock_exam_arrivals tests.test_reading_jijing_corrections tests.test_question_type_practice_routes
    run_group tests.test_exam_integrity_service tests.test_exam_integrity_routes tests.test_exam_integrity_adversarial tests.test_exam_integrity_e2e tests.test_mock_exam_runtime tests.test_mock_exam_runtime_routes tests.test_mock_exam_review tests.test_mock_sprint_creation tests.test_exam_sprint_papers
fi
run_group tests.test_s5_checks.Probe tests.test_webfifth.Probe.test_custom_late tests.test_webfifth.Probe.test_custom_writing tests.test_webfifth.Change.test_custom_pre
