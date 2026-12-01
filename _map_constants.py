"""Map-name constants shared by the reader and the map-detection mixin."""

import re

# Official + reserve + community maps seen in CS2 matchmaking,
# practice-with-bots and workshop lobbies (Train rejoined Active Duty).
KNOWN_MAPS = frozenset({
    "de_dust2", "de_mirage", "de_inferno", "de_nuke", "de_vertigo",
    "de_ancient", "de_anubis", "de_overpass", "de_cache", "de_train",
    "de_lake", "de_thera", "de_mills", "cs_office", "cs_italy",
    "cs_agency", "ar_shoots", "ar_pool_day", "gd_cbble",
})

# Map-name prefixes: official game modes first, popular community /
# practice-with-bots maps (aim / retakes / surf / workshop…) second.
_OFFICIAL_MAP_PREFIXES = ("de_", "cs_", "ar_", "gd_", "dz_")
_CUSTOM_MAP_PREFIXES = ("aim_", "awp_", "fy_", "ka_", "surf_", "bhop_",
                        "kz_", "retake", "training", "workshop", "gg_",
                        "dm_", "1v1_")
# Substrings that mark a string as game-state text rather than a map name.
_MAP_BLOCK_SUBSTR = ("win", "round", "warmup", "freeze", "halftime",
                     "timeout", "player", "weapon", "chicken", "match",
                     "score", "damage", "death")

# Substrings that never belong inside a real map token. Catches lobby/UI
# leftovers that share the cs_/de_ prefix but are not maps, e.g.
# 'cs_um_rumble', 'cs_um_gametitle' (user-message channel names),
# 'cs_usercmd' (a console-command token), and 'de_mirage5x5147frxplay'
# (a real name with a junk suffix welded on).
_MAP_BLOCK_SUBSTR += ("um_", "gametitle", "rumble", "frxplay", "usercmd", "console")

# Official map tokens are lowercase word characters. A subset of real
# workshop maps append digits/letters, but the shipped maps never do, so
# for anything not in KNOWN_MAPS we require a clean single-token shape:
# only [a-z0-9_], starting with a letter.
_MAP_TOKEN_RE = re.compile(r"^[a-z][a-z0-9_]*$")
