#!/bin/zsh
# Run from D25 after sourcing the private env25.sh.
set -eo pipefail
source desktop/clip/env.sh
files=(services/desktop_listening{,_audio,_clips,_template}.py services/practice_feedback.py desktop/clip)
"$P" -IB -m ruff check --no-cache "${files[@]}"
"$P" -IB -m ruff format --check --no-cache "${files[@]}"
for file in static/js/desktop_listening{,_clips,_gallery,_study}.js desktop/clip/driver.cjs; do
  node --check "$file"
done
shasum -a 256 -c desktop/lab/export.sha256 | awk 'END {print NR, "export entries checked"}'
grep -Fq "$(shasum -a 256 desktop/lab/export.sha256 | cut -c1-64)" desktop/lab/runtime_inputs.py
if grep -q '  desktop/clip/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/clip -v
"$P" -IB -m unittest discover -s desktop/timeline
"$P" -IB tests/test_desktop_listening_gallery.py
node --test --test-concurrency=1 tests/test_{desktop_listening_study,listening_clip_player,listening_intensive,listening_draft_restore,listening_player_redo,listening_practice_navigation,simulation_audio,desktop_exam_last_seconds,desktop_exam_stopped,exam_guard,practice_listening_v2,practice_listening_review_v2}.js | tail -9
"$P" -IB -m unittest discover -s desktop/vbr -p 'test_audio.py'
"$P" -IB desktop/cadence/bench.py prepare
"$P" -IB -m unittest discover -s desktop/cadence -p 'test_stream.py'
for mode in short manual lost resend long timeout; do
  (
    source desktop/clip/env.sh
    node desktop/clip/driver.cjs "$mode"
    if [[ "$mode" == short ]]; then print "Captures $HOME/review-{1280,768,390}.png"; fi
  )
done
