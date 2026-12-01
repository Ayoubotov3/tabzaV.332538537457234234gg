# CS2 Web Radar

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows-blue.svg)](#)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)

An external **Counter-Strike 2 radar** that reads live game memory and serves it
to a browser in real time — players, bomb, grenades, callouts, and timers.

> ⚠️ **Windows only.** Requires Python 3.8+. For your own use / offline play.

---

## What it does

- **Live radar** of every player on the map, updated ~60×/second
- Bomb timer, defuse state, and blast radius
- Smokes, molotovs, and grenade trails
- Map callouts, per-map radar images, auto-detecting the current map
- Player stats: health, armor, money, weapons, K/D, flashes
- Works offline via a built-in match simulator (`/api/toggle_demo`)

Runs as a small web server on `http://localhost:22000`. Open it in any browser,
or use the bundled desktop overlay.

---

## Quick start

1. **Install Python 3.8+** for Windows from
   [python.org](https://www.python.org/downloads/) — tick **"Add Python to PATH"**
   during install.
2. *(Optional)* Install the desktop-overlay dependency:
   ```bat
   pip install -r requirements.txt
   ```
   The core radar needs nothing extra. `overlay.bat` installs Pillow by itself.
3. **Get the files** — clone or download this repo and keep the folder together
   (the `.bat` files run relative to their own folder).
4. **Double-click a launcher:**

| File | What it does |
|---|---|
| `tskmng.bat` | Radar inside **Task Manager** (asks for UAC) — **use this one** |
| `overlay.bat` | Standalone desktop overlay (installs Pillow) |
| `stop.bat` | Stops the radar |

Then open **http://localhost:22000** in your browser.

> CS2 offsets ship in `offsets_data.json` and auto-update from
> [cs2-dumper] at startup — no manual setup.

> The radar runs *inside* a host process (Task Manager / Steam) so it
> stays out of the way. No anti-cheat is touched — it only reads `cs2.exe` memory.

---

## How it works

```
tskmng.bat → launch.py → spawn hidden host process
                            │
                            │  inject Python runtime
                            ▼
            radar runs inside the host (main.py)
                            │
          ┌─────────────────┴──────────────────┐
          ▼                                    ▼
   memory.py (reads cs2.exe)          server.py (HTTP :22000)
   players / bomb / map               serves web/ + /api/radar + SSE
          │                                    │
          └────────► snapshot ◄────────────────┘
                          │
              browser: index.html + radar.js
```

Every ~16 ms the reader builds a snapshot which the server streams to clients
over Server-Sent Events.

---

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/radar` | Latest snapshot (JSON, polling) |
| `GET /api/stream` | Live SSE stream (~60 Hz) |
| `GET /api/status` | Small status (map, demo flag, player count) |
| `GET /api/debug` | Diagnostics — attach state, offsets, map candidates |
| `POST /api/toggle_demo` | Switch to the offline simulator |
| `POST /api/shutdown` | Stop the radar |

---

## Configuration

`config.json`

```json
{ "host": "0.0.0.0", "port": 22000 }
```

Logs: `launcher.log` (launcher) and console output from `main.py`.

---

## Extending

- **New maps** — drop a `1024×1024` `radar.png` into `web/maps/<map>/`.
  Maps without a hardcoded config are auto-calibrated from live player bounds.
- **Callout positions** live in `web/js/constants.js` (`MAP_CALLOUTS`).
- **Developers** — see [`CODEBASE.md`](CODEBASE.md) for a full module map and
  architecture notes.

---

## Notes

- Offsets are self-healing: if a CS2 update breaks them, the reader auto-locates
  the real pointers and refreshes from `cs2-dumper`.
- Unknown/community maps are supported — the frontend derives the transform
  from observed world bounds instead of drawing the wrong map.

---

## Disclaimer

For educational and personal use. Use at your own risk. Not affiliated with
Valve.

[cs2-dumper]: https://github.com/a2x/cs2-dumper
