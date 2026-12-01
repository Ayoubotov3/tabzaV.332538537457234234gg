export const MAP_CONFIGS = {
    "de_dust2":   { x: -2476, y: 3239, scale: 4.4 },
    "de_mirage":  { x: -3230, y: 1713, scale: 5.0 },
    "de_inferno": { x: -2087, y: 3870, scale: 4.9 },
    "de_nuke":    { x: -3453, y: 2887, scale: 7.0 },
    "de_vertigo": { x: -3168, y: 1762, scale: 4.0 },
    "de_ancient": { x: -2953, y: 2164, scale: 5.0 },
    "de_anubis":  { x: -2796, y: 3328, scale: 5.22 },
    "cs_office":  { x: -1838, y: 1858, scale: 4.1 },
    "cs_italy":   { x: -2647, y: 2592, scale: 4.6 },
    "de_overpass":{ x: -4831, y: 1781, scale: 5.2 },
    "de_cache":   { x: -2000, y: 3250, scale: 5.5 }
};

export const MATCH_COLORS = ["#00BFFF", "#00FF7F", "#FFD700", "#FF8C00", "#DA70D6"];

// Shared semantic palette. Mirrors the CSS accent/status colours so the canvas
// layer and the DOM layer cannot drift. Only the meaning-bearing colours that
// repeat across radar.js are named here; one-off decorative literals stay
// inline where they are used.
export const COLORS = {
    accent:  "#00e5ff",  // cyan UI accent (freeze time, HUD ticks, local ring)
    danger:  "#ef4444",  // red   - enemy / low HP / final-second bomb
    warn:    "#f59e0b",  // amber - mid HP / B-site tag
    caution: "#eab308",  // yellow - bomb carrier / armed state
    good:    "#22c55e",  // green - healthy HP / teammate
    teamBlue: "#00bfff", // local player marker
};


// Helper used to derive these values:
//   world_x = pos_x + pixel_x * scale
//   world_y = pos_y - pixel_y * scale
// All pixel positions are read directly from the 1024×1024 radar.png images.

export const MAP_CALLOUTS = {

    // ── de_dust2 ─────────────────────────────────────
    "de_dust2": [
        { x:   1130, y:   2421, label: "A SITE", type: "site_a" },  // px=(820,186)
        { x:  -1623, y:   2591, label: "B SITE", type: "site_b" },  // px=(194,147)
        { x:    242, y:   2343, label: "CT SPAWN" },  // px=(618,204)
        { x:   -745, y:   -752, label: "T SPAWN" },  // px=(393,907)
        { x:   -541, y:    949, label: "Mid" },  // px=(440,520)
        { x:   -151, y:    957, label: "Catwalk" },  // px=(528,519)
        { x:   -374, y:   1414, label: "XBOX" },  // px=(478,415)
        { x:  -1054, y:   1409, label: "Lower Tunnels" },  // px=(323,416)
        { x:  -1873, y:    345, label: "Outside Tunnels" },  // px=(137,658)
        { x:  -1903, y:   -595, label: "T Ramp" },  // px=(130,871)
        { x:  -1514, y:   -410, label: "T Plat / Soccer" },  // px=(219,829)
        { x:   -413, y:   -287, label: "Suicide" },  // px=(469,801)
        { x:    479, y:    133, label: "Outside Long" },  // px=(672,706)
        { x:    539, y:    441, label: "Long Doors" },  // px=(685,636)
        { x:  -2063, y:   1129, label: "Upper Tunnels" },  // px=(94,480)
        { x:   -278, y:    363, label: "Top Mid" },  // px=(500,654)
        { x:   -714, y:    403, label: "Right Side Mid" },  // px=(400,645)
        { x:    722, y:   1130, label: "Blue" },  // px=(727,479)
        { x:   1311, y:    473, label: "Pit" },  // px=(861,629)
        { x:   1636, y:    540, label: "Pit Plat" },  // px=(935,613)
        { x:   1006, y:    454, label: "Side Pit" },  // px=(791,633)
        { x:   1178, y:   1181, label: "Long Corner" },  // px=(830,468)
        { x:   1316, y:   1654, label: "A Long" },  // px=(862,360)
        { x:   1629, y:   2113, label: "A Car" },  // px=(933,256)
        { x:   1388, y:   2518, label: "A Ramp" },  // px=(878,164)
        { x:   1202, y:   2840, label: "Barrels" },  // px=(836,91)
        { x:   1015, y:   2995, label: "Goose" },  // px=(793,55)
        { x:    621, y:   2559, label: "A Plat" },  // px=(704,155)
        { x:   1130, y:   2554, label: "Default" },  // px=(820,156)
        { x:    465, y:   2740, label: "Ninja" },  // px=(668,113)
        { x:    400, y:   1805, label: "A Short" },  // px=(654,326)
        { x:   -340, y:   1751, label: "Close Mid Doors" },  // px=(485,338)
        { x:   -284, y:    556, label: "Barrels / Palm" },  // px=(498,610)
        { x:    253, y:   1661, label: "Stairs" },  // px=(620,359)
        { x:   -906, y:   2218, label: "CT Mid" },  // px=(357,232)
        { x:  -1072, y:   2559, label: "Scaﬀolding" },  // px=(319,155)
        { x:  -1403, y:   2655, label: "Window" },  // px=(244,133)
        { x:  -1412, y:   2193, label: "B Doors" },  // px=(242,238)
        { x:  -1644, y:   1820, label: "B Car" },  // px=(189,322)
        { x:  -2063, y:   2618, label: "B Plat" },  // px=(94,141)
        { x:  -2118, y:   3055, label: "Back Plat" },  // px=(81,42)
        { x:  -1671, y:   2537, label: "Double Stack" },  // px=(183,160)
        { x:  -1710, y:   2832, label: "Back Site" },  // px=(174,92)
        { x:  -1849, y:   2358, label: "Big Box" },  // px=(142,200)
        { x:  -2138, y:   2097, label: "Fence" },  // px=(77,260)
        { x:  -1881, y:   1816, label: "Boost" },  // px=(135,323)
        { x:  -1725, y:   1620, label: "Closet" },  // px=(171,368)
        { x:   1130, y:   2149, label: "Cross" },  // px=(820,248)
        { x:  -2175, y:   1811, label: "Close" },  // px=(68,325)
        { x:    819, y:   2348, label: "Elevator" },  // px=(749,202)
        { x:  -1202, y:   2086, label: "Outside B Boxes" },  // px=(290,262)
    ],

    "de_mirage": [
        // Sites
        { x:  -501,  y:-2281, label: "A SITE",         type: "site_a" },  // px=(546,799)
        { x: -2045,  y:  453, label: "B SITE",         type: "site_b" },  // px=(237,252)

        // Spawns
        { x: -1688,  y:-1912, label: "CT SPAWN" },     // px=(308,725)
        { x:  1164,  y:    6, label: "T SPAWN" },      // px=(879,341)

        // A side
        { x:    35,  y:-2333, label: "PALACE" },       // px=(653,809)
        { x:  -596,  y:-1851, label: "STAIRS" },       // px=(527,713)
        { x: -1248,  y:-1406, label: "JUNGLE" },       // px=(396,624)
        { x:  -149,  y:-1446, label: "TETRIS" },       // px=(616,632)
        { x:   325,  y:-1647, label: "A RAMP" },       // px=(711,672)
        { x:   108,  y:-1699, label: "APEX" },         // px=(668,682)
        { x:   404,  y:-2110, label: "PALACE PILLARS" }, // px=(727,765)
        { x:  -339,  y:-2348, label: "FIRE BOX" },     // px=(578,812)
        { x:  -496,  y:-2320, label: "NINJA" },        // px=(547,807)
        { x:  -711,  y:-2072, label: "TRIPLE" },       // px=(504,757)
        { x:   -40,  y:-2010, label: "BALCONY" },      // px=(638,745)
        { x: -1402,  y:-2352, label: "CT" },           // px=(366,813)
        { x: -1039,  y:-2482, label: "TICKET" },       // px=(438,839)
        { x: -1036,  y:-2552, label: "BOOTH" },        // px=(439,853)
        { x: -1436,  y:-2218, label: "FLOWER" },       // px=(359,786)
        { x: -1119,  y:-2257, label: "TRASH" },        // px=(422,794)
        { x:  -358,  y:-1542, label: "SANDWICH" },     // px=(574,651)
        { x: -1244,  y:-1471, label: "BENCH" },        // px=(397,637)

        // Mid
        { x:  -632,  y: -725, label: "MID" },          // px=(520,488)
        { x:  -346,  y: -434, label: "TOP MID" },      // px=(577,429)
        { x:   191,  y: -680, label: "MID BOXES" },    // px=(684,479)
        { x:  -370,  y: -899, label: "CHAIR" },        // px=(572,522)
        { x:   157,  y: -924, label: "2ND CHAIR" },    // px=(677,527)
        { x:  -823,  y:-1054, label: "CONNECTOR" },    // px=(481,553)
        { x: -1625,  y: -264, label: "UNDERPASS" },    // px=(321,395)
        { x: -2051,  y: -333, label: "WINDOW" },       // px=(236,409)
        { x: -1665,  y: -232, label: "E BOX" },        // px=(313,389)
        { x: -1225,  y: -410, label: "VENT" },         // px=(401,425)
        { x: -2268,  y: -586, label: "MARKET" },       // px=(192,460)
        { x: -2193,  y: -687, label: "SHELF" },        // px=(207,480)
        { x: -1380,  y: -979, label: "RAT HOLE" },     // px=(370,538)
        { x:  -742,  y: -447, label: "CATWALK" },      // px=(498,432)

        // B side
        { x: -1197,  y:  192, label: "B SHORT" },      // px=(407,304)
        { x: -1866,  y:  712, label: "B APARTMENTS" }, // px=(273,200)
        { x: -1187,  y:  419, label: "KITCHEN" },      // px=(409,259)
        { x:  -114,  y:  796, label: "T APTS" },       // px=(623,183)
        { x:   735,  y:  613, label: "APTS RAMP" },    // px=(793,220)
        { x:  -899,  y:  546, label: "BACK ALLEY" },   // px=(466,233)
        { x:   174,  y:  253, label: "CUBBY" },        // px=(681,292)
        { x:   268,  y:  117, label: "SIDE ALLEY" },   // px=(700,319)
        { x:   461,  y:  864, label: "TV" },           // px=(738,170)
        { x: -2376,  y:  650, label: "VAN" },          // px=(171,213)
        { x: -2067,  y:  731, label: "PLAT" },         // px=(233,196)
        { x: -1421,  y:  507, label: "GETRIGHT" },     // px=(362,241)
        { x: -1806,  y: -142, label: "SNIPERS NEST" }, // px=(285,371)
        { x: -1772,  y:  114, label: "LADDER ROOM" },  // px=(292,320)
        { x: -1761,  y:   93, label: "ARCHES" },       // px=(294,324)
        { x: -2198,  y:   92, label: "SAFE" },         // px=(206,324)
        { x: -2386,  y: -303, label: "DOOR" },         // px=(169,403)
        { x: -2646,  y:  499, label: "JAIL" },         // px=(117,243)
    ],

    // ── de_inferno ─────────────────────────────────────
    "de_inferno": [
        { x:   1951, y:    624, label: "A SITE", type: "site_a" },  // px=(824,662)
        { x:    381, y:   2893, label: "B SITE", type: "site_b" },  // px=(504,199)
        { x:   2310, y:   2148, label: "CT SPAWN" },  // px=(897,351)
        { x:  -1594, y:    534, label: "T SPAWN" },  // px=(101,681)
        { x:     62, y:   3084, label: "Dark" },  // px=(439,160)
        { x:    405, y:   2457, label: "1st Orange" },  // px=(509,288)
        { x:    221, y:   2460, label: "2nd Orange" },  // px=(471,288)
        { x:     57, y:   2526, label: "New Box / Quad" },  // px=(438,274)
        { x:    226, y:   2694, label: "Fountain" },  // px=(472,240)
        { x:    440, y:   3126, label: "Coﬃns / Spools" },  // px=(516,152)
        { x:    525, y:   2906, label: "BBQ / Grill" },  // px=(533,197)
        { x:    666, y:   2869, label: "Pit / Water" },  // px=(562,204)
        { x:    340, y:   2019, label: "Car" },  // px=(495,378)
        { x:    639, y:   1876, label: "Sandbags" },  // px=(556,407)
        { x:    357, y:   1800, label: "Half Wall" },  // px=(499,422)
        { x:     54, y:   1434, label: "Logs" },  // px=(437,497)
        { x:    -67, y:   1341, label: "Tree" },  // px=(412,516)
        { x:    156, y:   1355, label: "Banana" },  // px=(458,513)
        { x:   -252, y:    802, label: "T Stairs" },  // px=(374,626)
        { x:    572, y:    492, label: "Mid" },  // px=(543,689)
        { x:    305, y:     27, label: "Under / Mexico" },  // px=(488,784)
        { x:    335, y:   -161, label: "Alt Mid" },  // px=(494,823)
        { x:    759, y:    693, label: "Bench" },  // px=(581,648)
        { x:    964, y:   2618, label: "Boost" },  // px=(623,256)
        { x:   1433, y:    322, label: "Top Mid" },  // px=(718,724)
        { x:    130, y:    453, label: "Bottom Mid" },  // px=(452,697)
        { x:    904, y:   2703, label: "CT" },  // px=(610,238)
        { x:    914, y:   3135, label: "Construction / Church" },  // px=(612,150)
        { x:    516, y:   3415, label: "Garden" },  // px=(531,93)
        { x:   1871, y:   2565, label: "Truck" },  // px=(808,266)
        { x:   1665, y:   2126, label: "Speedway" },  // px=(766,356)
        { x:   2410, y:    515, label: "Barrels" },  // px=(918,685)
        { x:   1851, y:   1277, label: "Arch" },  // px=(804,529)
        { x:   2352, y:   1397, label: "Library / Kitchen" },  // px=(906,505)
        { x:   1472, y:   1090, label: "A Long / Arches" },  // px=(726,567)
        { x:   1549, y:     31, label: "A Short" },  // px=(742,783)
        { x:   2553, y:     89, label: "Graveyard" },  // px=(947,772)
        { x:   2301, y:    919, label: "Moto" },  // px=(896,602)
        { x:   2451, y:   -239, label: "Pit" },  // px=(926,839)
        { x:   2061, y:   -246, label: "Mini Pit" },  // px=(847,840)
        { x:   1838, y:   -204, label: "Balcony" },  // px=(801,831)
        { x:   1446, y:   -337, label: "Long Hall" },  // px=(721,859)
        { x:   1166, y:   -518, label: "Apts Stairs" },  // px=(664,896)
        { x:   1251, y:    146, label: "Boiler" },  // px=(681,760)
        { x:    981, y:   -103, label: "Light Room" },  // px=(626,811)
        { x:    424, y:   -668, label: "Back Alley" },  // px=(512,926)
        { x:   -248, y:   -462, label: "T Apartments" },  // px=(375,884)
        { x:   -192, y:     70, label: "Kitchen" },  // px=(387,776)
        { x:   -357, y:   -221, label: "Bridge" },  // px=(353,835)
        { x:   1789, y:    649, label: "Back Site" },  // px=(791,657)
        { x:   1890, y:    -83, label: "Cart / Truck" },  // px=(812,807)
        { x:   1346, y:    -70, label: "Quad" },  // px=(701,804)
    ],

    // ── de_nuke ─────────────────────────────────────
    "de_nuke": [
        { x:    608, y:   -828, label: "A SITE", type: "site_a" },  // px=(580,531)
        { x:    548, y:  -1016, label: "B SITE", type: "site_b" },  // px=(572,558)
        { x:   2525, y:    -29, label: "CT SPAWN" },  // px=(854,417)
        { x:  -1961, y:  -1085, label: "T SPAWN" },  // px=(213,567)
        { x:    -30, y:  -1736, label: "Silo" },  // px=(489,660)
        { x:   -453, y:  -1648, label: "T Outside" },  // px=(429,648)
        { x:    524, y:  -2317, label: "T Red" },  // px=(568,743)
        { x:   -238, y:   -547, label: "Radio" },  // px=(459,491)
        { x:    474, y:     44, label: "Ramp" },  // px=(561,406)
        { x:    318, y:    -72, label: "Boost" },  // px=(539,423)
        { x:   1290, y:  -1449, label: "Blue / CT Red" },  // px=(678,619)
        { x:    627, y:  -2217, label: "gla1ve" },  // px=(583,729)
        { x:   1558, y:  -1981, label: "Garage" },  // px=(716,695)
        { x:   1086, y:   -703, label: "Lockers" },  // px=(648,513)
        { x:   1062, y:   -436, label: "Heaven + Hell" },  // px=(645,475)
        { x:    482, y:  -1187, label: "Tetris" },  // px=(562,582)
        { x:    538, y:   -290, label: "Raers" },  // px=(570,454)
        { x:    993, y:   -744, label: "Bridge" },  // px=(635,519)
        { x:    465, y:   -359, label: "Blue" },  // px=(560,464)
        { x:    315, y:   -647, label: "Mustang" },  // px=(538,505)
        { x:   1060, y:    -60, label: "Hell" },  // px=(645,421)
        { x:    615, y:  -2009, label: "Outside" },  // px=(581,699)
        { x:   1807, y:   -790, label: "CT Box" },  // px=(751,525)
        { x:    332, y:  -1075, label: "Hut" },  // px=(541,566)
        { x:    391, y:  -1478, label: "Vent" },  // px=(549,624)
        { x:  -1151, y:  -1237, label: "Truck" },  // px=(329,589)
        { x:    840, y:  -1480, label: "Back Vent / Asia" },  // px=(613,624)
        { x:   2868, y:   -299, label: "SWAT" },  // px=(903,455)
        { x:    152, y:  -1315, label: "Squeaky" },  // px=(515,600)
        { x:    418, y:    288, label: "Big Box" },  // px=(553,371)
        { x:   -199, y:   -966, label: "T Roof + Lobby" },  // px=(465,550)
        { x:      5, y:   -457, label: "Trophy" },  // px=(494,478)
        { x:   1299, y:  -1746, label: "Credit Card" },  // px=(679,662)
        { x:    535, y:  -1724, label: "Mini / A Main" },  // px=(570,659)
    ],

    // ── de_vertigo ─────────────────────────────────────
    "de_vertigo": [
        { x:   -202, y:   -594, label: "A SITE", type: "site_a" },  // px=(742,589)
        { x:  -2319, y:    841, label: "B SITE", type: "site_b" },  // px=(212,230)
        { x:   -914, y:    832, label: "CT SPAWN" },  // px=(564,232)
        { x:  -1563, y:  -1259, label: "T SPAWN" },  // px=(401,755)
        { x:   -188, y:   -427, label: "Headshot" },  // px=(745,547)
        { x:   -232, y:  -1440, label: "Sandbags" },  // px=(734,800)
        { x:   -418, y:   -689, label: "Default" },  // px=(688,613)
        { x:   -126, y:   -561, label: "Safe" },  // px=(760,581)
        { x:     78, y:   -459, label: "Catwalk" },  // px=(812,555)
        { x:  -1082, y:  -1030, label: "Sidewalk" },  // px=(522,698)
        { x:   -865, y:   -671, label: "Short" },  // px=(576,608)
        { x:   -902, y:   -772, label: "Box" },  // px=(566,634)
        { x:   -856, y:   -918, label: "Ramp" },  // px=(578,670)
        { x:   -555, y:  -1266, label: "Top Ramp" },  // px=(653,757)
        { x:   -708, y:  -1454, label: "Fence" },  // px=(615,804)
        { x:   -402, y:    -12, label: "Heaven" },  // px=(692,444)
        { x:   -375, y:    131, label: "Hell" },  // px=(698,408)
        { x:  -1718, y:   -179, label: "Mid" },  // px=(362,485)
        { x:  -1138, y:    366, label: "CT" },  // px=(508,349)
        { x:  -1944, y:    728, label: "Generator / AC" },  // px=(306,258)
        { x:  -2193, y:    861, label: "Triple" },  // px=(244,225)
        { x:  -2605, y:    458, label: "White Box" },  // px=(141,326)
        { x:  -2582, y:   1053, label: "Quad" },  // px=(146,177)
        { x:  -1411, y:   -730, label: "Ladder" },  // px=(439,623)
        { x:  -2142, y:  -1252, label: "T Stairs" },  // px=(256,754)
        { x:  -2139, y:   1034, label: "Pillar" },  // px=(257,182)
        { x:  -2470, y:    -65, label: "Stairs" },  // px=(174,457)
        { x:  -1736, y:     92, label: "Boost" },  // px=(358,418)
        { x:   -611, y:  -1092, label: "Ledge" },  // px=(639,714)
        { x:  -2422, y:    657, label: "Double" },  // px=(186,276)
        { x:  -2612, y:    566, label: "Rafters" },  // px=(139,299)
        { x:  -2339, y:    245, label: "Wood" },  // px=(207,379)
        { x:  -1050, y:   -271, label: "Elevator" },  // px=(530,508)
        { x:   -952, y:  -1234, label: "Scaﬀolding" },  // px=(554,749)
        { x:  -2031, y:  -1103, label: "Dumpster" },  // px=(284,716)
    ],

    // ── de_ancient ─────────────────────────────────────
    "de_ancient": [
        { x:  -1585, y:    854, label: "A SITE", type: "site_a" },  // px=(274,262)
        { x:   1066, y:    107, label: "B SITE", type: "site_b" },  // px=(804,411)
        { x:   -416, y:   1552, label: "CT SPAWN" },  // px=(507,122)
        { x:   -555, y:  -2188, label: "T SPAWN" },  // px=(480,870)
        { x:   -628, y:    374, label: "House / Red" },  // px=(465,358)
        { x:   -614, y:     20, label: "Top Mid" },  // px=(468,429)
        { x:   -657, y:   -556, label: "Mid" },  // px=(459,544)
        { x:   -326, y:   -222, label: "Cubby" },  // px=(525,477)
        { x:   -408, y:   -785, label: "XBOX" },  // px=(509,590)
        { x:   -214, y:   -797, label: "Catwalk / Window" },  // px=(548,592)
        { x:     62, y:   -530, label: "Jaguar / Lamp Room" },  // px=(603,539)
        { x:    711, y:     40, label: "Pillar" },  // px=(733,425)
        { x:   1276, y:   -587, label: "Ramp" },  // px=(846,550)
        { x:   1053, y:   -662, label: "Boost" },  // px=(801,565)
        { x:   -964, y:  -1653, label: "T Stairs" },  // px=(398,763)
        { x:    891, y:  -1415, label: "Outside B / Ruins" },  // px=(769,716)
        { x:    645, y:  -2016, label: "Water" },  // px=(720,836)
        { x:     -4, y:  -1862, label: "Tunnel" },  // px=(590,805)
        { x:  -1575, y:   -218, label: "Donut" },  // px=(276,476)
        { x:   -976, y:   -774, label: "Bottom Mid" },  // px=(395,588)
        { x:  -2193, y:    122, label: "A Main" },  // px=(152,408)
        { x:  -2095, y:   1046, label: "Plat" },  // px=(172,224)
        { x:  -1861, y:    859, label: "Big Box" },  // px=(218,261)
        { x:  -1394, y:    784, label: "Default" },  // px=(312,276)
        { x:  -1217, y:    740, label: "Triple" },  // px=(347,285)
        { x:  -1081, y:   1049, label: "CT Lane" },  // px=(374,223)
        { x:    468, y:   -131, label: "Cave / Side Room" },  // px=(684,459)
        { x:  -1350, y:   1352, label: "Temple" },  // px=(321,162)
        { x:  -1343, y:    207, label: "Short" },  // px=(322,391)
        { x:    257, y:   -837, label: "Lane / Construction" },  // px=(642,600)
        { x:   1281, y:    433, label: "Long" },  // px=(847,346)
        { x:    613, y:   -544, label: "Wood" },  // px=(713,542)
        { x:    779, y:    818, label: "Back Halls" },  // px=(746,269)
        { x:   -578, y:    777, label: "Connector" },  // px=(475,277)
        { x:    374, y:   -326, label: "Dark" },  // px=(665,498)
        { x:  -1883, y:   -761, label: "Stairs" },  // px=(214,585)
        { x:  -1945, y:   -972, label: "Outside A" },  // px=(202,627)
        { x:  -1853, y:   1144, label: "Back Site" },  // px=(220,204)
    ],

    // ── de_anubis ─────────────────────────────────────
    "de_anubis": [
        { x:   1101, y:   1934, label: "A SITE", type: "site_a" },  // px=(747,267)
        { x:  -1100, y:    746, label: "B SITE", type: "site_b" },  // px=(325,495)
        { x:   -592, y:   2141, label: "CT SPAWN" },  // px=(422,227)
        { x:   -350, y:  -1447, label: "T SPAWN" },  // px=(469,915)
        { x:    -99, y:    -63, label: "Mid / Bridge" },  // px=(517,650)
        { x:   -434, y:   -289, label: "Top Mid" },  // px=(452,693)
        { x:   -747, y:  -1180, label: "Trash" },  // px=(393,864)
        { x:   -151, y:    785, label: "Window" },  // px=(507,487)
        { x:    173, y:    663, label: "Doors" },  // px=(569,511)
        { x:    439, y:   1285, label: "Camera / A Conn" },  // px=(620,391)
        { x:    821, y:   1328, label: "Plat" },  // px=(693,383)
        { x:    872, y:   2165, label: "Heaven" },  // px=(703,223)
        { x:    803, y:   1630, label: "Bricks / Broken" },  // px=(689,325)
        { x:  -1441, y:   -315, label: "Catwalk" },  // px=(260,698)
        { x:   1284, y:   2184, label: "Back Site" },  // px=(782,219)
        { x:   1635, y:   1901, label: "Fountain" },  // px=(849,273)
        { x:   1588, y:   1808, label: "Pillar" },  // px=(840,291)
        { x:   1230, y:   1791, label: "Default" },  // px=(771,294)
        { x:   1157, y:    518, label: "Drop" },  // px=(757,538)
        { x:   1230, y:   1471, label: "Orange" },  // px=(771,356)
        { x:    645, y:     57, label: "Arches" },  // px=(659,627)
        { x:   1528, y:   1066, label: "A Main" },  // px=(828,433)
        { x:   1011, y:    545, label: "Water" },  // px=(729,533)
        { x:    836, y:    461, label: "Boat" },  // px=(696,549)
        { x:    102, y:    140, label: "Canals" },  // px=(555,611)
        { x:   -791, y:    189, label: "E Box" },  // px=(384,601)
        { x:   -695, y:    500, label: "Ninja" },  // px=(402,542)
        { x:   1426, y:     35, label: "Rugs" },  // px=(809,631)
        { x:  -1919, y:    273, label: "Ivy / Ledge" },  // px=(168,585)
        { x:  -1591, y:    706, label: "Plat / Corner" },  // px=(231,502)
        { x:   1223, y:    155, label: "Wood" },  // px=(770,608)
        { x:    460, y:   -659, label: "Alley" },  // px=(624,764)
        { x:  -1624, y:    264, label: "B Main" },  // px=(225,587)
        { x:  -1474, y:    -82, label: "B Long" },  // px=(253,653)
        { x:   -840, y:   1109, label: "Temple / Palace" },  // px=(375,425)
        { x:  -1022, y:   1109, label: "Bricks" },  // px=(340,425)
        { x:  -1319, y:   1095, label: "CT" },  // px=(283,428)
        { x:     85, y:   1503, label: "Half Wall" },  // px=(552,350)
        { x:  -1178, y:   1756, label: "Sniper" },  // px=(310,301)
        { x:   -960, y:   1512, label: "Cave" },  // px=(352,348)
        { x:   -177, y:   1544, label: "B Conn" },  // px=(502,342)
        { x:    288, y:   1973, label: "Tunnel" },  // px=(591,260)
        { x:    955, y:    922, label: "Headshot" },  // px=(719,461)
        { x:    194, y:    326, label: "Cubby" },  // px=(573,575)
        { x:  -1032, y:   -708, label: "Ruins" },  // px=(338,773)
        { x:    993, y:   1586, label: "Box" },  // px=(726,334)
        { x:   -282, y:   2595, label: "Beach" },  // px=(482,140)
        { x:    809, y:   -213, label: "T Stairs" },  // px=(691,678)
        { x:   1583, y:   1525, label: "A Entrance" },  // px=(839,345)
        { x:   1007, y:   2052, label: "Hell" },  // px=(729,244)
    ],

    "cs_office": [
        // Hostages
        { x:  805, y: -195, label: "HOSTAGE A",       type: "site_a" },  // px≈(645,501)
        { x: -590, y: -390, label: "HOSTAGE B",       type: "site_b" },  // px≈(304,547)

        // Rooms
        { x:  100, y:  195, label: "MAIN HALL" },     // px≈(472,406)
        { x:  650, y:  600, label: "LOBBY" },         // px≈(607,306)
        { x: -295, y:  600, label: "BACK HALL" },     // px≈(374,306)
        { x:  705, y: -700, label: "SUPPLY ROOM" },   // px≈(618,623)
        { x: -590, y: -900, label: "COPIER ROOM" },   // px≈(304,672)
        { x:   55, y: -490, label: "RECEPTION" },     // px≈(486,547)
        { x: 1110, y:  200, label: "GARAGE" },        // px≈(718,404)
        { x: -900, y:  205, label: "SIDE HALL" },     // px≈(228,404)
        { x:  400, y: -100, label: "MEETING ROOM" },  // px≈(545,477)

        // Spawns
        { x: 1395, y:  800, label: "CT SPAWN" },      // px≈(788,258)
        { x:-1195, y:-1595, label: "T SPAWN" },       // px≈(155,840)
    ],

    "cs_italy": [
        // Hostages
        { x: -500, y: 1490, label: "HOSTAGE A",       type: "site_a" },  // px≈(467,241)
        { x:  490, y:  800, label: "HOSTAGE B",       type: "site_b" },  // px≈(682,389)

        // Routes
        { x: -295, y:  385, label: "MARKET" },        // px≈(512,480)
        { x:   95, y: 1195, label: "APARTMENTS" },    // px≈(596,304)
        { x: -700, y:  795, label: "CT MID" },        // px≈(422,390)
        { x:  895, y:  490, label: "BALCONY" },       // px≈(770,457)
        { x:  305, y:   -5, label: "T ROAD" },        // px≈(641,564)
        { x: -100, y: -495, label: "ALLEY" },         // px≈(556,671)
        { x:  590, y: 1490, label: "WINE" },          // px≈(703,241)

        // Spawns
        { x: -890, y:-2195, label: "CT SPAWN" },      // px≈(384,1042) - top area
        { x:  195, y: 2195, label: "T SPAWN" },       // px≈(617, 86)
    ],

    // ── de_overpass ─────────────────────────────────────
    "de_overpass": [
        { x:  -2723, y:    476, label: "A SITE", type: "site_a" },  // px=(405,251)
        { x:   -927, y:    -16, label: "B SITE", type: "site_b" },  // px=(751,346)
        { x:  -2612, y:    719, label: "CT SPAWN" },  // px=(427,204)
        { x:  -1307, y:  -3002, label: "T SPAWN" },  // px=(678,920)
    ],

    // ── de_cache ─────────────────────────────────────
    "de_cache": [
        { x:   -350, y:   2237, label: "A SITE", type: "site_a" },  // px=(300,184)
        { x:   -169, y:  -1718, label: "B SITE", type: "site_b" },  // px=(333,903)
        { x:  -1538, y:    761, label: "CT SPAWN" },  // px=(84,453)
        { x:   2893, y:    -23, label: "T SPAWN" },  // px=(890,595)
        { x:     84, y:   2108, label: "NBK" },  // px=(379,208)
        { x:   -449, y:   1801, label: "Lamp" },  // px=(282,263)
        { x:   1892, y:    638, label: "T Truck" },  // px=(708,475)
        { x:   -831, y:    860, label: "Truck" },  // px=(213,435)
        { x:   -566, y:   1481, label: "New Box" },  // px=(261,322)
        { x:    889, y:    -64, label: "Garage" },  // px=(525,603)
        { x:    -38, y:    -86, label: "Sand Bags" },  // px=(357,607)
        { x:    -81, y:    420, label: "White Box" },  // px=(349,515)
        { x:    100, y:    150, label: "Mid" },  // px=(382,564)
        { x:    364, y:   -305, label: "Vents" },  // px=(430,646)
        { x:   1187, y:    220, label: "Red" },  // px=(579,551)
        { x:    898, y:   -315, label: "Dumpster" },  // px=(527,648)
        { x:    836, y:  -1102, label: "B Halls" },  // px=(516,791)
        { x:    196, y:   -643, label: "B Main" },  // px=(399,708)
        { x:    540, y:  -1356, label: "Sun Room" },  // px=(462,837)
        { x:   -287, y:  -1256, label: "Default" },  // px=(311,819)
        { x:   -365, y:  -1333, label: "Headshot" },  // px=(297,833)
        { x:   -245, y:   -375, label: "Checkers" },  // px=(319,659)
        { x:   -637, y:   -751, label: "Heaven" },  // px=(248,727)
        { x:   -978, y:   -938, label: "Tree / Hell" },  // px=(186,761)
        { x:   -721, y:    257, label: "Z / Connector" },  // px=(233,544)
        { x:    155, y:   2137, label: "Squeaky" },  // px=(392,202)
        { x:    809, y:  -1183, label: "Toxic" },  // px=(511,806)
        { x:   -421, y:   2194, label: "Quad" },  // px=(287,192)
        { x:     98, y:   1427, label: "Forklift" },  // px=(381,331)
        { x:   -150, y:   1311, label: "Balcony / Catwalk" },  // px=(336,353)
        { x:   -528, y:   1115, label: "EBox" },  // px=(268,388)
        { x:   -182, y:    519, label: "Highway" },  // px=(331,497)
        { x:    465, y:    713, label: "Cubby" },  // px=(448,461)
        { x:    215, y:    -87, label: "Roof" },  // px=(403,607)
        { x:   1747, y:   -897, label: "T Boxes" },  // px=(681,754)
        { x:     97, y:  -1012, label: "Pit" },  // px=(381,775)
        { x:    -85, y:   1014, label: "Ladder" },  // px=(348,407)
        { x:    713, y:   1362, label: "A Main" },  // px=(493,343)
        { x:    776, y:   1462, label: "Lockers" },  // px=(505,325)
        { x:    278, y:   1983, label: "Boost / Shroud" },  // px=(414,230)
        { x:    913, y:   1925, label: "A Long" },  // px=(530,241)
        { x:   1067, y:    674, label: "Outside A" },  // px=(558,468)
        { x:    753, y:    526, label: "Boost" },  // px=(501,495)
        { x:   -897, y:   -268, label: "CT Halls / Lane" },  // px=(201,640)
        { x:   -800, y:   -462, label: "Wood" },  // px=(218,675)
        { x:    458, y:   -674, label: "Boxes" },  // px=(447,713)
        { x:   -272, y:   -720, label: "Rafters" },  // px=(314,722)
        { x:    232, y:    485, label: "Ledge" },  // px=(406,503)
        { x:   -445, y:  -1529, label: "Generator" },  // px=(283,869)
        { x:   -354, y:   -417, label: "Dark" },  // px=(299,667)
    ],
};