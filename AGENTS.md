# AGENTS.md

## Run

```bash
python src/main.py
```

Python 3.8+ required. No install step — run directly from repo root. `run.bat` uses `pythonw -m src.main` (no console window). Use `src.*` package imports throughout the app and tests.

Run regression tests from the repo root with `python -m unittest discover`.

## Making changes

- If a request would require a disproportionately complex workaround or a departure from project conventions and the user may be unaware of the cost, leave the affected code unchanged and explain the trade-off.
- Keep code concise, idiomatic, and consistent with the surrounding style. Favor straightforward implementations and avoid speculative safeguards or redundant abstractions.
- Review related features and modules before editing. Reuse or consolidate shared logic where it improves maintainability, and check compatibility with existing callers and saved data.

## Architecture

The application uses Python's standard library. Windows is the desktop target. Keep package imports absolute under `src`.

| Module | Responsibility |
| --- | --- |
| `main.py` | Application entry, main-window controls and translation lifecycle. `APP_VERSION` supplies the main title and Help. |
| `config.py` | Paths, supported languages, engine settings, defaults, validation and display names. |
| `storage.py` | `ConfigManager` and `HistoryManager`, shared JSON file locking and atomic writes. |
| `translator.py` | Language detection, translation requests, service clients and API response handling. |
| `tasks.py` | `WindowTasks` runs background work and delivers results on the Tk thread. |
| `widgets.py` | Tk styles, shared dialog geometry, ID-based choices and resizable text panes. |
| `settings.py` | Settings form, connection tests and saving changes. |
| `views.py` | History and Help windows, including the update controls. |
| `desktop.py` | Windows DPI and taskbar integration, clipboard monitoring and opening a local directory. |
| `updates.py` | GitHub release checks, package verification and handoff to the Windows update helper. |

## Configuration and storage

- `DEFAULT_CONFIG` defines supported fields and types. `normalize_config()` restores missing or invalid values and drops obsolete keys, including nested engine settings. Migrate renamed fields when their existing values should carry over.
- Persist engine and language IDs. `engine_names(config)` derives each window's labels from its configuration. Provider names must be distinct from other engine names. Old history records fall back to the first choice for an unknown ID.
- `BASE_DIR` is the project root in source mode and the EXE directory in packaged builds. `RESOURCE_DIR` locates bundled assets. The ignored `user_data/` directory can contain API keys and translated text.
- Load configuration before creating widgets. After startup, queue writes through the window's ordered configuration worker. Main-window preferences and settings submit separate field snapshots. Under the file lock each manager merges its local changes into the most recent file, preserving other windows' edits.
- Submit all history reads and writes for a window to the same ordered worker. Additions and deletions hold the lock from read through replacement. Use `get_all(raise_on_error=True)` where the UI distinguishes a read failure from an empty history. A zero limit pauses recording and keeps existing history accessible.

## Translation, settings and UI

- Construct the client before dispatch so settings and timeout belong to that request. A worker never calls Tk, including `after`. `WindowTasks` delivers futures on the main thread, runs independent network requests concurrently and lets accepted file writes finish on shutdown.
- Only the active `TranslationRequest` may update the result. Before starting queued work, recheck the pending text against the editor. Opening settings or restoring history cancels pending automatic translation.
- Add languages to `LANGUAGES` and check the Baidu and DeepL mappings. Google uses the configured codes directly. DeepL overrides the English target with `EN-US`.
- To add an engine, update its default fields, display name, translator factory and settings tab. Google and DeepL share the API mode definitions with the settings form. Both AI slots use `OpenAITranslator` and store optional translation instructions in the existing `domain` field.
- Settings keeps all tab widgets alive. Save validates every tab and applies the submitted snapshot on success. A later edit or tab switch invalidates a pending connection result.
- The main window packs the bottom bar first. `TextPanes` owns sash dragging, equal height changes and the two-line minimum. The blue translate button turns red during a request. The pin uses a checkbutton with the button style. All three choices share the arrowless combobox style.
- Clipboard monitoring runs only while enabled and outside settings. Starting it records the current copy, and the application's own copies advance that baseline.

## Packaging and updates

- `build.bat` stages builds in `build/` and publishes to `dist/River Translate/`. Preserve packaged `user_data/` across rebuilds and mode switches. Python 3.10.0 supports running from source only because PyInstaller excludes this interpreter version.
- Publish Windows x64 onedir ZIPs as `River.Translate.<tag>.windows-x64.zip` (legacy `River.Translate.<tag>.zip` also works). Include `River Translate/River Translate.exe` and `River Translate/_internal/`. Built-in updates require the SHA-256 supplied by GitHub. Source and onefile builds only check releases.
- Preserve `assets/apply-update.ps1` and the startup acknowledgement across onedir releases. The running version's helper replaces files only after approval and keeps the backup until the new app confirms startup.
