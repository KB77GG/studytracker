#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
if [[ "$#" == 0 ]]; then exec bash "$here/run.sh" node; fi
test "$#" == 1 && test "$1" == --temporary || exit 2
cd "$here/../../../../.."
export D112_BUILD="$TMPDIR/build"
mkdir "$D112_BUILD"
cp -R desktop/test "$D112_BUILD/test"
cp desktop/package.json desktop/package-lock.json desktop/forge.config.cjs "$D112_BUILD/"
# Only the types are needed at build time. No Electron binary or process.
mkdir -p "$D112_BUILD/node_modules/electron"
printf '%s\n' 'module.exports = Object.freeze({});' > "$D112_BUILD/node_modules/electron/index.js"
node --version
node desktop/node_modules/typescript/bin/tsc --version
node desktop/node_modules/typescript/bin/tsc -p desktop/tsconfig.json --outDir "$D112_BUILD/dist"
bash "$here/audio.sh"
node "$here/orders.cjs"
"$PRACTICE_PYTHON" -IB "$here/threshold.py"
node --test "$D112_BUILD"/test/*.test.cjs "$here/lifecycle.test.cjs" \
  tests/test_practice_desktop_*.js tests/test_simulation_audio.js \
  tests/test_exam_guard.js tests/test_exam_reading_restore.js tests/test_practice_resume.js \
  tests/test_exam_hand_in.js tests/test_mock_exam_clock.js tests/test_practice_shell.js \
  tests/test_listening_draft_restore.js tests/test_practice_server_draft.js \
  tests/test_mock_exam_{review_frames,arrival}.js tests/test_mock_review_paper.js \
  tests/test_practice_{library,listening,reading,review,words}_v2.js \
  tests/test_word_study_v2.js tests/test_review_{listening,pairs,reading,words}.js
