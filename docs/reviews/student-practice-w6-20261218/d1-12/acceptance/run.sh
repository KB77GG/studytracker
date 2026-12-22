#!/usr/bin/env bash
# Same private environment as portable/run.sh, for the D1.12 acceptance.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$here/../../../../.."
repo=$(pwd -P)
python=${PRACTICE_PYTHON:-"$repo/.venv/bin/python"}
[[ "$python" == /* && -x "$python" && "$#" -ge 1 ]] || { echo "PRACTICE_PYTHON=/abs/python bash run.sh {units|desk|web} ..." >&2; exit 2; }
for name in .env app.db instance; do
  if [[ -e "$name" || -L "$name" ]]; then echo "Use an isolated checkout." >&2; exit 2; fi
done
script=$1; shift
[[ "$script" =~ ^(units|desk|web)$ ]] || exit 2
root=$(mktemp -d /tmp/sage-qa.XXXXXXXX)
cleanup() { rm -r -- "$root"; test ! -e "$root"; }
trap cleanup EXIT
mkdir "$root/home" "$root/temp"
env -i PATH="$PATH" HOME="$root/home" TMPDIR="$root/temp" LC_ALL=C.UTF-8 PYTHONUTF8=1 \
    GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PRACTICE_PYTHON="$python" \
    D112_NODE_PATH="${NODE_PATH:-}" D112_CHROMIUM="${D112_CHROMIUM:-}" \
    D112_ELECTRON="${D112_ELECTRON:-}" D112_OUT="${D112_OUT:-}" D112_TREE="${D112_TREE:-}" \
    "$python" -IBu "$here/$script.py" "$@"
cleanup
trap - EXIT
echo D112_CLEAN_EXIT
