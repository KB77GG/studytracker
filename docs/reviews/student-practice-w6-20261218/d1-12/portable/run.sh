#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$here/../../../../.."
repo=$(pwd -P)
python=${PRACTICE_PYTHON:-"$repo/.venv/bin/python"}
if [[ "$python" != /* || ! -x "$python" ]]; then
  echo "Set PRACTICE_PYTHON to the absolute path to a Python interpreter." >&2
  exit 2
fi
case "${1:-}" in
  units) script=units.py ;;
  reading|listening|exam) script=smoke.py ;;
  node) script=node.sh ;;
  *) echo "Usage: bash run.sh {units|reading|listening|exam|node}" >&2; exit 2 ;;
esac
test "$#" -eq 1
for name in .env app.db instance; do
  if [[ -e "$name" || -L "$name" ]]; then
    echo "Use an isolated checkout without local configuration or databases." >&2
    exit 2
  fi
done
root=$(mktemp -d /tmp/sage-qa.XXXXXXXX)
cleanup() {
  rm -r -- "$root"
  test ! -e "$root"
}
trap cleanup EXIT
root=$(cd "$root" && pwd -P)
mkdir "$root/home" "$root/temp"
cmd=("$python" -IBu "$here/$script" "$1")
if [[ "$1" == node ]]; then
  cmd=(bash "$here/node.sh" --temporary)
fi
env -i PATH="$PATH" HOME="$root/home" TMPDIR="$root/temp" LC_ALL=C PYTHONUTF8=1 \
    GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PRACTICE_PYTHON="$python" \
    "${cmd[@]}"
cleanup
trap - EXIT
echo D112_CLEAN_EXIT
