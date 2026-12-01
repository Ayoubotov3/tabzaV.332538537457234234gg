import math
import random

class CS2DemoSimulator:
    def __init__(self) -> None:
        self.step_counter = 0
        self.map_name = "de_dust2"
        self.players = [
            {"m_idx": 1, "m_name": "s1mple", "m_team": 3, "m_color": 0, "m_health": 100, "m_is_dead": False, "m_is_local": True, "m_position": {"x": 1100.0, "y": 2300.0, "z": 0.0}, "m_eye_angle": 180.0, "m_money": 4200, "m_armor": 100, "m_active_weapon": "AWP", "m_weapons": ["AWP", "USP-S", "Knife", "HE Grenade", "Smoke Grenade", "Defuse Kit"], "m_has_bomb": False, "m_has_defuser": True, "m_is_defusing": False, "m_equipment_value": 4350, "m_kills": 21, "m_deaths": 8, "m_assists": 4, "m_headshot_pct": 57, "m_target_idx": 7},
            {"m_idx": 2, "m_name": "ZywOo", "m_team": 3, "m_color": 1, "m_health": 100, "m_is_dead": False, "m_is_local": False, "m_position": {"x": 1250.0, "y": 1100.0, "z": 0.0}, "m_eye_angle": 135.0, "m_money": 3800, "m_armor": 100, "m_active_weapon": "M4A4", "m_weapons": ["M4A4", "USP-S", "Knife", "HE Grenade", "Smoke Grenade", "Defuse Kit"], "m_has_bomb": False, "m_has_defuser": True, "m_is_defusing": False, "m_equipment_value": 4100, "m_kills": 16, "m_deaths": 10, "m_assists": 6, "m_headshot_pct": 68, "m_target_idx": 8},
            {"m_idx": 3, "m_name": "b1t", "m_team": 3, "m_color": 2, "m_health": 85,  "m_is_dead": False, "m_is_local": False, "m_position": {"x": -1650.0, "y": 2450.0, "z": 0.0}, "m_eye_angle": 90.0,  "m_money": 2900, "m_armor": 100, "m_active_weapon": "AK-47", "m_weapons": ["AK-47", "Glock-18", "Knife", "Molotov"], "m_has_bomb": False, "m_has_defuser": False, "m_is_defusing": False, "m_equipment_value": 3700, "m_kills": 14, "m_deaths": 12, "m_assists": 3, "m_headshot_pct": 82, "m_target_idx": None},
            {"m_idx": 4, "m_name": "niKo", "m_team": 3, "m_color": 3, "m_health": 90,  "m_is_dead": False, "m_is_local": False, "m_position": {"x": -550.0, "y": 1450.0, "z": 0.0}, "m_eye_angle": 45.0,  "m_money": 5100, "m_armor": 100, "m_active_weapon": "M4A1-S", "m_weapons": ["M4A1-S", "USP-S", "Knife", "Flashbang", "Smoke Grenade", "Defuse Kit"], "m_has_bomb": False, "m_has_defuser": True, "m_is_defusing": False, "m_equipment_value": 3900, "m_kills": 19, "m_deaths": 9, "m_assists": 5, "m_headshot_pct": 74, "m_target_idx": 10},
            {"m_idx": 5, "m_name": "ropz", "m_team": 3, "m_color": 4, "m_health": 100, "m_is_dead": False, "m_is_local": False, "m_position": {"x": 200.0,  "y": 1800.0, "z": 0.0}, "m_eye_angle": 270.0, "m_money": 4500, "m_armor": 100, "m_active_weapon": "AWP", "m_weapons": ["AWP", "USP-S", "Knife", "HE Grenade"], "m_has_bomb": False, "m_has_defuser": False, "m_is_defusing": False, "m_equipment_value": 4700, "m_kills": 12, "m_deaths": 7, "m_assists": 8, "m_headshot_pct": 45, "m_target_idx": 6},
            {"m_idx": 6, "m_name": "m0NESY", "m_team": 2, "m_color": 0, "m_health": 100, "m_is_dead": False, "m_is_local": False, "m_position": {"x": 300.0,   "y": -750.0, "z": 0.0}, "m_eye_angle": 90.0,  "m_money": 4000, "m_armor": 100, "m_active_weapon": "Galil AR", "m_weapons": ["Galil AR", "Desert Eagle", "Knife", "Smoke Grenade", "Flashbang"], "m_has_bomb": False, "m_has_defuser": False, "m_is_defusing": False, "m_equipment_value": 3650, "m_kills": 18, "m_deaths": 11, "m_assists": 2, "m_headshot_pct": 50, "m_target_idx": 5},
            {"m_idx": 7, "m_name": "donk", "m_team": 2, "m_color": 1, "m_health": 95,  "m_is_dead": False, "m_is_local": False, "m_position": {"x": 300.0,   "y": 1200.0, "z": 0.0}, "m_eye_angle": 45.0,  "m_money": 3700, "m_armor": 100, "m_active_weapon": "AK-47", "m_weapons": ["AK-47", "Glock-18", "Knife", "HE Grenade"], "m_has_bomb": True, "m_has_defuser": False, "m_is_defusing": False, "m_equipment_value": 3400, "m_kills": 24, "m_deaths": 10, "m_assists": 3, "m_headshot_pct": 79, "m_target_idx": 1},
            {"m_idx": 8, "m_name": "device", "m_team": 2, "m_color": 2, "m_health": 70,  "m_is_dead": False, "m_is_local": False, "m_position": {"x": 1000.0,  "y": 200.0,  "z": 0.0}, "m_eye_angle": 0.0,   "m_money": 2500, "m_armor": 50,  "m_active_weapon": "SSG 08", "m_weapons": ["SSG 08", "P250", "Knife", "Smoke Grenade"], "m_has_bomb": False, "m_has_defuser": False, "m_is_defusing": False, "m_equipment_value": 2750, "m_kills": 11, "m_deaths": 14, "m_assists": 7, "m_headshot_pct": 40, "m_target_idx": 2},
            {"m_idx": 9, "m_name": "Frozen", "m_team": 2, "m_color": 3, "m_health": 100, "m_is_dead": False, "m_is_local": False, "m_position": {"x": -800.0,  "y": 600.0,  "z": 0.0}, "m_eye_angle": 315.0, "m_money": 4900, "m_armor": 100, "m_active_weapon": "AUG", "m_weapons": ["AUG", "Glock-18", "Knife", "Molotov", "Flashbang"], "m_has_bomb": False, "m_has_defuser": False, "m_is_defusing": False, "m_equipment_value": 4200, "m_kills": 15, "m_deaths": 13, "m_assists": 4, "m_headshot_pct": 60, "m_target_idx": None},
            {"m_idx": 10, "m_name": "Karrigan", "m_team": 2, "m_color": 4, "m_health": 40, "m_is_dead": False, "m_is_local": False, "m_position": {"x": -1200.0, "y": 1400.0, "z": 0.0}, "m_eye_angle": 180.0, "m_money": 1600, "m_armor": 0, "m_active_weapon": "FAMAS", "m_weapons": ["FAMAS", "Tec-9", "Knife", "Incendiary", "Decoy"], "m_has_bomb": False, "m_has_defuser": False, "m_is_defusing": False, "m_equipment_value": 3150, "m_kills": 9, "m_deaths": 16, "m_assists": 11, "m_headshot_pct": 44, "m_target_idx": 4}
        ]
        self.bomb = {
            "m_planted": False,
            "m_position": {"x": 1100.0, "y": 2300.0, "z": 0.0},
            "m_timer": 0.0,
            "m_defusing": False,
            "m_defuse_timer": 0.0,
            "m_defuser_has_kit": True,
            "m_can_defuse_in_time": True,
            "m_bomb_site": "A",
            "m_can_be_defused": True
        }
        # Dropped C4 position (simulated)
        self.dropped_c4_pos = {"x": -200.0, "y": 800.0, "z": 0.0}
        # Dropped weapons (simulated)
        self.demo_dropped_weapons = [
            {"m_name": "AK-47", "m_item_id": 7, "m_position": {"x": -400.0, "y": 1100.0, "z": 0.0}, "m_dropped_by": "donk"},
            {"m_name": "M4A4", "m_item_id": 16, "m_position": {"x": 1250.0, "y": 800.0, "z": 0.0}, "m_dropped_by": "ZywOo"},
            {"m_name": "AWP", "m_item_id": 9, "m_position": {"x": -700.0, "y": 1900.0, "z": 0.0}, "m_dropped_by": "s1mple"},
            {"m_name": "Desert Eagle", "m_item_id": 1, "m_position": {"x": 300.0, "y": 600.0, "z": 0.0}, "m_dropped_by": "m0NESY"}
        ]
        # Demo grenades (simulated)
        self.demo_grenades = [
            {"m_type": "smoke", "m_position": {"x": -550.0, "y": 1450.0, "z": 0.0}, "m_elapsed": 2.0, "m_remaining": 16.0, "m_thrower": "s1mple"},
            {"m_type": "smoke", "m_position": {"x": 1250.0, "y": 1100.0, "z": 0.0}, "m_elapsed": 4.0, "m_remaining": 14.0, "m_thrower": "ropz"},
            {
                "m_type": "molotov",
                "m_position": {"x": -1600.0, "y": 2400.0, "z": 0.0},
                "m_elapsed": 2.5,
                "m_remaining": 4.5,
                "m_thrower": "b1t",
                "m_fire_positions": [
                    {"x": -1600.0, "y": 2400.0, "z": 0.0},
                    {"x": -1560.0, "y": 2430.0, "z": 0.0},
                    {"x": -1640.0, "y": 2370.0, "z": 0.0},
                    {"x": -1580.0, "y": 2360.0, "z": 0.0},
                    {"x": -1620.0, "y": 2440.0, "z": 0.0}
                ]
            },
            {"m_type": "projectile", "m_position": {"x": -500.0, "y": 1400.0, "z": 0.0}, "m_item_id": 44, "m_trail": [{"x": -700.0, "y": 1200.0, "z": 0.0}, {"x": -500.0, "y": 1400.0, "z": 0.0}]}
        ]

    def set_map(self, map_name: str) -> None:
        self.map_name = map_name

    def step(self) -> dict:
        self.step_counter += 1
        t = self.step_counter * 0.08

        # Update player positions smoothly along realistic paths
        for p in self.players:
            idx = p["m_idx"]
            speed = 0.6 + (idx % 3) * 0.2

            base_x = p["m_position"]["x"]
            base_y = p["m_position"]["y"]

            dx = math.sin(t * speed + idx) * 35.0
            dy = math.cos(t * speed * 0.8 + idx) * 35.0

            p["m_position"]["x"] = round(base_x + dx, 1)
            p["m_position"]["y"] = round(base_y + dy, 1)

            # Smooth eye angle rotation
            target_angle = (p["m_eye_angle"] + math.sin(t * 0.5 + idx) * 8.0) % 360.0
            p["m_eye_angle"] = round(target_angle, 1)

            # Dynamic map callout place assignment based on position
            if self.map_name == "de_mirage":
                places = ["A Site", "B Site", "Palace", "Mid", "Connector", "Jungle", "A Ramp", "Apps", "Catwalk"]
                p["m_place"] = places[idx % len(places)]
            elif self.map_name == "de_dust2":
                places = ["A Site", "B Site", "Long A", "Short A", "Mid", "Pit", "Upper Tunnel", "Outside Long", "CT Spawn"]
                p["m_place"] = places[idx % len(places)]
            else:
                p["m_place"] = "A Site" if idx <= 5 else "B Site"

            # Simulate flash duration countdown and periodic flashbang events
            if "m_flash_duration" in p and p["m_flash_duration"] > 0:
                p["m_flash_duration"] = round(max(0.0, p["m_flash_duration"] - 0.08), 2)
            
            # Flash players donk (idx 7) and ropz (idx 5) regularly
            if idx in (5, 7) and (self.step_counter % 60 < 45):
                p["m_flash_duration"] = 3.2

            p["m_is_flashed"] = (p.get("m_flash_duration", 0) > 0.01)

            # Compute smoked state for demo players relative to active demo smokes
            p_pos = p.get("m_position", {})
            in_smoke = False
            for g in self.demo_grenades:
                if g.get("m_type") == "smoke" and g.get("m_remaining", 0) > 0:
                    gp = g.get("m_position", {})
                    gx = p_pos.get("x", 0) - gp.get("x", 0)
                    gy = p_pos.get("y", 0) - gp.get("y", 0)
                    if (gx * gx + gy * gy) <= (400.0 * 400.0):
                        in_smoke = True
                        break
            p["m_is_smoked"] = in_smoke

            if self.step_counter % 80 == 0 and idx in (3, 8):
                p["m_is_dead"] = True
                p["m_health"] = 0
            elif self.step_counter % 80 == 40 and idx in (3, 8):
                p["m_is_dead"] = False
                p["m_health"] = 100

            if self.step_counter % 120 == 0:
                if random.random() < 0.2 and p["m_health"] > 20:
                    p["m_health"] -= 10

        # Bomb plant simulation with countdown
        if self.step_counter > 150:
            if not self.bomb["m_planted"]:
                self.bomb["m_timer"] = 40.0
                self.bomb["m_bomb_site"] = "A"
                self.bomb["m_position"] = {"x": round(self.players[0]["m_position"]["x"], 1), "y": round(self.players[0]["m_position"]["y"], 1), "z": 0.0}
            self.bomb["m_planted"] = True
            if self.bomb["m_timer"] > 0:
                self.bomb["m_timer"] = max(0.0, self.bomb["m_timer"] - 0.08)
            if self.step_counter % 300 == 0 and self.bomb["m_timer"] > 5:
                self.bomb["m_defusing"] = True
                self.players[0]["m_is_defusing"] = True
                # Alternate kit status for demo demonstration
                has_kit = ((self.step_counter // 300) % 2 == 1)
                self.bomb["m_defuser_has_kit"] = has_kit
                defuse_needed = 5.0 if has_kit else 10.0
                self.bomb["m_defuse_timer"] = min(defuse_needed, self.bomb["m_timer"] + 1.0)
                self.bomb["m_can_defuse_in_time"] = (defuse_needed <= self.bomb["m_timer"])
            elif self.bomb["m_defusing"]:
                self.players[0]["m_is_defusing"] = True
                self.bomb["m_defuse_timer"] = max(0.0, self.bomb["m_defuse_timer"] - 0.08)
                self.bomb["m_can_defuse_in_time"] = (self.bomb["m_defuse_timer"] <= self.bomb["m_timer"])
            if self.step_counter % 300 == 150:
                self.bomb["m_defusing"] = False
                self.bomb["m_defuse_timer"] = 0.0
                self.players[0]["m_is_defusing"] = False

        # Simulate dropped C4 before plant
        if self.step_counter < 150:
            st = self.step_counter * 0.04
            cx = -200.0 + math.sin(st * 0.3) * 150.0
            cy = 800.0 + math.cos(st * 0.4) * 120.0
            self.dropped_c4_pos = {"x": round(cx, 1), "y": round(cy, 1), "z": 0.0}
        else:
            self.dropped_c4_pos = None

        # Animate dropped weapons positions
        for dw in self.demo_dropped_weapons:
            gt = t * 0.3 + hash(dw["m_name"]) % 12
            dw["m_position"]["x"] = round(dw["m_position"]["x"] + math.sin(gt) * 0.4, 1)
            dw["m_position"]["y"] = round(dw["m_position"]["y"] + math.cos(gt * 0.9) * 0.4, 1)

        # Animate demo grenades positions & update timers
        for g in self.demo_grenades:
            gt = t * 0.5 + hash(g["m_type"]) % 10
            g["m_position"]["x"] += math.sin(gt) * 0.5
            g["m_position"]["y"] += math.cos(gt * 0.8) * 0.5
            if "m_remaining" in g:
                g["m_remaining"] = round(max(0.0, g["m_remaining"] - 0.08), 1)
                if g["m_remaining"] <= 0:
                    # Reset demo grenade for continuous demo simulation
                    g["m_remaining"] = 18.0 if g["m_type"] == "smoke" else 7.0

        active_demo_grenades = [g for g in self.demo_grenades if g.get("m_remaining", 1.0) > 0]

        return {
            "m_local_team": 3,
            "m_map": self.map_name,
            "m_players": self.players,
            "m_bomb": self.bomb,
            "m_grenades": active_demo_grenades,
            "m_dropped_c4": self.dropped_c4_pos,
            "m_dropped_weapons": self.demo_dropped_weapons,
            "m_ct_score": 4,
            "m_t_score": 1,
            "m_spectated_name": "s1mple",
            "m_is_demo": True
        }
