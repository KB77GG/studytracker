#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$here"/../../../..
python=/ORIGINAL_TREE/daily/.venv/bin/python
root=$(mktemp -d /private/tmp/spd16-tests.XXXXXXXX)
cleanup() {
  rm -r -- "$root"
  test ! -e "$root"
}
trap cleanup EXIT
mkdir "$root"/{home,temp}
private_python() {
  env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
    HOME="$root/home" TMPDIR="$root/temp" LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 \
    GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PRACTICE_PYTHON="$python" \
    "$python" -I -B "$@"
}
channels=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker/docs/reviews/student-practice-pwa2-20261219/2h/channels
test "$(shasum -a 256 "$channels/run.py" | cut -d' ' -f1)" = df5573dee95585f9201ee669cfc236af29e72f0cdffd6e5fc8403ab9ee1f9471
test "$(shasum -a 256 "$channels/check.py" | cut -d' ' -f1)" = 30d98a1e797372898b8db68471f45f8696a91d5c8379632c8a595b19f683623d
# Narrow both temporary exports before copying. Leave the original D0
# guard, channel tool and test cases intact in their respective worktrees.
guard=docs/reviews/student-practice-w6-20261218/d0/checkout_guard.py
test "$(grep -c 'rel = os.fsdecode(raw)' "$guard")" = 1
sed '/rel = os.fsdecode(raw)/a\
            if rel.startswith(("tts_samples/", "uploads/")) or rel.lower().endswith((".mp3", ".wav", ".aac", ".flac", ".m4a", ".ogg", ".aiff", ".opus")):\
                continue
' "$guard" > "$root/guard.py"
if [ "${1:-}" != --words ]; then
  sed 's|^GUARD = .*|GUARD = Path(__file__).with_name("guard.py")|' "$channels/run.py" > "$root/run.py"
  grep -Fq 'GUARD = Path(__file__).with_name("guard.py")' "$root/run.py"
  cp "$channels/check.py" "$root/check.py"
  private_python "$root/run.py"
fi
private_python "$root/guard.py" export \
  --source "$PWD" --worktree --dest "$root/tree"
cd "$root/tree"
test ! -e tts_samples && test ! -e uploads || exit 1
# The stock private config omits the repeat count. Match config.py's
# default for the unchanged TTS cache contract, only in this disposable copy.
grep -Fq 'DICTATION_TTS_REPEAT_COUNT = os.environ.get("DICTATION_TTS_REPEAT_COUNT", "1")' config.py
sed -i '' '/"UPLOAD_FOLDER": temporary,/a\
            "DICTATION_TTS_REPEAT_COUNT": "1",
' docs/reviews/practice-web-batch1-20261126/run_tests.py
if [ "${1:-}" = --words ]; then
  private_python docs/reviews/practice-web-batch1-20261126/run_tests.py tests.test_practice_desktop_words_app
  exit
fi
private_python docs/reviews/practice-web-batch1-20261126/run_tests.py \
  tests.test_practice_channel_isolation_app tests.test_practice_standalone_scope_app \
  tests.test_practice_install_app tests.test_pwa2g_isolation_app tests.test_practice_desk_v2 \
  tests.test_practice_qr_login_app tests.test_practice_toefl_return_app \
  tests.test_practice_pwa1_app tests.test_miniprogram_web_practice \
  tests.test_practice_history tests.test_study_desk_recent tests.test_practice_install_gaps_app \
  tests.test_practice_student_identity tests.test_practice_owner_filter \
  tests.test_practice_cross_device_rounds_app tests.test_practice_catalog \
  tests.test_exam_integrity_e2e tests.test_practice_desktop_reading_app tests.test_practice_reading_v2 tests.test_practice_review_v2 tests.test_practice_desktop_readonly_app tests.test_mock_exam_review_workflow \
  tests.test_practice_desktop_listening_app tests.test_practice_listening_v2 tests.test_practice_desktop_words_app tests.test_dictation_numeric tests.test_dictation_numeric_audio tests.test_dictation_tts_cache tests.test_practice_vocabulary_task_list tests.test_practice_vocabulary_routes tests.test_practice_vocabulary_review_routes tests.test_practice_vocabulary_adversarial tests.test_practice_vocabulary_web tests.test_practice_vocabulary_recovery tests.test_practice_vocabulary_tasks tests.test_practice_vocabulary_feedback tests.test_word_study_v2_app tests.test_practice_words_v2_app 2>&1 | awk '
    /^test_/ { current = $1 }
    / \.\.\. skipped "D1 capability / {
      if (current ~ /^test_(admission_pause_closes_desktop_channel_only|client_below_minimum_version_gets_upgrade_answer_only|each_list_keeps_its_own_surface|mini_program_capability_is_any_channel|qr_started_on_desktop_needs_a_desktop_listed_phone_and_the_same_channel)$/) {
        expected[current] = 1
      }
      print "DEFERRED", current
    }
    /^Ran / || /^OK / || /^PRIVATE_CONFIG_OK/ || /^FAIL/ || /^ERROR:/ { print }
    /^OK \(skipped=5\)$/ { ok = 1 }
    /^PRIVATE_CONFIG_OK.*network calls=0/ { isolated = 1 }
    END {
      for (name in expected) n++
      if (n != 5 || !ok || !isolated) exit 1
    }'
cd "$here"
cleanup
trap - EXIT
echo D16_BACKEND_CLEAN
