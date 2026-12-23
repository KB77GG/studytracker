#!/bin/bash
# bash run.sh checkout python [revision]
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
repo=$(cd "$1" && pwd -P)
python=$2
rev=$(git -C "$repo" rev-parse --verify "${3:-5b7820ec}^{commit}")
printf 'review %s\n' "$rev"
for tool in ffmpeg ffprobe; do command -v "$tool" >/dev/null; done
tmp=$(mktemp -d "${TMPDIR:-/tmp}/sage5dev.XXXXXXXX")
tmp=$(cd "$tmp" && pwd -P)
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/tree" "$tmp/home" "$tmp/tmp"
runner=docs/reviews/practice-web-batch1-20261126/run_tests.py
git -C "$repo" archive "$rev" api services templates app.py models.py models_followup.py models_reading_study_tasks.py models_task_planner.py practice_tables.py toefl_practice.py dictation_answers.py dictation_numeric.py "$runner" scripts/check_listening_recordings.py scripts/create_mock_exam_replacement_table.py scripts/create_mock_exam_paper_tables.py 'tests/*.py' | tar -C "$tmp/tree" -xf -
cp "$here/probes.py" "$tmp/tree/tests/review5_probes.py"
cd "$tmp/tree"
run_private() { env -i HOME="$tmp/home" TMPDIR="$tmp/tmp" PATH="$PATH" "$@"; }
run_private "$python" -IB -c 'from pathlib import Path; from runpy import run_path; run_path("tests/desktop_exam_fixture.py")["corrections"](Path.cwd())'
run_private ffmpeg -nostdin -loglevel error -f lavfi -i 'sine=frequency=600:duration=12' -c:a libmp3lame -b:a 128k synthetic.mp3
run_private "$python" -IB "$runner" tests.review5_probes.Desktop.test_audio tests.review5_probes.Desktop.test_save tests.review5_probes.Desktop.test_submit tests.review5_probes.Teacher.test_audio
