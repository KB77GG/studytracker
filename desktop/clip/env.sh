# Source from D25 after the private env25.sh. All temp output stays under T25/work.
set -eo pipefail
umask 077
[[ "$PWD" == "$D25" && -x "$P" && -d "$T25/work/tmp" ]] || return 1
export TREE="$D25" U="$(mktemp -d "$T25/work/tmp/run.XXXXXXXX")"
export TMPDIR="$U/work"
mkdir "$TMPDIR"
export HOME="$(mktemp -d "$TMPDIR/home.XXXXXXXX")"
export CFFIXED_USER_HOME="$HOME"
