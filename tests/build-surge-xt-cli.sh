#!/usr/bin/env bash
# Build the Surge XT 1.3.4 command-line player that the synth tests run against.
#
# The player in the 1.3.4 release never marks its audio thread as running. Surge XT then also
# runs incoming OSC notes on its network thread, and the process dies at random under note
# traffic (https://github.com/surge-synthesizer/surge/issues/7779). The standalone application
# and the plug-ins set that mark and are not affected. This script builds the 1.3.4 source with
# the one upstream commit that fixes the player and changes nothing else.
#
# Usage: tests/build-surge-xt-cli.sh <work directory>
# The last line of output is the path of the built player.
#
# Needs git, CMake 3.15 or newer and a C++17 compiler: the Visual Studio build tools (run this
# from Git Bash), the Xcode command line tools, or GCC with the packages Surge XT lists for Linux.
set -euo pipefail

release=f7b97c682ade0b87da85ca5968b63d5c7c98e68d # tag release_xt_1.3.4
fix=7b9c7136e7de224e472ec001f1acf621a2590691     # Deal with CLI/OSC crash due to active state being mis-set
work=${1:?usage: build-surge-xt-cli.sh <work directory>}
mkdir -p "$work"
work=$(cd "$work" && pwd)
src=$work/src

if [[ ! -d $src/.git ]]; then
    git init --quiet "$src"
    git -C "$src" remote add origin https://github.com/surge-synthesizer/surge.git
    git -C "$src" config core.longpaths true
fi
cd "$src"
# Both commits are named by hash, so the source cannot change under this script.
git fetch --quiet --depth 1 origin "$release"
git fetch --quiet --depth 2 origin "$fix"
git checkout --quiet --force --detach "$release"
git cherry-pick --no-commit "$fix"
git diff --cached --stat
git -c core.longpaths=true submodule update --quiet --init --recursive --depth 1 --jobs 8

jobs=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)
# Compilers newer than the release add warnings, which must not stop the build. Surge XT has
# its own switch for that everywhere but Windows, where the compiler reads this variable last.
export _CL_="${_CL_:-} -WX-"
# JUCE builds a helper tool for the machine it runs on. Without a deployment target that build
# aims at the newest macOS, where a screen-capture call JUCE 7 uses is no longer declared.
export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-11.0}"
cmake -S "$src" -B "$work/build" -DCMAKE_BUILD_TYPE=Release -DSURGE_SKIP_WERROR=TRUE \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5
cmake --build "$work/build" --config Release --target surge-xt-cli --parallel "$jobs"

player=$(find "$work/build" -type f \( -name surge-xt-cli -o -name surge-xt-cli.exe \) -print -quit)
test -n "$player"
"$player" --version
echo "$player"
