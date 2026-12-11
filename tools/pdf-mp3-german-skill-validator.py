#!/usr/bin/env python3
"""Static checks for a skill folder before testing or packaging.

Usage:
    python pdf-mp3-german-skill-validator.py <skill_folder>

Checks:
  1. SKILL.md exists and starts with a YAML frontmatter block
  2. frontmatter parses (PyYAML if installed, otherwise a strict fallback
     that catches the most common mistake: an unquoted ": " inside a value)
  3. name: lowercase letters, digits, hyphens; <= 64 chars
  4. description: present, <= 1024 chars, no angle brackets
  5. body length <= 500 lines (warning)
  6. every scripts/, references/ path mentioned in SKILL.md exists
  7. every Python script compiles
Exit code 1 if any error (warnings don't fail).
"""

import re
import sys
from pathlib import Path

# Parse frontmatter from a string. Returns a tuple (dict, str) of the frontmatter mapping and the rest of the text.
def parse_frontmatter(text: str):
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.S)

    # Check if frontmatter block exists
    if not m:
        raise ValueError("SKILL.md must start with '---', frontmatter, '---'")

    block = m.group(1)
    try:
        # Use PyYAML if available
        import yaml
        data = yaml.safe_load(block)

        # Check if frontmatter is a key-value mapping
        if not isinstance(data, dict):
            raise ValueError("frontmatter is not a key: value mapping")

        return data, text[m.end():]

    except ImportError:
        pass

    # Fallback: one "key: value" per line, continuation lines indented.
    data, key = {}, None

    # Parse each line of the frontmatter block
    for no, line in enumerate(block.splitlines(), 2):
        # Skip blank lines and comment lines
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1] in (" ", "\t") and key:
            value = line.strip()
            data[key] += " " + value
        else:
            k, sep, value = line.partition(":")
            if not sep:
                raise ValueError(f"line {no}: expected 'key: value'")
            key = k.strip()
            data[key] = value.strip()
        if not value.startswith(("'", '"', ">", "|")) and re.search(r":\s", value):
            raise ValueError(f"line {no}: unquoted ': ' inside a value; "
                             "rephrase or put the whole value in quotes")

    # Strip matching outer quotes, as YAML would
    for k, v in data.items():
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            data[k] = v[1:-1]

    return data, text[m.end():]

# main function
def main() -> int:

    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    skill_path = Path(sys.argv[1])
    errors, warnings = [], []

    skill_md = skill_path / "SKILL.md"

    # Check if SKILL.md exists
    if not skill_md.is_file():
        print(f"Error: {skill_md} is not a valid file.")
        sys.exit(1)

    # Read the content of SKILL.md
    text = skill_md.read_text(encoding="utf-8")

    try:
        fm, body = parse_frontmatter(text)
    except Exception as e:  # yaml.YAMLError or ValueError
        print(f"ERROR: frontmatter: {e}")
        sys.exit(1)

    # Validate the frontmatter fields
    raw_name = fm.get("name")
    name = "" if raw_name is None else str(raw_name).strip()

    if not name:
        errors.append("name is missing")
    else:
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
            errors.append(f"name '{name}': use lowercase letters, digits and hyphens")

        if len(name) > 64:
            errors.append(f"name is {len(name)} chars (max 64)")

        if folder := skill_path.resolve().name:
            if folder != name:
                errors.append(f"folder '{folder}' differs from name '{name}'")

    raw_desc = fm.get("description")
    desc = "" if raw_desc is None else str(raw_desc).strip()

    if not desc:
        errors.append("description is missing")

    if len(desc) > 1024:
        errors.append(f"description is {len(desc)} chars (max 1024)")

    if "<" in desc or ">" in desc:
        errors.append("description contains angle brackets")

    # Check body length
    body_lines = body.count("\n")
    if body_lines > 500:
        warnings.append(f"body is {body_lines} lines (aim for <= 500)")

    # Check that every scripts/ and references/ path mentioned in SKILL.md exists
    # Paths created at run time (git-ignored), so they are missing in a fresh clone
    runtime_paths = {"scripts/models"}
    for ref in sorted(set(re.findall(r"\b((?:scripts|references)/[\w./-]+\w)", body))):
        if ref in runtime_paths or any(ref.startswith(p + "/") for p in runtime_paths):
            continue
        if not (skill_path / ref).exists():
            errors.append(f"SKILL.md mentions {ref}, which does not exist")

    # Check that every Python script compiles
    for script in sorted(skill_path.glob("scripts/**/*.py")):
        try:  # compile in memory: never write __pycache__ into the skill
            compile(script.read_text(encoding="utf-8"), str(script), "exec")
        except UnicodeDecodeError as e:
            errors.append(f"{script}: not UTF-8 (byte {e.object[e.start]:#x} at position {e.start}); re-save it as UTF-8")
        except SyntaxError as e:
            errors.append(f"{script}:{e.lineno}: does not compile: {e.msg}")

    for w in warnings:
        print(f"WARNING: {w}")

    for e in errors:
        print(f"ERROR: {e}")

    print("OK" if not errors else f"FAILED: {len(errors)} error(s)")
    return sys.exit(1) if errors else sys.exit(0)

    



if __name__ == "__main__":
    sys.exit(main())