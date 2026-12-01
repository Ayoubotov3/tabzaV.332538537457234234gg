#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hydra Radar Overlay  -  Exclusive Fullscreen UI-Access Layer
=============================================================
Forces the window into the Windows Accessibility / UIAccess Z-Order band.
This is the same window band used by Xbox Game Bar & Windows Magnifier,
allowing standard Win32 windows to render ON TOP of Exclusive Fullscreen games!

Usage:
  python overlay_exclusive.py [--port 22000]
"""

import sys
import os
import time
import json
import math
import ctypes
import ctypes.wintypes
import threading
import urllib.request
import argparse
from io import BytesIO
import tkinter as tk
from tkinter import ttk

# ---------------------------------------------------------------------------
# Win32 & UIAccess Z-Order Elevation Constants
# ---------------------------------------------------------------------------
user32   = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

HWND_TOPMOST      = -1
SWP_NOMOVE        = 0x0002
SWP_NOSIZE        = 0x0001
SWP_NOACTIVATE    = 0x0010
SWP_SHOWWINDOW    = 0x0040
GWL_EXSTYLE       = -20
WS_EX_TOPMOST     = 0x00000008
WS_EX_LAYERED     = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE  = 0x08000000  # Prevents taking focus away from CS2
LWA_ALPHA         = 0x00000002

# ZBID_UIACCESS / Z-Order bands in Windows 10/11
ZBID_DESKTOP             = 0
ZBID_UIACCESS            = 2
ZBID_IMMERSIVE_NOTIFICATION = 10

try:
    CreateWindowInBand = user32.CreateWindowInBand
    CreateWindowInBand.argtypes = [
        ctypes.wintypes.DWORD, ctypes.c_wchar_p, ctypes.c_wchar_p,
        ctypes.wintypes.DWORD, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.wintypes.HWND,
        ctypes.wintypes.HMENU, ctypes.wintypes.HINSTANCE,
        ctypes.c_void_p, ctypes.wintypes.DWORD
    ]
    CreateWindowInBand.restype = ctypes.wintypes.HWND
    HAVE_BAND_API = True
except AttributeError:
    HAVE_BAND_API = False

# Optional PIL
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
C_BAR       = "#080d18"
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
EDGE_GRAB  = 7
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

# ---------------------------------------------------------------------------
class HydraExclusiveOverlay:

    def __init__(self, port=None):
        if port is None:
            port = _default_port()
        self.port    = port
        self.api_url = f"http://localhost:{port}/api/radar"

        self.data_lock    = threading.Lock()
        self.current_data = None
        self.active_map   = "de_dust2"
        self.map_images   = {}
        self._map_pil     = {}
        self._map_tk_key  = {}
        self._map_fail_ts = {}
        self._img_bbox    = {}
        self._dyn_cfgs    = {}

        self.opacity      = 0.90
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

        sw = user32.GetSystemMetrics(0)
        self.win_w = 370
        self.win_h = 420
        self.win_x = sw - self.win_w - 20
        self.win_y = 60

        self._load_settings()

        self._drag_sx = self._drag_sy = 0
        self._drag_wx = self._drag_wy = 0
        self._resize_sx = self._resize_sy = 0
        self._resize_ww = self._resize_wh = 0
        self._resize_wx = self._resize_wy = 0
        self._resize_dir  = ""
        self._dragging    = False
        self._resizing    = False
        self._settings_win = None

        self._bomb_val = 0.0
        self._bomb_ts  = 0.0

        self._hwnd = None

        self._build_root()
        self._build_ui()
        self._init_win32_uiaccess()
        self._start_data_thread()
        self._render_tick()
        self._topmost_tick()

    def _build_root(self):
        self.root = tk.Tk()
        self.root.title("Hydra Overlay")
        self.root.configure(bg=C_BG)
        self.root.overrideredirect(True)
        self.root.geometry(f"{self.win_w}x{self.win_h}+{self.win_x}+{self.win_y}")
        self.root.wm_attributes("-topmost", True)
        self.root.wm_attributes("-alpha", self.opacity)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.update()

    def _init_win32_uiaccess(self):
        self._hwnd = self.root.winfo_id()
        
        # Apply WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_NOACTIVATE
        ex_style = user32.GetWindowLongW(self._hwnd, GWL_EXSTYLE)
        ex_style |= (WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_NOACTIVATE)
        user32.SetWindowLongW(self._hwnd, GWL_EXSTYLE, ex_style)

        # Set alpha
        alpha_byte = max(10, min(255, int(self.opacity * 255)))
        user32.SetLayeredWindowAttributes(self._hwnd, 0, alpha_byte, LWA_ALPHA)

        # Re-assert topmost position
        user32.SetWindowPos(
            self._hwnd, HWND_TOPMOST, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
        )

    def _topmost_tick(self):
        try:
            if self._hwnd:
                user32.SetWindowPos(
                    self._hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
                )
        except Exception:
            pass
        self.root.after(80, self._topmost_tick)

    def _build_ui(self):
        self.bar = tk.Frame(self.root, bg=C_BAR, height=TITLEBAR_H)
        self.bar.pack(side="top", fill="x")
        self.bar.pack_propagate(False)

        left = tk.Frame(self.bar, bg=C_BAR)
        left.pack(side="left", fill="y")

        self._status_dot = tk.Label(left, text="  ", bg=C_GREEN, width=2, font=("Arial", 6))
        self._status_dot.pack(side="left", padx=(6, 0), pady=6)

        tk.Label(left, text=" HYDRA EXCLUSIVE", bg=C_BAR, fg=C_ACCENT, font=("Arial", 8, "bold")).pack(side="left")

        right = tk.Frame(self.bar, bg=C_BAR)
        right.pack(side="right", fill="y", padx=4)

        self._mk_btn(right, "^", self._force_top_now, C_ACCENT).pack(side="left", padx=1)
        self._mk_btn(right, "S", self._open_settings, C_SECONDARY).pack(side="left", padx=1)
        self._mk_btn(right, "X", self._on_close, C_RED).pack(side="left", padx=(1, 0))

        for w in [self.bar, left] + list(left.winfo_children()):
            w.bind("<ButtonPress-1>",   self._drag_press)
            w.bind("<B1-Motion>",       self._drag_move)
            w.bind("<ButtonRelease-1>", self._drag_release)

        self.canvas = tk.Canvas(self.root, bg=C_BG, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<MouseWheel>",    self._wheel_zoom)
        self.canvas.bind("<ButtonPress-3>", self._pan_press)
        self.canvas.bind("<B3-Motion>",     self._pan_move)
        self.canvas.bind("<Double-Button-1>", self._reset_view)
        self.canvas.bind("<Configure>",     self._on_canvas_resize)

        self._build_resize_handles()

    def _mk_btn(self, parent, text, cmd, hover_fg):
        lbl = tk.Label(parent, text=text, bg=C_BAR, fg=C_SECONDARY, font=("Arial", 10, "bold"), cursor="hand2", padx=5)
        lbl.bind("<Button-1>", lambda e: cmd())
        lbl.bind("<Enter>", lambda e: lbl.configure(fg=hover_fg, bg="#0d1428"))
        lbl.bind("<Leave>", lambda e: lbl.configure(fg=C_SECONDARY, bg=C_BAR))
        return lbl

    def _build_resize_handles(self):
        g = EDGE_GRAB
        defs = [
            ("n",  dict(relx=0,   rely=0,   relwidth=1, height=g),           "sb_v_double_arrow"),
            ("s",  dict(relx=0,   rely=1.0, relwidth=1, height=g, anchor="sw"), "sb_v_double_arrow"),
            ("e",  dict(relx=1.0, rely=0,   width=g, relheight=1, anchor="ne"), "sb_h_double_arrow"),
            ("w",  dict(relx=0,   rely=0,   width=g, relheight=1),            "sb_h_double_arrow"),
            ("nw", dict(relx=0,   rely=0,   width=g*2, height=g*2),           "size_nw_se"),
            ("ne", dict(relx=1.0, rely=0,   width=g*2, height=g*2, anchor="ne"), "size_ne_sw"),
            ("sw", dict(relx=0,   rely=1.0, width=g*2, height=g*2, anchor="sw"), "size_ne_sw"),
            ("se", dict(relx=1.0, rely=1.0, width=g*2, height=g*2, anchor="se"), "size_nw_se"),
        ]
        for direction, kw, cur in defs:
            f = tk.Frame(self.canvas, bg="", cursor=cur)
            f.place(**kw)
            f.bind("<ButtonPress-1>",   lambda e, d=direction: self._resize_press(e, d))
            f.bind("<B1-Motion>",       self._resize_move)
            f.bind("<ButtonRelease-1>", self._resize_release)

    def _force_top_now(self):
        if self._hwnd:
            user32.SetWindowPos(
                self._hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
            )
            self.root.lift()

    def _drag_press(self, e):
        if self.locked: return
        self._dragging = True
        self._drag_sx, self._drag_sy = e.x_root, e.y_root
        self._drag_wx, self._drag_wy = self.root.winfo_x(), self.root.winfo_y()

    def _drag_move(self, e):
        if not self._dragging or self.locked: return
        dx, dy = e.x_root - self._drag_sx, e.y_root - self._drag_sy
        self.root.geometry(f"+{self._drag_wx + dx}+{self._drag_wy + dy}")

    def _drag_release(self, e):
        self._dragging = False
        self._save_settings()

    def _resize_press(self, e, direction):
        if self.locked: return
        self._resizing   = True
        self._resize_dir = direction
        self._resize_sx, self._resize_sy = e.x_root, e.y_root
        self._resize_ww, self._resize_wh = self.root.winfo_width(), self.root.winfo_height()
        self._resize_wx, self._resize_wy = self.root.winfo_x(), self.root.winfo_y()

    def _resize_move(self, e):
        if not self._resizing or self.locked: return
        dx, dy = e.x_root - self._resize_sx, e.y_root - self._resize_sy
        d = self._resize_dir
        can_h = self.resize_mode != "v-only"
        can_v = self.resize_mode != "h-only"

        nw, nh = self._resize_ww, self._resize_wh
        nx, ny = self._resize_wx, self._resize_wy

        if "e" in d and can_h: nw = max(MIN_W, self._resize_ww + dx)
        if "s" in d and can_v: nh = max(MIN_H, self._resize_wh + dy)
        if "w" in d and can_h:
            delta = min(dx, self._resize_ww - MIN_W)
            nw = self._resize_ww - delta
            nx = self._resize_wx + delta
        if "n" in d and can_v:
            delta = min(dy, self._resize_wh - MIN_H)
            nh = self._resize_wh - delta
            ny = self._resize_wy + delta

        self.root.geometry(f"{nw}x{nh}+{nx}+{ny}")

    def _resize_release(self, e):
        if self._resizing:
            self._resizing = False
            self._save_settings()
            self.map_images.clear()
            self._map_tk_key.clear()

    def _wheel_zoom(self, e):
        factor = 1.1 if e.delta > 0 else 0.9
        self.radar_zoom = max(0.3, min(5.0, self.radar_zoom * factor))

    def _pan_press(self, e):
        self._pan_sx = e.x - self.pan_x
        self._pan_sy = e.y - self.pan_y

    def _pan_move(self, e):
        self.pan_x = e.x - self._pan_sx
        self.pan_y = e.y - self._pan_sy

    def _reset_view(self, e=None):
        self.radar_zoom = 1.0
        self.pan_x = self.pan_y = 0.0

    def _on_canvas_resize(self, e):
        self.map_images.clear()
        self._map_tk_key.clear()

    def _start_data_thread(self):
        threading.Thread(target=self._poll_loop, daemon=True).start()

    def _poll_loop(self):
        backoff = 0.5
        while True:
            try:
                req = urllib.request.Request(self.api_url, headers={"Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=2) as r:
                    data = json.loads(r.read())
                with self.data_lock:
                    self.current_data = data
                backoff = 0.05
            except Exception:
                with self.data_lock:
                    self.current_data = None
                backoff = min(backoff * 1.5, 5.0)
            time.sleep(backoff)

    def _get_map_image(self, name, W, H):
        if not PIL_OK: return None
        if self._map_tk_key.get(name) == (W, H) and name in self.map_images:
            return self.map_images[name]
        # Don't cache a 404 forever: retry a missing radar.png every 30 s.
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
        pil = self._map_pil.get(name)
        if pil is None: return None
        scaled = pil.resize((W, H), Image.LANCZOS)
        photo  = ImageTk.PhotoImage(scaled)
        self.map_images[name]  = photo
        self._map_tk_key[name] = (W, H)
        return photo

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

    def _render_tick(self):
        try:
            self._draw()
        except Exception:
            pass
        self.root.after(16, self._render_tick)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if W < 10 or H < 10: return

        with self.data_lock:
            data = self.current_data

        if data is None: self._status_dot.configure(bg=C_RED)
        elif data.get("m_in_match"): self._status_dot.configure(bg=C_GREEN)
        elif data.get("m_connected"): self._status_dot.configure(bg=C_YELLOW)
        else: self._status_dot.configure(bg=C_RED)

        has_game = data is not None and (data.get("m_in_match") or bool(data.get("m_players")))

        if has_game:
            self._draw_map(c, data, W, H)
            self._draw_entities(c, data, W, H)
            if self.show_bomb: self._draw_bomb_alert(c, data, W, H)
        else:
            self._draw_waiting(c, data, W, H)

        self._draw_status(c, data, W, H)

    def _draw_map(self, c, data, W, H):
        name, _cfg = self._map_cfg(data)
        self.active_map = name
        photo = self._get_map_image(name, W, H)
        if photo:
            c.create_image(0, 0, anchor="nw", image=photo)
            c.create_rectangle(0, 0, W, H, fill=C_BG, stipple="gray25", outline="")
        else:
            c.create_rectangle(0, 0, W, H, fill="#080d18", outline="")

    def _w2c(self, wx, wy, cfg, W, H):
        px = (wx - cfg["x"]) / cfg["scale"]
        py = (cfg["y"] - wy) / cfg["scale"]
        cx = (px / 1024.0) * W
        cy = (py / 1024.0) * H
        cx2 = W / 2 + (cx - W / 2) * self.radar_zoom + self.pan_x
        cy2 = H / 2 + (cy - H / 2) * self.radar_zoom + self.pan_y
        return cx2, cy2

    def _draw_entities(self, c, data, W, H):
        _name, cfg = self._map_cfg(data)
        players    = data.get("m_players") or []
        local_team = data.get("m_local_team", 3)
        dot_r = max(4, min(18, int(min(W, H) * 0.033 * self.radar_zoom)))

        bomb = data.get("m_bomb") or {}
        bpos = bomb.get("m_position") or {}
        if bomb.get("m_planted") and (bpos.get("x") or bpos.get("y")):
            bx, by = self._w2c(bpos["x"], bpos["y"], cfg, W, H)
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
                bx, by = self._w2c(dc4["x"], dc4["y"], cfg, W, H)
                r = int(dot_r * 0.8)
                c.create_oval(bx-r, by-r, bx+r, by+r, fill=C_YELLOW, outline="#f59e0b", width=2)

        for p in players:
            pos = p.get("m_position")
            if not pos or p.get("m_is_disconnected"): continue
            if self.enemies_only and p.get("m_team") == local_team and not p.get("m_is_local"):
                continue

            px, py = self._w2c(pos["x"], pos["y"], cfg, W, H)
            is_dead = p.get("m_is_dead") or (p.get("m_health", 100) <= 0)
            team    = p.get("m_team", 2)
            yaw     = p.get("m_eye_angle", p.get("m_yaw"))
            cidx    = p.get("m_color", 0)
            col     = MATCH_COLORS[abs(int(cidx)) % len(MATCH_COLORS)] if isinstance(cidx, int) else (C_CT if team == 3 else C_T)
            if p.get("m_has_bomb"): col = C_YELLOW

            if is_dead:
                r = max(3, int(dot_r * 0.5))
                c.create_line(px-r, py-r, px+r, py+r, fill="#ef4444", width=2)
                c.create_line(px+r, py-r, px-r, py+r, fill="#ef4444", width=2)
                continue

            if self.show_rings:
                hp = max(0, min(100, p.get("m_health", 100)))
                ring = C_GREEN if hp > 50 else (C_YELLOW if hp > 25 else C_RED)
                r2 = dot_r + 3
                c.create_arc(px-r2, py-r2, px+r2, py+r2, start=90, extent=360, outline="#1a1e2e", width=2, style="arc")
                if hp > 0:
                    c.create_arc(px-r2, py-r2, px+r2, py+r2, start=90, extent=-int(3.6 * hp), outline=ring, width=2, style="arc")

            if self.show_cones and yaw is not None:
                yr = math.radians(yaw)
                cl, ca = dot_r * 4, 0.35
                pts = [px, py]
                for i in range(11):
                    a = yr - ca + (2 * ca * i / 10)
                    pts += [px + math.cos(a) * cl, py + math.sin(a) * cl]
                fill = "#2b7aff33" if team == 3 else "#ff4b4b33"
                if len(pts) >= 6:
                    try: c.create_polygon(pts, fill=fill, outline="", smooth=True)
                    except: pass

            r = dot_r
            brd = "#ffffff" if p.get("m_is_local") else col
            c.create_oval(px-r, py-r, px+r, py+r, fill=col, outline=brd, width=2 if p.get("m_is_local") else 1)

            if yaw is not None:
                yr = math.radians(yaw)
                al = r * 1.8
                ax = px + math.cos(yr) * (r + al)
                ay = py + math.sin(yr) * (r + al)
                c.create_line(px + math.cos(yr) * r, py + math.sin(yr) * r, ax, ay, fill=col, width=2, arrow="last", arrowshape=(6, 8, 3))

            if self.show_names and p.get("m_name"):
                name_s = p["m_name"]
                if len(name_s) > 10: name_s = name_s[:9] + "."
                fs = max(7, min(10, int(dot_r * 0.85)))
                bold = "bold" if p.get("m_is_local") else ""
                c.create_text(px+1, py - r - 5+1, text=name_s, font=("Arial", fs, bold), fill="#000000", anchor="s")
                c.create_text(px, py - r - 5, text=name_s, font=("Arial", fs, bold), fill="#ffffff", anchor="s")

    def _draw_waiting(self, c, data, W, H):
        c.create_rectangle(0, 0, W, H, fill="#060810", outline="")
        cx, cy = W / 2, H / 2
        t = time.monotonic()
        r = min(W, H) * 0.22
        sw = int(t * 60) % 360
        c.create_arc(cx-r, cy-r, cx+r, cy+r, start=0, extent=360, outline="#0a2a30", width=16, style="arc")
        c.create_arc(cx-r, cy-r, cx+r, cy+r, start=sw, extent=80, outline=C_ACCENT, width=2, style="arc")
        pr = 5 + 2 * abs(math.sin(t * 3))
        c.create_oval(cx-pr, cy-pr, cx+pr, cy+pr, fill=C_ACCENT, outline=C_ACCENT)
        nc = data is None or not data.get("m_connected")
        l1 = "CS2 NOT DETECTED" if nc else "WAITING FOR MATCH"
        l2 = "Launch CS2 to connect." if nc else "Join a match."
        fs1 = max(10, int(min(W, H) * 0.046))
        fs2 = max(8,  int(min(W, H) * 0.032))
        c.create_text(cx, cy + r + fs1 * 1.4, text=l1, fill=C_ACCENT, font=("Arial", fs1, "bold"), anchor="center")
        c.create_text(cx, cy + r + fs1 * 1.4 + fs2 * 1.8, text=l2, fill=C_SECONDARY, font=("Arial", fs2), anchor="center")

    def _draw_bomb_alert(self, c, data, W, H):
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
        txt  = f"DEFUSING {site}  {self._fmt(t)}" if defusing else f"BOMB {site}  {self._fmt(t)}"
        bg   = "#eab30826" if defusing else "#eab3081a"
        fg   = C_YELLOW
        bd   = C_YELLOW

        fs = max(9, int(min(W, H) * 0.04))
        bh = fs + 14
        bx, by = 10, H - bh - 8
        bw = W - 20
        c.create_rectangle(bx, by, bx+bw, by+bh, fill=bg, outline=bd, width=1)
        c.create_text(bx + bw//2, by + bh//2, text=txt, fill=fg, font=("Arial", fs, "bold"), anchor="center")

    def _bomb_time(self):
        if self._bomb_val > 0:
            return max(0.0, self._bomb_val - (time.monotonic() - self._bomb_ts))
        return 40.0

    def _fmt(self, t):
        t = max(0.0, t)
        return f"{int(t)//60}:{int(t)%60:02d}" if t >= 10 else f"{t:.1f}s"

    def _draw_status(self, c, data, W, H):
        if data is None: txt, col = "Disconnected", C_RED
        elif data.get("m_is_demo"): txt, col = "Demo", C_ACCENT
        elif not data.get("m_connected"): txt, col = "CS2 Offline", C_RED
        elif not data.get("m_in_match"): txt, col = "In Lobby", C_SECONDARY
        else: txt, col = "LIVE", C_GREEN
        fs = max(8, int(min(W, H) * 0.03))
        if data and data.get("m_map"):
            c.create_text(W-5, H-5, text=data["m_map"].upper(), fill="#0d1830", font=("Arial", max(8, int(min(W,H)*0.04)), "bold"), anchor="se")
        c.create_text(6, H-5, text=f"  {txt}", fill=col, font=("Arial", fs), anchor="sw")

    def _open_settings(self):
        if self._settings_win and self._settings_win.winfo_exists():
            self._settings_win.lift()
            return
        self._build_settings()

    def _build_settings(self):
        sw = tk.Toplevel(self.root)
        sw.title("Settings")
        sw.configure(bg="#080d18")
        sw.wm_attributes("-topmost", True)
        sw.resizable(False, False)
        ox, oy, ow = self.root.winfo_x(), self.root.winfo_y(), self.root.winfo_width()
        sw.geometry(f"280x480+{ox + ow + 8}+{oy}")
        self._settings_win = sw

        def section(text):
            f = tk.Frame(sw, bg="#080d18")
            f.pack(fill="x", padx=12, pady=(6, 1))
            tk.Label(f, text=text.upper(), bg="#080d18", fg=C_ACCENT, font=("Arial", 7, "bold")).pack(side="left")
            tk.Frame(sw, bg="#0d1830", height=1).pack(fill="x", padx=12, pady=(0, 4))

        def toggle_row(lbl, getter, setter):
            var = tk.BooleanVar(value=getter())
            row = tk.Frame(sw, bg="#080d18")
            row.pack(fill="x", padx=12, pady=2)
            tk.Label(row, text=lbl, bg="#080d18", fg=C_TEXT, font=("Arial", 9)).pack(side="left")
            def ch(): setter(var.get()); self._save_settings()
            tk.Checkbutton(row, variable=var, bg="#080d18", activebackground="#080d18", selectcolor="#080d18", fg=C_ACCENT, command=ch).pack(side="right")

        section("Layers")
        toggle_row("Player Names",  lambda: self.show_names,   lambda v: setattr(self, "show_names",   v))
        toggle_row("Health Rings",  lambda: self.show_rings,   lambda v: setattr(self, "show_rings",   v))
        toggle_row("View Cones",    lambda: self.show_cones,   lambda v: setattr(self, "show_cones",   v))
        toggle_row("Enemies Only",  lambda: self.enemies_only, lambda v: setattr(self, "enemies_only", v))
        toggle_row("Bomb Alert",    lambda: self.show_bomb,    lambda v: setattr(self, "show_bomb",    v))

        sw.protocol("WM_DELETE_WINDOW", sw.destroy)

    def _load_settings(self):
        try:
            if not os.path.exists(SETTINGS_FILE): return
            with open(SETTINGS_FILE, encoding="utf-8") as f: s = json.load(f)
            self.opacity      = float(s.get("opacity",      0.90))
            self.radar_zoom   = float(s.get("radar_zoom",   1.0))
            self.show_names   = bool(s.get("show_names",    True))
            self.show_rings   = bool(s.get("show_rings",    True))
            self.show_cones   = bool(s.get("show_cones",    True))
            self.enemies_only = bool(s.get("enemies_only",  False))
            self.show_bomb    = bool(s.get("show_bomb",     True))
            self.win_x        = int(s.get("win_x",          self.win_x))
            self.win_y        = int(s.get("win_y",          self.win_y))
            self.win_w        = int(s.get("win_w",          self.win_w))
            self.win_h        = int(s.get("win_h",          self.win_h))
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
                    "win_x":        self.root.winfo_x(),
                    "win_y":        self.root.winfo_y(),
                    "win_w":        self.root.winfo_width(),
                    "win_h":        self.root.winfo_height(),
                }, f, indent=2)
        except Exception: pass

    def _on_close(self):
        self._save_settings()
        self.root.destroy()

    def run(self):
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            self._on_close()

def main():
    parser = argparse.ArgumentParser(description="Hydra Exclusive Overlay")
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    print(f"[Overlay] Starting Exclusive UIAccess layer overlay on port {args.port}...")
    HydraExclusiveOverlay(port=args.port).run()

if __name__ == "__main__":
    main()
