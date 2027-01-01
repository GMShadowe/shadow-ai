# Shadow

A local-first AI assistant. Everything runs on your own computer, models
via [Ollama](https://ollama.com), storage in SQLite, no servers, no
accounts, no data leaving the machine.

Built by [shadow](https://github.com/GMShadowe). 

## What's here

- `shadow-brain/` — Python (FastAPI) backend. Router → adapters → tools →
  model, streamed over SSE.
- `shadow-ui/` — React + Vite + Tailwind frontend.
- `shadow-app/` — the desktop app. Rust with [Tauri](https://tauri.app): opens the window, starts Ollama
  and the brain, and stops them when it quits.
- `shadow-web/` — the landing page. Next.js, Tailwind, shadcn/ui, three.js
  and GSAP.

`laya-fine-tune/` (training scratch space for the router) is not part of
this release yet.

On Windows there is a [test installer](https://github.com/GMShadowe/shadow-ai/releases). What works there and what hasn't been
tried is in [WINDOWS.md](WINDOWS.md), which also says how to run it from source.

## The desktop app

```bash
cd shadow-app && npm install
npm run bundle   # the app people download: shadow-app/src-tauri/target/release/bundle/
npm run dev      # the app on top of this folder's brain and the last `npm run build` of the UI
```

Needs Node, Rust and [uv](https://docs.astral.sh/uv/). The app brings its own Python; the only thing to install
beside it is Ollama, and it says so when it's missing. It isn't signed with an Apple certificate yet, so the first
time a Mac blocks it: System Settings - Privacy & Security - Open Anyway.

Chats, memory and settings are in `~/.shadow-app`, apart from the app. Replacing the app with a newer one keeps them.
To remove Shadow, delete the app and that folder.

## Running it from source

```bash
cd shadow-brain && source .venv/bin/activate && uvicorn server:app --host 127.0.0.1 --port 8765
cd shadow-ui && npm run dev
```

Both bind to localhost only.
