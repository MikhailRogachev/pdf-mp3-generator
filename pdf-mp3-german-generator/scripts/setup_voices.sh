#!/usr/bin/env bash
# Installs the packages and downloads German neural voices.
#   default: 2 voices (1 male, 1 female), about 160 MB
#   --all:   6 voices (3 male, 3 female), about 430 MB
# Keep these lists in sync with VOICES in dialog_to_mp3.py.
# Usage: bash setup_voices.sh [--all] [target_dir]   (default: models/ next to this script)
#
# Voices come from two GitHub release pages (no Hugging Face needed):
#   1. sherpa-onnx "tts-models" release (first choice)
#   2. Piper's own v0.0.2 release (fallback). It has no thorsten-medium,
#      so thorsten-low is installed instead.
# Every voice is saved as <target_dir>/vits-piper-de_DE-<name>/de_DE-<name>.onnx (+ .onnx.json).
set -euo pipefail

NAMES=(thorsten-medium kerstin-low)                      # default: 1 male, 1 female
ALL_NAMES=(thorsten-medium karlsson-low pavoque-low kerstin-low ramona-low eva_k-x_low)
if [ "${1:-}" = "--all" ]; then
  NAMES=("${ALL_NAMES[@]}")
  shift
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${1:-$SCRIPT_DIR/models}"
SHERPA="https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models"
PIPER="https://github.com/rhasspy/piper/releases/download/v0.0.2"

# 1. Python packages. piper-tts is pinned below 2.0, where "import piper" stops working.
#    (--break-system-packages is needed in Claude's sandbox)
python3 -c "import piper, soundfile, numpy" 2>/dev/null || \
  pip install --break-system-packages -q "piper-tts<2" soundfile numpy

command -v ffmpeg >/dev/null || { echo "ffmpeg is missing" >&2; exit 1; }

mkdir -p "$DEST"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Source 1: sherpa-onnx. The archive already has the right folder layout.
from_sherpa() {
  local name="$1"
  curl -fsSL --retry 2 -o "$TMP/$name.tar.bz2" "$SHERPA/vits-piper-de_DE-$name.tar.bz2" &&
    tar xjf "$TMP/$name.tar.bz2" -C "$DEST"
}

# Source 2: Piper v0.0.2. Files are named de-<name>.onnx, so they are renamed.
from_piper() {
  local name="$1"
  local asset="de-${name/x_low/x-low}"       # eva_k-x_low is called eva_k-x-low there
  local dir="$DEST/vits-piper-de_DE-$name"
  curl -fsSL --retry 2 -o "$TMP/$name.tar.gz" "$PIPER/voice-$asset.tar.gz" || return 1
  mkdir -p "$TMP/$name" "$dir"
  tar xzf "$TMP/$name.tar.gz" -C "$TMP/$name"
  mv "$TMP/$name/$asset.onnx"      "$dir/de_DE-$name.onnx"
  mv "$TMP/$name/$asset.onnx.json" "$dir/de_DE-$name.onnx.json"
}

# 2. Voice models
INSTALLED=()
for n in "${NAMES[@]}"; do
  if [ -f "$DEST/vits-piper-de_DE-$n/de_DE-$n.onnx" ]; then
    echo "$n already installed"; INSTALLED+=("$n"); continue
  fi
  echo "Downloading $n ..."
  if from_sherpa "$n"; then
    INSTALLED+=("$n"); continue
  fi
  fallback="$n"
  [ "$n" = "thorsten-medium" ] && fallback="thorsten-low"
  if [ -f "$DEST/vits-piper-de_DE-$fallback/de_DE-$fallback.onnx" ]; then
    echo "$fallback already installed"; INSTALLED+=("$fallback"); continue
  fi
  echo "  first source failed, trying Piper's GitHub release for $fallback ..."
  if from_piper "$fallback"; then
    INSTALLED+=("$fallback")
  else
    echo "Could not download $n from GitHub. Check that github.com and" >&2
    echo "release-assets.githubusercontent.com are reachable." >&2
    exit 1
  fi
done

# 3. Quick check that each model loads
python3 - "$DEST" "${INSTALLED[@]}" <<'EOF'
import sys, warnings
warnings.filterwarnings("ignore")
from piper import PiperVoice
d = sys.argv[1]
for name in sys.argv[2:]:
    PiperVoice.load(f"{d}/vits-piper-de_DE-{name}/de_DE-{name}.onnx")
    print("OK:", name)
EOF
