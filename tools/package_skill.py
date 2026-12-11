#!/usr/bin/env python3
"""Package a skill folder into a zip file for sharing.

Usage (from the project root):
    python tools/package_skill.py <skill_folder> [--out dist]

Example:
    python tools/package_skill.py pdf-mp3-german-generator
    -> dist/pdf-mp3-german-generator.zip

What it does:
    1. Runs the validator. If it reports errors, nothing is packaged.
    2. Zips the skill folder. The folder itself is at the top of the zip
       (pdf-mp3-german-generator/SKILL.md, ...), which is the layout Claude
       expects when you upload a skill.
    3. Leaves out files that must not be shipped: downloaded voice models,
       Python caches, generated audio, dialog files and editor junk.
"""
import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
VALIDATOR = TOOLS / "pdf-mp3-german-skill-validator.py"

# Folders skipped wherever they are
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git", ".vs", ".vscode", ".idea"}
# Folders skipped at this exact place inside the skill
SKIP_PATHS = {"scripts/models"}      # voice models, downloaded by setup_voices.sh
# Files skipped by name or by ending
SKIP_FILES = {".DS_Store", "Thumbs.db"}
SKIP_ENDINGS = (".pyc", ".mp3", ".wav", ".dialog.txt", ".zip")


def should_skip(relative_path):
    """True if a file (path relative to the skill folder) must not be packaged."""
    parts = relative_path.parts
    if any(part in SKIP_DIRS for part in parts):
        return True
    if any(relative_path.as_posix().startswith(p + "/") for p in SKIP_PATHS):
        return True
    return relative_path.name in SKIP_FILES or relative_path.name.endswith(SKIP_ENDINGS)


def validate(skill_dir):
    """Run the validator and return True if it passed. Its output is shown as is."""
    result = subprocess.run([sys.executable, str(VALIDATOR), str(skill_dir)])
    return result.returncode == 0


def build_zip(skill_dir, out_dir):
    """Zip skill_dir into out_dir/<skill name>.zip and return the zip's path."""
    skill_dir = Path(skill_dir).resolve()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{skill_dir.name}.zip"

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(skill_dir.rglob("*")):
            if not file.is_file():
                continue
            relative = file.relative_to(skill_dir)
            if should_skip(relative):
                continue
            # e.g. "pdf-mp3-german-generator/scripts/dialog_to_mp3.py"
            zf.write(file, f"{skill_dir.name}/{relative.as_posix()}")
    return zip_path


def main():
    ap = argparse.ArgumentParser(description="Package a skill folder into a zip file.")
    ap.add_argument("skill_folder")
    ap.add_argument("--out", default="dist", help="output folder (default: dist)")
    args = ap.parse_args()

    if not validate(args.skill_folder):
        print("Validation failed, nothing was packaged.")
        return 1

    zip_path = build_zip(args.skill_folder, args.out)
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    for name in names:
        print("  " + name)
    print(f"Packaged {len(names)} files into {zip_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
