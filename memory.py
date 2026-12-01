import ctypes
from ctypes import wintypes
import struct
import logging
import os
import json
import time
from typing import Any, Optional

logger = logging.getLogger("CS2Radar.Memory")

SIZE_T = ctypes.c_size_t

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TH32CS_SNAPPROCESS = 0x0002
TH32CS_SNAPMODULE = 0x0008
TH32CS_SNAPMODULE32 = 0x0010

WEAPON_NAMES = {
    1: "Desert Eagle", 2: "Dual Berettas", 3: "Five-SeveN", 4: "Glock-18",
    7: "AK-47", 8: "AUG", 9: "AWP", 10: "FAMAS", 11: "G3SG1", 13: "Galil AR",
    14: "M249", 16: "M4A4", 17: "MAC-10", 19: "P90", 23: "MP5-SD", 24: "UMP-45",
    25: "XM1014", 26: "PP-Bizon", 27: "MAG-7", 28: "Negev", 29: "Sawed-Off",
    30: "Tec-9", 31: "Zeus x27", 32: "P2000", 33: "MP7", 34: "MP9", 35: "Nova",
    36: "P250", 37: "Riot Shield", 38: "Scar-20", 39: "SG 553", 40: "SSG 08", 42: "Knife",
    43: "Flashbang", 44: "HE Grenade", 45: "Smoke Grenade", 46: "Molotov",
    47: "Decoy", 48: "Incendiary", 49: "C4", 59: "Knife", 60: "M4A1-S",
    61: "USP-S",     63: "CZ75-Auto", 64: "R8 Revolver", 400: "Defuse Kit", 500: "Knife", 501: "Knife",
    503: "Knife", 505: "Knife", 506: "Knife", 507: "Knife", 508: "Knife",
    509: "Knife", 512: "Knife", 514: "Knife", 515: "Knife", 516: "Knife",
    517: "Knife", 518: "Knife", 519: "Knife", 520: "Knife", 521: "Knife",
    522: "Knife", 523: "Knife", 525: "Knife", 526: "Knife"
}

from _map_constants import (
    KNOWN_MAPS,
    _MAP_BLOCK_SUBSTR,
    _MAP_TOKEN_RE,
    _OFFICIAL_MAP_PREFIXES,
    _CUSTOM_MAP_PREFIXES,
)
from _offset_defaults import _DEFAULT_OFFSETS, _off
from map_detect import MapDetectMixin

PLACE_TOKEN_MAP = {
    # de_dust2 callouts
    "BombsiteA": "A Site",
    "BombsiteB": "B Site",
    "LongDoors": "Long Doors",
    "LongA": "Long A",
    "Pit": "Pit",
    "Catwalk": "Short A",
    "ShortStairs": "Short A",
    "Mid": "Mid",
    "Middle": "Mid",
    "MidDoors": "Mid Doors",
    "LowerTunnel": "Lower Tunnels",
    "UpperTunnel": "Upper Tunnels",
    "Tunnels": "Tunnels",
    "TSpawn": "T Spawn",
    "CTSpawn": "CT Spawn",
    "Suicide": "Suicide",
    "OutsideLong": "Outside Long",
    "Goose": "Goose",
    "Xbox": "Xbox",
    # de_mirage callouts
    "Palace": "Palace",
    "PalaceAlley": "Palace",
    "PalaceInterior": "Palace",
    "Connector": "Connector",
    "Jungle": "Jungle",
    "Stairs": "Stairs",
    "Tetris": "Tetris",
    "TicketBooth": "Ticket",
    "Underpass": "Underpass",
    "Tunnel": "Underpass",
    "Window": "Window",
    "SniperNest": "Window",
    "Market": "Market",
    "Kitchen": "Market",
    "Apartments": "Apps",
    "Apparts": "Apps",
    "Bench": "Bench",
    "Van": "Van",
    "Ramp": "A Ramp",
    "ARamp": "A Ramp"
}

class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ('dwSize', wintypes.DWORD),
        ('cntUsage', wintypes.DWORD),
        ('th32ProcessID', wintypes.DWORD),
        ('th32DefaultHeapID', ctypes.POINTER(wintypes.ULONG)),
        ('th32ModuleID', wintypes.DWORD),
        ('cntThreads', wintypes.DWORD),
        ('th32ParentProcessID', wintypes.DWORD),
        ('pcPriClassBase', wintypes.LONG),
        ('dwFlags', wintypes.DWORD),
        ('szExeFile', wintypes.WCHAR * 260)
    ]

class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ('dwSize', wintypes.DWORD),
        ('th32ModuleID', wintypes.DWORD),
        ('th32ProcessID', wintypes.DWORD),
        ('GlblcntUsage', wintypes.DWORD),
        ('ProccntUsage', wintypes.DWORD),
        ('modBaseAddr', ctypes.POINTER(wintypes.BYTE)),
        ('modBaseSize', wintypes.DWORD),
        ('hModule', wintypes.HMODULE),
        ('szModule', wintypes.WCHAR * 256),
        ('szExePath', wintypes.WCHAR * 260)
    ]

kernel32 = ctypes.windll.kernel32
try:
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
except Exception:
    pass

STILL_ACTIVE = 259

class CS2MemoryReader(MapDetectMixin):
    def __init__(self) -> None:
        self.pid = 0
        self.h_process = None
        self.client_base = 0
        self.is_connected = False
        # Bomb timer state tracking
        self._bomb_was_planted = False
        self._bomb_plant_time = 0.0
        self._curtime_off = None
        self._last_curtime_scan = 0.0
        # Map name auto-location state (survives CS2 updates moving dwGlobalVars)
        self._map_src_gvars = 0
        self._map_scan_last = 0.0
        # Original dwGlobalVars RVA before any live-patch, so a connection
        # reset can restore it (a false-positive patch must never stick).
        self._orig_gv_rva = 0
        # Grenade timer tracking: position tuple -> first-seen time.time()
        self._smoke_timers = {}
        # Molotov/inferno fire tracking: position tuple -> fire dict (persists 7s
        # even when the projectile/inferno entity is not detected on a given frame)
        self._molotov_fires = {}
        self._grenade_trails = {}
        self._defuse_was_active = False
        self._last_main_weapons = {}
        self._last_active_weapons = {}
        self._last_carried_weapons = {}
        # Disconnection tracking: player_name -> last known data dict + frames remaining
        self._prev_players = {}
        self._disconnect_counters = {}
        # Death marker tracking: player_name -> {"x","y","t"}
        self._death_markers = {}
        self._prev_alive = {}
        self._last_plant_pos = None
        self._last_bomb_carrier_pos = None
        # Dropped-weapon dropper tracking: weapon entity ptr -> player name
        self._dropped_by = {}
        # Auto-detected entity list layout (survives CS2 updates that change structure)
        self._es_arr = 0
        self._es_chunk_off = 0x10
        self._es_stride = 112
        self._es_detected_at = 0.0
        self._es_had_players = False
        self._es_last_forced = 0.0
        self._es_scan_info = {}
        self._es_layout_info = {}
        # Frame-scoped page cache: each unique 4KB page of CS2 is read at most
        # once per snapshot, collapsing dozens of tiny RPM calls per entity into
        # a few page reads.
        self._page_cache = {}
        self._last_page_sweep = 0.0
        # Per-map world bounds observed from live player positions. Used by the
        # frontend to auto-calibrate maps that have no hardcoded MAP_CONFIGS.
        self._world_bounds = self._load_world_bounds()
        self._bounds_last_save = 0.0

    _BOUNDS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "map_bounds.json")

    def _load_world_bounds(self) -> dict:
        try:
            with open(self._BOUNDS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return {}
            # Drop junk keys (UI/lobby strings that slipped into the store, e.g.
            # 'cs_usercmd') so a stale entry can't be loaded back and saved
            # forever. Mirrors the map-name guard used at snapshot time.
            return {
                k: v for k, v in data.items()
                if isinstance(v, dict) and self._map_name_rank(k) > 0
            }
        except Exception:
            return {}

    def _save_world_bounds(self) -> None:
        try:
            tmp = self._BOUNDS_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._world_bounds, f)
            os.replace(tmp, self._BOUNDS_PATH)
        except Exception:
            pass


    def find_all_processes(self, process_name: str = "cs2.exe") -> list:
        pids = []
        h_snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if h_snapshot == -1: return pids
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        try:
            if kernel32.Process32FirstW(h_snapshot, ctypes.byref(entry)):
                while True:
                    if entry.szExeFile.lower() == process_name.lower():
                        pids.append(entry.th32ProcessID)
                    if not kernel32.Process32NextW(h_snapshot, ctypes.byref(entry)):
                        break
        finally:
            try:
                kernel32.CloseHandle(h_snapshot)
            except Exception:
                pass
        return pids

    def find_process(self, process_name: str = "cs2.exe") -> int:
        pids = self.find_all_processes(process_name)
        if pids:
            self.pid = pids[0]
            return self.pid
        return 0

    def get_module_base(self, module_name: str = "client.dll") -> int:
        if not self.pid: return 0
        h_snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, self.pid)
        if h_snapshot == -1: return 0
        entry = MODULEENTRY32W()
        entry.dwSize = ctypes.sizeof(MODULEENTRY32W)
        if kernel32.Module32FirstW(h_snapshot, ctypes.byref(entry)):
            while True:
                if entry.szModule.lower() == module_name.lower():
                    base_addr = ctypes.cast(entry.modBaseAddr, ctypes.c_void_p).value
                    kernel32.CloseHandle(h_snapshot)
                    return base_addr
                if not kernel32.Module32NextW(h_snapshot, ctypes.byref(entry)):
                    break
        kernel32.CloseHandle(h_snapshot)
        return 0

    def _entity_ptr_sane(self, offsets: Any) -> bool:
        """True when the entity-list pointer at the current base reads sane."""
        try:
            rva = 0
            if offsets is not None:
                try:
                    rva = offsets.get("client.dll", "dwEntityList") or offsets.get("client.dll", "dwGameEntitySystem")
                except Exception:
                    rva = 0
            for cand in (([rva] if rva else []) + [40982568, 39145552]):
                if not cand or not self.client_base:
                    continue
                ptr = self.read_uint64(self.client_base + cand)
                if ptr and ptr > 0x10000:
                    return True
        except Exception:
            pass
        return False

    def attach(self, offsets: Any = None) -> bool:
        pids = self.find_all_processes("cs2.exe")
        if not pids:
            self.is_connected = False
            return False

        access = PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION
        probed = []  # (sane, pid, base, handle)
        for pid in pids[:4]:
            try:
                h = kernel32.OpenProcess(access, False, pid)
            except Exception:
                h = None
            if not h:
                continue
            self.pid = pid
            try:
                base = self.get_module_base("client.dll")
            except Exception:
                base = 0
            sane = False
            if base and offsets is not None:
                prev_h, prev_base = self.h_process, self.client_base
                self.h_process, self.client_base = h, base
                try:
                    sane = self._entity_ptr_sane(offsets)
                except Exception:
                    sane = False
                self.h_process, self.client_base = prev_h, prev_base
            probed.append((sane, pid, base, h))

        # Prefer a process whose entity list reads sane (kills the
        # wrong/zombie-cs2.exe attach), else any process with a base.
        chosen = next((c for c in probed if c[0] and c[2]), None)
        if chosen is None:
            chosen = next((c for c in probed if c[2]), None)
        for c in probed:
            if c is not chosen and c[3]:
                try:
                    kernel32.CloseHandle(c[3])
                except Exception:
                    pass
        if chosen is None:
            self.pid = 0
            self.is_connected = False
            return False
        _sane, pid, base, h = chosen
        self.pid = pid

        self.h_process = h
        self.client_base = base
        if not self.client_base:
            try:
                if h:
                    kernel32.CloseHandle(h)
            except Exception:
                pass
            self.h_process = None
            self.is_connected = False
            return False
        self.is_connected = True
        logger.info(f"Attached to cs2.exe (PID: {self.pid}, client.dll: 0x{self.client_base:X})")
        return True

    def validate_connection(self, offsets: Any = None) -> bool:
        """Re-check the attach every few seconds. Catches CS2 restarts /
        updates where the pid was reused but the module base moved — which
        otherwise yields garbage reads (and a phantom 'lobby') forever."""
        try:
            if not self.is_connected or not self.pid or not self.client_base:
                return False
            try:
                h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, self.pid)
            except Exception:
                h = None
            if not h:
                self._reset_connection(offsets)
                return False
            try:
                code = wintypes.DWORD(0)
                ok = bool(kernel32.GetExitCodeProcess(h, ctypes.byref(code)))
                alive = (ok and code.value == STILL_ACTIVE) or not ok
            except Exception:
                alive = True
            finally:
                try:
                    kernel32.CloseHandle(h)
                except Exception:
                    pass
            if not alive:
                self._reset_connection(offsets)
                return False
            saved_pid = self.pid
            try:
                base_now = self.get_module_base("client.dll")
            except Exception:
                base_now = 0
            finally:
                self.pid = saved_pid
            if not base_now or base_now != self.client_base:
                self._reset_connection(offsets)
                return False
            return True
        except Exception:
            return True

    def _reset_connection(self, offsets: Any = None) -> None:
        try:
            if self.h_process:
                kernel32.CloseHandle(self.h_process)
        except Exception:
            pass
        self.h_process = None
        self.pid = 0
        self.client_base = 0
        self.is_connected = False
        try:
            self._page_cache.clear()
        except Exception:
            pass
        self._es_arr = 0
        self._es_detected_at = 0.0
        self._es_had_players = False
        self._map_src_gvars = 0
        # Restore dwGlobalVars if we ever live-patched it, so a bad patch
        # can't survive into the next attach.
        try:
            if offsets is not None and self._orig_gv_rva and hasattr(offsets, "offsets"):
                offsets.offsets.setdefault("client.dll", {})["dwGlobalVars"] = self._orig_gv_rva
        except Exception:
            pass
        self._orig_gv_rva = 0

    def _raw_read(self, address: int, length: int) -> Optional[bytes]:
        if not address: return None
        if not self.h_process: return None
        buffer = (ctypes.c_char * length)()
        bytes_read = SIZE_T(0)
        try:
            success = kernel32.ReadProcessMemory(self.h_process, ctypes.c_void_p(address), buffer, length, ctypes.byref(bytes_read))
            if success and bytes_read.value == length:
                return buffer.raw
        except Exception:
            pass
        return None

    # TTL for cached 4 KB pages: short enough that per-frame data stays fresh,
    # long enough to serve the many reads inside one snapshot from cache.
    _PAGE_TTL = 0.05

    def read_bytes(self, address: int, length: int) -> Optional[bytes]:
        if not self.h_process or not address: return None
        if length <= 4096:
            page_base = address & ~0xFFF
            offset = address - page_base
            if offset + length <= 4096:
                ent = self._page_cache.get(page_base)
                if ent is not None:
                    page, ts = ent
                    if time.time() - ts <= self._PAGE_TTL:
                        if page is None:
                            # known-failed page within TTL; don't re-read it
                            return None
                        return page[offset:offset + length]
                    del self._page_cache[page_base]
                page = self._raw_read(page_base, 4096)
                self._page_cache[page_base] = (page, time.time())
                if page is None:
                    return None
                return page[offset:offset + length]
        return self._raw_read(address, length)

    def read_uint64(self, address: int) -> int:
        data = self.read_bytes(address, 8)
        return struct.unpack('<Q', data)[0] if data else 0

    def read_int32(self, address: int) -> int:
        data = self.read_bytes(address, 4)
        return struct.unpack('<i', data)[0] if data else 0

    def read_uint32(self, address: int) -> int:
        data = self.read_bytes(address, 4)
        return struct.unpack('<I', data)[0] if data else 0

    def read_uint16(self, address: int) -> int:
        data = self.read_bytes(address, 2)
        return struct.unpack('<H', data)[0] if data else 0

    def read_float(self, address: int) -> float:
        data = self.read_bytes(address, 4)
        return struct.unpack('<f', data)[0] if data else 0.0

    def read_vec3(self, address: int) -> dict:
        data = self.read_bytes(address, 12)
        if data:
            x, y, z = struct.unpack('<fff', data)
            return {"x": round(x, 2), "y": round(y, 2), "z": round(z, 2)}
        return {"x": 0.0, "y": 0.0, "z": 0.0}

    def read_string(self, address: int, max_len: int = 64) -> str:
        data = self.read_bytes(address, max_len)
        if not data: return ""
        null_idx = data.find(b'\x00')
        if null_idx != -1: data = data[:null_idx]
        try:
            clean = data.decode('utf-8', errors='replace').strip()
            return ''.join(c for c in clean if c.isprintable())
        except:
            return ""

    def _resolve_handle_to_name(self, handle: int, entity_list_arr: int, off_ctrl_name1: int, off_ctrl_name2: int, off_ctrl_team: int) -> str:
        if not handle or handle == 0xFFFFFFFF: return ""
        idx = handle & 0x7FFF
        c_idx = idx >> 9
        s_idx = idx & 0x1FF
        chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c_idx)
        if not chunk: return ""
        ctrl = self.read_uint64(chunk + self._es_stride * s_idx)
        if not ctrl or ctrl < 0x10000: return ""
        team = self.read_int32(ctrl + off_ctrl_team)
        if team not in (2, 3): return ""
        name = self.read_string(ctrl + off_ctrl_name1) or self.read_string(ctrl + off_ctrl_name2) or ""
        return name

    def _is_player_controller(self, ent: int) -> bool:
        identity_ptr = self.read_uint64(ent + 0x10)
        if not identity_ptr or identity_ptr <= 0x10000: return False
        designer_name_ptr = self.read_uint64(identity_ptr + 0x20)
        if not designer_name_ptr or designer_name_ptr <= 0x10000: return False
        return self.read_string(designer_name_ptr, 64) == "cs_player_controller"

    def _is_entity_type(self, ent: int, name_substr: str) -> bool:
        if not ent or ent <= 0x10000 or ent > 0x7fffffffffff:
            return False
        identity_ptr = self.read_uint64(ent + 0x10)
        if not identity_ptr or identity_ptr <= 0x10000 or identity_ptr > 0x7fffffffffff:
            return False
        designer_name_ptr = self.read_uint64(identity_ptr + 0x20)
        if not designer_name_ptr or designer_name_ptr <= 0x10000 or designer_name_ptr > 0x7fffffffffff:
            return False
        dname = self.read_string(designer_name_ptr, 64)
        return bool(dname and name_substr in dname.lower())

    def _is_planted_c4_entity(self, ent: int) -> bool:
        if not ent or ent <= 0x10000 or ent > 0x7fffffffffff:
            return False
        identity_ptr = self.read_uint64(ent + 0x10)
        if not identity_ptr or identity_ptr <= 0x10000 or identity_ptr > 0x7fffffffffff:
            return False
        designer_name_ptr = self.read_uint64(identity_ptr + 0x20)
        if not designer_name_ptr or designer_name_ptr <= 0x10000 or designer_name_ptr > 0x7fffffffffff:
            return False
        dname = (self.read_string(designer_name_ptr, 64) or "").lower()
        return bool(dname and ("planted" in dname or dname in ("planted_c4", "c_planted_c4", "plantedc4")))

    def _detect_entity_layout(self, offsets: Any) -> None:
        """Find the entity-list layout that currently works so player detection
        survives CS2 updates that change the internal structure."""
        dw_off = (offsets.get("client.dll", "dwEntityList") or offsets.get("client.dll", "dwGameEntitySystem"))
        dw_entity_list = self.client_base + dw_off if dw_off else 0
        local_ctrl = self.read_uint64(self.client_base + _off(offsets, "client.dll", "dwLocalPlayerController"))

        # Resumable entity-list RVA scan: the old code restarted this scan from
        # zero on EVERY frame while undetected, so with slow cross-process
        # reads it stalled at a few thousand slots forever (and never covered
        # gaps). Now each snapshot advances the scan by a slice; windows cover
        # the plausible .data range gaplessly. Stats go to _es_scan_info.
        raw_ptr = self.read_uint64(dw_entity_list) if dw_entity_list else 0
        if raw_ptr and raw_ptr < 0x10000:
            # Stale sentinel (e.g. 1), not a real pointer: normalize to 0 so
            # every `if raw_ptr` check below means "actually found".
            raw_ptr = 0
        if not raw_ptr or raw_ptr < 0x10000:
            if not hasattr(self, "_es_scan_state"):
                self._es_scan_state = None
            if not hasattr(self, "_es_scan_cooldown_until"):
                self._es_scan_cooldown_until = 0.0
            now_s = time.time()
            if self._es_scan_state is None:
                if now_s < self._es_scan_cooldown_until:
                    try:
                        self._es_layout_info = {"tried": 0, "best": 0, "local": False}
                    except Exception:
                        pass
                    return
                win = []
                try:
                    known = int(dw_off)
                    if known:
                        win.append((max(0, known - 0x40000), known + 0x40000))
                except Exception:
                    pass
                win += [(0x2500000, 0x2700000),
                        (0x2700000, 0x2900000),
                        (0x2900000, 0x2A80000)]
                self._es_scan_state = {"windows": win, "wi": 0,
                                       "off": win[0][0], "checked": 0}
                self._es_scan_info = {"windows": [[hex(a), hex(b)] for a, b in win],
                                      "checked": 0, "hits": 0, "found": 0}
            st = self._es_scan_state
            SLICE = 500
            done = 0
            while done < SLICE:
                if st["wi"] >= len(st["windows"]):
                    break
                _lo, _hi = st["windows"][st["wi"]]
                if st["off"] >= _hi:
                    st["wi"] += 1
                    if st["wi"] < len(st["windows"]):
                        st["off"] = st["windows"][st["wi"]][0]
                    continue
                scan_off = st["off"]
                st["off"] += 8
                done += 1
                st["checked"] += 1
                self._es_scan_info["checked"] = st["checked"]
                cand_ptr = self.read_uint64(self.client_base + scan_off)
                if cand_ptr and cand_ptr > 0x10000 and cand_ptr < 0x7fffffffffff:
                    chunk0 = self.read_uint64(cand_ptr + 0x10)
                    if chunk0 and chunk0 > 0x10000:
                        c0_bytes = self.read_bytes(chunk0, 512 * 8)
                        if c0_bytes:
                            for i in range(16):
                                ent = struct.unpack('<Q', c0_bytes[i*8:(i+1)*8])[0]
                                if ent and ent > 0x10000 and self._is_player_controller(ent):
                                    dw_entity_list = self.client_base + scan_off
                                    raw_ptr = cand_ptr
                                    self._es_scan_info["hits"] += 1
                                    self._es_scan_info["found"] = hex(scan_off)
                                    logger.info(f"Auto-detected dwEntityList offset at client.dll + 0x{scan_off:X}")
                                    break
                            if raw_ptr:
                                break
                if raw_ptr:
                    break
            if raw_ptr:
                self._es_scan_state = None
            elif st["wi"] >= len(st["windows"]):
                # Exhausted every window: cool down before the next full cycle
                # so menu/lobby idling doesn't burn RPMs forever.
                self._es_scan_state = None
                self._es_scan_cooldown_until = time.time() + 60.0
                try:
                    self._es_scan_info["exhausted"] = True
                except Exception:
                    pass

        if not raw_ptr:
            try:
                self._es_layout_info = {"tried": 0, "best": 0, "local": False}
            except Exception:
                pass
            return

        candidates = []
        seen = set()

        arr_ptrs = [raw_ptr]
        for base_off in (0x0, 0x10):
            arr = self.read_uint64(dw_entity_list + base_off)
            if arr and arr > 0x10000 and arr not in arr_ptrs:
                arr_ptrs.append(arr)

        for arr in arr_ptrs:
            for chunk_off in (0x10, 0x0):
                for stride in (96, 104, 112, 120, 128):
                    cand = (arr, chunk_off, stride)
                    if cand not in seen:
                        seen.add(cand)
                        candidates.append(cand)

        best = None
        best_score = 0
        best_local = False
        for arr, chunk_off, stride in candidates:
            score = 0
            matched_local = False
            for c in range(4):
                chunk = self.read_uint64(arr + chunk_off + 8 * c)
                if not chunk: continue
                chunk_bytes = self.read_bytes(chunk, 512 * stride)
                if not chunk_bytes: continue
                for i in range(512):
                    ent = struct.unpack('<Q', chunk_bytes[stride * i : stride * i + 8])[0]
                    if not ent or ent < 0x10000 or ent > 0x7fffffffffff: continue
                    if local_ctrl and ent == local_ctrl:
                        matched_local = True
                    if self._is_player_controller(ent):
                        score += 10
            if matched_local:
                score += 10000
            if score > best_score:
                best_score = score
                best_local = matched_local
                best = (arr, chunk_off, stride)

        try:
            self._es_layout_info = {"tried": len(candidates),
                                    "best": best_score,
                                    "local": bool(best_local)}
        except Exception:
            pass

        if best and best_score > 0:
            if (self._es_arr, self._es_chunk_off, self._es_stride) != best:
                self._es_arr, self._es_chunk_off, self._es_stride = best
                logger.info(f"Detected entity list layout: base_off/arr=0x{self._es_arr:X}, chunk_off=0x{self._es_chunk_off:X}, slot_stride={self._es_stride}")
        elif raw_ptr and raw_ptr > 0x10000:
            self._es_arr = raw_ptr
            self._es_chunk_off = 0x10
            self._es_stride = 112

    def _resolve_site_and_pos(self, raw_pos: Any, map_name: str, bomb_site_id: int, players: list) -> tuple:
        b_fallback = {
            "de_dust2":   (1130.0, 2421.0, -1623.0, 2591.0),
            "de_mirage":  (-501.0, -2281.0, -2045.0, 453.0),
            "de_inferno": (1951.0, 624.0, 381.0, 2893.0),
            "de_nuke":    (608.0, -828.0, 548.0, -1016.0),
            "de_vertigo": (-202.0, -594.0, -2319.0, 841.0),
            "de_ancient": (-1585.0, 854.0, 1066.0, 107.0),
            "de_anubis":  (1101.0, 1934.0, -1100.0, 746.0),
            "de_overpass":(-2723.0, 476.0, -927.0, -16.0),
            "de_cache":   (1160.0, 1600.0, -1150.0, 1600.0),
            "de_thera":   (-350.0, 2237.0, -169.0, -1718.0),
            "de_mills":   (-2723.0, 476.0, -927.0, -16.0)
        }

        fb = b_fallback.get(map_name)
        ax, ay, bx, by = fb if fb else (0.0, 0.0, 0.0, 0.0)

        # 1. Defusing player priority: If someone is actively defusing, their position is 100% authoritative
        defusing_player = next((p for p in (players or []) if p.get("m_is_defusing") and not p.get("m_is_dead") and p.get("m_position")), None)
        if defusing_player:
            d_pos = defusing_player["m_position"]
            if abs(d_pos.get("x", 0.0)) > 1.0 or abs(d_pos.get("y", 0.0)) > 1.0:
                b_pos = dict(d_pos)
                if map_name == "de_nuke":
                    site = "B" if b_pos.get("z", 0.0) < -350.0 else "A"
                elif fb:
                    dA = (b_pos["x"] - ax)**2 + (b_pos["y"] - ay)**2
                    dB = (b_pos["x"] - bx)**2 + (b_pos["y"] - by)**2
                    site = "A" if dA <= dB else "B"
                elif bomb_site_id in (0, 1):
                    site = "B" if bomb_site_id == 1 else "A"
                else:
                    site = "A"
                return site, b_pos

        b_pos = {"x": 0.0, "y": 0.0, "z": 0.0}
        has_real_pos = False

        # 2. Check raw_pos from C_PlantedC4 entity
        if raw_pos and isinstance(raw_pos, dict) and (abs(raw_pos.get("x", 0.0)) > 1.0 or abs(raw_pos.get("y", 0.0)) > 1.0):
            b_pos = dict(raw_pos)
            has_real_pos = True
        elif hasattr(self, '_last_plant_pos') and self._last_plant_pos and (abs(self._last_plant_pos.get("x", 0.0)) > 1.0 or abs(self._last_plant_pos.get("y", 0.0)) > 1.0):
            lp = self._last_plant_pos
            if fb:
                dA = (lp["x"] - ax)**2 + (lp["y"] - ay)**2
                dB = (lp["x"] - bx)**2 + (lp["y"] - by)**2
                if min(dA, dB) <= (1600.0 * 1600.0):
                    b_pos = dict(lp)
                    has_real_pos = True

        # 3. Determine site:
        # Spatial 3D coordinates are 100% authoritative when available
        site = None
        if has_real_pos and fb:
            if map_name == "de_nuke":
                site = "B" if b_pos.get("z", 0.0) < -350.0 else "A"
            else:
                dA = (b_pos["x"] - ax)**2 + (b_pos["y"] - ay)**2
                dB = (b_pos["x"] - bx)**2 + (b_pos["y"] - by)**2
                if min(dA, dB) <= (1600.0 * 1600.0):
                    site = "A" if dA <= dB else "B"
                else:
                    # Outside any reasonable site radius; snap to closest site
                    site = "A" if dA <= dB else "B"
                    has_real_pos = False

        # 4. Fallback site determination if no real position was found
        if site is None:
            # Check player proximity near site centers
            if players and fb:
                best_site_dist = float('inf')
                best_site = None
                t_players = [p for p in players if p.get("m_team") == 2 and not p.get("m_is_dead") and p.get("m_position")]
                if not t_players:
                    t_players = [p for p in players if not p.get("m_is_dead") and p.get("m_position")]
                for tp in t_players:
                    pos = tp["m_position"]
                    px, py = pos.get("x", 0.0), pos.get("y", 0.0)
                    if abs(px) > 1.0 or abs(py) > 1.0:
                        dA = (px - ax)**2 + (py - ay)**2
                        dB = (px - bx)**2 + (py - by)**2
                        if dA < best_site_dist:
                            best_site_dist = dA
                            best_site = "A"
                        if dB < best_site_dist:
                            best_site_dist = dB
                            best_site = "B"
                if best_site:
                    site = best_site

            if site is None and bomb_site_id in (0, 1):
                site = "B" if bomb_site_id == 1 else "A"

            if site is None:
                site = "A"

        # 5. If no valid real position was found, populate exact static site center
        if not has_real_pos and fb:
            b_pos = {"x": ax if site == "A" else bx, "y": ay if site == "A" else by, "z": 0.0}

        return site, b_pos

    def _get_curtime(self, offsets: Any) -> float:
        """Read the game's current time. Prefers the auto-located GlobalVars
        struct (self-heals after CS2 updates move dwGlobalVars), then calibrated
        / probed GlobalVars offsets; hardcoded client.dll curtime RVAs are only a
        last resort because they go stale on every game update."""
        candidates = []
        # 1) Auto-located GlobalVars (set by get_map_name when offsets go stale)
        if self._map_src_gvars:
            candidates.append(self._map_src_gvars)
        # 2) GlobalVars pointer from the (possibly live-patched) offset
        if self.client_base:
            dw_global_vars = self.read_uint64(self.client_base + _off(offsets, "client.dll", "dwGlobalVars"))
            if dw_global_vars and dw_global_vars > 0x10000:
                candidates.append(dw_global_vars)
        probe_offs = ((self._curtime_off,) if self._curtime_off else ()) + (0x30, 0x2C, 0x34, 0x38, 0x14, 0x00)
        for gv in candidates:
            for off in probe_offs:
                t = self.read_float(gv + off)
                if 10.0 <= t <= 200000.0:
                    if self._curtime_off != off:
                        self._curtime_off = off
                    return t
        # 3) Last resort: static RVAs (break on every game update)
        if self.client_base:
            for off in (0x209eaa0, 0x2010f98, 0x20a8f0c):
                t = self.read_float(self.client_base + off)
                if 10.0 <= t <= 200000.0:
                    return t
        return 0.0

    def _detect_curtime_offset(self, offsets: Any, c4_blow: float, timer_length: float,
                               local_remaining: float) -> None:
        """Find which dwGlobalVars offset carries the same time base as m_flC4Blow.
        Uses the wall-clock bomb estimate as ground truth (the bomb ticks in real
        time), then caches the winning offset."""
        now = time.time()
        if now - self._last_curtime_scan < 2.0:
            return
        self._last_curtime_scan = now
        if c4_blow <= 0.0 or timer_length <= 0.0:
            return
        dw_global_vars = self.read_uint64(self.client_base + offsets.get("client.dll", "dwGlobalVars"))
        if not dw_global_vars:
            return
        best_off = None
        best_diff = float('inf')
        for off in (0x30, 0x2C, 0x34, 0x38, 0x14, 0x00):
            t = self.read_float(dw_global_vars + off)
            if t <= 0.0:
                continue
            rem = c4_blow - t
            if rem < -2.0 or rem > timer_length + 8.0:
                continue
            diff = abs(rem - local_remaining)
            if diff < best_diff:
                best_diff = diff
                best_off = off
        if best_off is not None and best_off != self._curtime_off:
            self._curtime_off = best_off
            logger.info(f"Detected globalvars curtime offset: 0x{best_off:X}")

    def get_debug_info(self, offsets: Any) -> dict:
        """Step-by-step diagnostic for 'radar sees nothing' reports.
        Cheap by design (a handful of RPM reads) and never raises."""
        info = {
            "pid": self.pid,
            "is_connected": bool(self.is_connected),
            "client_base": self.client_base,
            "es_layout": {"arr": self._es_arr,
                          "chunk_off": self._es_chunk_off,
                          "stride": self._es_stride,
                          "detected_at": self._es_detected_at},
            "error": "",
        }
        try:
            info["offsets_source"] = getattr(offsets, "source", "?")
            info["offsets_update_ok"] = getattr(offsets, "last_update_ok", None)
            info["offsets_update_msg"] = (getattr(offsets, "last_update_msg", "") or "")[:200]
            info["offsets_update_at"] = getattr(offsets, "last_update_at", None)
            cp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "offsets_cache.json")
            if os.path.exists(cp):
                    info["offsets_cache_mtime"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(cp)))
        except Exception:
            pass
        try:
            info["cs2_pids"] = self.find_all_processes("cs2.exe")
        except Exception:
            info["cs2_pids"] = []
        try:
            saved_pid = self.pid
            info["client_base_now"] = self.get_module_base("client.dll")
            self.pid = saved_pid
        except Exception:
            info["client_base_now"] = 0
        try:
            info["base_matches"] = bool(info.get("client_base_now") and info.get("client_base_now") == self.client_base)
        except Exception:
            info["base_matches"] = False
        try:
            info["es_scan"] = dict(self._es_scan_info or {})
        except Exception:
            info["es_scan"] = {}
        try:
            info["es_layout_score"] = dict(self._es_layout_info or {})
        except Exception:
            info["es_layout_score"] = {}
        try:
            if not self.is_connected or not self.client_base:
                info["error"] = "not attached to cs2.exe"
                return info
            gl = {}
            for k in ("dwEntityList", "dwGlobalVars",
                      "dwLocalPlayerController", "dwGameRules", "dwPlantedC4"):
                try:
                    gl[k] = offsets.get("client.dll", k)
                except Exception:
                    gl[k] = 0
            info["offsets"] = gl
            dw_el = self.client_base + (gl.get("dwEntityList") or 0)
            el_ptr = self.read_uint64(dw_el) if dw_el else 0
            info["entity_list_ptr"] = el_ptr
            gv_ptr = self.read_uint64(self.client_base + (gl.get("dwGlobalVars") or 0))
            info["globalvars_ptr"] = gv_ptr
            cands = []
            if gv_ptr and gv_ptr > 0x10000:
                for off in (0x180, 0x188, 0x160, 0x168, 0x170, 0x178):
                    try:
                        p = self.read_uint64(gv_ptr + off)
                    except Exception:
                        continue
                    if p and 0x10000 < p < 0x7FFFFFFFFFFF:
                        s = self._clean_map_string(self.read_string(p, 48))
                        if s:
                            cands.append({"off": hex(off), "s": s,
                                          "rank": self._map_name_rank(s)})
            info["map_candidates"] = cands[:8]
            try:
                info["map_name"] = self.get_map_name(offsets)
            except Exception as e:
                info["map_name"] = ""
                info["error"] = f"map: {e}"[:200]
            try:
                local = self.read_uint64(self.client_base + (gl.get("dwLocalPlayerController") or 0))
            except Exception:
                local = 0
            info["local_controller"] = local
            arr = self._es_arr or el_ptr
            info["es_arr_in_use"] = arr
            total = 0
            sample = []
            if arr:
                try:
                    off_name = _off(offsets, "client.dll_client", "CBasePlayerController", "m_iszPlayerName")
                    off_team = offsets.get("client.dll_client", "C_BaseEntity", "m_iTeamNum") or 999
                except Exception:
                    off_name, off_team = 1780, 999
                for c in range(4):
                    try:
                        chunk = self.read_uint64(arr + self._es_chunk_off + 8 * c)
                    except Exception:
                        chunk = 0
                    if not chunk:
                        continue
                    try:
                        blob = self.read_bytes(chunk, 128 * self._es_stride)
                    except Exception:
                        blob = None
                    if not blob:
                        continue
                    for i in range(128):
                        ent = struct.unpack("<Q", blob[self._es_stride * i:self._es_stride * i + 8])[0]
                        if not ent or ent < 0x10000 or ent > 0x7fffffffffff:
                            continue
                        try:
                            if not self._is_player_controller(ent):
                                continue
                        except Exception:
                            continue
                        total += 1
                        if len(sample) < 6:
                            try:
                                nm = self.read_string(ent + off_name) or ""
                                tb = self.read_bytes(ent + off_team, 1)
                                tm = tb[0] if tb else -1
                            except Exception:
                                nm, tm = "", -1
                            sample.append({"name": nm[:24], "team": tm,
                                           "ptr": hex(ent)})
                    if total >= 64:
                        break
            info["controllers_seen"] = total
            info["controllers_sample"] = sample
        except Exception as e:
            info["error"] = str(e)[:200]
        return info

    def get_radar_snapshot(self, offsets: Any) -> Optional[dict]:
        try:
            # TTL page cache: expire stale entries instead of wiping everything,
            # so reads within a frame share one RPM fetch per page.
            now_sweep = time.time()
            if now_sweep - self._last_page_sweep > 2.0:
                self._last_page_sweep = now_sweep
                dead = [k for k, (d, t) in self._page_cache.items() if now_sweep - t > 1.0]
                for k in dead:
                    self._page_cache.pop(k, None)
            if not self.is_connected:
                if not self.attach(offsets):
                    return None

            dw_entity_list = self.client_base + (offsets.get("client.dll", "dwEntityList") or offsets.get("client.dll", "dwGameEntitySystem"))
            now_detect = time.time()
            if self._es_arr == 0 or (now_detect - self._es_detected_at > 10.0):
                self._detect_entity_layout(offsets)
                self._es_detected_at = now_detect
            entity_list_arr = self._es_arr
            dw_local_ctrl = 0
            
            if not dw_entity_list or not entity_list_arr:
                return None

            off_pawn_scene = offsets.get("client.dll_client", "C_BaseEntity", "m_pGameSceneNode") or 816
            off_scene_origin = offsets.get("client.dll_client", "CGameSceneNode", "m_vecAbsOrigin") or 200
            off_pawn_health = offsets.get("client.dll_client", "C_BaseEntity", "m_iHealth") or 844
            off_pawn_lifestate = offsets.get("client.dll_client", "C_BaseEntity", "m_lifeState") or 852
            off_weapon_services = _off(offsets, "client.dll_client", "C_BasePlayerPawn", "m_pWeaponServices")

            off_ctrl_name1 = _off(offsets, "client.dll_client", "CBasePlayerController", "m_iszPlayerName")
            off_ctrl_name2 = _off(offsets, "client.dll_client", "CCSPlayerController", "m_sSanitizedPlayerName")
            off_ctrl_team = offsets.get("client.dll_client", "C_BaseEntity", "m_iTeamNum") or 999
            off_ctrl_color = _off(offsets, "client.dll_client", "CCSPlayerController", "m_iCompTeammateColor")
            off_h_pawn = _off(offsets, "client.dll_client", "CCSPlayerController", "m_hPlayerPawn")
            off_pawn_is_alive = _off(offsets, "client.dll_client", "CCSPlayerController", "m_bPawnIsAlive")
            off_ctrl_health = _off(offsets, "client.dll_client", "CCSPlayerController", "m_iPawnHealth")
            off_ctrl_armor = _off(offsets, "client.dll_client", "CCSPlayerController", "m_iPawnArmor")
            off_money_services = _off(offsets, "client.dll_client", "CCSPlayerController", "m_pInGameMoneyServices")
            off_ctrl_last_place = _off(offsets, "client.dll_client", "CCSPlayerController", "m_szLastPlaceName")
            off_is_local = _off(offsets, "client.dll_client", "CBasePlayerController", "m_bIsLocalPlayerController")
            off_pawn_is_defusing = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_bIsDefusing")
            off_flash_duration = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_flFlashDuration")
            off_flash_max_alpha = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_flFlashMaxAlpha")
            off_flash_bang_time = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_flFlashBangTime")

            off_econ_entity_attr = _off(offsets, "client.dll_client", "C_EconEntity", "m_AttributeManager")
            off_attr_item = offsets.get("client.dll_client", "C_AttributeContainer", "m_Item") or 80
            off_econ_item_def_idx = offsets.get("client.dll_client", "C_EconItemView", "m_iItemDefinitionIndex") or 442
            # Precomputed econ item def index offset for block reads
            off_item_id = off_econ_entity_attr + off_attr_item + off_econ_item_def_idx

            off_action_tracking = _off(offsets, "client.dll_client", "CCSPlayerController", "m_pActionTrackingServices")
            off_per_round_stats = offsets.get("client.dll_client", "CCSPlayerController_ActionTrackingServices", "m_perRoundStats") or 64
            off_equipment_value = offsets.get("client.dll_client", "CSPerRoundStats_t", "m_iEquipmentValue") or 64

            local_team = 3
            map_name = self.get_map_name(offsets)
            # Guard: never let a non-map token (UI/lobby leftover that shares a
            # cs_/de_ prefix) become a bounds key or reach the overlay. Unknown
            # but map-shaped names still pass; anything unranked falls back.
            if self._map_name_rank(map_name) == 0:
                map_name = "de_dust2"
            game_time = self._get_curtime(offsets)

            # 1. Scan controllers to find active player entries (entity chunks 0-24)
            controllers = []
            for c in range(24):
                chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c)
                if not chunk: continue
                chunk_bytes = self.read_bytes(chunk, 512 * self._es_stride)
                if not chunk_bytes: continue

                for i in range(512):
                    offset = self._es_stride * i
                    ctrl = struct.unpack('<Q', chunk_bytes[offset : offset+8])[0]
                    if not ctrl or ctrl < 0x10000 or ctrl > 0x7fffffffffff: continue

                    # Source 2 CEntityIdentity check for cs_player_controller
                    identity_ptr = self.read_uint64(ctrl + 0x10)
                    if not identity_ptr or identity_ptr <= 0x10000: continue
                    designer_name_ptr = self.read_uint64(identity_ptr + 0x20)
                    if not designer_name_ptr or designer_name_ptr <= 0x10000: continue
                    dname = self.read_string(designer_name_ptr, 64)
                    if dname != "cs_player_controller": continue

                    name = self.read_string(ctrl + off_ctrl_name1) or self.read_string(ctrl + off_ctrl_name2)
                    team_b = self.read_bytes(ctrl + off_ctrl_team, 1)
                    team = team_b[0] if team_b else 0

                    if name and team in (2, 3):
                        h_pawn = self.read_uint32(ctrl + off_h_pawn)
                        is_alive_b = self.read_bytes(ctrl + off_pawn_is_alive, 1)
                        is_alive_ctrl = bool(is_alive_b[0]) if is_alive_b else False
                        health_ctrl = self.read_int32(ctrl + off_ctrl_health)
                        armor_ctrl = self.read_int32(ctrl + off_ctrl_armor)
                        color = self.read_int32(ctrl + off_ctrl_color)
                        
                        money_services = self.read_uint64(ctrl + off_money_services)
                        money = self.read_int32(money_services + 64) if money_services else 0

                        action_tracking = self.read_uint64(ctrl + off_action_tracking)
                        equipment_value = 0
                        kills = 0
                        deaths = 0
                        assists = 0
                        headshots = 0
                        hs_pct = 0
                        if action_tracking:
                            round_stats = self.read_uint64(action_tracking + off_per_round_stats)
                            if round_stats:
                                equipment_value = self.read_int32(round_stats + off_equipment_value)
                            
                            # Read total match stats from ActionTrackingServices + 168 (m_matchStats)
                            match_stats_ptr = action_tracking + 168
                            kills = self.read_int32(match_stats_ptr + 48)
                            deaths = self.read_int32(match_stats_ptr + 52)
                            assists = self.read_int32(match_stats_ptr + 56)
                            headshots = self.read_int32(match_stats_ptr + 80)
                            if kills > 0:
                                hs_pct = int(round((headshots / kills) * 100))

                        last_place_raw = self.read_string(ctrl + off_ctrl_last_place, 32) or ""
                        last_place = PLACE_TOKEN_MAP.get(last_place_raw, last_place_raw)

                        is_local_b = self.read_bytes(ctrl + off_is_local, 1)
                        is_local = bool(is_local_b[0]) if is_local_b else False
                        ping = self.read_int32(ctrl + (_off(offsets, "client.dll_client", "CCSPlayerController", "m_iPing")))
                        if ping < 0 or ping > 3000:
                            ping = 0
                        controllers.append({
                            "name": name,
                            "team": team,
                            "color": color,
                            "money": money,
                            "equipment_value": equipment_value,
                            "kills": kills,
                            "deaths": deaths,
                            "assists": assists,
                            "headshots": headshots,
                            "hs_pct": hs_pct,
                            "h_pawn": h_pawn,
                            "ctrl_ptr": ctrl,
                            "is_alive_ctrl": is_alive_ctrl,
                            "health_ctrl": health_ctrl,
                            "armor_ctrl": armor_ctrl,
                            "place": last_place,
                            "is_local": is_local,
                            "ping": ping
                        })

            for ctrl_data in controllers:
                if ctrl_data.get("is_local"):
                    dw_local_ctrl = ctrl_data.get("ctrl_ptr", 0)
                    local_team = ctrl_data.get("team", 3)
                    break

            # 2. Resolve pawns directly using controller handles for instant Deathmatch respawn tracking
            players = []
            player_idx = 1

            for ctrl_data in controllers:
                h_pawn = ctrl_data["h_pawn"]
                p_idx = h_pawn & 0x7FFF
                
                c_idx = p_idx >> 9
                s_idx = p_idx & 0x1FF
                
                chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c_idx)
                pawn_ptr = self.read_uint64(chunk + self._es_stride * s_idx) if chunk else 0

                position = {"x": 0.0, "y": 0.0, "z": 0.0}
                eye_angle_y = 0.0
                weapons_carried = []
                active_weapon = "Knife"
                clip1 = 0
                reserve = 0
                speed = 0.0
                is_walking = False
                is_scoped = False

                health = ctrl_data["health_ctrl"]
                is_dead = not ctrl_data["is_alive_ctrl"]

                if pawn_ptr and pawn_ptr > 0x10000:
                    pawn_hp = self.read_int32(pawn_ptr + off_pawn_health)
                    pawn_lifestate = self.read_int32(pawn_ptr + off_pawn_lifestate)
                    
                    # Read live health and life state from the current pawn
                    if pawn_hp > 0 and pawn_lifestate in (0, 256):
                        health = pawn_hp
                        is_dead = False
                    elif pawn_hp == 0 or pawn_lifestate != 0:
                        if pawn_hp > 0:
                            health = pawn_hp
                            is_dead = False

                    scene_node = self.read_uint64(pawn_ptr + off_pawn_scene)
                    if scene_node and scene_node > 0x10000:
                        position = self.read_vec3(scene_node + off_scene_origin)

                    if (position["x"] == 0.0 and position["y"] == 0.0) and pawn_ptr:
                        position = self.read_vec3(pawn_ptr + 0x127C) # m_vOldOrigin fallback

                    # Eye yaw = m_angEyeAngles.yaw (QAngle is pitch/yaw/roll, so
                    # yaw sits 4 bytes past the struct start). Schema-driven:
                    # the old hardcoded 0x3354 died with a game update and left
                    # every cone pointing the same way.
                    off_eye_angles = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_angEyeAngles")
                    eye_angle_y = self.read_float(pawn_ptr + off_eye_angles + 4)

                    off_vel = _off(offsets, "client.dll_client", "C_BaseEntity", "m_vecAbsVelocity")
                    vel = self.read_vec3(pawn_ptr + off_vel)
                    speed = (vel["x"] ** 2 + vel["y"] ** 2) ** 0.5
                    off_walking = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_bIsWalking")
                    walk_b = self.read_bytes(pawn_ptr + off_walking, 1)
                    is_walking = bool(walk_b[0]) if walk_b else False
                    off_scoped = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_bIsScoped")
                    scoped_b = self.read_bytes(pawn_ptr + off_scoped, 1)
                    is_scoped = bool(scoped_b[0]) if scoped_b else False

                    weapon_services = self.read_uint64(pawn_ptr + off_weapon_services)
                    clip1 = 0
                    reserve = 0
                    if weapon_services:
                        act_h = self.read_uint32(weapon_services + 96)
                        act_idx = act_h & 0x7FFF
                        if act_idx:
                            w_chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * (act_idx >> 9))
                            if w_chunk:
                                w_ptr = self.read_uint64(w_chunk + self._es_stride * (act_idx & 0x1FF))
                                if w_ptr and w_ptr > 0x10000:
                                    item_view = w_ptr + off_econ_entity_attr + off_attr_item
                                    item_id = self.read_uint16(item_view + off_econ_item_def_idx)
                                    active_weapon = WEAPON_NAMES.get(item_id, f"Weapon #{item_id}")
                                    off_clip1 = _off(offsets, "client.dll_client", "C_BasePlayerWeapon", "m_iClip1")
                                    off_reserve = _off(offsets, "client.dll_client", "C_BasePlayerWeapon", "m_pReserveAmmo")
                                    clip1 = self.read_int32(w_ptr + off_clip1)
                                    reserve_ptr = self.read_uint64(w_ptr + off_reserve)
                                    if reserve_ptr and reserve_ptr > 0x10000:
                                        reserve = self.read_int32(reserve_ptr)
                                    if clip1 < 0 or clip1 > 500: clip1 = 0
                                    if reserve < 0 or reserve > 9999: reserve = 0

                        my_weapons_size = self.read_int32(weapon_services + 72)
                        my_weapons_data = self.read_uint64(weapon_services + 80)
                        if my_weapons_data and 0 < my_weapons_size < 32:
                            handles_raw = self.read_bytes(my_weapons_data, my_weapons_size * 4)
                            if handles_raw:
                                for w_i in range(my_weapons_size):
                                    w_handle = struct.unpack('<I', handles_raw[w_i*4 : (w_i+1)*4])[0]
                                    w_idx = w_handle & 0x7FFF
                                    if not w_idx: continue
                                    w_chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * (w_idx >> 9))
                                    if w_chunk:
                                        w_ptr = self.read_uint64(w_chunk + self._es_stride * (w_idx & 0x1FF))
                                        if w_ptr and w_ptr > 0x10000:
                                            item_view = w_ptr + off_econ_entity_attr + off_attr_item
                                            item_id = self.read_uint16(item_view + off_econ_item_def_idx)
                                            w_name = WEAPON_NAMES.get(item_id, "")
                                            if w_name:
                                                if "Knife" in w_name or w_name in ("Knife", "Bayonet", "Karambit", "Butterfly"):
                                                    if not any("Knife" in existing or existing in ("Knife", "Bayonet", "Karambit", "Butterfly") for existing in weapons_carried):
                                                        weapons_carried.append("Knife")
                                                elif w_name not in weapons_carried:
                                                    weapons_carried.append(w_name)

                is_defusing = False
                is_planting = False
                flash_duration = 0.0
                is_flashed = False
                is_headshot = False
                has_defuser = False
                in_bomb_zone = False
                if pawn_ptr and pawn_ptr > 0x10000:
                    defusing_byte = self.read_bytes(pawn_ptr + off_pawn_is_defusing, 1)
                    is_defusing = bool(defusing_byte[0]) if defusing_byte else False
                    # m_bInBombZone (offset 5385)
                    off_in_bomb_zone = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_bInBombZone")
                    in_bomb_zone_b = self.read_bytes(pawn_ptr + off_in_bomb_zone, 1)
                    in_bomb_zone = bool(in_bomb_zone_b and in_bomb_zone_b[0] != 0)

                    # m_iBlockingUseActionInProgress == 1 means the pawn is in the
                    # C4 plant animation (UseAction 1). Works for all plant zones.
                    off_use_action = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_iBlockingUseActionInProgress")
                    use_action_b = self.read_bytes(pawn_ptr + off_use_action, 1)
                    is_planting = bool(use_action_b and use_action_b[0] == 1)
                    if (is_planting or (in_bomb_zone and active_weapon in ("C4", "weapon_c4") and speed < 2.0)) and position and (abs(position.get("x", 0.0)) > 1.0 or abs(position.get("y", 0.0)) > 1.0):
                        self._last_plant_pos = dict(position)
                    # Real flash detection. Smoke dims vision through the SAME
                    # flash-alpha fields, so a high m_flFlashMaxAlpha alone would
                    # wrongly flag players near a smoke. m_flFlashBangTime is only
                    # written when an actual flashbang detonates, so require a
                    # recent flashbang event in addition to duration + alpha.
                    dur = self.read_float(pawn_ptr + off_flash_duration)
                    flash_alpha = self.read_float(pawn_ptr + off_flash_max_alpha)
                    bang_time = self.read_float(pawn_ptr + off_flash_bang_time)
                    bang_age = (game_time - bang_time) if (bang_time > 0.0 and game_time > 0.0) else -1.0
                    if 0.05 < dur < 15.0 and flash_alpha > 100.0 and 0.0 <= bang_age < 6.0:
                        flash_duration = round(dur, 2)
                        is_flashed = True
                    # Check hitgroup for genuine headshot (HitGroup 1 = HEAD)
                    last_hitgroup = self.read_int32(pawn_ptr + 7256) # m_iLastHitGroup
                    is_headshot = (last_hitgroup == 1)

                    # Exact CS2 Defuse Kit detection for CT team
                    is_ct = (ctrl_data.get("team") == 3)
                    has_defuser = False

                    if is_ct:
                        # Check 1: C_CSPlayerPawn m_bRetakesHasDefuseKit (retakes fallback, offset 5752)
                        off_retakes_kit = _off(offsets, "client.dll_client", "C_CSPlayerPawn", "m_bRetakesHasDefuseKit")
                        ret_byte = self.read_bytes(pawn_ptr + off_retakes_kit, 1)
                        has_defuser_pawn = (ret_byte[0] != 0) if ret_byte else False

                        # Check 2: CCSPlayer_ItemServices m_bHasDefuser (offset 0x48 / 72)
                        has_defuser_service = False
                        off_item_services = _off(offsets, "client.dll_client", "C_BasePlayerPawn", "m_pItemServices")
                        off_has_defuser_svc = offsets.get("client.dll_client", "CCSPlayer_ItemServices", "m_bHasDefuser") or 72
                        item_services_ptr = self.read_uint64(pawn_ptr + off_item_services)
                        if item_services_ptr and item_services_ptr > 0x10000:
                            svc_byte = self.read_bytes(item_services_ptr + off_has_defuser_svc, 1)
                            has_defuser_service = (svc_byte[0] != 0) if svc_byte else False

                        # Check 3: Item Definition Index 400 ("Defuse Kit") in carried weapons
                        has_defuser_item = any(w == "Defuse Kit" for w in weapons_carried)

                        has_defuser = has_defuser_pawn or has_defuser_service or has_defuser_item

                        if has_defuser and "Defuse Kit" not in weapons_carried:
                            weapons_carried.append("Defuse Kit")
                    else:
                        has_defuser = False
                        if "Defuse Kit" in weapons_carried:
                            weapons_carried.remove("Defuse Kit")

                p_key = ctrl_data.get("ctrl_ptr") or ctrl_data["name"]
                if not is_dead:
                    primary_wep = None
                    for w in weapons_carried:
                        if w not in ("Knife", "C4", "Defuse Kit") and not any(g in w for g in ("Flashbang", "HE Grenade", "Smoke", "Molotov", "Incendiary", "Decoy")):
                            primary_wep = w
                            break
                    main_wep = primary_wep or (active_weapon if active_weapon != "Knife" else None)
                    if main_wep:
                        self._last_main_weapons[p_key] = main_wep
                    if active_weapon:
                        self._last_active_weapons[p_key] = active_weapon
                    if weapons_carried:
                        self._last_carried_weapons[p_key] = weapons_carried
                else:
                    if p_key in self._last_active_weapons:
                        active_weapon = self._last_active_weapons[p_key]
                    elif p_key in self._last_main_weapons:
                        active_weapon = self._last_main_weapons[p_key]
                    if p_key in self._last_carried_weapons and not weapons_carried:
                        weapons_carried = self._last_carried_weapons[p_key]

                has_bomb = "C4" in weapons_carried or active_weapon in ("C4", "weapon_c4")
                if has_bomb and not is_dead and position and (abs(position.get("x", 0.0)) > 1.0 or abs(position.get("y", 0.0)) > 1.0):
                    self._last_bomb_carrier_pos = dict(position)
                    if is_planting or (in_bomb_zone and active_weapon in ("C4", "weapon_c4") and speed < 2.0):
                        self._last_plant_pos = dict(position)

                players.append({
                    "m_idx": player_idx,
                    "ctrl_ptr": ctrl_data.get("ctrl_ptr", 0),
                    "m_name": ctrl_data["name"],
                    "m_team": ctrl_data["team"],
                    "m_color": ctrl_data["color"],
                    "m_health": health if not is_dead else 0,
                    "m_is_dead": is_dead,
                    "m_is_local": ctrl_data.get("is_local", False),
                    "m_position": position,
                    "m_eye_angle": round(eye_angle_y, 1),
                    "m_money": ctrl_data["money"],
                    "m_armor": ctrl_data["armor_ctrl"],
                    "m_active_weapon": active_weapon,
                    "m_weapons": weapons_carried,
                    "m_has_bomb": has_bomb,
                    "m_has_defuser": has_defuser or "Defuse Kit" in weapons_carried,
                    "m_is_defusing": is_defusing,
                    "m_is_planting": is_planting and has_bomb and not is_dead,
                    "m_is_headshot": is_headshot if is_dead else False,
                    "m_equipment_value": ctrl_data.get("equipment_value", 0),
                    "m_kills": ctrl_data.get("kills", 0),
                    "m_deaths": ctrl_data.get("deaths", 0),
                    "m_assists": ctrl_data.get("assists", 0),
                    "m_headshots": ctrl_data.get("headshots", 0),
                    "m_headshot_pct": ctrl_data.get("hs_pct", 0),
                    "m_flash_duration": round(flash_duration, 2),
                    "m_is_flashed": is_flashed,
                    "m_place": ctrl_data.get("place", ""),
                    "m_ping": ctrl_data.get("ping", 0),
                    "m_speed": round(speed, 1),
                    "m_is_walking": bool(is_walking),
                    "m_is_scoped": bool(is_scoped),
                    "m_clip": clip1,
                    "m_reserve": reserve
                })
                player_idx += 1

            # 3. Active thrown grenades, smoke clouds, and molotov infernos scanning via CEntityIdentity designer names
            MAP_BOUNDS = {"min_x": -5000, "max_x": 5000, "min_y": -5000, "max_y": 5000}

            active_grenades = []
            _seen_trail_ptrs = set()
            _seen_smoke_keys = set()
            _seen_inferno_keys = set()
            _seen_molotov_ptrs = set()   # tracks in-flight molotov/incendiary projectile ptrs
            _seen_inferno_ptrs_now = set()  # tracks live inferno entities this frame
            dropped_weapons = []
            active_pawn_handles = {ctrl.get("h_pawn") for ctrl in controllers if ctrl.get("h_pawn")}
            pawn_to_name = {ctrl.get("h_pawn"): ctrl["name"] for ctrl in controllers if ctrl.get("h_pawn")}
            _seen_weapon_ptrs = set()
            # Persistent state for molotov tracking
            if not hasattr(self, '_molotov_last_pos'): self._molotov_last_pos = {}
            if not hasattr(self, '_molotov_thrower'):  self._molotov_thrower  = {}
            # inferno entity ptr → {start, pos, thrower, fire_positions}
            if not hasattr(self, '_inferno_ptrs'):     self._inferno_ptrs     = {}

            for c in range(24):
                chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c)
                if not chunk: continue
                chunk_bytes = self.read_bytes(chunk, 512 * self._es_stride)
                if not chunk_bytes: continue

                for i in range(512):
                    ent_ptr = struct.unpack('<Q', chunk_bytes[self._es_stride * i : self._es_stride * i + 8])[0]
                    if not ent_ptr or ent_ptr < 0x10000 or ent_ptr > 0x7fffffffffff: continue

                    # Read Source 2 CEntityIdentity at ent_ptr + 0x10
                    identity_ptr = self.read_uint64(ent_ptr + 0x10)
                    if not identity_ptr or identity_ptr <= 0x10000: continue
                    designer_name_ptr = self.read_uint64(identity_ptr + 0x20)
                    if not designer_name_ptr or designer_name_ptr <= 0x10000: continue
                    dname = self.read_string(designer_name_ptr, 64)
                    if not dname: continue

                    # Skip player-related entities
                    if dname in ("cs_player_controller", "cs_player_pawn", "worldent", "cs_gamerules"): continue

                    # ── Inferno entity: tracked by ptr for real timing + smoke detection ──────
                    # CS2 removes the inferno entity when smoke extinguishes it, so entity
                    # lifetime exactly equals real burn time, and smoke detection is automatic.
                    dname_low = dname.lower()
                    if "inferno" in dname_low or dname_low == "c_inferno":
                        now = time.time()
                        _seen_inferno_ptrs_now.add(ent_ptr)

                        if ent_ptr not in self._inferno_ptrs:
                            # First time seeing this inferno entity — read position now
                            owner_handle = self.read_uint32(ent_ptr + 4720) or self.read_uint32(ent_ptr + 1312)
                            thrower = self._resolve_handle_to_name(owner_handle, entity_list_arr, off_ctrl_name1, off_ctrl_name2, off_ctrl_team)
                            gx = gy = gz = 0.0
                            # Source 1: via scene node
                            sc = self.read_uint64(ent_ptr + off_pawn_scene)
                            if sc and sc > 0x10000:
                                raw = self.read_bytes(sc + off_scene_origin, 12)
                                if raw: gx, gy, gz = struct.unpack('<fff', raw)
                            # Source 2: scan direct offsets on the entity
                            if abs(gx) < 1.0 and abs(gy) < 1.0:
                                for pos_off in (1264, 1280, 1296, 864, 880, 1320, 1232, 1248):
                                    raw = self.read_bytes(ent_ptr + pos_off, 12)
                                    if raw:
                                        tx, ty, tz = struct.unpack('<fff', raw)
                                        if 100.0 < abs(tx) < 20000.0 and 100.0 < abs(ty) < 20000.0:
                                            gx, gy, gz = tx, ty, tz; break
                            # Source 3: first fire particle position
                            if abs(gx) < 1.0 and abs(gy) < 1.0:
                                for fc_off in (6496, 5664, 5680):
                                    fc = self.read_uint32(ent_ptr + fc_off)
                                    if fc and 0 < fc <= 64:
                                        raw = self.read_bytes(ent_ptr + 4128, 12)
                                        if raw:
                                            tx, ty, tz = struct.unpack('<fff', raw)
                                            if abs(tx) > 100.0 and abs(ty) > 100.0:
                                                gx, gy, gz = tx, ty, tz; break
                            # Source 4: last known molotov projectile position
                            if abs(gx) < 1.0 and abs(gy) < 1.0 and self._molotov_last_pos:
                                lp = list(self._molotov_last_pos.values())[-1]
                                gx, gy, gz = lp['x'], lp['y'], lp.get('z', 0.0)

                            if abs(gx) > 1.0 or abs(gy) > 1.0:
                                # Check if there's already a projectile-fallback fire nearby:
                                # its start time is earlier and more accurate, so inherit it.
                                early_start = now
                                for fk, fv in self._molotov_fires.items():
                                    if abs(fk[0] - gx) < 150 and abs(fk[1] - gy) < 150:
                                        if fv["m_start"] < early_start:
                                            early_start = fv["m_start"]
                                self._inferno_ptrs[ent_ptr] = {
                                    "start": early_start,
                                    "pos": {"x": round(gx,2), "y": round(gy,2), "z": round(gz,2)},
                                    "thrower": thrower or "",
                                    "fire_positions": []
                                }

                        # Update fire_positions each frame for better visual
                        if ent_ptr in self._inferno_ptrs:
                            fire_count = self.read_uint32(ent_ptr + 6496) or self.read_uint32(ent_ptr + 5664) or 0
                            if 0 < fire_count <= 64:
                                fire_bytes = self.read_bytes(ent_ptr + 4128, fire_count * 12)
                                if fire_bytes:
                                    fps = []
                                    for fi in range(fire_count):
                                        fx, fy, fz = struct.unpack('<fff', fire_bytes[fi*12 : fi*12+12])
                                        if abs(fx) > 1.0 and abs(fy) > 1.0:
                                            fps.append({"x": round(fx,2), "y": round(fy,2), "z": round(fz,2)})
                                    if fps:
                                        self._inferno_ptrs[ent_ptr]["fire_positions"] = fps
                        continue

                    # Read position from scene node (standard path for all other entities)
                    sc = self.read_uint64(ent_ptr + off_pawn_scene)
                    if not sc or sc <= 0x10000: continue
                    g_pos_raw = self.read_bytes(sc + off_scene_origin, 12)
                    if not g_pos_raw: continue
                    gx, gy, gz = struct.unpack('<fff', g_pos_raw)
                    g_pos = {"x": round(gx, 2), "y": round(gy, 2), "z": round(gz, 2)}
                    if abs(gx) < 1.0 and abs(gy) < 1.0: continue
                    if not (MAP_BOUNDS["min_x"] <= gx <= MAP_BOUNDS["max_x"] and
                            MAP_BOUNDS["min_y"] <= gy <= MAP_BOUNDS["max_y"]): continue

                    # Dropped weapons lying on the ground (not held by any player)
                    if dname.startswith("weapon_"):
                        owner_h = self.read_uint32(ent_ptr + 1312) or self.read_uint32(ent_ptr + 4720)
                        _seen_weapon_ptrs.add(ent_ptr)
                        if owner_h and owner_h != 0xFFFFFFFF and owner_h in active_pawn_handles:
                            owner_name = pawn_to_name.get(owner_h)
                            if owner_name:
                                self._dropped_by[ent_ptr] = owner_name
                            continue
                        if dname == "weapon_c4":
                            continue
                        item_id = self.read_uint16(ent_ptr + off_item_id)
                        w_name = WEAPON_NAMES.get(item_id, "")
                        if w_name:
                            dropped_weapons.append({
                                "m_name": w_name,
                                "m_item_id": item_id,
                                "m_position": g_pos,
                                "m_dropped_by": self._dropped_by.get(ent_ptr, "")
                            })
                        continue

                    owner_handle = self.read_uint32(ent_ptr + 4720) or self.read_uint32(ent_ptr + 1312)
                    thrower = self._resolve_handle_to_name(owner_handle, entity_list_arr, off_ctrl_name1, off_ctrl_name2, off_ctrl_team)
                    now = time.time()

                    if False:  # placeholder to keep elif chain below intact
                        g_pos_key = (round(gx, 1), round(gy, 1))
                        _seen_inferno_keys.add(g_pos_key)

                        fire_count = self.read_uint32(ent_ptr + 6496) or self.read_uint32(ent_ptr + 5664) or 16
                        fire_positions = []
                        if 0 < fire_count <= 64:
                            fire_bytes = self.read_bytes(ent_ptr + 4128, fire_count * 12)
                            if fire_bytes:
                                for fi in range(fire_count):
                                    fx, fy, fz = struct.unpack('<fff', fire_bytes[fi*12 : fi*12+12])
                                    if abs(fx) > 1.0 and abs(fy) > 1.0:
                                        fire_positions.append({"x": round(fx, 2), "y": round(fy, 2), "z": round(fz, 2)})
                        if g_pos_key not in self._molotov_fires:
                            self._molotov_fires[g_pos_key] = {
                                "m_position": g_pos,
                                "m_start": now,
                                "m_thrower": thrower,
                                "m_fire_positions": fire_positions
                            }
                        else:
                            self._molotov_fires[g_pos_key]["m_fire_positions"] = fire_positions
                            if thrower:
                                self._molotov_fires[g_pos_key]["m_thrower"] = thrower
                        continue

                    elif dname == "smokegrenade_projectile":
                        b1 = self.read_uint16(ent_ptr + 4732) & 0xFF
                        b2 = self.read_uint16(ent_ptr + 4801) & 0xFF
                        did_smoke = (b1 > 0) or (b2 > 0)
                        if not did_smoke:
                            _seen_trail_ptrs.add(ent_ptr)
                            if ent_ptr not in self._grenade_trails:
                                self._grenade_trails[ent_ptr] = []
                            self._grenade_trails[ent_ptr].append(g_pos)
                            if len(self._grenade_trails[ent_ptr]) > 30:
                                self._grenade_trails[ent_ptr].pop(0)
                            active_grenades.append({
                                "m_type": "projectile",
                                "m_position": g_pos,
                                "m_item_id": 45,
                                "m_trail": self._grenade_trails[ent_ptr][-15:]
                            })
                            continue

                        det_pos_raw = self.read_bytes(ent_ptr + 4752, 12)
                        if det_pos_raw:
                            det_x, det_y, det_z = struct.unpack('<fff', det_pos_raw)
                            if abs(det_x) > 1.0 and abs(det_y) > 1.0:
                                smoke_pos = {"x": round(det_x, 2), "y": round(det_y, 2), "z": round(det_z, 2)}
                            else:
                                smoke_pos = g_pos
                        else:
                            smoke_pos = g_pos

                        g_pos_key = (round(smoke_pos["x"], 1), round(smoke_pos["y"], 1))
                        if g_pos_key not in self._smoke_timers:
                            self._smoke_timers[g_pos_key] = now
                        _seen_smoke_keys.add(g_pos_key)

                        elapsed = round(now - self._smoke_timers[g_pos_key], 1)
                        remaining = max(0.0, round(18.0 - elapsed, 1))
                        if remaining > 0 and elapsed < 18.2:
                            active_grenades.append({
                                "m_type": "smoke",
                                "m_position": smoke_pos,
                                "m_elapsed": elapsed,
                                "m_remaining": remaining,
                                "m_thrower": thrower
                            })
                        continue

                    elif dname in ("molotov_projectile", "incendiarygrenade_projectile"):
                        # Always show as in-flight projectile while entity exists.
                        # Fire effect is started in the post-scan block below when this
                        # entity pointer disappears (i.e. the projectile has exploded).
                        item_id = 46 if dname == "molotov_projectile" else 48
                        _seen_trail_ptrs.add(ent_ptr)
                        _seen_molotov_ptrs.add(ent_ptr)
                        self._molotov_last_pos[ent_ptr] = g_pos
                        self._molotov_thrower[ent_ptr]  = thrower
                        if ent_ptr not in self._grenade_trails:
                            self._grenade_trails[ent_ptr] = []
                        self._grenade_trails[ent_ptr].append(g_pos)
                        if len(self._grenade_trails[ent_ptr]) > 30:
                            self._grenade_trails[ent_ptr].pop(0)
                        active_grenades.append({
                            "m_type": "projectile",
                            "m_position": g_pos,
                            "m_item_id": item_id,
                            "m_trail": self._grenade_trails[ent_ptr][-15:]
                        })
                        continue

                    elif dname in ("flashbang_projectile", "hegrenade_projectile", "decoy_projectile"):
                        item_map = {
                            "flashbang_projectile": 43,
                            "hegrenade_projectile": 44,
                            "decoy_projectile": 47
                        }
                        item_id = item_map.get(dname, 44)
                        _seen_trail_ptrs.add(ent_ptr)
                        if ent_ptr not in self._grenade_trails:
                            self._grenade_trails[ent_ptr] = []
                        self._grenade_trails[ent_ptr].append(g_pos)
                        if len(self._grenade_trails[ent_ptr]) > 30:
                            self._grenade_trails[ent_ptr].pop(0)
                        active_grenades.append({
                            "m_type": "projectile",
                            "m_position": g_pos,
                            "m_item_id": item_id,
                            "m_trail": self._grenade_trails[ent_ptr][-15:]
                        })
                        continue

            # ── Post-scan: detect molotov explosions from disappeared projectile entities ──
            # When a molotov/incendiary projectile entity is gone from the entity list it means
            # the server removed it because it exploded. Use the last known position as the
            # fire origin — this is 100% reliable and works in all match modes.
            for ptr, last_pos in list(self._molotov_last_pos.items()):
                if ptr not in _seen_molotov_ptrs:
                    # Entity disappeared this frame → exploded
                    pos_key = (round(last_pos["x"], 1), round(last_pos["y"], 1))
                    # Only start via this fallback if the inferno entity hasn't already started it
                    inferno_covered = any(
                        abs(v["pos"]["x"] - last_pos["x"]) < 150 and abs(v["pos"]["y"] - last_pos["y"]) < 150
                        for v in self._inferno_ptrs.values()
                    )
                    if not inferno_covered and pos_key not in self._molotov_fires:
                        self._molotov_fires[pos_key] = {
                            "m_position": last_pos,
                            "m_start": now,
                            "m_thrower": self._molotov_thrower.pop(ptr, ""),
                            "m_fire_positions": []
                        }
                    del self._molotov_last_pos[ptr]
                    self._molotov_thrower.pop(ptr, None)

            # ── Inferno entity lifecycle: start/stop fires based on entity presence ──────
            # Start a fire entry for each newly seen inferno entity
            for ptr, data in self._inferno_ptrs.items():
                if ptr in _seen_inferno_ptrs_now:
                    # Use the inferno entity as ground truth for fire position/timing
                    # Build a unique key from position (rounded to nearest 50 units)
                    px = round(data["pos"]["x"] / 50) * 50
                    py = round(data["pos"]["y"] / 50) * 50
                    fire_key = (px, py)
                    # Collect nearby fallback entries — keep the EARLIEST start time seen
                    best_start = data["start"]
                    to_remove = [k for k in self._molotov_fires
                                 if k != fire_key and
                                 abs(k[0] - data["pos"]["x"]) < 150 and
                                 abs(k[1] - data["pos"]["y"]) < 150]
                    for k in to_remove:
                        if self._molotov_fires[k]["m_start"] < best_start:
                            best_start = self._molotov_fires[k]["m_start"]
                        del self._molotov_fires[k]
                    # Also keep the current fire_key entry's start if it exists and is earlier
                    if fire_key in self._molotov_fires:
                        if self._molotov_fires[fire_key]["m_start"] < best_start:
                            best_start = self._molotov_fires[fire_key]["m_start"]
                    # Sync back to data so future frames use the same start
                    data["start"] = best_start
                    self._molotov_fires[fire_key] = {
                        "m_position": data["pos"],
                        "m_start":    best_start,
                        "m_thrower":  data["thrower"],
                        "m_fire_positions": data.get("fire_positions", [])
                    }

            # Remove fires whose inferno entity has disappeared (burned out OR smoked)
            active_fire_ptrs = set(_seen_inferno_ptrs_now)
            for ptr in list(self._inferno_ptrs.keys()):
                if ptr not in active_fire_ptrs:
                    # Entity gone — remove associated fire immediately
                    data = self._inferno_ptrs.pop(ptr)
                    px = round(data["pos"]["x"] / 50) * 50
                    py = round(data["pos"]["y"] / 50) * 50
                    fire_key = (px, py)
                    self._molotov_fires.pop(fire_key, None)
                    # Also remove nearby position-keyed entries (projectile fallback)
                    nearby = [k for k in list(self._molotov_fires)
                              if abs(k[0] - data["pos"]["x"]) < 150 and abs(k[1] - data["pos"]["y"]) < 150]
                    for k in nearby:
                        del self._molotov_fires[k]

            # Emit all active fires
            for pos_key, mf in list(self._molotov_fires.items()):
                elapsed = round(now - mf["m_start"], 1)
                # Actual CS2 molotov burn time: 7 seconds (inferno_flame_lifetime)
                burn_time = 7.0
                if elapsed < burn_time + 0.2:
                    remaining = max(0.0, round(burn_time - elapsed, 1))
                    if remaining > 0:
                        active_grenades.append({
                            "m_type": "molotov",
                            "m_position": mf["m_position"],
                            "m_elapsed": elapsed,
                            "m_remaining": remaining,
                            "m_thrower": mf.get("m_thrower", ""),
                            "m_fire_positions": mf.get("m_fire_positions", [])
                        })

            # Cleanup stale state
            valid_keys = _seen_smoke_keys
            self._smoke_timers = {k: v for k, v in self._smoke_timers.items() if k in valid_keys}
            self._grenade_trails = {k: v for k, v in self._grenade_trails.items() if k in _seen_trail_ptrs}
            # Only keep fires that are within burn_time; inferno-entity fires are cleaned above
            self._molotov_fires = {k: v for k, v in self._molotov_fires.items() if (now - v["m_start"]) < 7.5}

            # 3a. Compute m_is_smoked for all players based on active smoke cloud locations
            smoke_cloud_positions = [
                g["m_position"] for g in active_grenades 
                if g.get("m_type") == "smoke" and "m_position" in g
            ]
            for p in players:
                if p.get("m_is_dead"):
                    p["m_is_smoked"] = False
                    continue
                p_pos = p.get("m_position")
                if not p_pos:
                    p["m_is_smoked"] = False
                    continue
                in_smoke = False
                for sp in smoke_cloud_positions:
                    dx = p_pos.get("x", 0.0) - sp.get("x", 0.0)
                    dy = p_pos.get("y", 0.0) - sp.get("y", 0.0)
                    if (dx * dx + dy * dy) <= (300.0 * 300.0):
                        in_smoke = True
                        break
                p["m_is_smoked"] = in_smoke

            # 3b. Scan for dropped/thrown C4 (weapon entity on ground, not held by any player)
            dropped_c4_pos = None

            for c in range(24):
                chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c)
                if not chunk: continue
                chunk_bytes = self.read_bytes(chunk, 512 * self._es_stride)
                if not chunk_bytes: continue
                for i in range(512):
                    offset = self._es_stride * i
                    ent_ptr = struct.unpack('<Q', chunk_bytes[offset : offset+8])[0]
                    if not ent_ptr or ent_ptr < 0x10000 or ent_ptr > 0x7fffffffffff: continue
                    identity_ptr = self.read_uint64(ent_ptr + 0x10)
                    if not identity_ptr or identity_ptr <= 0x10000: continue
                    designer_name_ptr = self.read_uint64(identity_ptr + 0x20)
                    if not designer_name_ptr or designer_name_ptr <= 0x10000: continue
                    dname = self.read_string(designer_name_ptr, 64)

                    if dname and ("weapon_c4" in dname.lower() or dname == "weapon_c4"):
                        owner_h = self.read_uint32(ent_ptr + 1312) or self.read_uint32(ent_ptr + 4720)
                        if not owner_h or owner_h == 0xFFFFFFFF or owner_h not in active_pawn_handles:
                            sc = self.read_uint64(ent_ptr + off_pawn_scene)
                            if sc and sc > 0x10000:
                                pos = self.read_vec3(sc + off_scene_origin)
                                if pos and (abs(pos["x"]) > 1.0 or abs(pos["y"]) > 1.0):
                                    if (MAP_BOUNDS["min_x"] <= pos["x"] <= MAP_BOUNDS["max_x"] and
                                        MAP_BOUNDS["min_y"] <= pos["y"] <= MAP_BOUNDS["max_y"]):
                                        dropped_c4_pos = pos
                                        break
                if dropped_c4_pos: break

            # 3. Game rules pointer & Planted bomb status with timer & defuse info
            rules_ptr = 0
            # Primary: Scan entity list for active cs_gamerules entity
            for c in range(24):
                chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c)
                if not chunk: continue
                chunk_bytes = self.read_bytes(chunk, 512 * self._es_stride)
                if not chunk_bytes: continue
                for i in range(512):
                    ent_ptr = struct.unpack('<Q', chunk_bytes[self._es_stride * i : self._es_stride * i + 8])[0]
                    if not ent_ptr or ent_ptr < 0x10000 or ent_ptr > 0x7fffffffffff: continue
                    identity_ptr = self.read_uint64(ent_ptr + 0x10)
                    if not identity_ptr or identity_ptr <= 0x10000: continue
                    designer_name_ptr = self.read_uint64(identity_ptr + 0x20)
                    if not designer_name_ptr or designer_name_ptr <= 0x10000: continue
                    dname = self.read_string(designer_name_ptr, 32)
                    if dname and ("cs_gamerules" in dname.lower() or dname == "cs_gamerules"):
                        p_rules = self.read_uint64(ent_ptr + 1536)
                        rules_ptr = p_rules if (p_rules and p_rules > 0x10000) else ent_ptr
                        break
                if rules_ptr: break

            # Secondary fallback: dwGameRules pointer in client.dll
            if not rules_ptr:
                dw_game_rules_ptr = self.read_uint64(self.client_base + _off(offsets, "client.dll", "dwGameRules"))
                if dw_game_rules_ptr and dw_game_rules_ptr > 0x10000 and dw_game_rules_ptr < 0x7fffffffffff:
                    rules_ptr = dw_game_rules_ptr
                    off_proxy_rules = _off(offsets, "client.dll_client", "C_CSGameRulesProxy", "m_pGameRules")
                    proxy_rules = self.read_uint64(rules_ptr + off_proxy_rules)
                    if proxy_rules and proxy_rules > 0x10000 and proxy_rules < 0x7fffffffffff:
                        rules_ptr = proxy_rules

            curtime = self._get_curtime(offsets)

            dw_c4_ptr = self.read_uint64(self.client_base + _off(offsets, "client.dll", "dwPlantedC4"))
            planted_c4 = 0
            if dw_c4_ptr and dw_c4_ptr > 0x10000 and dw_c4_ptr < 0x7fffffffffff:
                deref = self.read_uint64(dw_c4_ptr)
                if deref and deref > 0x10000 and deref < 0x7fffffffffff and self._is_planted_c4_entity(deref):
                    planted_c4 = deref
                elif self._is_planted_c4_entity(dw_c4_ptr):
                    planted_c4 = dw_c4_ptr
                elif deref and deref > 0x10000 and deref < 0x7fffffffffff:
                    planted_c4 = deref
                elif dw_c4_ptr and dw_c4_ptr > 0x10000:
                    planted_c4 = dw_c4_ptr

            # Fallback scan for C_PlantedC4 entity in entity list if dwPlantedC4 pointer is unpopulated
            if not planted_c4:
                for c in range(24):
                    chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c)
                    if not chunk: continue
                    chunk_bytes = self.read_bytes(chunk, 512 * self._es_stride)
                    if not chunk_bytes: continue
                    for i in range(512):
                        ent_ptr = struct.unpack('<Q', chunk_bytes[self._es_stride * i : self._es_stride * i + 8])[0]
                        if not ent_ptr or ent_ptr < 0x10000 or ent_ptr > 0x7fffffffffff: continue
                        if self._is_planted_c4_entity(ent_ptr) or self._is_entity_type(ent_ptr, "planted"):
                            planted_c4 = ent_ptr
                            break
                    if planted_c4: break

            c4_data = {"m_planted": False, "m_position": {"x": 0.0, "y": 0.0, "z": 0.0},
                       "m_timer": 0.0, "m_defusing": False, "m_defuse_timer": 0.0,
                       "m_bomb_site": "A", "m_can_be_defused": True}

            if planted_c4:
                off_c4_c4blow = _off(offsets, "client.dll_client", "C_PlantedC4", "m_flC4Blow")
                off_c4_timer = _off(offsets, "client.dll_client", "C_PlantedC4", "m_flTimerLength")
                off_c4_defcount = _off(offsets, "client.dll_client", "C_PlantedC4", "m_flDefuseCountDown")
                off_c4_site = _off(offsets, "client.dll_client", "C_PlantedC4", "m_nBombSite")
                off_c4_defusing = _off(offsets, "client.dll_client", "C_PlantedC4", "m_bBeingDefused")
                off_c4_defused = _off(offsets, "client.dll_client", "C_PlantedC4", "m_bBombDefused")
                off_c4_ticking = _off(offsets, "client.dll_client", "C_PlantedC4", "m_bBombTicking")
                off_c4_exploded = _off(offsets, "client.dll_client", "C_PlantedC4", "m_bHasExploded")

                b_scene = self.read_uint64(planted_c4 + off_pawn_scene)
                b_pos = {"x": 0.0, "y": 0.0, "z": 0.0}

                if b_scene and b_scene > 0x10000:
                    for scene_off in (off_scene_origin, 128, 200, 228, 0x80, 0xC8, 0xE4):
                        v = self.read_vec3(b_scene + scene_off)
                        if abs(v.get("x", 0.0)) > 1.0 or abs(v.get("y", 0.0)) > 1.0:
                            if -25000 <= v["x"] <= 25000 and -25000 <= v["y"] <= 25000:
                                b_pos = v
                                break
                    if abs(b_pos.get("x", 0.0)) < 1.0 and abs(b_pos.get("y", 0.0)) < 1.0:
                        for mat_off in (16, 0x10):
                            tx = self.read_float(b_scene + mat_off + 12)
                            ty = self.read_float(b_scene + mat_off + 28)
                            tz = self.read_float(b_scene + mat_off + 44)
                            if abs(tx) > 1.0 or abs(ty) > 1.0:
                                if -25000 <= tx <= 25000 and -25000 <= ty <= 25000:
                                    b_pos = {"x": tx, "y": ty, "z": tz}
                                    break

                if (abs(b_pos.get("x", 0.0)) < 1.0 and abs(b_pos.get("y", 0.0)) < 1.0) and planted_c4 > 0x10000:
                    off_c4_spec = _off(offsets, "client.dll_client", "C_PlantedC4", "m_vecC4ExplodeSpectatePos")
                    for c4_off in (off_c4_spec, 0x127C, 0x1224, 0x12CC, 0x129C, 1264, 1280, 1296, 1312, 4732, 4644, 4812, 4764):
                        v = self.read_vec3(planted_c4 + c4_off)
                        if abs(v.get("x", 0.0)) > 1.0 or abs(v.get("y", 0.0)) > 1.0:
                            if -25000 <= v["x"] <= 25000 and -25000 <= v["y"] <= 25000:
                                b_pos = v
                                break

                # Fallback: if b_pos is still 0,0, check if a player is actively defusing, or use the verified last plant position
                if (abs(b_pos.get("x", 0.0)) < 1.0 and abs(b_pos.get("y", 0.0)) < 1.0):
                    defuser = next((p for p in players if p.get("m_is_defusing") and not p.get("m_is_dead") and p.get("m_position")), None)
                    if defuser and (abs(defuser["m_position"].get("x", 0.0)) > 1.0 or abs(defuser["m_position"].get("y", 0.0)) > 1.0):
                        b_pos = dict(defuser["m_position"])
                    elif self._last_plant_pos and (abs(self._last_plant_pos.get("x", 0.0)) > 1.0 or abs(self._last_plant_pos.get("y", 0.0)) > 1.0):
                        b_pos = dict(self._last_plant_pos)

                c4_blow = self.read_float(planted_c4 + off_c4_c4blow)
                timer_length = self.read_float(planted_c4 + off_c4_timer) or 40.0
                defuse_countdown = self.read_float(planted_c4 + off_c4_defcount)
                bomb_site_id = self.read_int32(planted_c4 + off_c4_site)
                being_defused = self.read_bytes(planted_c4 + off_c4_defusing, 1)
                bomb_defused = self.read_bytes(planted_c4 + off_c4_defused, 1)
                bomb_ticking = self.read_bytes(planted_c4 + off_c4_ticking, 1)
                bomb_exploded = self.read_bytes(planted_c4 + off_c4_exploded, 1)

                is_defusing = being_defused and being_defused[0] == 1 if being_defused else False
                is_defused = bomb_defused and bomb_defused[0] == 1 if bomb_defused else False
                is_ticking = bomb_ticking and bomb_ticking[0] == 1 if bomb_ticking else True
                is_exploded = bomb_exploded and bomb_exploded[0] == 1 if bomb_exploded else False

                # Fallback: if m_bBeingDefused returned 0 but any live player has m_is_defusing,
                # trust the pawn flag — the C4 entity offset may be stale after a CS2 update.
                if not is_defusing:
                    is_defusing = any(p.get("m_is_defusing") for p in players)

                remaining = 0.0
                if c4_blow > 0.0:
                    rem_mem = max(0.0, c4_blow - curtime) if curtime > 0.0 else 0.0
                    if not self._bomb_was_planted:
                        self._bomb_plant_time = time.time()
                        self._bomb_was_planted = True
                    elapsed_local = time.time() - self._bomb_plant_time
                    rem_local = max(0.0, timer_length - elapsed_local)

                    # Calibrate the curtime offset against the wall-clock estimate
                    # (the planted bomb ticks in real time), then re-read curtime.
                    if elapsed_local > 0.5:
                        self._detect_curtime_offset(offsets, c4_blow, timer_length, rem_local)
                        if self._curtime_off:
                            curtime = self._get_curtime(offsets)
                            rem_mem = max(0.0, c4_blow - curtime) if curtime > 0.0 else 0.0

                    if 0.0 < rem_mem <= timer_length + 5.0:
                        remaining = rem_mem
                    else:
                        remaining = rem_local
                elif is_ticking and not is_defused and not is_exploded:
                    if not self._bomb_was_planted:
                        self._bomb_plant_time = time.time()
                        self._bomb_was_planted = True
                    elapsed_local = time.time() - self._bomb_plant_time
                    remaining = max(0.0, timer_length - elapsed_local)
                # Check rules_ptr fallback if memory offsets return 0 ticking
                rules_say_planted = False
                off_b_planted = _off(offsets, "client.dll_client", "C_CSGameRules", "m_bBombPlanted")
                if rules_ptr:
                    b_planted_byte = self.read_bytes(rules_ptr + off_b_planted, 1)
                    rules_say_planted = b_planted_byte and b_planted_byte[0] == 1 if b_planted_byte else False

                # Mark bomb as planted if ticking/remaining/rules/valid entity and not defused and not exploded
                is_planted_active = (remaining > 0.01 or is_ticking or rules_say_planted) and not is_defused and not is_exploded

                # Bomb gone (defused/exploded or not planted): reset timer state so
                # the next plant captures a fresh local plant time.
                if not is_planted_active:
                    self._bomb_was_planted = False
                    self._bomb_plant_time = 0.0
                    self._last_plant_pos = None
                    self._last_bomb_carrier_pos = None

                if is_planted_active and remaining <= 0.01:
                    if not self._bomb_was_planted:
                        self._bomb_plant_time = time.time()
                        self._bomb_was_planted = True
                    elapsed_local = time.time() - self._bomb_plant_time
                    remaining = max(0.0, timer_length - elapsed_local)

                defuse_remaining = 0.0
                off_c4_deflen = _off(offsets, "client.dll_client", "C_PlantedC4", "m_flDefuseLength")
                defuse_length = self.read_float(planted_c4 + off_c4_deflen) or 5.0
                defuser_has_kit = (0.0 < defuse_length <= 5.5)
                defuse_duration = defuse_length if 3.0 < defuse_length <= 10.5 else (5.0 if defuser_has_kit else 10.0)
                # m_flDefuseCountDown is an absolute game-time stamp for when the
                # defuse completes; it is only meaningful against a trustworthy
                # curtime. Validate the memory-derived remaining against the known
                # defuse length, otherwise fall back to wall-clock tracking from
                # the first frame we saw the defuser start.
                if is_defusing and not is_defused:
                    def_rem_mem = max(0.0, defuse_countdown - curtime) if (defuse_countdown > 0.0 and curtime > 0.0) else 0.0
                    if 0.0 < def_rem_mem <= defuse_length + 1.0:
                        defuse_remaining = def_rem_mem
                        self._defuse_was_active = True
                    else:
                        if not self._defuse_was_active:
                            self._defuse_start_time = time.time()
                            self._defuse_was_active = True
                        def_elapsed = time.time() - self._defuse_start_time
                        defuse_remaining = max(0.0, defuse_duration - def_elapsed)
                else:
                    self._defuse_was_active = False

                if is_defusing:
                    if defuse_remaining > 0.0:
                        can_defuse_in_time = defuse_remaining <= remaining
                    else:
                        can_defuse_in_time = defuse_duration <= remaining
                else:
                    can_defuse_in_time = True

                site, b_pos = self._resolve_site_and_pos(b_pos, map_name, bomb_site_id, players)

                plant_time_elapsed = round(max(0.0, timer_length - remaining), 1)
                c4_data = {"m_planted": is_planted_active, "m_position": b_pos,
                           "m_timer": round(remaining, 2), "m_defusing": is_defusing and not is_defused,
                           "m_defuse_timer": round(defuse_remaining, 2) if is_defusing else 0.0,
                           "m_defuser_has_kit": defuser_has_kit,
                           "m_can_defuse_in_time": can_defuse_in_time,
                           "m_bomb_site": site, "m_can_be_defused": True,
                           "m_plant_time_since": plant_time_elapsed}
            elif rules_ptr:
                off_b_planted = _off(offsets, "client.dll_client", "C_CSGameRules", "m_bBombPlanted")
                b_planted_byte = self.read_bytes(rules_ptr + off_b_planted, 1)
                if b_planted_byte and b_planted_byte[0] == 1:
                    if not self._bomb_was_planted:
                        self._bomb_plant_time = time.time()
                        self._bomb_was_planted = True
                    elapsed_local = time.time() - self._bomb_plant_time
                    remaining = max(0.0, 40.0 - elapsed_local)
                    if remaining > 0.01:
                        # No C4 entity available: let the resolver infer the site
                        # from player positions instead of forcing site A.
                        site, b_pos = self._resolve_site_and_pos(None, map_name, -1, players)
                        c4_data = {
                            "m_planted": True,
                            "m_position": b_pos,
                            "m_timer": round(remaining, 1),
                            "m_defusing": False,
                            "m_defuse_timer": 0.0,
                            "m_bomb_site": site,
                            "m_can_be_defused": True,
                            "m_plant_time_since": round(40.0 - remaining, 1)
                        }
                else:
                    self._bomb_was_planted = False
                    self._bomb_plant_time = 0.0

            # Ensure timer state is cleared whenever no live planted bomb exists
            if not c4_data.get("m_planted", False):
                self._bomb_was_planted = False
                self._bomb_plant_time = 0.0
                self._last_plant_pos = None
                self._last_bomb_carrier_pos = None

            # 4. Scan team scores (CT and T rounds won)
            ct_score = 0
            t_score = 0
            spectated_name = ""
            round_history = []  # per-round winner: "CT", "T", "BOMB", "DEF"
            rounds_played = 0

            # Step 4a: Scan cs_team_manager / c_csteam entities for live official team scores
            found_ct_score = None
            found_t_score = None
            try:
                for c in range(24):
                    chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c)
                    if not chunk: continue
                    chunk_bytes = self.read_bytes(chunk, 512 * self._es_stride)
                    if not chunk_bytes: continue
                    for i in range(512):
                        ent_ptr = struct.unpack('<Q', chunk_bytes[self._es_stride * i : self._es_stride * i + 8])[0]
                        if not ent_ptr or ent_ptr < 0x10000 or ent_ptr > 0x7fffffffffff: continue
                        identity_ptr = self.read_uint64(ent_ptr + 0x10)
                        if not identity_ptr or identity_ptr <= 0x10000: continue
                        designer_name_ptr = self.read_uint64(identity_ptr + 0x20)
                        if not designer_name_ptr or designer_name_ptr <= 0x10000: continue
                        dname = self.read_string(designer_name_ptr, 32)
                        if dname and ("team_manager" in dname.lower() or dname == "cs_team_manager" or dname == "c_csteam"):
                            team_num = self.read_int32(ent_ptr + 1544) or self.read_int32(ent_ptr + 1548)
                            sc_fh = self.read_int32(ent_ptr + 2240)
                            sc_sh = self.read_int32(ent_ptr + 2244)
                            sc_ot = self.read_int32(ent_ptr + 2248)
                            i_score = self.read_int32(ent_ptr + 1584)
                            total_sc = max(sc_fh + sc_sh + sc_ot, i_score)
                            if 0 <= total_sc <= 30:
                                if team_num == 3: # CT
                                    found_ct_score = total_sc
                                elif team_num == 2: # T
                                    found_t_score = total_sc
                    if found_ct_score is not None and found_t_score is not None:
                        break
            except Exception:
                pass

            # Step 4b: Parse round results history & game rules scores
            try:
                if rules_ptr:
                    off_rr = _off(offsets, "client.dll_client", "C_CSGameRules", "m_iMatchStats_RoundResults")
                    rr_bytes = self.read_bytes(rules_ptr + off_rr, 30 * 4)
                    rounds_played = self.read_int32(rules_ptr + 136) # m_totalRoundsPlayed
                    if rr_bytes:
                        rr = [struct.unpack('<i', rr_bytes[i*4 : (i+1)*4])[0] for i in range(30)]
                        team_a_wins = 0 # Team starting on CT side (1st half)
                        team_b_wins = 0 # Team starting on T side (1st half)

                        # CS2 CSRoundEndReason:
                        # CT Wins: 2 (VIPEscaped), 5 (CTStoppedEscape), 6 (TerroristsStopped), 7 (BombDefused), 8 (CTWin), 11 (HostagesRescued), 12 (TargetSaved), 14 (TerroristsNotEscaped), 17 (TerroristsSurrender)
                        # T Wins:  1 (TargetBombed / Bomb Exploded), 3 (VIPKilled), 4 (TerroristsEscaped), 9 (TerroristWin / CTs Dead), 13 (HostagesNotRescued), 15 (VIPNotEscaped), 18 (CTsSurrender)
                        CT_REASONS = (2, 5, 6, 7, 8, 11, 12, 14, 17)
                        T_REASONS = (1, 3, 4, 9, 13, 15, 18)

                        for r_i, val in enumerate(rr):
                            if val == 0: continue
                            if r_i < 12: # First half: Team A is CT, Team B is T
                                if val in CT_REASONS:
                                    team_a_wins += 1
                                elif val in T_REASONS:
                                    team_b_wins += 1
                            else: # Second half (Rounds 13+): Teams swapped sides! Team B is CT, Team A is T
                                if val in CT_REASONS:
                                    team_b_wins += 1
                                elif val in T_REASONS:
                                    team_a_wins += 1

                        if rounds_played >= 12: # In Second Half, Team B is CT, Team A is T
                            rr_ct_score = team_b_wins
                            rr_t_score = team_a_wins
                        else: # In First Half, Team A is CT, Team B is T
                            rr_ct_score = team_a_wins
                            rr_t_score = team_b_wins

                        round_history = []
                        for r_i, val in enumerate(rr):
                            if val == 0: continue
                            if val == 1:
                                round_history.append("BOMB")
                            elif val == 7:
                                round_history.append("DEF")
                            elif val in CT_REASONS:
                                round_history.append("CT")
                            elif val in T_REASONS:
                                round_history.append("T")

                        if found_ct_score is not None and found_t_score is not None:
                            ct_score = found_ct_score
                            t_score = found_t_score
                        else:
                            ct_score = rr_ct_score
                            t_score = rr_t_score
                    else:
                        if found_ct_score is not None and found_t_score is not None:
                            ct_score = found_ct_score
                            t_score = found_t_score
                elif found_ct_score is not None and found_t_score is not None:
                    ct_score = found_ct_score
                    t_score = found_t_score
            except Exception:
                if found_ct_score is not None and found_t_score is not None:
                    ct_score = found_ct_score
                    t_score = found_t_score

            # 5. Spectator target detection for local player
            try:
                # Find if local controller is alive
                is_local_alive = False
                local_name = ""
                for ctrl_data in controllers:
                    if ctrl_data.get("is_local"):
                        local_name = ctrl_data.get("name", "")
                        if ctrl_data.get("is_alive_ctrl") and ctrl_data.get("health_ctrl", 0) > 0:
                            is_local_alive = True
                        break

                # Only inspect spectator target if local player is dead
                if dw_local_ctrl and not is_local_alive:
                    # Schema-driven: the old hardcoded 2328 died with an update
                    # and spectating silently stopped resolving.
                    off_obs_pawn = _off(offsets, "client.dll_client", "CCSPlayerController", "m_hObserverPawn")
                    pawn_handles = [
                        self.read_uint32(dw_local_ctrl + off_obs_pawn), # m_hObserverPawn
                        self.read_uint32(dw_local_ctrl + off_h_pawn)
                    ]
                    for h_pawn in pawn_handles:
                        if not h_pawn or h_pawn == 0xFFFFFFFF: continue
                        p_idx = h_pawn & 0x7FFF
                        c_idx = p_idx >> 9
                        s_idx = p_idx & 0x1FF
                        chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c_idx)
                        local_pawn_ptr = self.read_uint64(chunk + self._es_stride * s_idx) if chunk else 0
                        if local_pawn_ptr and local_pawn_ptr > 0x10000:
                            # 1. Primary CS2 SDK: C_BasePlayerPawn -> m_pObserverServices -> m_hObserverTarget
                            off_obs_services = _off(offsets, "client.dll_client", "C_BasePlayerPawn", "m_pObserverServices")
                            off_obs_target = offsets.get("client.dll_client", "CPlayer_ObserverServices", "m_hObserverTarget") or 76
                            p_obs_services = self.read_uint64(local_pawn_ptr + off_obs_services)
                            if p_obs_services and p_obs_services > 0x10000:
                                h_obs_target = self.read_uint32(p_obs_services + off_obs_target) # m_hObserverTarget
                                if h_obs_target and h_obs_target != 0xFFFFFFFF:
                                    t_name = self._resolve_handle_to_name(h_obs_target, entity_list_arr, off_ctrl_name1, off_ctrl_name2, off_ctrl_team)
                                    if t_name and t_name != local_name:
                                        spectated_name = t_name
                                        break
                                    t_pawn_idx = h_obs_target & 0x7FFF
                                    for ctrl_data in controllers:
                                        if (ctrl_data["h_pawn"] & 0x7FFF) == t_pawn_idx and ctrl_data["name"] != local_name:
                                            spectated_name = ctrl_data["name"]
                                            break
                                    if spectated_name: break

                            # 2. Secondary scan: Fallback handle scan on spectator pawn
                            if not spectated_name:
                                p_data = self.read_bytes(local_pawn_ptr, 0x1500)
                                if p_data:
                                    for off in (0xE94, 0xEC4, 0xEEC, 0x4C, 0x474, 0x47C, 0x418, 0x420, 0x76):
                                        if off + 4 <= len(p_data):
                                            cand_h = struct.unpack('<I', p_data[off:off+4])[0]
                                            if cand_h and cand_h != 0xFFFFFFFF and (cand_h & 0x7FFF) < 512:
                                                t_name = self._resolve_handle_to_name(cand_h, entity_list_arr, off_ctrl_name1, off_ctrl_name2, off_ctrl_team)
                                                if t_name and t_name != local_name:
                                                    spectated_name = t_name
                                                    break
                                                t_pawn_idx = cand_h & 0x7FFF
                                                for ctrl_data in controllers:
                                                    if (ctrl_data["h_pawn"] & 0x7FFF) == t_pawn_idx and ctrl_data["name"] != local_name:
                                                        spectated_name = ctrl_data["name"]
                                                        break
                                                if spectated_name: break
                        if spectated_name: break
            except Exception:
                pass

            round_timer_sec = 0.0
            is_freeze_period = False
            is_warmup = False
            overtime = 0
            if rules_ptr:
                warmup_b = self.read_bytes(rules_ptr + 65, 1)  # m_bWarmupPeriod
                is_warmup = bool(warmup_b and warmup_b[0] == 1)
                ot_raw = self.read_int32(rules_ptr + 144)      # m_nOvertimePlaying
                overtime = max(0, ot_raw)
                round_start = self.read_float(rules_ptr + 112) # m_fRoundStartTime
                round_time = self.read_int32(rules_ptr + 104) # m_iRoundTime (typically 115s)
                freeze_time = self.read_int32(rules_ptr + 100) # m_iFreezeTime (typically 15s)
                is_freeze_b = self.read_bytes(rules_ptr + 64, 1) # m_bFreezePeriod
                is_freeze_period = is_freeze_b and is_freeze_b[0] == 1 if is_freeze_b else False

                if is_warmup:
                    round_timer_sec = 0.0
                elif curtime > 0.0 and round_start > 0.0:
                    elapsed = curtime - round_start
                    if is_freeze_period:
                        round_timer_sec = max(0.0, float(freeze_time) - elapsed)
                    else:
                        round_timer_sec = max(0.0, float(round_time) - elapsed)

            # 6. Detect disconnected players — keep them visible with stale data for ~1.5s
            current_ctrls = {p.get("ctrl_ptr") or p.get("m_name") for p in players if not p.get("m_is_disconnected")}
            stale_limit = 45  # ~1.5-1.8 seconds at ~25Hz

            # Add all currently tracked disconnected players to the list
            for ctrl_id, prev in list(self._prev_players.items()):
                if ctrl_id in self._disconnect_counters and self._disconnect_counters[ctrl_id] > 0:
                    disc = dict(prev)
                    disc["m_is_disconnected"] = True
                    disc["m_health"] = 0
                    disc["m_is_dead"] = True
                    players.append(disc)

            # Decrement all counters, remove expired
            expired = [c for c, count in self._disconnect_counters.items() if count <= 0]
            for c in expired:
                self._disconnect_counters.pop(c, None)
                self._prev_players.pop(c, None)
            for c in self._disconnect_counters:
                self._disconnect_counters[c] -= 1

            # Players that disappeared from scan — mark as disconnected
            for ctrl_id, prev in list(self._prev_players.items()):
                if ctrl_id not in current_ctrls and ctrl_id not in self._disconnect_counters:
                    self._disconnect_counters[ctrl_id] = stale_limit

            # Update prev_players with current live data (skip disconnected stubs)
            for p in players:
                if not p.get("m_is_disconnected"):
                    ctrl_id = p.get("ctrl_ptr") or p.get("m_name")
                    if ctrl_id:
                        self._prev_players[ctrl_id] = dict(p)

            # 7. Death marker tracking — record position when a player transitions to dead
            now = time.time()
            for p in players:
                ctrl_id = p.get("ctrl_ptr") or p.get("m_name")
                alive = not p.get("m_is_dead", False) and p.get("m_health", 0) > 0
                was_alive = self._prev_alive.get(ctrl_id, None)
                if was_alive is True and not alive and not p.get("m_is_disconnected"):
                    px = p.get("m_position", {}).get("x", 0)
                    py = p.get("m_position", {}).get("y", 0)
                    if px != 0.0 or py != 0.0:
                        self._death_markers[ctrl_id] = {"name": p.get("m_name", ""), "x": px, "y": py, "t": now}
                self._prev_alive[ctrl_id] = alive

            # Prune death markers older than 12 seconds
            for ctrl_id in [k for k, v in self._death_markers.items() if now - v["t"] > 12.0]:
                self._death_markers.pop(ctrl_id, None)

            death_markers = [
                {"m_name": v.get("name", ""), "m_position": {"x": v["x"], "y": v["y"]}}
                for v in self._death_markers.values()
            ]

            # 8. Team economy summary
            ct_money = sum(p.get("m_money", 0) for p in players if p.get("m_team") == 3)
            t_money = sum(p.get("m_money", 0) for p in players if p.get("m_team") == 2)
            ct_eq = sum(p.get("m_equipment_value", 0) for p in players if p.get("m_team") == 3)
            t_eq = sum(p.get("m_equipment_value", 0) for p in players if p.get("m_team") == 2)

            def _eco_status(total_money, alive_count):
                if alive_count <= 0:
                    return "N/A"
                avg = total_money / alive_count
                if avg >= 4200: return "FULL BUY"
                if avg >= 2700: return "FORCE"
                if avg >= 1200: return "ECO BUY"
                return "FULL ECO"

            ct_alive = sum(1 for p in players if p.get("m_team") == 3 and not p.get("m_is_dead", False) and p.get("m_health", 0) > 0)
            t_alive = sum(1 for p in players if p.get("m_team") == 2 and not p.get("m_is_dead", False) and p.get("m_health", 0) > 0)

            economy = {
                "ct_total": ct_money, "t_total": t_money,
                "ct_equip": ct_eq, "t_equip": t_eq,
                "ct_avg": round(ct_money / ct_alive, 1) if ct_alive else 0,
                "t_avg": round(t_money / t_alive, 1) if t_alive else 0,
                "ct_status": _eco_status(ct_money, ct_alive),
                "t_status": _eco_status(t_money, t_alive)
            }

            # If we were tracking players and they all vanished while a game is
            # running, the cached entity list layout is likely stale -> re-detect.
            # Throttled so menu/lobby (controllers exist but no playable players)
            # doesn't force an expensive re-scan every frame.
            if players:
                self._es_had_players = True
            elif rules_ptr and self._es_had_players:
                now_force = time.time()
                if now_force - self._es_last_forced > 3.0:
                    self._es_detected_at = 0.0
                    self._es_last_forced = now_force

            # Prune dropper cache so stale weapon ptrs don't leak
            if self._dropped_by:
                self._dropped_by = {k: v for k, v in self._dropped_by.items() if k in _seen_weapon_ptrs}

            # Track observed world-coordinate bounds per map so the frontend can
            # auto-calibrate maps without hardcoded MAP_CONFIGS (community maps).
            try:
                mb = self._world_bounds.get(map_name)
                if not mb:
                    mb = {"min_x": 1e9, "max_x": -1e9, "min_y": 1e9, "max_y": -1e9, "n": 0}
                    self._world_bounds[map_name] = mb
                def _mb_feed(x, y):
                    if x is None or y is None or abs(x) < 1.0 or abs(y) < 1.0:
                        return
                    if -8000.0 <= x <= 8000.0 and -8000.0 <= y <= 8000.0:
                        mb["min_x"] = min(mb["min_x"], x); mb["max_x"] = max(mb["max_x"], x)
                        mb["min_y"] = min(mb["min_y"], y); mb["max_y"] = max(mb["max_y"], y)
                        mb["n"] += 1
                for p in players:
                    if p.get("m_is_dead"): continue
                    pos = p.get("m_position")
                    if pos: _mb_feed(pos.get("x"), pos.get("y"))
                bpos_now = c4_data.get("m_position") if isinstance(c4_data, dict) else None
                if c4_data.get("m_planted") and bpos_now:
                    _mb_feed(bpos_now.get("x"), bpos_now.get("y"))
                now_save = time.time()
                if mb["n"] > 0 and now_save - self._bounds_last_save > 30.0:
                    self._bounds_last_save = now_save
                    self._save_world_bounds()
            except Exception:
                pass

            return {
                "m_local_team": local_team,
                "m_map": map_name,
                "m_map_bounds": dict(self._world_bounds.get(map_name)) if self._world_bounds.get(map_name, {}).get("n", 0) > 0 else None,
                "m_players": players,
                "m_grenades": active_grenades,
                "m_bomb": c4_data,
                "m_dropped_c4": dropped_c4_pos,
                "m_dropped_weapons": dropped_weapons,
                "m_ct_score": ct_score,
                "m_t_score": t_score,
                "m_round_timer": round(round_timer_sec, 1),
                "m_is_freeze": is_freeze_period,
                "m_is_warmup": is_warmup,
                "m_overtime": overtime,
                "m_spectated_name": spectated_name,
                "m_round_history": round_history,
                "m_rules_active": bool(rules_ptr),
                "m_total_rounds": rounds_played,
                "m_death_markers": death_markers,
                "m_economy": economy
            }
        except Exception as e:
            logger.error(f"Memory snapshot error: {e}", exc_info=True)
            return None
