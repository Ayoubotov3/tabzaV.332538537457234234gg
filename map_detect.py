"""Map-name detection for the CS2 radar.

Extracted from memory.py so the layered map-detection heuristics (GlobalVars
scan, auto-locate, entity-list designer names) live in one place. ``MapDetectMixin``
is inherited by ``CS2MemoryReader``; it relies on the host class providing the
memory primitives (``read_uint64`` / ``read_string`` / ``read_bytes``) and the
live state attributes (``client_base``, ``_es_arr``, ``_es_chunk_off``,
``_es_stride``, ``_map_src_gvars``, ``_map_scan_last``, ``_orig_gv_rva``).
"""

import logging
import struct
import time
from typing import Any

from _map_constants import (
    KNOWN_MAPS,
    _MAP_BLOCK_SUBSTR,
    _MAP_TOKEN_RE,
    _OFFICIAL_MAP_PREFIXES,
    _CUSTOM_MAP_PREFIXES,
)
from _offset_defaults import _off

logger = logging.getLogger("CS2Radar.Memory")


class MapDetectMixin:
    # Offsets probed from a GlobalVars base when hunting the active map-name
    # pointer. Quick = the two historical m_pMapName slots; GlobalVars beats any
    # stale leftover string in neighboring slots.
    _MAP_QUICK_PROBES = (0x180, 0x188)
    _MAP_FULL_PROBES = (0x180, 0x188) + tuple(range(0x160, 0x228, 8)) + (-0xA70, -0xA90, -0xAB0)

    @staticmethod
    def _clean_map_string(raw: str) -> str:
        """Normalize a raw map-name candidate: offline bot lobbies and workshop
        maps often report paths like 'maps/de_dust2.vpk' or workshop folders."""
        if not raw:
            return ""
        s = raw.strip().lower().replace("\\", "/")
        if "/" in s:
            s = s.rsplit("/", 1)[-1]
        if "." in s:
            s = s.split(".", 1)[0]
        s = "".join(c for c in s if c.isalnum() or c == "_").strip("_")
        return s

    @classmethod
    def _map_name_rank(cls, s: str) -> int:
        """0 = not a map, 1 = community/custom map, 2 = official-style map,
        3 = known shipped map. Lets us prefer trustworthy candidates."""
        if not s or len(s) < 4 or len(s) > 48:
            return 0
        if not s[0].isalpha():
            return 0
        if any(b in s for b in _MAP_BLOCK_SUBSTR):
            return 0
        if s in KNOWN_MAPS:
            return 3
        # A known map name with a SHORT dirty tail (a fragmented memory read,
        # e.g. 'de_miragex' where the trailing bytes are slice garbage) is
        # still that map. A LONG welded tail ('de_mirage5x5147frxplay') is junk.
        for known in KNOWN_MAPS:
            if s.startswith(known) and s != known:
                if len(s) - len(known) > 2:
                    return 0
                return 3
        # Official-prefixed names must also look like a clean map token.
        # This is what stops 'cs_um_rumble'-style UI strings (which start
        # with 'cs_') from ever scoring as official maps.
        if s.startswith(_OFFICIAL_MAP_PREFIXES):
            if not _MAP_TOKEN_RE.match(s):
                return 0
            return 2
        if s.startswith(_CUSTOM_MAP_PREFIXES):
            return 1
        return 0

    @classmethod
    def _is_map_string(cls, s: str) -> bool:
        return cls._map_name_rank(cls._clean_map_string(s)) > 0

    @classmethod
    def _canonical_map(cls, s: str) -> str:
        """Map a possibly-dirty candidate back to its canonical map name.
        'de_miragex' / 'de_mirage_' -> 'de_mirage' so the frontend hits the
        real MAP_CONFIGS key instead of falling back to de_dust2. Unknown but
        valid names (custom maps) are returned unchanged."""
        if not s:
            return s
        if s in KNOWN_MAPS:
            return s
        for known in KNOWN_MAPS:
            if s.startswith(known) and len(s) - len(known) <= 2:
                return known
        return s

    def _best_map_candidate(self, candidates) -> str:
        best = ""
        best_rank = 0
        for s in candidates or []:
            r = self._map_name_rank(s)
            if r > best_rank:
                best, best_rank = s, r
                if r >= 3:
                    break
        return self._canonical_map(best)

    def _map_from_gvars(self, gvars: int, probes) -> str:
        """Return a map-name string reachable from a candidate GlobalVars base."""
        try:
            cands = []
            for off in probes:
                ptr = self.read_uint64(gvars + off)
                if ptr and 0x10000 < ptr < 0x7FFFFFFFFFFF:
                    s = self._clean_map_string(self.read_string(ptr, 64))
                    if s:
                        cands.append(s)
            return self._best_map_candidate(cands)
        except Exception:
            pass
        return ""

    def _autolocate_map_source(self, offsets: Any) -> int:
        """Scan client.dll static data for the real GlobalVars pointer when the
        baked dwGlobalVars offset went stale after a game update. Returns the
        absolute address of a GlobalVars-like struct whose map-name slot holds
        'de_*'/'cs_*', or 0. Throttled to once per 15s while failing."""
        now = time.time()
        if now - self._map_scan_last < 15.0:
            return 0
        self._map_scan_last = now
        base = self.client_base
        if not base:
            return 0
        # No live entity system (menu / lobby / loading screen) means any
        # map-like string found now is a leftover (e.g. lobby UI), never a
        # live match — refuse to latch or patch offsets from it. The
        # signature-detected layout counts too, so stale offsets can still
        # self-heal once a real match is running.
        live_match = bool(self._es_arr)
        if not live_match:
            try:
                el_rva = offsets.get("client.dll", "dwEntityList") or offsets.get("client.dll", "dwGameEntitySystem")
            except Exception:
                el_rva = 0
            if el_rva:
                try:
                    el_ptr = self.read_uint64(base + el_rva)
                except Exception:
                    el_ptr = 0
                live_match = bool(el_ptr and el_ptr > 0x10000)
        if not live_match:
            return 0
        try:
            old_rva = int(_off(offsets, "client.dll", "dwGlobalVars"))
        except Exception:
            old_rva = 34168136
        windows = [
            (max(0, old_rva - 0x100000), old_rva + 0x100000),
            (max(0, old_rva - 0x400000), old_rva + 0x400000),
        ]
        logger.info(f"Map detection: baked dwGlobalVars looks stale (RVA 0x{old_rva:X}), auto-locating...")
        seen = set()
        for lo, hi in windows:
            lo &= ~0x7
            # Pass 1: cheap probe of the two historical m_pMapName slots.
            # Only accept strong (official/known) names here: blindly latching
            # onto a weak match once poisoned the live offset with garbage.
            for rva in range(lo, hi, 8):
                g = self.read_uint64(base + rva)
                if not g or g < 0x10000 or g > 0x7FFFFFFFFFFF or g in seen:
                    continue
                seen.add(g)
                s = self._map_from_gvars(g, self._MAP_QUICK_PROBES)
                if s and self._map_name_rank(s) >= 2:
                    logger.info(f"Map detection: located GlobalVars at RVA 0x{rva:X} ({s})")
                    return g
        return 0

    def get_map_name(self, offsets: Any) -> str:
        known_maps = KNOWN_MAPS
        try:
            # 0) Fast path: previously auto-located GlobalVars source.
            # Only trust it while it keeps yielding a strong name; otherwise
            # drop the latch so a stale/wrong address can't stick forever.
            if self._map_src_gvars:
                s = self._map_from_gvars(self._map_src_gvars, self._MAP_FULL_PROBES)
                if s and self._map_name_rank(s) >= 2:
                    # Cross-check against the known GlobalVars slots so a map
                    # change can't leave us stuck on the previous map's name.
                    try:
                        gv_rva = self._orig_gv_rva or offsets.get("client.dll", "dwGlobalVars")
                        gv = self.read_uint64(self.client_base + gv_rva) if gv_rva else 0
                        fresh_cands = []
                        if gv and gv > 0x10000:
                            for _probe in self._MAP_QUICK_PROBES:
                                _p = self.read_uint64(gv + _probe)
                                if _p and 0x10000 < _p < 0x7FFFFFFFFFFF:
                                    _cs = self._clean_map_string(self.read_string(_p, 48))
                                    if _cs:
                                        fresh_cands.append(_cs)
                        fresh = self._best_map_candidate(fresh_cands)
                    except Exception:
                        fresh = ""
                    if fresh and self._map_name_rank(fresh) >= 2 and fresh != s:
                        self._map_src_gvars = 0  # map changed; re-resolve below
                    else:
                        return s
                else:
                    self._map_src_gvars = 0  # stale (map change / new match); re-resolve

            dw_global_vars = self.read_uint64(self.client_base + _off(offsets, "client.dll", "dwGlobalVars"))
            ptr_strings = []
            direct_strings = []

            if dw_global_vars and dw_global_vars > 0x10000:
                # Scan relative offsets from dwGlobalVars (-0x2000 to +0x2000) for active map pointer
                for off in self._MAP_FULL_PROBES:
                    ptr = self.read_uint64(dw_global_vars + off)
                    if ptr and ptr > 0x10000 and ptr < 0x7fffffffffff:
                        s = self._clean_map_string(self.read_string(ptr, 64))
                        if s and len(s) > 2:
                            ptr_strings.append(s)
                    # Inline reads of raw struct memory are far less trustworthy;
                    # keep them as a separate, lower-priority pool.
                    s_direct = self._clean_map_string(self.read_string(dw_global_vars + off, 64))
                    if s_direct and len(s_direct) > 2:
                        direct_strings.append(s_direct)

                # Extended scan range if not found yet
                if not self._best_map_candidate(ptr_strings):
                    for off in range(-0x2000, 0x2000, 16):
                        ptr = self.read_uint64(dw_global_vars + off)
                        if ptr and ptr > 0x10000 and ptr < 0x7fffffffffff:
                            s = self._clean_map_string(self.read_string(ptr, 64))
                            if self._map_name_rank(s) >= 1:
                                return self._canonical_map(s)

            best = self._best_map_candidate(ptr_strings)
            if best:
                return best
            # Inline struct reads: only trust official-looking names.
            for s in direct_strings:
                if self._map_name_rank(s) >= 2:
                    return self._canonical_map(s)

            # Tertiary fallback: auto-locate GlobalVars by scanning client.dll data
            # (game updates shift offsets; player detection already self-heals the
            # entity list the same way).
            g = self._autolocate_map_source(offsets)
            if g:
                s = self._map_from_gvars(g, self._MAP_FULL_PROBES)
                if s:
                    # Latch + live-patch only on strong names; weak (custom)
                    # names are returned without poisoning the live offsets.
                    if self._map_name_rank(s) >= 2:
                        self._map_src_gvars = g
                        try:
                            if hasattr(offsets, "offsets"):
                                if not self._orig_gv_rva:
                                    self._orig_gv_rva = offsets.offsets.get("client.dll", {}).get("dwGlobalVars", 0)
                                offsets.offsets.setdefault("client.dll", {})["dwGlobalVars"] = g - self.client_base
                                logger.info(f"Map detection: patched live dwGlobalVars RVA -> 0x{g - self.client_base:X}")
                        except Exception:
                            pass
                    return self._canonical_map(s)

            # Secondary fallback: Scan entity list chunk 0 for map entity designer names
            dw_entity_list = self.client_base + _off(offsets, "client.dll", "dwEntityList")
            entity_list_arr = self._es_arr if self._es_arr else self.read_uint64(dw_entity_list)
            if entity_list_arr:
                for c in range(4):
                    chunk = self.read_uint64(entity_list_arr + self._es_chunk_off + 8 * c)
                    if not chunk: continue
                    chunk_bytes = self.read_bytes(chunk, 128 * self._es_stride)
                    if not chunk_bytes: continue
                    for i in range(128):
                        ent_ptr = struct.unpack('<Q', chunk_bytes[self._es_stride * i : self._es_stride * i + 8])[0]
                        if not ent_ptr or ent_ptr < 0x10000 or ent_ptr > 0x7fffffffffff: continue
                        identity_ptr = self.read_uint64(ent_ptr + 0x10)
                        if not identity_ptr or identity_ptr <= 0x10000: continue
                        designer_name_ptr = self.read_uint64(identity_ptr + 0x20)
                        if not designer_name_ptr or designer_name_ptr <= 0x10000: continue
                        dname = self.read_string(designer_name_ptr, 64).lower()
                        for k in known_maps:
                            if k in dname:
                                return k

            return "de_dust2"
        except Exception:
            return "de_dust2"
