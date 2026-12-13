# <img src="src/app/ui/assets/square_logo.png" alt="" height="44" align="absmiddle"> ClarityScribe

**A desktop documentation assistant for clinicians working in Ukrainian.** ClarityScribe turns a recorded therapy session into a structured draft of the clinical record, so the clinician spends their time reviewing and deciding rather than typing.

**[Download the installer and see the product page →](https://adamchuk-y.github.io/clarity-scribe-landing/)**

## What it does

- **Saves documentation time.** Produces an intake medical card after the first session and a SOAP note after every session, built from the recording.
- **Keeps the clinician in control.** Every statement in a draft links to the transcript fragment and audio it came from. The clinician checks the evidence, edits the text and approves the document. Approved documents are read-only.
- **Shows progress across visits.** Speech measures such as pause ratio and speech rate are tracked per patient, with charts available from two approved sessions.
- **Fits existing workflows.** Sessions, medical cards and dynamics reports export to PDF.
- **Works with the clinic's own recorder.** The app imports a standard stereo WAV file, so no special hardware is needed.

ClarityScribe supports clinical judgment and does not replace it. Drafts and speech measures are prompts for review, not diagnoses. The clinician remains responsible for the content of every approved document.

## How it works

1. **Add a session.** Open a patient profile and import a stereo PCM WAV with one speaker per channel. By default, channel 0 is the clinician and channel 1 is the patient. If the recorder uses the opposite order, swap the channels in Settings before importing.
2. **Review the drafts.** Open a source timestamp to inspect the transcript evidence, edit the draft and save the changes. Approve the document to lock it.
3. **Track changes across visits.** After two approved sessions, the dynamics screen compares speech measures. The overview shows up to ten recent sessions; select a chart to see its full history.
4. **Export a report.** The session, medical card and dynamics screens each offer a PDF export.

The app processes one recording at a time. The clinician can keep working with other patients while it runs and return through the progress banner. If generation is interrupted, **Continue processing** resumes from the saved recording. **Replace recording** starts over and discards the session's drafts and saved edits.

## Data protection

Patient data stays on the clinic's computer, with one controlled exception: the text used to generate drafts.

| Stage | Where it runs | What leaves the computer |
| --- | --- | --- |
| Speech-to-text (Vosk) | Locally | Nothing |
| Detection of identifying text (GLiNER, pattern rules) | Locally | Nothing |
| Speech measures (pause ratio, speech rate, pitch, jitter) | Locally | Nothing |
| Draft generation (LLM) | Cloud provider | De-identified transcript text and, for SOAP notes, speech measures |
| Storage of audio, transcripts, contacts and approved documents | Locally | Nothing |

**De-identification before generation.** Before any request is sent, names, addresses, organizations, phone numbers, e-mail addresses, birth dates and other identifiers are replaced with placeholders. The mapping used to restore them is kept only on the local computer, and the original names are put back into the drafts after they return. The audio file never leaves the computer.

**Choice of provider.** Gemini is the default. Groq, Cerebras and OpenAI can be selected in Settings. The clinic supplies its own API key for the chosen provider, and that provider's terms apply to the de-identified text it receives. Document generation requires an internet connection.

**Important limits to be aware of:**

- **De-identification is automated.** It relies on a language model and pattern rules and cannot be guaranteed to catch every identifier, especially unusual names or indirect details. Clinicians should treat the transcript as sensitive and avoid recording more identifying detail than necessary.
- **The password is an access barrier, not encryption.** The app is protected by a password with a recovery key. Only salted scrypt hashes are stored, and repeated wrong attempts trigger increasing delays that survive restarts. The database and audio files are **not encrypted** by the app. Use full-disk encryption (BitLocker on Windows, FileVault on macOS) and restrict access to the operating-system user account.
- **The API key is stored locally.** It is kept in a `.env` file in the data directory. Protect that directory like the patient data.
- **Backups contain patient data in clear form.** See below.

## Backup and data location

All data lives in one data directory. The default is `%APPDATA%\clarityscribe` on Windows and `~/.clarityscribe` on macOS, containing the database (`clarityscribe.db`) and the `audio/` folder. An administrator can move it by setting `CLARITYSCRIBE_DATA_DIR`.

Settings offers export and import of all data as a single ZIP archive: a consistent database snapshot plus the session audio, with a manifest and schema version check on import. The archive does **not** include the API key or the password file, so a restored copy needs its own key and password. The archive itself is unencrypted. Store it on encrypted media and handle it as patient data.

## Requirements and limitations

- **Platform:** Windows and macOS. Installers for both are available from the [product page](https://adamchuk-y.github.io/clarity-scribe-landing/).
- **Language:** Ukrainian recordings and Ukrainian documents.
- **Audio format:** stereo WAV, PCM 16- or 24-bit, one speaker per channel. Float WAV is not supported, so choose PCM when exporting from an audio editor. Mono recordings or recordings with both speakers on one channel cannot be separated by speaker.
- **Recognition quality:** transcription uses the compact Ukrainian Vosk model. Accuracy depends on recording quality, and the clinician should review the transcript against the audio.
- **Connectivity:** needed only for draft generation. Everything else works offline.
- **Single instance:** one copy of the app can use a data directory at a time.

## Technical overview

| Area | Implementation |
| --- | --- |
| Platforms | Windows and macOS; the same codebase and data format on both |
| Interface | Python 3.12, PySide6 (Qt) desktop app |
| Speech recognition | Vosk (Ukrainian model), with optional punctuation restoration |
| De-identification | GLiNER zero-shot NER (runs on GPU when available: CUDA, or Metal on Apple Silicon), regex extractors, Ukrainian morphology (pymorphy3) for inflected names |
| Speech measures | Praat via parselmouth: pauses, tempo, response latency, pitch variation, jitter |
| Clinical drafts | Gemini, Groq, Cerebras or OpenAI through a common provider interface; structured JSON output validated against typed schemas |
| Output safeguards | Generated text may only use placeholders that appear in the source transcript; invalid output is regenerated once, then rejected |
| Storage | SQLite with a versioned schema |
| Architecture | Six independent services (transcription, biomarkers, clinical engine, privacy, longitudinal analysis, orchestration) with typed contracts, behind a single facade used by the interface |

## Run from source

The installer is the recommended way to use ClarityScribe. The steps below are for developers and evaluators. Run them from the repository root with Python 3.12 installed. Commands are given for Windows PowerShell and for the macOS Terminal.

**Demo mode** opens with sample patients and sessions. It needs no model downloads and no API key. Changes are kept in memory until the app is closed.

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements\base.txt -r requirements\app.txt
.\.venv\Scripts\python.exe -m src.app.main --stub
```

macOS (Terminal):

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements/base.txt -r requirements/app.txt
.venv/bin/python -m src.app.main --stub
```

**Full setup with real recordings.** Install the processing dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements\audio.txt -r requirements\biomarkers.txt -r requirements\llm.txt -r requirements\ner.txt
```

```bash
.venv/bin/python -m pip install -r requirements/audio.txt -r requirements/biomarkers.txt -r requirements/llm.txt -r requirements/ner.txt
```

Download the Ukrainian Vosk model and the GLiNER weights, including the GLiNER backbone. The [model guide](models/README.md) lists the expected folders and the optional punctuation model. Then create the configuration file and launch the app:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m src.app.main
```

```bash
[ -f .env ] || cp .env.example .env
.venv/bin/python -m src.app.main
```

| Setting | Purpose |
| --- | --- |
| `VOSK_MODEL_DIR` | Ukrainian speech recognition model, typically `models/vosk-model-small-uk-v3-small`. |
| `GLINER_MODEL_DIR` | Identifier detection model, typically `models/gliner_multi-v2.1`, with its local `backbone/`. |
| `CLARITYSCRIBE_DATA_DIR` | Optional location for `clarityscribe.db` and `audio/`. Defaults to `%APPDATA%\clarityscribe` on Windows and `~/.clarityscribe` on macOS. |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `CEREBRAS_API_KEY`, `OPENAI_API_KEY` | Key for the selected generation provider. It can also be entered and tested in the app's Settings. |

## License

Released under the [MIT License](LICENSE).
