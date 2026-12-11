#!/usr/bin/env bash
# Installs the packages and downloads two German neural voices.
# Usage: bash setup_voices.sh [target_dir]   (default: models/ next to this script)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${1:-$SCRIPT_DIR/models}"
BASE="https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models"
VOICES=("vits-piper-de_DE-thorsten-medium" "vits-piper-de_DE-kerstin-low")

# 1. Python packages (--break-system-packages is needed in this workspace)
python3 -c "import piper, soundfile, numpy" 2>/dev/null || \
  pip install --break-system-packages -q piper-tts soundfile numpy

command -v ffmpeg >/dev/null || { echo "ffmpeg is missing" >&2; exit 1; }

# 2. Voice models
mkdir -p "$DEST"
for v in "${VOICES[@]}"; do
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
python3 - "$DEST" <<'EOF'
import sys, warnings
warnings.filterwarnings("ignore")
from piper import PiperVoice
d = sys.argv[1]
for name in ("thorsten-medium", "kerstin-low"):
    PiperVoice.load(f"{d}/vits-piper-de_DE-{name}/de_DE-{name}.onnx")
    print("OK:", name)
EOF