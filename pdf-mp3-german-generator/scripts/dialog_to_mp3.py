#!/usr/bin/env python3
"""Turn a dialog file into a two-voice German MP3.

Dialog file format, one line per turn:
    A|Hallo, wie geht es dir?
    B|Danke, gut.

Usage:
    python3 dialog_to_mp3.py dialog.txt "Output name.mp3" \
        [--speed 1.1] [--turn-gap 0.9] [--sentence-gap 0.25] [--models models]

--speed is Piper's length_scale: 1.0 is normal, above 1.0 is slower.
"""
import argparse
import os
import subprocess
import warnings

import numpy as np
import soundfile as sf

warnings.filterwarnings("ignore")
from piper import PiperVoice, SynthesisConfig  # noqa: E402

VOICES = {"A": "thorsten-medium", "B": "kerstin-low"}  # A male, B female
SR = 22050
DEFAULT_MODELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")


def load_voice(models_dir, name):
    return PiperVoice.load(f"{models_dir}/vits-piper-de_DE-{name}/de_DE-{name}.onnx")


def fix_phonemes(phonemes):
    """Piper's phonemizer gives 'c' + U+0327 for the ich-Laut, but the voice
    models only know the single character 'ç'. Merge them, drop stray marks."""
    out = []
    for p in phonemes:
        if p == "\u0327":
            if out and out[-1] == "c":
                out[-1] = "ç"
            continue
        out.append(p)
    return out


def to_float(audio):
    a = np.asarray(audio).reshape(-1)
    if np.issubdtype(a.dtype, np.integer) or np.abs(a).max() > 2:
        return a.astype(np.float32) / 32768.0
    return a.astype(np.float32)


def read_dialog(path):
    turns = []
    for raw in open(path, encoding="utf8"):
        raw = raw.strip()
        if not raw or "|" not in raw:
            continue
        speaker, text = raw.split("|", 1)
        speaker = speaker.strip().upper()
        if speaker not in VOICES:
            raise SystemExit(f"Unknown speaker '{speaker}' (use A or B): {raw[:50]}")
        turns.append((speaker, text.strip()))
    if not turns:
        raise SystemExit("No dialog lines found.")
    return turns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dialog")
    ap.add_argument("output")
    ap.add_argument("--speed", type=float, default=1.1)
    ap.add_argument("--turn-gap", type=float, default=0.9)
    ap.add_argument("--sentence-gap", type=float, default=0.25)
    ap.add_argument("--models", default=DEFAULT_MODELS)
    args = ap.parse_args()

    voices = {s: load_voice(args.models, n) for s, n in VOICES.items()}
    cfg = SynthesisConfig(length_scale=args.speed)
    silence = lambda sec: np.zeros(int(SR * sec), dtype=np.float32)

    chunks = []
    for speaker, text in read_dialog(args.dialog):
        v = voices[speaker]
        for sentence in v.phonemize(text):
            ids = v.phonemes_to_ids(fix_phonemes(sentence))
            chunks.append(to_float(v.phoneme_ids_to_audio(ids, cfg)))
            chunks.append(silence(args.sentence_gap))
        chunks.append(silence(args.turn_gap))

    wav = os.path.splitext(args.output)[0] + ".tmp.wav"
    sf.write(wav, np.concatenate(chunks), SR)
    try:
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-i", wav,
             "-af", "loudnorm", "-ar", "44100", "-ac", "1", "-b:a", "128k", args.output],
            check=True,
        )
    finally:
        if os.path.exists(wav):
            os.remove(wav)
    print("Wrote", args.output)


if __name__ == "__main__":
    main()