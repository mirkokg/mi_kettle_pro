/*
 * Mi Kettle Pro Card — Lovelace card styled after the Mi Home "Mi Smart Kettle Pro" screen.
 * All colours / thresholds / animation params extracted from the Mi Home RN plugin (yunmi.kettle.v12).
 *
 * Background (10079.js listeners + 10232.js changeBackgroundColor):
 *   disconnected -> updateStatus(-1,-1) -> navy #21334A, animation off
 *   error > 0    -> updateStatus(3,0)   -> blue #4061DA
 *   else         -> by TEMPERATURE (10238/10079 getTempLevel): bgIndex = tempLevel + 1
 *       temp<=40 cold  base #4061DA glow #A3E5FF
 *       40<=80   warm  base #FF7D00 glow #FFC564
 *       temp>80  hot   base #D2290C glow #FFC382
 * Bubbles + waves (10238.js getBubbleStatus) — driven by TEMP LEVEL, run whenever connected:
 *       disconnected: all off
 *       cold: colour #AEE7FF, bubble 3000ms (gentle)
 *       warm: colour #FFF6B0, bubble 1500ms (most vigorous)
 *       hot:  colour #FFF6B0, bubble 2000ms
 *   Waves: two layers scroll opposite dirs; +10px/tick cold, +20px/tick warm (10235.js).
 * Wave path: exact port of 10235.js getWavePath (d1 bezierY=5, d2 bezierY=20).
 * Dark mode (22432/22858 DynamicColor): sheet #fff->#000. Accent #FFB921, slider h46 r23 (10115.js).
 */

const ACCENT = "#FFB921";
const PRESET_COUNT = 5;

const STATUS_LABEL = {
  idle: "Idling…", heating: "Heating…", boiling: "Boiling…",
  keeping_warm: "Keeping warm…", cooling_down: "Cooling down…", sensor_fault: "Sensor fault",
};

// --- exact port of 10235.js getWavePath ---
function wavePath(width, height, toSurfaceBottom, bezierPointY, waveNum) {
  waveNum = waveNum || 1;
  const tpl = "M{x} {y}L{x3} {y3}Q{x1} {y1} {x2} {y2}T{x4} {y4}L{x5} {y5}";
  const displayWidth = width / 2;
  let d = "";
  for (let i = 0; i < 2; i++) {
    const startX = (i * width) / 2;
    for (let j = 0; j < waveNum; j++) {
      const beginY = height - toSurfaceBottom;
      const waveWidth = displayWidth / waveNum;
      const beginX = startX + waveWidth * j;
      const o = { x: beginX, y: height, x3: beginX, y3: beginY, x1: beginX + waveWidth / 4, y1: bezierPointY,
        x2: beginX + waveWidth / 2, y2: beginY, x4: beginX + waveWidth, y4: beginY, x5: beginX + waveWidth, y5: height };
      let s = tpl;
      for (const k in o) s = s.replace(new RegExp("{" + k + "}", "g"), o[k]);
      d += s;
    }
  }
  return d;
}
const WAVE_W = 1200, WAVE_H = 51, WAVE_SURF = 35, WAVE_TILE = 600;
const D1 = wavePath(WAVE_W, WAVE_H, WAVE_SURF, 5, 1);
const D2 = wavePath(WAVE_W, WAVE_H, WAVE_SURF, 20, 1);

// level -> visual params
const LEVELS = {
  off:  { base: "#21334A", glow: "#21334A", wave: "#8fa6c4", bub: "rgba(255,255,255,0.18)", bubdur: 0,    wavedur: 0 },
  cold: { base: "#4061DA", glow: "#A3E5FF", wave: "#AEE7FF", bub: "rgba(174,231,255,0.55)", bubdur: 3,    wavedur: 6 },
  warm: { base: "#FF7D00", glow: "#FFC564", wave: "#FFF6B0", bub: "rgba(255,246,176,0.60)", bubdur: 1.5,  wavedur: 3 },
  hot:  { base: "#D2290C", glow: "#FFC382", wave: "#FFF6B0", bub: "rgba(255,246,176,0.60)", bubdur: 2,    wavedur: 3 },
};

class MiKettleProLayout extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    const p = this._config.prefix || "mi_smart_kettle_pro";
    this._ent = {
      temp: this._config.current_temperature || `sensor.${p}_current_temperature`,
      status: this._config.status || `sensor.${p}_status`,
      fault: this._config.fault || `sensor.${p}_fault`,
      select: this._config.active_preset || `select.${p}_active_preset`,
      presetTemp: (n) => (this._config.preset_temperatures || [])[n - 1] || `number.${p}_preset_${n}_temperature`,
      presetDur: (n) => (this._config.preset_durations || [])[n - 1] || `number.${p}_preset_${n}_keep_warm_time`,
      // Boil / Keep warm exist only on kettles with the patched firmware.
      boil: this._config.boil, keep_warm: this._config.keep_warm,
    };
    // v13-v16 plugin: same screen without the wave animation.
    this._noWaves = this._config.family === "spec";
    this._title = this._config.name || "Mi Smart Kettle Pro";
    this._built = false;
    this._dragging = null;
    this._busy = {};
  }

  set hass(hass) { this._hass = hass; if (!this._built) this._build(); this._update(); }
  getCardSize() { return 8; }

  _state(id) { return this._hass && this._hass.states[id]; }
  _st(id) { const s = this._state(id); return s ? s.state : undefined; }
  _avail(id) { const v = this._st(id); return v !== undefined && v !== "unavailable" && v !== "unknown"; }
  _attr(id, a) { const s = this._state(id); return s && s.attributes ? s.attributes[a] : undefined; }
  _num(id) { const n = parseFloat(this._st(id)); return Number.isNaN(n) ? null : n; }
  _activePreset() { const n = parseInt(this._st(this._ent.select), 10); return n >= 1 && n <= PRESET_COUNT ? n : 1; }
  _call(d, s, data) { if (this._hass) this._hass.callService(d, s, data); }

  _build() {
    this._built = true;
    this.innerHTML = `
      <style>
        ha-card.mkp { overflow: hidden; border-radius: 16px; padding: 0;
          --sheet:#fff; --fg:#333; --fg2:#666; --gborder:#E4E4E4; --gtext:#B2B2B2;
          --track:rgba(223,226,227,0.45); --endmax:#B2B2B2;
          --mkp-glow:#21334A; --mkp-base:#21334A;
          transition: --mkp-glow 2s ease, --mkp-base 2s ease, --bubcolor 2s ease;
          background: linear-gradient(180deg, var(--mkp-base) 0%, var(--mkp-glow) 100%); }
        ha-card.mkp.dark {
          --sheet:#000; --fg:#fff; --fg2:#9A9A9A; --gborder:#3A3A3C; --gtext:#8E8E93;
          --track:rgba(255,255,255,0.14); --endmax:#8E8E93; }

        /* Registered custom properties are typed as <color>, so they interpolate —
           transitioning them cross-fades the gradient instead of hard-cutting. */
        @property --mkp-glow { syntax: "<color>"; inherits: true; initial-value: #21334A; }
        @property --mkp-base { syntax: "<color>"; inherits: true; initial-value: #21334A; }
        @property --bubcolor { syntax: "<color>"; inherits: true; initial-value: rgba(255,255,255,0.18); }

        .mkp-hero { position: relative; z-index: 1; padding: 26px 20px 60px; text-align: center; color: #fff; }
        .mkp-hero > .mkp-fg { position: relative; z-index: 3; }
        .mkp-hero .decor { position: absolute; z-index: 0; border-radius: 50%;
          background: rgba(255,255,255,0.09); pointer-events: none; }
        .mkp-hero .d1 { width: 150px; height: 150px; left: -30px; bottom: 30px; }
        .mkp-hero .d2 { width: 80px; height: 80px; right: 18px; bottom: 70px; background: rgba(255,255,255,0.07); }
        .mkp-hero .d3 { width: 46px; height: 46px; left: 74px; top: 74px; background: rgba(255,255,255,0.06); }

        .mkp-waves { position: absolute; left: 0; right: 0; bottom: -4px; height: ${WAVE_H}px;
          z-index: 1; overflow: hidden; pointer-events: none; }
        .mkp-waves svg { position: absolute; left: 0; bottom: 0; width: ${WAVE_W}px; height: ${WAVE_H}px; will-change: transform; }
        .mkp-waves .w1 { opacity: .34; animation: mkp-w1 var(--wavedur, 6s) linear infinite; }
        .mkp-waves .w2 { opacity: .22; animation: mkp-w2 var(--wavedur, 6s) linear infinite; }
        .mkp-waves path { transition: fill 2s ease; }
        .mkp-hero.lvloff .mkp-waves svg { animation: none; }
        @keyframes mkp-w1 { from { transform: translateX(0); } to { transform: translateX(-${WAVE_TILE}px); } }
        @keyframes mkp-w2 { from { transform: translateX(-${WAVE_TILE}px); } to { transform: translateX(0); } }

        .mkp-bubbles { position: absolute; inset: 0; z-index: 2; overflow: hidden; pointer-events: none; }
        .mkp-bubbles .bub { position: absolute; bottom: 34px; border-radius: 50%;
          background: var(--bubcolor, rgba(255,255,255,0.22)); opacity: 0;
          animation: mkp-rise calc(var(--bubdur, 3s) * var(--f)) ease-in var(--delay) infinite; }
        .mkp-hero.lvloff .mkp-bubbles .bub { animation: none; }
        @keyframes mkp-rise {
          0% { transform: translateY(0) scale(.5); opacity: 0; }
          15% { opacity: .55; } 75% { opacity: .4; }
          100% { transform: translateY(-195px) scale(1.12); opacity: 0; } }

        .mkp-title { font-size: 17px; font-weight: 600; margin-bottom: 20px; }
        .mkp-caption { font-size: 14px; opacity: .95; }
        .mkp-temp { font-weight: 300; line-height: 1; margin: 6px 0 4px; }
        .mkp-temp .big { font-size: 72px; } .mkp-temp .unit { font-size: 24px; position: relative; top: 14px; margin-left: 2px; }
        .mkp-status { font-size: 15px; opacity: .95; min-height: 20px; }

        /* white panel inset 10px (g_space) so the animated background shows on all sides */
        .mkp-sheet { position: relative; z-index: 2; background: var(--sheet); border-radius: 16px;
          margin: -30px 10px 10px; padding: 22px 20px 20px; }
        .mkp-h { font-size: 15px; font-weight: 500; color: var(--fg); margin: 0 0 16px; }
        .mkp-actions { display: flex; gap: 12px; margin: 0 0 22px; }
        .mkp-act { flex: 1; height: 46px; border-radius: 23px; border: none; padding: 0 12px; background: var(--track);
          color: var(--fg); font: inherit; font-size: 15px; display: flex; align-items: center; justify-content: center;
          gap: 8px; cursor: pointer; -webkit-tap-highlight-color: transparent;
          transition: background .2s, color .2s, opacity .2s, transform .1s; }
        .mkp-act svg { width: 22px; height: 22px; flex: none; }
        .mkp-act:active:not([disabled]) { transform: scale(.97); }
        .mkp-act.on { background: ${ACCENT}; color: #fff; }
        .mkp-act[disabled] { opacity: .4; cursor: default; }
        .mkp-act.busy { animation: mkp-pulse 1s ease-in-out infinite; }
        @keyframes mkp-pulse { 50% { opacity: .55; } }
        .mkp-gears { display: flex; justify-content: space-between; margin-bottom: 20px; }
        .mkp-gear { width: 46px; height: 46px; border-radius: 50%; display: flex; align-items: center;
          justify-content: center; cursor: pointer; border: 1px solid #B0B6B8; color: #B0B6B8;
          background: transparent; transition: all .15s; user-select: none; line-height: 1; }
        .mkp-gear .t { font-size: 17px; font-weight: 400; letter-spacing: 0; }
        .mkp-gear .u { font-size: 9px; font-weight: 500; align-self: flex-start; margin-top: 6px; margin-left: 1.5px; }
        .mkp-gear.active { background: ${ACCENT}; border-color: ${ACCENT}; color: #fff; }

        .mkp-row { margin-bottom: 18px; }
        .mkp-row .lbl { font-size: 14px; color: var(--fg); margin-bottom: 10px; }
        .mkp-row .lbl .sep { color: var(--gborder); margin: 0 8px; } .mkp-row .lbl .val { color: var(--fg2); }
        .mkp-slider { position: relative; height: 46px; border-radius: 23px; background: var(--track); overflow: hidden; }
        .mkp-slider .fill { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 23px; background: ${ACCENT}; width: 0%; }
        .mkp-slider .endmin { position: absolute; left: 18px; top: 0; bottom: 0; display: flex; align-items: center; font-size: 13px; color: rgba(255,255,255,0.85); z-index: 2; transition: opacity .15s; }
        .mkp-slider .endmax { position: absolute; right: 18px; top: 0; bottom: 0; display: flex; align-items: center; font-size: 13px; color: var(--endmax); z-index: 1; transition: opacity .15s; }
        .mkp-slider .knob { position: absolute; top: 50%; width: 36px; height: 36px; border-radius: 50%; background: #fff; box-shadow: 0 2px 6px rgba(0,0,0,0.20); transform: translate(-50%, -50%); z-index: 3; left: 23px; }
        .mkp-slider input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; z-index: 4; }
      </style>
      <ha-card class="mkp">
        <div class="mkp-hero">
          <div class="decor d1"></div><div class="decor d2"></div><div class="decor d3"></div>
          <div class="mkp-waves">
            <svg class="w1" viewBox="0 0 ${WAVE_W} ${WAVE_H}" preserveAspectRatio="none"><path d="${D1}"/></svg>
            <svg class="w2" viewBox="0 0 ${WAVE_W} ${WAVE_H}" preserveAspectRatio="none"><path d="${D2}"/></svg>
          </div>
          <div class="mkp-bubbles" id="mkp-bubbles"></div>
          <div class="mkp-fg">
            <div class="mkp-title">${this._title}</div>
            <div class="mkp-caption">Current temperature</div>
            <div class="mkp-temp"><span class="big" id="mkp-big">—</span><span class="unit">°C</span></div>
            <div class="mkp-status" id="mkp-status"></div>
          </div>
        </div>
        <div class="mkp-sheet">
          ${this._ent.boil || this._ent.keep_warm ? `<div class="mkp-actions">
            ${this._ent.boil ? `<button class="mkp-act" data-k="boil">${svg("boil")}<span>Boil</span></button>` : ""}
            ${this._ent.keep_warm ? `<button class="mkp-act" data-k="keep_warm">${svg("cup")}<span>Keep warm</span></button>` : ""}
          </div>` : ""}
          <div class="mkp-h">Keep warm settings</div>
          <div class="mkp-gears" id="mkp-gears"></div>
          <div class="mkp-row">
            <div class="lbl">Temperature<span class="sep">|</span><span class="val" id="mkp-tval"></span></div>
            <div class="mkp-slider" id="mkp-tslider"><div class="fill"></div><div class="endmin"></div><div class="endmax"></div><div class="knob"></div><input type="range"/></div>
          </div>
          <div class="mkp-row">
            <div class="lbl">Duration<span class="sep">|</span><span class="val" id="mkp-dval"></span></div>
            <div class="mkp-slider" id="mkp-dslider"><div class="fill"></div><div class="endmin"></div><div class="endmax"></div><div class="knob"></div><input type="range"/></div>
          </div>
        </div>
      </ha-card>`;

    const bub = this.querySelector("#mkp-bubbles");
    const specs = [[12,"12%",1.0,0],[8,"24%",1.2,1.2],[16,"40%",0.85,.4],[10,"55%",1.1,2],[14,"68%",0.95,.8],[9,"80%",1.25,1.6],[13,"90%",0.9,2.4],[7,"33%",1.3,3]];
    for (const [d, left, f, delay] of specs) {
      const b = document.createElement("div");
      b.className = "bub";
      b.style.width = b.style.height = `${d}px`;
      b.style.left = left;
      b.style.setProperty("--f", f);
      b.style.setProperty("--delay", `${delay}s`);
      bub.appendChild(b);
    }

    const gearsEl = this.querySelector("#mkp-gears");
    this._gearEls = [];
    for (let n = 1; n <= PRESET_COUNT; n++) {
      const g = document.createElement("div");
      g.className = "mkp-gear";
      g.innerHTML = `<span class="t">—</span><span class="u">°C</span>`;
      g.addEventListener("click", () => this._call("select", "select_option", { entity_id: this._ent.select, option: String(n) }));
      gearsEl.appendChild(g);
      this._gearEls.push(g);
    }

    this._actEls = {};
    this.querySelectorAll(".mkp-act").forEach((el) => {
      this._actEls[el.dataset.k] = el;
      el.addEventListener("click", () => this._press(el.dataset.k));
    });

    this._wire("#mkp-tslider", "temp", (v) => this._call("number", "set_value", { entity_id: this._ent.presetTemp(this._activePreset()), value: v }));
    this._wire("#mkp-dslider", "dur", (v) => this._call("number", "set_value", { entity_id: this._ent.presetDur(this._activePreset()), value: v }));
  }

  // Like the kettle's buttons: the integration decides from the status whether a
  // press boils, stops, keeps warm or switches over. The button pulses until the
  // press has finished and the status has changed (a switch goes through idle).
  _press(k) {
    if (this._busy[k] || !this._hass) return;
    const b = { from: this._st(this._ent.status), settled: false };
    const clear = () => { if (this._busy[k] === b) { clearTimeout(b.timer); delete this._busy[k]; this._update(); } };
    b.timer = setTimeout(clear, 10000);
    this._busy[k] = b;
    this._update();
    Promise.resolve(this._hass.callService("button", "press", { entity_id: this._ent[k] })).then(() => {
      b.settled = true;
      if (this._busy[k] === b) this._update();
    }, (err) => {
      clear();
      this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true,
        detail: { message: (err && err.message) || "The kettle didn't respond" } }));
    });
  }

  _updateActions(lvl, raw) {
    const on = { boil: raw === "heating", keep_warm: ["boiling", "cooling_down", "keeping_warm"].includes(raw) };
    for (const [k, el] of Object.entries(this._actEls || {})) {
      const b = this._busy[k];
      if (b && b.settled && raw !== b.from) { clearTimeout(b.timer); delete this._busy[k]; }
      // A button's state is "unknown" until its first press: only "unavailable" disables it.
      const s = this._st(this._ent[k]);
      const usable = lvl !== "off" && s !== undefined && s !== "unavailable";
      el.disabled = !usable;
      el.classList.toggle("on", usable && on[k]);
      el.classList.toggle("busy", usable && !!this._busy[k]);
    }
  }

  _wire(sel, key, commit) {
    const root = this.querySelector(sel);
    const input = root.querySelector("input");
    input.addEventListener("input", () => {
      this._dragging = key;
      const unit = key === "temp" ? "°C" : " h";
      this._paint(root, parseFloat(input.min), parseFloat(input.max), parseFloat(input.value), unit);
      if (key === "temp") this.querySelector("#mkp-tval").textContent = `${Math.round(parseFloat(input.value))}°C`;
      else this.querySelector("#mkp-dval").textContent = `Keep warm continuously for ${input.value} h`;
    });
    const end = () => { commit(parseFloat(input.value)); this._dragging = null; };
    input.addEventListener("change", end);
    input.addEventListener("pointerup", end);
  }

  _paint(root, min, max, val, unit) {
    const pct = max > min ? Math.max(0, Math.min(1, (val - min) / (max - min))) : 0;
    // Knob (34px, r=17) is inset 6px from the pill ends; the orange fill WRAPS the knob,
    // ending 6px past the knob's right edge — so the knob sits inside the fill and both
    // grow together while dragging (matches the Mi Home reference slider).
    const travel = `${pct} * (100% - 46px)`;              // 46 = 2 * (6 margin + 17 radius)
    root.querySelector(".knob").style.left = `calc(23px + ${travel})`;
    root.querySelector(".fill").style.width = `calc(46px + ${travel})`;
    root.querySelector(".endmin").textContent = `${min}${unit}`;
    root.querySelector(".endmax").textContent = `${max}${unit}`;
    // fade an end label out when the knob would overlap it
    const w = root.clientWidth || 300;
    const knobLeft = 5 + pct * (w - 46);
    const knobRight = 41 + pct * (w - 46);
    root.querySelector(".endmin").style.opacity = knobLeft < 74 ? "0" : "1";
    root.querySelector(".endmax").style.opacity = knobRight > (w - 74) ? "0" : "1";
  }

  _level() {
    // disconnected -> off ; error -> cold(blue) ; else by temp
    if (!this._avail(this._ent.temp)) return "off";
    const faultRaw = this._st(this._ent.fault);
    const faulted = this._st(this._ent.status) === "sensor_fault" ||
      (faultRaw !== undefined && faultRaw !== "none" && faultRaw !== "None" && faultRaw !== "0" && this._avail(this._ent.fault));
    if (faulted) return "cold";
    const t = this._num(this._ent.temp);
    if (t === null) return "off";
    if (t <= 40) return "cold";
    if (t <= 80) return "warm";
    return "hot";
  }

  _update() {
    if (!this._built || !this._hass) return;
    const card = this.querySelector("ha-card.mkp");
    const hero = this.querySelector(".mkp-hero");

    // dark mode follows HA theme
    const dark = !!(this._hass.themes && this._hass.themes.darkMode);
    card.classList.toggle("dark", dark);

    const lvl = this._level();
    const L = LEVELS[lvl];
    // gradient props live on the CARD so the FULL-card background (visible around the
    // inset sheet) cross-fades; typed @property values interpolate. --bubcolor inherits
    // down to the bubbles in the hero.
    card.style.setProperty("--mkp-glow", L.glow);
    card.style.setProperty("--mkp-base", L.base);
    card.style.setProperty("--bubcolor", L.bub);
    hero.style.setProperty("--bubdur", `${L.bubdur}s`);
    hero.style.setProperty("--wavedur", `${L.wavedur}s`);
    hero.classList.toggle("lvloff", lvl === "off");
    // style.fill (not the attribute) so the CSS transition on fill animates
    const waves = hero.querySelector(".mkp-waves");
    hero.querySelectorAll(".mkp-waves path").forEach((p) => { p.style.fill = L.wave; });
    // RN 10235.js: wave hidden when hot/disconnected; warm wave is shorter (height 20 vs 35)
    if (waves) { waves.style.display = (lvl === "hot" || lvl === "off" || this._noWaves) ? "none" : ""; waves.style.transformOrigin = "bottom"; waves.style.transform = `scaleY(${lvl === "warm" ? 0.57 : 1})`; }

    const t = this._num(this._ent.temp);
    this.querySelector("#mkp-big").textContent = t === null ? "—" : Math.round(t);
    const raw = this._st(this._ent.status);
    this.querySelector("#mkp-status").textContent =
      lvl === "off" ? "Not connected" : (STATUS_LABEL[raw] || (raw ? raw.replace(/_/g, " ") : ""));
    this._updateActions(lvl, raw);

    const active = this._activePreset();
    for (let n = 1; n <= PRESET_COUNT; n++) {
      const el = this._gearEls[n - 1];
      const pt = this._num(this._ent.presetTemp(n));
      el.querySelector(".t").textContent = pt === null ? "—" : Math.round(pt);
      el.classList.toggle("active", n === active);
    }

    this._sync("#mkp-tslider", "temp", this._ent.presetTemp(active), "#mkp-tval", "°C", (v) => `${Math.round(v)}°C`);
    this._sync("#mkp-dslider", "dur", this._ent.presetDur(active), "#mkp-dval", " h", (v) => `Keep warm continuously for ${v} h`);
  }

  _sync(sel, key, entId, valSel, unit, fmt) {
    const root = this.querySelector(sel);
    const input = root.querySelector("input");
    const mn = this._attr(entId, "min"), mx = this._attr(entId, "max"), sp = this._attr(entId, "step");
    if (mn !== undefined) input.min = mn;
    if (mx !== undefined) input.max = mx;
    if (sp !== undefined) input.step = sp;
    const v = this._num(entId);
    if (v !== null && this._dragging !== key) {
      input.value = v;
      this._paint(root, parseFloat(input.min), parseFloat(input.max), v, unit);
      this.querySelector(valSel).textContent = fmt(v);
    } else if (v === null) {
      this.querySelector(valSel).textContent = "—";
    }
  }
}

customElements.define("mi-kettle-layout-pro", MiKettleProLayout);

/* ===================================================================================
 * Shared helpers for the Mi Kettle (yunmi.kettle.v1-v7) layouts.
 * Icons are drawn here as line SVGs, after the shapes in the Mi Home plugins.
 * =================================================================================== */
const ICON = {
  cup: '<path d="M5 9h11v4a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5z"/><path d="M16 10.5h1.5a2.2 2.2 0 0 1 0 4.4H16"/><path d="M8 3.5c-.8 1 .8 1.6 0 2.8M11.5 3.5c-.8 1 .8 1.6 0 2.8"/><path d="M4 21h14"/>',
  teapot: '<path d="M6 10h10v3.5a5 5 0 0 1-5 5 5 5 0 0 1-5-5z"/><path d="M16 11.5l3.5-2.5v2l-3.5 3"/><path d="M6 11.5H4.5a2 2 0 0 0 0 4H6.5"/><path d="M8.5 10V8.2h5V10M11 8.2V6.5"/>',
  bowl: '<path d="M3.5 11h17a8.5 8.5 0 0 1-17 0z"/><path d="M14 11l4.5-7"/><path d="M9 20.5h6"/>',
  bottle: '<path d="M8.5 9h7v10a2.5 2.5 0 0 1-2.5 2.5h-2A2.5 2.5 0 0 1 8.5 19z"/><path d="M9.5 9V6.5h5V9M11 6.5V3.5h2v3"/><path d="M8.5 13h3M8.5 16h3"/>',
  sachet: '<path d="M6 4.5l8.5 2.5-2.5 8.5-6-1.8z"/><path d="M13.5 18v.6M15 20.5v.6M12 20.8v.6"/>',
  custom: '<path d="M2.5 12h6.5M15 12h6.5"/><circle cx="12" cy="12" r="3"/>',
  boilCool: '<path d="M2.5 19l5.5-13 4.5 9"/><circle cx="15" cy="15" r="1.2" fill="currentColor"/><path d="M18 15h3.5"/>',
  warmUp: '<path d="M2.5 19l7-7"/><circle cx="11.5" cy="11" r="1.2" fill="currentColor"/><path d="M14.5 11h7"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  flask: '<path d="M9.5 3.5h5M10.5 3.5v5L5.5 18a2 2 0 0 0 1.8 2.9h9.4a2 2 0 0 0 1.8-2.9l-5-9.5v-5"/><path d="M7.6 14.5h8.8" />',
  link: '<circle cx="12" cy="12" r="9.5"/><path d="M10.5 13.5l3-3"/><path d="M9.6 11.2l-1.3 1.3a2 2 0 0 0 2.8 2.8l1.3-1.3M14.4 12.8l1.3-1.3a2 2 0 0 0-2.8-2.8l-1.3 1.3"/>',
  broken: '<rect x="1.8" y="9.2" width="10" height="5.6" rx="2.8" transform="rotate(-45 6.8 12)"/><rect x="12.2" y="9.2" width="10" height="5.6" rx="2.8" transform="rotate(-45 17.2 12)"/><path d="M11 6.5l-.6-2.2M13.5 7l1.3-1.8M10.5 17l-1.3 1.8M13 17.5l.6 2.2"/>',
  chevron: '<path d="M9.5 6l6 6-6 6"/>',
  kettle: '<path fill="currentColor" stroke="none" d="M7 9h9.5l1.2 9.5a1.5 1.5 0 0 1-1.5 1.7H7.3a1.5 1.5 0 0 1-1.5-1.7zM16.5 10.5l3-1.5.5 1-2.7 2.3zM9 7.3h5.5V9H9z"/><path d="M10 5c-.7-.8.6-1.6 0-2.5M13 5c-.7-.8.6-1.6 0-2.5"/>',
  boil: '<path d="M8 10.5h7.5l1.8 8.3a1.4 1.4 0 0 1-1.4 1.7H7.6a1.4 1.4 0 0 1-1.4-1.7z"/><path d="M9.8 10.5V8.8h3.9v1.7"/><path d="M16.4 14.2l3-3.4"/><path d="M10.3 6.3c-.7-.8.6-1.5 0-2.6M13.3 6.3c-.7-.8.6-1.5 0-2.6"/>',
  milk: '<path d="M8.5 9h7v10a2.5 2.5 0 0 1-2.5 2.5h-2A2.5 2.5 0 0 1 8.5 19z"/><path d="M9.5 9V6.5h5V9M11 6.5V3.5h2v3"/>',
};
const svg = (name, extra = "") =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" ${extra}>${ICON[name] || ""}</svg>`;

class _KettleLayoutBase extends HTMLElement {
  setConfig(config) { this._config = config; this._built = false; this._busy = {}; }
  set hass(hass) { this._hass = hass; if (!this._built) { this._built = true; this._build(); } this._update(); }
  getCardSize() { return 8; }
  _e(key) { return this._config[key]; }
  _st(key) { const id = this._e(key); const s = id && this._hass.states[id]; return s ? s.state : undefined; }
  _avail(key) { const v = this._st(key); return v !== undefined && v !== "unavailable" && v !== "unknown"; }
  _num(key) { const n = parseFloat(this._st(key)); return Number.isNaN(n) ? null : n; }
  _on(key) { return this._st(key) === "on"; }
  _call(domain, service, key, data) {
    const id = this._e(key);
    if (id && this._hass) this._hass.callService(domain, service, { entity_id: id, ...(data || {}) });
  }
  _toggle(key, on) { this._call("switch", on ? "turn_on" : "turn_off", key); }
  _connected() { return this._avail("current_temperature"); }
  _fault() {
    const f = this._st("fault");
    return this._avail("fault") && f !== "none" ? f : null;
  }
  _dark() { return !!(this._hass && this._hass.themes && this._hass.themes.darkMode); }
  $(sel) { return this.querySelector(sel); }
}

const FAULT_TEXT = { heating: "Heating error", sensor: "Sensor error", dry_boil: "Boil dry", unknown: "Unknown error" };
const pad2 = (n) => (n < 10 && n >= 0 ? "0" : "") + n;

/* ===================================================================================
 * Mi Kettle, yunmi.kettle.v1-v5 (Mi Home plugin "mikettle"): coloured header with a
 * big temperature, then white cards: keep-warm time, water temperature with preset
 * buttons, keep-warm mode, extended warm up.
 * =================================================================================== */
const CLASSIC_PRESETS = [
  { t: 90, icon: "cup", hint: "Suitable for making coffee" },
  { t: 80, icon: "teapot", hint: "Suitable for brewing tea" },
  { t: 70, icon: "bowl", hint: "Suitable for mixing rice flour" },
  { t: 50, icon: "bottle", hint: "Suitable for preparing milk" },
  { t: 40, icon: "sachet", hint: "" },
];

class MiKettleClassicLayout extends _KettleLayoutBase {
  _build() {
    this.innerHTML = `
      <style>
        ha-card.mkc { overflow: hidden; border-radius: 16px; padding: 0; background: #f2f2f2;
          --c-title:#585858; --c-detail:#bcbcbc; --c-card:#fff; --c-band:#f2f2f2; --c-ring:rgba(0,0,0,.3); --c-glyph:#666; }
        ha-card.mkc.dark { --c-title:#e8e8e8; --c-detail:#8a8a8a; --c-card:#1c1c1e; --c-band:#000; background:#000;
          --c-ring:rgba(255,255,255,.35); --c-glyph:#bbb; }
        .mkc-head { position: relative; height: 250px; color: #fff; text-align: center; overflow: hidden;
          background: var(--mkc-bg, rgb(145,145,145)); transition: background-color 2s ease; }
        .mkc-head::after { content: ""; position: absolute; inset: 0; pointer-events: none;
          background: radial-gradient(ellipse 85% 75% at 50% 100%, rgba(255,255,255,.45), rgba(255,255,255,.02) 75%); }
        .mkc-name { position: relative; z-index: 2; padding-top: 16px; font-size: 15px; font-weight: 500; opacity: .92; }
        .mkc-main { position: absolute; z-index: 2; left: 0; right: 0; top: 52px; }
        .mkc-temp { font-size: 92px; font-weight: 500; line-height: 1; letter-spacing: -2px; font-variant-numeric: tabular-nums; }
        .mkc-temp sup { font-size: 22px; font-weight: 400; vertical-align: top; position: relative; top: 14px; margin-left: 2px; letter-spacing: 0; }
        .mkc-icon { width: 78px; height: 78px; margin: 12px auto 4px; }
        .mkc-icon svg { width: 100%; height: 100%; }
        .mkc-status { font-size: 16px; margin-top: 10px; opacity: .95; }
        .mkc-bubbles { position: absolute; inset: 0; z-index: 1; pointer-events: none; }
        .mkc-bubbles .b { position: absolute; bottom: -20px; border-radius: 50%; opacity: 0;
          background: var(--mkc-bub, #3ac1fc); animation: mkc-rise var(--d) ease-in var(--delay) infinite; }
        .mkc-head:not(.heating) .mkc-bubbles .b { animation: none; }
        @keyframes mkc-rise { 0% { transform: translateY(0) scale(.6); opacity: 0; } 15% { opacity: .75; }
          100% { transform: translateY(-260px) scale(1.15); opacity: 0; } }

        .mkc-card { background: var(--c-card); padding: 18px 20px; margin-top: 8px; }
        .mkc-card:first-of-type { margin-top: 0; }
        .mkc-row { display: flex; align-items: center; gap: 12px; }
        .mkc-row .ic { width: 26px; height: 26px; flex: none; }
        .mkc-row .ic svg { width: 100%; height: 100%; }
        .mkc-row .tx { flex: 1; min-width: 0; }
        .mkc-t { color: var(--c-title); font-size: 15px; }
        .mkc-d { color: var(--c-detail); font-size: 11.5px; margin-top: 3px; }

        .mkc-range { width: 100%; margin: 16px 0 4px; -webkit-appearance: none; appearance: none; height: 4px; border-radius: 2px;
          background: linear-gradient(90deg, #18c8ff var(--p,0%), #d9d9d9 var(--p,0%)); outline: none; }
        .mkc-range::-webkit-slider-thumb { -webkit-appearance: none; width: 22px; height: 22px; border-radius: 50%;
          background: #fff; border: 1px solid rgb(248,201,138); box-shadow: 0 1px 4px rgba(0,0,0,.2); cursor: pointer; }
        .mkc-range::-moz-range-thumb { width: 22px; height: 22px; border-radius: 50%; background: #fff;
          border: 1px solid rgb(248,201,138); box-shadow: 0 1px 4px rgba(0,0,0,.2); cursor: pointer; }
        .mkc-ends { display: flex; justify-content: space-between; color: var(--c-detail); font-size: 11px; }

        .mkc-presets { display: flex; justify-content: space-around; margin: 18px 0 6px; }
        .mkc-p { display: flex; flex-direction: column; align-items: center; gap: 6px; cursor: pointer; user-select: none; }
        .mkc-p .c { width: 50px; height: 50px; border-radius: 50%; box-shadow: inset 0 0 0 1.5px var(--c-ring);
          color: var(--c-glyph); display: flex; align-items: center; justify-content: center; transition: all .2s; }
        .mkc-p .c svg { width: 28px; height: 28px; }
        .mkc-p .l { font-size: 12px; color: var(--c-detail); }
        .mkc-p.on .c { background: #FC7A12; box-shadow: none; color: #fff; }
        .mkc-p.on .l { color: rgb(250,122,41); }
        .mkc-p.custom { cursor: default; }

        .mkc-modes { display: flex; gap: 10px; margin-top: 4px; }
        .mkc-m { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 6px 4px; cursor: pointer;
          text-align: center; font-size: 12px; color: var(--c-detail); }
        .mkc-m .c { width: 50px; height: 50px; border-radius: 50%; box-shadow: inset 0 0 0 1.5px var(--c-ring); color: var(--c-glyph);
          display: flex; align-items: center; justify-content: center; transition: all .2s; }
        .mkc-m .c svg { width: 28px; height: 28px; }
        .mkc-m.on { color: #18ade5; } .mkc-m.on .c { background: #18ADE5; color: #fff; box-shadow: none; }
        .mkc-sub { display: flex; align-items: center; gap: 12px; margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--c-band); }

        .mkc-sw { width: 44px; height: 24px; border-radius: 12px; background: #f0f0f0; position: relative; flex: none; cursor: pointer; transition: background .2s; }
        .mkc-sw::after { content: ""; position: absolute; top: 2px; left: 2px; width: 20px; height: 20px; border-radius: 50%;
          background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.25); transition: transform .2s; }
        .mkc-sw.on { background: rgb(86,165,247); } .mkc-sw.on::after { transform: translateX(20px); }
        ha-card.mkc.dark .mkc-sw:not(.on) { background: #3a3a3c; }
        .mkc-off .mkc-card { opacity: .5; pointer-events: none; }
      </style>
      <ha-card class="mkc">
        <div class="mkc-head">
          <div class="mkc-bubbles"></div>
          <div class="mkc-name"></div>
          <div class="mkc-main">
            <div class="mkc-temp"><span id="mkc-num">--</span><sup>℃</sup></div>
            <div class="mkc-icon" hidden></div>
            <div class="mkc-status"></div>
          </div>
        </div>
        <div class="mkc-body">
          <div class="mkc-card">
            <div class="mkc-row"><div class="ic" style="color:#10A9EA">${svg("clock")}</div>
              <div class="tx"><div class="mkc-t">Keep warm time</div><div class="mkc-d" id="mkc-hours-d"></div></div></div>
            <input class="mkc-range" id="mkc-hours" type="range" min="1" max="12" step="0.5">
            <div class="mkc-ends"><span>1 hour</span><span>12 hours</span></div>
          </div>
          <div class="mkc-card">
            <div class="mkc-row"><div class="ic" style="color:#FC7A12">${svg("flask")}</div>
              <div class="tx"><div class="mkc-t">Water temperature</div><div class="mkc-d" id="mkc-temp-d"></div></div></div>
            <div class="mkc-presets" id="mkc-presets"></div>
            <input class="mkc-range" id="mkc-temp" type="range" min="40" max="90" step="5">
            <div class="mkc-ends"><span>40℃</span><span>90℃</span></div>
          </div>
          <div class="mkc-card">
            <div class="mkc-t" style="margin-bottom:12px">Keep-warm mode</div>
            <div class="mkc-modes">
              <div class="mkc-m" data-mode="0"><div class="c">${svg("boilCool")}</div>Cool down to the set temperature</div>
              <div class="mkc-m" data-mode="1"><div class="c">${svg("warmUp")}</div>Warm up to the set temperature</div>
            </div>
            <div class="mkc-sub" id="mkc-noreboil">
              <div class="tx" style="flex:1"><div class="mkc-t">Do not boil again</div>
                <div class="mkc-d">Press the Warm up button to warm up the water</div></div>
              <div class="mkc-sw" id="mkc-noreboil-sw"></div>
            </div>
          </div>
          <div class="mkc-card">
            <div class="mkc-row"><div class="tx"><div class="mkc-t">Extended warm up</div>
              <div class="mkc-d">Keep the water warm after you pick up the kettle and return it to its base (45℃ or higher)</div></div>
              <div class="mkc-sw" id="mkc-memory-sw"></div></div>
          </div>
        </div>
      </ha-card>`;
    this.$(".mkc-name").textContent = this._config.name || "Mi Kettle";
    const bub = this.$(".mkc-bubbles");
    for (let i = 0; i < 14; i++) {
      const b = document.createElement("div");
      const d = 6 + ((i * 7) % 13);
      b.className = "b"; b.style.width = b.style.height = `${d}px`; b.style.left = `${(i * 37) % 96}%`;
      b.style.setProperty("--d", `${2.2 + ((i * 3) % 5) * 0.35}s`); b.style.setProperty("--delay", `${(i * 0.37) % 2.6}s`);
      bub.appendChild(b);
    }
    const presets = this.$("#mkc-presets");
    this._presetEls = [];
    for (const p of CLASSIC_PRESETS.slice(0, 3)) {
      const el = document.createElement("div");
      el.className = "mkc-p"; el.innerHTML = `<div class="c">${svg(p.icon)}</div><div class="l">${p.t}℃</div>`;
      el.addEventListener("click", () => this._setTemp(p.t));
      presets.appendChild(el); this._presetEls.push([p.t, el]);
    }
    const custom = document.createElement("div");
    custom.className = "mkc-p custom"; custom.innerHTML = `<div class="c">${svg("custom")}</div><div class="l">Custom</div>`;
    presets.appendChild(custom); this._customEl = custom;

    this._range("#mkc-hours", "keep_warm_hours", (v) => `Keep warm ${v} h`, "#mkc-hours-d");
    this._range("#mkc-temp", "keep_warm_temperature", (v) => this._tempText(v), "#mkc-temp-d");
    this.querySelectorAll(".mkc-m").forEach((m) => m.addEventListener("click", () =>
      this._call("select", "select_option", "keep_warm_type", { option: m.dataset.mode === "0" ? "boil_then_cool" : "heat_up" })));
    this.$("#mkc-noreboil-sw").addEventListener("click", () => this._toggle("no_reboil", !this._on("no_reboil")));
    this.$("#mkc-memory-sw").addEventListener("click", () => this._toggle("memory", !this._on("memory")));
  }

  _tempText(t) {
    const p = CLASSIC_PRESETS.find((x) => x.t === Math.round(t));
    return `${Math.round(t)} ℃${p && p.hint ? "  " + p.hint : ""}`;
  }

  _setTemp(t) { this._call("number", "set_value", "keep_warm_temperature", { value: t }); }

  _range(sel, key, text, detailSel) {
    const el = this.$(sel);
    const paint = () => el.style.setProperty("--p", `${((el.value - el.min) / (el.max - el.min)) * 100}%`);
    el.addEventListener("input", () => { this._busy[key] = true; paint(); this.$(detailSel).textContent = text(parseFloat(el.value)); });
    el.addEventListener("change", () => { this._busy[key] = false; this._call("number", "set_value", key, { value: parseFloat(el.value) }); });
    el._paint = paint;
  }

  _syncRange(sel, key, text, detailSel) {
    const el = this.$(sel); const v = this._num(key);
    if (v === null) { this.$(detailSel).textContent = "—"; return; }
    if (!this._busy[key]) { el.value = v; el._paint(); this.$(detailSel).textContent = text(v); }
  }

  _update() {
    if (!this._hass) return;
    const card = this.$("ha-card"); card.classList.toggle("dark", this._dark());
    const head = this.$(".mkc-head");
    const connected = this._connected();
    const fault = this._fault();
    const t = this._num("current_temperature");
    const status = this._st("status");
    card.classList.toggle("mkc-off", !connected);

    let bg = "rgb(145,145,145)", bubble = "#3ac1fc";
    if (connected && !fault && t !== null) {
      if (t <= 45) { bg = "#18ade5"; bubble = "#3ac1fc"; }
      else if (t <= 70) { bg = "#1f6ee4"; bubble = "#49ceff"; }
      else if (t <= 85) { bg = "#b519d8"; bubble = "#ff79e1"; }
      else { bg = "#f0592d"; bubble = "#ff8c47"; }
    }
    head.style.setProperty("--mkc-bg", bg); head.style.setProperty("--mkc-bub", bubble);
    const heating = connected && !fault && (status === "heating" || status === "boiling");
    head.classList.toggle("heating", heating);

    const boiling = connected && !fault && t !== null && ((heating && t >= 98) || t >= 100);
    const icon = this.$(".mkc-icon"), num = this.$(".mkc-temp");
    let statusText = "";
    if (!connected) { icon.innerHTML = svg("link"); statusText = "Device isn't connected"; }
    else if (fault) { icon.innerHTML = svg("link"); statusText = FAULT_TEXT[fault] || FAULT_TEXT.unknown; }
    else if (boiling) { icon.innerHTML = svg("kettle"); statusText = "Boiling"; }
    else {
      const mins = this._num("keep_warm_elapsed");
      if (status === "keeping_warm" || (status === "cooling_down" && this._on("done"))) {
        statusText = mins ? `Keeping warm ${mins >= 60 ? Math.floor(mins / 60) + " h " : ""}${mins % 60} min` : "Keeping warm";
      } else statusText = { idle: "Idle", heating: "Heating", cooling_down: "Cooling" }[status] || "";
    }
    const showIcon = !connected || fault || boiling;
    icon.hidden = !showIcon; num.style.display = showIcon ? "none" : "";
    this.$("#mkc-num").textContent = t === null ? "--" : pad2(Math.round(t));
    this.$(".mkc-status").textContent = statusText;

    this._syncRange("#mkc-hours", "keep_warm_hours", (v) => `Keep warm ${v} h`, "#mkc-hours-d");
    this._syncRange("#mkc-temp", "keep_warm_temperature", (v) => this._tempText(v), "#mkc-temp-d");
    const target = this._num("keep_warm_temperature");
    let matched = false;
    for (const [pt, el] of this._presetEls) { const on = target !== null && Math.round(target) === pt; el.classList.toggle("on", on); matched = matched || on; }
    this._customEl.classList.toggle("on", target !== null && !matched);

    const mode = this._st("keep_warm_type");
    this.querySelectorAll(".mkc-m").forEach((m) =>
      m.classList.toggle("on", (m.dataset.mode === "0" && mode === "boil_then_cool") || (m.dataset.mode === "1" && mode === "heat_up")));
    this.$("#mkc-noreboil").style.display = mode === "heat_up" ? "none" : "";
    this.$("#mkc-noreboil-sw").classList.toggle("on", this._on("no_reboil"));
    this.$("#mkc-memory-sw").classList.toggle("on", this._on("memory"));
  }
}
customElements.define("mi-kettle-layout-classic", MiKettleClassicLayout);

/* ===================================================================================
 * Mi Kettle, yunmi.kettle.v6/v7 (Mi Home plugin "ymkettle"): white screen with large
 * translucent circles, a coloured temperature, three rows (mode, keep-warm time, water
 * temperature) that open side panels, and the shortcut settings.
 * =================================================================================== */
const VIOMI_MODES = [
  { t: 90, name: "Coffee", icon: "cup" },
  { t: 80, name: "White tea", icon: "teapot" },
  { t: 70, name: "Baby rice flour", icon: "bowl" },
  { t: 50, name: "Milk powder", icon: "milk" },
];

class MiKettleViomiLayout extends _KettleLayoutBase {
  _build() {
    this.innerHTML = `
      <style>
        ha-card.mkv { position: relative; overflow: hidden; border-radius: 16px; padding: 0; background: #fff;
          --v-fg:#787878; --v-val:#686868; --v-sheet:#f7f7f7; --v-row:#fff; --v-sep:rgba(0,0,0,.12); --v-txt:#333; }
        ha-card.mkv.dark { background:#000; --v-fg:#9a9a9a; --v-val:#d0d0d0; --v-sheet:#000; --v-row:#1c1c1e; --v-sep:rgba(255,255,255,.12); --v-txt:#eee; }
        .mkv-top { position: relative; height: 430px; overflow: hidden; }
        .mkv-ball { position: absolute; width: 300px; height: 300px; border-radius: 50%; pointer-events: none;
          background: linear-gradient(135deg, var(--v-c) 0%, transparent 85%); transition: transform .7s ease, opacity .7s ease; }
        .mkv-ball.b1 { right: -190px; bottom: -150px; opacity: .32; } .mkv-ball.b2 { right: -110px; bottom: -210px; opacity: .16; }
        .mkv-ball.b3 { right: -230px; bottom: -60px; opacity: .12; } .mkv-ball.b4 { right: -40px; bottom: -250px; opacity: .10; }
        .mkv-ball.b5 { right: -160px; bottom: 10px; opacity: .07; }
        .mkv-top.panel .mkv-ball { transform: translateX(-60px) translateY(40px); }
        .mkv-name { text-align: center; padding-top: 16px; font-size: 16px; color: var(--v-txt); font-weight: 500; }
        .mkv-status { text-align: center; font-size: 12px; color: var(--v-fg); margin-top: 6px; min-height: 30px; }
        .mkv-pill { display: inline-block; padding: 6px 14px; border-radius: 20px; box-shadow: inset 0 0 0 1px rgba(0,0,0,.2); }
        .mkv-main { padding: 30px 20px 0 38px; transition: opacity .5s; }
        .mkv-label { font-size: 20px; color: var(--v-fg); }
        .mkv-num { font-size: 72px; font-weight: 500; line-height: 1.05; font-variant-numeric: tabular-nums; color: var(--v-band, #96A2B5); transition: color .7s; }
        .mkv-off-icon { width: 48px; height: 48px; color: #96A2B5; margin: 14px 0 10px; }
        .mkv-rows { padding: 18px 20px 0 38px; }
        .mkv-r { display: flex; align-items: center; height: 54px; cursor: pointer; transition: opacity .5s; color: var(--v-fg); }
        .mkv-r .k { flex: 1; } .mkv-r .k .t { font-size: 16px; color: var(--v-fg); }
        .mkv-r .v { font-size: 30px; font-weight: 500; color: var(--v-val); font-variant-numeric: tabular-nums; }
        .mkv-r .v small { font-size: 14px; margin-left: 2px; }
        .mkv-r .ch { width: 18px; height: 18px; color: rgba(0,0,0,.28); margin-left: 8px; transition: opacity .3s; }
        ha-card.mkv.dark .mkv-r .ch { color: rgba(255,255,255,.35); }
        .mkv-top.panel .mkv-main { opacity: .3; } .mkv-top.panel .mkv-r { opacity: .5; } .mkv-top.panel .mkv-r.sel { opacity: 1; }
        .mkv-top.panel .mkv-r .ch { opacity: 0; }
        .mkv-top.off .mkv-r { pointer-events: none; }

        .mkv-panel { position: absolute; right: 0; top: 50%; transform: translate(105%, -50%); transition: transform .5s ease;
          background: var(--v-row); border-radius: 14px 0 0 14px; box-shadow: -4px 0 18px rgba(0,0,0,.08); padding: 14px 0; z-index: 5; }
        .mkv-panel.open { transform: translate(0, -50%); }
        .mkv-modes { width: 118px; display: flex; flex-direction: column; align-items: center; gap: 14px; }
        .mkv-mode { display: flex; flex-direction: column; align-items: center; gap: 4px; cursor: pointer; font-size: 13px; color: #6D6D6D; text-align: center; }
        .mkv-mode .c { width: 50px; height: 50px; border-radius: 50%; background: #fff; box-shadow: 0 2px 8px rgba(0,0,0,.12);
          display: flex; align-items: center; justify-content: center; color: #219CF8; }
        .mkv-mode .c svg { width: 30px; height: 30px; }
        .mkv-mode.on .c { background: #219CF8; color: #fff; }
        .mkv-ruler { position: relative; width: 88px; height: 208px; }
        .mkv-ruler .scroll { height: 100%; overflow-y: scroll; scroll-snap-type: y mandatory; scrollbar-width: none; }
        .mkv-ruler .scroll::-webkit-scrollbar { display: none; }
        .mkv-ruler .pad { height: 96px; }
        .mkv-ruler .tick { height: 16px; scroll-snap-align: center; display: flex; align-items: center; justify-content: flex-end;
          padding-right: 12px; box-sizing: border-box; gap: 6px; font-size: 13px; color: #969696; }
        .mkv-ruler .tick i { display: block; width: 20px; height: 2px; background: #969696; opacity: .35; }
        .mkv-ruler .mark { position: absolute; right: 12px; top: 103px; width: 25px; height: 2px; background: #ee7575; pointer-events: none; }

        .mkv-settings { background: var(--v-sheet); padding: 14px 0 6px; }
        .mkv-h { font-size: 11px; color: rgba(0,0,0,.5); padding: 0 24px 8px; } ha-card.mkv.dark .mkv-h { color: rgba(255,255,255,.5); }
        .mkv-s { background: var(--v-row); padding: 15px 24px; display: flex; align-items: center; gap: 12px; cursor: pointer;
          border-bottom: 1px solid var(--v-sep); color: var(--v-txt); font-size: 15px; }
        .mkv-s .tx { flex: 1; } .mkv-s .d { font-size: 11px; color: #BABABA; margin-top: 3px; }
        .mkv-radio { width: 12px; height: 12px; border-radius: 50%; box-shadow: inset 0 0 0 1px #E1E1E1; flex: none; }
        .mkv-radio.on { background: #24CCDA; box-shadow: none; }
        .mkv-sw { width: 44px; height: 24px; border-radius: 12px; background: #f0f0f0; position: relative; flex: none; transition: background .2s; }
        .mkv-sw::after { content: ""; position: absolute; top: 3px; left: 3px; width: 18px; height: 18px; border-radius: 50%; background: #fff;
          box-shadow: 0 1px 3px rgba(0,0,0,.25); transition: transform .2s; }
        .mkv-sw.on { background: #24CCDA; } .mkv-sw.on::after { transform: translateX(20px); }
        ha-card.mkv.dark .mkv-sw:not(.on) { background: #3a3a3c; }
        .mkv-off .mkv-settings { opacity: .5; pointer-events: none; }
      </style>
      <ha-card class="mkv">
        <div class="mkv-top">
          <div class="mkv-ball b1"></div><div class="mkv-ball b2"></div><div class="mkv-ball b3"></div><div class="mkv-ball b4"></div><div class="mkv-ball b5"></div>
          <div class="mkv-name"></div>
          <div class="mkv-status"></div>
          <div class="mkv-main">
            <div class="mkv-label"></div>
            <div class="mkv-num"></div>
            <div class="mkv-off-icon" hidden>${svg("broken")}</div>
          </div>
          <div class="mkv-rows">
            <div class="mkv-r" data-panel="mode"><div class="k"><span class="t" id="mkv-mode"></span></div><div class="ch">${svg("chevron")}</div></div>
            <div class="mkv-r" data-panel="hours"><div class="k"><div class="t">Keep warm time</div></div><div class="v" id="mkv-hours"></div><div class="ch">${svg("chevron")}</div></div>
            <div class="mkv-r" data-panel="temp"><div class="k"><div class="t">Water temperature</div></div><div class="v" id="mkv-temp"></div><div class="ch">${svg("chevron")}</div></div>
          </div>
          <div class="mkv-panel" id="mkv-p-mode"><div class="mkv-modes"></div></div>
          <div class="mkv-panel" id="mkv-p-hours"><div class="mkv-ruler"></div></div>
          <div class="mkv-panel" id="mkv-p-temp"><div class="mkv-ruler"></div></div>
        </div>
        <div class="mkv-settings">
          <div class="mkv-h">Shortcut settings</div>
          <div class="mkv-s" data-mode="heat_up"><div class="tx">Warm up to the set temperature</div><div class="mkv-radio"></div></div>
          <div class="mkv-s" data-mode="boil_then_cool"><div class="tx">Cool down to the set temperature</div><div class="mkv-radio"></div></div>
          <div class="mkv-s" id="mkv-noreboil"><div class="tx">Do not boil again<div class="d">Press the Warm up button to warm up the water</div></div><div class="mkv-sw"></div></div>
          <div class="mkv-s" id="mkv-memory"><div class="tx">Extended warm up<div class="d">Keep the water warm after you pick up the kettle and return it to its base (45℃ or higher)</div></div><div class="mkv-sw"></div></div>
        </div>
      </ha-card>`;
    this.$(".mkv-name").textContent = this._config.name || "Mi Kettle";
    const modes = this.$(".mkv-modes");
    this._modeEls = VIOMI_MODES.map((m) => {
      const el = document.createElement("div");
      el.className = "mkv-mode"; el.innerHTML = `<div class="c">${svg(m.icon)}</div>${m.name}`;
      el.addEventListener("click", () => { this._call("number", "set_value", "keep_warm_temperature", { value: m.t }); this._close(); });
      modes.appendChild(el); return [m.t, el];
    });
    this._ruler("hours", "keep_warm_hours", 0.5, 12, 0.5, 4, (v) => `${v}h`);
    this._ruler("temp", "keep_warm_temperature", 40, 90, 1, 5, (v) => `${v}℃`);
    this.querySelectorAll(".mkv-r").forEach((r) => r.addEventListener("click", () => this._open(r.dataset.panel)));
    this.$(".mkv-main").addEventListener("click", () => this._close());
    this.querySelectorAll(".mkv-s[data-mode]").forEach((r) => r.addEventListener("click", () =>
      this._call("select", "select_option", "keep_warm_type", { option: r.dataset.mode })));
    this.$("#mkv-noreboil").addEventListener("click", () => this._toggle("no_reboil", !this._on("no_reboil")));
    this.$("#mkv-memory").addEventListener("click", () => this._toggle("memory", !this._on("memory")));
  }

  _ruler(name, key, min, max, step, labelEvery, fmt) {
    const root = this.$(`#mkv-p-${name} .mkv-ruler`);
    const values = [];
    for (let v = min; v <= max + 1e-9; v += step) values.push(Math.round(v * 10) / 10);
    root.innerHTML = `<div class="scroll"><div class="pad"></div>${values.map((v, i) =>
      `<div class="tick">${i % labelEvery === 0 ? fmt(v) : ""}<i></i></div>`).join("")}<div class="pad"></div></div><div class="mark"></div>`;
    const sc = root.querySelector(".scroll");
    let timer = null;
    sc.addEventListener("scroll", () => {
      this._busy[key] = true;
      const idx = Math.max(0, Math.min(values.length - 1, Math.round(sc.scrollTop / 16)));
      sc.querySelectorAll(".tick i").forEach((t, i) => { const d = Math.abs(i - idx); t.style.opacity = d === 0 ? 1 : Math.max(.1, .6 - d * .1); });
      clearTimeout(timer);
      timer = setTimeout(() => { this._busy[key] = false; this._call("number", "set_value", key, { value: values[idx] }); }, 500);
    });
    root._set = (v) => { const idx = values.findIndex((x) => x >= v - 1e-9); if (idx >= 0 && !this._busy[key]) sc.scrollTop = idx * 16; };
  }

  _open(name) {
    this._panel = this._panel === name ? null : name;
    this._paintPanels();
    if (this._panel && this._panel !== "mode") {
      const key = this._panel === "hours" ? "keep_warm_hours" : "keep_warm_temperature";
      const v = this._num(key); if (v !== null) this.$(`#mkv-p-${this._panel} .mkv-ruler`)._set(v);
    }
  }
  _close() { this._panel = null; this._paintPanels(); }
  _paintPanels() {
    for (const n of ["mode", "hours", "temp"]) this.$(`#mkv-p-${n}`).classList.toggle("open", this._panel === n);
    this.$(".mkv-top").classList.toggle("panel", !!this._panel);
    this.querySelectorAll(".mkv-r").forEach((r) => r.classList.toggle("sel", r.dataset.panel === this._panel));
  }

  _update() {
    if (!this._hass) return;
    const card = this.$("ha-card"); card.classList.toggle("dark", this._dark());
    const top = this.$(".mkv-top");
    const connected = this._connected();
    const fault = this._fault();
    const t = this._num("current_temperature");
    const status = this._st("status");
    card.classList.toggle("mkv-off", !connected); top.classList.toggle("off", !connected);
    if (!connected && this._panel) this._close();

    let band = "#96A2B5";
    if (connected && t !== null) band = t <= 60 ? "#04DAF3" : t <= 80 ? "#FEA91D" : "#FC0303";
    this.querySelectorAll(".mkv-ball").forEach((b) => b.style.setProperty("--v-c", band));
    this.$(".mkv-num").style.setProperty("--v-band", band);

    const st = this.$(".mkv-status");
    if (connected && fault) st.innerHTML = `<span class="mkv-pill">There are 1 problems to be solved</span>`;
    else if (!connected) st.textContent = "";
    else {
      let text = { idle: "Idle", heating: "Heating", boiling: "Boiling", keeping_warm: "Keep warm", cooling_down: "Keep warm" }[status] || "";
      if ((status === "idle" && t >= 100) || (status === "heating" && t >= 98)) text = "Boiling";
      st.textContent = text;
    }
    this.$(".mkv-label").textContent = connected ? "Current temperature" : "Bluetooth not connected";
    this.$(".mkv-num").style.display = connected ? "" : "none";
    this.$(".mkv-off-icon").hidden = connected;
    this.$(".mkv-num").textContent = t === null ? "--" : pad2(Math.round(t));

    const target = this._num("keep_warm_temperature");
    const mode = VIOMI_MODES.find((m) => target !== null && m.t === Math.round(target));
    this.$("#mkv-mode").textContent = mode ? mode.name : "Custom";
    for (const [mt, el] of this._modeEls) el.classList.toggle("on", target !== null && mt === Math.round(target));
    const h = this._num("keep_warm_hours");
    this.$("#mkv-hours").innerHTML = h === null ? "--" : `${h}<small>h</small>`;
    this.$("#mkv-temp").innerHTML = target === null ? "--" : `${Math.round(target)}<small>℃</small>`;

    const kwt = this._st("keep_warm_type");
    this.querySelectorAll(".mkv-s[data-mode]").forEach((r) => r.querySelector(".mkv-radio").classList.toggle("on", r.dataset.mode === kwt));
    this.$("#mkv-noreboil").style.display = kwt === "heat_up" ? "none" : "";
    this.$("#mkv-noreboil .mkv-sw").classList.toggle("on", this._on("no_reboil"));
    this.$("#mkv-memory .mkv-sw").classList.toggle("on", this._on("memory"));
  }
}
customElements.define("mi-kettle-layout-viomi", MiKettleViomiLayout);

/* ===================================================================================
 * The card: finds the kettle's entities and shows the layout the Mi Home app uses
 * for that model. Options: device_id or entity (pick the kettle), layout
 * ("pro" | "classic" | "viomi") to force one, prefix (legacy entity-id prefix), name.
 * =================================================================================== */
const ENTITY_KEYS = {
  current_temperature: "sensor.current_temperature", status: "sensor.status", fault: "sensor.error",
  keep_warm_elapsed: "sensor.keep_warm_elapsed", done: "sensor.done",
  active_preset: "select.active_preset", keep_warm_type: "select.keep_warm_type",
  keep_warm_temperature: "number.keep_warm_temperature", keep_warm_hours: "number.keep_warm_hours",
  no_reboil: "switch.no_reboil", memory: "switch.memory", warm_after_boil: "switch.warm_after_boil",
  boil: "button.boil", keep_warm: "button.keep_warm",
};
// Entity ids for kettles named with the default prefix, used when the registry
// doesn't give translation keys.
const PREFIX_IDS = {
  current_temperature: "sensor.{p}_current_temperature", status: "sensor.{p}_status", fault: "sensor.{p}_fault",
  keep_warm_elapsed: "sensor.{p}_keep_warm_elapsed", done: "sensor.{p}_cycle_complete",
  active_preset: "select.{p}_active_preset", keep_warm_type: "select.{p}_keep_warm_mode",
  keep_warm_temperature: "number.{p}_keep_warm_temperature", keep_warm_hours: "number.{p}_keep_warm_time",
  no_reboil: "switch.{p}_do_not_boil_again", memory: "switch.{p}_remember_keep_warm_temperature_after_lifting_kettle",
  warm_after_boil: "switch.{p}_automatic_heat_preservation_after_boiling",
};

class MiKettleProCard extends HTMLElement {
  setConfig(config) { this._config = config || {}; this._key = null; }
  getCardSize() { return 8; }
  static getStubConfig() { return {}; }

  _resolve(hass) {
    const c = this._config;
    const reg = hass.entities || {};
    const mine = Object.values(reg).filter((e) => e.platform === "mi_kettle_pro");
    let dev = c.device_id || (c.entity && reg[c.entity] && reg[c.entity].device_id);
    if (!dev && c.prefix) { const e = mine.find((x) => x.entity_id.split(".")[1].startsWith(`${c.prefix}_`)); dev = e && e.device_id; }
    if (!dev && mine.length) dev = mine[0].device_id;
    const ents = mine.filter((e) => e.device_id === dev && e.translation_key);
    const ids = {};
    if (ents.length) {
      for (const [k, tk] of Object.entries(ENTITY_KEYS)) {
        const [domain, key] = tk.split(".");
        const e = ents.find((x) => x.entity_id.startsWith(domain + ".") && x.translation_key === key);
        if (e) ids[k] = e.entity_id;
      }
      const presets = (tk) => ents.filter((x) => x.translation_key === tk).map((x) => x.entity_id)
        .sort((a, b) => ((a.match(/(\d)(?!.*\d)/) || [0, 0])[1]) - ((b.match(/(\d)(?!.*\d)/) || [0, 0])[1]));
      ids.preset_temperatures = presets("preset_temperature");
      ids.preset_durations = presets("preset_duration");
    } else {
      const p = c.prefix || "mi_smart_kettle_pro";
      for (const [k, tpl] of Object.entries(PREFIX_IDS)) ids[k] = tpl.replace("{p}", p);
    }
    for (const k of Object.keys(ENTITY_KEYS)) if (c[k]) ids[k] = c[k];   // explicit overrides
    const status = ids.status && hass.states[ids.status];
    const attrs = (status && status.attributes) || {};
    const device = dev && hass.devices && hass.devices[dev];
    // The status sensor has no attributes while the kettle is away, so fall back to
    // the model in the device registry ("Mi Kettle (yunmi.kettle.v1)").
    const regModel = ((device && device.model) || "").match(/yunmi\.kettle\.v\d+/);
    const model = c.model || attrs.model || (regModel ? regModel[0] : "");
    const num = parseInt((model.match(/\.v(\d+)$/) || [0, 12])[1], 10);
    const family = attrs.family || (num <= 8 ? "legacy" : num >= 13 ? "spec" : "pro");
    let layout = c.layout;
    if (!layout) layout = family === "legacy" ? (num === 6 || num === 7 ? "viomi" : "classic") : "pro";
    const name = c.name || (device && (device.name_by_user || device.name)) ||
      (family === "legacy" ? "Mi Kettle" : "Mi Smart Kettle Pro");
    return { ...ids, layout, family, model, name, prefix: c.prefix };
  }

  set hass(hass) {
    const cfg = this._resolve(hass);
    const key = JSON.stringify(cfg);
    if (key !== this._key) {
      this._key = key;
      const tag = { classic: "mi-kettle-layout-classic", viomi: "mi-kettle-layout-viomi" }[cfg.layout] || "mi-kettle-layout-pro";
      this.innerHTML = "";
      this._inner = document.createElement(tag);
      this._inner.setConfig(cfg);
      this.appendChild(this._inner);
    }
    this._inner.hass = hass;
  }
}
customElements.define("mi-kettle-pro-card", MiKettleProCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "mi-kettle-pro-card", name: "Mi Kettle Pro Card",
  description: "Mi Home-styled control card for Mi kettles; the layout follows the kettle model." });
console.info("%c MI-KETTLE-PRO-CARD %c loaded ", "background:#FF7D00;color:#fff;border-radius:3px 0 0 3px", "background:#FFB921;color:#333;border-radius:0 3px 3px 0");
