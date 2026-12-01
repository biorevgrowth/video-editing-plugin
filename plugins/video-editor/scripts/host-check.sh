#!/bin/sh
# host-check.sh: the host gate for /video-editor:video-setup.
#
# Runs before any package manager, interpreter or venv exists, so it is plain
# POSIX sh and calls `uname` through PATH (which is also how it is tested).
# On Windows it is run from Git Bash, where `uname -s` reports MINGW64_NT-10.0.
#
# Prints "macos" or "windows" and exits 0; prints "unsupported: <reason>" and
# exits 2 on every other host. Exit 2 means: stop with the unsupported-host
# report and run no package commands.

set -eu

system="$(uname -s)"
machine="$(uname -m)"

case "$system" in
Darwin)
	echo "macos"
	;;
MINGW* | MSYS* | CYGWIN* | Windows_NT)
	machine="${PROCESSOR_ARCHITEW6432:-${PROCESSOR_ARCHITECTURE:-$machine}}"
	case "$machine" in
	x86_64 | amd64 | AMD64)
		echo "windows"
		;;
	*)
		echo "unsupported: Windows on $machine. Supported Windows host is 10/11 x64;" \
			"the pinned Remotion compositor and esbuild binaries are published for x64 only."
		exit 2
		;;
	esac
	;;
Linux)
	echo "unsupported: Linux is not a supported host for this plugin." \
		"No Linux package commands were run."
	exit 2
	;;
*)
	echo "unsupported: $system is not a supported host." \
		"Supported hosts are macOS and Windows 10/11 x64. No package commands were run."
	exit 2
	;;
esac
