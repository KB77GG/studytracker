#!/usr/bin/env bash
# A window manager gives the virtual display real focus, minimize and restore events.
set -eu
if command -v openbox >/dev/null; then openbox --config-file /dev/null >/dev/null 2>&1 & fi
exec "$@"
