import time
import threading
import json
import os
import logging
import random

from offsets import CS2Offsets
from memory import CS2MemoryReader
from demo import CS2DemoSimulator
from server import start_web_server
import disguise

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger("CS2Radar.Main")

# Global State
offsets_mgr = CS2Offsets()
memory_reader = CS2MemoryReader()
demo_simulator = CS2DemoSimulator()

demo_mode_forced = False
latest_snapshot = {
    "m_connected": True,
    "m_in_match": False,
    "m_status": "Waiting for CS2 Match...",
    "m_local_team": 3,
    "m_map": "de_dust2",
    "m_players": [],
    "m_bomb": {"m_planted": False, "m_position": {"x": 0.0, "y": 0.0, "z": 0.0}},
    "m_dropped_c4": None,
    "m_dropped_weapons": [],
    "m_is_demo": False
}

def load_config() -> dict:
    config_path = os.path.join(os.path.dirname(__file__), "config.json")
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Error reading config.json ({e}). Using defaults.")
    return {"host": "0.0.0.0", "port": 22000, "auto_update_offsets": True}

def toggle_demo_mode() -> bool:
    global demo_mode_forced
    demo_mode_forced = not demo_mode_forced
    logger.info(f"Demo mode toggled: {demo_mode_forced}")
    return demo_mode_forced

def get_current_data() -> dict:
    return latest_snapshot

def radar_loop() -> None:
    global latest_snapshot

    logger.info("Radar scanning thread started.")
    failed_match_frames = 0
    last_validate = 0.0

    while True:
        try:
            if demo_mode_forced:
                latest_snapshot = demo_simulator.step()
                latest_snapshot["m_is_demo"] = True
                latest_snapshot["m_connected"] = True
                latest_snapshot["m_in_match"] = True
                latest_snapshot["m_status"] = "DEMO MODE"
            else:
                now_v = time.time()
                if memory_reader.is_connected and now_v - last_validate > 5.0:
                    last_validate = now_v
                    if not memory_reader.validate_connection(offsets_mgr):
                        logger.info("CS2 connection changed (restart/update?); re-attaching...")
                if not memory_reader.is_connected:
                    attached = memory_reader.attach(offsets_mgr)
                    if not attached:
                        latest_snapshot = {
                            "m_connected": False,
                            "m_in_match": False,
                            "m_status": "CS2.exe not running",
                            "m_local_team": 3,
                            "m_map": "de_dust2",
                            "m_players": [],
                            "m_bomb": {"m_planted": False, "m_position": {"x": 0.0, "y": 0.0, "z": 0.0}},
                            "m_dropped_c4": None,
                            "m_dropped_weapons": [],
                            "m_is_demo": False
                        }
                        time.sleep(1.0)
                        continue

                snapshot = memory_reader.get_radar_snapshot(offsets_mgr)
                if snapshot and isinstance(snapshot, dict):
                    players = snapshot.get("m_players", [])
                    bomb = snapshot.get("m_bomb") or {}
                    in_match = (
                        len(players) > 0
                        or bool(bomb.get("m_planted"))
                    )
                    if in_match:
                        failed_match_frames = 0
                        snapshot["m_connected"] = True
                        snapshot["m_in_match"] = True
                        snapshot["m_status"] = "LIVE MATCH"
                        snapshot["m_is_demo"] = False
                        latest_snapshot = snapshot
                    else:
                        failed_match_frames += 1
                        if failed_match_frames > 5:
                            snapshot["m_connected"] = True
                            snapshot["m_in_match"] = False
                            snapshot["m_status"] = "In Lobby / Main Menu"
                            snapshot["m_is_demo"] = False
                            latest_snapshot = snapshot
                else:
                    failed_match_frames += 1
                    if failed_match_frames > 5:
                        # Sanitize: a menu/lobby leftover that shares a cs_/de_
                        # prefix must not reach the overlay as the map name.
                        _menu_map = memory_reader.get_map_name(offsets_mgr)
                        if memory_reader._map_name_rank(_menu_map) == 0:
                            _menu_map = "de_dust2"
                        latest_snapshot = {
                            "m_connected": True,
                            "m_in_match": False,
                            "m_status": "In Main Menu",
                            "m_local_team": 3,
                            "m_map": _menu_map,
                            "m_players": [],
                            "m_bomb": {"m_planted": False, "m_position": {"x": 0.0, "y": 0.0, "z": 0.0}},
                            "m_dropped_c4": None,
                            "m_dropped_weapons": [],
                            "m_is_demo": False
                        }
        except Exception as e:
            logger.debug(f"Radar loop exception: {e}")

        time.sleep(random.uniform(0.030, 0.050)) # ~20-33 Hz, randomized to break the fixed 60Hz RPM pattern

def main() -> None:
    if os.environ.get("RADAR_HOST_MODE") not in ("steam", "host"):
        disguise.spoof_as_task_manager()

    print("=" * 60)
    print("        CS2 WEB RADAR - PURE REAL MATCH MODE            ")
    print("=" * 60)

    config = load_config()

    # Refresh offsets from cs2-dumper in the background so game updates
    # self-heal without touching offsets_data.json by hand.
    offsets_mgr.start_auto_update(enabled=config.get("auto_update_offsets", True))

    # Start radar scanner in background thread
    scanner_thread = threading.Thread(target=radar_loop, daemon=True)
    scanner_thread.start()

    host = config.get("host", "0.0.0.0")
    port = config.get("port", 22000)

    print(f"\n[+] Web Radar URL: http://localhost:{port}")
    print(f"[+] Network Access: http://<Your-Local-IP>:{port}")
    print("[+] Mode: Pure Real CS2 Memory Scan (Zero fake demo players)")
    print("[+] Safety: 100% Pure Python Standard Library (0 pip installs needed)\n")

    # Start Web Server
    start_web_server(host=host, port=port, data_provider=get_current_data, toggle_demo_callback=toggle_demo_mode,
                     debug_provider=lambda: memory_reader.get_debug_info(offsets_mgr))

if __name__ == "__main__":
    main()
