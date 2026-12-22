#!/usr/bin/env bash
set -euo pipefail
case "${1:-}" in
  reading|listening|exam) exec bash "$(dirname "$0")/run.sh" "$@" ;;
  *) echo "Usage: bash smoke.sh {reading|listening|exam}" >&2; exit 2 ;;
esac
