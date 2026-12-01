import json
import logging
import os
import threading
import time
import urllib.request
from typing import Optional

logger = logging.getLogger("CS2Radar.Offsets")

# Verified CS2 offsets from a2x/cs2-dumper, baked in at build time so the
# radar never needs network access at runtime.
_DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "offsets_data.json")
_BACKUP_PATH = _DATA_PATH + ".bak"
_CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "offsets_cache.json")

_REMOTE_OFFSETS_URL = "https://raw.githubusercontent.com/a2x/cs2-dumper/main/output/offsets.json"
_REMOTE_SCHEMA_URL = "https://raw.githubusercontent.com/a2x/cs2-dumper/main/output/client_dll.json"


def _load_json(path: str) -> Optional[dict]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f"Could not load {path} ({e}).")
        return None


def _load_defaults() -> dict:
    # Prefer the auto-updated cache when present (it is always at least as
    # fresh as the baked file); fall back to the build-time snapshot.
    global _DEFAULTS_SOURCE
    for path in (_CACHE_PATH, _DATA_PATH):
        if not os.path.exists(path):
            continue
        data = _load_json(path)
        if data and "client.dll" in data:
            logger.info(f"Loaded offsets from {os.path.basename(path)}")
            _DEFAULTS_SOURCE = os.path.basename(path)
            return data
    _DEFAULTS_SOURCE = "none"
    return {"client.dll": {}, "client.dll_client": {}}


_DEFAULTS_SOURCE = "unknown"
DEFAULT_OFFSETS = _load_defaults()


def fetch_remote_offsets(timeout: float = 5.0) -> Optional[dict]:
    """Download current offsets from cs2-dumper. Returns {'client.dll': {...},
    'client.dll_client': {class: {field: offset}}} or None when offline."""
    out = {"client.dll": {}, "client.dll_client": {}}
    try:
        req = urllib.request.Request(_REMOTE_OFFSETS_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = json.loads(r.read().decode("utf-8"))
        client = raw.get("client.dll")
        if isinstance(client, dict):
            out["client.dll"] = {k: v for k, v in client.items()
                                 if isinstance(v, (int, float))}
    except Exception as e:
        logger.info(f"Remote global-offsets fetch failed ({e}).")
        return None
    try:
        req = urllib.request.Request(_REMOTE_SCHEMA_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = json.loads(r.read().decode("utf-8"))
        classes = (raw.get("client.dll") or {}).get("classes") or {}
        schema = {}
        for cls, body in classes.items():
            fields = body.get("fields") if isinstance(body, dict) else None
            if isinstance(fields, dict) and fields:
                schema[cls] = {f: o for f, o in fields.items() if isinstance(o, int)}
        if schema:
            out["client.dll_client"] = schema
    except Exception as e:
        # Globals alone still beat stale baked values; keep them.
        logger.info(f"Remote schema fetch failed ({e}); using globals only.")
    return out


class CS2Offsets:
    def __init__(self) -> None:
        self.offsets = {"client.dll": dict(DEFAULT_OFFSETS.get("client.dll", {})),
                        "client.dll_client": dict(DEFAULT_OFFSETS.get("client.dll_client", {}))}
        self.source = _DEFAULTS_SOURCE
        self.last_update_ok = None
        self.last_update_msg = "auto-update not run yet"
        self.last_update_at = None

    def get(self, category: str, key: str, subkey: Optional[str] = None) -> int:
        if subkey:
            return self.offsets.get(category, {}).get(key, {}).get(subkey, 0)
        return self.offsets.get(category, {}).get(key, 0)

    # ------------------------------------------------------------------
    def apply_remote(self, remote: dict) -> int:
        """Merge fetched offsets into the live dict. Returns number of values
        that actually changed (for logging)."""
        changed = 0
        gl = remote.get("client.dll") or {}
        for k, v in gl.items():
            if self.offsets["client.dll"].get(k) != v:
                changed += 1
                self.offsets["client.dll"][k] = v
        sc = remote.get("client.dll_client") or {}
        for cls, fields in sc.items():
            # Field-level union: remote wins on conflicts, but baked fields the
            # remote dump didn't include are kept so a partial fetch can never
            # drop offsets we still rely on.
            cur = dict(self.offsets["client.dll_client"].get(cls) or {})
            merged = {**cur, **fields}
            if merged != cur:
                changed += 1
                self.offsets["client.dll_client"][cls] = merged
        return changed

    def save(self) -> None:
        try:
            tmp = _CACHE_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.offsets, f, indent=1)
            os.replace(tmp, _CACHE_PATH)
        except Exception as e:
            logger.warning(f"Could not cache updated offsets: {e}")

    def start_auto_update(self, enabled: bool = True, timeout: float = 5.0) -> None:
        """Background refresh from cs2-dumper so game updates self-heal even
        before the in-memory auto-locate kicks in."""
        if not enabled:
            return

        def worker():
            remote = fetch_remote_offsets(timeout=timeout)
            self.last_update_at = time.strftime("%Y-%m-%d %H:%M:%S")
            if not remote:
                self.last_update_ok = False
                self.last_update_msg = "fetch failed (offline?) — using cached/baked offsets"
                logger.info("Offset auto-update skipped (offline). Using cached/baked offsets.")
                return
            changed = self.apply_remote(remote)
            if changed:
                self.last_update_ok = True
                self.last_update_msg = f"updated {changed} entries from cs2-dumper"
                logger.info(f"Offsets auto-updated from cs2-dumper ({changed} entries changed).")
                self.save()
            else:
                self.last_update_ok = True
                self.last_update_msg = "already up to date with cs2-dumper"
                logger.info("Offsets already up to date with cs2-dumper.")

        threading.Thread(target=worker, daemon=True, name="offsets-autoupdate").start()
