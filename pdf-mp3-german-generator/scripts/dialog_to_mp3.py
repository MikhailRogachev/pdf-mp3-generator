#!/usr/bin/env python3
"""Turn a dialog file into a German MP3 with one voice per speaker.

Dialog file format, one turn per line:
    Speaker/g|Text

    Speaker   any name, e.g. Anna, Herr Weber, A
    /g        gender of the voice: /m (male) or /f (female).
              Only needed on the speaker's first line; optional after that.

Example:
    Anna/f|Hallo Tom, wie geht es dir?
    Tom/m|Danke, gut. Und dir?
    Anna|Auch gut.

Voices:
    Each new speaker gets the next free installed voice of their gender.
    By default setup_voices.sh installs 1 male and 1 female voice;
    with --all it installs 3 of each. With more speakers of one gender
    than installed voices, voices are shared and a warning is printed.
    Speakers without a gender: A is male, B is female (the old format);
    any other name gets the gender that has fewer speakers so far.

Usage:
    python3 dialog_to_mp3.py dialog.txt "output/Name.mp3" \
        [--speed 1.1] [--turn-gap 0.9] [--sentence-gap 0.25] [--models DIR]

--speed is Piper's length_scale: 1.0 is normal, above 1.0 is slower.
The output folder is created if it does not exist.
"""
import argparse
import os
import subprocess
import sys
import warnings

import numpy as np
import soundfile as sf

warnings.filterwarnings("ignore")
from piper import PiperVoice, SynthesisConfig  # noqa: E402

# Voice pools, in the order they are handed out. The first voice of each
# gender is installed by default; setup_voices.sh --all installs all of them.
# thorsten-low is only installed when thorsten-medium can't be downloaded.
VOICES = {
    "m": ["thorsten-medium", "karlsson-low", "pavoque-low", "thorsten-low"],
    "f": ["kerstin-low", "ramona-low", "eva_k-x_low"],
}
LEGACY_GENDERS = {"A": "m", "B": "f"}  # old format: A| male, B| female
SR = 22050  # sample rate of the MP3; voices with another rate are resampled
DEFAULT_MODELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")


# ------------------------------------------------------------ dialog file

def parse_line(raw, line_no):
    """Split 'Speaker/g|Text' into (speaker, gender or None, text).

    Returns None for blank lines and lines without '|'.
    """
    raw = raw.strip()
    if not raw or "|" not in raw:
        return None

    label, text = raw.split("|", 1)
    speaker, _, gender = label.partition("/")
    speaker, gender = speaker.strip(), gender.strip().lower() or None

    if not speaker:
        raise SystemExit(f"Line {line_no}: missing speaker name before '|'")
    if gender not in (None, "m", "f"):
        raise SystemExit(f"Line {line_no}: gender must be /m or /f, got '/{gender}'")
    return speaker, gender, text.strip()


def read_dialog(path):
    """Read the dialog file. Returns a list of (speaker, gender, text)."""
    turns = []
    with open(path, encoding="utf8") as f:
        for line_no, raw in enumerate(f, 1):
            turn = parse_line(raw, line_no)
            if turn is None:
                if raw.strip():
                    print(f"Warning: line {line_no} has no '|', skipped: {raw.strip()[:50]}",
                          file=sys.stderr)
                continue
            turns.append(turn)
    if not turns:
        raise SystemExit("No dialog lines found.")
    return turns


# ------------------------------------------------------- voice assignment

def assign_voices(turns, pools=VOICES):
    """Map each speaker to a voice name. Speaker names are not case-sensitive.

    pools is {"m": [...], "f": [...]}: the voices that can be used.
    """
    # 1. Collect each speaker's gender, in order of first appearance.
    genders = {}  # key: speaker.lower() -> "m", "f" or None
    names = {}    # key -> speaker name as first written
    for speaker, gender, _ in turns:
        key = speaker.lower()
        names.setdefault(key, speaker)
        known = genders.get(key)
        if gender and known and gender != known:
            raise SystemExit(f"Speaker '{speaker}' is marked both /{known} and /{gender}")
        if gender or key not in genders:
            genders[key] = gender or known

    # 2. Fill in missing genders, then hand out voices.
    voices, used = {}, {"m": 0, "f": 0}
    for key, gender in genders.items():
        if gender is None:
            gender = LEGACY_GENDERS.get(names[key].upper())
        if gender is None:
            gender = "m" if used["m"] <= used["f"] else "f"
        pool = pools[gender]
        kind = "male" if gender == "m" else "female"
        if not pool:
            raise SystemExit(f"No {kind} voice installed for '{names[key]}'. "
                             "Run setup_voices.sh first.")
        if used[gender] >= len(pool):
            print(f"Warning: only {len(pool)} {kind} voice(s) installed, "
                  f"'{names[key]}' shares a voice", file=sys.stderr)
        voices[key] = pool[used[gender] % len(pool)]
        used[gender] += 1
    return voices, names


# ------------------------------------------------------------------ audio

def model_path(models_dir, name):
    return os.path.join(models_dir, f"vits-piper-de_DE-{name}", f"de_DE-{name}.onnx")


def installed_voices(models_dir):
    """The voices from VOICES whose model files exist in models_dir."""
    return {g: [n for n in names if os.path.isfile(model_path(models_dir, n))]
            for g, names in VOICES.items()}


def load_voices(models_dir, names):
    """Load each needed voice once. Stops with a clear message if one is missing."""
    loaded = {}
    for name in sorted(set(names)):
        path = model_path(models_dir, name)
        if not os.path.isfile(path):
            raise SystemExit(f"Voice '{name}' not found at {path}. Run setup_voices.sh first.")
        loaded[name] = PiperVoice.load(path)
    return loaded


def fix_phonemes(phonemes):
    """Piper's phonemizer gives 'c' + U+0327 for the ich-Laut, but the voice
    models only know the single character 'ç'. Merge them, drop stray marks."""
    out = []
    for p in phonemes:
        if p == "̧":
            if out and out[-1] == "c":
                out[-1] = "ç"
            continue
        out.append(p)
    return out


def to_float(audio):
    a = np.asarray(audio).reshape(-1)
    if a.size and (np.issubdtype(a.dtype, np.integer) or np.abs(a).max() > 2):
        return a.astype(np.float32) / 32768.0
    return a.astype(np.float32)


def resample(audio, rate):
    """Convert audio from rate to SR (the "low" voices speak at 16000 Hz)."""
    if rate == SR or audio.size == 0:
        return audio
    n = int(round(audio.size * SR / rate))
    old_times = np.arange(audio.size) / rate
    new_times = np.arange(n) / SR
    return np.interp(new_times, old_times, audio).astype(np.float32)


def silence(seconds):
    return np.zeros(int(SR * seconds), dtype=np.float32)


def write_mp3(samples, output):
    """Write samples to a temporary WAV, convert it to MP3, delete the WAV."""
    folder = os.path.dirname(output)
    if folder:
        os.makedirs(folder, exist_ok=True)
    wav = os.path.splitext(output)[0] + ".tmp.wav"
    sf.write(wav, samples, SR)
    try:
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-i", wav,
             "-af", "loudnorm", "-ar", "44100", "-ac", "1", "-b:a", "128k", output],
            check=True,
        )
    finally:
        if os.path.exists(wav):
            os.remove(wav)


# ------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dialog")
    ap.add_argument("output")
    ap.add_argument("--speed", type=float, default=1.1)
    ap.add_argument("--turn-gap", type=float, default=0.9)
    ap.add_argument("--sentence-gap", type=float, default=0.25)
    ap.add_argument("--models", default=DEFAULT_MODELS)
    args = ap.parse_args()

    turns = read_dialog(args.dialog)
    speaker_voices, names = assign_voices(turns, installed_voices(args.models))
    models = load_voices(args.models, speaker_voices.values())
    cfg = SynthesisConfig(length_scale=args.speed)

    chunks = []
    for speaker, _, text in turns:
        v = models[speaker_voices[speaker.lower()]]
        for sentence in v.phonemize(text):
            ids = v.phonemes_to_ids(fix_phonemes(sentence))
            audio = to_float(v.phoneme_ids_to_audio(ids, cfg))
            chunks.append(resample(audio, v.config.sample_rate))
            chunks.append(silence(args.sentence_gap))
        chunks.append(silence(args.turn_gap))

    write_mp3(np.concatenate(chunks), args.output)

    for key, voice in speaker_voices.items():
        print(f"{names[key]}: {voice}")
    print("Wrote", args.output)


if __name__ == "__main__":
    main()
