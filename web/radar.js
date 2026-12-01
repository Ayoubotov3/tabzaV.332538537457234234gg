import { MAP_CONFIGS, MAP_CALLOUTS, MATCH_COLORS, COLORS } from './js/constants.js';
import { getWeaponImgUrl } from './js/weapon-icons.js';

export class CS2RadarUI {
    constructor() {
        this.canvas = document.getElementById("radar-canvas");
        this.ctx = this.canvas.getContext("2d");

        this.currentData = null;
        this.interpolatedPlayers = {};
        this.mapImages = {};
        this.activeMap = "de_dust2";
        this.playerStates = new Map();
        this.recentKills = new Map();
        this._fpsCount = 0;
        this._audioUnlocked = false;
        this.unlockAudio = this.unlockAudio.bind(this);

        setInterval(() => {
            const el = document.getElementById("fps-counter");
            if (el) el.innerText = this._fpsCount;
            this._fpsCount = 0;
        }, 1000);

        this.zoom = 1.0;
        this.panX = 0;
        this.panY = 0;
        this.isDragging = false;
        this.dragStart = { x: 0, y: 0 };

        this.bombTimerValue = 0;
        this.bombTimerTimestamp = 0;
        this.bombDefuseTimerValue = 0;
        this.bombDefuseTimerTimestamp = 0;
        // Auto-calibrated configs for maps without a hardcoded MAP_CONFIGS entry
        this.dynamicConfigs = {};
        this._imgBBoxCache = {};
        // Maps whose radar.png is known-missing (404): retried after a short
        // backoff instead of on every frame, and cleared on a successful load.
        this._mapImgFailed = {};
        // Maps with a radar.png load currently in flight (single-flight guard).
        this._mapImgLoading = {};
        try {
            for (let i = 0; i < localStorage.length; i++) {
                const k = localStorage.key(i);
                if (k && k.startsWith("mapcfg:")) {
                    const cfg = JSON.parse(localStorage.getItem(k));
                    if (cfg && cfg.scale > 0) this.dynamicConfigs[k.slice(7)] = cfg;
                }
            }
        } catch (e) {}

        this.weaponImages = {};

        this.roundStartTime = 0;
        this.matchActive = false;

        this.inspectedPlayerIdx = null;
        this._autoSpecIdx = null;
        this.dragDistance = 0;

        this.settings = {
            zoom: 1.0,
            dotSize: 1.2,
            showCones: true,
            showHealthRings: true,
            showNames: true,
            enemiesOnly: false,
            colorMode: "team",
            showDistanceLine: true,
            showBombRadius: true,
            showStatusHalos: true,
            showActiveGrenades: true,
            showTargetLine: true,
            showGhostTrails: false,
            showDeathMarkers: true,
            showDroppedWeapons: true,
            showHighlightAlert: true,
            showAudioAlerts: false,
            showEconomyWidget: true,
            showClutchAlert: true,
            showCallouts: true
        };

        this.loadSettings();
        this.highlightedPlayerName = localStorage.getItem("hydra-highlighted-player") || null;

        this.init();
    }

    loadSettings() {
        try {
            const raw = localStorage.getItem("hydra-settings");
            if (raw) {
                const saved = JSON.parse(raw);
                Object.assign(this.settings, saved);
            }
        } catch (e) {}
    }

    saveSettings() {
        try {
            localStorage.setItem("hydra-settings", JSON.stringify(this.settings));
        } catch (e) {}
    }

    applySettingsToControls() {
        const setChk = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.checked = !!val;
        };
        setChk("setting-zoom", null);
        const z = document.getElementById("setting-zoom");
        if (z) z.value = this.settings.zoom;
        const zt = document.getElementById("val-zoom");
        if (zt) zt.innerText = `${this.settings.zoom.toFixed(1)}x`;
        const ds = document.getElementById("setting-dot-size");
        if (ds) ds.value = this.settings.dotSize;
        const dv = document.getElementById("val-dot-size");
        if (dv) dv.innerText = `${this.settings.dotSize.toFixed(1)}x`;
        setChk("setting-view-cones", this.settings.showCones);
        setChk("setting-health-rings", this.settings.showHealthRings);
        setChk("setting-player-names", this.settings.showNames);
        setChk("setting-enemies-only", this.settings.enemiesOnly);
        setChk("setting-distance-line", this.settings.showDistanceLine);
        setChk("setting-bomb-radius", this.settings.showBombRadius);
        setChk("setting-status-halos", this.settings.showStatusHalos);
        setChk("setting-active-grenades", this.settings.showActiveGrenades);
        setChk("setting-target-line", this.settings.showTargetLine);
        setChk("setting-ghost-trails", this.settings.showGhostTrails);
        setChk("setting-death-markers", this.settings.showDeathMarkers);
        setChk("setting-show-dropped-weapons", this.settings.showDroppedWeapons);
        setChk("setting-highlight-alert", this.settings.showHighlightAlert);
        setChk("setting-audio-alerts", this.settings.showAudioAlerts);
        setChk("setting-economy-widget", this.settings.showEconomyWidget);
        setChk("setting-clutch-alert", this.settings.showClutchAlert);
        setChk("setting-callouts", this.settings.showCallouts);
        const cm = document.getElementById("setting-color-mode");
        if (cm) cm.value = this.settings.colorMode;
        this.zoom = this.settings.zoom;
    }

    init() {
        try { this.preloadMapImages(); } catch (e) { console.error(e); }
        try { this.setupEventListeners(); } catch (e) { console.error(e); }
        try { this.applySettingsToControls(); } catch (e) { console.error(e); }
        try { this.connectStream(); } catch (e) { console.error(e); }
        try { this.startPollingFallback(); } catch (e) { console.error(e); }
        
        // Always start render loop
        requestAnimationFrame((t) => this.renderLoop(t));
    }

    preloadMapImages() {
        if (!this._mapImgLoading) this._mapImgLoading = {};
        Object.keys(MAP_CONFIGS).forEach(mapName => {
            const img = new Image();
            img.onload = () => { this.mapImages[mapName] = img; };
            // Don't stamp a failure here: this is just a warm-up. If it errors,
            // leave the entry alone so ensureMapImage() can retry on demand
            // instead of us permanently nulling a map that may just be slow.
            img.onerror = () => {
                if (this.mapImages[mapName] === undefined) this.mapImages[mapName] = null;
            };
            img.src = `/maps/${mapName}/radar.png`;
        });
    }

    setupEventListeners() {
        if (!this.canvas) return;

        // Audio can only start after a user gesture (Chrome autoplay policy)
        window.addEventListener("pointerdown", this.unlockAudio);
        window.addEventListener("keydown", this.unlockAudio);
        window.addEventListener("touchstart", this.unlockAudio);

        this.canvas.addEventListener("wheel", (e) => {
            e.preventDefault();
            const zf = e.deltaY < 0 ? 1.03 : 0.97;
            this.zoom = Math.min(Math.max(this.zoom * zf, 0.5), 2.5);
            const zt = document.getElementById("val-zoom");
            if (zt) zt.innerText = `${this.zoom.toFixed(1)}x`;
            const zs = document.getElementById("setting-zoom");
            if (zs) zs.value = this.zoom;
            const ozs = document.getElementById("zoom-slider");
            if (ozs) ozs.value = this.zoom;
            const ozt = document.getElementById("zoom-val");
            if (ozt) ozt.innerText = `${this.zoom.toFixed(1)}x`;
        });

        this.canvas.addEventListener("mousedown", (e) => {
            this.isDragging = true;
            this.dragStart = { x: e.clientX - this.panX, y: e.clientY - this.panY };
        });

        window.addEventListener("mousemove", (e) => {
            if (this.isDragging) {
                this.panX = e.clientX - this.dragStart.x;
                this.panY = e.clientY - this.dragStart.y;
            }
        });

        window.addEventListener("mouseup", () => { this.isDragging = false; });

        this.canvas.addEventListener("mousemove", (e) => this.updateCalloutTooltip(e));
        this.canvas.addEventListener("mouseleave", () => {
            const tip = document.getElementById("callout-tooltip");
            if (tip) tip.style.display = "none";
        });

        document.getElementById("zoom-in-btn")?.addEventListener("click", () => {
            this.zoom = Math.min(this.zoom + 0.2, 4.0);
            const zs = document.getElementById("setting-zoom");
            if (zs) zs.value = this.zoom;
            const zt = document.getElementById("val-zoom");
            if (zt) zt.innerText = `${this.zoom.toFixed(1)}x`;
        });

        document.getElementById("zoom-out-btn")?.addEventListener("click", () => {
            this.zoom = Math.max(this.zoom - 0.2, 0.5);
            const zs = document.getElementById("setting-zoom");
            if (zs) zs.value = this.zoom;
            const zt = document.getElementById("val-zoom");
            if (zt) zt.innerText = `${this.zoom.toFixed(1)}x`;
        });

        document.getElementById("reset-view-btn")?.addEventListener("click", () => {
            this.zoom = 1.0;
            this.panX = 0;
            this.panY = 0;
            const zs = document.getElementById("setting-zoom");
            if (zs) zs.value = 1.0;
            const zt = document.getElementById("val-zoom");
            if (zt) zt.innerText = "1.0x";
        });

        document.getElementById("settings-toggle-btn")?.addEventListener("click", () => {
            document.getElementById("settings-panel")?.classList.add("open");
            document.getElementById("settings-overlay")?.classList.add("open");
        });

        document.getElementById("close-settings-btn")?.addEventListener("click", () => {
            document.getElementById("settings-panel")?.classList.remove("open");
            document.getElementById("settings-overlay")?.classList.remove("open");
        });

        document.getElementById("settings-overlay")?.addEventListener("click", () => {
            document.getElementById("settings-panel")?.classList.remove("open");
            document.getElementById("settings-overlay")?.classList.remove("open");
        });

        const toggleDemo = () => fetch("/api/toggle_demo", { method: "POST" });
        document.getElementById("toggle-demo-btn")?.addEventListener("click", toggleDemo);
        document.getElementById("demo-start-btn")?.addEventListener("click", toggleDemo);

        document.getElementById("setting-zoom")?.addEventListener("input", (e) => {
            this.zoom = parseFloat(e.target.value);
            const zt = document.getElementById("val-zoom");
            if (zt) zt.innerText = `${this.zoom.toFixed(1)}x`;
            this.settings.zoom = this.zoom;
            this.saveSettings();
        });

        document.getElementById("setting-dot-size")?.addEventListener("input", (e) => {
            this.settings.dotSize = parseFloat(e.target.value);
            const dv = document.getElementById("val-dot-size");
            if (dv) dv.innerText = `${this.settings.dotSize.toFixed(1)}x`;
            this.saveSettings();
        });

        const bindToggle = (id, key) => {
            const el = document.getElementById(id);
            if (el) el.addEventListener("change", (e) => {
                this.settings[key] = e.target.checked;
                this.saveSettings();
            });
        };
        bindToggle("setting-view-cones", "showCones");
        bindToggle("setting-health-rings", "showHealthRings");
        bindToggle("setting-player-names", "showNames");
        bindToggle("setting-enemies-only", "enemiesOnly");
        bindToggle("setting-distance-line", "showDistanceLine");
        bindToggle("setting-bomb-radius", "showBombRadius");
        bindToggle("setting-status-halos", "showStatusHalos");
        bindToggle("setting-active-grenades", "showActiveGrenades");
        bindToggle("setting-target-line", "showTargetLine");
        bindToggle("setting-ghost-trails", "showGhostTrails");
        bindToggle("setting-death-markers", "showDeathMarkers");
        bindToggle("setting-show-dropped-weapons", "showDroppedWeapons");
        bindToggle("setting-highlight-alert", "showHighlightAlert");
        bindToggle("setting-audio-alerts", "showAudioAlerts");
        bindToggle("setting-economy-widget", "showEconomyWidget");
        bindToggle("setting-clutch-alert", "showClutchAlert");
        bindToggle("setting-callouts", "showCallouts");

        document.getElementById("setting-color-mode")?.addEventListener("change", (e) => {
            this.settings.colorMode = e.target.value;
            this.saveSettings();
        });

        // Roster click listener to inspect player
        const handleHighlightBtn = (e) => {
            const hlBtn = e.target.closest(".card-highlight-btn");
            if (hlBtn) {
                e.preventDefault();
                e.stopPropagation();
                const name = hlBtn.getAttribute("data-highlight-name");
                if (name) this.toggleHighlight(name);
                return true;
            }
            return false;
        };

        const handleRosterClick = (e) => {
            if (e.target.closest(".card-highlight-btn")) return;
            const card = e.target.closest(".player-card");
            if (card) {
                const idxStr = card.getAttribute("data-player-idx");
                if (idxStr) {
                    const idx = parseInt(idxStr, 10);
                    this._autoSpecIdx = null;
                    this.inspectPlayer(idx);
                }
            }
        };

        // Toggle highlight on mousedown so it works even though the roster DOM is
        // re-rendered at ~60Hz (a click event often never fires on the button).
        const handleRosterMouseDown = (e) => {
            if (e.button !== 0) return;
            if (handleHighlightBtn(e)) return;
        };

        const ctPanel = document.getElementById("ct-roster");
        const tPanel = document.getElementById("t-roster");
        if (ctPanel) {
            ctPanel.addEventListener("click", handleRosterClick);
            ctPanel.addEventListener("mousedown", handleRosterMouseDown);
        }
        if (tPanel) {
            tPanel.addEventListener("click", handleRosterClick);
            tPanel.addEventListener("mousedown", handleRosterMouseDown);
        }

        // Clicking the nearest-enemy card jumps the inspection to that player
        const nearestBox = document.getElementById("nearest-card");
        if (nearestBox) {
            nearestBox.addEventListener("click", (e) => {
                if (e.target.closest(".card-highlight-btn")) return;
                const card = e.target.closest(".player-card");
                if (card) {
                    const idxStr = card.getAttribute("data-player-idx");
                    if (idxStr) {
                        this._autoSpecIdx = null;
                        this.inspectPlayer(parseInt(idxStr, 10));
                    }
                }
            });
            nearestBox.addEventListener("mousedown", handleRosterMouseDown);
        }

        // Fall back to animated background if the gameplay video can't load
        const bgVideo = document.getElementById("bg-video");
        if (bgVideo) {
            bgVideo.addEventListener("error", () => bgVideo.classList.add("video-failed"));
        }

        // Canvas click handler to inspect player on map
        let clickStartPos = { x: 0, y: 0 };
        this.canvas.addEventListener("mousedown", (e) => {
            clickStartPos = { x: e.clientX, y: e.clientY };
        });

        this.canvas.addEventListener("click", (e) => {
            const moveDist = Math.hypot(e.clientX - clickStartPos.x, e.clientY - clickStartPos.y);
            if (moveDist > 6) return; // Skip if user was dragging

            if (!this.currentData || !this.currentData.m_players) return;
            const mapName = this.activeMap || "de_dust2";
            const mapCfg = this.getActiveMapConfig(this.currentData) || MAP_CONFIGS["de_dust2"];

            const rect = this.canvas.getBoundingClientRect();
            const clickX = e.clientX - rect.left;
            const clickY = e.clientY - rect.top;

            // Convert CSS click position to 1024 virtual canvas space
            const normX = clickX / rect.width;
            const normY = clickY / rect.height;

            const unscaledX = ((normX * 1024) - (512 + this.panX)) / this.zoom + 512;
            const unscaledY = ((normY * 1024) - (512 + this.panY)) / this.zoom + 512;

            let closestPlayer = null;
            // Generous hit radius (70px in 1024 space = ~25px on screen) for easy clicking on small windows
            let minDist = 70;

            this.currentData.m_players.forEach(p => {
                if (p.m_is_dead) return;
                const rx = (p.m_position.x - mapCfg.x) / mapCfg.scale;
                const ry = (mapCfg.y - p.m_position.y) / mapCfg.scale;
                const dist = Math.hypot(rx - unscaledX, ry - unscaledY);
                if (dist < minDist) {
                    minDist = dist;
                    closestPlayer = p;
                }
            });

            if (closestPlayer) {
                this._autoSpecIdx = null;
                this.inspectPlayer(closestPlayer.m_idx);
            }
        });

        // Close spectator card handler (hides card UI while maintaining spectate selection on map)
        const specClose = document.getElementById("spec-close-btn");
        if (specClose) {
            specClose.addEventListener("click", () => {
                this.hideInspectionCardUI();
            });
        }
    }

    inspectPlayer(idx) {
        if (this.inspectedPlayerIdx === idx) {
            // Toggle off if clicking same player twice
            this.clearPlayerInspection();
            return;
        }
        this.inspectedPlayerIdx = idx;
        this.cardHiddenByUser = false;
        const cardOverlay = document.getElementById("spectator-card");
        if (cardOverlay) cardOverlay.style.display = "block";
        if (this.currentData) this.updateInspectionCard(this.currentData);
    }

    hideInspectionCardUI() {
        this.cardHiddenByUser = true;
        const cardOverlay = document.getElementById("spectator-card");
        if (cardOverlay) cardOverlay.style.display = "none";
        const nearestBox = document.getElementById("nearest-card");
        if (nearestBox) nearestBox.style.display = "none";
    }

    clearPlayerInspection() {
        this.inspectedPlayerIdx = null;
        this.cardHiddenByUser = false;
        const cardOverlay = document.getElementById("spectator-card");
        if (cardOverlay) cardOverlay.style.display = "none";
        const nearestBox = document.getElementById("nearest-card");
        if (nearestBox) nearestBox.style.display = "none";
        this.updateScoreboard(this.currentData);
    }

    toggleHighlight(name) {
        if (!name) return;
        if (this.highlightedPlayerName === name) {
            this.highlightedPlayerName = null;
        } else {
            this.highlightedPlayerName = name;
        }
        try {
            localStorage.setItem("hydra-highlighted-player", this.highlightedPlayerName || "");
        } catch (e) {}
        if (this.currentData) this.updateScoreboard(this.currentData);
    }

    updateInspectionCard(data) {
        if (!this.inspectedPlayerIdx || !data || !data.m_players) {
            const cardOverlay = document.getElementById("spectator-card");
            if (cardOverlay) cardOverlay.style.display = "none";
            return;
        }

        const p = data.m_players.find(x => x.m_idx === this.inspectedPlayerIdx);
        if (!p) {
            this.clearPlayerInspection();
            return;
        }

        const cardOverlay = document.getElementById("spectator-card");
        if (cardOverlay && !this.cardHiddenByUser) cardOverlay.style.display = "block";

        const nameEl = document.getElementById("spec-name");
        const teamEl = document.getElementById("spec-team");
        const dotEl = document.getElementById("spec-color-dot");
        const kdaEl = document.getElementById("spec-kda");
        const hsEl = document.getElementById("spec-hs");
        const hpEl = document.getElementById("spec-hp");
        const activeWepEl = document.getElementById("spec-active-wep");
        const utilIconsEl = document.getElementById("spec-utility-icons");
        const targetInfoEl = document.getElementById("spec-target-text");

        const isCT = p.m_team === 3;
        const playerColor = p.m_has_bomb ? "#eab308" : (MATCH_COLORS[p.m_color % MATCH_COLORS.length] || (isCT ? "#2b7aff" : "#ff4b4b"));

        if (nameEl) nameEl.innerText = p.m_name || "Unknown";
        if (teamEl) {
            teamEl.innerText = isCT ? "CT" : "T";
            teamEl.style.color = isCT ? "var(--ct)" : "var(--t)";
            teamEl.style.background = isCT ? "rgba(43,122,255,0.15)" : "rgba(255,75,75,0.15)";
        }
        if (dotEl) {
            dotEl.style.background = playerColor;
            dotEl.style.boxShadow = `0 0 8px ${playerColor}`;
        }
        if (kdaEl) kdaEl.innerText = `${p.m_kills || 0} / ${p.m_deaths || 0} / ${p.m_assists || 0}`;
        if (hsEl) hsEl.innerText = `${typeof p.m_headshot_pct === "number" ? p.m_headshot_pct : 0}%`;
        if (hpEl) hpEl.innerText = p.m_is_dead ? "DEAD" : `${p.m_health || 0} HP`;
        const hpFill = document.getElementById("spec-hp-fill");
        if (hpFill) {
            const hp = p.m_is_dead ? 0 : (p.m_health || 0);
            hpFill.style.width = `${Math.max(0, Math.min(100, hp))}%`;
            hpFill.style.background = hp >= 70 ? COLORS.good : hp >= 40 ? COLORS.caution : hp >= 20 ? "#f97316" : COLORS.danger;
        }
        if (activeWepEl) {
            const wep = p.m_active_weapon || "Knife";
            activeWepEl.src = getWeaponImgUrl(wep);
            activeWepEl.alt = wep;
            activeWepEl.title = wep;
        }
        const armorEl = document.getElementById("spec-armor");
        const armorFill = document.getElementById("spec-armor-fill");
        const armor = p.m_is_dead ? 0 : (typeof p.m_armor === "number" ? p.m_armor : 0);
        if (armorEl) armorEl.innerText = `${armor}`;
        if (armorFill) {
            armorFill.style.width = `${Math.max(0, Math.min(100, armor))}%`;
            armorFill.style.background = "#3b82f6";
        }

        if (utilIconsEl) {
            const nades = (p.m_weapons || []).filter(w => /Flash|HE|Smoke|Molotov|Incendiary|Decoy/i.test(w));
            if (nades.length > 0) {
                utilIconsEl.innerHTML = nades.map(w => {
                    const iconUrl = getWeaponImgUrl(w);
                    return `<img src="${iconUrl}" class="spec-util-img" title="${this.esc(w)}" alt="${this.esc(w)}" />`;
                }).join("");
            } else {
                utilIconsEl.innerHTML = `<span style="font-size:10px;color:var(--text-muted)">No Grenades</span>`;
            }
        }

        if (targetInfoEl) {
            if (p.m_target_idx) {
                const targetEnemy = data.m_players.find(x => x.m_idx === p.m_target_idx);
                if (targetEnemy) {
                    targetInfoEl.innerText = `AIMING AT: ${targetEnemy.m_name.toUpperCase()}`;
                    targetInfoEl.parentElement.style.color = COLORS.warn;
                } else {
                    targetInfoEl.innerText = "FREE LOOKING";
                    targetInfoEl.parentElement.style.color = "#9ca3af";
                }
            } else {
                targetInfoEl.innerText = "FREE LOOKING";
                targetInfoEl.parentElement.style.color = "#9ca3af";
            }
        }

        this.updateNearestEnemyCard(p, data);
    }

    updateNearestEnemyCard(inspected, data) {
        const box = document.getElementById("nearest-card");
        if (!box) return;

        if (!inspected || !data || !data.m_players || inspected.m_is_disconnected) {
            box.style.display = "none";
            return;
        }

        let nearest = null;
        let minDistSq = Infinity;
        (data.m_players || []).forEach(e => {
            if (e.m_team === inspected.m_team) return;
            if (e.m_is_disconnected) return;
            if (e.m_is_dead) return;
            if (!e.m_position || !inspected.m_position) return;
            const dx = e.m_position.x - inspected.m_position.x;
            const dy = e.m_position.y - inspected.m_position.y;
            const d = dx * dx + dy * dy;
            if (d < minDistSq) { minDistSq = d; nearest = e; }
        });

        if (!nearest) {
            box.style.display = "none";
            return;
        }

        const distM = Math.sqrt(minDistSq) * 0.0254;
        const distText = distM >= 100 ? `${Math.round(distM)}m` : `${distM.toFixed(1)}m`;

        box.innerHTML = `
            <div class="nearest-header">
                <span class="nearest-title">
                    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 8v8M8 12h8"/></svg>
                    NEAREST ENEMY
                </span>
                <span class="nearest-dist">${distText}</span>
            </div>
            ${this.renderCard(nearest, nearest.m_team)}`;

        box.style.display = "block";
    }

    connectStream() {
        const badge = document.getElementById("status-badge");
        const st = document.getElementById("status-text");
        try {
            const sse = new EventSource("/api/stream");
            sse.onopen = () => {
                if (badge) badge.className = "status connected";
                if (st) st.innerText = "Live Stream";
            };
            sse.onmessage = (event) => {
                try {
                    this.lastDataTime = Date.now();
                    this.updateData(JSON.parse(event.data));
                } catch (err) {}
            };
            sse.onerror = () => {
                if (badge) badge.className = "status";
                if (st) st.innerText = "Connecting";
            };
        } catch (e) {}
    }

    startPollingFallback() {
        setInterval(() => {
            fetch("/api/radar")
                .then(r => r.json())
                .then(d => { this.lastDataTime = Date.now(); this.updateData(d); })
                .catch(() => {});
        }, 300);
    }

    updateData(data) {
        if (!data) return;
        this.currentData = data;

        const badge = document.getElementById("status-badge");
        const st = document.getElementById("status-text");

        if (data.m_is_demo) {
            if (badge) badge.className = "status demo";
            if (st) st.innerText = "Demo Mode";
        } else if (!data.m_connected) {
            if (badge) badge.className = "status offline";
            if (st) st.innerText = "CS2 Offline";
        } else if (!data.m_in_match) {
            if (badge) badge.className = "status";
            if (st) st.innerText = "In Lobby / Menu";
        } else {
            if (badge) badge.className = "status connected";
            if (st) st.innerText = "Live Match";
        }

        const serverMap = data.m_map || "de_dust2";
        this.maybeCalibrate(data);
        // Keep the REAL map name. Falling back to dust2 here drew the wrong
        // map (and misplaced every dot) on Train / Agency / workshop maps,
        // which is exactly what bot lobbies like to run.
        this.activeMap = serverMap;
        this.ensureMapImage(serverMap);

        const mapNameEl = document.getElementById("current-map-name");
        if (mapNameEl) mapNameEl.innerText = this.activeMap;
        const watermarkEl = document.getElementById("map-watermark");
        if (watermarkEl) watermarkEl.innerText = this.activeMap.toUpperCase();

        // ─── GHOST TRAIL HISTORY TRACKING ───
        if (data.m_players) {
            const localTeam = data.m_local_team || 3;
            if (!this.trailHistory) this.trailHistory = {};
            const nowTs = Date.now();
            data.m_players.forEach(p => {
                if (p.m_is_dead || p.m_is_disconnected) return;
                if (this.settings.enemiesOnly && p.m_team === localTeam && !p.m_is_local) return;
                const pKey = p.ctrl_ptr ? `id_${p.ctrl_ptr}` : (p.m_idx ? `idx_${p.m_idx}` : p.m_name);
                const key = `${p.m_team}:${pKey}`;
                const x = p.m_position?.x;
                const y = p.m_position?.y;
                if (typeof x !== "number" || typeof y !== "number") return;
                if (!this.trailHistory[key]) this.trailHistory[key] = [];
                const arr = this.trailHistory[key];
                const last = arr[arr.length - 1];
                if (!last || Math.hypot(x - last.x, y - last.y) > 8) {
                    arr.push({ x, y, t: nowTs });
                    if (arr.length > 240) arr.shift();
                } else {
                    last.t = nowTs;
                }
            });
            // Prune stale trails older than 15s
            for (const key in this.trailHistory) {
                this.trailHistory[key] = this.trailHistory[key].filter(pt => nowTs - pt.t < 15000);
                if (!this.trailHistory[key].length) delete this.trailHistory[key];
            }
        }

        if (data.m_bomb && data.m_bomb.m_planted) {
            if (!this._bombWasPlanted) {
                this._bombWasPlanted = true;
                this.playAudioAlert("bomb");
            }
            const raw = data.m_bomb.m_timer;
            const sanitized = (typeof raw === "number" && raw > 0 && raw <= 60) ? raw : 0;
            if (sanitized > 0) {
                const cur = this.getEffectiveBombTimer();
                if (this.bombTimerValue <= 0 || Math.abs(cur - sanitized) > 1.2) {
                    this.bombTimerValue = sanitized;
                    this.bombTimerTimestamp = performance.now();
                }
                if (sanitized <= 5 && this.settings.showAudioAlerts && Math.floor(sanitized) !== this._lastBombBeepSecond) {
                    this._lastBombBeepSecond = Math.floor(sanitized);
                    this.playAudioAlert("bombLow");
                }
            } else if (this.bombTimerValue <= 0) {
                this.bombTimerValue = 40.0;
                this.bombTimerTimestamp = performance.now();
            }

            if (data.m_bomb.m_defusing) {
                if (!this._bombWasDefusing) {
                    this._bombWasDefusing = true;
                    this.playAudioAlert("defuse");
                }
                const rd = data.m_bomb.m_defuse_timer;
                const ds = (typeof rd === "number" && rd > 0 && rd <= 10) ? rd : 0;
                if (ds > 0) {
                    const cd = this.getEffectiveDefuseTimer();
                    if (this.bombDefuseTimerValue <= 0 || Math.abs(cd - ds) > 1.0) {
                        this.bombDefuseTimerValue = ds;
                        this.bombDefuseTimerTimestamp = performance.now();
                    }
                } else if (this.bombDefuseTimerValue <= 0) {
                    const kitAware = (data.m_bomb.m_defuser_has_kit !== false) ? 5.0 : 10.0;
                    this.bombDefuseTimerValue = kitAware;
                    this.bombDefuseTimerTimestamp = performance.now();
                }
            } else {
                this.bombDefuseTimerValue = 0;
                this.bombDefuseTimerTimestamp = 0;
                this._bombWasDefusing = false;
            }
        } else {
            this.bombTimerValue = 0;
            this.bombTimerTimestamp = 0;
            this.bombDefuseTimerValue = 0;
            this.bombDefuseTimerTimestamp = 0;
            this._bombWasPlanted = false;
            this._bombWasDefusing = false;
            this._lastBombBeepSecond = null;
        }

        // ─── ENEMY PROXIMITY AUDIO ALERT ───
        if (this.settings.showAudioAlerts && data.m_players) {
            const localTeam = data.m_local_team || 3;
            let localPlayer = null;
            data.m_players.forEach(p => { if (p.m_is_local) localPlayer = p; });
            if (localPlayer && !localPlayer.m_is_dead && localPlayer.m_health > 0) {
                for (const p of data.m_players) {
                    if (p.m_team === localTeam || p.m_is_dead || p.m_health <= 0) continue;
                    if (!p.m_position || !localPlayer.m_position) continue;
                    const dx = p.m_position.x - localPlayer.m_position.x;
                    const dy = p.m_position.y - localPlayer.m_position.y;
                    if (Math.hypot(dx, dy) < 700) {
                        this.playAudioAlert("enemy");
                        break;
                    }
                }
            }
        }

        this.updateBombAlert(data);
        this.updateScoreboard(data);
        this.updateAutoSpectate(data);
        if (this.inspectedPlayerIdx) this.updateInspectionCard(data);

        // ─── KILL EVENT DETECTION SYSTEM ───
        if (data.m_in_match && data.m_players && data.m_players.length) {
            const now = Date.now();

            // Purge old kill entries (>15s)
            for (const [k, ts] of this.recentKills.entries()) {
                if (now - ts > 15000) this.recentKills.delete(k);
            }

            // Detect round reset / round start
            let aliveCount = 0;
            data.m_players.forEach(p => { if (p && !p.m_is_dead && p.m_health > 0) aliveCount++; });
            let prevAliveCount = 0;
            for (const st of this.playerStates.values()) {
                if (!st.isDead && st.health > 0) prevAliveCount++;
            }
            if (aliveCount >= 8 && prevAliveCount <= 2) {
                // Clear old state tracking on round start to prevent false re-triggers
                this.playerStates.clear();
            }

            const nextStates = new Map();
            const killEvents = [];

            data.m_players.forEach(p => {
                if (!p || !p.m_name || p.m_is_disconnected) return;
                const pKey = p.ctrl_ptr ? `id_${p.ctrl_ptr}` : (p.m_idx ? `idx_${p.m_idx}` : p.m_name);
                const prev = this.playerStates.get(pKey);
                const isNowDead = p.m_is_dead || p.m_health <= 0;
                const wasAlive = prev && !prev.isDead && prev.health > 0;

                if (wasAlive && isNowDead) {
                    const killKey = `${pKey}_d${p.m_deaths || 0}`;
                    if (!this.recentKills.has(killKey)) {
                        this.recentKills.set(killKey, now);

                        let killer = null;
                        let bestDist = Infinity;
                        const vx = prev.posX || 0;
                        const vy = prev.posY || 0;

                        // 1. Match killer by kill count increment
                        data.m_players.forEach(e => {
                            if (e.m_team === p.m_team) return;
                            const eKey = e.ctrl_ptr ? `id_${e.ctrl_ptr}` : (e.m_idx ? `idx_${e.m_idx}` : e.m_name);
                            const prevE = this.playerStates.get(eKey);
                            if (prevE && typeof e.m_kills === "number" && typeof prevE.kills === "number") {
                                if (e.m_kills > prevE.kills) {
                                    killer = e;
                                }
                            }
                        });

                        // 2. Fallback to nearest enemy if kill stats not incrementing
                        if (!killer) {
                            data.m_players.forEach(e => {
                                if (e.m_team === p.m_team || e.m_is_dead || e.m_health <= 0) return;
                                const dx = (e.m_position?.x || 0) - vx;
                                const dy = (e.m_position?.y || 0) - vy;
                                const d = dx * dx + dy * dy;
                                if (d < bestDist && d < 3000 * 3000) { bestDist = d; killer = e; }
                            });
                        }

                        // 3. Show the KILLER'S WEAPON (the weapon used to execute the kill)
                        let killerWep = "AK-47";
                        if (killer) {
                            const kKey = killer.ctrl_ptr ? `id_${killer.ctrl_ptr}` : (killer.m_idx ? `idx_${killer.m_idx}` : killer.m_name);
                            const prevK = this.playerStates.get(kKey);
                            killerWep = killer.m_active_weapon ||
                                (prevK && prevK.activeWeapon) ||
                                (killer.m_weapons && killer.m_weapons.find(w => !w.includes("Grenade") && w !== "Defuse Kit" && w !== "C4")) ||
                                "AK-47";
                        } else {
                            // Suicide / Fall / World damage: show victim's held weapon
                            killerWep = prev?.activeWeapon || p.m_active_weapon || "AK-47";
                        }

                        // 4. Headshot check
                        let isHs = false;
                        if (killer) {
                            const kKey = killer.ctrl_ptr ? `id_${killer.ctrl_ptr}` : (killer.m_idx ? `idx_${killer.m_idx}` : killer.m_name);
                            const prevK = this.playerStates.get(kKey);
                            if (prevK && typeof killer.m_headshots === "number" && typeof prevK.headshots === "number") {
                                isHs = killer.m_headshots > prevK.headshots;
                            } else {
                                isHs = p.m_is_headshot === true;
                            }
                        } else {
                            isHs = p.m_is_headshot === true;
                        }

                        killEvents.push({
                            victim: p,
                            killer: killer,
                            weapon: killerWep,
                            isHeadshot: isHs
                        });
                    }
                }

                nextStates.set(pKey, {
                    isDead: isNowDead,
                    health: p.m_health,
                    activeWeapon: p.m_active_weapon,
                    weapons: p.m_weapons,
                    team: p.m_team,
                    posX: p.m_position?.x || 0,
                    posY: p.m_position?.y || 0,
                    kills: p.m_kills || 0,
                    headshots: p.m_headshots || 0
                });
            });

            this.playerStates = nextStates;
            killEvents.forEach(k => this.showKillNotification(k));
        }
    }

    showKillNotification(kill) {
        const container = document.getElementById("killfeed-container");
        if (!container || !kill || !kill.victim) return;

        const banner = document.createElement("div");
        banner.className = "kill-banner";

        const victimTeamClass = kill.victim.m_team === 3 ? "ct" : "t";
        const victimName = kill.victim.m_name;
        const weaponName = kill.weapon || "AK-47";
        const killerName = kill.killer ? kill.killer.m_name : null;
        const killerTeamClass = kill.killer ? (kill.killer.m_team === 3 ? "ct" : "t") : "";

        const iconUrl = getWeaponImgUrl(weaponName);
        const assisterName = kill.assister ? kill.assister.m_name : null;

        const hsSvg = `<svg class="kill-hs-head-svg" viewBox="0 0 26 24" width="18" height="16" fill="none">
            <path d="M10 3C6.1 3 3 6.1 3 10c0 2.1.9 4 2.4 5.3V18c0 .8.6 1.5 1.4 1.5h4.4c.8 0 1.4-.7 1.4-1.5v-2.7C14.1 14 15 12.1 15 10c0-3.9-3.1-7-7-7z" fill="#ffffff"/>
            <circle cx="8.5" cy="8.5" r="1.6" fill="#6e2620"/>
            <path d="M14 8.5h6.5M18.5 6.5l2.5 2-2.5 2" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>`;

        let inner = "";
        if (killerName) {
            inner += `<span class="kill-killer ${killerTeamClass}">${this.esc(killerName)}</span>`;
            if (assisterName) {
                inner += `<span class="kill-assist">+ ${this.esc(assisterName)}</span>`;
            }
            if (iconUrl) {
                inner += `<div class="kill-weapon-box"><img class="kill-wep-img" src="${iconUrl}" alt=""></div>`;
            }
            if (kill.isHeadshot) {
                inner += hsSvg;
            }
            inner += `<span class="kill-victim ${victimTeamClass}">${this.esc(victimName)}</span>`;
        } else {
            if (iconUrl) {
                inner += `<div class="kill-weapon-box"><img class="kill-wep-img" src="${iconUrl}" alt=""></div>`;
            }
            inner += `<span class="kill-victim ${victimTeamClass}">${this.esc(victimName)}</span>`;
        }

        banner.innerHTML = inner;
        container.appendChild(banner);

        while (container.children.length > 4) {
            container.removeChild(container.firstChild);
        }

        setTimeout(() => {
            banner.classList.add("fade-out");
            setTimeout(() => {
                if (banner.parentNode) {
                    banner.parentNode.removeChild(banner);
                }
            }, 300);
        }, 4500);
    }

    // ─── DYNAMIC MAP CALIBRATION (community maps without hardcoded configs) ───
    // The backend reports observed world-coordinate bounds (m_map_bounds) built
    // from live player positions. We fit those bounds onto the visible area of
    // the map's radar.png to derive a MAP_CONFIGS-compatible {x, y, scale}.
    getMapConfig(name) {
        if (!name) return null;
        return MAP_CONFIGS[name] || this.dynamicConfigs[name] || null;
    }

    maybeCalibrate(data) {
        const name = data && data.m_map;
        const b = data && data.m_map_bounds;
        if (!name || !b || !b.n || b.n < 40) return;
        if (MAP_CONFIGS[name]) return;
        let cached = null;
        try {
            cached = JSON.parse(localStorage.getItem("mapcfg:" + name) || "null");
        } catch (e) { /* ignore */ }
        // Recompute once exploration coverage grew 1.5x since the last fit
        if (cached && this.dynamicConfigs[name] && b.n < (cached.n || 0) * 1.5) return;
        this.getMapImageBBox(name).then(bbox => {
            if (!bbox) return;
            const wW = b.max_x - b.min_x, wH = b.max_y - b.min_y;
            if (!(wW > 100 && wH > 100)) return;   // not enough coverage yet
            // MAP_CONFIGS.scale is world-units per pixel; pick the larger ratio
            // so the whole observed area lands inside the drawn map region.
            const scale = Math.max(wW / bbox.w, wH / bbox.h);
            const pcx = bbox.x + bbox.w / 2, pcy = bbox.y + bbox.h / 2;
            const wcx = b.min_x + wW / 2, wcy = b.min_y + wH / 2;
            const cfg = { x: wcx - pcx * scale, y: wcy + pcy * scale, scale: scale, n: b.n };
            this.dynamicConfigs[name] = cfg;
            try { localStorage.setItem("mapcfg:" + name, JSON.stringify(cfg)); } catch (e) { /* ignore */ }
        }).catch(() => {});
    }

    getMapImageBBox(name) {
        if (!this._imgBBoxCache) this._imgBBoxCache = {};
        if (this._imgBBoxCache[name]) return Promise.resolve(this._imgBBoxCache[name]);
        return new Promise((resolve, reject) => {
            const img = new Image();
            img.onload = () => {
                try {
                    // Analyse a downscaled copy for speed, then rescale results
                    const S = 256;
                    const c = document.createElement("canvas");
                    c.width = S; c.height = S;
                    const ctx = c.getContext("2d", { willReadFrequently: true });
                    ctx.clearRect(0, 0, S, S);
                    ctx.drawImage(img, 0, 0, S, S);
                    const d = ctx.getImageData(0, 0, S, S).data;
                    let x0 = S, y0 = S, x1 = -1, y1 = -1;
                    for (let y = 0; y < S; y++) {
                        for (let x = 0; x < S; x++) {
                            if (d[(y * S + x) * 4 + 3] > 8) {
                                if (x < x0) x0 = x;
                                if (y < y0) y0 = y;
                                if (x > x1) x1 = x;
                                if (y > y1) y1 = y;
                            }
                        }
                    }
                    if (x1 < 0) { resolve(null); return; }
                    const k = img.width / S;
                    const bbox = { x: x0 * k, y: y0 * k, w: (x1 - x0 + 1) * k, h: (y1 - y0 + 1) * k };
                    this._imgBBoxCache[name] = bbox;
                    resolve(bbox);
                } catch (e) { reject(e); }
            };
            img.onerror = () => reject(new Error("map image load failed"));
            img.src = `/maps/${name}/radar.png`;
        });
    }

    // Map image on demand: unknown/community maps are NOT preloaded, so kick
    // off a load the first time we see them (bot lobbies love workshop maps).
    //
    // The old version could leave the map background blank until the whole
    // script was restarted: (a) it couldn't tell "still loading" from "never
    // started" so it either spammed duplicate loads, and (b) a single transient
    // error stamped the map as failed for a full 60s. We now single-flight the
    // load and back off only briefly, so a re-join or map change self-heals.
    ensureMapImage(name) {
        if (!name) return;
        // Already have a loaded, usable image -> nothing to do.
        const existing = this.mapImages[name];
        if (existing && existing.complete && existing.naturalWidth > 0) return;
        // A load for this map is already in flight -> don't start another.
        if (!this._mapImgLoading) this._mapImgLoading = {};
        if (this._mapImgLoading[name]) return;
        // Short backoff after a genuine failure (not the old 60s lockout).
        const failedAt = this._mapImgFailed[name];
        if (failedAt && Date.now() - failedAt < 4000) return;
        this._mapImgLoading[name] = true;
        const img = new Image();
        img.onload = () => {
            delete this._mapImgLoading[name];
            delete this._mapImgFailed[name];
            this.mapImages[name] = img;
        };
        img.onerror = () => {
            delete this._mapImgLoading[name];
            this._mapImgFailed[name] = Date.now();
            // Only drop to the grid if we don't already have a good image.
            if (!this.mapImages[name] || !this.mapImages[name].naturalWidth) {
                this.mapImages[name] = null;
            }
        };
        img.src = `/maps/${name}/radar.png`;
    }

    // Derive a MAP_CONFIGS-style transform from observed world bounds so maps
    // without a hardcoded entry still place dots correctly (grid fallback
    // until the image-bbox calibration in maybeCalibrate() refines it).
    configFromBounds(b, span = 1024) {
        if (!b || !(b.n > 0)) return null;
        const wW = b.max_x - b.min_x, wH = b.max_y - b.min_y;
        const cx = (b.min_x + b.max_x) / 2, cy = (b.min_y + b.max_y) / 2;
        if (!(wW > 50 && wH > 50)) {
            // Tiny coverage (round just started): center with a default scale
            // so dots are at least visible instead of thrown across dust2.
            return { x: cx - 512 * 5.0, y: cy + 512 * 5.0, scale: 5.0 };
        }
        const scale = Math.max(wW, wH) / (span - 120);
        return { x: cx - 512 * scale, y: cy + 512 * scale, scale: scale };
    }

    getActiveMapConfig(data) {
        const name = (data && data.m_map) || this.activeMap || "de_dust2";
        const hard = this.getMapConfig(name);
        if (hard && hard.scale > 0) return hard;
        const fromBounds = this.configFromBounds(data && data.m_map_bounds);
        if (fromBounds) return fromBounds;
        return MAP_CONFIGS["de_dust2"];
    }

    drawMapGrid(w, h, mapName) {
        this.ctx.fillStyle = "#080d18";
        this.ctx.fillRect(0, 0, w, h);
        const step = 64;
        this.ctx.strokeStyle = "rgba(0,229,255,0.07)";
        this.ctx.lineWidth = 1;
        this.ctx.beginPath();
        for (let x = 0; x <= w; x += step) { this.ctx.moveTo(x, 0); this.ctx.lineTo(x, h); }
        for (let y = 0; y <= h; y += step) { this.ctx.moveTo(0, y); this.ctx.lineTo(w, y); }
        this.ctx.stroke();
        this.ctx.fillStyle = "rgba(136,145,168,0.85)";
        this.ctx.font = "bold 22px 'Inter', sans-serif";
        this.ctx.textAlign = "center";
        this.ctx.fillText((mapName || "unknown").toUpperCase(), w / 2, 44);
        this.ctx.font = "12px 'Inter', sans-serif";
        this.ctx.fillStyle = "rgba(136,145,168,0.6)";
        this.ctx.fillText("auto-calibrating from live positions…", w / 2, 66);
    }

    getEffectiveBombTimer() {
        if (this.bombTimerValue > 0 && this.bombTimerValue <= 600) {
            return Math.max(0, this.bombTimerValue - (performance.now() - this.bombTimerTimestamp) / 1000);
        }
        if (this.currentData && this.currentData.m_bomb && typeof this.currentData.m_bomb.m_timer === "number" && this.currentData.m_bomb.m_timer > 0) {
            return Math.max(0, this.currentData.m_bomb.m_timer);
        }
        return 40.0;
    }

    getEffectiveDefuseTimer() {
        if (this.bombDefuseTimerValue <= 0 || this.bombDefuseTimerValue > 60) return 0;
        return Math.max(0, this.bombDefuseTimerValue - (performance.now() - this.bombDefuseTimerTimestamp) / 1000);
    }

    formatBombTime(t) {
        if (typeof t !== "number" || !isFinite(t)) t = 0;
        t = Math.max(0, t);
        if (t >= 10) {
            const sec = Math.max(0, Math.floor(t));
            const mins = Math.floor(sec / 60);
            const secs = String(sec % 60).padStart(2, "0");
            return `${mins}:${secs}`;
        }
        return `${t.toFixed(1)}s`;
    }

    ensureAudio() {
        if (this.audioCtx) return true;
        try {
            const AC = window.AudioContext || window.webkitAudioContext;
            if (!AC) return false;
            this.audioCtx = new AC();
        } catch (e) { return false; }
        return true;
    }

    unlockAudio() {
        if (this._audioUnlocked) return;
        if (!this.ensureAudio()) return;
        const finish = () => {
            this._audioUnlocked = true;
            window.removeEventListener("pointerdown", this.unlockAudio);
            window.removeEventListener("keydown", this.unlockAudio);
            window.removeEventListener("touchstart", this.unlockAudio);
        };
        if (this.audioCtx.state === "suspended") {
            this.audioCtx.resume().then(finish).catch(() => {});
        } else {
            finish();
        }
    }

    beep(freq, dur, vol) {
        if (!this.settings.showAudioAlerts) return;
        if (!this._audioUnlocked) return;
        if (!this.ensureAudio()) return;
        try {
            const osc = this.audioCtx.createOscillator();
            const gain = this.audioCtx.createGain();
            const t0 = this.audioCtx.currentTime;
            osc.type = "square";
            osc.frequency.value = freq;
            gain.gain.setValueAtTime(vol || 0.15, t0);
            gain.gain.exponentialRampToValueAtTime(0.0001, t0 + (dur || 0.12));
            osc.connect(gain);
            gain.connect(this.audioCtx.destination);
            osc.start(t0);
            osc.stop(t0 + (dur || 0.12) + 0.02);
        } catch (e) {}
    }

    playAudioAlert(kind) {
        if (!this.settings.showAudioAlerts) return;
        const now = Date.now();
        if (kind === "bomb") {
            if (now - (this._lastAudioBomb || 0) < 30000) return;
            this._lastAudioBomb = now;
            this.beep(880, 0.25, 0.2);
            setTimeout(() => this.beep(880, 0.25, 0.2), 250);
        } else if (kind === "defuse") {
            if (now - (this._lastAudioDefuse || 0) < 5000) return;
            this._lastAudioDefuse = now;
            this.beep(1320, 0.15, 0.2);
            setTimeout(() => this.beep(1320, 0.15, 0.2), 180);
            setTimeout(() => this.beep(1320, 0.15, 0.2), 360);
        } else if (kind === "enemy") {
            if (now - (this._lastAudioEnemy || 0) < 2000) return;
            this._lastAudioEnemy = now;
            this.beep(620, 0.1, 0.12);
        } else if (kind === "bombLow") {
            if (now - (this._lastAudioBombLow || 0) < 1000) return;
            this._lastAudioBombLow = now;
            this.beep(1040, 0.08, 0.18);
        } else if (kind === "clutch") {
            if (now - (this._lastAudioClutch || 0) < 8000) return;
            this._lastAudioClutch = now;
            this.beep(660, 0.14, 0.18);
            setTimeout(() => this.beep(880, 0.14, 0.18), 150);
            setTimeout(() => this.beep(1320, 0.22, 0.18), 300);
        }
    }

    updateBombAlert(data) {
        const ba = document.getElementById("bomb-alert");
        if (!ba) return;
        this.updateDefuseDecision(data);

        // ── Show "PLANTING" alert in the bomb panel before the bomb is planted ──
        const planting = !!(data.m_players && data.m_players.find(p => p.m_is_planting));
        if (planting && !(data.m_bomb && data.m_bomb.m_planted)) {
            ba.classList.add("active");
            const siteEl = document.getElementById("bomb-site-text");
            const timerEl = document.getElementById("bomb-timer");
            const de = document.getElementById("defuse-timer");
            if (siteEl) siteEl.innerText = "PLANTING…";
            if (timerEl) timerEl.innerText = "";
            if (de) de.classList.remove("active");
            ba.classList.remove("defusing");
            return;
        }

        if (data.m_bomb && data.m_bomb.m_planted) {
            ba.classList.add("active");
            document.getElementById("bomb-site-text").innerText = `SITE ${data.m_bomb.m_bomb_site || "A"}`;
            let t = (typeof data.m_bomb.m_timer === "number" && data.m_bomb.m_timer > 0)
                ? data.m_bomb.m_timer
                : this.getEffectiveBombTimer();
            if (t <= 0) t = 40.0;

            const te = document.getElementById("bomb-timer");
            if (te) {
                te.innerText = this.formatBombTime(t);
            }

            const kitBadge = document.getElementById("defuse-kit-badge");
            const statusBadge = document.getElementById("defuse-status-badge");
            const de = document.getElementById("defuse-timer");

            if (data.m_bomb.m_defusing) {
                ba.classList.add("defusing");
                const dt = this.getEffectiveDefuseTimer();
                const rawDt = (typeof data.m_bomb.m_defuse_timer === "number" && data.m_bomb.m_defuse_timer > 0) ? data.m_bomb.m_defuse_timer : 0;

                if (de) {
                    de.classList.add("active");
                    de.innerText = dt > 0 ? `DEFUSING ${dt.toFixed(1)}s` : `DEFUSING ${rawDt.toFixed(1)}s`;
                }

                const hasKit = data.m_bomb.m_defuser_has_kit !== false;
                if (kitBadge) {
                    kitBadge.className = `defuse-kit-badge ${hasKit ? 'has-kit' : 'no-kit'}`;
                    kitBadge.innerHTML = hasKit ? `<img class="kit-icon" src="/icons/defusekit.png" alt="" /> KIT` : "NO KIT";
                    kitBadge.style.display = "inline-flex";
                }

                const canDefuse = data.m_bomb.m_can_defuse_in_time !== false;
                if (statusBadge) {
                    statusBadge.className = `defuse-status-badge ${canDefuse ? 'can-defuse' : 'no-time'}`;
                    statusBadge.innerText = canDefuse ? "CAN DEFUSE" : "NO TIME!";
                    statusBadge.style.display = "inline-flex";
                }
            } else {
                ba.classList.remove("defusing");
                if (de) de.classList.remove("active");
                if (kitBadge) kitBadge.style.display = "none";
                if (statusBadge) statusBadge.style.display = "none";
            }
        } else {
            ba.classList.remove("active", "defusing");
            const kitBadge = document.getElementById("defuse-kit-badge");
            const statusBadge = document.getElementById("defuse-status-badge");
            if (kitBadge) kitBadge.style.display = "none";
            if (statusBadge) statusBadge.style.display = "none";
        }
    }

    updateDefuseDecision(data) {
        const dd = document.getElementById("bomb-alert-decision");
        if (!dd) return;
        const hide = () => { dd.style.display = "none"; };
        if (!data || !data.m_bomb || !data.m_bomb.m_planted) { hide(); return; }
        const bomb = data.m_bomb;
        const players = data.m_players || [];
        if (!players.length) { hide(); return; }
        let bp = bomb.m_position;
        const defuser = players.find(p => p.m_is_defusing && !p.m_is_dead && p.m_position);
        if (defuser && (Math.abs(defuser.m_position.x || 0) >= 1 || Math.abs(defuser.m_position.y || 0) >= 1)) {
            bp = defuser.m_position;
        } else if ((!bp || (Math.abs(bp.x || 0) < 1 && Math.abs(bp.y || 0) < 1)) && this.currentMap) {
            const siteName = (bomb.m_bomb_site || "A").toUpperCase();
            const callouts = MAP_CALLOUTS[this.currentMap] || [];
            const siteCallout = callouts.find(c => (siteName === "A" ? c.type === "site_a" : c.type === "site_b"));
            if (siteCallout) bp = { x: siteCallout.x, y: siteCallout.y };
        }
        if (!players.length) { hide(); return; }

        // Same effective timer the bomb display uses (falls back so a brief
        // backend m_timer==0 at plant doesn't make the verdict say NO TIME)
        let bombRemaining = (typeof bomb.m_timer === "number" && bomb.m_timer > 0)
            ? bomb.m_timer
            : this.getEffectiveBombTimer();
        if (!(bombRemaining > 0)) bombRemaining = 40.0;

        // Bomb position is only trustworthy when it isn't the (0,0) fallback
        const bombPosOk = !!(bp && (bp.x || bp.y));
        const SPEED = 250;
        const distToBomb = (p) => {
            if (!bombPosOk || !p || !p.m_position) return NaN;
            const dx = (p.m_position.x || 0) - (bp.x || 0);
            const dy = (p.m_position.y || 0) - (bp.y || 0);
            return Math.hypot(dx, dy);
        };

        // Defuser candidate: local player if alive, else the nearest alive CT to
        // the bomb (sorted so we never pick a far player just because they are
        // first in the list).
        const aliveCT = players.filter(p => p.m_team === 3 && !p.m_is_dead && (p.m_health === undefined || p.m_health > 0) && (!p.m_position || bombPosOk));
        if (!aliveCT.length) { hide(); return; }
        const me = aliveCT.find(p => p.m_is_local) || aliveCT.slice().sort((a, b) => (distToBomb(a) || Infinity) - (distToBomb(b) || Infinity))[0];

        const hasKit = me.m_has_defuser === true || (Array.isArray(me.m_weapons) && me.m_weapons.some(w => /defus|kit|cutter/i.test(w)));
        const defuseTime = hasKit ? 5.0 : 10.0;

        // Reach time is only meaningful with valid positions; otherwise assume the
        // defuser is (or will be) at the bomb so we don't over-penalize them.
        const reachDist = distToBomb(me);
        const reachTime = isFinite(reachDist) ? reachDist / SPEED : 0;

        // Nearest alive enemy time to reach the bomb (valid bomb position only)
        let enemyReach = Infinity;
        if (bombPosOk) {
            for (const e of players) {
                if (e.m_team !== 2 || e.m_is_dead || !e.m_position) continue;
                if (e.m_health !== undefined && e.m_health <= 0) continue;
                const t = distToBomb(e) / SPEED;
                if (isFinite(t) && t < enemyReach) enemyReach = t;
            }
        }

        let status = "safe";
        let statusText = "SAFE";
        if (bomb.m_defusing) {
            // A defuse is already in progress: trust the backend's own verdict
            if (bomb.m_can_defuse_in_time === false) {
                status = "no-time";
                statusText = "NO TIME";
            }
        } else {
            const totalNeeded = reachTime + defuseTime;
            if (bombRemaining < totalNeeded) {
                status = "no-time";
                statusText = "NO TIME";
            } else if (enemyReach < totalNeeded) {
                status = "risky";
                statusText = "RISKY";
            }
        }

        const elReach = document.getElementById("dd-reach");
        const elDefuse = document.getElementById("dd-defuse");
        const elEnemy = document.getElementById("dd-enemy");
        const elStatus = document.getElementById("dd-status");
        if (elReach) elReach.innerText = isFinite(reachDist) ? `${reachTime.toFixed(1)}s` : "—";
        if (elDefuse) elDefuse.innerText = `${defuseTime.toFixed(0)}s`;
        if (elEnemy) elEnemy.innerText = enemyReach === Infinity ? "—" : `${enemyReach.toFixed(1)}s`;
        if (elStatus) {
            elStatus.innerText = statusText;
            elStatus.className = `dd-status ${status}`;
        }
        dd.style.display = "flex";
    }

    updateScoreboard(data) {
        const ctList = document.getElementById("ct-roster");
        const tList = document.getElementById("t-roster");
        const isMatchActive = !!(data && (data.m_in_match || (data.m_players && data.m_players.length > 0)));

        if (!isMatchActive) {
            const ctCount = document.getElementById("ct-count");
            const tCount = document.getElementById("t-count");
            if (ctCount) ctCount.innerText = "0";
            if (tCount) tCount.innerText = "0";
            if (ctList) ctList.innerHTML = `<div class="empty-state">Waiting for match...</div>`;
            if (tList) tList.innerHTML = `<div class="empty-state">Waiting for match...</div>`;
            this.updateScoreDisplay(null);
            return;
        }

        const players = data.m_players || [];
        const cts = players.filter(p => p.m_team === 3);
        const ts = players.filter(p => p.m_team === 2);

        const ctCount = document.getElementById("ct-count");
        const tCount = document.getElementById("t-count");
        if (ctCount) ctCount.innerText = cts.length;
        if (tCount) tCount.innerText = ts.length;

        if (ctList) {
            ctList.innerHTML = cts.length
                ? cts.map(p => this.renderCard(p, 3)).join("")
                : `<div class="empty-state">No CT players</div>`;
        }

        if (tList) {
            tList.innerHTML = ts.length
                ? ts.map(p => this.renderCard(p, 2)).join("")
                : `<div class="empty-state">No T players</div>`;
        }

        this.updateScoreDisplay(data);
    }

    updateScoreDisplay(data) {
        const sd = document.getElementById("score-display");
        if (!data || !data.m_in_match) {
            sd.style.display = "none";
            return;
        }
        sd.style.display = "flex";
        const players = data.m_players || [];
        const ctAlive = players.filter(p => p.m_team === 3 && !p.m_is_dead && p.m_health > 0).length;
        const tAlive = players.filter(p => p.m_team === 2 && !p.m_is_dead && p.m_health > 0).length;

        const ctScore = data.m_ct_score !== undefined ? data.m_ct_score : 0;
        const tScore = data.m_t_score !== undefined ? data.m_t_score : 0;

        const elCtScore = document.getElementById("score-ct");
        const elTScore = document.getElementById("score-t");
        const elCtAlive = document.getElementById("alive-ct");
        const elTAlive = document.getElementById("alive-t");

        if (elCtScore) elCtScore.innerText = ctScore;
        if (elTScore) elTScore.innerText = tScore;
        if (elCtAlive) elCtAlive.innerText = ctAlive;
        if (elTAlive) elTAlive.innerText = tAlive;

        this.updateEconomyWidget(data);

        this.updateClutchAlert(data);

        this.updateTimer(data);
        this.updateSpectating(data);
        this.updateRoundHistory(data);
    }

    updateRoundHistory(data) {
        const el = document.getElementById("round-history");
        if (!el) return;
        const hist = Array.isArray(data.m_round_history) ? data.m_round_history : [];
        if (!hist.length) { el.style.display = "none"; el.innerHTML = ""; return; }
        // Latest rounds first, capped so the strip never overflows the header
        const recent = hist.slice(-24).reverse();
        el.style.display = "flex";
        el.innerHTML = recent.map(r => {
            const key = String(r || "").toUpperCase();
            let cls = "";
            if (key === "CT") cls = "rh-ct";
            else if (key === "T") cls = "rh-t";
            else if (key === "BOMB") cls = "rh-bomb";
            else if (key === "DEF") cls = "rh-def";
            return `<span class="rh-dot ${cls}" title="${key}"></span>`;
        }).join("");
    }

    updateClutchAlert(data) {
        const el = document.getElementById("clutch-alert");
        if (!el) return;
        if (!this.settings.showClutchAlert || !data || !data.m_in_match || !data.m_players) {
            el.style.display = "none";
            return;
        }

        const localTeam = data.m_local_team || 3;
        let localAlive = false;
        let myAlive = 0;
        let enemyAlive = 0;
        data.m_players.forEach(p => {
            if (p.m_is_dead || p.m_health <= 0 || p.m_is_disconnected) return;
            if (p.m_is_local) localAlive = true;
            if (p.m_team === localTeam) myAlive++;
            else enemyAlive++;
        });

        const isClutch = localAlive && myAlive === 1 && enemyAlive >= 1;
        if (isClutch) {
            const text = `1v${Math.min(enemyAlive, 5)}`;
            const count = document.getElementById("clutch-count");
            if (count) count.innerText = text;
            el.style.display = "flex";
            if (!this._clutchWasActive) {
                this._clutchWasActive = true;
                this.playAudioAlert("clutch");
            }
        } else {
            el.style.display = "none";
            this._clutchWasActive = false;
        }
    }

    updateCalloutTooltip(e) {
        const tip = document.getElementById("callout-tooltip");
        if (!tip) return;
        const mapName = this.activeMap || "de_dust2";
        const mapCfg = this.getActiveMapConfig(this.currentData) || MAP_CONFIGS["de_dust2"];
        const callouts = MAP_CALLOUTS[mapName] || [];
        if (!callouts.length) {
            tip.style.display = "none";
            return;
        }

        const rect = this.canvas.getBoundingClientRect();
        const scaleX = this.canvas.width / rect.width;
        const scaleY = this.canvas.height / rect.height;
        const canvasX = (e.clientX - rect.left) * scaleX;
        const canvasY = (e.clientY - rect.top) * scaleY;
        const cw = this.canvas.width;
        const ch = this.canvas.height;
        const x = (canvasX - (cw / 2 + this.panX)) / this.zoom + cw / 2;
        const y = (canvasY - (ch / 2 + this.panY)) / this.zoom + ch / 2;

        let best = null;
        let bestDist = Infinity;
        callouts.forEach(c => {
            const cx = (c.x - mapCfg.x) / mapCfg.scale;
            const cy = (mapCfg.y - c.y) / mapCfg.scale;
            const d = Math.hypot(x - cx, y - cy);
            if (d < bestDist) { bestDist = d; best = c; }
        });

        if (best && bestDist < 80) {
            tip.innerText = best.label;
            tip.style.left = (e.clientX + 14) + "px";
            tip.style.top = (e.clientY + 14) + "px";
            tip.style.display = "block";
        } else {
            tip.style.display = "none";
        }
    }

    updateEconomyWidget(data) {
        const widget = document.getElementById("economy-widget");
        if (!widget) return;
        if (!this.settings.showEconomyWidget || !data || !data.m_in_match || !data.m_economy) {
            widget.style.display = "none";
            return;
        }
        widget.style.display = "block";
        const econ = data.m_economy;
        const ctMoney = document.getElementById("econ-ct-money");
        const ctStatus = document.getElementById("econ-ct-status");
        const tMoney = document.getElementById("econ-t-money");
        const tStatus = document.getElementById("econ-t-status");
        if (ctMoney) ctMoney.innerText = `$${econ.ct_total.toLocaleString()}`;
        if (ctStatus) ctStatus.innerText = econ.ct_status;
        if (tMoney) tMoney.innerText = `$${econ.t_total.toLocaleString()}`;
        if (tStatus) tStatus.innerText = econ.t_status;
    }

    updateTimer(data) {
        const timerEl = document.getElementById("hud-timer");
        if (!timerEl || !data || !data.m_in_match) return;

        // 1. Bomb Planted -> Red C4 Countdown (or Purple when Defusing)
        if (data.m_bomb && data.m_bomb.m_planted) {
            const t = this.getEffectiveBombTimer();
            timerEl.innerText = this.formatBombTime(t);
            if (data.m_bomb.m_defusing) {
                timerEl.style.color = "#c084fc";
                timerEl.style.textShadow = "0 0 12px rgba(168,85,247,0.9)";
            } else {
                timerEl.style.color = COLORS.danger;
                timerEl.style.textShadow = "0 0 10px rgba(239,68,68,0.7)";
            }
            return;
        }

        // 2. Real CS2 Match Round / Freeze Timer from Memory
        if (typeof data.m_round_timer === "number" && data.m_round_timer >= 0) {
            const phasePill = document.getElementById("round-phase-pill");
            const phaseText = document.getElementById("round-phase-text");

            // Warmup: no meaningful countdown — show a phase badge instead
            if (data.m_is_warmup) {
                timerEl.innerText = "∞";
                timerEl.style.color = "#ffd166";
                timerEl.style.textShadow = "0 0 8px rgba(255,209,102,0.5)";
                if (phasePill && phaseText) {
                    phasePill.style.display = "flex";
                    phasePill.classList.remove("overtime");
                    phaseText.innerText = "WARMUP";
                }
                return;
            }

            const sec = Math.floor(data.m_round_timer);
            const mins = Math.floor(sec / 60);
            const secs = String(sec % 60).padStart(2, "0");
            timerEl.innerText = `${mins}:${secs}`;

            if (phasePill && phaseText) {
                if (data.m_overtime > 0) {
                    phasePill.style.display = "flex";
                    phasePill.classList.add("overtime");
                    phaseText.innerText = `OT${data.m_overtime > 1 ? "+" + (data.m_overtime - 1) : ""}`;
                } else if (data.m_is_freeze) {
                    phasePill.style.display = "flex";
                    phasePill.classList.remove("overtime");
                    phaseText.innerText = "FREEZE";
                } else {
                    phasePill.style.display = "none";
                }
            }

            if (data.m_is_freeze) {
                timerEl.style.color = COLORS.accent; // Freeze time cyan accent
                timerEl.style.textShadow = "0 0 8px rgba(0,229,255,0.5)";
            } else if (sec <= 10) {
                timerEl.style.color = COLORS.danger; // Final 10 seconds warning red
                timerEl.style.textShadow = "0 0 10px rgba(239,68,68,0.8)";
            } else {
                timerEl.style.color = "#ffffff"; // Normal live round white text
                timerEl.style.textShadow = "none";
            }
            return;
        }

        // Fallback: Default live text if timer paused/unpopulated
        timerEl.innerText = "LIVE";
        timerEl.style.color = "#ffffff";
        timerEl.style.textShadow = "none";
    }

    updateSpectating(data) {
        const pill = document.getElementById("spectating-pill");
        const txt = document.getElementById("spectating-text");
        if (!pill || !txt) return;

        if (!data || !data.m_in_match || !data.m_players) {
            pill.style.display = "none";
            return;
        }

        const local = data.m_players.find(p => p.m_is_local);
        const spectatedName = data.m_spectated_name || "";

        if (local && !local.m_is_dead && local.m_health > 0) {
            pill.style.display = "flex";
            txt.innerText = `Playing: ${local.m_name}`;
        } else if (spectatedName && spectatedName !== (local ? local.m_name : "")) {
            pill.style.display = "flex";
            txt.innerText = `Spectating: ${spectatedName}`;
        } else if (local) {
            pill.style.display = "flex";
            txt.innerText = `${local.m_name} (Dead)`;
        } else {
            pill.style.display = "none";
        }
    }

    updateAutoSpectate(data) {
        if (!data || !data.m_players) return;
        const local = data.m_players.find(p => p.m_is_local);
        const localDead = !local || local.m_is_dead || local.m_health <= 0;
        const specName = data.m_spectated_name || "";
        const spectated = data.m_players.find(p =>
            p.m_name === specName && !p.m_is_dead && p.m_health > 0 && !p.m_is_disconnected);

        if (spectated) {
            // Spectating a live teammate / player in game
            this._autoSpecIdx = spectated.m_idx;
            if (this.inspectedPlayerIdx !== spectated.m_idx) {
                this.inspectedPlayerIdx = spectated.m_idx;
            }
        } else if (local) {
            // Local player is alive or no spectated target found: auto-inspect local player
            if (this._autoSpecIdx !== null || !this.inspectedPlayerIdx) {
                this.inspectedPlayerIdx = local.m_idx;
            }
        }
    }

    renderCard(p, teamNum) {
        try {
            const isDisconnected = p.m_is_disconnected === true;
            const isDead = (p.m_is_dead || p.m_health <= 0) && !isDisconnected;
            const hpColor = isDisconnected ? "#6b7280" : isDead ? COLORS.danger : p.m_health > 50 ? COLORS.good : p.m_health > 25 ? COLORS.warn : COLORS.danger;
            const colorIdx = typeof p.m_color === "number" ? Math.abs(p.m_color) : 0;
            const dotColor = MATCH_COLORS[colorIdx % MATCH_COLORS.length] || (teamNum === 3 ? "#2b7aff" : "#ff4b4b");

            const isSpectated = !!(this.currentData && this.currentData.m_spectated_name && (this.currentData.m_spectated_name === p.m_name));

            const rawWeapons = Array.isArray(p.m_weapons) ? p.m_weapons : [];
            const weapons = rawWeapons.map(w => String(w || ""));
            const activeWeap = String(p.m_active_weapon || "");

            const isPrimaryGun = w => !!w && /AK-47|M4|AWP|SSG|AUG|FAMAS|Galil|MP[5-9]|P90|UMP|MAC|Bizon|XM|MAG|Nova|Negev|Scar|G3SG1|SG 553|Sawed|M249/i.test(w);
            const primary = weapons.find(isPrimaryGun) || (isPrimaryGun(activeWeap) ? activeWeap : null);

            const isSecondaryGun = w => !!w && /Desert Eagle|Deagle|Glock|USP|P250|Five-SeveN|5-7|Tec-9|Berettas|Dual|CZ75|Revolver|R8|P2000|Zeus/i.test(w);
            const secondary = weapons.find(w => isSecondaryGun(w) && w !== primary) || (isSecondaryGun(activeWeap) && activeWeap !== primary ? activeWeap : null);

            const meleeList = weapons.filter(w => /Knife|Bayonet|Karambit|Talon|Ursus|Navaja|Stiletto|Shadow Daggers|Paracord|Survival|Skeleton|Kukri|Butterfly|Classic/i.test(w));
            const melee = meleeList.length > 0 ? meleeList[0] : (activeWeap.toLowerCase().includes("knife") ? activeWeap : "Knife");
            const grenades = weapons.filter(w => /Flash|HE|Smoke|Molotov|Incendiary|Decoy/i.test(w));

            const isCT = (teamNum === 3 || p.m_team === 3);
            const hasDefuseKit = isCT && (p.m_has_defuser || weapons.some(w => /defus|kit|cutter/i.test(w)));
            const defuseKitItem = hasDefuseKit ? "Defuse Kit" : null;

            const renderWepIcon = (name, isDeadState) => {
                if (!name) return "";
                const act = name === activeWeap;
                const iconUrl = getWeaponImgUrl(name) || "";
                const style = isDeadState ? ' style="opacity:0.45;filter:grayscale(1)"' : '';
                return `<div class="card-wep-icon${act && !isDeadState ? ' active' : ''}" title="${this.esc(name)}"${style}><img src="${iconUrl}" class="card-wep-img" alt="${this.esc(name)}"/></div>`;
            };

            const guns = [primary, secondary].filter(Boolean);
            const bottomWeps = [melee, defuseKitItem, ...grenades].filter(Boolean);

            let wepHtml = "";
            if (isDisconnected) {
                wepHtml = `<div class="card-weps-row"><span class="card-wep-dead">DISCONNECTED</span></div>`;
            } else if (isDead) {
                wepHtml = `<div class="card-weps-row"><span class="card-wep-dead">DEAD</span></div>`;
            } else {
                if (guns.length) wepHtml += `<div class="card-weps-row">${guns.map(w => renderWepIcon(w, false)).join('')}</div>`;
                if (bottomWeps.length) wepHtml += `<div class="card-weps-row bottom">${bottomWeps.map(w => renderWepIcon(w, false)).join('')}</div>`;
            }

            const hasBomb = !!p.m_has_bomb;
            const flashed = !isDead && !isDisconnected && typeof p.m_flash_duration === "number" && p.m_flash_duration > 0.1;
            const activeGrenades = (this.currentData && this.currentData.m_grenades) || [];
            const smoked = !isDead && !isDisconnected && (p.m_is_smoked === true || this.isPlayerInSmoke(p, activeGrenades));

            const hpVal = Math.max(0, Math.min(100, p.m_health || 0));
            const armorVal = Math.max(0, Math.min(100, p.m_armor || 0));

            let playerColor = hasBomb ? "#eab308" : (MATCH_COLORS[colorIdx % MATCH_COLORS.length] || (teamNum === 3 ? "#2b7aff" : "#ff4b4b"));
            if (flashed || smoked) playerColor = "#ffffff";

            const isInspected = this.inspectedPlayerIdx === p.m_idx;
            const localTeam = (this.currentData && this.currentData.m_local_team) || 3;
            const isEnemy = p.m_team !== localTeam;
            const isHighlighted = this.highlightedPlayerName === p.m_name;

            return `<div class="player-card${isDead ? ' dead' : ''}${isDisconnected ? ' dead' : ''}${hasBomb ? ' bomb-carrier' : ''}${flashed ? ' is-flashed' : ''}${smoked ? ' is-smoked' : ''}${isSpectated ? ' is-spectated' : ''}${isInspected ? ' is-inspected' : ''}${isHighlighted ? ' is-highlighted' : ''}" data-player-idx="${p.m_idx}" style="--card-accent:${isDisconnected ? '#6b7280' : playerColor}">
                <div class="card-body">
                    <div class="card-top">
                        <div class="card-name-group">
                            <span class="card-color-dot" style="color:${(flashed || smoked) ? '#ffffff' : dotColor};background:${(flashed || smoked) ? '#ffffff' : dotColor}"></span>
                            <span class="card-player-name${isDead || isDisconnected ? ' dead-name' : ''}">${this.esc(p.m_name || "Player")}</span>
                            <div class="card-badges">
                                ${isEnemy ? `<button class="card-highlight-btn${isHighlighted ? ' active' : ''}" data-highlight-name="${this.esc(p.m_name)}" title="${isHighlighted ? 'Remove highlight' : 'Highlight enemy (persistent radar alert)'}">
                                    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/></svg>
                                </button>
                                ${isHighlighted ? '<span class="card-highlight-badge">!</span>' : ''}` : ''}
                                ${isSpectated ? '<span class="card-spectate-badge" title="Spectating"><svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.5" style="display:inline-block;vertical-align:-1px"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg></span>' : ''}
                                ${p.m_place ? `<span class="card-place">${this.esc(String(p.m_place))}</span>` : ''}
                                ${hasBomb ? '<span class="card-bomb-badge">' + (p.m_is_planting ? '⚠ PLANTING' : 'C4') + '</span>' : ''}
                                ${p.m_is_scoped ? '<span class="card-scope-badge">SCOPE</span>' : ''}
                                ${p.m_is_walking ? '<span class="card-walk-badge">SHIFT</span>' : ''}
                                ${flashed ? `<span class="card-flash">⚡ ${p.m_flash_duration.toFixed(1)}s</span>` : ''}
                                ${smoked ? `<span class="card-smoke">🌫️ SMOKE</span>` : ''}
                                ${isDisconnected ? '<span class="card-place" style="background:rgba(107,114,128,0.2);color:#9ca3af">DC</span>' : ''}
                            </div>
                        </div>
                        <span class="card-hp-num" style="color:${hpColor}">${isDead || isDisconnected ? '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.3"><circle cx="8" cy="8" r="6"/><path d="M5 5l6 6M11 5l-6 6"/></svg>' : hpVal}</span>
                    </div>
                    <div class="card-bars">
                        <div class="bar-bg"><div class="bar-fill" style="width:${hpVal}%;background:${hpColor}"></div></div>
                        ${armorVal > 0 ? `<div class="bar-bg"><div class="bar-fill" style="width:${armorVal}%;background:var(--ct)"></div></div>` : ''}
                    </div>
                    <div class="card-footer">
                        <span class="card-money">$${p.m_money || 0}${p.m_equipment_value ? ` <span class="card-equip">$${p.m_equipment_value}</span>` : ''}</span>
                        <div class="card-weapons">${wepHtml}</div>
                    </div>
                    <div class="card-stats-row">
                        ${p.m_ping ? `<span class="card-stat card-ping" title="Ping: ${p.m_ping}ms"><svg viewBox="0 0 24 24" width="9" height="9" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M5 12.55a11 11 0 0 1 14 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><circle cx="12" cy="20" r="1" fill="currentColor"/></svg>${p.m_ping}ms</span>` : ''}
                        ${!isDead && !isDisconnected && (p.m_clip || p.m_clip === 0) && p.m_clip > 0 ? `<span class="card-stat card-ammo" title="Ammo"><svg viewBox="0 0 24 24" width="9" height="9" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 7l12-3v16L3 17V7z"/><path d="M15 6l6-2v16l-6-2"/></svg>${p.m_clip}${p.m_reserve ? `/${p.m_reserve}` : ''}</span>` : ''}
                    </div>
                </div>
            </div>`;
        } catch (err) {
            console.error("Error rendering player card:", err, p);
            return `<div class="player-card" data-player-idx="${p.m_idx || 0}">
                <div class="card-body">
                    <div class="card-top">
                        <span class="card-player-name">${this.esc(p.m_name || "Player")}</span>
                        <span class="card-hp-num">${p.m_health || 0} HP</span>
                    </div>
                </div>
            </div>`;
        }
    }

    esc(s) {
        return (s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }

    renderLoop(timestamp) {
        requestAnimationFrame((t) => this.renderLoop(t));
        try {
            this._fpsCount++;
            if (this.canvas) {
                if (this.canvas.width !== 1024 || this.canvas.height !== 1024) {
                    this.canvas.width = 1024;
                    this.canvas.height = 1024;
                }
            }
            this.ctx.clearRect(0, 0, 1024, 1024);

            // Keep map camera locked/stationary at 0,0 so map background remains 100% visible
            this.panX = 0;
            this.panY = 0;

            this.ctx.save();
            this.ctx.translate(512 + this.panX, 512 + this.panY);
            this.ctx.scale(this.zoom, this.zoom);
            this.ctx.translate(-512, -512);

            const hasGame = this.currentData && (this.currentData.m_in_match || (this.currentData.m_players && this.currentData.m_players.length > 0) || (this.currentData.m_bomb && this.currentData.m_bomb.m_planted));

            if (hasGame) {
                this.setWaitingBackground(false);
                this.drawMapBackground();
                this.drawRadarEntities(this.currentData);
            } else {
                this.setWaitingBackground(true);
                this.drawWaitingOverlay();
            }

            this.ctx.restore();
        } catch (err) {}
    }

    setWaitingBackground(waiting) {
        if (this._waiting === waiting) return;
        this._waiting = waiting;
        const wrap = document.getElementById("canvas-wrapper");
        if (wrap) wrap.classList.toggle("radar-waiting", waiting);
        const layout = document.querySelector(".layout");
        if (layout) layout.classList.toggle("radar-waiting", waiting);
        const ctPanel = document.getElementById("panel-ct");
        const tPanel = document.getElementById("panel-t");
        if (ctPanel) ctPanel.style.display = waiting ? "none" : "";
        if (tPanel) tPanel.style.display = waiting ? "none" : "";
        const canvasControls = document.querySelector(".canvas-controls");
        if (canvasControls) canvasControls.style.display = waiting ? "none" : "";
        const video = document.getElementById("bg-video");
        if (video) {
            if (waiting) {
                const play = () => { video.play().catch(() => {}); };
                if (video.readyState >= 2) play();
                else video.addEventListener("loadeddata", play, { once: true });
            } else {
                video.pause();
            }
        }
    }

    drawWaitingOverlay() {
        const w = this.canvas.width;
        const h = this.canvas.height;
        const cx = w / 2;
        const cy = h / 2;

        // Vignette so the video fades into the edges for readability
        const vg = this.ctx.createRadialGradient(cx, cy, Math.min(w, h) * 0.2, cx, cy, Math.max(w, h) * 0.75);
        vg.addColorStop(0, "rgba(7, 9, 14, 0.35)");
        vg.addColorStop(0.6, "rgba(7, 9, 14, 0.55)");
        vg.addColorStop(1, "rgba(5, 7, 11, 0.9)");
        this.ctx.fillStyle = vg;
        this.ctx.fillRect(0, 0, w, h);

        const notConnected = !this.currentData || !this.currentData.m_connected;
        const now = performance.now() * 0.001;

        // Rotating radar sweep
        const sweep = now * 0.8;
        this.ctx.save();
        this.ctx.translate(cx, cy);
        this.ctx.beginPath();
        this.ctx.moveTo(0, 0);
        this.ctx.arc(0, 0, 58, sweep, sweep + 0.9);
        this.ctx.closePath();
        this.ctx.fillStyle = "rgba(0, 229, 255, 0.10)";
        this.ctx.fill();

        this.ctx.beginPath();
        this.ctx.arc(0, 0, 58, 0, Math.PI * 2);
        this.ctx.strokeStyle = "rgba(0, 229, 255, 0.3)";
        this.ctx.lineWidth = 1.5;
        this.ctx.stroke();

        this.ctx.beginPath();
        this.ctx.arc(0, 0, 58, 0, Math.PI * 2);
        this.ctx.strokeStyle = "rgba(0, 229, 255, 0.06)";
        this.ctx.lineWidth = 22;
        this.ctx.stroke();

        const pulse = 5 + Math.sin(now * 3) * 1.5;
        this.ctx.beginPath();
        this.ctx.arc(0, 0, pulse, 0, Math.PI * 2);
        this.ctx.fillStyle = "#00e5ff";
        this.ctx.shadowColor = "#00e5ff";
        this.ctx.shadowBlur = 18;
        this.ctx.fill();
        this.ctx.shadowBlur = 0;
        this.ctx.restore();

        const txt = notConnected ? "CS2 PROCESS NOT DETECTED" : "WAITING FOR MATCH";
        this.ctx.fillStyle = "#00e5ff";
        this.ctx.font = "bold 24px 'Inter', sans-serif";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.shadowColor = "rgba(0, 0, 0, 0.8)";
        this.ctx.shadowBlur = 12;
        this.ctx.fillText(txt, cx, cy + 108);
        this.ctx.shadowBlur = 0;

        this.ctx.fillStyle = "rgba(255, 255, 255, 0.55)";
        this.ctx.font = "13px 'Inter', sans-serif";
        this.ctx.fillText(
            notConnected
                ? "Launch Counter-Strike 2 to connect the radar."
                : "Join a Counter-Strike 2 match to see live radar.",
            cx, cy + 134);
    }

    drawMapBackground() {
        const w = this.canvas.width;
        const h = this.canvas.height;
        const mapName = this.activeMap || "de_dust2";
        const mapCfg = this.getActiveMapConfig(this.currentData) || MAP_CONFIGS["de_dust2"];

        // Only ever draw THIS map's image. If it hasn't loaded (unknown or
        // missing radar.png), draw a neutral grid instead of a wrong map.
        const mapImg = this.mapImages[mapName];
        if (mapImg && mapImg.complete && mapImg.naturalWidth > 0) {
            this.ctx.globalAlpha = 0.85;
            this.ctx.drawImage(mapImg, 0, 0, 1024, 1024);
            this.ctx.globalAlpha = 1.0;
        } else {
            this.drawMapGrid(w, h, mapName);
        }

        const callouts = MAP_CALLOUTS[mapName] || [];
        if (callouts.length > 0 && this.settings.showCallouts) {
            this.ctx.shadowBlur = 0;
            const nowT = performance.now() * 0.004;

            callouts.forEach(c => {
                const cx = (c.x - mapCfg.x) / mapCfg.scale;
                const cy = (mapCfg.y - c.y) / mapCfg.scale;
                const isSite = c.type === "site_a" || c.type === "site_b" || c.label.includes("SITE") || c.label.includes("HOSTAGE");

                if (isSite) {
                    const sc = c.type === "site_b" ? COLORS.warn : COLORS.danger;
                    const sg = c.type === "site_b" ? "rgba(245,158,11,0.1)" : "rgba(239,68,68,0.1)";
                    const pulse = 18 + Math.sin(nowT) * 3;

                    this.ctx.beginPath();
                    this.ctx.arc(cx, cy, pulse, 0, Math.PI * 2);
                    this.ctx.fillStyle = sg;
                    this.ctx.fill();
                    this.ctx.strokeStyle = sc + "66";
                    this.ctx.lineWidth = 1.5;
                    this.ctx.setLineDash([4, 4]);
                    this.ctx.stroke();
                    this.ctx.setLineDash([]);

                    const letter = c.label.includes("B") ? "B" : "A";
                    this.ctx.fillStyle = sc;
                    this.ctx.shadowColor = sc;
                    this.ctx.shadowBlur = 10;
                    this.ctx.beginPath();
                    this.ctx.roundRect(cx - 12, cy - 12, 24, 24, 6);
                    this.ctx.fill();
                    this.ctx.shadowBlur = 0;
                    this.ctx.strokeStyle = "#fff";
                    this.ctx.lineWidth = 1.5;
                    this.ctx.stroke();

                    this.ctx.fillStyle = "#fff";
                    this.ctx.font = "bold 14px 'Inter', sans-serif";
                    this.ctx.textAlign = "center";
                    this.ctx.textBaseline = "middle";
                    this.ctx.fillText(letter, cx, cy + 1);

                    this.ctx.fillStyle = "#fff";
                    this.ctx.font = "bold 11px 'Inter', sans-serif";
                    this.ctx.fillText(c.label, cx, cy + 24);
                } else {
                    // Styled callout pill: dark backing + bright label so it stays readable
                    // even on the busy map background (csnades.gg style).
                    this.ctx.font = "bold 11px 'Inter', sans-serif";
                    this.ctx.textAlign = "center";
                    this.ctx.textBaseline = "middle";
                    const tw = this.ctx.measureText(c.label).width;

                    this.ctx.fillStyle = "rgba(5, 8, 14, 0.62)";
                    this.ctx.beginPath();
                    this.ctx.roundRect(cx - tw / 2 - 5, cy - 8, tw + 10, 16, 4);
                    this.ctx.fill();
                    this.ctx.strokeStyle = "rgba(0, 229, 255, 0.45)";
                    this.ctx.lineWidth = 1;
                    this.ctx.stroke();

                    this.ctx.fillStyle = "#67e8f9";
                    this.ctx.fillText(c.label, cx, cy + 0.5);
                }
            });
        }
    }

    drawRadarEntities(data) {
        const mapName = data.m_map || "de_dust2";
        const mapCfg = this.getActiveMapConfig(data) || MAP_CONFIGS["de_dust2"];
        const localTeam = data.m_local_team || 3;
        const players = data.m_players || [];

        // ─── ACTIVE GRENADES & SMOKES ───
        const grenades = data.m_grenades || [];
        if (this.settings.showActiveGrenades !== false) {
            grenades.forEach(g => {
                if (!g.m_position) return;
                const gx = (g.m_position.x - mapCfg.x) / mapCfg.scale;
                const gy = (mapCfg.y - g.m_position.y) / mapCfg.scale;
                if (g.m_type === "smoke") {
                    const rem = g.m_remaining !== undefined ? g.m_remaining : Math.max(0, 18 - (g.m_elapsed || 0));
                    if (rem <= 0 || (g.m_elapsed && g.m_elapsed >= 18)) return;
                    this.drawSmokeEffect(gx, gy, rem, g.m_thrower, mapCfg.scale);
                } else if (g.m_type === "molotov" || g.m_type === "inferno") {
                    const rem = g.m_remaining !== undefined ? g.m_remaining : Math.max(0, 7 - (g.m_elapsed || 0));
                    if (rem <= 0 || (g.m_elapsed && g.m_elapsed >= 7)) return;
                    this.drawMolotovEffect(gx, gy, rem, g.m_thrower, g.m_fire_positions, mapCfg);
                } else if (g.m_type === "projectile") {
                    if (g.m_trail && g.m_trail.length > 1) {
                        this.ctx.save();
                        this.ctx.globalAlpha = 0.4;
                        this.ctx.strokeStyle = "#ffd700";
                        this.ctx.lineWidth = 1.5;
                        this.ctx.setLineDash([3, 5]);
                        this.ctx.beginPath();
                        g.m_trail.forEach((pt, idx) => {
                            const tx = (pt.x - mapCfg.x) / mapCfg.scale;
                            const ty = (mapCfg.y - pt.y) / mapCfg.scale;
                            if (idx === 0) this.ctx.moveTo(tx, ty);
                            else this.ctx.lineTo(tx, ty);
                        });
                        this.ctx.stroke();
                        this.ctx.setLineDash([]);
                        this.ctx.globalAlpha = 1;
                        this.ctx.restore();
                    }
                    this.drawProjectileMarker(gx, gy, g.m_item_id);
                }
            });
        }

        // ─── DROPPED WEAPONS (Drawn before player markers so player dots stay on top) ───
        if (this.settings.showDroppedWeapons && data.m_dropped_weapons && data.m_dropped_weapons.length) {
            const playersByName = {};
            (data.m_players || []).forEach(p => { if (p && p.m_name) playersByName[p.m_name] = p; });
            data.m_dropped_weapons.forEach(dw => {
                if (!dw.m_position) return;
                const wx = (dw.m_position.x - mapCfg.x) / mapCfg.scale;
                const wy = (mapCfg.y - dw.m_position.y) / mapCfg.scale;
                const dropper = dw.m_dropped_by ? playersByName[dw.m_dropped_by] : null;
                this.drawDroppedWeapon(wx, wy, dw.m_name, dw.m_item_id, dropper);
            });
        }

        // ─── DROPPED C4 ───
        if (data.m_dropped_c4 && data.m_dropped_c4.x) {
            const dx = (data.m_dropped_c4.x - mapCfg.x) / mapCfg.scale;
            const dy = (mapCfg.y - data.m_dropped_c4.y) / mapCfg.scale;
            this.drawDroppedC4(dx, dy);
        }

        // ─── ENEMY GHOST TRAILS ───
        if (this.settings.showGhostTrails && this.trailHistory) {
            const nowTs = Date.now();
            const localTeam = data.m_local_team || 3;
            for (const key in this.trailHistory) {
                const pts = this.trailHistory[key];
                if (!pts || pts.length < 2) continue;
                const parts = key.split(":");
                const team = parseInt(parts[0], 10);
                if (team === localTeam) continue;
                const ctx = this.ctx;
                ctx.save();
                ctx.lineWidth = 2;
                ctx.lineCap = "round";
                for (let i = 1; i < pts.length; i++) {
                    const a = pts[i - 1];
                    const b = pts[i];
                    const age = (nowTs - b.t) / 15000;
                    const alpha = Math.max(0, 0.28 * (1 - age));
                    if (alpha <= 0) continue;
                    const ax = (a.x - mapCfg.x) / mapCfg.scale;
                    const ay = (mapCfg.y - a.y) / mapCfg.scale;
                    const bx = (b.x - mapCfg.x) / mapCfg.scale;
                    const by = (mapCfg.y - b.y) / mapCfg.scale;
                    ctx.strokeStyle = `rgba(239,68,68,${alpha.toFixed(3)})`;
                    ctx.beginPath();
                    ctx.moveTo(ax, ay);
                    ctx.lineTo(bx, by);
                    ctx.stroke();
                }
                ctx.restore();
            }
        }

        // ─── DEATH MARKERS ───
        if (this.settings.showDeathMarkers && data.m_death_markers && data.m_death_markers.length) {
            const ctx = this.ctx;
            const nowTs = performance.now() * 0.005;
            data.m_death_markers.forEach(dm => {
                const dx = (dm.m_position.x - mapCfg.x) / mapCfg.scale;
                const dy = (mapCfg.y - dm.m_position.y) / mapCfg.scale;
                ctx.save();
                ctx.translate(dx, dy);
                const pulse = 1 + Math.sin(nowTs * 2) * 0.1;
                ctx.strokeStyle = "rgba(239,68,68,0.7)";
                ctx.lineWidth = 2;
                ctx.beginPath();
                ctx.arc(0, 0, 9 * pulse, 0, Math.PI * 2);
                ctx.stroke();
                ctx.beginPath();
                ctx.moveTo(-5, -5); ctx.lineTo(5, 5);
                ctx.moveTo(5, -5); ctx.lineTo(-5, 5);
                ctx.stroke();
                ctx.fillStyle = "rgba(255,255,255,0.5)";
                ctx.font = "bold 8px 'Inter', sans-serif";
                ctx.textAlign = "center";
                ctx.fillText(dm.m_name || "", 0, 18);
                ctx.restore();
            });
        }

        // ─── DISTANCE LINE ───
        if (this.settings.showDistanceLine) {
            let localPlayer = null;
            const enemies = [];
            players.forEach(p => {
                if (p.m_is_dead) return;
                const rx = (p.m_position.x - mapCfg.x) / mapCfg.scale;
                const ry = (mapCfg.y - p.m_position.y) / mapCfg.scale;
                if (p.m_is_local) localPlayer = { ...p, rx, ry };
                else if (p.m_team && p.m_team !== localTeam) enemies.push({ ...p, rx, ry });
            });
            if (localPlayer && enemies.length > 0) {
                let closest = null, cd = Infinity;
                enemies.forEach(e => {
                    const dx = e.rx - localPlayer.rx;
                    const dy = e.ry - localPlayer.ry;
                    const d = Math.sqrt(dx * dx + dy * dy);
                    if (d < cd) { cd = d; closest = e; }
                });
                if (closest) {
                    const dx = closest.m_position.x - localPlayer.m_position.x;
                    const dy = closest.m_position.y - localPlayer.m_position.y;
                    const du = Math.sqrt(dx * dx + dy * dy);
                    this.drawDistanceLine(localPlayer.rx, localPlayer.ry, closest.rx, closest.ry, (du / 39.37).toFixed(1));
                }
            }
        }

        // ─── SPECTATOR TARGET TRACER LINE ───
        if (this.inspectedPlayerIdx && this.settings.showTargetLine !== false) {
            const insp = players.find(p => p.m_idx === this.inspectedPlayerIdx && !p.m_is_dead);
            if (insp) {
                const rp = this.interpolatedPlayers[insp.m_idx];
                const ix = rp ? rp.x : (insp.m_position.x - mapCfg.x) / mapCfg.scale;
                const iy = rp ? rp.y : (mapCfg.y - insp.m_position.y) / mapCfg.scale;

                let tx, ty;
                let targetEnemy = null;
                if (insp.m_target_idx) {
                    targetEnemy = players.find(p => p.m_idx === insp.m_target_idx && !p.m_is_dead);
                }

                if (targetEnemy) {
                    const trp = this.interpolatedPlayers[targetEnemy.m_idx];
                    tx = trp ? trp.x : (targetEnemy.m_position.x - mapCfg.x) / mapCfg.scale;
                    ty = trp ? trp.y : (mapCfg.y - targetEnemy.m_position.y) / mapCfg.scale;
                } else {
                    const angleDeg = rp ? rp.angle : insp.m_eye_angle;
                    const rad = (-angleDeg) * Math.PI / 180;
                    tx = ix + Math.cos(rad) * 160;
                    ty = iy + Math.sin(rad) * 160;
                }

                this.ctx.save();
                this.ctx.shadowColor = targetEnemy ? "#ff4b4b" : "#00e5ff";
                this.ctx.shadowBlur = 12;
                this.ctx.strokeStyle = targetEnemy ? "#ff4b4b" : "#00e5ff";
                this.ctx.lineWidth = 2.5;
                this.ctx.setLineDash([6, 4]);

                this.ctx.beginPath();
                this.ctx.moveTo(ix, iy);
                this.ctx.lineTo(tx, ty);
                this.ctx.stroke();

                // Target Crosshair Reticle
                this.ctx.setLineDash([]);
                this.ctx.beginPath();
                this.ctx.arc(tx, ty, 8, 0, Math.PI * 2);
                this.ctx.strokeStyle = targetEnemy ? "#ff4b4b" : "#00e5ff";
                this.ctx.lineWidth = 1.5;
                this.ctx.stroke();

                this.ctx.fillStyle = targetEnemy ? "#ff4b4b" : "#00e5ff";
                this.ctx.beginPath();
                this.ctx.arc(tx, ty, 3, 0, Math.PI * 2);
                this.ctx.fill();

                this.ctx.restore();
            }
        }

        // ─── PLAYER MARKERS (Drawn ON TOP of dropped weapons & ground markers) ───
        players.forEach(p => {
            if (this.settings.enemiesOnly && p.m_team === localTeam && !p.m_is_local) return;
            const rx = (p.m_position.x - mapCfg.x) / mapCfg.scale;
            const ry = (mapCfg.y - p.m_position.y) / mapCfg.scale;
            const pid = p.m_idx;
            if (!this.interpolatedPlayers[pid] || Math.hypot(rx - (this.interpolatedPlayers[pid].x || 0), ry - (this.interpolatedPlayers[pid].y || 0)) > 150) {
                this.interpolatedPlayers[pid] = { x: rx, y: ry, angle: p.m_eye_angle };
            } else {
                const prev = this.interpolatedPlayers[pid];
                prev.x += (rx - prev.x) * 0.35;
                prev.y += (ry - prev.y) * 0.35;
                let ad = (p.m_eye_angle - prev.angle + 540) % 360 - 180;
                prev.angle += ad * 0.60;
            }
            const rp = this.interpolatedPlayers[pid];
            this.drawPlayerMarker(p, rp.x, rp.y, rp.angle, localTeam);
        });

        if (data.m_bomb && data.m_bomb.m_planted) {
            let bp = data.m_bomb.m_position;
            const callouts = MAP_CALLOUTS[mapName] || [];
            const siteACallout = callouts.find(c => c.type === "site_a");
            const siteBCallout = callouts.find(c => c.type === "site_b");

            // 1. If a player is actively defusing, the bomb MUST be right at that player
            const defuser = (data.m_players || []).find(p => p.m_is_defusing && !p.m_is_dead && p.m_position);
            if (defuser && (Math.abs(defuser.m_position.x || 0) >= 1 || Math.abs(defuser.m_position.y || 0) >= 1)) {
                bp = { x: defuser.m_position.x, y: defuser.m_position.y };
            }

            // 2. Authoritative site and coordinate resolution
            let resolvedSite = (data.m_bomb.m_bomb_site || "A").toUpperCase();
            if (bp && (Math.abs(bp.x || 0) >= 1 || Math.abs(bp.y || 0) >= 1)) {
                const distA = siteACallout ? Math.hypot(bp.x - siteACallout.x, bp.y - siteACallout.y) : Infinity;
                const distB = siteBCallout ? Math.hypot(bp.x - siteBCallout.x, bp.y - siteBCallout.y) : Infinity;

                if (distA <= distB) {
                    resolvedSite = "A";
                    if (distA > 1600 && siteACallout) {
                        bp = { x: siteACallout.x, y: siteACallout.y };
                    }
                } else {
                    resolvedSite = "B";
                    if (distB > 1600 && siteBCallout) {
                        bp = { x: siteBCallout.x, y: siteBCallout.y };
                    }
                }
            } else {
                // If bp is missing or (0,0), snap to chosen site callout
                const chosenCallout = (resolvedSite === "B" && siteBCallout) ? siteBCallout : (siteACallout || siteBCallout);
                if (chosenCallout) {
                    bp = { x: chosenCallout.x, y: chosenCallout.y };
                }
            }

            // Sync site name to top banner and bomb object
            data.m_bomb.m_bomb_site = resolvedSite;
            const siteEl = document.getElementById("bomb-site-text");
            if (siteEl) siteEl.innerText = `SITE ${resolvedSite}`;

            if (bp && (Math.abs(bp.x || 0) >= 1 || Math.abs(bp.y || 0) >= 1)) {
                const bx = (bp.x - mapCfg.x) / mapCfg.scale;
                const by = (mapCfg.y - bp.y) / mapCfg.scale;
                this.drawBombBlastRadius(bx, by, mapCfg);
                this.drawBombMarker(bx, by, data.m_bomb, resolvedSite);
            }

            const ba = document.getElementById("bomb-alert");
            if (ba) {
                ba.classList.add("active");
                const t = this.getEffectiveBombTimer();
                document.getElementById("bomb-timer").innerText = t > 0
                    ? this.formatBombTime(t)
                    : "0:00";
                if (data.m_bomb.m_defusing) {
                    ba.classList.add("defusing");
                    const de = document.getElementById("defuse-timer");
                    if (de) {
                        de.classList.add("active");
                        const dt = this.getEffectiveDefuseTimer();
                        const rawDt = (typeof data.m_bomb.m_defuse_timer === "number" && data.m_bomb.m_defuse_timer > 0)
                            ? data.m_bomb.m_defuse_timer : 0;
                        const displayDt = dt > 0 ? dt : rawDt;
                        de.innerText = `DEFUSING ${displayDt.toFixed(1)}s`;
                    }
                } else {
                    ba.classList.remove("defusing");
                    const de = document.getElementById("defuse-timer");
                    if (de) de.classList.remove("active");
                }
            }
        } else {
            const ba = document.getElementById("bomb-alert");
            if (ba) ba.classList.remove("active", "defusing");
        }
    }

    drawCountdownRing(x, y, remaining, total, color, radius) {
        const frac = Math.max(0, Math.min(1, remaining / total));
        this.ctx.save();
        this.ctx.translate(x, y);
        this.ctx.beginPath();
        this.ctx.arc(0, 0, radius, 0, Math.PI * 2);
        this.ctx.strokeStyle = "rgba(255,255,255,0.12)";
        this.ctx.lineWidth = 2;
        this.ctx.stroke();
        this.ctx.beginPath();
        this.ctx.arc(0, 0, radius, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * frac);
        this.ctx.strokeStyle = color;
        this.ctx.lineWidth = 2.5;
        this.ctx.shadowColor = color;
        this.ctx.shadowBlur = 6;
        this.ctx.stroke();
        this.ctx.restore();
    }

    drawProjectileMarker(x, y, itemId) {
        const labels = {43:"FL",44:"HE",45:"SM",46:"MOL",47:"DC",48:"INC"};
        const colors = {43:"#88ccff",44:"#ff6644",45:"#cccccc",46:"#ffaa00",47:"#88ff88",48:"#ff4400"};
        const label = labels[itemId] || "??";
        const color = colors[itemId] || "#ffd700";
        this.ctx.save();
        this.ctx.translate(x, y);
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 6, 0, Math.PI * 2);
        this.ctx.fillStyle = color;
        this.ctx.globalAlpha = 0.6;
        this.ctx.fill();
        this.ctx.globalAlpha = 1;
        this.ctx.fillStyle = "#fff";
        this.ctx.font = "bold 7px 'JetBrains Mono', monospace";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.fillText(label, 0, 0);
        this.ctx.restore();
    }

    drawSmokeEffect(x, y, remaining, thrower, scale) {
        if (remaining <= 0 || remaining > 18.0) return;
        this.ctx.save();
        this.ctx.translate(x, y);
        const time = performance.now() * 0.0015;
        const s = scale || 4.5;
        const baseR = Math.max(16, 144.0 / s);
        const elapsed = 18.0 - remaining;
        const bloom = elapsed < 0.8 ? Math.sin((elapsed / 0.8) * (Math.PI / 2)) : 1.0;
        const mainR = baseR * (0.35 + 0.65 * bloom);
        const alpha = remaining <= 3.0 ? Math.max(0, remaining / 3.0) : 1.0;
        this.ctx.globalAlpha = alpha;

        const cg = this.ctx.createRadialGradient(0, 0, 2, 0, 0, mainR);
        cg.addColorStop(0, "rgba(25,30,38,0.90)");
        cg.addColorStop(0.35, "rgba(85,95,108,0.75)");
        cg.addColorStop(0.70, "rgba(150,160,175,0.45)");
        cg.addColorStop(1, "rgba(190,200,215,0.0)");
        this.ctx.fillStyle = cg;
        this.ctx.beginPath();
        this.ctx.arc(0, 0, mainR, 0, Math.PI * 2);
        this.ctx.fill();

        for (let i = 0; i < 10; i++) {
            const a = (i * Math.PI * 2) / 10 + Math.sin(time + i * 1.3) * 0.15;
            const d = mainR * (0.42 + Math.sin(time * 1.2 + i * 2.1) * 0.08);
            const px = Math.cos(a) * d, py = Math.sin(a) * d;
            const pr = mainR * (0.50 + Math.cos(time * 1.5 + i * 1.7) * 0.08);
            const pg = this.ctx.createRadialGradient(px, py, 1, px, py, pr);
            pg.addColorStop(0, "rgba(225,232,242,0.65)");
            pg.addColorStop(0.5, "rgba(140,150,165,0.40)");
            pg.addColorStop(1, "rgba(70,80,95,0.0)");
            this.ctx.fillStyle = pg;
            this.ctx.beginPath();
            this.ctx.arc(px, py, pr, 0, Math.PI * 2);
            this.ctx.fill();
        }

        this.ctx.globalAlpha = 1;
        this.drawCountdownRing(0, 0, remaining, 18.0, "#9fb4c8", mainR + 5);
        const r = Math.max(0, Math.ceil(remaining));
        const label = `${r}s ${thrower ? '• ' + thrower : ''}`;
        this.ctx.font = "bold 10px 'Inter', sans-serif";
        const tw = this.ctx.measureText(label).width;
        const by = mainR + 8;
        this.ctx.fillStyle = "rgba(15,23,42,0.92)";
        this.ctx.strokeStyle = "rgba(255,255,255,0.45)";
        this.ctx.lineWidth = 1;
        this.ctx.beginPath();
        this.ctx.roundRect(-tw / 2 - 8, by, tw + 16, 20, 10);
        this.ctx.fill();
        this.ctx.stroke();
        this.ctx.fillStyle = "#fff";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.fillText(label, 0, by + 10);
        this.ctx.restore();
    }

    drawMolotovEffect(x, y, remaining, thrower, firePositions, mapCfg) {
        if (remaining <= 0 || remaining > 7.0) return;
        this.ctx.save();
        this.ctx.translate(x, y);
        const time = performance.now() * 0.003;
        const s = (mapCfg && mapCfg.scale) || 4.5;
        const baseR = Math.max(14, 160.0 / s);
        const alpha = remaining <= 1.0 ? Math.max(0, remaining / 1.0) : 1.0;
        const fs = remaining <= 1.0 ? (0.3 + 0.7 * (remaining / 1.0)) : 1.0;
        this.ctx.globalAlpha = alpha;

        let nodes = [];
        if (firePositions && firePositions.length > 0 && mapCfg) {
            nodes = firePositions.map(fp => {
                const nx = Math.abs(fp.x) > 100 ? (fp.x - mapCfg.x) / s - x : fp.x / s;
                const ny = Math.abs(fp.x) > 100 ? (mapCfg.y - fp.y) / s - y : -fp.y / s;
                return { x: nx, y: ny, r: Math.max(12, 48.0 / s) };
            });
        } else {
            nodes.push({ x: 0, y: 0, r: baseR * 0.70 });
            for (let i = 0; i < 14; i++) {
                const a = (i * Math.PI * 2) / 14;
                const d = baseR * (0.40 + Math.sin(time * 2.2 + i * 1.7) * 0.15);
                nodes.push({ x: Math.cos(a) * d, y: Math.sin(a) * d, r: baseR * (0.50 + Math.cos(time * 2.8 + i * 1.3) * 0.10) });
            }
        }

        nodes.forEach(n => {
            this.ctx.fillStyle = "rgba(15,4,2,0.82)";
            this.ctx.beginPath();
            this.ctx.arc(n.x, n.y, n.r * fs * 1.25, 0, Math.PI * 2);
            this.ctx.fill();
        });

        this.ctx.shadowColor = "#ff3300";
        this.ctx.shadowBlur = 18;
        nodes.forEach(n => {
            const nr = n.r * fs * 1.1;
            const gr = this.ctx.createRadialGradient(n.x, n.y, 2, n.x, n.y, nr);
            gr.addColorStop(0, "rgba(239,68,68,0.95)");
            gr.addColorStop(0.5, "rgba(220,38,38,0.82)");
            gr.addColorStop(1, "rgba(120,10,10,0)");
            this.ctx.fillStyle = gr;
            this.ctx.beginPath();
            this.ctx.arc(n.x, n.y, nr, 0, Math.PI * 2);
            this.ctx.fill();
        });
        nodes.forEach(n => {
            const nr = n.r * fs * 0.78;
            const go = this.ctx.createRadialGradient(n.x, n.y, 1, n.x, n.y, nr);
            go.addColorStop(0, "rgba(255,140,0,0.98)");
            go.addColorStop(0.55, "rgba(249,115,22,0.90)");
            go.addColorStop(1, "rgba(220,38,38,0)");
            this.ctx.fillStyle = go;
            this.ctx.beginPath();
            this.ctx.arc(n.x, n.y, nr, 0, Math.PI * 2);
            this.ctx.fill();
        });
        nodes.forEach(n => {
            const nr = n.r * fs * 0.45;
            const gy = this.ctx.createRadialGradient(n.x, n.y, 0, n.x, n.y, nr);
            gy.addColorStop(0, "rgba(255,255,255,0.98)");
            gy.addColorStop(0.40, "rgba(253,224,71,0.95)");
            gy.addColorStop(1, "rgba(245,158,11,0)");
            this.ctx.fillStyle = gy;
            this.ctx.beginPath();
            this.ctx.arc(n.x, n.y, nr, 0, Math.PI * 2);
            this.ctx.fill();
        });
        this.ctx.shadowBlur = 0;

        this.ctx.globalAlpha = 1;
        this.drawCountdownRing(0, 0, remaining, 7.0, "#ffaa00", baseR + 5);
        const r = Math.max(0, Math.ceil(remaining));
        const label = `${r}s ${thrower ? '• ' + thrower : ''}`;
        this.ctx.font = "bold 10px 'Inter', sans-serif";
        const tw = this.ctx.measureText(label).width;
        const by = baseR + 6;
        this.ctx.fillStyle = "rgba(28,10,10,0.92)";
        this.ctx.strokeStyle = "rgba(239,68,68,0.70)";
        this.ctx.lineWidth = 1;
        this.ctx.beginPath();
        this.ctx.roundRect(-tw / 2 - 8, by, tw + 16, 20, 10);
        this.ctx.fill();
        this.ctx.stroke();
        this.ctx.fillStyle = "#ffaa00";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.fillText(label, 0, by + 10);
        this.ctx.restore();
    }

    /** Draw an in-flight grenade / molotov projectile marker on the canvas */
    drawProjectileMarker(x, y, itemId) {
        const ctx = this.ctx;
        ctx.save();
        ctx.translate(x, y);

        // Per-type visuals
        // 43=Flashbang, 44=HE, 45=Smoke, 46=Molotov, 47=Decoy, 48=Incendiary
        let glowColor, dotColor, radius, label, iconPath;
        const t = performance.now() * 0.004;
        const pulse = 0.8 + 0.2 * Math.sin(t * Math.PI * 2);

        if (itemId === 46) { // Molotov
            glowColor  = `rgba(255,120,0,${0.55 * pulse})`;
            dotColor   = '#ff8800';
            radius     = 9;
            label      = 'MOL';
            iconPath   = '/icons/molotov.svg';
        } else if (itemId === 48) { // Incendiary
            glowColor  = `rgba(255,60,0,${0.55 * pulse})`;
            dotColor   = '#ff4400';
            radius     = 9;
            label      = 'INC';
            iconPath   = '/icons/incgrenade.svg';
        } else if (itemId === 43) { // Flashbang
            glowColor  = `rgba(220,230,255,${0.50 * pulse})`;
            dotColor   = '#c8d8ff';
            radius     = 7;
            label      = 'FL';
            iconPath   = '/icons/flashbang.svg';
        } else if (itemId === 44) { // HE
            glowColor  = `rgba(220,30,30,${0.55 * pulse})`;
            dotColor   = '#e03030';
            radius     = 8;
            label      = 'HE';
            iconPath   = '/icons/hegrenade.svg';
        } else if (itemId === 47) { // Decoy
            glowColor  = `rgba(150,150,150,${0.45 * pulse})`;
            dotColor   = '#aaaaaa';
            radius     = 7;
            label      = 'DEC';
            iconPath   = '/icons/decoy.svg';
        } else { // Smoke or unknown
            glowColor  = `rgba(180,200,220,${0.45 * pulse})`;
            dotColor   = '#b4c8dc';
            radius     = 7;
            label      = 'SMK';
            iconPath   = '/icons/smokegrenade.svg';
        }

        // Outer glow
        ctx.beginPath();
        ctx.arc(0, 0, radius + 6, 0, Math.PI * 2);
        ctx.fillStyle = glowColor;
        ctx.fill();

        // Inner filled circle
        ctx.beginPath();
        ctx.arc(0, 0, radius, 0, Math.PI * 2);
        ctx.fillStyle = dotColor;
        ctx.fill();
        ctx.strokeStyle = 'rgba(255,255,255,0.75)';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // Try to draw the SVG icon image (cached)
        if (!this._projIconCache) this._projIconCache = {};
        if (iconPath) {
            if (!this._projIconCache[iconPath]) {
                const img = new Image();
                img.src = iconPath;
                img.onload = () => { this._projIconCache[iconPath] = img; };
                this._projIconCache[iconPath] = null; // placeholder while loading
            }
            const img = this._projIconCache[iconPath];
            if (img) {
                const sz = radius * 1.6;
                ctx.drawImage(img, -sz / 2, -sz / 2, sz, sz);
            } else {
                // Fallback text while image loads
                ctx.font = `bold 7px 'Inter',sans-serif`;
                ctx.fillStyle = '#fff';
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(label, 0, 0);
            }
        }

        ctx.restore();
    }

    drawDistanceLine(x1, y1, x2, y2, distMeters) {
        const d = parseFloat(distMeters);
        let color = "#64748b", glow = "rgba(100,116,139,0.15)", lc = "rgba(148,163,184,0.5)";
        if (d < 5) {
            const p = Math.sin(performance.now() * 0.01) * 0.5 + 0.5;
            color = `rgb(255,${Math.floor(0+p*50)},${Math.floor(85+p*50)})`;
            glow = `rgba(255,0,85,${0.35+p*0.25})`;
            lc = `rgba(255,0,85,${0.8+p*0.2})`;
        } else if (d < 12) { color = "#ff4500"; glow = "rgba(255,69,0,0.35)"; lc = "rgba(255,69,0,0.8)"; }
        else if (d < 22) { color = COLORS.warn; glow = "rgba(245,158,11,0.25)"; lc = "rgba(245,158,11,0.7)"; }
        else if (d < 35) { color = COLORS.good; glow = "rgba(34,197,94,0.25)"; lc = "rgba(34,197,94,0.6)"; }

        this.ctx.save();
        this.ctx.beginPath();
        this.ctx.moveTo(x1, y1);
        this.ctx.lineTo(x2, y2);
        this.ctx.strokeStyle = glow;
        this.ctx.lineWidth = d < 5 ? 12 : 8;
        this.ctx.stroke();
        this.ctx.beginPath();
        this.ctx.setLineDash([6, 6]);
        this.ctx.moveTo(x1, y1);
        this.ctx.lineTo(x2, y2);
        this.ctx.strokeStyle = lc;
        this.ctx.lineWidth = 2;
        this.ctx.stroke();
        this.ctx.setLineDash([]);

        const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
        const prefix = d < 5 ? "⚠️ " : "";
        const label = `${prefix}${distMeters}m`;
        this.ctx.font = "bold 11px 'Inter', sans-serif";
        const tw = this.ctx.measureText(label).width;
        this.ctx.fillStyle = "rgba(10,14,22,0.9)";
        this.ctx.strokeStyle = color;
        this.ctx.lineWidth = 1.5;
        this.ctx.beginPath();
        this.ctx.roundRect(mx - tw / 2 - 8, my - 10, tw + 16, 20, 10);
        this.ctx.fill();
        this.ctx.stroke();
        this.ctx.fillStyle = color;
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.fillText(label, mx, my);
        this.ctx.restore();
    }

    isPlayerInSmoke(p, grenades) {
        if (!p || p.m_is_dead || (p.m_health !== undefined && p.m_health <= 0)) return false;
        if (p.m_is_smoked === true) return true;
        if (!grenades || !grenades.length || !p.m_position) return false;
        const px = p.m_position.x;
        const py = p.m_position.y;
        for (let i = 0; i < grenades.length; i++) {
            const g = grenades[i];
            if (g && (g.m_type === "smoke" || g.m_item_id === 45) && g.m_position) {
                const dx = px - g.m_position.x;
                const dy = py - g.m_position.y;
                const distSq = dx * dx + dy * dy;
                if (distSq <= 550 * 550) {
                    return true;
                }
            }
        }
        return false;
    }

    drawPlayerMarker(p, x, y, angle, localTeam) {
        const isTeammate = p.m_team === localTeam;
        const isDead = p.m_is_dead || p.m_health <= 0;
        const isDisconnected = p.m_is_disconnected === true;
        const baseR = 10 * this.settings.dotSize;

        const activeGrenades = (this.currentData && this.currentData.m_grenades) || [];
        const isSmoked = !isDead && !isDisconnected && (p.m_is_smoked === true || this.isPlayerInSmoke(p, activeGrenades));
        // Real flashbang only: backend requires a high flash alpha (smoke dims
        // vision through the same field, so never treat smoked players as flashed).
        const isFlashed = !isDead && !isDisconnected && !isSmoked && (p.m_is_flashed === true || (typeof p.m_flash_duration === "number" && p.m_flash_duration > 0.3));

        let color = (p.m_has_bomb || p.m_is_defusing) ? COLORS.caution : (p.m_is_local ? COLORS.teamBlue : (isTeammate ? COLORS.good : COLORS.danger));
        if (!p.m_has_bomb && !p.m_is_defusing && this.settings.colorMode === "match" && isTeammate && !p.m_is_local) {
            color = MATCH_COLORS[p.m_color % MATCH_COLORS.length] || color;
        }

        // ─── FLASHED OR SMOKED: WHITE PLAYER ICON COLOR ───
        if (isFlashed || isSmoked) {
            color = "#ffffff";
        }

        this.ctx.save();
        this.ctx.translate(x, y);

        // ─── HIGHLIGHT ALERT (persistent marker on the highlighted enemy's icon) ───
        if (this.settings.showHighlightAlert && p.m_team !== localTeam && this.highlightedPlayerName === p.m_name) {
            const tHl = performance.now() * 0.008;
            const hlR = baseR + 13 + Math.sin(tHl) * 3;
            this.ctx.strokeStyle = "rgba(255,45,85,0.9)";
            this.ctx.shadowColor = "#ff2d55";
            this.ctx.shadowBlur = 14;
            this.ctx.lineWidth = 2.5;
            this.ctx.setLineDash([5, 5]);
            this.ctx.lineDashOffset = -performance.now() * 0.02;
            this.ctx.beginPath();
            this.ctx.arc(0, 0, hlR, 0, Math.PI * 2);
            this.ctx.stroke();
            this.ctx.setLineDash([]);
            this.ctx.shadowBlur = 0;
            const hlTy = -baseR - 40;
            this.ctx.beginPath();
            this.ctx.moveTo(0, hlTy - 8);
            this.ctx.lineTo(7, hlTy + 4);
            this.ctx.lineTo(-7, hlTy + 4);
            this.ctx.closePath();
            this.ctx.fillStyle = "#ff2d55";
            this.ctx.shadowColor = "#ff2d55";
            this.ctx.shadowBlur = 10;
            this.ctx.fill();
            this.ctx.strokeStyle = "#fff";
            this.ctx.lineWidth = 1.5;
            this.ctx.stroke();
            this.ctx.shadowBlur = 0;
            this.ctx.fillStyle = "#fff";
            this.ctx.font = "bold 9px 'JetBrains Mono', monospace";
            this.ctx.textAlign = "center";
            this.ctx.textBaseline = "middle";
            this.ctx.fillText("!", 0, hlTy - 1);
        }

        if (isDisconnected) {
            color = "#6b7280";
            this.ctx.fillStyle = "rgba(107,114,128,0.4)";
            this.ctx.strokeStyle = "rgba(255,255,255,0.2)";
            this.ctx.lineWidth = 1.5;
            this.ctx.beginPath();
            this.ctx.arc(0, 1, 8, Math.PI, 0);
            this.ctx.lineTo(8, 8);
            this.ctx.quadraticCurveTo(8, 11, 0, 11);
            this.ctx.quadraticCurveTo(-8, 11, -8, 8);
            this.ctx.closePath();
            this.ctx.fill();
            this.ctx.stroke();
            this.ctx.fillStyle = "rgba(0,0,0,0.5)";
            this.ctx.beginPath(); this.ctx.arc(-3, -1, 2, 0, Math.PI * 2); this.ctx.fill();
            this.ctx.beginPath(); this.ctx.arc(3, -1, 2, 0, Math.PI * 2); this.ctx.fill();
            this.ctx.strokeStyle = "rgba(0,0,0,0.3)";
            this.ctx.lineWidth = 1;
            this.ctx.beginPath(); this.ctx.moveTo(-4, 4); this.ctx.lineTo(4, 4); this.ctx.stroke();
            for (let t = -3; t <= 3; t += 2) {
                this.ctx.beginPath(); this.ctx.moveTo(t, 4); this.ctx.lineTo(t, 6); this.ctx.stroke();
            }
            this.ctx.strokeStyle = "rgba(107,114,128,0.3)";
            this.ctx.lineWidth = 2;
            this.ctx.beginPath();
            this.ctx.moveTo(-12, -6); this.ctx.lineTo(12, 10);
            this.ctx.moveTo(12, -6); this.ctx.lineTo(-12, 10);
            this.ctx.stroke();

            if (this.settings.showNames) {
                this.ctx.fillStyle = "rgba(255,255,255,0.35)";
                this.ctx.font = "bold 10px 'Inter', sans-serif";
                this.ctx.textAlign = "center";
                this.ctx.fillText(p.m_name + " (DC)", 0, -18);
            }
            this.ctx.restore();
            return;
        }

        if (isDead) {
            this.ctx.fillStyle = "rgba(239,68,68,0.85)";
            this.ctx.strokeStyle = "rgba(255,255,255,0.5)";
            this.ctx.lineWidth = 1.5;
            this.ctx.beginPath();
            this.ctx.arc(0, 1, 8, Math.PI, 0);
            this.ctx.lineTo(8, 8);
            this.ctx.quadraticCurveTo(8, 11, 0, 11);
            this.ctx.quadraticCurveTo(-8, 11, -8, 8);
            this.ctx.closePath();
            this.ctx.fill();
            this.ctx.stroke();
            this.ctx.fillStyle = "#000";
            this.ctx.beginPath(); this.ctx.arc(-3, -1, 2, 0, Math.PI * 2); this.ctx.fill();
            this.ctx.beginPath(); this.ctx.arc(3, -1, 2, 0, Math.PI * 2); this.ctx.fill();
            this.ctx.strokeStyle = "#000";
            this.ctx.lineWidth = 1;
            this.ctx.beginPath(); this.ctx.moveTo(-4, 4); this.ctx.lineTo(4, 4); this.ctx.stroke();
            for (let t = -3; t <= 3; t += 2) {
                this.ctx.beginPath(); this.ctx.moveTo(t, 4); this.ctx.lineTo(t, 6); this.ctx.stroke();
            }
            this.ctx.strokeStyle = "rgba(239,68,68,0.5)";
            this.ctx.lineWidth = 2;
            this.ctx.beginPath();
            this.ctx.moveTo(-12, -6); this.ctx.lineTo(12, 10);
            this.ctx.moveTo(12, -6); this.ctx.lineTo(-12, 10);
            this.ctx.stroke();

            if (this.settings.showNames) {
                this.ctx.fillStyle = "rgba(255,255,255,0.5)";
                this.ctx.font = "bold 10px 'Inter', sans-serif";
                this.ctx.textAlign = "center";
                this.ctx.fillText(p.m_name, 0, -18);
            }
            this.ctx.restore();
            return;
        }

        const radAngle = (-angle) * (Math.PI / 180);

        if (this.settings.showCones) {
            this.ctx.save();
            this.ctx.rotate(radAngle);
            const cg = this.ctx.createRadialGradient(0, 0, baseR, 0, 0, baseR + 36);
            cg.addColorStop(0, color + "aa");
            cg.addColorStop(1, color + "00");
            this.ctx.fillStyle = cg;
            this.ctx.beginPath();
            this.ctx.moveTo(0, 0);
            this.ctx.arc(0, 0, baseR + 36, -Math.PI / 6, Math.PI / 6);
            this.ctx.closePath();
            this.ctx.fill();
            this.ctx.restore();
        }

        if (this.settings.showHealthRings) {
            const dh = p.m_health > 0 ? p.m_health : 100;
            const hr = Math.max(0, Math.min(dh, 100)) / 100;
            const hc = dh > 50 ? COLORS.good : dh > 25 ? COLORS.warn : COLORS.danger;
            this.ctx.beginPath();
            this.ctx.arc(0, 0, baseR + 4, 0, Math.PI * 2);
            this.ctx.strokeStyle = "rgba(255,255,255,0.2)";
            this.ctx.lineWidth = 2.5;
            this.ctx.stroke();
            this.ctx.beginPath();
            this.ctx.arc(0, 0, baseR + 4, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * hr);
            this.ctx.strokeStyle = hc;
            this.ctx.lineWidth = 2.5;
            this.ctx.stroke();
            const ar = Math.max(0, Math.min(p.m_armor || 0, 100)) / 100;
            this.ctx.beginPath();
            this.ctx.arc(0, 0, baseR + 1.5, 0, Math.PI * 2);
            this.ctx.strokeStyle = "rgba(59,130,246,0.25)";
            this.ctx.lineWidth = 2;
            this.ctx.stroke();
            this.ctx.beginPath();
            this.ctx.arc(0, 0, baseR + 1.5, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * ar);
            this.ctx.strokeStyle = "#3b82f6";
            this.ctx.lineWidth = 2;
            this.ctx.stroke();
        }

        if (this.settings.showStatusHalos) {
            const lowHp = p.m_health > 0 && p.m_health <= 25;

            if (isFlashed) {
                const tf = performance.now() * 0.008;
                const hr2 = baseR + 14 + Math.sin(tf) * 3;
                const fg = this.ctx.createRadialGradient(0, 0, baseR, 0, 0, hr2);
                fg.addColorStop(0, "rgba(255,255,255,1.0)");
                fg.addColorStop(0.4, "rgba(254,240,138,0.85)");
                fg.addColorStop(1, "rgba(255,255,255,0)");
                this.ctx.fillStyle = fg;
                this.ctx.beginPath();
                this.ctx.arc(0, 0, hr2, 0, Math.PI * 2);
                this.ctx.fill();
                this.ctx.save();
                this.ctx.rotate(tf);
                this.ctx.strokeStyle = "rgba(255,255,255,0.9)";
                this.ctx.lineWidth = 1.5;
                for (let i = 0; i < 6; i++) {
                    const a = (i * Math.PI) / 3;
                    this.ctx.beginPath();
                    this.ctx.moveTo(Math.cos(a) * (baseR + 4), Math.sin(a) * (baseR + 4));
                    this.ctx.lineTo(Math.cos(a) * (hr2 + 4), Math.sin(a) * (hr2 + 4));
                    this.ctx.stroke();
                }
                this.ctx.restore();
            }

            if (isSmoked) {
                const ts = performance.now() * 0.005;
                const sr = baseR + 12 + Math.sin(ts) * 2;
                const sg = this.ctx.createRadialGradient(0, 0, baseR * 0.5, 0, 0, sr);
                sg.addColorStop(0, "rgba(255,255,255,0.9)");
                sg.addColorStop(0.5, "rgba(203,213,225,0.65)");
                sg.addColorStop(1, "rgba(255,255,255,0)");
                this.ctx.fillStyle = sg;
                this.ctx.beginPath();
                this.ctx.arc(0, 0, sr, 0, Math.PI * 2);
                this.ctx.fill();
                this.ctx.strokeStyle = "rgba(255,255,255,0.85)";
                this.ctx.lineWidth = 1.5;
                this.ctx.setLineDash([3, 3]);
                this.ctx.beginPath();
                this.ctx.arc(0, 0, sr - 2, 0, Math.PI * 2);
                this.ctx.stroke();
                this.ctx.setLineDash([]);
            }

            if (this.currentData && this.currentData.m_spectated_name === p.m_name) {
                const ts = performance.now() * 0.006;
                const sr = baseR + 13 + Math.sin(ts) * 2;
                this.ctx.strokeStyle = "rgba(0,229,255,0.9)";
                this.ctx.shadowColor = "#00e5ff";
                this.ctx.shadowBlur = 12;
                this.ctx.lineWidth = 2.5;
                this.ctx.setLineDash([4, 4]);
                this.ctx.beginPath();
                this.ctx.arc(0, 0, sr, 0, Math.PI * 2);
                this.ctx.stroke();
                this.ctx.setLineDash([]);
                this.ctx.shadowBlur = 0;
            }

            if (lowHp) {
                const tp = performance.now() * 0.012;
                const dr = baseR + 9 + Math.sin(tp) * 3;
                this.ctx.strokeStyle = "rgba(239,68,68,0.85)";
                this.ctx.shadowColor = "#ef4444";
                this.ctx.shadowBlur = 10;
                this.ctx.lineWidth = 2;
                this.ctx.beginPath();
                this.ctx.arc(0, 0, dr, 0, Math.PI * 2);
                this.ctx.stroke();
                this.ctx.shadowBlur = 0;
            }

            if (p.m_has_bomb) {
                const tb = performance.now() * 0.005;
                const br = baseR + 11 + Math.sin(tb) * 2;
                this.ctx.strokeStyle = "rgba(234,179,8,0.85)";
                this.ctx.shadowColor = "#eab308";
                this.ctx.shadowBlur = 12;
                this.ctx.lineWidth = 2;
                this.ctx.setLineDash([4, 4]);
                this.ctx.beginPath();
                this.ctx.arc(0, 0, br, 0, Math.PI * 2);
                this.ctx.stroke();
                this.ctx.setLineDash([]);
                this.ctx.shadowBlur = 0;
            }

            // ─── PLANTING INDICATOR: pulsing amber halo + label ───
            if (p.m_is_planting) {
                const tp = performance.now() * 0.009;
                const pr = baseR + 14 + Math.sin(tp) * 4;
                this.ctx.strokeStyle = `rgba(251,146,60,${0.8 + 0.2 * Math.abs(Math.sin(tp))})`;
                this.ctx.shadowColor = "#fb923c";
                this.ctx.shadowBlur = 18;
                this.ctx.lineWidth = 3;
                this.ctx.beginPath();
                this.ctx.arc(0, 0, pr, 0, Math.PI * 2);
                this.ctx.stroke();
                this.ctx.shadowBlur = 0;
                // "PLANTING" label badge below the dot
                const label = "PLANTING";
                this.ctx.font = "bold 9px 'JetBrains Mono', monospace";
                const tw = this.ctx.measureText(label).width;
                const by2 = baseR + 22;
                this.ctx.fillStyle = "rgba(120,53,15,0.95)";
                this.ctx.strokeStyle = "#fb923c";
                this.ctx.lineWidth = 1.2;
                this.ctx.beginPath();
                this.ctx.roundRect(-tw / 2 - 8, by2, tw + 16, 18, 9);
                this.ctx.fill();
                this.ctx.stroke();
                this.ctx.fillStyle = "#fbbf24";
                this.ctx.textAlign = "center";
                this.ctx.textBaseline = "middle";
                this.ctx.fillText(label, 0, by2 + 9);
            }

            // ─── DEFUSING INDICATOR: pulsing warning yellow halo + DEFUSING badge ───
            if (p.m_is_defusing) {
                const td = performance.now() * 0.01;
                const dr = baseR + 14 + Math.sin(td) * 4;
                this.ctx.strokeStyle = `rgba(234,179,8,${0.85 + 0.15 * Math.abs(Math.sin(td))})`;
                this.ctx.shadowColor = "#eab308";
                this.ctx.shadowBlur = 20;
                this.ctx.lineWidth = 3;
                this.ctx.beginPath();
                this.ctx.arc(0, 0, dr, 0, Math.PI * 2);
                this.ctx.stroke();
                this.ctx.shadowBlur = 0;

                // Defusing badge below the dot
                const defTimer = this.getEffectiveDefuseTimer();
                const dLabel = defTimer > 0 ? `DEFUSING ${defTimer.toFixed(1)}s` : "DEFUSING";
                this.ctx.font = "bold 9px 'JetBrains Mono', monospace";
                const dtw = this.ctx.measureText(dLabel).width;
                const dBy = baseR + 22;
                this.ctx.fillStyle = "rgba(40, 30, 5, 0.95)";
                this.ctx.strokeStyle = "#eab308";
                this.ctx.lineWidth = 1.4;
                this.ctx.beginPath();
                this.ctx.roundRect(-dtw / 2 - 8, dBy, dtw + 16, 18, 9);
                this.ctx.fill();
                this.ctx.stroke();
                this.ctx.fillStyle = "#facc15";
                this.ctx.textAlign = "center";
                this.ctx.textBaseline = "middle";
                this.ctx.fillText(dLabel, 0, dBy + 9);
            }
        }

        // ─── ONE-SHOT INDICATOR (enemy at ≤ 15 HP) ───
        if (p.m_team !== localTeam && !p.m_is_local && !isDead && !isDisconnected && p.m_health > 0 && p.m_health <= 15) {
            const tO = performance.now() * 0.014;
            const oR = baseR + 9 + Math.sin(tO) * 4;
            this.ctx.save();
            this.ctx.shadowColor = "#ef4444";
            this.ctx.shadowBlur = 14;
            this.ctx.strokeStyle = "rgba(239,68,68,0.95)";
            this.ctx.lineWidth = 2.2;
            this.ctx.setLineDash([6, 4]);
            this.ctx.lineDashOffset = -performance.now() * 0.02;
            this.ctx.beginPath();
            this.ctx.arc(0, 0, oR, 0, Math.PI * 2);
            this.ctx.stroke();
            this.ctx.setLineDash([]);
            this.ctx.restore();

            const oLabel = `${p.m_health}HP`;
            this.ctx.font = "bold 10px 'JetBrains Mono', monospace";
            const oTw = this.ctx.measureText(oLabel).width;
            const oBy = baseR + 24;
            this.ctx.fillStyle = "rgba(15,23,42,0.92)";
            this.ctx.strokeStyle = "#ef4444";
            this.ctx.lineWidth = 1;
            this.ctx.beginPath();
            this.ctx.roundRect(-oTw / 2 - 7, oBy, oTw + 14, 18, 9);
            this.ctx.fill();
            this.ctx.stroke();
            this.ctx.fillStyle = "#ff5c5c";
            this.ctx.textAlign = "center";
            this.ctx.textBaseline = "middle";
            this.ctx.fillText(oLabel, 0, oBy + 9);
        }

        // ─── SCOPED / WALKING INDICATORS ───
        if (!isDead && !isDisconnected) {
            if (p.m_is_scoped) {
                const ts = performance.now() * 0.006;
                const sr = baseR + 6 + Math.sin(ts) * 1.5;
                this.ctx.strokeStyle = "rgba(0,229,255,0.85)";
                this.ctx.lineWidth = 1.5;
                this.ctx.beginPath();
                this.ctx.arc(0, 0, sr, 0, Math.PI * 2);
                this.ctx.stroke();
                this.ctx.beginPath();
                this.ctx.moveTo(-sr - 3, 0); this.ctx.lineTo(sr + 3, 0);
                this.ctx.moveTo(0, -sr - 3); this.ctx.lineTo(0, sr + 3);
                this.ctx.stroke();
            }
            if (p.m_is_walking && (p.m_speed || 0) < 85) {
                this.ctx.fillStyle = "rgba(0,229,255,0.9)";
                this.ctx.font = "bold 8px 'JetBrains Mono', monospace";
                this.ctx.textAlign = "center";
                this.ctx.fillText("SHIFT", 0, baseR + 12);
            }
        }

        // ─── DRAW PLAYER DOT MARKER ───
        this.ctx.beginPath();
        this.ctx.arc(0, 0, baseR, 0, Math.PI * 2);
        this.ctx.fillStyle = color;
        this.ctx.shadowColor = (isFlashed || isSmoked) ? "#ffffff" : color;
        this.ctx.shadowBlur = (isFlashed || isSmoked) ? 18 : 14;
        this.ctx.fill();
        this.ctx.strokeStyle = (isFlashed || isSmoked) ? "#000000" : "#ffffff";
        this.ctx.lineWidth = 2;
        this.ctx.stroke();

        // Inner icon symbol inside white player dot when flashed or smoked
        if (isFlashed) {
            this.ctx.fillStyle = "#000000";
            this.ctx.font = `bold ${Math.max(10, Math.round(baseR * 1.1))}px 'JetBrains Mono', monospace`;
            this.ctx.textAlign = "center";
            this.ctx.textBaseline = "middle";
            this.ctx.fillText("⚡", 0, 0);
        } else if (isSmoked) {
            this.ctx.fillStyle = "#0f172a";
            this.ctx.font = `bold ${Math.max(9, Math.round(baseR * 1.0))}px 'Inter', sans-serif`;
            this.ctx.textAlign = "center";
            this.ctx.textBaseline = "middle";
            this.ctx.fillText("🌫", 0, -1);
        }

        // ─── DIRECTION ARROW ───
        this.ctx.save();
        this.ctx.rotate(radAngle);
        this.ctx.shadowBlur = 0;
        this.ctx.fillStyle = color;
        this.ctx.strokeStyle = (isFlashed || isSmoked) ? "#000000" : "#ffffff";
        this.ctx.lineWidth = 2;
        this.ctx.beginPath();
        this.ctx.moveTo(baseR + 11, 0);
        this.ctx.lineTo(baseR * 0.5, -baseR * 0.65);
        this.ctx.lineTo(baseR * 0.5, baseR * 0.65);
        this.ctx.closePath();
        this.ctx.fill();
        this.ctx.stroke();
        this.ctx.restore();

        if (this.settings.showNames) {
            this.ctx.shadowBlur = 0;
            this.ctx.fillStyle = "#fff";
            this.ctx.font = "bold 12px 'Inter', sans-serif";
            this.ctx.textAlign = "center";
            this.ctx.fillText(p.m_name, 0, -baseR - 16);
            const hc2 = p.m_health > 50 ? COLORS.good : p.m_health > 25 ? COLORS.warn : COLORS.danger;
            this.ctx.fillStyle = hc2;
            this.ctx.font = "bold 10px 'JetBrains Mono', monospace";
            this.ctx.fillText(`${p.m_health} HP`, 0, -baseR - 4);
            if (isFlashed) {
                this.ctx.fillStyle = "#ffffff";
                this.ctx.shadowColor = "#ffffff";
                this.ctx.shadowBlur = 10;
                this.ctx.font = "bold 9px 'JetBrains Mono', monospace";
                this.ctx.textAlign = "center";
                this.ctx.fillText(`⚡ FLASHED (${p.m_flash_duration.toFixed(1)}s)`, 0, -baseR - 28);
                this.ctx.shadowBlur = 0;
            } else if (isSmoked) {
                this.ctx.fillStyle = "#ffffff";
                this.ctx.shadowColor = "#ffffff";
                this.ctx.shadowBlur = 10;
                this.ctx.font = "bold 9px 'Inter', sans-serif";
                this.ctx.textAlign = "center";
                this.ctx.fillText("🌫️ IN SMOKE", 0, -baseR - 28);
                this.ctx.shadowBlur = 0;
            } else if (p.m_is_defusing) {
                this.ctx.fillStyle = "#facc15";
                this.ctx.shadowColor = "#eab308";
                this.ctx.shadowBlur = 10;
                this.ctx.font = "bold 9px 'JetBrains Mono', monospace";
                this.ctx.fillText("⚡ DEFUSING", 0, -baseR - 30);
                this.ctx.shadowBlur = 0;
            } else if (p.m_has_bomb) {
                this.ctx.fillStyle = "#eab308";
                this.ctx.shadowColor = "#eab308";
                this.ctx.shadowBlur = 8;
                this.ctx.font = "bold 9px 'Inter', sans-serif";
                this.ctx.fillText(p.m_is_planting ? "⚠ PLANTING" : "C4", 0, -baseR - 30);
                this.ctx.shadowBlur = 0;
            }
        }

        // ─── SMALL WEAPON ICON BADGE ON PLAYER MAP MARKER ───
        const activeWepName = p.m_active_weapon || "";
        if (activeWepName) {
            const wepImg = this.getWeaponImageObj(activeWepName);
            const bx = baseR + 6;
            const by = -8;
            const bw = 28;
            const bh = 16;

            this.ctx.save();
            this.ctx.fillStyle = isDead ? "rgba(10, 14, 22, 0.70)" : "rgba(10, 14, 22, 0.90)";
            this.ctx.strokeStyle = isDead ? "rgba(239, 68, 68, 0.40)" : (p.m_has_bomb ? "rgba(234, 179, 8, 0.85)" : (isTeammate ? "rgba(34, 197, 94, 0.65)" : "rgba(239, 68, 68, 0.65)"));
            this.ctx.lineWidth = 1;
            this.ctx.beginPath();
            this.ctx.roundRect(bx, by, bw, bh, 4);
            this.ctx.fill();
            this.ctx.stroke();

            if (isDead) this.ctx.globalAlpha = 0.55;

            if (wepImg && wepImg.complete && wepImg.naturalWidth > 0) {
                this.ctx.drawImage(wepImg, bx + 2, by + 2, bw - 4, bh - 4);
            } else {
                this.ctx.fillStyle = "#ffffff";
                this.ctx.font = "bold 8px 'JetBrains Mono', monospace";
                this.ctx.textAlign = "center";
                this.ctx.textBaseline = "middle";
                const label = activeWepName.split(" ")[0].substring(0, 4);
                this.ctx.fillText(label, bx + bw / 2, by + bh / 2);
            }
            this.ctx.restore();
        }

        this.ctx.restore();
    }

    getWeaponImageObj(name) {
        if (!name) return null;
        if (!this.weaponImageCache) this.weaponImageCache = {};
        const url = getWeaponImgUrl(name);
        if (!this.weaponImageCache[url]) {
            const img = new Image();
            img.src = url;
            this.weaponImageCache[url] = img;
        }
        return this.weaponImageCache[url];
    }

    drawDroppedC4(x, y) {
        this.ctx.save();
        this.ctx.translate(x, y);
        const p = 1.0 + Math.sin(performance.now() * 0.005) * 0.15;
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 14 * p, 0, Math.PI * 2);
        this.ctx.fillStyle = "rgba(234,179,8,0.2)";
        this.ctx.fill();
        this.ctx.fillStyle = "#eab308";
        this.ctx.shadowColor = "#eab308";
        this.ctx.shadowBlur = 12;
        this.ctx.beginPath();
        this.ctx.moveTo(0, -8);
        this.ctx.lineTo(8, 0);
        this.ctx.lineTo(0, 8);
        this.ctx.lineTo(-8, 0);
        this.ctx.closePath();
        this.ctx.fill();
        this.ctx.shadowBlur = 0;
        this.ctx.fillStyle = "rgba(255,255,255,0.9)";
        this.ctx.font = "bold 9px 'Inter', sans-serif";
        this.ctx.textAlign = "center";
        this.ctx.fillText("DROPPED C4", 0, -20);
        this.ctx.restore();
    }

    getWeaponTierColor(itemId) {
        if (typeof itemId !== "number") return "#ffffff";
        if (itemId === 9) return "#a855f7";
        if (itemId >= 10 && itemId <= 15) return "#f59e0b";
        if (itemId >= 27 && itemId <= 35) return "#60a5fa";
        return "#ffffff";
    }

    drawDroppedWeapon(x, y, name, itemId, dropper) {
        const label = name || "Weapon";
        this.ctx.save();
        this.ctx.translate(x, y);
        // Dropped weapons semi-transparent (0.65) so they are clearly visible yet don't overpower the map or player dots
        this.ctx.globalAlpha = 0.65;
        const pulse = 1.0 + Math.sin(performance.now() * 0.005 + (x % 10) * 0.7) * 0.12;
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 13 * pulse, 0, Math.PI * 2);
        this.ctx.fillStyle = "rgba(255,255,255,0.08)";
        this.ctx.fill();
        const bw = 36, bh = 20;
        const tierColor = this.getWeaponTierColor(itemId);
        this.ctx.fillStyle = "rgba(10,14,22,0.80)";
        this.ctx.strokeStyle = tierColor;
        this.ctx.lineWidth = 1;
        this.ctx.beginPath();
        this.ctx.roundRect(-bw / 2, -bh / 2, bw, bh, 4);
        this.ctx.fill();
        this.ctx.stroke();
        const wepImg = this.getWeaponImageObj(label);
        if (wepImg && wepImg.complete && wepImg.naturalWidth > 0) {
            this.ctx.drawImage(wepImg, -bw / 2 + 2, -bh / 2 + 2, bw - 4, bh - 4);
        } else {
            this.ctx.fillStyle = tierColor;
            this.ctx.font = "bold 8px 'JetBrains Mono', monospace";
            this.ctx.textAlign = "center";
            this.ctx.textBaseline = "middle";
            this.ctx.fillText(label.split(" ")[0].substring(0, 4), 0, 0);
        }
        this.ctx.font = "bold 9px 'Inter', sans-serif";
        const tw = this.ctx.measureText(label).width;
        this.ctx.fillStyle = "rgba(10,14,22,0.80)";
        this.ctx.strokeStyle = tierColor;
        this.ctx.lineWidth = 1;
        this.ctx.beginPath();
        this.ctx.roundRect(-tw / 2 - 6, 11, tw + 12, 16, 8);
        this.ctx.fill();
        this.ctx.stroke();
        this.ctx.fillStyle = tierColor;
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.fillText(label, 0, 19);
        this.ctx.restore();
    }

    drawBombBlastRadius(bx, by, mapCfg) {
        if (!this.settings.showBombRadius) return;
        const s = (mapCfg && mapCfg.scale) || 5.0;
        const outer = 1750.0 / s, inner = 550.0 / s;
        const now = performance.now() * 0.002;
        const pr = 0.96 + Math.sin(now) * 0.04;

        const isDefusing = this.currentData && this.currentData.m_bomb && this.currentData.m_bomb.m_defusing;
        const mainColor = isDefusing ? "168,85,247" : "239,68,68";
        const strokeColor = isDefusing ? "#a855f7" : COLORS.danger;

        this.ctx.save();
        this.ctx.translate(bx, by);

        const g = this.ctx.createRadialGradient(0, 0, inner * 0.3, 0, 0, outer * pr);
        g.addColorStop(0, `rgba(${mainColor},0.35)`);
        g.addColorStop(0.35, `rgba(${mainColor},0.20)`);
        g.addColorStop(0.7, `rgba(${mainColor},0.08)`);
        g.addColorStop(1, `rgba(${mainColor},0.0)`);
        this.ctx.fillStyle = g;
        this.ctx.beginPath();
        this.ctx.arc(0, 0, outer * pr, 0, Math.PI * 2);
        this.ctx.fill();

        this.ctx.strokeStyle = `rgba(${mainColor},0.65)`;
        this.ctx.lineWidth = 1.5;
        this.ctx.setLineDash([8, 6]);
        this.ctx.beginPath();
        this.ctx.arc(0, 0, outer, 0, Math.PI * 2);
        this.ctx.stroke();
        this.ctx.strokeStyle = `rgba(${mainColor},0.90)`;
        this.ctx.shadowColor = strokeColor;
        this.ctx.shadowBlur = 10;
        this.ctx.lineWidth = 2;
        this.ctx.setLineDash([4, 4]);
        this.ctx.beginPath();
        this.ctx.arc(0, 0, inner, 0, Math.PI * 2);
        this.ctx.stroke();
        this.ctx.setLineDash([]);
        this.ctx.shadowBlur = 0;

        const sp = (now * 1.5) % 1.0;
        const sr = outer * sp;
        this.ctx.strokeStyle = `rgba(255,100,100,${(1.0 - sp) * 0.4})`;
        this.ctx.lineWidth = 2;
        this.ctx.beginPath();
        this.ctx.arc(0, 0, sr, 0, Math.PI * 2);
        this.ctx.stroke();

        const om = (1750 / 39.37).toFixed(0);
        const im = (550 / 39.37).toFixed(0);
        const lt = `BLAST ${om}m | LETHAL ${im}m`;
        this.ctx.font = "bold 9px 'JetBrains Mono', monospace";
        const tw = this.ctx.measureText(lt).width;
        const ly = outer + 12;
        this.ctx.fillStyle = "rgba(15,23,42,0.9)";
        this.ctx.strokeStyle = "rgba(239,68,68,0.7)";
        this.ctx.lineWidth = 1;
        this.ctx.beginPath();
        this.ctx.roundRect(-tw / 2 - 6, ly - 8, tw + 12, 16, 8);
        this.ctx.fill();
        this.ctx.stroke();
        this.ctx.fillStyle = "#ff8888";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.fillText(lt, 0, ly);
        this.ctx.restore();
    }

    drawBombMarker(x, y, bombData, resolvedSite) {
        this.ctx.save();
        this.ctx.translate(x, y);
        const t = performance.now() * 0.005;
        const ps = 1.0 + Math.sin(t * 2) * 0.3;
        const defusing = bombData && bombData.m_defusing;
        const mc = defusing ? COLORS.caution : COLORS.danger;
        const gc = defusing ? "rgba(234,179,8,0.75)" : "rgba(239,68,68,0.7)";

        // 1. Expanding shockwave pulse rings
        const wave = (t * 0.6) % 1.0;
        const waveR = 8 + wave * 45;
        this.ctx.strokeStyle = defusing ? `rgba(234,179,8,${1.0 - wave})` : `rgba(239,68,68,${1.0 - wave})`;
        this.ctx.lineWidth = 2.5;
        this.ctx.beginPath();
        this.ctx.arc(0, 0, waveR, 0, Math.PI * 2);
        this.ctx.stroke();

        // 2. Outer danger aura pulse ring
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 26 * ps, 0, Math.PI * 2);
        this.ctx.fillStyle = defusing ? "rgba(234,179,8,0.35)" : "rgba(239,68,68,0.35)";
        this.ctx.fill();

        this.ctx.strokeStyle = gc;
        this.ctx.lineWidth = 2;
        this.ctx.setLineDash([5, 4]);
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 20, 0, Math.PI * 2);
        this.ctx.stroke();
        this.ctx.setLineDash([]);

        // 3. Core C4 Bomb Glowing Circle
        this.ctx.fillStyle = "#ffffff";
        this.ctx.shadowColor = mc;
        this.ctx.shadowBlur = 18;
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 10, 0, Math.PI * 2);
        this.ctx.fill();
        this.ctx.fillStyle = mc;
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 7, 0, Math.PI * 2);
        this.ctx.fill();
        this.ctx.shadowBlur = 0;

        // --- FLOATING SITE BADGE ABOVE BOMB ---
        const currentSite = resolvedSite || (bombData && bombData.m_bomb_site) || "A";
        const siteText = `SITE ${currentSite}`;
        this.ctx.font = "bold 9px 'Inter', sans-serif";
        const stw = this.ctx.measureText(siteText).width + 12;
        this.ctx.fillStyle = "rgba(10, 14, 22, 0.92)";
        this.ctx.strokeStyle = mc;
        this.ctx.lineWidth = 1.2;
        this.ctx.beginPath();
        this.ctx.roundRect(-stw / 2, -30, stw, 16, 4);
        this.ctx.fill();
        this.ctx.stroke();

        this.ctx.fillStyle = "#ffaa00";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.fillText(siteText, 0, -22);

        // --- SMALL BOMB TIMER BADGE DIRECTLY UNDER BOMB MARKER ---
        const timerVal = this.getEffectiveBombTimer();
        const timerStr = this.formatBombTime(timerVal);

        this.ctx.font = "bold 11px 'JetBrains Mono', monospace";
        const btw = Math.max(46, this.ctx.measureText(timerStr).width + 10);

        this.ctx.fillStyle = "rgba(10, 14, 22, 0.92)";
        this.ctx.strokeStyle = timerVal < 5 ? COLORS.danger : COLORS.caution;
        this.ctx.lineWidth = 1.5;
        this.ctx.beginPath();
        this.ctx.roundRect(-btw / 2, 16, btw, 18, 5);
        this.ctx.fill();
        this.ctx.stroke();

        this.ctx.fillStyle = timerVal < 5 ? "#ff4444" : "#ffffff";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.fillText(timerStr, 0, 25);

        // --- DEFUSE STATUS SUB-BADGE UNDER TIMER WHEN DEFUSING ---
        if (defusing) {
            const dv = this.getEffectiveDefuseTimer();
            const hasKit = bombData && bombData.m_defuser_has_kit !== false;
            const canDefuse = bombData && bombData.m_can_defuse_in_time !== false;

            const kitStr = hasKit ? "KIT" : "NO KIT";
            const defStatusStr = canDefuse ? "CAN DEFUSE" : "NO TIME!";
            const defFullText = `DEF ${dv.toFixed(1)}s • ${kitStr} • ${defStatusStr}`;

            this.ctx.font = "bold 9px 'JetBrains Mono', monospace";
            const dtw = this.ctx.measureText(defFullText).width + 12;

            const badgeBg = canDefuse ? "rgba(6, 78, 59, 0.92)" : "rgba(127, 29, 29, 0.95)";
            const badgeBorder = canDefuse ? "#10b981" : COLORS.danger;

            this.ctx.fillStyle = badgeBg;
            this.ctx.strokeStyle = badgeBorder;
            this.ctx.lineWidth = 1.5;
            this.ctx.beginPath();
            this.ctx.roundRect(-dtw / 2, 38, dtw, 18, 5);
            this.ctx.fill();
            this.ctx.stroke();

            this.ctx.fillStyle = canDefuse ? "#6ee7b7" : "#fca5a5";
            this.ctx.textAlign = "center";
            this.ctx.textBaseline = "middle";
            this.ctx.fillText(defFullText, 0, 47);
        }

        this.ctx.restore();
    }

    drawDroppedC4(x, y) {
        this.ctx.save();
        this.ctx.translate(x, y);

        const time = performance.now() * 0.005;
        const pulse = 1.0 + Math.sin(time) * 0.22;

        // Glowing outer yellow aura pulse
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 16 * pulse, 0, Math.PI * 2);
        this.ctx.fillStyle = "rgba(234, 179, 8, 0.30)";
        this.ctx.fill();

        // Pulsing yellow ring
        this.ctx.strokeStyle = "rgba(234, 179, 8, 0.85)";
        this.ctx.shadowColor = "#eab308";
        this.ctx.shadowBlur = 12;
        this.ctx.lineWidth = 1.5;
        this.ctx.setLineDash([3, 3]);
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 12, 0, Math.PI * 2);
        this.ctx.stroke();
        this.ctx.setLineDash([]);

        // Diamond C4 Icon Body
        this.ctx.fillStyle = "#eab308";
        this.ctx.beginPath();
        this.ctx.moveTo(0, -7);
        this.ctx.lineTo(7, 0);
        this.ctx.lineTo(0, 7);
        this.ctx.lineTo(-7, 0);
        this.ctx.closePath();
        this.ctx.fill();

        // Inner white dot
        this.ctx.fillStyle = "#ffffff";
        this.ctx.beginPath();
        this.ctx.arc(0, 0, 2.5, 0, Math.PI * 2);
        this.ctx.fill();
        this.ctx.shadowBlur = 0;

        // Floating DROPPED C4 Badge Label
        this.ctx.font = "bold 9px 'Inter', sans-serif";
        const label = "C4 DROPPED";
        const tw = this.ctx.measureText(label).width;

        this.ctx.fillStyle = "rgba(10, 14, 22, 0.92)";
        this.ctx.strokeStyle = "rgba(234, 179, 8, 0.8)";
        this.ctx.lineWidth = 1;
        this.ctx.beginPath();
        this.ctx.roundRect(-tw / 2 - 6, -26, tw + 12, 16, 4);
        this.ctx.fill();
        this.ctx.stroke();

        this.ctx.fillStyle = "#eab308";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.fillText(label, 0, -18);

        this.ctx.restore();
    }
}

function startRadarApp() {
    if (!window.radarApp) {
        window.radarApp = new CS2RadarUI();
    }
}

if (document.readyState === "interactive" || document.readyState === "complete") {
    startRadarApp();
} else {
    window.addEventListener("DOMContentLoaded", startRadarApp);
}