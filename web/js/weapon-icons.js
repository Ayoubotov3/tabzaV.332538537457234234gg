export function getWeaponImgUrl(name) {
    if (!name) return "/icons/knife.svg";
    const w = name.toLowerCase();

    if (w.includes("ak-47")) return "/icons/ak47.svg";
    if (w.includes("aug")) return "/icons/aug.svg";
    if (w.includes("awp")) return "/icons/awp.svg";
    if (w.includes("ssg 08") || w.includes("scout")) return "/icons/ssg08.svg";
    if (w.includes("m4a1-s")) return "/icons/m4a1_silencer.svg";
    if (w.includes("m4a4") || w.includes("m4a1")) return "/icons/m4a1.svg";
    if (w.includes("famas")) return "/icons/famas.svg";
    if (w.includes("galil")) return "/icons/galilar.svg";
    if (w.includes("sg 553") || w.includes("sg556")) return "/icons/sg556.svg";
    if (w.includes("scar-20")) return "/icons/scar20.svg";
    if (w.includes("g3sg1")) return "/icons/g3sg1.svg";
    if (w.includes("mp7")) return "/icons/mp7.svg";
    if (w.includes("mp9")) return "/icons/mp9.svg";
    if (w.includes("mac-10")) return "/icons/mac10.svg";
    if (w.includes("p90")) return "/icons/p90.svg";
    if (w.includes("ump-45") || w.includes("ump")) return "/icons/ump45.svg";
    if (w.includes("mp5-sd") || w.includes("mp5")) return "/icons/mp5sd.svg";
    if (w.includes("pp-bizon") || w.includes("bizon")) return "/icons/bizon.svg";
    if (w.includes("m249")) return "/icons/m249.svg";
    if (w.includes("negev")) return "/icons/negev.svg";
    if (w.includes("xm1014")) return "/icons/xm1014.svg";
    if (w.includes("mag-7")) return "/icons/mag7.svg";
    if (w.includes("nova")) return "/icons/nova.svg";
    if (w.includes("sawed-off")) return "/icons/sawedoff.svg";
    if (w.includes("desert eagle") || w.includes("deagle")) return "/icons/deagle.svg";
    if (w.includes("glock")) return "/icons/glock.svg";
    if (w.includes("usp")) return "/icons/usp_silencer.svg";
    if (w.includes("p250")) return "/icons/p250.svg";
    if (w.includes("five-seven") || w.includes("5-7")) return "/icons/fiveseven.svg";
    if (w.includes("tec-9")) return "/icons/tec9.svg";
    if (w.includes("cz75")) return "/icons/cz75a.svg";
    if (w.includes("revolver") || w.includes("r8")) return "/icons/revolver.svg";
    if (w.includes("berettas") || w.includes("dual")) return "/icons/elite.svg";
    if (w.includes("p2000")) return "/icons/p2000.svg";
    if (w.includes("zeus") || w.includes("taser")) return "/icons/taser.svg";
    if (w.includes("c4")) return "/icons/c4.svg";
    if (w.includes("shield")) return "/icons/shield.svg";
    if (w.includes("flashbang") || w.includes("flash")) return "/icons/flashbang.svg";
    if (w.includes("he grenade") || w.includes("he")) return "/icons/hegrenade.svg";
    if (w.includes("smoke grenade") || w.includes("smoke")) return "/icons/smokegrenade.svg";
    if (w.includes("molotov")) return "/icons/molotov.svg";
    if (w.includes("incendiary")) return "/icons/incgrenade.svg";
    if (w.includes("decoy")) return "/icons/decoy.svg";
    if (w.includes("kit") || w.includes("defus") || w.includes("cutter")) return "/icons/defusekit.png";

    if (w.includes("bayonet")) return "/icons/bayonet.svg";
    if (w.includes("karambit")) return "/icons/knife_karambit.svg";
    if (w.includes("butterfly")) return "/icons/knife_butterfly.svg";
    if (w.includes("knife") || w.includes("dagger") || w.includes("blade")) return "/icons/knife.svg";

    return "/icons/ak47.svg";
}

export function wepAbbreviation(name) {
    const m = {
        "ak-47":"AK","m4a4":"M4","m4a1-s":"M4S","awp":"AWP","ssg 08":"SSG",
        "aug":"AUG","famas":"FAM","galil ar":"GAL","sg 553":"SG","scar-20":"SCR",
        "g3sg1":"G3","mp7":"MP7","mp9":"MP9","mac-10":"M10","p90":"P90",
        "ump-45":"UMP","mp5-sd":"MP5","pp-bizon":"BIZ","xm1014":"XM","mag-7":"MAG",
        "nova":"NOV","negev":"NEG","m249":"M49","desert eagle":"DE","glock-18":"GLK",
        "usp-s":"USP","p250":"P250","five-seven":"5-7","tec-9":"T9","cz75-auto":"CZ",
        "r8 revolver":"R8","dual berettas":"DB","flashbang":"FL","he grenade":"HE",
        "smoke grenade":"SM","molotov":"MOL","incendiary":"INC","decoy":"DEC","knife":"\u2014"
    };
    const low = name.toLowerCase();
    for (const [k, v] of Object.entries(m)) {
        if (low.includes(k)) return v;
    }
    return name.split(' ')[0];
}
