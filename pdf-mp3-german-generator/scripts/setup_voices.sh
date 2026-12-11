#!/usr/bin/env bash
# Installs the packages and downloads German neural voices.
#   default: 2 voices (1 male, 1 female), about 160 MB
#   --all:   6 voices (3 male, 3 female), about 430 MB
# Keep these lists in sync with VOICES in dialog_to_mp3.py.
# Usage: bash setup_voices.sh [--all] [target_dir]   (default: models/ next to this script)
set -euo pipefail

NAMES=(thorsten-medium kerstin-low)                      # default: 1 male, 1 female
ALL_NAMES=(thorsten-medium karlsson-low pavoque-low kerstin-low ramona-low eva_k-x_low)
if [ "${1:-}" = "--all" ]; then
  NAMES=("${ALL_NAMES[@]}")
  shift
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${1:-$SCRIPT_DIR/models}"
BASE="https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models"

# 1. Python packages (--break-system-packages is needed in this workspace)
python3 -c "import piper, soundfile, numpy" 2>/dev/null || \
  pip install --break-system-packages -q piper-tts soundfile numpy

command -v ffmpeg >/dev/null || { echo "ffmpeg is missing" >&2; exit 1; }

# 2. Voice models
mkdir -p "$DEST"
for n in "${NAMES[@]}"; do
  v="vits-piper-de_DE-$n"
  if [ -f "$DEST/$v/${v#vits-piper-}.onnx" ]; then
    echo "$v already installed"
    continue
  fi
  echo "Downloading $v ..."
  curl -fsSL --retry 3 -o "$DEST/$v.tar.bz2" "$BASE/$v.tar.bz2"
  tar xjf "$DEST/$v.tar.bz2" -C "$DEST"
  rm "$DEST/$v.tar.bz2"
done

# 3. Quick check that each model loads
python3 - "$DEST" "${NAMES[@]}" <<'EOF'
import sys, warnings
warnings.filterwarnings("ignore")
from piper import PiperVoice
d = sys.argv[1]
for name in sys.argv[2:]:
    PiperVoice.load(f"{d}/vits-piper-de_DE-{name}/de_DE-{name}.onnx")
    print("OK:", name)
EOF