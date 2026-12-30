#!/bin/sh
set -eu
umask 077
unset CDPATH
PATH=/usr/bin:/bin
export PATH

fail() {
    echo "LAB_ERROR $1"
    exit 1
}

pin=BUILD_REQUIRED
[ "$pin" != BUILD_REQUIRED ] || fail '请先构建独立内测目录，再双击该目录根部的入口。'
[ ! -L "$0" ] || fail '请直接打开内测目录中的入口，不要使用符号链接。'
case "$0" in
    */*)
        [ ! -L "${0%/*}" ] || fail '请使用真实内测目录，不要通过目录符号链接启动。'
        cd -P -- "${0%/*}" || fail '请检查内测目录的读取权限。' ;;
esac
if [ "$#" = 0 ] && [ -n "${SSH_CONNECTION-}${SSH_CLIENT-}${SSH_TTY-}" ]; then
    fail '请在本机终端打开内测。'
fi
[ "$(/usr/bin/uname -sm)" = 'Darwin arm64' ] || fail '请在 Apple 芯片 Mac 原生终端中运行。'
version=$(/usr/bin/sw_vers -productVersion)
[ "${version%%.*}" -ge 13 ] || fail 'Electron 原件需要 macOS 13 或更高版本，请联系维护者核对。'
[ -x /usr/bin/perl ] || fail '缺少 macOS 自带的 Perl 校验工具，请联系维护者。'

# Check data, directories and link targets BEFORE starting the bundled interpreter.
# No trust in a local Python, the current PATH, or a caller-supplied module path.
if /usr/bin/env -i PATH=/usr/bin:/bin /usr/bin/perl -f - "$pin" 2>/dev/null <<'PERL'
use strict;
use warnings;
use Digest::SHA qw(sha256_hex);
use JSON::PP qw(decode_json);
use Fcntl qw(:mode O_RDONLY O_NOFOLLOW);

sub read_plain {
    my ($name) = @_;
    my @s = lstat($name);
    die unless @s && S_ISREG($s[2]) && $s[3] == 1;
    sysopen(my $fh, $name, O_RDONLY | O_NOFOLLOW) or die;
    local $/;
    return scalar <$fh>;
}
my $reason = 65;
$SIG{__DIE__} = sub { exit $reason };
my $data = read_plain("manifest.json");
die unless sha256_hex($data) eq $ARGV[0];
my $expected = decode_json($data)->{entries};
sub walk {
    my ($dir) = @_;
    opendir(my $dh, $dir || ".") or die;
    while (defined(my $file = readdir($dh))) {
        next if $file eq "." || $file eq "..";
        my $path = length($dir) ? "$dir/$file" : $file;
        next if $path eq "manifest.json";
        $reason = 70;
        my @s = lstat($path);
        die unless @s;
        next if $file eq ".DS_Store" && S_ISREG($s[2]) && $s[3] == 1;
        $reason = 68 if $path =~ m{^python/};
        $reason = 69 if $path =~ m{^electron/};
        $reason = 66 if S_ISLNK($s[2]);
        my $row = delete $expected->{$path} or die;
        if (S_ISDIR($s[2])) {
            die unless $row->{type} eq "dir";
            walk($path);
        } elsif (S_ISLNK($s[2])) {
            die unless $row->{type} eq "link" && $path =~ m{^electron/Electron[.]app/}
                && readlink($path) eq $row->{target};
        } else {
            die unless S_ISREG($s[2]) && $s[3] == 1 && $row->{type} eq "file"
                && (!$row->{execute} || -x $path);
            my $digest;
            if ($path eq "Sage Path.command") {
                my $source = read_plain($path);
                $source =~ s/^pin=[a-f0-9]{64}$/pin=BUILD_REQUIRED/m or die;
                $digest = sha256_hex($source);
            } else {
                sysopen(my $fh, $path, O_RDONLY | O_NOFOLLOW) or die;
                $digest = Digest::SHA->new(256)->addfile($fh)->hexdigest;
            }
            die unless $digest eq $row->{sha256};
        }
    }
    closedir($dh);
}
walk("");
$reason = 67;
die if keys %$expected;
PERL
then
    :
else
    case $? in
        65) reason='目录清单缺失或损坏' ;;
        66) reason='符号链接异常' ;;
        67) reason='目录缺件' ;;
        68) reason='内置 Python 或依赖异常' ;;
        69) reason='Electron 原件或执行权限异常' ;;
        70) reason='文件损坏或含额外内容' ;;
        *)  reason='系统校验工具不可用' ;;
    esac
    fail "${reason}，校验失败。请重新复制整个内测目录，保留权限与内部相对链接，勿拼接或添加文件。"
fi
exec /usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=en_US.UTF-8 \
    "$PWD/python/bin/python3.12" -IB "$PWD/desktop/lab/launch.py" "$@"
