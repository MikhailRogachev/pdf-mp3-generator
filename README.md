# pdf-mp3-generator

Claude skills that create MP3 audio for German language practice.

## Overview

The repository holds Claude skills for MP3 generation. Each skill lives in its own folder and is packaged on its own.

| Skill | What it does |
|---|---|
| `pdf-mp3-german-generator` | Reads a PDF, keeps only the German passages (dialogs and reading texts), and turns them into an MP3. Text in other languages is skipped. Each speaker gets their own voice, chosen by gender. |

```
pdf-mp3-german-generator/      the skill (this folder is what gets packaged)
  SKILL.md                     instructions Claude follows
  references/config.md         user settings: speed, pauses, output folder
  scripts/dialog_to_mp3.py     dialog file -> MP3 (Piper TTS + ffmpeg)
  scripts/setup_voices.sh      installs Python packages and voice models
tools/                         development helpers, not packaged
  pdf-mp3-german-skill-validator.py
  package_skill.py
  next_version.py
tests/                         pytest tests
```

## For users: download and install

### 1. Download

Go to the repository's **Releases** page on GitHub (right side of the main page, or `/releases` after the repository URL). Open the latest release and download **`pdf-mp3-german-generator.zip`** from its Assets. Don't unzip it if you use claude.ai.

### 2. Install

**claude.ai (web, desktop or mobile app)**
1. Turn on **Settings > Capabilities > Code execution and file creation** (called "Create and edit files" in newer layouts). Skills need it.
2. Click **Plugins** in the sidebar (or go to claude.ai/plugins), click **Add**, then **Upload plugin**, and choose the zip. In older layouts: **Customize > Skills**, **+**, **Create skill**, **Upload a skill**.
3. The skill appears in your list. Make sure it is switched on.

**Claude Code**
1. Unzip the file into your personal skills folder, so you get `~/.claude/skills/pdf-mp3-german-generator/SKILL.md` (on Windows: `%USERPROFILE%\.claude\skills\...`).
2. Start a new Claude Code session. The skill is picked up automatically.
3. Claude Code runs the scripts on your computer, so you need Python 3, `bash` (WSL or Git Bash on Windows), `ffmpeg` and `pdftotext`.

### 3. Use it

Attach or point Claude to a PDF and ask, for example:

> Convert the German parts of lesson3.pdf to MP3

> Mach aus den deutschen Dialogen in Kapitel5.pdf eine MP3

- **First use takes a few minutes:** Claude installs the Python packages and downloads 2 voices (about 160 MB). The voices come only from GitHub release pages (no Hugging Face), so Claude's code environment must be able to reach `github.com`, `release-assets.githubusercontent.com` and `pypi.org`. If the first source fails, a second GitHub source is tried automatically. If both are blocked, allow these hosts in the network setting under **Settings > Capabilities**.
- **More voices:** ask Claude to "install all voices" to get 3 male and 3 female voices (about 430 MB), so more speakers sound different.
- **Result:** Claude tells you where the MP3 is and which voice each speaker got. In claude.ai, download the MP3 from the chat.
- **Settings:** speed and pauses come from `references/config.md` inside the skill. You can also just ask, e.g. "make it slower" or "longer pauses between speakers".
- Only German text is voiced. Instructions, headings, page numbers and translations are skipped. Scanned PDFs without a text layer can't be read.

## Setup (development)

Requirements: Python 3, `bash`, `ffmpeg` and `pdftotext` (poppler). On Windows, use WSL or Git Bash for the shell script.

Install the Python packages and the voices:

```bash
bash pdf-mp3-german-generator/scripts/setup_voices.sh          # 1 male + 1 female voice, about 160 MB
bash pdf-mp3-german-generator/scripts/setup_voices.sh --all    # 3 male + 3 female voices, about 430 MB
```

The voices are saved in `pdf-mp3-german-generator/scripts/models/`, which is ignored by git. Running the script again skips voices that are already installed.

For development, also install pytest: `pip install pytest`.

## How to use

### With Claude

Install the released zip as described in [For users](#for-users-download-and-install), or test your local changes by building the zip yourself (see [Packaging](#packaging)) and uploading `dist/pdf-mp3-german-generator.zip` the same way.

### Running the script directly

Write a dialog file (UTF-8, one turn per line, `Speaker/g|Text`, where `/m` is male and `/f` is female):

```
Anna/f|Hallo Tom, wie geht es dir?
Tom/m|Danke, gut. Und dir?
Anna|Auch gut.
```

The gender is only needed on a speaker's first line. The old format `A|…` (male) and `B|…` (female) still works.

```bash
python3 pdf-mp3-german-generator/scripts/dialog_to_mp3.py dialog.txt output/lesson3.mp3 \
    --speed 1.1 --turn-gap 0.9 --sentence-gap 0.25
```

| Option | Meaning | Default |
|---|---|---|
| `--speed` | Piper length scale: 1.0 is normal, above 1.0 is slower | 1.1 |
| `--turn-gap` | pause between speakers, in seconds | 0.9 |
| `--sentence-gap` | pause between sentences, in seconds | 0.25 |
| `--models` | folder with the voice models | `scripts/models` |

The output folder is created if it doesn't exist. If there are more speakers of one gender than installed voices, they share a voice and the script prints a warning.

### Checking and testing

```bash
python tools/pdf-mp3-german-skill-validator.py pdf-mp3-german-generator   # static checks, prints OK or the errors
python -m pytest -v                                                       # all tests
python -m pytest -m slow                                                  # end-to-end test only, needs the voices
```

### Packaging

```bash
python tools/package_skill.py pdf-mp3-german-generator
```

This runs the validator first and stops if it finds errors. Then it creates `dist/pdf-mp3-german-generator.zip`, with the skill folder at the top of the zip. Voice models, `__pycache__`, generated MP3/WAV files and `*.dialog.txt` files are left out. The skill installs the voices on first use (step 2 in SKILL.md). `dist/` is ignored by git. Use `--out <folder>` to write the zip somewhere else.

### Releasing

Releases are built on GitHub by `.github/workflows/release.yml`. You never create tags yourself: the workflow picks the next version from the existing tags (`tools/next_version.py`), runs the tests, packages the skill and creates a GitHub Release with `pdf-mp3-german-generator.zip` attached.

| How | Version | Example |
|---|---|---|
| Merge a PR into `master` | next **major**, automatic | v2.1 → v3.0 |
| Run the workflow on any other branch | next **minor**, marked as pre-release | v2.1 → v2.2 |

Run it on a branch with one command (needs the GitHub CLI, `gh`):

```bash
gh workflow run release.yml --ref my-branch
```

or on GitHub: **Actions > Release > Run workflow**, then choose the branch.

The version always counts up from the highest tag in the repository, so after v3.0 a branch release is v3.1. Run on `master` by hand, the workflow makes a major release, the same as a merge. Pushing your own tag no longer starts a release. If a step fails, no tag or release is created; see the Actions tab for the log.
