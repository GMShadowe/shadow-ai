# Setting up Shadow on Windows

Written for a coding agent (Claude Code, Codex, Cursor or similar) working on the user's own Windows PC. A person can
follow it too. Give the agent this:

> Clone https://github.com/GMShadowe/shadow-ai and set up Shadow on this PC by following WINDOWS.md.

**There is an installer to test:** get the newest one from https://github.com/GMShadowe/shadow-ai/releases, install
[Ollama](https://ollama.com/download) and open it once, then run it (More info, then Run anyway: it isn't signed). Steps 1 to 3
are only for running Shadow from source or building it yourself.

**It is early.** On a clean Windows machine the app installs, opens and quits, and the brain's tests pass. Nobody has used it
on a real PC with a model yet, so expect to find problems. If one needs
a code change, tell the user what you changed, and offer to open an issue or a pull request.

## 1. What it needs

- Windows 10 or 11, 64-bit, with 8 GB of memory or more, and about 15 GB free to build the app and download a model.
- Installed with `winget` (ask the user first, and skip what is already there):

```powershell
winget install Git.Git OpenJS.NodeJS.LTS astral-sh.uv Ollama.Ollama Rustlang.Rustup
winget install Microsoft.VisualStudio.2022.BuildTools --override "--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
```

Rust and the Visual Studio tools are only for building the app (step 3), not for running from source. Open a new terminal
afterwards, so the commands are found. Open Ollama once.

Clone into a short path. Some of Python's packages have file names long enough to pass Windows' limit:

```powershell
git clone https://github.com/GMShadowe/shadow-ai C:\shadow
```

## 2. Run it from source first

This is the quickest way to see whether Shadow works on the PC. In one terminal:

```powershell
cd C:\shadow\shadow-brain
uv venv --python 3.14 .venv
uv pip install --python .venv -r requirements.txt
.venv\Scripts\python -m uvicorn server:app --host 127.0.0.1 --port 8765
```

In a second one:

```powershell
cd C:\shadow\shadow-ui
npm install
npm run dev
```

Open http://localhost:5173. Setup looks at the PC, suggests a model and downloads it. Keep the brain on 127.0.0.1: it can
run commands and must never be reachable from the network.

## 3. Build the app

```powershell
cd C:\shadow\shadow-ui
npm install
cd ..\shadow-app
npm install
npm run bundle
```

The installer ends up in `shadow-app\src-tauri\target\release\bundle\nsis\`. It isn't signed, so Windows SmartScreen warns
about it: More info, then Run anyway.

The app keeps chats, memory and settings in `%USERPROFILE%\.shadow-app`. If it doesn't start, look in `brain.log` there.
Running from source keeps its own data in `shadow-brain\data`.

## 4. Check it

- A normal question gets an answer.
- "Make a file called hello.txt that says hi" asks first or makes the file in `%USERPROFILE%\shadow_workspace`.
- Undo under that reply takes the file away again.
- Quitting the app leaves no `python.exe` of Shadow's running.

## What to tell the user

- **Commands aren't sandboxed on Windows.** On a Mac they can only write in the workspace; here nothing enforces that.
  Leave `run_command` on Ask in Settings - Tools, and read a command before allowing it.
- For the same reason Shadow refuses commands that delete files on Windows. That is on purpose. It deletes with its own file
  tools instead, which ask first.
- Deleting to the Recycle Bin has never been tried on Windows. Try it on a file that doesn't matter.
- Only NVIDIA graphics cards are recognised. With an AMD or Intel one, Shadow offers just the smallest model.
- These work only on a Mac for now: checking web pages it builds, reading text on the screen and in videos, changing a
  calendar, and asking about text selected in another app.
