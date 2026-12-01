# CS2 Web Radar — Code Documentation

An external Counter-Strike 2 radar that reads live game memory, and serves a
real-time radar web page (players, bomb, callouts, timers) plus optional
desktop overlay windows.

> Windows-only. Pure Python standard library for the core reader; Pillow only
> needed for the desktop overlay. No anti-cheat interaction — reads memory of
> the game process from an elevated host process.

---

## 1. High-level architecture

```
 tskmng.bat ──► launch.py ──► spawn host GUI process (Taskmgr / Steam)
                                │
                                │  inject python3XX.dll + bootstrap shellcode
                                ▼
                     radar runs INSIDE the host process
                     (_radar_runner.py → main.py)
                                │
              ┌─────────────────┴──────────────────┐
              ▼                                    ▼
      memory.py  (reads cs2.exe)           server.py (HTTP on :22000)
      players / bomb / map / grenades      serves web/ + /api/radar + SSE
              │                                    │
              └────────────► latest_snapshot ◄─────┘
                                                   │
                                    browser: index.html + radar.js
                                    desktop: overlay_native/exclusive.py
```

Every ~16 ms the radar loop builds a snapshot dict (`m_players`, `m_bomb`,
`m_map`, `m_grenades`, scores…) which the server pushes to clients over
Server-Sent Events at ~60 Hz.

---

## 2. Startup & injection chain

| File | Role |
|---|---|
| `tskmng.bat` | Launches `launch.py` (radar hosted inside a hidden host process; asks for UAC). |
| `stop.bat` | Runs `launch.py --stop` to shut the radar down. |
| `overlay.bat` | Starts the standalone Tkinter desktop overlay instead of the web UI. |
| `launch.py` | Requests admin once (UAC), spawns the host GUI process hidden, then injects the Python runtime into it. Uses `CreateProcessW` + `VirtualAllocEx` + `WriteProcessMemory` + `CreateRemoteThread`. Host choices: Task Manager (default) or Steam (`--steam`). Also owns graceful shutdown (`--stop`) and port probing. |
| `_shellcode.py` | Generates position-independent **x64 shellcode**: PEB walk → find kernel32 → resolve `LoadLibraryW`/`GetProcAddress` → load `python3XX.dll` from disk → call `Py_Main(argv)` with the runner script → exit thread. |
| `hollow.py` | Alternative launcher variant (process-hollowing style setup around Task Manager). |
| `_radar_runner.py` | First script executed inside the injected process: redirects stdio to devnull (GUI hosts have no console), sets up sys.path, then execs `main.py`. |
| `_host_runner.py` | Same idea for the *host* helper mode (`RADAR_HOST_MODE=host`) used when the radar is chained through a GUI host process. |
| `_inject_common.py` | Shared helper for both runners: `_hide_module()` unlinks the loaded Python DLLs from the process's three Ldr module lists so they don't appear in PEB-based enumeration. |
| `map_detect.py` | `MapDetectMixin`, inherited by `CS2MemoryReader`: all layered map-name detection (GlobalVars scan, auto-locate, entity-list designer names). |
| `_map_constants.py` | Map-name constants (`KNOWN_MAPS`, prefixes, blocklist, token regex) shared by the reader and the map-detection mixin. |
| `_offset_defaults.py` | Baked fallback offsets (`_DEFAULT_OFFSETS`) and the `_off()` resolver used across the reader and map detection. |
| `_cleanup_port.py` | Injected cleanup utility: inside the host it finds socket handles bound to port **22000** owned by that process and closes them so the radar server can re-bind after an unclean exit. Writes `cleanup_port.log`. |
| `disguise.py` | Cosmetic helpers to make the spawned host window look like a genuine Task Manager instance. |

---

## 3. Core backend

### `main.py`
Entry point. Wires everything together:
- loads `config.json` (`host`, `port`),
- creates `CS2Offsets`, `CS2MemoryReader`, `CS2DemoSimulator`,
- runs `radar_loop()` in a thread: every tick calls
  `memory_reader.get_radar_snapshot(offsets)` (or the demo simulator),
  stores it in `latest_snapshot`,
- starts the web server with `get_current_data` as the data provider,
- supports `/api/toggle_demo` to switch to simulated data.

### `offsets.py` + `offsets_data.json`
- Baked CS2 offsets (from a2x/cs2-dumper) so the radar never needs network at
  runtime.
- Two categories:
  - `"client.dll"` – global addresses (`dwGlobalVars`, `dwEntityList`,
    `dwViewMatrix`, …).
  - `"client.dll_client"` – schema/class field offsets (`C_CSPlayerPawn.m_iHealth`,
    `C_PlantedC4.m_flDefuseCountDown`, …).

### `memory.py` — the reader (largest module)
Class `CS2MemoryReader`: attach to `cs2.exe`, then per frame build a snapshot.
Map-name detection lives in `map_detect.MapDetectMixin`, which this class
inherits (see below); the baked offset fallbacks and the `_off()` resolver live
in `_offset_defaults.py`, and the map-name constants in `_map_constants.py`.

**Self-healing layout detection**
- `_detect_entity_layout()` – validates the baked `dwEntityList`; if stale,
  scans client.dll for the working entity-list pointer so player tracking
  survives game patches.
- `get_map_name()` – map detection with layered fallbacks:
  1. cached auto-located GlobalVars source,
  2. probe slots around `dwGlobalVars` for strings matching `de_*`/`cs_*`,
  3. extended ±0x2000 scan,
  4. **auto-locate**: scan client.dll static data for the real GlobalVars
     struct when the baked offset went stale after an update; caches it and
     live-patches the offset,
  5. entity designer-name fallback.
- `_get_curtime()` – game time via auto-located GlobalVars first, calibrated
  offset next, stale hardcoded RVAs only as last resort.

**Per-frame data produced**
- Players: team, health, armor, money, weapons (incl. carried C4 / defuse kit),
  position (game-scene-node origin), eye angle, flash state, kills/HS%,
  dead/disconnected tracking, ghost trails inputs.
- Bomb (`m_bomb`): planted flag, world position, A/B site (authoritative
  `m_nBombSite`, coordinate heuristics only as fallback), countdown timer
  (curtime-based with wall-clock calibration), defuse state + remaining defuse
  time (validated against `m_flDefuseLength`, wall-clock fallback while
  defusing), kit/no-kit, can-defuse-in-time verdict.
- Grenades: smokes (with timers), molotov/incendiary fires, projectile trails.
- Dropped weapons/C4, round timer, team scores, round history.

### `server.py`
`http.server` based:
- `/` → `web/index.html`, static files under `web/`.
- `/api/radar` → latest snapshot JSON (polling).
- `/api/stream` → SSE stream (~60 Hz).
- `/api/status` → small status JSON (map, demo flag, player count).
- `/api/toggle_demo`, `/api/shutdown` POST endpoints.

### `demo.py`
Offline simulator producing realistic snapshots (fake match on dust2) for
testing the frontend without the game.

---

## 4. Web frontend (`web/`)

| File | Role |
|---|---|
| `index.html` | Main radar page (settings panel, bomb alert widget, scoreboard…). |
| `overlay.html` | Browser-source overlay variant (transparent background, toggles). |
| `radar.js` | All rendering: canvas map draw, player markers w/ view cones & interpolation, bomb marker + blast radius, grenade rendering, bomb/defuse timers (client-side smoothing via `getEffective*Timer()`), audio alerts, settings persistence, SSE/polling client. |
| `constants.js` | `MAP_CONFIGS` — per-map world→pixel transform (`x`, `y`, `scale` for the 1024×1024 `radar.png`); `MAP_CALLOUTS` — real csnades.gg callout positions converted to world coordinates (sites/spawns from csnades radarPositions anchors); `MATCH_COLORS`. |
| `radar.css` | Styling. |
| `maps/de_*/radar.png` | 1024×1024 radar images. |
| `icons/`, agent pngs, `skins_map.json` | Assets. |

World↔pixel convention used everywhere:

```
world_x = cfg.x + pixel_x * scale        pixel_x = (world_x - cfg.x) / scale
world_y = cfg.y - pixel_y * scale        pixel_y = (cfg.y - world_y) / scale
```

Cache busting: HTML references `radar.js?v=1.0.10`.

---

## 5. Desktop overlays

| File | Role |
|---|---|
| `overlay_native.py` | Click-through, always-on-top transparent Tkinter overlay; draws map image, players, bomb, grenades itself from `/api/radar` (own copy of `MAP_CONFIGS`). Pan/zoom with mouse. |
| `overlay_exclusive.py` | Simpler bordered overlay window variant with the same drawing logic. |

---

## 6. Configuration

`config.json`

```json
{ "host": "0.0.0.0", "port": 22000 }
```

Logs: `launcher.log` (launcher events), console logging from `main.py`.

---

## 7. Maintenance notes (2026-08)

- CS2 patch **20/08** moved `client.dll` globals; `offsets_data.json` was
  refreshed from cs2-dumper (`dwGlobalVars` 34147680 → 34168136, etc.) and
  `get_map_name` gained the auto-locate fallback described above so future
  updates no longer break map detection.
- **Auto offset updater**: at startup `CS2Offsets.start_auto_update()` (enabled
  via config `auto_update_offsets`) downloads fresh globals + schema from
  cs2-dumper in a background thread, merges them live (field-level union so a
  partial fetch can never drop baked fields) and caches to
  `offsets_cache.json`, which is preferred over the baked file on next start.
- **Round/game state**: snapshot exposes `m_round_timer`, `m_is_freeze`,
  `m_is_warmup` and `m_overtime`; the web header shows WARMUP / FREEZE / OTn
  badges plus a round-history strip (`m_round_history`).
- **TTL page cache**: `read_bytes` caches 4 KB pages for 50 ms instead of a
  wholesale per-frame clear — one RPM fetch per page per frame, stale entries
  swept every 2 s; failed pages are negative-cached within the TTL.
- **Auto-calibrating community maps**: maps without a hardcoded `MAP_CONFIGS`
  entry (e.g. cs_agency) work via live calibration — `memory.py` tracks each
  map's observed world-coordinate bounds from player positions
  (`m_map_bounds`, persisted to `map_bounds.json`), and the frontend fits those
  bounds onto the radar image's opaque area to derive `{x, y, scale}`
  dynamically (refines as more of the map is explored, cached in localStorage).
  Radar images are fitted into a 1024×1024 transparent PNG under
  `web/maps/<map>/radar.png`.
- Defuse timer hardening: `m_flDefuseCountDown − curtime` is validated against
  `m_flDefuseLength`; invalid values fall back to wall-clock timing from the
  first frame the defuser was seen.
- Bomb site label now trusts `C_PlantedC4.m_nBombSite` (0=A, 1=B) directly;
  coordinate heuristics are only a fallback (ancient's old heuristic was
  inverted, overpass's matched neither site).

## 8. Bot-lobby / missing-map fixes (2026-10)

- **Port mismatch fixed**: the desktop overlays defaulted to port 22006 while
  the server listens on 22000 (`config.json`), so `overlay.bat` showed
  "CS2 NOT DETECTED" forever. Both overlays now read the port from
  `config.json` (CLI `--port` still wins).
- **Map detection**: `memory.py` now normalizes workshop/offline path strings
  (`maps/de_dust2.vpk` → `de_dust2`), knows modern maps (`de_train`,
  `cs_agency`, `de_lake`, `de_thera`, `de_mills`, `ar_*`…) plus community
  prefixes (`aim_`, `retake`, `surf`…), and ranks candidates (known >
  official-style > custom) instead of returning the first `de_*` hit.
- **No more silent dust2 substitution**: web UI and both overlays keep the
  real `m_map`, load `/maps/<map>/radar.png` on demand, derive the transform
  from live `m_map_bounds` (image-bbox fit when the PNG exists, canvas fit
  otherwise), and draw a grid + label when no image exists — never a wrong
  map. Fixed missing 30 s retry for 404 map images.
- Fixed a `ReferenceError` (`players` used before declaration) in
  `updateDefuseDecision` that threw on every frame while the bomb was
  planted, skipping scoreboard/spectate/killfeed updates.
- Removed stray lines in `_save_world_bounds` that silently disabled a
  memory-backend toggle ~30 s into every match.
- **Diagnostics**: `GET /api/debug` reports attach state, key offsets,
  entity-list pointers, map-name candidates, local controller and a player
  controller sample — open it while in-game when the radar sees nothing.
- **Offset refresh (2026-10-03)**: a CS2 update moved every `client.dll`
  global (`dwEntityList` 39145552→40982568, `dwGlobalVars` 34168136→35831448…)
  plus 33 schema fields, which blinded map + player detection. Baked
  `offsets_data.json` was refreshed from cs2-dumper (16 globals, 138 classes).
  The auto-updater now records its result (`source`, `last_update_ok/msg/at`,
  visible in `/api/debug`) so a failed refresh is no longer silent.
- **Lobby-proofing (2026-10-03)**: map auto-locate no longer latches onto
  leftover lobby/UI strings (it once stuck on garbage and even overwrote the
  good `dwGlobalVars` with it). It only latches strong names, only while a
  live entity system exists, cross-checks the latched map every frame so map
  changes can't stick, and a connection reset restores any live-patched
  offset. The reader also re-validates the attach every 5 s (catches CS2
  restarts/updates reusing the pid) and prefers the `cs2.exe` whose entity
  list actually reads sane. `/api/debug` now also reports all `cs2.exe`
  pids, the live module base vs. the stored one, and entity-scan stats.
- **Resumable entity-list scan (2026-10-03)**: a stale sentinel value (`1`)
  in the entity-list slot is truthy, so the old scan aborted after one slot
  every frame and never found players. The scan is now resumable (500 slots
  per snapshot across gapless windows), insane slot values are normalized to
  `0`, and lobby idling cools down instead of burning RPMs.
- **View direction (2026-10-03)**: eye yaw is read schema-driven from
  `C_CSPlayerPawn.m_angEyeAngles + 4` (the old hardcoded `0x3354` died with an
  update, freezing every cone). Desktop overlays read `m_eye_angle` now
  (they used `m_yaw`, which the backend never sends, so cones/arrows never
  drew there).
- **Spectate detection (2026-10-03)**: the observer-pawn handle was read from
  a hardcoded offset (`2328`, now `2352`) so spectating silently stopped
  resolving; it and `m_hObserverTarget` are schema-driven now.
