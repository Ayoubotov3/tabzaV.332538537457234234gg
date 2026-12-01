#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hydra Radar Overlay  -  Fullscreen Transparent Click-Through
=============================================================
Works in CS2 EXCLUSIVE FULLSCREEN by using a fullscreen layered window.

How it works:
  - Window covers the ENTIRE screen with a transparent (invisible) background
  - This forces Windows to give CS2 up from exclusive GPU access (same trick
    Discord overlay / Steam overlay / Windows notifications use)
  - Mouse clicks pass through to CS2 everywhere EXCEPT directly over the radar
  - The radar is drawn in a corner - fully visible, draggable, resizable
  - Win32 HWND_TOPMOST re-asserted every 100ms so it never falls behind

Controls:
  - Drag the TOP BAR of the radar to move it
  - Drag EDGES / CORNERS of the radar to resize
  - Scroll wheel over radar = zoom
  - Right-click drag = pan map
  - Double-click = reset zoom/pan
  - Click gear icon = open settings

Usage: python overlay_native.py [--port 22000]
"""

import tkinter as tk
from tkinter import ttk
import threading
import json
import math
import time
import os
import ctypes
import ctypes.wintypes
import urllib.request
import argparse
from io import BytesIO

# ---------------------------------------------------------------------------
# Win32
# ---------------------------------------------------------------------------
user32   = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

HWND_TOPMOST     = -1
SWP_NOMOVE       = 0x0002
SWP_NOSIZE       = 0x0001
SWP_NOACTIVATE   = 0x0010
SWP_SHOWWINDOW   = 0x0040
GWL_EXSTYLE      = -20
GWL_STYLE        = -16
WS_EX_TOPMOST    = 0x00000008
WS_EX_LAYERED    = 0x00080000
WS_EX_TRANSPARENT= 0x00000020   # click-through
WS_EX_TOOLWINDOW = 0x00000080   # hide from alt-tab
WS_MINIMIZEBOX   = 0x00020000
LWA_COLORKEY     = 0x00000001
LWA_ALPHA        = 0x00000002

# Near-black used as the color-key (transparent). Avoid pure black (#000000)
# because some map textures are pure black.
CHROMA_KEY   = "#010203"          # tkinter color string
CHROMA_RGB   = 0x030201           # COLORREF  (0x00BBGGRR format)

def _set_ex_style(hwnd, add=0, remove=0):
    cur = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, (cur | add) & ~remove)

def _force_topmost(hwnd):
    user32.SetWindowPos(
        hwnd, HWND_TOPMOST, 0, 0, 0, 0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
    )

def _set_alpha(hwnd, a255):
    user32.SetLayeredWindowAttributes(hwnd, 0, max(10, min(255, a255)), LWA_ALPHA)

def _set_colorkey(hwnd):
    user32.SetLayeredWindowAttributes(hwnd, CHROMA_RGB, 255, LWA_COLORKEY)

def _get_cursor():
    pt = ctypes.wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y

# ---------------------------------------------------------------------------
# Optional PIL
# ---------------------------------------------------------------------------
try:
    from PIL import Image, ImageTk
    PIL_OK = True
except ImportError:
    PIL_OK = False

# ---------------------------------------------------------------------------
MAP_CONFIGS = {
    "de_dust2":   {"x": -2476, "y":  3239, "scale": 4.4},
    "de_mirage":  {"x": -3230, "y":  1713, "scale": 5.0},
    "de_inferno": {"x": -2087, "y":  3870, "scale": 4.9},
    "de_nuke":    {"x": -3453, "y":  2887, "scale": 7.0},
    "de_vertigo": {"x": -3168, "y":  1762, "scale": 4.0},
    "de_ancient": {"x": -2953, "y":  2164, "scale": 5.0},
    "de_anubis":  {"x": -2796, "y":  3328, "scale": 5.22},
    "cs_office":  {"x": -1838, "y":  1858, "scale": 4.1},
    "cs_italy":   {"x": -2647, "y":  2592, "scale": 4.6},
    "de_overpass":{"x": -4831, "y":  1781, "scale": 5.2},
    "de_cache":   {"x": -2000, "y":  3250, "scale": 5.5},
}
MATCH_COLORS = ["#00BFFF", "#00FF7F", "#FFD700", "#FF8C00", "#DA70D6"]

C_BG        = "#06080e"
C_BAR       = "#0a0f1c"
C_ACCENT    = "#00e5ff"
C_CT        = "#2b7aff"
C_T         = "#ff4b4b"
C_GREEN     = "#22c55e"
C_YELLOW    = "#eab308"
C_RED       = "#ef4444"
C_TEXT      = "#eef0f6"
C_MUTED     = "#4d566b"
C_SECONDARY = "#8891a8"

SETTINGS_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "overlay_settings.json"
)

TITLEBAR_H = 28
EDGE_GRAB  = 8
MIN_W      = 200
MIN_H      = 200


def _default_port():
    try:
        cfg_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "config.json"
        )
        with open(cfg_path, encoding="utf-8") as f:
            return int(json.load(f).get("port", 22000))
    except Exception:
        return 22000


# ===========================================================================
class HydraOverlay:

    def __init__(self, port=None):
        if port is None:
            port = _default_port()
        self.port    = port
        self.api_url = f"http://localhost:{port}/api/radar"

        # ── Data
        self._data_lock   = threading.Lock()
        self.current_data = None
        self.active_map   = "de_dust2"
        self._map_pil     = {}
        self._map_tk      = {}
        self._map_tk_sz   = {}
        self._map_fail_ts = {}
        self._img_bbox    = {}
        self._dyn_cfgs    = {}

        # ── Settings
        self.opacity      = 0.92
        self.radar_zoom   = 1.0
        self.pan_x        = 0.0
        self.pan_y        = 0.0
        self.show_names   = True
        self.show_rings   = True
        self.show_cones   = True
        self.enemies_only = False
        self.show_bomb    = True
        self.locked       = False
        self.resize_mode  = "free"

        # ── Radar position / size on screen
        sw = user32.GetSystemMetrics(0)
        sh = user32.GetSystemMetrics(1)
        self.screen_w = sw
        self.screen_h = sh
        self.radar_x  = sw - 390
        self.radar_y  = 60
        self.radar_w  = 370
        self.radar_h  = 420

        # ── Drag / resize
        self._dragging     = False
        self._drag_sx = self._drag_sy = 0
        self._drag_rx = self._drag_ry = 0

        self._resizing     = False
        self._resize_dir   = ""
        self._resize_sx = self._resize_sy = 0
        self._resize_rx = self._resize_ry = 0
        self._resize_rw = self._resize_rh = 0

        self._was_interactive = False   # for click-through toggling
        self._settings_win    = None

        # ── Bomb
        self._bomb_val = 0.0
        self._bomb_ts  = 0.0

        self._hwnd = None

        self._load_settings()
        self._build()
        self._init_win32()
        self._start_data_thread()
        self._render_tick()
        self._topmost_tick()
        self._clickthrough_tick()

    # -----------------------------------------------------------------------
    # BUILD
    # -----------------------------------------------------------------------
    def _build(self):
        self.root = tk.Tk()
        self.root.title("Hydra Overlay")

        # Fullscreen, covering entire screen
        self.root.geometry(
            f"{self.screen_w}x{self.screen_h}+0+0"
        )
        self.root.overrideredirect(True)

        # Transparent background color = chroma key
        self.root.configure(bg=CHROMA_KEY)
        self.root.wm_attributes("-transparentcolor", CHROMA_KEY)
        self.root.wm_attributes("-topmost", True)
        # Keep full alpha; transparency is via color-key not alpha
        self.root.wm_attributes("-alpha", 1.0)

        self.root.update()

        # Full-screen canvas, background = chroma (invisible)
        self.canvas = tk.Canvas(
            self.root,
            bg=CHROMA_KEY,
            highlightthickness=0,
            cursor="crosshair",
        )
        self.canvas.place(x=0, y=0,
                          width=self.screen_w,
                          height=self.screen_h)

        # Input bindings (only active when WS_EX_TRANSPARENT is OFF)
        self.canvas.bind("<ButtonPress-1>",   self._on_press)
        self.canvas.bind("<B1-Motion>",       self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<ButtonPress-3>",   self._pan_press)
        self.canvas.bind("<B3-Motion>",       self._pan_move)
        self.canvas.bind("<MouseWheel>",      self._wheel_zoom)
        self.canvas.bind("<Double-Button-1>", self._reset_view)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _init_win32(self):
        self._hwnd = self.root.winfo_id()

        # Remove minimize box so Windows doesn't minimize us
        style = user32.GetWindowLongW(self._hwnd, GWL_STYLE)
        user32.SetWindowLongW(self._hwnd, GWL_STYLE,
                               style & ~WS_MINIMIZEBOX)

        # Apply: TOPMOST + LAYERED + TRANSPARENT (click-through by default)
        _set_ex_style(self._hwnd,
                      add=WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_TRANSPARENT)

        # Set color-key (background becomes invisible)
        _set_colorkey(self._hwnd)

        _force_topmost(self._hwnd)

    # -----------------------------------------------------------------------
    # CLICK-THROUGH TOGGLE  (every 20 ms)
    # -----------------------------------------------------------------------
    def _clickthrough_tick(self):
        try:
            if not self._dragging and not self._resizing:
                mx, my = _get_cursor()
                over = self._pt_in_radar(mx, my)

                if over != self._was_interactive:
                    self._was_interactive = over
                    if over:
                        # Mouse over radar → allow interaction
                        _set_ex_style(self._hwnd,
                                      remove=WS_EX_TRANSPARENT)
                    else:
                        # Mouse outside radar → click-through
                        _set_ex_style(self._hwnd,
                                      add=WS_EX_TRANSPARENT)
            else:
                # While dragging/resizing, always interactive
                if not self._was_interactive:
                    self._was_interactive = True
                    _set_ex_style(self._hwnd, remove=WS_EX_TRANSPARENT)
        except Exception:
            pass
        self.root.after(20, self._clickthrough_tick)

    def _pt_in_radar(self, mx, my):
        rx, ry = self.radar_x, self.radar_y
        return (rx <= mx <= rx + self.radar_w and
                ry <= my <= ry + self.radar_h)

    def _pt_region(self, ex, ey):
        """
        Return region string for canvas event coords relative to screen.
        ex, ey are canvas coords (= screen coords because canvas starts at 0,0).
        """
        rx, ry = self.radar_x, self.radar_y
        rw, rh = self.radar_w, self.radar_h
        # Radar-local coords
        lx = ex - rx
        ly = ey - ry

        # Titlebar
        if 0 <= lx <= rw and 0 <= ly <= TITLEBAR_H:
            # Check if on settings/close button area (right ~60px)
            if lx > rw - 70:
                return "buttons"
            return "titlebar"

        # Edge grab zones
        in_w  = 0 <= lx <= rw
        in_h  = 0 <= ly <= rh
        if not (in_w and in_h):
            return "outside"

        on_n = ly <= TITLEBAR_H + EDGE_GRAB
        on_s = ly >= rh - EDGE_GRAB
        on_e = lx >= rw - EDGE_GRAB
        on_w = lx <= EDGE_GRAB

        if on_n and on_w: return "nw"
        if on_n and on_e: return "ne"
        if on_s and on_w: return "sw"
        if on_s and on_e: return "se"
        if on_n:          return "n"
        if on_s:          return "s"
        if on_e:          return "e"
        if on_w:          return "w"
        return "inside"

    # -----------------------------------------------------------------------
    # MOUSE EVENTS
    # -----------------------------------------------------------------------
    def _on_press(self, e):
        region = self._pt_region(e.x, e.y)

        if region == "outside":
            return
        if region == "buttons":
            self._handle_button_click(e.x, e.y)
            return
        if region == "titlebar":
            if not self.locked:
                self._dragging = True
                self._drag_sx  = e.x_root
                self._drag_sy  = e.y_root
                self._drag_rx  = self.radar_x
                self._drag_ry  = self.radar_y
            return
        if region != "inside" and not self.locked:
            # Edge resize
            self._resizing   = True
            self._resize_dir = region
            self._resize_sx  = e.x_root
            self._resize_sy  = e.y_root
            self._resize_rx  = self.radar_x
            self._resize_ry  = self.radar_y
            self._resize_rw  = self.radar_w
            self._resize_rh  = self.radar_h

    def _on_motion(self, e):
        if self._dragging and not self.locked:
            dx = e.x_root - self._drag_sx
            dy = e.y_root - self._drag_sy
            self.radar_x = self._drag_rx + dx
            self.radar_y = self._drag_ry + dy
            self._update_cursor(e.x, e.y)
            return
        if self._resizing and not self.locked:
            self._do_resize(e.x_root, e.y_root)
            self._update_cursor(e.x, e.y)
            return
        self._update_cursor(e.x, e.y)

    def _do_resize(self, mx, my):
        dx   = mx - self._resize_sx
        dy   = my - self._resize_sy
        d    = self._resize_dir
        can_h = self.resize_mode != "v-only"
        can_v = self.resize_mode != "h-only"

        nrx, nry = self._resize_rx, self._resize_ry
        nrw, nrh = self._resize_rw, self._resize_rh

        if "e" in d and can_h: nrw = max(MIN_W, self._resize_rw + dx)
        if "s" in d and can_v: nrh = max(MIN_H, self._resize_rh + dy)
        if "w" in d and can_h:
            delta = min(dx, self._resize_rw - MIN_W)
            nrw   = self._resize_rw - delta
            nrx   = self._resize_rx + delta
        if "n" in d and can_v:
            delta = min(dy, self._resize_rh - MIN_H)
            nrh   = self._resize_rh - delta
            nry   = self._resize_ry + delta

        self.radar_x, self.radar_y = nrx, nry
        self.radar_w, self.radar_h = nrw, nrh
        self._map_tk.clear()
        self._map_tk_sz.clear()

    def _on_release(self, e):
        was_drag   = self._dragging
        was_resize = self._resizing
        self._dragging  = False
        self._resizing  = False
        if was_drag or was_resize:
            self._save_settings()

    def _handle_button_click(self, ex, ey):
        rx  = self.radar_x
        rw  = self.radar_w
        lx  = ex - rx
        # Close button (rightmost ~26px)
        if lx > rw - 28:
            self._on_close()
            return
        # Settings button (next ~28px)
        if lx > rw - 56:
            self._open_settings()
            return
        # Force-top button (next ~28px)
        if lx > rw - 84:
            _force_topmost(self._hwnd)

    def _update_cursor(self, ex, ey):
        region = self._pt_region(ex, ey)
        cur_map = {
            "titlebar": "fleur",
            "buttons":  "hand2",
            "n": "sb_v_double_arrow", "s": "sb_v_double_arrow",
            "e": "sb_h_double_arrow", "w": "sb_h_double_arrow",
            "nw": "size_nw_se", "se": "size_nw_se",
            "ne": "size_ne_sw", "sw": "size_ne_sw",
            "inside": "crosshair",
        }
        cur = cur_map.get(region, "arrow")
        if self.canvas.cget("cursor") != cur:
            self.canvas.configure(cursor=cur)

    # -----------------------------------------------------------------------
    # ZOOM / PAN
    # -----------------------------------------------------------------------
    def _wheel_zoom(self, e):
        if not self._pt_in_radar(e.x_root, e.y_root):
            return
        f = 1.1 if e.delta > 0 else 0.9
        self.radar_zoom = max(0.3, min(5.0, self.radar_zoom * f))
        self._refresh_settings_ui()

    def _pan_press(self, e):
        if not self._pt_in_radar(e.x_root, e.y_root):
            return
        self._pan_sx = e.x - self.pan_x
        self._pan_sy = e.y - self.pan_y

    def _pan_move(self, e):
        if not self._pt_in_radar(e.x_root, e.y_root):
            return
        self.pan_x = e.x - self._pan_sx
        self.pan_y = e.y - self._pan_sy

    def _reset_view(self, e=None):
        if e and not self._pt_in_radar(e.x_root, e.y_root):
            return
        self.radar_zoom = 1.0
        self.pan_x = self.pan_y = 0.0
        self._refresh_settings_ui()

    def _refresh_settings_ui(self):
        if getattr(self, "_zoom_var", None):
            try:
                self._zoom_var.set(self.radar_zoom)
                if getattr(self, "_zoom_lbl", None):
                    self._zoom_lbl.configure(text=f"{self.radar_zoom:.1f}x")
            except Exception:
                pass

    # -----------------------------------------------------------------------
    # TOPMOST TICK  (every 100 ms)
    # -----------------------------------------------------------------------
    def _topmost_tick(self):
        try:
            _force_topmost(self._hwnd)
        except Exception:
            pass
        self.root.after(100, self._topmost_tick)

    # -----------------------------------------------------------------------
    # DATA POLLING
    # -----------------------------------------------------------------------
    def _start_data_thread(self):
        threading.Thread(target=self._poll_loop, daemon=True).start()

    def _poll_loop(self):
        backoff = 0.5
        while True:
            try:
                req = urllib.request.Request(
                    self.api_url, headers={"Accept": "application/json"}
                )
                with urllib.request.urlopen(req, timeout=2) as r:
                    data = json.loads(r.read())
                with self._data_lock:
                    self.current_data = data
                backoff = 0.05
            except Exception:
                with self._data_lock:
                    self.current_data = None
                backoff = min(backoff * 1.5, 5.0)
            time.sleep(backoff)

    # -----------------------------------------------------------------------
    # MAP IMAGES
    # -----------------------------------------------------------------------
    def _get_map_image(self, name, W, H):
        if not PIL_OK:
            return None
        if self._map_tk_sz.get(name) == (W, H):
            return self._map_tk.get(name)
        # Don't cache a 404 forever: retry a missing radar.png every 30 s so
        # dropping a new image into web/maps/<map>/ works without restart.
        if name not in self._map_pil or (
            self._map_pil[name] is None
            and time.time() - self._map_fail_ts.get(name, 0) > 30
        ):
            try:
                url = f"http://localhost:{self.port}/maps/{name}/radar.png"
                with urllib.request.urlopen(url, timeout=3) as r:
                    self._map_pil[name] = Image.open(BytesIO(r.read())).convert("RGBA")
            except Exception:
                self._map_pil[name] = None
                self._map_fail_ts[name] = time.time()
        raw = self._map_pil.get(name)
        if raw is None:
            return None
        photo = ImageTk.PhotoImage(raw.resize((W, H), Image.LANCZOS))
        self._map_tk[name]   = photo
        self._map_tk_sz[name] = (W, H)
        return photo

    # -----------------------------------------------------------------------
    # DYNAMIC MAP CONFIGS (maps without a hardcoded MAP_CONFIGS entry, e.g.
    # Train / Agency / workshop maps commonly used in bot lobbies)
    # -----------------------------------------------------------------------
    def _image_bbox(self, name):
        """Opaque-area bbox of web/maps/<name>/radar.png in 1024 space."""
        if not name:
            return None
        if name in self._img_bbox:
            return self._img_bbox[name]
        try:
            img = None
            disk = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "web", "maps", name, "radar.png",
            )
            if PIL_OK and os.path.exists(disk):
                img = Image.open(disk).convert("RGBA")
            elif PIL_OK and self._map_pil.get(name) is not None:
                img = self._map_pil.get(name)
            if img is None:
                return None
            bb = img.split()[-1].resize((256, 256)).getbbox()
            if not bb:
                return None
            k = img.width / 256.0
            x0, y0, x1, y1 = bb
            bbox = (x0 * k, y0 * k, (x1 - x0) * k, (y1 - y0) * k)
            self._img_bbox[name] = bbox
            return bbox
        except Exception:
            return None

    def _bounds_cfg(self, data):
        """Derive a MAP_CONFIGS-style transform from the live world bounds the
        backend reports (m_map_bounds), fitted onto the radar image."""
        b = (data or {}).get("m_map_bounds")
        if not b or not b.get("n"):
            return None
        try:
            wW = b["max_x"] - b["min_x"]
            wH = b["max_y"] - b["min_y"]
            cx = (b["min_x"] + b["max_x"]) / 2
            cy = (b["min_y"] + b["max_y"]) / 2
            if not (wW > 50 and wH > 50):
                return {"x": cx - 512 * 5.0, "y": cy + 512 * 5.0, "scale": 5.0}
            bx, by, bw, bh = 0.0, 0.0, 1024.0, 1024.0
            ib = self._image_bbox((data or {}).get("m_map", ""))
            if ib:
                bx, by, bw, bh = ib
            scale = max(wW / bw, wH / bh)
            pcx, pcy = bx + bw / 2, by + bh / 2
            return {"x": cx - pcx * scale, "y": cy + pcy * scale, "scale": scale}
        except Exception:
            return None

    def _map_cfg(self, data):
        """(map_name, transform) — never silently substitutes another map."""
        name = (data or {}).get("m_map", "de_dust2") or "de_dust2"
        if name in MAP_CONFIGS:
            return name, MAP_CONFIGS[name]
        b = (data or {}).get("m_map_bounds") or {}
        n = b.get("n", 0)
        cur = self._dyn_cfgs.get(name)
        if cur and n < (cur.get("n", 0) or 0) * 1.5:
            return name, cur
        cfg = self._bounds_cfg(data)
        if cfg:
            cfg["n"] = n
            self._dyn_cfgs[name] = cfg
            return name, cfg
        if cur:
            return name, cur
        return name, MAP_CONFIGS["de_dust2"]

    # -----------------------------------------------------------------------
    # RENDER
    # -----------------------------------------------------------------------
    def _render_tick(self):
        try:
            self._draw()
        except Exception:
            pass
        self.root.after(16, self._render_tick)

    def _draw(self):
        c  = self.canvas
        c.delete("all")
        rx, ry = self.radar_x, self.radar_y
        rw, rh = self.radar_w, self.radar_h
        # Canvas body height (below title bar)
        bh = rh - TITLEBAR_H

        with self._data_lock:
            data = self.current_data

        # ── Title bar ──────────────────────────────────────────────────────
        c.create_rectangle(rx, ry, rx+rw, ry+TITLEBAR_H,
                           fill=C_BAR, outline="#1a2040", width=1)

        # Status dot
        dot_col = (C_GREEN  if data and data.get("m_in_match")
                   else C_YELLOW if data and data.get("m_connected")
                   else C_RED)
        c.create_oval(rx+8, ry+10, rx+16, ry+18,
                      fill=dot_col, outline=dot_col)
        c.create_text(rx+22, ry+TITLEBAR_H//2,
                      text="HYDRA OVERLAY",
                      fill=C_ACCENT, font=("Arial", 8, "bold"), anchor="w")

        # Buttons (right side of title bar)
        btn_y = ry + TITLEBAR_H // 2
        # Close [X]
        c.create_text(rx+rw-14, btn_y, text="X",
                      fill=C_RED, font=("Arial", 9, "bold"), anchor="center",
                      tags="btn_close")
        # Settings [S]
        c.create_text(rx+rw-42, btn_y, text="S",
                      fill=C_SECONDARY, font=("Arial", 9), anchor="center",
                      tags="btn_settings")
        # Force-top [^]
        c.create_text(rx+rw-70, btn_y, text="^",
                      fill=C_ACCENT, font=("Arial", 10, "bold"), anchor="center",
                      tags="btn_top")

        # ── Radar body ─────────────────────────────────────────────────────
        body_top = ry + TITLEBAR_H
        has_game = (data is not None and
                    (data.get("m_in_match") or bool(data.get("m_players"))))

        if has_game:
            self._draw_map(c, data, rx, body_top, rw, bh)
            self._draw_entities(c, data, rx, body_top, rw, bh)
            if self.show_bomb:
                self._draw_bomb(c, data, rx, body_top, rw, bh)
        else:
            self._draw_waiting(c, data, rx, body_top, rw, bh)

        self._draw_status(c, data, rx, body_top, rw, bh)

        # ── Border ─────────────────────────────────────────────────────────
        c.create_rectangle(rx, ry, rx+rw, ry+rh,
                           outline="#1a2040", width=1, fill="")

        # Resize corner indicator (SE)
        if not self.locked:
            for i in range(3):
                o = i * 4 + 3
                c.create_line(rx+rw-o, ry+rh, rx+rw, ry+rh-o,
                              fill="#00e5ff44", width=1)

    # ── Map background ──────────────────────────────────────────────────────
    def _draw_map(self, c, data, rx, ry, rw, rh):
        name, _cfg = self._map_cfg(data)
        self.active_map = name

        photo = self._get_map_image(name, rw, rh)
        if photo:
            c.create_image(rx, ry, anchor="nw", image=photo)
            c.create_rectangle(rx, ry, rx+rw, ry+rh,
                               fill=C_BG, stipple="gray25", outline="")
        else:
            c.create_rectangle(rx, ry, rx+rw, ry+rh, fill="#080d18", outline="")
            step = max(rw, rh) // 8
            for x in range(rx, rx+rw+step, step):
                c.create_line(x, ry, x, ry+rh, fill="#0d1428", width=1)
            for y in range(ry, ry+rh+step, step):
                c.create_line(rx, y, rx+rw, y, fill="#0d1428", width=1)
            c.create_text(rx+rw//2, ry+rh//2, text=name.upper(),
                          fill="#0d1830", font=("Arial", max(10, rw//14), "bold"))

    # ── World -> screen coords ──────────────────────────────────────────────
    def _w2s(self, wx, wy, cfg, rx, ry, rw, rh):
        px = (wx - cfg["x"]) / cfg["scale"]
        py = (cfg["y"] - wy) / cfg["scale"]
        cx = rx + (px / 1024.0) * rw
        cy = ry + (py / 1024.0) * rh
        # Zoom around radar centre + pan
        cxc = rx + rw / 2
        cyc = ry + rh / 2
        cx2 = cxc + (cx - cxc) * self.radar_zoom + self.pan_x
        cy2 = cyc + (cy - cyc) * self.radar_zoom + self.pan_y
        return cx2, cy2

    # ── Entities ────────────────────────────────────────────────────────────
    def _draw_entities(self, c, data, rx, ry, rw, rh):
        _name, cfg = self._map_cfg(data)
        players    = data.get("m_players") or []
        local_team = data.get("m_local_team", 3)
        dot_r = max(4, min(18, int(min(rw, rh) * 0.033 * self.radar_zoom)))

        # Bomb
        bomb = data.get("m_bomb") or {}
        bpos = bomb.get("m_position") or {}
        if bomb.get("m_planted") and (bpos.get("x") or bpos.get("y")):
            bx, by = self._w2s(bpos["x"], bpos["y"], cfg, rx, ry, rw, rh)
            r = int(dot_r * 1.1)
            site = bomb.get("m_bomb_site", "A")
            defusing = bomb.get("m_defusing")
            b_col = "#a855f7" if defusing else "#ef4444"
            b_out = "#d8b4fe" if defusing else "#fca5a5"
            c.create_oval(bx-r-4, by-r-4, bx+r+4, by+r+4, outline=b_col, width=1)
            c.create_oval(bx-r, by-r, bx+r, by+r, fill=b_col, outline=b_out, width=2)
            c.create_text(bx, by, text=site, fill="#ffffff", font=("Arial", max(7, int(r * 0.9)), "bold"), anchor="center")
        elif not bomb.get("m_planted"):
            dc4 = data.get("m_dropped_c4") or (bpos if (bpos.get("x") or bpos.get("y")) and not bomb.get("m_carried") else None)
            if dc4 and (dc4.get("x") or dc4.get("y")):
                bx, by = self._w2s(dc4["x"], dc4["y"], cfg, rx, ry, rw, rh)
                r = int(dot_r * 0.8)
                c.create_oval(bx-r, by-r, bx+r, by+r, fill=C_YELLOW, outline="#f59e0b", width=2)

        # Grenades
        for g in (data.get("m_grenades") or []):
            gp = g.get("m_position")
            if not gp: continue
            gx, gy = self._w2s(gp["x"], gp["y"], cfg, rx, ry, rw, rh)
            t = (g.get("m_type") or "").lower()
            col = ("#ff6400" if "molotov" in t or "incendia" in t
                   else "#999999" if "smoke" in t
                   else "#ffffaa" if "flash" in t else "#ff5050")
            r = max(3, int(dot_r * 0.4))
            c.create_oval(gx-r, gy-r, gx+r, gy+r, fill=col, outline="")

        # Players
        for p in players:
            pos = p.get("m_position")
            if not pos or p.get("m_is_disconnected"): continue
            if self.enemies_only and p.get("m_team") == local_team and not p.get("m_is_local"):
                continue
            px, py = self._w2s(pos["x"], pos["y"], cfg, rx, ry, rw, rh)
            is_dead = p.get("m_is_dead") or (p.get("m_health", 100) <= 0)
            team    = p.get("m_team", 2)
            yaw     = p.get("m_eye_angle", p.get("m_yaw"))
            cidx    = p.get("m_color", 0)
            col     = (MATCH_COLORS[abs(int(cidx)) % len(MATCH_COLORS)]
                       if isinstance(cidx, int) else (C_CT if team == 3 else C_T))
            if p.get("m_has_bomb"): col = C_YELLOW

            if is_dead:
                r = max(3, int(dot_r * 0.5))
                c.create_line(px-r, py-r, px+r, py+r, fill=C_RED, width=2)
                c.create_line(px+r, py-r, px-r, py+r, fill=C_RED, width=2)
                continue

            # Health ring
            if self.show_rings:
                hp = max(0, min(100, p.get("m_health", 100)))
                rc = C_GREEN if hp > 50 else (C_YELLOW if hp > 25 else C_RED)
                r2 = dot_r + 3
                c.create_arc(px-r2, py-r2, px+r2, py+r2,
                             start=90, extent=360, outline="#1a1e2e", width=2, style="arc")
                if hp > 0:
                    c.create_arc(px-r2, py-r2, px+r2, py+r2,
                                 start=90, extent=-int(3.6 * hp),
                                 outline=rc, width=2, style="arc")

            # View cone
            if self.show_cones and yaw is not None:
                yr = math.radians(yaw)
                cl = dot_r * 4
                ca = 0.35
                pts = [px, py]
                for i in range(11):
                    a = yr - ca + (2 * ca * i / 10)
                    pts += [px + math.cos(a) * cl, py + math.sin(a) * cl]
                fill = "#2b7aff2a" if team == 3 else "#ff4b4b2a"
                if len(pts) >= 6:
                    try: c.create_polygon(pts, fill=fill, outline="", smooth=True)
                    except: pass

            # Glow
            try:
                rc2 = int(col[1:3], 16) // 5
                gc2 = int(col[3:5], 16) // 5
                bc2 = int(col[5:7], 16) // 5
                glow = f"#{rc2:02x}{gc2:02x}{bc2:02x}"
            except: glow = "#111111"
            gr = dot_r + 5
            c.create_oval(px-gr, py-gr, px+gr, py+gr, fill=glow, outline="")

            # Dot
            brd = "#ffffff" if p.get("m_is_local") else col
            c.create_oval(px-dot_r, py-dot_r, px+dot_r, py+dot_r,
                          fill=col, outline=brd,
                          width=2 if p.get("m_is_local") else 1)

            # Arrow
            if yaw is not None:
                yr = math.radians(yaw)
                al = dot_r * 1.8
                ax = px + math.cos(yr) * (dot_r + al)
                ay = py + math.sin(yr) * (dot_r + al)
                c.create_line(px + math.cos(yr) * dot_r,
                              py + math.sin(yr) * dot_r,
                              ax, ay, fill=col, width=2,
                              arrow="last", arrowshape=(6, 8, 3))

            # Name
            if self.show_names and p.get("m_name"):
                nm = p["m_name"]
                if len(nm) > 10: nm = nm[:9] + "."
                fs = max(7, min(10, int(dot_r * 0.85)))
                bold = "bold" if p.get("m_is_local") else ""
                c.create_text(px+1, py-dot_r-5+1, text=nm,
                              font=("Arial", fs, bold), fill="#000", anchor="s")
                c.create_text(px, py-dot_r-5, text=nm,
                              font=("Arial", fs, bold), fill="#fff", anchor="s")

    # ── Waiting ─────────────────────────────────────────────────────────────
    def _draw_waiting(self, c, data, rx, ry, rw, rh):
        c.create_rectangle(rx, ry, rx+rw, ry+rh, fill="#060810", outline="")
        cx, cy = rx + rw // 2, ry + rh // 2
        t   = time.monotonic()
        r   = min(rw, rh) * 0.22
        sw  = int(t * 60) % 360
        c.create_arc(cx-r, cy-r, cx+r, cy+r,
                     start=0, extent=360, outline="#0a2a30", width=14, style="arc")
        c.create_arc(cx-r, cy-r, cx+r, cy+r,
                     start=sw, extent=80, outline=C_ACCENT, width=2, style="arc")
        pr = 5 + 2 * abs(math.sin(t * 3))
        c.create_oval(cx-pr, cy-pr, cx+pr, cy+pr, fill=C_ACCENT, outline=C_ACCENT)
        nc = data is None or not data.get("m_connected")
        l1 = "CS2 NOT DETECTED" if nc else "WAITING FOR MATCH"
        l2 = "Launch CS2 to connect." if nc else "Join a match."
        fs1 = max(10, int(min(rw, rh) * 0.046))
        fs2 = max(8,  int(min(rw, rh) * 0.032))
        c.create_text(cx, cy+r+fs1*1.4, text=l1,
                      fill=C_ACCENT, font=("Arial", fs1, "bold"), anchor="center")
        c.create_text(cx, cy+r+fs1*1.4+fs2*1.8, text=l2,
                      fill=C_SECONDARY, font=("Arial", fs2), anchor="center")

    # ── Bomb ────────────────────────────────────────────────────────────────
    def _draw_bomb(self, c, data, rx, ry, rw, rh):
        bomb = data.get("m_bomb") or {}
        if not bomb.get("m_planted"): return
        raw = bomb.get("m_timer", 0)
        if isinstance(raw, (int, float)) and 0 < raw <= 60:
            cur = self._bomb_time()
            if self._bomb_val <= 0 or abs(cur - raw) > 1.2:
                self._bomb_val = raw
                self._bomb_ts  = time.monotonic()
        t    = self._bomb_time()
        site = bomb.get("m_bomb_site", "A")
        defusing = bomb.get("m_defusing")
        txt = (f"DEFUSING {site}  {self._fmt(t)}" if defusing
               else f"C4 PLANTED {site}  {self._fmt(t)}")
        bg  = "#eab30826" if defusing else "#eab3081a"
        fg  = C_YELLOW
        bd  = C_YELLOW
        fs  = max(9, int(min(rw, rh) * 0.04))
        bh  = fs + 14
        bx, by_ = rx+10, ry+rh-bh-8
        c.create_rectangle(bx, by_, bx+rw-20, by_+bh,
                           fill=bg, outline=bd, width=1)
        c.create_text(bx+(rw-20)//2, by_+bh//2, text=txt,
                      fill=fg, font=("Arial", fs, "bold"), anchor="center")

    def _bomb_time(self):
        if self._bomb_val > 0:
            return max(0.0, self._bomb_val - (time.monotonic() - self._bomb_ts))
        return 40.0

    def _fmt(self, t):
        t = max(0.0, t)
        return f"{int(t)//60}:{int(t)%60:02d}" if t >= 10 else f"{t:.1f}s"

    # ── Status ──────────────────────────────────────────────────────────────
    def _draw_status(self, c, data, rx, ry, rw, rh):
        if data is None:              txt, col = "Disconnected", C_RED
        elif data.get("m_is_demo"):   txt, col = "Demo", C_ACCENT
        elif not data.get("m_connected"): txt, col = "CS2 Offline", C_RED
        elif not data.get("m_in_match"):  txt, col = "In Lobby", C_SECONDARY
        else:                             txt, col = "LIVE", C_GREEN
        fs = max(8, int(min(rw, rh) * 0.03))
        c.create_text(rx+5, ry+rh-5, text=txt, fill=col,
                      font=("Arial", fs), anchor="sw")
        if data and data.get("m_map"):
            c.create_text(rx+rw-5, ry+rh-5, text=data["m_map"].upper(),
                          fill="#0d1830", font=("Arial", max(8, int(min(rw,rh)*0.04)), "bold"),
                          anchor="se")

    # -----------------------------------------------------------------------
    # SETTINGS WINDOW
    # -----------------------------------------------------------------------
    def _open_settings(self):
        if self._settings_win and self._settings_win.winfo_exists():
            self._settings_win.lift()
            return
        self._build_settings()

    def _build_settings(self):
        sw = tk.Toplevel(self.root)
        sw.title("Overlay Settings")
        sw.configure(bg="#080d18")
        sw.wm_attributes("-topmost", True)
        sw.resizable(False, False)
        sw.geometry(f"280x620+{self.radar_x + self.radar_w + 8}+{self.radar_y}")
        self._settings_win = sw

        def section(text):
            tk.Frame(sw, bg="#080d18", height=6).pack()
            f = tk.Frame(sw, bg="#080d18")
            f.pack(fill="x", padx=12, pady=(4, 1))
            tk.Label(f, text=text.upper(), bg="#080d18", fg=C_ACCENT,
                     font=("Arial", 7, "bold")).pack(side="left")
            tk.Frame(sw, bg="#0d1830", height=1).pack(fill="x", padx=12, pady=(0, 4))

        def slider_row(lbl, var, lo, hi, fmt, on_ch):
            row = tk.Frame(sw, bg="#080d18")
            row.pack(fill="x", padx=12, pady=2)
            top = tk.Frame(row, bg="#080d18"); top.pack(fill="x")
            tk.Label(top, text=lbl, bg="#080d18", fg=C_TEXT,
                     font=("Arial", 9)).pack(side="left")
            vl = tk.Label(top, text=fmt(var.get()), bg="#080d18",
                          fg=C_ACCENT, font=("Courier", 9, "bold"))
            vl.pack(side="right")
            def upd(v): vl.configure(text=fmt(float(v))); on_ch(float(v))
            ttk.Scale(row, orient="horizontal", from_=lo, to=hi,
                      variable=var, command=upd).pack(fill="x", pady=(2,0))
            return vl

        def toggle_row(lbl, getter, setter):
            var = tk.BooleanVar(value=getter())
            row = tk.Frame(sw, bg="#080d18"); row.pack(fill="x", padx=12, pady=2)
            tk.Label(row, text=lbl, bg="#080d18", fg=C_TEXT,
                     font=("Arial", 9)).pack(side="left")
            def ch(): setter(var.get()); self._save_settings()
            tk.Checkbutton(row, variable=var, bg="#080d18",
                           activebackground="#080d18", selectcolor="#080d18",
                           fg=C_ACCENT, command=ch).pack(side="right")

        section("Display")
        op_var = tk.DoubleVar(value=self.opacity * 100)
        def set_op(v):
            self.opacity = v / 100
            _set_ex_style(self._hwnd, add=WS_EX_LAYERED)
            _set_colorkey(self._hwnd)  # Maintain colorkey
            self._save_settings()
        slider_row("Opacity", op_var, 10, 100, lambda v: f"{int(v)}%", set_op)

        zm_var = tk.DoubleVar(value=self.radar_zoom)
        self._zoom_var = zm_var
        def set_zm(v): self.radar_zoom = v; self._save_settings()
        self._zoom_lbl = slider_row("Radar Zoom", zm_var, 0.3, 4.0,
                                    lambda v: f"{v:.1f}x", set_zm)

        section("Resize Mode")
        rm_var = tk.StringVar(value=self.resize_mode)
        rm_f = tk.Frame(sw, bg="#080d18"); rm_f.pack(fill="x", padx=12, pady=2)
        for lbl, mode in [("Free", "free"), ("Horizontal only", "h-only"),
                          ("Vertical only", "v-only")]:
            def _set(m=mode): self.resize_mode = m; rm_var.set(m); self._save_settings()
            tk.Radiobutton(rm_f, text=lbl, variable=rm_var, value=mode,
                           bg="#080d18", fg=C_TEXT, selectcolor="#080d18",
                           activebackground="#080d18", font=("Arial", 9),
                           command=_set).pack(anchor="w", pady=1)

        section("Layers")
        toggle_row("Player Names",  lambda: self.show_names,   lambda v: setattr(self, "show_names",   v))
        toggle_row("Health Rings",  lambda: self.show_rings,   lambda v: setattr(self, "show_rings",   v))
        toggle_row("View Cones",    lambda: self.show_cones,   lambda v: setattr(self, "show_cones",   v))
        toggle_row("Enemies Only",  lambda: self.enemies_only, lambda v: setattr(self, "enemies_only", v))
        toggle_row("Bomb Alert",    lambda: self.show_bomb,    lambda v: setattr(self, "show_bomb",    v))

        section("Window")
        lk_var = tk.BooleanVar(value=self.locked)
        row = tk.Frame(sw, bg="#080d18"); row.pack(fill="x", padx=12, pady=2)
        tk.Label(row, text="Lock Position & Size", bg="#080d18",
                 fg=C_TEXT, font=("Arial", 9)).pack(side="left")
        def _lk(): self.locked = lk_var.get(); self._save_settings()
        tk.Checkbutton(row, variable=lk_var, bg="#080d18",
                       activebackground="#080d18", selectcolor="#080d18",
                       fg=C_ACCENT, command=_lk).pack(side="right")

        tk.Frame(sw, bg="#080d18", height=4).pack()
        tk.Button(sw, text="Reset Zoom & Pan", bg="#0d1830", fg=C_TEXT,
                  relief="flat", bd=0, font=("Arial", 9), cursor="hand2",
                  activebackground="#152040", activeforeground=C_ACCENT,
                  command=self._reset_view, padx=10, pady=5).pack(padx=12, fill="x")

        section("How It Works")
        tk.Label(sw,
            text=(
                "This overlay covers the entire screen\n"
                "with an INVISIBLE window.\n\n"
                "This forces Windows to take CS2 out\n"
                "of exclusive fullscreen mode so our\n"
                "radar can appear on top.\n\n"
                "Mouse clicks pass through the invisible\n"
                "area directly to your game.\n"
                "Only the radar area intercepts input.\n\n"
                "Drag title bar = move radar\n"
                "Drag edges/corners = resize\n"
                "Scroll = zoom  |  Right-drag = pan\n"
                "Double-click = reset view\n"
                "^ button = force re-assert on top"
            ),
            bg="#080d18", fg=C_MUTED, font=("Arial", 8),
            justify="left", wraplength=248
        ).pack(padx=12, pady=(4, 12), anchor="w")

        sw.protocol("WM_DELETE_WINDOW", sw.destroy)

    # -----------------------------------------------------------------------
    # SAVE / LOAD
    # -----------------------------------------------------------------------
    def _load_settings(self):
        try:
            if not os.path.exists(SETTINGS_FILE): return
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                s = json.load(f)
            self.opacity      = float(s.get("opacity",      0.92))
            self.radar_zoom   = float(s.get("radar_zoom",   1.0))
            self.show_names   = bool(s.get("show_names",    True))
            self.show_rings   = bool(s.get("show_rings",    True))
            self.show_cones   = bool(s.get("show_cones",    True))
            self.enemies_only = bool(s.get("enemies_only",  False))
            self.show_bomb    = bool(s.get("show_bomb",     True))
            self.locked       = bool(s.get("locked",        False))
            self.resize_mode  = str(s.get("resize_mode",    "free"))
            self.radar_x      = int(s.get("radar_x",        self.radar_x))
            self.radar_y      = int(s.get("radar_y",        self.radar_y))
            self.radar_w      = int(s.get("radar_w",        self.radar_w))
            self.radar_h      = int(s.get("radar_h",        self.radar_h))
        except Exception: pass

    def _save_settings(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "opacity":      self.opacity,
                    "radar_zoom":   self.radar_zoom,
                    "show_names":   self.show_names,
                    "show_rings":   self.show_rings,
                    "show_cones":   self.show_cones,
                    "enemies_only": self.enemies_only,
                    "show_bomb":    self.show_bomb,
                    "locked":       self.locked,
                    "resize_mode":  self.resize_mode,
                    "radar_x":      self.radar_x,
                    "radar_y":      self.radar_y,
                    "radar_w":      self.radar_w,
                    "radar_h":      self.radar_h,
                }, f, indent=2)
        except Exception: pass

    # -----------------------------------------------------------------------
    def _on_close(self):
        self._save_settings()
        self.root.destroy()

    def run(self):
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            self._on_close()


# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Hydra Overlay")
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    if not PIL_OK:
        print("[!] Pillow not installed. Install with: pip install Pillow")
    print("[Overlay] Starting fullscreen transparent overlay...")
    print("[Overlay] The radar will appear in the top-right corner.")
    print("[Overlay] Works in CS2 exclusive fullscreen mode.")
    HydraOverlay(port=args.port).run()


if __name__ == "__main__":
    main()
