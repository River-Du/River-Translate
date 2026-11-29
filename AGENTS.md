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

The `src` package uses the Python standard library:

```
src/
├── config.py      — configuration defaults and validation, ConfigManager and HistoryManager
├── file_tasks.py  — ordered background file operations and Tk completion callbacks
├── translator.py  — language helpers + BaseTranslator + 5 engines + create_translator()
├── updates.py     — compare versions and check the latest GitHub release on demand
├── update_ui.py   — Help footer for checking, downloading, cancelling and confirming updates
├── windows_update.py — stage verified Windows x64 onedir packages; assets/apply-update.ps1 swaps them after exit
├── views.py       — settings, history and help windows, shared Tk geometry and fonts
└── main.py        — TranslatorApp, translation lifecycle and application entry
user_data/         — config.json and history.json (auto-generated at runtime, gitignored)
```

`config.py` `BASE_DIR` points to project root when run from source, and to the exe directory when frozen by PyInstaller. `RESOURCE_DIR` points to bundled resources in frozen mode. User data lives in `user_data/` relative to `BASE_DIR`. `save()` auto-creates the directory.

## Key conventions

- **No pip dependencies.** Keep the app on Python stdlib modules only.
- **Windows target.** DPI awareness via `ctypes.windll`, font is `Microsoft YaHei UI`.
- **Threading model.** Translation runs in `daemon=True` threads. UI updates via `root.after(0, callback)`. Never touch tkinter widgets from worker threads.
- **Configuration schema.** `DEFAULT_CONFIG` defines the supported keys, field types and defaults. Startup fills missing fields and drops obsolete ones, including inside each engine. Add a migration when renaming a field whose existing value should carry over.
- **ENGINE_NAMES is mutable at runtime.** AI1/AI2 display names come from config's `name` field and are synced to the global `ENGINE_NAMES` dict via `_sync_ai_names()`. The engine combo reads `ENGINE_NAMES.values()`.

## Engine layer (`translator.py`)

- Add supported languages to `LANGUAGES` in `config.py`. Google uses these codes directly. Check the Baidu and DeepL mappings in `translator.py`. DeepL derives its target codes from its source map, with a regional override for English.
- AI 1 and AI 2 use the same `OpenAITranslator` with independent settings. The existing `domain` key stores optional translation instructions appended to the system prompt.
- Google free: `translate.googleapis.com/translate_a/single` (GET, no auth). Cloud: `language/translate/v2` (POST, API key in header).
- DeepL and Google use `current_api` to select an interface. Config loading, settings and the translators share `coerce_engine_api_mode()` and `ENGINE_API_MODES` in `config.py`.

## Settings dialog (`SettingsDialog`)

- All tab frames created at init, shown/hidden via `pack_forget`. Widget references persist across tab switches.
- `_collect_values()` reads ALL tabs unconditionally (not just active) — prevents data loss on tab switch.
- Uses `_make_row` for AI tabs (label+entry same row) vs `_make_stacked_entry` for built-in engine tabs (label above entry). Match the pattern when adding fields.

## UI layout (`TranslatorApp._setup_ui`)

- Bottom bar packed first with `side=tk.BOTTOM` to prevent being pushed off-screen when window shrinks.
- `APP_VERSION` in `main.py` supplies the version for both the main window and Help.
- The translate action uses a blue `tk.Button` and turns red in terminate mode. The pin uses a `ttk.Checkbutton` with the shared `TButton` style to show its selected state. The three main-window comboboxes use the arrowless `Compact.TCombobox` style.
- Auto-translate uses `auto_translate_delay_ms` from the general settings. Editing the text restarts the timer. History restore cancels pending auto-translate to avoid overwriting.
- Clipboard polling runs only while enabled and outside settings. Enabling it or closing settings captures the current clipboard sequence before watching for new copies.

## Gotchas

- `user_data/` may contain API keys and translation text — `.gitignore` excludes the whole directory.
- `run.bat` uses `pythonw` (no console). If Python is not in PATH, user must adjust.
- Baidu API requires MD5 signature: `hashlib.md5(appid + text + salt + secret_key)`.
- When adding an engine, update `ENGINES`, `DEFAULT_ENGINE_NAMES`, `DEFAULT_CONFIG` and `SettingsDialog.TAB_LABELS`, then wire its settings fields into `_make_tab_frame` and collection. Include editable names in `_sync_ai_names()`. Tab order follows the engine defaults. The main window stores the selected engine ID in `config["current_engine"]`.
- The active `TranslationRequest` is shared by the worker and its completion callbacks. Only that request can finish the translation. Queued follow-ups also check the request ID and current input before starting.
- Translation and connection tests share `snapshot_translation_config()`, which copies the active engine settings and request timeout before starting a worker.
- `ConfigManager.load()` normalizes `current_engine`, `source_lang`, and `target_lang` to valid values; history restore still uses local UI fallbacks for old records.
- Each `ConfigManager` tracks its own last local snapshot. Saves merge changed fields into the latest file under a process lock, so closing one window preserves edits from another.
- Load the initial config before building the UI. Queue subsequent config writes on the window's configuration worker. The main window submits its preferences and the settings dialog submits its engine and numeric fields via `save_fields()`.
- History additions and single-record deletions hold the file lock from read through replacement. The main window and history dialog submit all history operations to the same single-worker queue. Tk polls completed futures while there are pending callbacks. Closing the app drains accepted writes. Use `get_all(raise_on_error=True)` to distinguish an unreadable file from an empty history.
- `_unique_engine_name` deduplicates AI display names against built-in engine names, appending a numeric suffix if needed.
- `build.bat` stages builds under `build/` and publishes the executable and runtime into `dist/River Translate/`. Packaged user data stays in place across rebuilds and mode switches.
- For built-in updates, publish the Windows x64 onedir ZIP as `River.Translate.<tag>.windows-x64.zip` (legacy `River.Translate.<tag>.zip` also accepted), with `River Translate/River Translate.exe` and `River Translate/_internal/` inside. Reserve these names for this platform and layout. GitHub's asset SHA-256 is required.
- Preserve the packaged update helper and startup acknowledgement across onedir releases. The old helper waits for approval before replacing files and keeps the backup until the new app confirms startup.
- PyInstaller does not support Python 3.10.0. Source execution still supports it, but `build.bat` rejects it and accepts other Python 3.8+ versions.
