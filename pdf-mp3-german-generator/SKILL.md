---
name: pdf-mp3-german-generator
description: Extracts only the German-language passages from a PDF that may contain several languages, and converts them into MP3 audio for German listening practice. Text in other languages is skipped. Use when the user wants German text from a PDF, textbook or worksheet read aloud or turned into audio, e.g. "convert the German parts of this PDF to MP3", "PDF vorlesen", "Hörtext erstellen".
---
# pdf-mp3-german-generator
The PDF to MP3 German Generator skill extracts only the German-language passages from a PDF that may contain several languages, and converts them into MP3 audio for German listening practice. Text in other languages is skipped. 
Paths below (`scripts/`, `references/`) are relative to this skill's folder, not to the project.

## Ground rules
- The skill only extracts German text from the PDF. Text in other languages is skipped.
- The skill determines how many actors are in the passage and uses a different voice for each actor. If there is only one actor, the skill uses a single voice.
- The skill assigns male and female voices to the actors. If there is only one actor, the skill uses a single voice.
- Use the current folder as a working folder. 
- The skill will create an `output` folder in the current folder to store the generated MP3 files.

## Workflow
1. **Settings.** Read `references/config.md`: --speed, --turn-gap, --sentence-gap, --output folder. 
   - If missing then use default values:   
     - --speed: 1.1
     - --turn-gap: 1
     - --sentence-gap: 0.9
     - --output_folder: output
2. **Setup.** The skill verifies that the voice models exist in `scripts/models/`. If the models don't exist, it runs `bash "<skill folder>/scripts/setup_voices.sh"`, where `<skill folder>` is the full path to this skill's folder. This installs 1 male and 1 female voice (about 160 MB). Run it with `--all` instead to install 3 male and 3 female voices (about 430 MB), only if the user asks for more voices. The voices are downloaded from GitHub release pages only (not Hugging Face), so the sandbox needs access to `github.com`, `release-assets.githubusercontent.com` and `pypi.org`. If the first source fails, the script falls back to Piper's own GitHub release (with `thorsten-low` instead of `thorsten-medium`); do not try other download sites. If both fail, tell the user which hosts must be allowed.
3. **Input.** The skill takes a PDF file as input from the current folder, selected by name.
   - The file name can be given with or without the `.pdf` extension.
4. The skill reads the PDF file and extracts the German text.
   - Extract the text with `pdftotext -layout "<file>.pdf" -` (if `pdftotext` is not available, use the `pypdf` Python package).
   - If the PDF has no text layer (a scanned PDF, extraction returns empty or almost empty text), tell the user the PDF is scanned and cannot be read, and exit.
   - Voice: German dialog lines and German reading passages.
   - Skip: headings, page numbers, exercise numbers, German exercise instructions (e.g. "Hören Sie…", "Lesen Sie…"), and translations into other languages.
   - Speaker labels such as "Anna:" are not voiced, but the line after the label is kept and used to tell the speakers apart.
5. If the text doesn't contain any German text, the skill will inform the user and exit.
6. **Dialog file.** Write the German text to `<pdf name>.dialog.txt` in the working folder (UTF-8, one turn per line). Each line is `Speaker/g|Text`:
   - `Speaker` is the speaker's name from the PDF (e.g. `Anna`, `Herr Weber`). Use the same name for all of that speaker's lines.
   - `/g` is the voice gender: `/m` for male, `/f` for female. Decide it from the name or the context, and write it on the speaker's first line at least.
   - Example: `Anna/f|Hallo Tom, wie geht es dir?` then `Tom/m|Danke, gut.`
   - For a reading passage with no speakers, use one narrator for every line, e.g. `Erzähler/m|…`.
   - The script gives every speaker a different installed voice of their gender. With the default setup (1 male, 1 female voice), speakers of the same gender share a voice; the script prints a warning but still creates the MP3.
7. **Generate.** Run the script with the values from Settings. It creates the output folder if needed:
   - `python3 "<skill folder>/scripts/dialog_to_mp3.py" "<pdf name>.dialog.txt" "<output folder>/<pdf name>.mp3" --speed <speed> --turn-gap <turn gap> --sentence-gap <sentence gap>`
8. **Result.** Tell the user the path of the MP3 file and which voice each speaker got (the script prints `Speaker: voice` for each), then delete `<pdf name>.dialog.txt`. If the script fails, show its error message and keep the dialog file so it can be checked. If it reports a missing voice, run `setup_voices.sh` (step 2) and try again.
