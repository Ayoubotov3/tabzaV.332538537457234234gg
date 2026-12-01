"""Baked fallback offsets from a2x/cs2-dumper, plus the resolver used across the
reader and the map-detection mixin.

Kept in its own module so both ``memory.py`` and ``map_detect.py`` can import it
without a circular import.
"""

# Baked fallback offsets from a2x/cs2-dumper, used only when the live offsets
# dict (offsets_data.json / offsets_cache.json / remote auto-update) is missing
# an entry. Each value matches the literal it replaced, so resolution behaviour
# is unchanged.
_DEFAULT_OFFSETS = {
    # client.dll globals
    ("client.dll", "dwLocalPlayerController"): 39026696,
    ("client.dll", "dwGlobalVars"): 34168136,
    ("client.dll", "dwEntityList"): 39145552,
    ("client.dll", "dwGameRules"): 37374424,
    ("client.dll", "dwPlantedC4"): 37156440,
    # controller / pawn
    ("client.dll_client", "CBasePlayerController", "m_iszPlayerName"): 1780,
    ("client.dll_client", "CBasePlayerController", "m_bIsLocalPlayerController"): 1928,
    ("client.dll_client", "CCSPlayerController", "m_sSanitizedPlayerName"): 2152,
    ("client.dll_client", "CCSPlayerController", "m_iCompTeammateColor"): 2128,
    ("client.dll_client", "CCSPlayerController", "m_hPlayerPawn"): 2324,
    ("client.dll_client", "CCSPlayerController", "m_hObserverPawn"): 2352,
    ("client.dll_client", "CCSPlayerController", "m_bPawnIsAlive"): 2332,
    ("client.dll_client", "CCSPlayerController", "m_iPawnHealth"): 2336,
    ("client.dll_client", "CCSPlayerController", "m_iPawnArmor"): 2340,
    ("client.dll_client", "CCSPlayerController", "m_pInGameMoneyServices"): 2064,
    ("client.dll_client", "CCSPlayerController", "m_szLastPlaceName"): 2132,
    ("client.dll_client", "CCSPlayerController", "m_iPing"): 2096,
    ("client.dll_client", "CCSPlayerController", "m_pActionTrackingServices"): 2080,
    ("client.dll_client", "CCSPlayerController_ActionTrackingServices", "m_perRoundStats"): 64,
    ("client.dll_client", "CSPerRoundStats_t", "m_iEquipmentValue"): 64,
    ("client.dll_client", "C_BasePlayerPawn", "m_pWeaponServices"): 4616,
    ("client.dll_client", "C_BasePlayerPawn", "m_pItemServices"): 4624,
    ("client.dll_client", "C_BasePlayerPawn", "m_pObserverServices"): 4872,
    ("client.dll_client", "C_CSPlayerPawn", "m_bIsDefusing"): 7282,
    ("client.dll_client", "C_CSPlayerPawn", "m_flFlashDuration"): 5160,
    ("client.dll_client", "C_CSPlayerPawn", "m_flFlashMaxAlpha"): 5156,
    ("client.dll_client", "C_CSPlayerPawn", "m_flFlashBangTime"): 5140,
    ("client.dll_client", "C_CSPlayerPawn", "m_angEyeAngles"): 13808,
    ("client.dll_client", "C_CSPlayerPawn", "m_bIsWalking"): 7248,
    ("client.dll_client", "C_CSPlayerPawn", "m_bIsScoped"): 7280,
    ("client.dll_client", "C_CSPlayerPawn", "m_bInBombZone"): 5385,
    ("client.dll_client", "C_CSPlayerPawn", "m_iBlockingUseActionInProgress"): 7292,
    ("client.dll_client", "C_CSPlayerPawn", "m_bRetakesHasDefuseKit"): 5752,
    ("client.dll_client", "C_BaseEntity", "m_vecAbsVelocity"): 1016,
    ("client.dll_client", "C_BasePlayerWeapon", "m_iClip1"): 5888,
    ("client.dll_client", "C_BasePlayerWeapon", "m_pReserveAmmo"): 5896,
    ("client.dll_client", "C_EconEntity", "m_AttributeManager"): 4520,
    ("client.dll_client", "C_AttributeContainer", "m_Item"): 80,
    ("client.dll_client", "C_EconItemView", "m_iItemDefinitionIndex"): 442,
    # game rules / bomb
    ("client.dll_client", "C_CSGameRulesProxy", "m_pGameRules"): 1536,
    ("client.dll_client", "C_CSGameRules", "m_bBombPlanted"): 2247,
    ("client.dll_client", "C_CSGameRules", "m_iMatchStats_RoundResults"): 2488,
    ("client.dll_client", "C_PlantedC4", "m_flC4Blow"): 4560,
    ("client.dll_client", "C_PlantedC4", "m_flTimerLength"): 4568,
    ("client.dll_client", "C_PlantedC4", "m_flDefuseCountDown"): 4592,
    ("client.dll_client", "C_PlantedC4", "m_flDefuseLength"): 4588,
    ("client.dll_client", "C_PlantedC4", "m_nBombSite"): 4516,
    ("client.dll_client", "C_PlantedC4", "m_bBeingDefused"): 4572,
    ("client.dll_client", "C_PlantedC4", "m_bBombDefused"): 4596,
    ("client.dll_client", "C_PlantedC4", "m_bBombTicking"): 4512,
    ("client.dll_client", "C_PlantedC4", "m_bHasExploded"): 4565,
    ("client.dll_client", "C_PlantedC4", "m_vecC4ExplodeSpectatePos"): 5872,
}


def _off(offsets, cat, key, subkey=None):
    """Resolve an offset with its baked fallback. Mirrors the original
    `offsets.get(...) or DEFAULT` pattern: a falsy live value (0/None) falls
    back to _DEFAULT_OFFSETS, keyed by (cat, key[, subkey])."""
    default = _DEFAULT_OFFSETS.get((cat, key, subkey) if subkey else (cat, key), 0)
    if subkey is None:
        return offsets.get(cat, key) or default
    return offsets.get(cat, key, subkey) or default
