#!/usr/bin/env bash
# Run from a checkout with the three revisions available. No changes to that checkout.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
python=${PRACTICE_PYTHON:-"$PWD/.venv/bin/python"}
: "${NODE_PATH:?Set NODE_PATH to node_modules containing playwright}"
: "${CHROME:?Set CHROME to an absolute Chromium executable path}"
[[ "$python" = /* && -x "$python" && "$CHROME" = /* && -x "$CHROME" ]]
case "${1:-}" in
  baseline) ref=f1160de9 ;;
  web) ref=${2:-c49fb3a9} ;;
  dev) ref=${2:-c360474d} ;;
  *) echo "Use bash run.sh {baseline|web|dev} [commit]" >&2; exit 2 ;;
esac
sha=$(git rev-parse --verify --end-of-options "$ref^{commit}")
echo "Review $1 $sha"
root=$(mktemp -d "${TMPDIR:-/tmp}/sage-review7.XXXXXXXX")
root=$(cd "$root" && pwd -P)
trap 'rm -r -- "$root"' EXIT
mkdir "$root/home" "$root/tmp"
if [[ $1 = baseline ]]; then
  bash "$here/export_draft_baseline.sh" "$root/tree"
else
  mkdir "$root/tree"
  git archive "$sha" -- '*.py' templates static/js static/css static/style.css |
    tar -xf - -C "$root/tree"
  mkdir -p "$root/tree/data/cambridge_content_corrections"
  for name in reading listening listening_answers; do
    echo '{"tests":{}}' > "$root/tree/data/cambridge_content_corrections/$name.json"
  done
fi
cd "$root/tree"
status=0
probe() {
  echo "----- $*"
  env -i HOME="$root/home" TMPDIR="$root/tmp" PATH="$PATH" PYTHONUTF8=1 \
    NODE_PATH="$NODE_PATH" PRACTICE_REQUIRE_BROWSER=1 CHROME="$CHROME" \
    "$python" -IB -W ignore::DeprecationWarning -W ignore::ResourceWarning "$here/$1.py" -v "${@:2}" || status=1
}
probe draft_deadline_compare
if [[ $1 = baseline ]]; then
  probe browser Pages.test_reopen
else
  probe browser
  probe account_consistency
fi
if [[ $1 = dev ]]; then
  probe check_release_owner
  probe parent_delivery
  probe recording_start
fi
exit "$status"
