#!/bin/bash
set -euo pipefail
umask 077
D="$(cd "$(dirname "$0")" && pwd)"
Z="$(mktemp -d "${TMPDIR:-/tmp}/m2-words-run.XXXXXXXX")"
trap 'rm -rf -- "$Z"' EXIT
mkdir "$Z"/{home,tmp,base}
git archive 5359d30684f93561e55c3f60358030ee342244c3 | tar -xf - -C "$Z/base"
env -i PATH="$PATH" NODE_PATH="${NODE_PATH:-$PWD/node_modules}" HOME="$Z/home" LANG=en_US.UTF-8 TZ=UTC TMPDIR="$Z/tmp" PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}" "${PRACTICE_PYTHON:-$PWD/.venv/bin/python}" -B "$D/w5_m2_words.py" "$Z"
