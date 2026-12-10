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

class MiKettleProCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    const p = this._config.prefix || "mi_smart_kettle_pro";
    this._ent = {
      temp: this._config.current_temperature || `sensor.${p}_current_temperature`,
      status: this._config.status || `sensor.${p}_status`,
      fault: this._config.fault || `sensor.${p}_fault`,
      select: this._config.active_preset || `select.${p}_active_preset`,
      presetTemp: (n) => `number.${p}_preset_${n}_temperature`,
      presetDur: (n) => `number.${p}_preset_${n}_keep_warm_time`,
    };
    this._title = this._config.name || "Mi Smart Kettle Pro";
    this._built = false;
    this._dragging = null;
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

    this._wire("#mkp-tslider", "temp", (v) => this._call("number", "set_value", { entity_id: this._ent.presetTemp(this._activePreset()), value: v }));
    this._wire("#mkp-dslider", "dur", (v) => this._call("number", "set_value", { entity_id: this._ent.presetDur(this._activePreset()), value: v }));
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
    if (waves) { waves.style.display = (lvl === "hot" || lvl === "off") ? "none" : ""; waves.style.transformOrigin = "bottom"; waves.style.transform = `scaleY(${lvl === "warm" ? 0.57 : 1})`; }

    const t = this._num(this._ent.temp);
    this.querySelector("#mkp-big").textContent = t === null ? "—" : Math.round(t);
    const raw = this._st(this._ent.status);
    this.querySelector("#mkp-status").textContent =
      lvl === "off" ? "Not connected" : (STATUS_LABEL[raw] || (raw ? raw.replace(/_/g, " ") : ""));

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

customElements.define("mi-kettle-pro-card", MiKettleProCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "mi-kettle-pro-card", name: "Mi Kettle Pro Card", description: "Mi Home-styled control card for the Mi Smart Kettle Pro." });
console.info("%c MI-KETTLE-PRO-CARD %c loaded ", "background:#FF7D00;color:#fff;border-radius:3px 0 0 3px", "background:#FFB921;color:#333;border-radius:0 3px 3px 0");
