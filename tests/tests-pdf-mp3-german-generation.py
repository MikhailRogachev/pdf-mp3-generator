"""Tests for the pdf-mp3-german-generator skill and its validator.

Run from the project root:
    python -m pytest            (all fast tests)
    python -m pytest -v         (show every test name)
    python -m pytest -m slow    (only the end-to-end test; needs the voice models)

Sections:
    1. Validator on the real skill
    2. Validator on broken skills (built in a temporary folder)
    3. dialog_to_mp3.py unit tests: dialog format and voice choice (no voices needed)
    4. End-to-end: dialog file -> MP3 (skipped if the models are missing)
    5. Packaging: tools/package_skill.py
    6. Release versions: tools/next_version.py
"""
import importlib.util
import shutil
import subprocess
import sys
import types
import zipfile
from pathlib import Path

import pytest

# Paths are built from this file's location, so the tests work from any folder.
ROOT = Path(__file__).resolve().parent.parent
VALIDATOR = ROOT / "tools" / "pdf-mp3-german-skill-validator.py"
PACKAGER = ROOT / "tools" / "package_skill.py"
SKILL = ROOT / "pdf-mp3-german-generator"
SCRIPTS = SKILL / "scripts"
MODELS = SCRIPTS / "models"


# ---------------------------------------------------------------- helpers

def run_validator(folder):
    """Run the validator on a skill folder, like you would in a terminal."""
    return subprocess.run(
        [sys.executable, str(VALIDATOR), str(folder)],
        capture_output=True, text=True,
    )


def make_skill(tmp_path, frontmatter=None, body="Some instructions.\n", name="test-skill"):
    """Create a small skill folder with a SKILL.md and return its path.

    tmp_path is a pytest fixture: a fresh empty folder for each test,
    deleted automatically afterwards.
    """
    folder = tmp_path / name
    folder.mkdir()
    if frontmatter is None:
        frontmatter = f"name: {name}\ndescription: A small skill for tests."
    (folder / "SKILL.md").write_text(f"---\n{frontmatter}\n---\n{body}", encoding="utf-8")
    return folder


# ------------------------------------------- 1. validator on the real skill

def test_real_skill_passes():
    result = run_validator(SKILL)
    assert result.returncode == 0, result.stdout
    assert "OK" in result.stdout


def test_minimal_skill_passes(tmp_path):
    result = run_validator(make_skill(tmp_path))
    assert result.returncode == 0, result.stdout


# ---------------------------------------- 2. validator on broken skills

# parametrize runs the same test once per row: (frontmatter, expected error text)
@pytest.mark.parametrize("frontmatter, expected", [
    ("name:\ndescription: x",                    "name is missing"),
    ("name: test-skill\ndescription:",           "description is missing"),
    ("name: Bad_Name\ndescription: x",           "use lowercase"),
    ("name: other-name\ndescription: x",         "differs from name"),
    ("name: test-skill\ndescription: a <b> tag", "angle brackets"),
])
def test_bad_frontmatter_fails(tmp_path, frontmatter, expected):
    result = run_validator(make_skill(tmp_path, frontmatter=frontmatter))
    assert result.returncode == 1
    assert expected in result.stdout


def test_missing_skill_md_fails(tmp_path):
    result = run_validator(tmp_path)  # empty folder, no SKILL.md
    assert result.returncode == 1


def test_no_frontmatter_fails(tmp_path):
    folder = tmp_path / "test-skill"
    folder.mkdir()
    (folder / "SKILL.md").write_text("Just text, no frontmatter.\n", encoding="utf-8")
    result = run_validator(folder)
    assert result.returncode == 1
    assert "frontmatter" in result.stdout


def test_missing_path_fails(tmp_path):
    folder = make_skill(tmp_path, body="Run `scripts/missing.py`.\n")
    result = run_validator(folder)
    assert result.returncode == 1
    assert "scripts/missing.py" in result.stdout


def test_models_path_is_skipped(tmp_path):
    # scripts/models is created by setup_voices.sh, so it may be missing.
    folder = make_skill(tmp_path, body="Voices live in `scripts/models/`.\n")
    result = run_validator(folder)
    assert result.returncode == 0, result.stdout


def test_non_utf8_script_fails(tmp_path):
    folder = make_skill(tmp_path)
    (folder / "scripts").mkdir()
    # b"\xe7" is "ç" in Windows-1252, which is not valid UTF-8
    (folder / "scripts" / "bad.py").write_bytes(b'x = "\xe7"\n')
    result = run_validator(folder)
    assert result.returncode == 1
    assert "not UTF-8" in result.stdout


def test_syntax_error_fails(tmp_path):
    folder = make_skill(tmp_path)
    (folder / "scripts").mkdir()
    (folder / "scripts" / "broken.py").write_text("def f(:\n", encoding="utf-8")
    result = run_validator(folder)
    assert result.returncode == 1
    assert "does not compile" in result.stdout


# ------------------------------------- 3. dialog_to_mp3.py unit tests

@pytest.fixture
def dialog(monkeypatch):
    """Import dialog_to_mp3.py as a module.

    The script imports numpy, soundfile and piper at the top. The functions
    tested here (reading the dialog file, choosing voices) don't use them, so any that are not installed are replaced
    with empty stand-ins. monkeypatch undoes this after each test.
    """
    for name in ("numpy", "soundfile", "piper"):
        if importlib.util.find_spec(name) is None:
            fake = types.ModuleType(name)
            fake.PiperVoice = fake.SynthesisConfig = object
            monkeypatch.setitem(sys.modules, name, fake)

    spec = importlib.util.spec_from_file_location("dialog_to_mp3", SCRIPTS / "dialog_to_mp3.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_dialog(tmp_path, text):
    path = tmp_path / "dialog.txt"
    path.write_text(text, encoding="utf-8")
    return path


def test_read_dialog_two_speakers(dialog, tmp_path):
    path = write_dialog(tmp_path, "Anna/f|Hallo, wie geht es dir?\nTom/m|Danke, gut.\n")
    assert dialog.read_dialog(path) == [
        ("Anna", "f", "Hallo, wie geht es dir?"),
        ("Tom", "m", "Danke, gut."),
    ]


def test_read_dialog_gender_is_optional(dialog, tmp_path):
    path = write_dialog(tmp_path, "A|Hallo!\nB|Tschüss!\n")
    assert dialog.read_dialog(path) == [("A", None, "Hallo!"), ("B", None, "Tschüss!")]


def test_read_dialog_cleans_input(dialog, tmp_path):
    # extra spaces, uppercase /F, blank line, and "|" inside the text
    path = write_dialog(tmp_path, " Anna / F | Guten Morgen! \n\nTom|Ja | nein\n")
    assert dialog.read_dialog(path) == [("Anna", "f", "Guten Morgen!"), ("Tom", None, "Ja | nein")]


def test_read_dialog_skips_lines_without_separator(dialog, tmp_path):
    path = write_dialog(tmp_path, "Lektion 3\nA|Hallo!\n")
    assert dialog.read_dialog(path) == [("A", None, "Hallo!")]


@pytest.mark.parametrize("line, expected", [
    ("Anna/x|Hallo", "gender must be /m or /f"),
    ("|Hallo",       "missing speaker name"),
])
def test_read_dialog_bad_line_stops(dialog, tmp_path, line, expected):
    path = write_dialog(tmp_path, line + "\n")
    with pytest.raises(SystemExit, match=expected):
        dialog.read_dialog(path)


def test_read_dialog_empty_file_stops(dialog, tmp_path):
    path = write_dialog(tmp_path, "\n\n")
    with pytest.raises(SystemExit, match="No dialog lines"):
        dialog.read_dialog(path)


def test_assign_voices_by_gender(dialog):
    turns = [("Anna", "f", "..."), ("Tom", "m", "..."), ("Lisa", "f", "...")]
    voices, _ = dialog.assign_voices(turns)
    assert voices["anna"] == dialog.VOICES["f"][0]
    assert voices["tom"] == dialog.VOICES["m"][0]
    assert voices["lisa"] == dialog.VOICES["f"][1]   # second woman, second female voice


def test_assign_voices_same_speaker_any_case(dialog):
    # gender only on the first line, name written differently later
    turns = [("Anna", "f", "..."), ("ANNA", None, "..."), ("anna", None, "...")]
    voices, names = dialog.assign_voices(turns)
    assert voices == {"anna": dialog.VOICES["f"][0]}
    assert names == {"anna": "Anna"}


def test_assign_voices_legacy_a_and_b(dialog):
    voices, _ = dialog.assign_voices([("A", None, "..."), ("B", None, "...")])
    assert voices["a"] == dialog.VOICES["m"][0]
    assert voices["b"] == dialog.VOICES["f"][0]


def test_assign_voices_without_gender_alternates(dialog):
    voices, _ = dialog.assign_voices([("Max", None, "..."), ("Kim", None, "...")])
    assert voices["max"] in dialog.VOICES["m"]
    assert voices["kim"] in dialog.VOICES["f"]


def test_assign_voices_reuses_when_pool_runs_out(dialog, capsys):
    count = len(dialog.VOICES["m"])                     # one more man than male voices
    men = [(f"Mann{i}", "m", "...") for i in range(count + 1)]
    voices, _ = dialog.assign_voices(men)
    assert voices[f"mann{count}"] == dialog.VOICES["m"][0]   # wraps around to the first voice
    assert "shares a voice" in capsys.readouterr().err


def test_assign_voices_with_default_install(dialog, capsys):
    # setup_voices.sh installs only 1 male and 1 female voice by default
    pools = {"m": ["thorsten-medium"], "f": ["kerstin-low"]}
    turns = [("Anna", "f", "..."), ("Lisa", "f", "..."), ("Tom", "m", "...")]
    voices, _ = dialog.assign_voices(turns, pools)
    assert voices == {"anna": "kerstin-low", "lisa": "kerstin-low", "tom": "thorsten-medium"}
    assert "'Lisa' shares a voice" in capsys.readouterr().err


def test_assign_voices_no_voice_for_gender_stops(dialog):
    with pytest.raises(SystemExit, match="No female voice installed"):
        dialog.assign_voices([("Anna", "f", "...")], {"m": ["thorsten-medium"], "f": []})


def test_installed_voices_finds_model_files(dialog, tmp_path):
    # pretend only kerstin-low is installed: create an empty model file
    model = Path(dialog.model_path(tmp_path, "kerstin-low"))
    model.parent.mkdir()
    model.touch()
    assert dialog.installed_voices(tmp_path) == {"m": [], "f": ["kerstin-low"]}


def test_assign_voices_conflicting_gender_stops(dialog):
    with pytest.raises(SystemExit, match="marked both"):
        dialog.assign_voices([("Anna", "f", "..."), ("Anna", "m", "...")])


def read_setup_list(variable):
    """Return the voice names in a line like NAMES=(a b c) from setup_voices.sh."""
    setup = (SCRIPTS / "setup_voices.sh").read_text(encoding="utf-8")
    line = next(l for l in setup.splitlines() if l.startswith(variable + "=("))
    return line.split("(", 1)[1].split(")", 1)[0].split()


def test_setup_all_matches_script_voices(dialog):
    # setup_voices.sh --all must download exactly the voices the script can hand out,
    # except thorsten-low, which is only the fallback for thorsten-medium
    script_voices = dialog.VOICES["m"] + dialog.VOICES["f"]
    script_voices.remove("thorsten-low")
    assert sorted(read_setup_list("ALL_NAMES")) == sorted(script_voices)


def test_fallback_voice_is_usable(dialog):
    # if only the fallback voice is installed, the script can still use it
    assert "thorsten-low" in dialog.VOICES["m"]


def test_resample_changes_rate_not_duration(dialog):
    # The dialog fixture replaces numpy with an empty stand-in when it is not
    # installed (as on GitHub Actions), so skip unless the real numpy is loaded.
    np = dialog.np
    if not hasattr(np, "zeros"):
        pytest.skip("needs numpy")
    one_second = np.zeros(16000, dtype=np.float32)
    assert dialog.resample(one_second, 16000).size == dialog.SR   # still one second
    same = np.ones(100, dtype=np.float32)
    assert dialog.resample(same, dialog.SR) is same               # nothing to do


def test_setup_default_is_first_male_and_female(dialog):
    assert read_setup_list("NAMES") == [dialog.VOICES["m"][0], dialog.VOICES["f"][0]]


def test_fix_phonemes_merges_ich_laut(dialog):
    # "c" + combining cedilla (U+0327) becomes the single character "ç"
    assert dialog.fix_phonemes(["ɪ", "c", "̧"]) == ["ɪ", "ç"]


def test_fix_phonemes_drops_stray_cedilla(dialog):
    assert dialog.fix_phonemes(["a", "̧"]) == ["a"]


# --------------------------------------------------- 4. end-to-end (slow)

def can_run_end_to_end():
    has_packages = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile", "piper"))
    return MODELS.is_dir() and has_packages and shutil.which("ffmpeg") is not None


@pytest.mark.slow
@pytest.mark.skipif(not can_run_end_to_end(),
                    reason="needs scripts/models (run setup_voices.sh), piper, soundfile, numpy and ffmpeg")
def test_dialog_to_mp3_end_to_end(tmp_path):
    dialog_file = write_dialog(tmp_path, "Anna/f|Hallo Tom, wie geht es dir?\n"
                                         "Tom/m|Danke, gut.\n"
                                         "Herr Weber/m|Guten Tag!\n")
    mp3 = tmp_path / "output" / "test.mp3"   # the output folder does not exist yet

    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "dialog_to_mp3.py"), str(dialog_file), str(mp3)],
        capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stderr
    assert mp3.stat().st_size > 1000                            # a real MP3, not an empty file
    assert not (mp3.parent / "test.tmp.wav").exists()           # temp WAV was cleaned up
    for speaker in ("Anna", "Tom", "Herr Weber"):              # each speaker got a voice
        assert f"{speaker}: " in result.stdout


# ------------------------------------------------------------ 5. packaging

def run_packager(folder, out_dir):
    return subprocess.run(
        [sys.executable, str(PACKAGER), str(folder), "--out", str(out_dir)],
        capture_output=True, text=True,
    )


def zip_names(zip_path):
    with zipfile.ZipFile(zip_path) as zf:
        return zf.namelist()


def test_package_real_skill(tmp_path):
    result = run_packager(SKILL, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr

    names = zip_names(tmp_path / "pdf-mp3-german-generator.zip")
    # the skill folder is at the top of the zip
    assert "pdf-mp3-german-generator/SKILL.md" in names
    assert "pdf-mp3-german-generator/scripts/dialog_to_mp3.py" in names
    assert "pdf-mp3-german-generator/scripts/setup_voices.sh" in names
    assert all(name.startswith("pdf-mp3-german-generator/") for name in names)


def test_package_skips_junk(tmp_path):
    folder = make_skill(tmp_path)
    junk = [
        "scripts/models/voice/voice.onnx",    # downloaded voice model
        "scripts/__pycache__/tool.cpython-313.pyc",
        "lesson3.dialog.txt",
        "lesson3.mp3",
        "Thumbs.db",
    ]
    for path in junk + ["scripts/tool.py"]:
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text("x = 1\n", encoding="utf-8")

    result = run_packager(folder, tmp_path / "dist")
    assert result.returncode == 0, result.stdout + result.stderr

    names = zip_names(tmp_path / "dist" / "test-skill.zip")
    assert sorted(names) == ["test-skill/SKILL.md", "test-skill/scripts/tool.py"]


def test_package_stops_when_validation_fails(tmp_path):
    folder = make_skill(tmp_path, frontmatter="name: Bad_Name\ndescription: x")
    result = run_packager(folder, tmp_path / "dist")
    assert result.returncode == 1
    assert "nothing was packaged" in result.stdout
    assert not (tmp_path / "dist").exists()


# ------------------------------------------------------ 6. release versions

@pytest.fixture
def versions():
    """Import tools/next_version.py as a module."""
    spec = importlib.util.spec_from_file_location("next_version", ROOT / "tools" / "next_version.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("tags, kind, expected", [
    (["v1.0", "v2.1"],          "minor", "v2.2"),   # release from a branch
    (["v1.0", "v2.1"],          "major", "v3.0"),   # PR merged to master
    (["v2.1", "v2.10", "v2.9"], "minor", "v2.11"),  # numbers, not text: 10 > 9
    (["v3.0", "v2.4"],          "minor", "v3.1"),   # after v3.0, branch releases are v3.x
    (["v2.1", "test", "v2"],    "minor", "v2.2"),   # other tags are ignored
    ([],                        "major", "v1.0"),   # first release
])
def test_next_version(versions, tags, kind, expected):
    assert versions.next_version(tags, kind) == expected


def test_next_version_rejects_unknown_kind(versions):
    with pytest.raises(ValueError):
        versions.next_version(["v1.0"], "patch")
