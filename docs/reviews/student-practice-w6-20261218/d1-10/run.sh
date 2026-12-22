#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
pwa=/ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
python=/ORIGINAL_TREE/daily/.venv/bin/python
test "$(uname -s)" = Darwin
test -x "$python"
cd "$pwa"
root=$(mktemp -d /private/tmp/spd17.XXXXXXXX)
cleanup() {
  rm -r -- "$root"
  test ! -e "$root"
}
trap cleanup EXIT
target=check
case "${1:-}" in --reading|--listening|--words) target=practice;; esac
if [[ "$#" = 1 && "$1" = --unit ]]; then target=unit; fi
mkdir "$root"/{home,temp} "$root/home"/{profile,session,logs,crashes,downloads}
env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
  HOME="$root/home" TMPDIR="$root/temp" LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 \
  GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PRACTICE_PYTHON="$python" \
  "$python" -I -B -u "$here/$target.py" "$@"
cleanup
trap - EXIT
echo D110_CLEAN_EXIT
