# Ness

A desktop AI assistant for Windows, built with Tauri 2, React and Python. Chat with it in the app or from the island, a small window that stays at the top of the screen.

## Features

- **Chat** with OpenAI or Anthropic models, using your own API key
- **Saved conversations**: Ness opens where you stopped, with the earlier conversations in a sidebar. They stay only on your computer, as plain text in `%APPDATA%\com.pires.ness\conversations`. An anonymous conversation is never saved
- **Island**: shows the conversation, takes messages and reports what Ness is doing. It hides behind fullscreen apps
- **Actions**: opens websites and downloads files, always asking for permission first, with progress and a stop button
- **Reminders and timers**: "remind me in 20 minutes" shows a countdown in the island, then alerts you
- **Notifications**: reminders always alert you, and requests for permission and finished downloads do when you are not looking at Ness. Finished replies can too. For each one, you choose the sound, which also plays while an app is in fullscreen, and whether Windows shows a notification
- **Private keys**: API keys are stored in the system credential vault
- Light, dark and system theme for the app, plus a glass theme for the island
- English and Brazilian Portuguese
- Tray icon and launch at startup

## Development

You need Node.js, Rust, the [Tauri system dependencies](https://v2.tauri.app/start/prerequisites/) and [uv](https://docs.astral.sh/uv/), which installs Python 3.14 if it is missing.

```bash
git clone https://github.com/gpires-codes/Ness.git
cd Ness
npm install
npm run tauri dev
```

The app starts the API by itself, on a free port. Add your API key in **Settings → AI Providers**.

### Tests

```bash
npx tsc --noEmit
npm test
cd src-tauri && cargo test --lib
cd ness-api && uv run pytest
```

### Installer

```bash
npm run installer
```

Packages the API with its own Python and creates the installer in `src-tauri/target/release/bundle/nsis/`. It is not signed, so Windows may show a warning when it runs. The output of the API is in `%LOCALAPPDATA%\com.pires.ness\logs\ness-api.log`.

## Project structure

```
src/              React interface
├─ pages/         app pages
├─ components/    chat and shared components
├─ island/        the island, a separate page
├─ core/          code shared by both pages, settings and API access
├─ app/           settings schema
└─ locales/       translations
src-tauri/        Rust: windows, tray and the API process
ness-api/         Python API: models, actions, permissions, reminders and saved conversations
```

The main window owns the conversation. The island only shows cards it receives and sends clicks back. See [PLAN.md](PLAN.md) (in Portuguese) for the decisions behind it and what comes next.

## License

[MIT](LICENSE)
