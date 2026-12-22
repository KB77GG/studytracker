#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$here"/../../../..
root=$(mktemp -d /private/tmp/spd17-node.XXXXXXXX)
trap 'rm -r -- "$root"' EXIT
clean() {
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin HOME="$root" TMPDIR="$root" \
    npm_config_offline=true npm_config_userconfig=/dev/null npm_config_cache="$root/npm" \
    npm_config_update_notifier=false electron_config_cache="$root/electron" "$@"
}
clean node --version
# Two existing Node suites import real books at module scope. Export only
# the unchanged, self-contained synthetic cases and their source dependencies.
mkdir -p "$root"/{tests,static/js,templates/listening}
cp templates/listening/test_practice.html "$root/templates/listening/"
cp static/js/{review_pair_data,practice_table}.js "$root/static/js/"
awk '/^const cambridge18 =/{drop=1} /^test[(].mock review audio enrichment/{drop=0} !drop' tests/test_listening_review_audio.js > "$root/tests/audio.js"
awk '/^const jfdr =/{drop=1} /^test[(].retains only unambiguous/{drop=0} /^test[(].same-length edits/{drop=1} !drop' tests/test_review_pair_data.js > "$root/tests/pairs.js"
test "$(grep -c '^test(' "$root/tests/audio.js")" = 9
test "$(grep -c '^test(' "$root/tests/pairs.js")" = 3
clean node --test "$root/tests/audio.js" "$root/tests/pairs.js"

clean node --test tests/test_practice_desktop_exam.js tests/test_practice_vocabulary_*.js tests/test_word_study_v2.js tests/test_practice_desktop_words.js tests/test_practice_{center_identity,qr_login_client,library_v2,listening_v2,review_v2,words_v2,desktop_home,reading_v2,resume,redo,shell}.js tests/test_{practice_listening_review_v2,review_listening,review_pairs,listening_practice_client,listening_practice_navigation,listening_clip_player,review_reading,reading_practice_navigation,exam_guard,simulation_audio,mock_exam_review_frames,exam_reading_restore,mock_review_paper,question_type_review_readonly}.js
cd desktop
clean npm ls --depth=0
clean npm test
