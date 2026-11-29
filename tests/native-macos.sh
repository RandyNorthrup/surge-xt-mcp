#!/usr/bin/env bash
# Exercise the standard synth against the installed MCP package on a disposable macOS runner.
set -euo pipefail
if [[ "$(uname -s)" != Darwin || ${GITHUB_ACTIONS:-} != true ]]; then
    echo "Run on a disposable GitHub-hosted macOS machine." >&2
    exit 2
fi

work=$(mktemp -d "$RUNNER_TEMP/surge-native.XXXXXX")
upstream="https://github.com/surge-synthesizer/releases-xt/releases/download/1.3.4"
curl -fsSL --retry 3 "$upstream/surge-xt-macos-1.3.4-pluginsonly.zip" -o "$work/synth.zip"
curl -fsSL --retry 3 "$upstream/surge-xt-portable-content-1.3.4.tar.gz" -o "$work/content.tar.gz"
(
    cd "$work"
    shasum -a 256 -c <<'SUMS'
37d8d809693adc86587b7bc75a2384fc4e905f259aa9b9a21777749d36fbf8aa  synth.zip
7ed24822eab69f73101d8558222979b1bceb4882a780292bb7087309b7b101bd  content.tar.gz
SUMS
    ditto -x -k synth.zip synth
    tar -xf content.tar.gz
)
export SURGE_DATA_DIR="$work/Surge Synth Team/SurgeXTData"
mkdir -p "$HOME/Library/Application Support"
ln -s "$SURGE_DATA_DIR" "$HOME/Library/Application Support/Surge XT"
export SURGE_USER_PATCH_DIR="$HOME/Documents/Surge XT/Patches"
export SURGE_OSC_SEND_PORT=48710 SURGE_OSC_RECV_PORT=48711 SURGE_TEST_DISPOSABLE=1
export SURGE_TEST_SURFACE=1
cli="$work/synth/Surge XT.app/Contents/MacOS/surge-xt-cli"

# Some VM images have no CoreAudio output. Give those machines a virtual output.
"$cli" --list-devices > "$work/devices.log" 2>&1
if ! grep -q 'Output Audio Device' "$work/devices.log"; then
    HOMEBREW_NO_AUTO_UPDATE=1 brew install --cask blackhole-2ch
    sudo launchctl kickstart -k system/com.apple.audio.coreaudiod
    for _ in {1..30}; do
        "$cli" --list-devices > "$work/devices.log" 2>&1
        grep -q 'Output Audio Device' "$work/devices.log" && break
        sleep 1
    done
fi
cat "$work/devices.log"
# Prefer the runner's native null device over its shared virtual speakers.
devices=$(grep 'Output Audio Device' "$work/devices.log")
preferred=$(grep -iE 'null audio|blackhole' <<< "$devices" || true)
device=$(sed -nE 's/.*Output Audio Device: \[([0-9]+\.[0-9]+)\].*/\1/p' <<< "${preferred:-$devices}" | head -1)
test -n "$device"
"$cli" "--audio-interface=$device" "--osc-in-port=$SURGE_OSC_SEND_PORT" \
    "--osc-out-port=$SURGE_OSC_RECV_PORT" --no-stdin > "$work/synth.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true; tail -15 "$work/synth.log"' EXIT
for _ in {1..60}; do
    kill -0 "$pid"
    grep -q 'Running CLI with message loop' "$work/synth.log" && break
    sleep 1
done
uv run --no-sync pytest tests/test_mcp_workflows.py -k 'disposable_synth or instrument_control_surface or recipe_family' --tb=short
