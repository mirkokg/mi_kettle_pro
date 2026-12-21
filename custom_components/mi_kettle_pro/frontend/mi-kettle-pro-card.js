/*
 * Mi Kettle Pro Card — Lovelace card styled after the Mi Home "Mi Smart Kettle Pro" screen.
 * All colours / thresholds / animation params extracted from the Mi Home RN plugin (yunmi.kettle.v12).
 *
 * v13-v16 (family "spec", com.viomi.miKettleSpec) is the same screen with a few differences,
 * marked "spec" below.
 *
 * Background (10079.js listeners + 10232.js changeBackgroundColor):
 *   disconnected -> updateStatus(-1,-1) -> navy #21334A, animation off
 *   error > 0    -> updateStatus(3,0)   -> blue #4061DA (v12 only; spec keeps following temp)
 *   else         -> by TEMPERATURE (10238/10079 getTempLevel): bgIndex = tempLevel + 1
 *       temp<=40 cold  base #4061DA glow #A3E5FF
 *       40<=80   warm  base #FF7D00 glow #FFC564
 *       temp>80  hot   base #D2290C glow #FFC382
 *   spec: status code outside 0..4 -> navy; dark mode -> #000 (navy -> #000 when offline).
 * Bubbles (10238.js getBubbleStatus) — driven by TEMP LEVEL, run whenever connected (also on a fault):
 *       cold: 6 dots 6px #AEE7FF 3000ms (10241)
 *       warm: dots #FFF6B0 1500ms + 15 bubbles 50px 2000ms (10307)
 *       hot:  dots #FFF6B0 2000ms + 8 bubbles 100px a0.2 2500ms (10310) + boiling surface a0.3 (10313 gif, redrawn)
 * Waves (10319 cold #AEE7FF / 10328 warm #FFF6B0; hidden hot/offline): path + water body each a0.3,
 *   surface 35, crest ~75px above the control card, one layer scrolling (2000ms loop), one static.
 *   10235 MainPageWave is never shown (no ref); only its bottom gradient (#5D6F7F, a0.48) renders, v12 only.
 * Wave path: exact port of getWavePath (d1 bezierY=5, d2 bezierY=20).
 * Control card (10115/10124/10139): white, radius 10; dark text after the SDK palette (22432.js), spec: 10853.
 * Accent #FFB921, slider h46 r23.
 */

const ACCENT = "#FFB921";
const PRESET_COUNT = 5;

const STATUS_LABEL = {
  idle: "Idling…", heating: "Heating…", boiling: "Boiling…",
  keeping_warm: "Keeping warm…", cooling_down: "Cooling down…",
};
// fault sensor value -> [title, tip] (10151.js error_1/2/4, error_tip, error_tip_4)
const PRO_TIP = "Please unplug and contact after-sales service.";
const PRO_FAULT = {
  heating: ["Heating error", PRO_TIP],
  sensor: ["Sensor error", PRO_TIP],
  dry_boil: ["Boil-dry protection", "Please unplug and pour cold water into the kettle, wait for one minute and plug it in again."],
};
// Redrawn shapes (no plugin images): connecting ring + link, warning triangle.
const PRO_CONNECT_SVG = `<svg viewBox="0 0 102 102" width="102" height="102" fill="none">
  <circle cx="51" cy="51" r="49" stroke="#fff" stroke-opacity=".2" stroke-width="2"/>
  <g transform="rotate(40 51 51)" stroke="#fff" stroke-opacity=".88" stroke-width="5.5" stroke-linecap="round">
    <path d="M44 48V40a7 7 0 0 1 14 0v8"/><path d="M44 54v8a7 7 0 0 0 14 0v-8"/><path d="M51 43.5v15"/></g></svg>`;
const PRO_WARN_SVG = `<svg viewBox="0 0 34 30" width="34" height="30"><path fill="#FF9900" d="M14.4 2.5a3 3 0 0 1 5.2 0l13.1 22.6a3 3 0 0 1-2.6 4.5H3.9a3 3 0 0 1-2.6-4.5z"/>
  <rect x="15.4" y="9" width="3.2" height="11" rx="1.6" fill="#fff"/><circle cx="17" cy="24" r="1.8" fill="#fff"/></svg>`;
const PRO_NUM_FONT = '"D-DIN", "DIN Alternate", "DIN Condensed", "Roboto Condensed", "Arial Narrow", sans-serif';
const PRO_COND_FONT = '"D-DIN Condensed", "DIN Condensed", "Roboto Condensed", "Arial Narrow", sans-serif';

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
// One wavelength of a wave as a repeating background tile. The plugin moves a 3-screen-wide
// SVG; moving a wide layer blinks in Safari (WebKit leaves the newly shown tiles unpainted
// for a few frames when the loop jumps back), so the card scrolls a background instead.
const waveTile = (bezierY, color, h = WAVE_H, surf = WAVE_SURF) => {
  const y = h - surf, w = WAVE_TILE;   // h, surf, bezierY in px of the band (the plugin doesn't scale them)
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">` +
    `<path fill="${color}" d="M0 ${h}L0 ${y}Q${w / 4} ${bezierY} ${w / 2} ${y}T${w} ${y}L${w} ${h}Z"/></svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
};

// level -> visual params (bubdur = style-1 dot cycle, 10238.js bubbleStyle1Duration)
const LEVELS = {
  off:  { base: "#21334A", glow: "#21334A", col: "#AEE7FF", bubdur: 0 },
  cold: { base: "#4061DA", glow: "#A3E5FF", col: "#AEE7FF", bubdur: 3 },
  warm: { base: "#FF7D00", glow: "#FFC564", col: "#FFF6B0", bubdur: 1.5 },
  hot:  { base: "#D2290C", glow: "#FFC382", col: "#FFF6B0", bubdur: 2 },
};
// fixed pseudo-random bubble positions: [left %, size factor]
// The plugin lays its screen out for the phone: sizes in units of width/360 ("u"), a 367u control
// area (+12 on notched iPhones), a 44+44 nav bar. The card copies that screen at the card's width,
// with an iPhone's proportions (375 x 812), so every layer sits where the plugin puts it.
// The page itself starts below the nav bar (react-navigation pads it), so the plugin's screen-sized
// animation boxes reach 88 px past the bottom of the screen: their bubbles start behind the white
// card. A published v12 screenshot (49 °C) shows the water line at the card's top edge.
const PHONE_ASPECT = 812 / 375, PHONE_NAV = 88, PHONE_STATUSBAR = 44;
const COMPACT_ASPECT = 740 / 375;
// v12 MainPageWave 10235: 20 px of water when warm, 35 when cold; between them it steps 0.5 px and one
// of these colours every 200 ms. The layers move 10 px (cold) or 20 px (warm) every 80 ms.
const PRO12_WAVE_COLORS = ["#AEE7FF", "#BBE9F2", "#C5E9E3", "#D6EED8", "#E3F1CB", "#F1F3BD", "#FFF6B0"];
// React Native's default Animated.timing easing, Easing.inOut(Easing.ease) with ease = bezier(.42, 0, 1, 1).
const rnEase = (() => {
  const bez = (x1, y1, x2, y2) => (x) => {          // solve the cubic for t at x, return y
    let lo = 0, hi = 1, t = x;
    for (let i = 0; i < 30; i++) {
      const cx = 3 * x1 * t * (1 - t) ** 2 + 3 * x2 * t * t * (1 - t) + t ** 3;
      if (cx < x) lo = t; else hi = t;
      t = (lo + hi) / 2;
    }
    return 3 * y1 * t * (1 - t) ** 2 + 3 * y2 * t * t * (1 - t) + t ** 3;
  };
  const ease = bez(0.42, 0, 1, 1);
  return (t) => (t < 0.5 ? ease(2 * t) / 2 : 1 - ease(2 * (1 - t)) / 2);
})();
const PRO_BG_EASE = `linear(${Array.from({ length: 41 }, (_, i) => +rnEase(i / 40).toFixed(4)).join(", ")})`;
// BackgroundView 10232: the glow's opacity is |1 - 2v| of the same eased value v (1 -> 0 -> 1).
const PRO_GLOW_DIP = Array.from({ length: 41 }, (_, i) => `${(i * 2.5).toFixed(1)}% { opacity: ${Math.abs(1 - 2 * rnEase(i / 40)).toFixed(4)}; }`).join(" ");
// Bubble rise: the plugin's easing t^1.7, as linear() points (falls back to a close cubic-bezier).
const PRO_RISE_EASE = `linear(${Array.from({ length: 21 }, (_, i) => (i / 20) ** 1.7).map((v) => +v.toFixed(4)).join(", ")})`;
// Boiling surface, fitted to the plugin's BubbleStyle3 animation (360 x 440, 41 frames, 1.23 s):
// a body from y = 80 plus five circles bobbing as cy = mid - amp * cos(2pi (t - top)), which
// reproduces every frame's edge to within 0.6 px. [cx, r, mid cy, amp, phase of the highest point]
const PRO_BOIL_BODY = 80.2;
const PRO_BOIL_BUMPS = [
  [31.6, 49.3, 101.9, 16.1, 0.987], [99.3, 42.2, 64.3, 11.5, 0.902], [187.3, 57.4, 81.9, 21.1, 0.647],
  [276.2, 42.2, 68.3, 18.4, 0.817], [335.2, 32.8, 84.0, 9.6, 0.732],
];
const proBumpKeyframes = ([, , , amp, top], i) => `@keyframes mkp-bump${i} { ${Array.from({ length: 25 }, (_, k) => {
  const t = k / 24;
  return `${(t * 100).toFixed(2)}% { transform: translateY(${(-amp * Math.cos(2 * Math.PI * (t - top))).toFixed(2)}px); }`;
}).join(" ")} }`;

class MiKettleProLayout extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    const p = this._config.prefix || "mi_smart_kettle_pro";
    this._ent = {
      temp: this._config.current_temperature || `sensor.${p}_current_temperature`,
      status: this._config.status || `sensor.${p}_status`,
      fault: this._config.fault || `sensor.${p}_fault`,
      elapsed: this._config.keep_warm_elapsed || `sensor.${p}_keep_warm_elapsed`,
      select: this._config.active_preset || `select.${p}_active_preset`,
      presetTemp: (n) => (this._config.preset_temperatures || [])[n - 1] || `number.${p}_preset_${n}_temperature`,
      presetDur: (n) => (this._config.preset_durations || [])[n - 1] || `number.${p}_preset_${n}_keep_warm_time`,
      // Boil / Keep warm exist only on kettles with the patched firmware.
      boil: this._config.boil, keep_warm: this._config.keep_warm,
    };
    // v13-v16 plugin (com.viomi.miKettleSpec): same screen; differences are flagged with _spec.
    this._spec = this._config.family === "spec";
    this._title = this._config.name || "Mi Smart Kettle Pro";
    this._built = false;
    this._dragging = null;
    this._disabled = true;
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
        ha-card.mkp { position: relative; overflow: hidden; border-radius: 16px; padding: 0;
          --sheet:#fff; --fg:#333333; --fg2:#666666; --bar:rgba(0,0,0,0.3); --track:rgba(223,226,227,0.4);
          --mkp-glow:#21334A; --mkp-base:#21334A;
          /* BackgroundView 10232: the base colour blends over 2 s; a glow (glow colour, transparent at the
             top to solid at the bottom) fades out and back in meanwhile, switching colour at 1 s */
          background-color: var(--mkp-base); transition: background-color 2s ease-in-out;
          transition-timing-function: ease-in-out; transition-timing-function: ${PRO_BG_EASE}; }
        ha-card.mkp::before { content: ""; position: absolute; inset: 0; pointer-events: none;
          background: linear-gradient(180deg, transparent, var(--mkp-glow)); }
        ha-card.mkp.bgswap::before { animation: mkp-glowdip 2s linear; }
        @keyframes mkp-glowdip { ${PRO_GLOW_DIP} }
        /* v12: SDK dark palette (22432.js: #333->#ccc, #666->#999); spec: ControlView 10853 dark colours */
        ha-card.mkp.dark { --sheet:#000; --fg:#cccccc; --fg2:#999999; --bar:#666666; }
        ha-card.mkp.spec.dark { --fg:#7b8489; --fg2:#666666; }

        /* Registered custom properties are typed as <color>, so they interpolate —
           transitioning them cross-fades the gradient instead of hard-cutting. */
        @property --mkp-glow { syntax: "<color>"; inherits: true; initial-value: #21334A; }
        @property --mkp-base { syntax: "<color>"; inherits: true; initial-value: #21334A; }
        @property --bubcolor { syntax: "<color>"; inherits: true; initial-value: #AEE7FF; }

        .mkp-hero { position: relative; height: var(--hero-h, 470px); box-sizing: border-box; padding: 0 20px;
          text-align: center; color: #fff; }
        .mkp-fg { position: relative; z-index: 3; display: flex; flex-direction: column; height: calc(${PHONE_NAV}px + var(--s-h, 300px)); }
        /* status view (10223): flex: 1, centred, paddingBottom (height - 165) / 3 */
        .mkp-fg .mkp-live, .mkp-fg .mkp-conn { flex: 1; min-height: 0; flex-direction: column; align-items: center;
          justify-content: center; padding-bottom: var(--s-pb, 40px); }
        .mkp-fg .mkp-live { display: flex; }

        /* bubbles (v12 10241/10307/10310, v13-v16 10931/10997/11000): one screen-wide area placed by _layout;
           they rise from its bottom, which is behind the white card */
        .mkp-bubbles { position: absolute; left: 0; right: 0; top: var(--bub-top, 0px); height: var(--bub-h, 400px); z-index: 1; pointer-events: none; }
        .mkp-bubbles .set { position: absolute; inset: 0; display: none; }
        .mkp[data-lvl="cold"] .s1, .mkp[data-lvl="warm"] .s1, .mkp[data-lvl="hot"] .s1,
        .mkp[data-lvl="warm"] .s2, .mkp[data-lvl="hot"] .s3 { display: block; }
        .mkp-bubbles .fall { position: absolute; top: 100%; animation: var(--fall) var(--dur) cubic-bezier(.45,0,.85,.65) var(--delay) infinite;
          animation-timing-function: cubic-bezier(.45,0,.85,.65); animation-timing-function: ${PRO_RISE_EASE}; }
        .mkp-bubbles .sw { animation: var(--swing) var(--sdur) var(--sease, ease) var(--sdur) infinite alternate; }
        @keyframes mkp-sw1 { 0% { transform: translateX(0); } 30% { transform: translateX(-1.2px); } 60% { transform: translateX(1.2px); }
          80% { transform: translateX(-1.2px); } 100% { transform: translateX(1.2px); } }
        @keyframes mkp-sw2 { 0%, 60% { transform: translateX(0); } 70% { transform: translateX(5px); } 80% { transform: translateX(-5px); }
          90% { transform: translateX(5px); } 100% { transform: translateX(0); } }
        @keyframes mkp-sw3a { from { transform: translateX(0); } to { transform: translateX(-10px); } }
        @keyframes mkp-sw3b { from { transform: translateX(10px); } to { transform: translateX(0); } }
        .mkp-bubbles .b { border-radius: 50%; background: var(--bubcolor); opacity: 0; transform: scale(.01);
          animation: var(--pop) var(--dur) linear var(--delay) infinite; }
        .mkp-bubbles .s1 .b { width: 6px; height: 6px; }
        .mkp-bubbles .s2 .b { width: 50px; height: 50px; }
        .mkp-bubbles .s3 .b { width: 100px; height: 100px; }
        @keyframes mkp-fall-half { from { top: 100%; } to { top: 50%; } }
        @keyframes mkp-fall-top { from { top: 100%; } to { top: 0%; } }
        @keyframes mkp-fall-third { from { top: 100%; } to { top: 33.3%; } }
        @keyframes mkp-pop1a { 0% { opacity: .8; transform: scale(.01); } 60% { opacity: .2; transform: scale(1); }
          80%, 100% { opacity: 0; transform: scale(.01); } }
        @keyframes mkp-pop1b { 0% { opacity: .8; transform: scale(.01); } 60%, 80% { opacity: .2; transform: scale(1); }
          100% { opacity: .2; transform: scale(.01); } }
        @keyframes mkp-pop2 { 0% { opacity: .8; transform: scale(.01); } 60% { opacity: .2; transform: scale(1); }
          80%, 100% { opacity: 0; transform: scale(1); } }
        @keyframes mkp-pop3a { 0% { opacity: .2; transform: scale(.01); } 20% { opacity: .2; transform: scale(1); }
          50% { opacity: .2; transform: scale(1.2); } 60% { opacity: .2; transform: scale(.7); }
          80% { opacity: .2; transform: scale(.4); } 100% { opacity: 0; transform: scale(.01); } }
        @keyframes mkp-pop3b { 0% { opacity: .2; transform: scale(.01); } 30%, 60% { opacity: .2; transform: scale(1); }
          100% { opacity: 0; transform: scale(1.3); } }

        /* below the hero: water / boiling surface / gradients sit behind the control card */
        .mkp-lower { position: relative; margin-top: -30px; padding: 0 10px 10px; }
        .mkp-water, .mkp-boil { position: absolute; left: 0; right: 0; bottom: 0; z-index: 1; pointer-events: none;
          overflow: hidden; display: none; }
        .mkp.spec[data-lvl="cold"] .mkp-water, .mkp.spec[data-lvl="warm"] .mkp-water { display: block; }
        .mkp[data-lvl="hot"] .mkp-boil { display: flex; }
        /* water: --w-top / --w-band come from _layout (the band's top relative to the white card) and the
           water body continues behind the card */
        .mkp-water { top: var(--w-top, -40px); }
        .mkp-water .layer { position: absolute; inset: 0; display: flex; flex-direction: column; opacity: .3; }
        .mkp-water .band { position: relative; height: var(--w-band, 51px); flex: none;
          background-repeat: repeat-x; background-size: 150% 100%; }
        .mkp-water .l1 .band { background-image: var(--wimg1); }
        .mkp-water .l2 .band { background-image: var(--wimg2); }
        /* v13-v16 (WaveAnimationStyle 11009/11018): slides in (fadeInUpBig), fades in over 0.3 s, then layer 1
           runs from left = -1.5W + 10 (warm: + 20) to 0 in 2 s and jumps back; layer 2 stays */
        .mkp.spec .mkp-water { animation: mkp-in-big 1s ease both; }
        .mkp.spec .mkp-water .band, .mkp.spec .mkp-water .body { animation: mkp-fade .3s linear both; }
        .mkp.spec .mkp-water .l1 .band { animation: mkp-fade .3s linear both, mkp-wave 2s linear .3s infinite; }
        .mkp.spec[data-lvl="warm"] .mkp-water .l1 .band { animation-name: mkp-fade, mkp-wave20; }
        .mkp.spec .mkp-water .l2 .band { background-position: -10px 0; }
        @keyframes mkp-wave20 { from { background-position: 20px 0; } to { background-position: -300% 0; } }
        /* v12 (MainPageWave 10235): shown and hidden with a 1 s fade, never slides; both layers step every
           80 ms, layer 1 to the right and layer 2 to the left, one wavelength per --wdur */
        .mkp:not(.spec) .mkp-water { display: block; opacity: 1; transition: opacity 1s ease-in-out; }
        .mkp:not(.spec) .mkp-water.hide { opacity: 0; }
        .mkp:not(.spec) .mkp-water .l1 .band { animation: mkp-wave12r var(--wdur, 10s) steps(var(--wsteps, 60)) infinite; }
        .mkp:not(.spec) .mkp-water .l2 .band { animation: mkp-wave12l var(--wdur, 10s) steps(var(--wsteps, 60)) infinite; }
        @keyframes mkp-wave12r { from { background-position: 0% 0; } to { background-position: -300% 0; } }
        @keyframes mkp-wave12l { from { background-position: -300% 0; } to { background-position: 0% 0; } }
        /* react-native-animatable fadeInUpBig (1 s) and the 0.3 s fade the waves start with */
        @keyframes mkp-in-big { from { opacity: 0; transform: translateY(2000px); } to { opacity: 1; transform: translateY(0); } }
        @keyframes mkp-fade { from { opacity: 0; } to { opacity: 1; } }
        .mkp-water .body { flex: 1; background: var(--wcol); margin-top: -1px; }
        /* the plugin moves one wavelength (1.5 x the width) to the right every 2 s, linearly */
        /* background-position % = share of (width - tile): with a 150% tile, -300% is one tile */
        @keyframes mkp-wave { from { background-position: 10px 0; } to { background-position: -300% 0; } }
        /* boiling surface (v12 10313: a 360u x 440u GIF at 0.3, bottom 53u above the bottom of its screen-sized
           box, sliding in with fadeInUpBig): redrawn as five round bumps that rise and sink out of step over
           1.23 s; --boil-top from _layout. v13-v16 (11003) put it 10 px below the white card's top on
           phone-shaped screens, so there it is never seen. */
        .mkp-boil { top: var(--boil-top, -20px); flex-direction: column; animation: mkp-in-big 1s ease both; }
        .mkp.spec[data-lvl="hot"] .mkp-boil { display: none; }
        .mkp-boil .in { flex: 1; display: flex; flex-direction: column; opacity: .3; }   /* the image's own 0.3 */
        .mkp-boil svg { display: block; width: 100%; height: auto; flex: none; fill: #FFF6B0; overflow: visible; }
        .mkp-boil .body { flex: 1; margin-top: -1px; background: #FFF6B0; }
        .mkp-boil circle { animation: 1.23s linear infinite; }
        ${PRO_BOIL_BUMPS.map(proBumpKeyframes).join("\n        ")}
        .mkp-under { position: absolute; inset: 0; z-index: 1; pointer-events: none; opacity: .48; display: none; }
        .mkp-under.uw { background: linear-gradient(180deg, rgba(255,255,255,0), #E0E0E0); }
        .mkp-under.u12 { background: linear-gradient(180deg, rgba(255,255,255,0), #5D6F7F); }
        .mkp[data-lvl="cold"] .uw, .mkp[data-lvl="warm"] .uw, .mkp:not(.spec) .u12 { display: block; }

        .mkp-title { font-family: ${PRO_COND_FONT}; font-size: 18px; font-weight: 700; flex: none;
          height: ${PHONE_NAV}px; box-sizing: border-box; padding-top: 44px; line-height: 44px;
          white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .mkp-caption { font-size: 13px; }
        .mkp-temp { position: relative; display: inline-block; margin: 7px 0; line-height: 1; }
        .mkp-temp .big { font-family: ${PRO_NUM_FONT}; font-weight: 400; font-size: 80px; }
        .mkp.spec .mkp-temp .big { font-size: 88px; }
        .mkp-temp .unit { position: absolute; top: 14px; right: -21px; font-size: 20px; line-height: 1; }
        .mkp-status { font-size: 13px; min-height: 17px; }
        .mkp-conn { display: none; }
        .mkp-conn .t { color: rgba(255,255,255,0.8); font-size: 13px; margin-top: 11px; }
        .mkp-hero.off .mkp-fg .mkp-live { display: none; } .mkp-hero.off .mkp-fg .mkp-conn { display: flex; }

        /* error card (10214 / spec 10907): white, radius 10, triangle, title 15 #000, tip 12 #999 */
        .mkp-err { display: none; align-items: center; align-self: stretch; min-width: 0; margin: 4px -11px 0; padding: 10px 0;
          background: #fff; border-radius: 10px; text-align: left; }
        .mkp.spec .mkp-err { box-shadow: 0 2px 6px rgba(51,51,51,0.05); }
        .mkp-err.show { display: flex; }
        .mkp-err svg { flex: none; margin-left: 24px; }
        .mkp-err .tx { flex: 1; min-width: 0; margin: 0 15px; }
        .mkp-err .et { font-size: 15px; color: #000; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .mkp-err .ed { font-size: 12px; color: #999999; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .mkp.spec .mkp-err .ed { white-space: normal; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; }

        /* control card inset 10px (g_space), radius 10 (10115.js / 10853) */
        .mkp-sheet { position: relative; z-index: 2; background: var(--sheet); border-radius: 10px; padding: 16px 20px 22px; }
        .mkp:not(.spec):not(.dark) .mkp-sheet { box-shadow: 0 2px 8px rgba(0,0,0,0.03); }
        .mkp-h { font-size: 14px; font-weight: 400; line-height: 19px; color: var(--fg); }
        .mkp-actions { display: flex; gap: 12px; margin: 0 0 20px; }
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
        /* gears (10124.js): 46px; ring rgba(176,183,186,.4); selected #FFB921; selected+disabled #E5E8E9 */
        .mkp-gears { display: flex; justify-content: space-between; margin: 17px -1px 0; }
        .mkp-gear { width: 46px; height: 46px; box-sizing: border-box; border-radius: 50%; display: flex; align-items: center;
          justify-content: center; cursor: pointer; border: 1px solid rgba(176,183,186,0.4); color: #B0B6B8;
          background: transparent; transition: all .15s; user-select: none; line-height: 1; }
        .mkp-gear .t { font-family: ${PRO_COND_FONT}; font-size: 22px; font-weight: 400; margin-left: 3px; }
        .mkp-gear .u { font-family: ${PRO_COND_FONT}; font-size: 10px; font-weight: 700; position: relative; top: -6px; }
        .mkp-gear.active { background: ${ACCENT}; border-color: ${ACCENT}; color: #fff; cursor: default; }
        .mkp-gear.dis { cursor: default; }
        .mkp-gear.active.dis { background: #E5E8E9; border-color: #E5E8E9; }

        .mkp-row .lbl { display: flex; align-items: center; height: 19px; margin-top: 35px; font-size: 14px; color: var(--fg); }
        .mkp-row + .mkp-row .lbl { margin-top: 36px; }
        .mkp-row .lbl .bar { width: 1px; height: 14px; background: var(--bar); margin: 0 6px; }
        .mkp-row .lbl .val { font-size: 12px; color: var(--fg2); }
        /* slider (10139.js): track rgba(223,226,227,.4), fill #FFB921 wraps a 36px white thumb (no shadow);
           range labels 12px at 15px: min rgba(255,255,255,.6) on the fill, max #B2B2B2 under it */
        .mkp-slider { position: relative; height: 46px; margin-top: 18px; border-radius: 23px; background: var(--track); overflow: hidden; }
        .mkp-slider .fill { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 23px; background: ${ACCENT}; width: 0%; z-index: 1; }
        .mkp-slider.dis .fill { background: transparent; }
        .mkp-slider .endmin, .mkp-slider .endmax { position: absolute; top: 0; bottom: 0; display: flex; align-items: center; font-size: 12px; }
        .mkp-slider .endmin { left: 15px; color: rgba(255,255,255,0.6); z-index: 2; }
        .mkp-slider .endmax { right: 15px; color: #B2B2B2; z-index: 0; }
        .mkp-slider .knob { position: absolute; top: 50%; width: 36px; height: 36px; border-radius: 50%; background: #fff; transform: translate(-50%, -50%); z-index: 3; left: 23px; }
        .mkp-slider input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; z-index: 4; }
        .mkp-slider.dis input { pointer-events: none; cursor: default; }
      </style>
      <ha-card class="mkp${this._spec ? " spec" : ""}" data-lvl="off">
        <div class="mkp-hero">
          <div class="mkp-bubbles" id="mkp-bubbles"><div class="set s1"></div><div class="set s2"></div><div class="set s3"></div></div>
          <div class="mkp-fg">
            <div class="mkp-title">${this._title}</div>
            <div class="mkp-conn">${PRO_CONNECT_SVG}<div class="t">Connecting device…</div></div>
            <div class="mkp-live">
              <div class="mkp-caption">Current temperature</div>
              <div class="mkp-temp"><span class="big" id="mkp-big">--</span><span class="unit" id="mkp-unit">°C</span></div>
              <div class="mkp-status" id="mkp-status"></div>
              <div class="mkp-err" id="mkp-err">${PRO_WARN_SVG}<div class="tx"><div class="et"></div><div class="ed"></div></div></div>
            </div>
          </div>
        </div>
        <div class="mkp-lower">
          <div class="mkp-water">
            <div class="layer l1" style="--wcol:var(--wave)"><div class="band"></div><div class="body"></div></div>
            <div class="layer l2" style="--wcol:var(--wave)"><div class="band"></div><div class="body"></div></div>
          </div>
          <div class="mkp-boil"><div class="in"><svg viewBox="0 0 360 140">
            <rect x="0" y="${PRO_BOIL_BODY}" width="360" height="${140 - PRO_BOIL_BODY}"/>
            ${PRO_BOIL_BUMPS.map(([cx, r, mid], i) => `<circle cx="${cx}" cy="${mid}" r="${r}" style="animation-name:mkp-bump${i}"/>`).join("")}
          </svg><div class="body"></div></div></div>
          <div class="mkp-under uw"></div><div class="mkp-under u12"></div>
          <div class="mkp-sheet">
            ${this._ent.boil || this._ent.keep_warm ? `<div class="mkp-actions">
              ${this._ent.boil ? `<button class="mkp-act" data-k="boil">${svg("boil")}<span>Boil</span></button>` : ""}
              ${this._ent.keep_warm ? `<button class="mkp-act" data-k="keep_warm">${svg("cup")}<span>Keep warm</span></button>` : ""}
            </div>` : ""}
            <div class="mkp-h">Keep warm settings</div>
            <div class="mkp-gears" id="mkp-gears"></div>
            <div class="mkp-row">
              <div class="lbl">Temperature<span class="bar"></span><span class="val" id="mkp-tval"></span></div>
              <div class="mkp-slider" id="mkp-tslider"><div class="fill"></div><div class="endmin"></div><div class="endmax"></div><div class="knob"></div><input type="range"/></div>
            </div>
            <div class="mkp-row">
              <div class="lbl">Duration<span class="bar"></span><span class="val" id="mkp-dval"></span></div>
              <div class="mkp-slider" id="mkp-dslider"><div class="fill"></div><div class="endmin"></div><div class="endmax"></div><div class="knob"></div><input type="range"/></div>
            </div>
          </div>
        </div>
      </ha-card>`;

    this._buildBubbles();
    this._layout();
    if (window.ResizeObserver) {
      this._ro = new ResizeObserver(() => this._layout());
      this._ro.observe(this.querySelector("ha-card.mkp"));
    }

    const gearsEl = this.querySelector("#mkp-gears");
    this._gearEls = [];
    for (let n = 1; n <= PRESET_COUNT; n++) {
      const g = document.createElement("div");
      g.className = "mkp-gear";
      g.innerHTML = `<span class="t">--</span><span class="u">℃</span>`;
      // GearView: every gear is inactive while disabled, and the selected one always.
      g.addEventListener("click", () => {
        if (this._disabled || n === this._activePreset()) return;
        this._call("select", "select_option", { entity_id: this._ent.select, option: String(n) });
      });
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
      if (this._disabled) return;
      this._dragging = key;
      const unit = key === "temp" ? "℃" : " h";
      this._paint(root, parseFloat(input.min), parseFloat(input.max), parseFloat(input.value), unit);
      if (key === "temp") this.querySelector("#mkp-tval").textContent = `${Math.round(parseFloat(input.value))}°C`;
      else this.querySelector("#mkp-dval").textContent = `Keep warm continuously for ${input.value} h`;
    });
    const end = () => { if (this._dragging !== key) return; commit(parseFloat(input.value)); this._dragging = null; };
    input.addEventListener("change", end);
    input.addEventListener("pointerup", end);
  }

  _paint(root, min, max, val, unit) {
    const pct = max > min ? Math.max(0, Math.min(1, (val - min) / (max - min))) : 0;
    // CustomSlider (10139.js): thumb 36px (height-10), 5px from the fill's end; the fill WRAPS the
    // thumb: width = pct * (w - 46) + 46, so knob centre = fill end - 23.
    const travel = `${pct} * (100% - 46px)`;
    root.querySelector(".knob").style.left = `calc(23px + ${travel})`;
    root.querySelector(".fill").style.width = `calc(46px + ${travel})`;
    root.querySelector(".endmin").textContent = `${min}${unit}`;
    root.querySelector(".endmax").textContent = `${max}${unit}`;
  }

  // fault sensor value with a plugin error card (10214.js), or null
  _faultKey() {
    const f = this._st(this._ent.fault);
    if (this._avail(this._ent.fault) && PRO_FAULT[f]) return f;
    // v12: AA02 status 5 without an error code -> show it as the sensor error
    if (!this._spec && this._st(this._ent.status) === "sensor_fault") return "sensor";
    return null;
  }

  // StatusView (10223.js / spec 10913)
  _statusText(raw, t) {
    if (raw === "heating" || raw === "boiling") return t !== null && t >= 98 ? STATUS_LABEL.boiling : STATUS_LABEL.heating;
    if (raw === "keeping_warm") {
      const m = Math.round(this._num(this._ent.elapsed) || 0);
      if (m > 0) {
        const h = Math.floor(m / 60), mm = m % 60;
        return h ? `Kept warm for ${h} h and ${mm} min` : `Kept warm for ${mm} min`;
      }
    }
    return STATUS_LABEL[raw] || "";
  }

  // The plugin's screen at this card's width: see PHONE_ASPECT.
  _layout() {
    const card = this.querySelector("ha-card.mkp");
    const W = card && card.clientWidth;
    if (!W) return;
    const u = W / 360, H = W * PHONE_ASPECT, nav = PHONE_NAV;
    const ctrl = 367 * u + 12;                          // control area + iPhone bottom margin
    const pb = Math.max(0, (H - nav - ctrl - 165) / 3); // status view paddingBottom (10223 / 10913)
    let S, sheetTop, bubBottom, bubH, bandTop, band, boilTop = 0;
    if (!this._spec) {
      // v12 10079: status flex 1 above a 367u control view pinned to the bottom; white card 357u, centred,
      // marginTop -10. MainPageWave fills the page: a 51u band on 367u of water, at the screen bottom.
      S = H - nav - ctrl;
      sheetTop = H - ctrl + 5 * u - 10;
      bubBottom = nav + H - 427 * u; bubH = H - 367 * u;          // 10241: bottom 367u + 60u in a box from y = 88
      band = 51 * u; bandTop = H - 367 * u - band;
      boilTop = nav + H - 53 * u - 440 * u;                       // 10313: bottom 53u in a box from y = 88
    } else {
      // v13-v16 10085 when the screen is under 780u tall (an iPhone's shape): a 413u - status bar - 53 status
      // area, then the white card (marginTop -10) in a scroll view.
      S = 413 * u - PHONE_STATUSBAR - 53;
      sheetTop = nav + S - 10;
      const ch = H - PHONE_STATUSBAR - 367 * u;                   // 10931 CONTROLLERHEIGHT (navbarHeight 44)
      bubBottom = nav + H - (ch + 60 * u); bubH = H - ch;
      band = Math.round(50 * u);                                  // 11009: 2 x 50u + (H - 413u + 34) tall,
      bandTop = nav + H - 2 * band - (H - 413 * u + 34);          // at the bottom of a box from y = 88
    }
    // Compact (default): the status area is as tall as on a 375 x 740 screen, a bit shorter than the phone. Everything
    // below it keeps its place relative to the white card, so the water still meets the card's top edge.
    // `full_height: true` keeps the 375 x 812 screen.
    let pbx = pb;
    if (!this._config.full_height) {
      const target = Math.max(185, W * COMPACT_ASPECT - nav - ctrl);
      const cut = Math.max(0, S - target);
      S -= cut; sheetTop -= cut; bubBottom -= cut; bubH -= cut; bandTop -= cut; boilTop -= cut;
      pbx = Math.max(0, (S - 165) / 3);
    }
    const set = (k, v) => card.style.setProperty(k, `${v.toFixed(2)}px`);
    set("--u", u); set("--s-h", S); set("--s-pb", pbx);
    set("--hero-h", sheetTop + 30);                     // .mkp-lower overlaps the hero by 30px
    set("--bub-h", bubH); set("--bub-top", bubBottom - bubH);
    set("--w-top", bandTop - sheetTop); set("--w-band", band);
    set("--boil-top", boilTop - sheetTop);
    this._band = band;
    this._W = W;
    if (!this._spec) {
      // one wavelength (1.5 W) per run, in 80 ms steps of 10 or 20 px
      const step = this._lvl === "warm" ? 20 : 10, n = Math.max(1, Math.round(1.5 * W / step));
      card.style.setProperty("--wsteps", n);
      card.style.setProperty("--wdur", `${(n * 0.08).toFixed(2)}s`);
    }
    this._waveKey = null; this._paintWave();
    if (Math.abs((this._bubW || 0) - W) > 20) this._buildBubbles();   // spread them over the real width
  }

  // Wave tiles for the current water height and colour.
  _paintWave() {
    const card = this.querySelector("ha-card.mkp");
    if (!card || !this._band) return;
    const col = this._spec ? LEVELS[this._lvl === "warm" ? "warm" : "cold"].col : PRO12_WAVE_COLORS[this._wIdx || 0];
    const surf = this._spec ? WAVE_SURF : (this._wh || 35);
    const key = `${col}|${surf}|${this._band}`;
    if (this._waveKey === key) return;
    this._waveKey = key;
    card.style.setProperty("--wimg1", waveTile(5, col, this._band, surf));
    card.style.setProperty("--wimg2", waveTile(20, col, this._band, surf));
    card.style.setProperty("--wave", col);
  }

  // v12 MainPageWave.updateStatus: cold <-> warm lowers or raises the water in 0.5 px steps every 200 ms
  // (moving one colour per step), hot or offline fades it out, coming back from those sets it at once.
  _wave12(lvl) {
    const water = this.querySelector(".mkp-water");
    const prev = this._w12lvl;
    this._w12lvl = lvl;
    if (prev === lvl) return;
    clearTimeout(this._wTimer);
    const show = (wh, idx) => { this._wh = wh; this._wIdx = idx; this._paintWave(); water.classList.remove("hide"); };
    if (lvl === "off" || lvl === "hot") { water.classList.add("hide"); return; }
    if ((prev === "cold" || prev === "warm") && prev !== lvl) {
      const down = lvl === "warm";
      const tick = () => {
        const wh = this._wh + (down ? -0.5 : 0.5);
        if (wh < 20 || wh > 35) return;
        this._wh = wh;
        this._wIdx = Math.min(6, Math.max(0, (this._wIdx || 0) + (down ? 1 : -1)));
        this._paintWave();
        this._wTimer = setTimeout(tick, 200);
      };
      tick();
      return;
    }
    show(lvl === "warm" ? 20 : 35, lvl === "warm" ? 6 : 0);
  }

  // Bubbles like the plugin: new random places each time a set appears.
  _buildBubbles() {
    const W = this._W || 380;
    this._bubW = this._W;
    const rnd = (m) => Math.random() * m;
    const third = Array.from({ length: 8 }, (_, i) => i * (W / 8) + rnd(10)).sort(() => Math.random() - 0.5);
    // [set, count, left(i), fall, pops (even, odd), duration, delay step, swings (even, odd), swing easing]
    const sets = [
      [".s1", 6, () => rnd(W - 6), "mkp-fall-half", ["mkp-pop1a", "mkp-pop1b"], "var(--bubdur, 3s)", 0.5, ["mkp-sw1", "mkp-sw1"], "ease-in"],
      [".s2", 15, () => rnd(W - 50), "mkp-fall-top", ["mkp-pop2", "mkp-pop2"], "2s", 2 / 15, ["mkp-sw2", "mkp-sw2"], "ease"],
      [".s3", 8, (i) => third[i], "mkp-fall-third", ["mkp-pop3a", "mkp-pop3b"], "2.5s", 2.5 / 8, ["mkp-sw3a", "mkp-sw3b"], "ease-in"],
    ];
    for (const [sel, n, left, fall, pops, dur, step, swings, sease] of sets) {
      const set = this.querySelector(`#mkp-bubbles ${sel}`);
      set.textContent = "";
      for (let i = 0; i < n; i++) {
        const f = document.createElement("div");
        f.className = "fall";
        f.style.left = `${left(i).toFixed(1)}px`;
        f.style.setProperty("--fall", fall);
        f.style.setProperty("--pop", pops[i % 2]);
        f.style.setProperty("--dur", dur);
        f.style.setProperty("--delay", `${(i * step).toFixed(3)}s`);
        f.style.setProperty("--swing", swings[i % 2]);
        f.style.setProperty("--sdur", dur);
        f.style.setProperty("--sease", sease);
        f.innerHTML = '<div class="sw"><div class="b"></div></div>';
        set.appendChild(f);
      }
    }
  }

  _update() {
    if (!this._built || !this._hass) return;
    const card = this.querySelector("ha-card.mkp");
    const hero = this.querySelector(".mkp-hero");

    // dark mode follows HA theme
    const dark = !!(this._hass.themes && this._hass.themes.darkMode);
    card.classList.toggle("dark", dark);

    // Animation level (bubbles/waves) follows the temperature whenever connected, also on a fault.
    const t = this._avail(this._ent.temp) ? this._num(this._ent.temp) : null;
    const lvl = t === null ? "off" : t <= 40 ? "cold" : t <= 80 ? "warm" : "hot";
    const off = lvl === "off";
    const fault = off ? null : this._faultKey();
    const raw = this._st(this._ent.status);
    // Background: v12 turns blue on an error (10079.js updateStatus(3,0)); spec keeps the temperature
    // level, but a status code outside 0..4 gives navy (10922 bgIndex 0).
    const rc = this._attr(this._ent.status, "raw_code");
    const code = rc === undefined || rc === null || rc === "" ? NaN : Number(rc);
    const odd = this._spec && !off && (raw === "sensor_fault" || (Number.isFinite(code) && (code < 0 || code > 4)));
    const bg = odd ? "off" : (fault && !this._spec ? "cold" : lvl);
    let base = LEVELS[bg].base, glow = LEVELS[bg].glow;
    if (this._spec && dark) { base = bg === "off" ? LEVELS.off.base : "#000"; glow = "#000"; }
    // gradient props live on the CARD so the full-card background (visible around the
    // inset control card) cross-fades; typed @property values interpolate.
    if (this._bgKey !== base + glow) {
      const first = this._bgKey === undefined;
      this._bgKey = base + glow;
      card.style.setProperty("--mkp-base", base);
      clearTimeout(this._glowTimer);
      if (first) {
        card.style.setProperty("--mkp-glow", glow);
      } else {
        card.classList.remove("bgswap"); void card.offsetWidth; card.classList.add("bgswap");
        this._glowTimer = setTimeout(() => card.style.setProperty("--mkp-glow", glow), 1000);
      }
    }
    card.style.setProperty("--bubcolor", LEVELS[lvl].col);
    card.style.setProperty("--bubdur", `${LEVELS[lvl].bubdur || 3}s`);
    if (this._lvl !== lvl) {
      const first = this._lvl === undefined;
      this._lvl = lvl;
      if (!first) {
        this._buildBubbles();
        // v13-v16 swap their wave and boil components (they slide in again); v12 only re-mounts the boil
        for (const el of this.querySelectorAll(this._spec ? ".mkp-water, .mkp-boil" : ".mkp-boil")) {
          el.style.animation = "none"; void el.offsetWidth; el.style.animation = "";
        }
      }
      this._layout();                                   // v12 wave speed follows the level
    }
    card.dataset.lvl = lvl;
    if (!this._spec) this._wave12(lvl);
    this._paintWave();


    hero.classList.toggle("off", off);
    this.querySelector("#mkp-big").textContent = fault || t === null ? "--" : Math.round(t);
    this.querySelector("#mkp-unit").style.display = fault ? "none" : "";
    const st = this.querySelector("#mkp-status");
    st.textContent = fault || odd ? "" : this._statusText(raw, t);
    st.style.display = fault ? "none" : "";
    const err = this.querySelector("#mkp-err");
    err.classList.toggle("show", !!fault);
    if (fault) {
      err.querySelector(".et").textContent = PRO_FAULT[fault][0];
      err.querySelector(".ed").textContent = PRO_FAULT[fault][1];
    }
    this._updateActions(lvl, raw);

    // ControlView: disabled = error > 0 || not connected
    const disabled = off || !!fault;
    this._disabled = disabled;
    const active = this._activePreset();
    for (let n = 1; n <= PRESET_COUNT; n++) {
      const el = this._gearEls[n - 1];
      const pt = this._num(this._ent.presetTemp(n));
      el.querySelector(".t").textContent = pt === null ? "--" : Math.round(pt);
      el.classList.toggle("active", n === active);
      el.classList.toggle("dis", disabled);
    }

    this._sync("#mkp-tslider", "temp", this._ent.presetTemp(active), "#mkp-tval", "℃", (v) => `${Math.round(v)}°C`, "--°C", off, disabled);
    this._sync("#mkp-dslider", "dur", this._ent.presetDur(active), "#mkp-dval", " h", (v) => `Keep warm continuously for ${v} h`,
      "Keep warm continuously for -- h", off, disabled);
  }

  _sync(sel, key, entId, valSel, unit, fmt, blank, off, disabled) {
    const root = this.querySelector(sel);
    const input = root.querySelector("input");
    root.classList.toggle("dis", disabled);
    input.disabled = disabled;
    if (disabled && this._dragging === key) this._dragging = null;
    const mn = this._attr(entId, "min"), mx = this._attr(entId, "max"), sp = this._attr(entId, "step");
    if (mn !== undefined) input.min = mn;
    if (mx !== undefined) input.max = mx;
    if (sp !== undefined) input.step = sp;
    const v = off ? null : this._num(entId);
    if (v === null) {
      // offline: "--" and the thumb at the start (10115.js value 0)
      input.value = input.min;
      this._paint(root, parseFloat(input.min), parseFloat(input.max), parseFloat(input.min), unit);
      this.querySelector(valSel).textContent = blank;
    } else if (this._dragging !== key) {
      input.value = v;
      this._paint(root, parseFloat(input.min), parseFloat(input.max), v, unit);
      this.querySelector(valSel).textContent = fmt(v);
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
  // gen0 additions (shapes after the v1-v7 plugins; redrawn, no plugin images used)
  thermo: '<g transform="rotate(30 12 12)"><path d="M10 4.5a2 2 0 0 1 4 0v8.6a4.2 4.2 0 1 1-4 0z"/><circle cx="12" cy="16.6" r="2" fill="currentColor" stroke="none"/><path d="M12 14.6V9"/></g>',
  jug: '<path fill="currentColor" stroke="none" d="M7.2 9.5h9.3v10.2a1.3 1.3 0 0 1-1.3 1.3H8.5a1.3 1.3 0 0 1-1.3-1.3V12L5.3 9.8z"/><path d="M16.5 11.5h1.6a1.4 1.4 0 0 1 1.4 1.4v3.2a1.4 1.4 0 0 1-1.4 1.4h-1.6"/><path fill="currentColor" stroke="none" d="M3 6.2a1.6 1.6 0 0 1 1.9-1.5 1.9 1.9 0 0 1 3.5.3 1.4 1.4 0 0 1 .2 2.8H4.4A1.6 1.6 0 0 1 3 6.2z"/>',
  chevronL: '<path d="M14.5 6l-6 6 6 6"/>',
  linkSolid: '<rect x="2.25" y="13.8" width="9.5" height="6.4" rx="3.2" transform="rotate(-45 7 17)" stroke-width="2.6"/><rect x="12.25" y="3.8" width="9.5" height="6.4" rx="3.2" transform="rotate(-45 17 7)" stroke-width="2.6"/>',
  fCoffee: '<g fill="currentColor" stroke="none"><path d="M6 8.5h10.5v4.2a4.5 4.5 0 0 1-4.5 4.5h-1.5A4.5 4.5 0 0 1 6 12.7z"/><path d="M16.5 9.6h1.2a2.4 2.4 0 0 1 0 4.8h-1.6v-1.5h1.6a.9.9 0 0 0 0-1.8h-1.2z"/><rect x="4" y="18.2" width="15" height="1.6" rx=".8"/></g>',
  fTea: '<g fill="currentColor" stroke="none"><path d="M6.5 10.5h10a5 5 0 0 1-5 6.5 5 5 0 0 1-5-6.5z"/><path d="M8.6 10.5a2.9 2.9 0 0 1 5.8 0z"/><circle cx="11.5" cy="6.9" r=".9"/><path d="M16.2 11.4l3.6-2.2.6 1-3.3 2.8zM6.8 11.4H5.4a1.9 1.9 0 0 0 0 3.8h1.6v-1.4H5.4a.5.5 0 0 1 0-1h1.2z"/></g>',
  fRice: '<g fill="currentColor" stroke="none"><path d="M4 11.5h16a8 8 0 0 1-16 0z"/><path d="M14.2 11l3.6-6 1.1.7-3.2 5.3z"/><path d="M11 4.2c.7 1 1.2 1.8 1.2 2.4a1.2 1.2 0 0 1-2.4 0c0-.6.5-1.4 1.2-2.4z"/><rect x="9" y="19.4" width="6" height="1.4" rx=".7"/></g>',
  fMilk: '<g transform="rotate(35 12 12)" fill="currentColor" stroke="none"><path d="M8.8 9h6.4v9.6a2.4 2.4 0 0 1-2.4 2.4h-1.6a2.4 2.4 0 0 1-2.4-2.4z"/><rect x="8.2" y="7.4" width="7.6" height="1.9" rx=".6"/><path d="M10.4 7.4l.6-2.6a1 1 0 0 1 2 0l.6 2.6z"/></g>',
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
  { t: 80, icon: "teapot", hint: "Suitable for brewing white tea" },
  { t: 70, icon: "bowl", hint: "Suitable for mixing rice flour" },
  { t: 50, icon: "bottle", hint: "Suitable for preparing milk" },
  { t: 40, icon: "sachet", hint: "Suitable for Probiotics electuary" },
];
// Bubble colours per header band, after the plugin's PaopaoAnimate.
const CLASSIC_BANDS = [[45, "#18ade5", "#3ac1fc"], [70, "#1f6ee4", "#49ceff"], [85, "#b519d8", "#ff79e1"], [999, "#f0592d", "#ff8c47"]];

class MiKettleClassicLayout extends _KettleLayoutBase {
  _build() {
    this.innerHTML = `
      <style>
        ha-card.mkc { overflow: hidden; border-radius: 16px; padding: 0; background: #f2f2f2; container-type: inline-size;
          --c-title:#585858; --c-detail:#bcbcbc; --c-mode:#7a7a7a; --c-card:#fff; --c-band:#f2f2f2; --c-line:rgb(234,234,234);
          --c-ring:rgba(0,0,0,.3); --c-glyph:#666; --c-swoff:#f0f0f0; --c-swedge:rgba(0,0,0,.1); }
        ha-card.mkc.dark { --c-title:#e8e8e8; --c-detail:#8a8a8a; --c-mode:#a0a0a0; --c-card:#1c1c1e; --c-band:#000; --c-line:#2c2c2e;
          background:#000; --c-ring:rgba(255,255,255,.35); --c-glyph:#bbb; --c-swoff:#3a3a3c; --c-swedge:rgba(255,255,255,.12); }
        /* Header: 990/1080 of the width tall in the plugin (title bar included), content centred below the title. */
        .mkc-head { position: relative; height: min(91.7cqw, 380px); min-height: 250px; color: #fff; text-align: center; overflow: hidden;
          display: flex; flex-direction: column; background: var(--mkc-bg, rgb(145,145,145)); transition: background-color 2s ease; }
        /* TopView 10217: the white glow image (3.png) is drawn over the bubbles, under the status */
        .mkc-head::after { content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 1;
          background: radial-gradient(ellipse 110% 100% at 50% 100%, rgba(255,255,255,.52), rgba(255,255,255,.02)); }
        /* TitleBarBlack without a type: whiteTitleText #ffffffcc (checked in com.viomi.ymKettle 1.0.47 and app screenshots) */
        .mkc-name { position: relative; z-index: 2; height: 44px; line-height: 44px; font-size: 15px; font-weight: 400; color: rgba(255,255,255,.8);
          white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding: 0 16px; }
        .mkc-main { position: relative; z-index: 2; flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; padding-bottom: 18px; }
        .mkc-temp { position: relative; font-size: min(22.4cqw, 90px); font-weight: 500; line-height: 1; letter-spacing: -2px; font-variant-numeric: tabular-nums; }
        .mkc-temp sup { position: absolute; left: 100%; top: 2px; margin-left: 2px; font-size: 15px; font-weight: 400; line-height: 1; letter-spacing: 0; }
        .mkc-icon { width: min(23.5cqw, 94px); height: min(23.5cqw, 94px); }
        .mkc-icon.jug { margin-left: -6cqw; }
        .mkc-icon svg { width: 100%; height: 100%; }
        .mkc-status { font-size: 15px; margin-top: 6px; }
        .mkc-bubbles { position: absolute; inset: 0; z-index: 1; pointer-events: none; }
        .mkc-bubbles .b { position: absolute; bottom: -60px; border-radius: 50%; opacity: 0;
          background: var(--mkc-bub, #3ac1fc); animation: mkc-rise var(--d) linear var(--delay) infinite; }
        .mkc-head:not(.heating) .mkc-bubbles { display: none; }
        @keyframes mkc-rise { 0% { transform: translateY(0); opacity: var(--o1); }
          100% { transform: translate(var(--dx, 0px), calc(-1 * min(91.7cqw, 380px) - 60px)); opacity: var(--o2); } }

        /* White sections: icon column 44/1080, text 30/1080 after it; slider and presets start at 74/1080. */
        .mkc-card { background: var(--c-card); padding: 22px 24px; margin-top: 8px; --ind: 26px; }
        .mkc-card:first-of-type { margin-top: 0; }
        .mkc-row { display: flex; align-items: flex-start; gap: 10px; }
        .mkc-row .ic { width: 16px; height: 18px; flex: none; margin-top: 1px; }
        .mkc-row .ic svg { width: 100%; height: 100%; stroke-width: 2.4; }
        .mkc-row .tx { flex: 1; min-width: 0; }
        .mkc-t { color: var(--c-title); font-size: 15px; }
        .mkc-d { color: var(--c-detail); font-size: 11px; margin-top: 5px; line-height: 1.5; }

        .mkc-range { display: block; width: calc(100% - var(--ind)); margin: 16px 0 6px var(--ind); -webkit-appearance: none; appearance: none; height: 4px; border-radius: 2px;
          background: linear-gradient(90deg, #18c8ff var(--p,0%), #d9d9d9 var(--p,0%)); outline: none; }
        .mkc-range::-webkit-slider-thumb { -webkit-appearance: none; width: 22px; height: 22px; border-radius: 50%;
          background: #fff; border: 1px solid rgb(248,201,138); box-shadow: 0 1px 4px rgba(0,0,0,.2); cursor: pointer; }
        .mkc-range::-moz-range-thumb { width: 22px; height: 22px; border-radius: 50%; background: #fff;
          border: 1px solid rgb(248,201,138); box-shadow: 0 1px 4px rgba(0,0,0,.2); cursor: pointer; }
        .mkc-ends { display: flex; justify-content: space-between; color: var(--c-detail); font-size: 12px; margin-left: var(--ind); }

        .mkc-presets { display: flex; justify-content: space-between; margin: 20px 0 6px var(--ind); }
        .mkc-p { display: flex; flex-direction: column; align-items: center; gap: 6px; cursor: pointer; user-select: none; width: 50px; }
        .mkc-p .c { width: 50px; height: 50px; border-radius: 50%; box-shadow: inset 0 0 0 1.5px var(--c-ring);
          color: var(--c-glyph); display: flex; align-items: center; justify-content: center; transition: all .2s; }
        .mkc-p .c svg { width: 28px; height: 28px; }
        .mkc-p .l { font-size: 11px; color: var(--c-detail); white-space: nowrap; }
        .mkc-p.custom .l { font-size: 10px; }
        .mkc-p.on .c { background: #FC7A12; box-shadow: none; color: #fff; }
        .mkc-p.on .l { color: rgb(250,122,41); }
        .mkc-p.custom { cursor: default; }

        /* Keep-warm mode: two choices side by side, icon left of its text (the second one right-aligned). */
        .mkc-modes { display: flex; gap: 8px; margin-bottom: 10px; }
        .mkc-m { flex: 1; min-width: 0; display: flex; align-items: center; gap: 7px; cursor: pointer;
          font-size: 13px; line-height: 1.35; color: var(--c-mode); }
        .mkc-m:last-child { justify-content: flex-end; }
        .mkc-m .c { width: 50px; height: 50px; flex: none; border-radius: 50%; box-shadow: inset 0 0 0 1.5px var(--c-ring); color: var(--c-glyph);
          display: flex; align-items: center; justify-content: center; transition: all .2s; }
        .mkc-m .c svg { width: 28px; height: 28px; }
        .mkc-m .x { max-width: 104px; }
        .mkc-m.on { color: #18ade5; } .mkc-m.on .c { background: #18ADE5; color: #fff; box-shadow: none; }
        .mkc-sub { display: flex; align-items: center; gap: 12px; margin-top: 16px; padding-top: 16px; border-top: 1px solid var(--c-line); }

        /* Switch after the plugin's Switch: 44x24 track, 18 px knob 3 px in, hairline edges, no shadow. */
        .mkc-sw { width: 44px; height: 24px; box-sizing: border-box; border-radius: 12px; background: var(--c-swoff); position: relative; flex: none; cursor: pointer;
          border: .5px solid var(--c-swedge); transition: background .2s; }
        .mkc-sw::after { content: ""; position: absolute; top: 2.5px; left: 2.5px; width: 18px; height: 18px; box-sizing: border-box; border-radius: 50%;
          background: #fff; border: .5px solid rgba(0,0,0,.1); transition: transform .2s; }
        .mkc-sw.on { background: rgb(86,165,247); } .mkc-sw.on::after { transform: translateX(19px); }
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
            <div class="mkc-row"><div class="ic" style="color:#FC7A12">${svg("thermo")}</div>
              <div class="tx"><div class="mkc-t">Water temperature</div><div class="mkc-d" id="mkc-temp-d"></div></div></div>
            <div class="mkc-presets" id="mkc-presets"></div>
            <input class="mkc-range" id="mkc-temp" type="range" min="40" max="90" step="5">
            <div class="mkc-ends"><span>40 ℃</span><span>90 ℃</span></div>
          </div>
          <div class="mkc-card">
            <div class="mkc-modes">
              <div class="mkc-m" data-mode="0"><div class="c">${svg("boilCool")}</div><div class="x">Cool down to the set temperature</div></div>
              <div class="mkc-m" data-mode="1"><div class="c">${svg("warmUp")}</div><div class="x">Warm up to the set temperature</div></div>
            </div>
            <div class="mkc-sub" id="mkc-noreboil">
              <div class="tx" style="flex:1"><div class="mkc-t">Do not boil again</div>
                <div class="mkc-d">Press the Warm up button to warm up the water</div></div>
              <div class="mkc-sw" id="mkc-noreboil-sw"></div>
            </div>
          </div>
          <div class="mkc-card">
            <div class="mkc-row" style="align-items:center"><div class="tx"><div class="mkc-t">Extended warm up</div>
              <div class="mkc-d">Keep the water warm after you pick up the kettle and return it to its base (45 ℃ or higher)</div></div>
              <div class="mkc-sw" id="mkc-memory-sw"></div></div>
          </div>
        </div>
      </ha-card>`;
    this.$(".mkc-name").textContent = this._config.name || "Mi Kettle";
    const presets = this.$("#mkc-presets");
    this._presetEls = [];
    for (const p of CLASSIC_PRESETS.slice(0, 3)) {
      const el = document.createElement("div");
      el.className = "mkc-p"; el.innerHTML = `<div class="c">${svg(p.icon)}</div><div class="l">${p.t} ℃</div>`;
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

  // Bubbles after the plugin's PaopaoAnimate: temp/2+20 of them (20-40), up to (2*temp-27, max 150)/1080 of the width
  // across, rising in (3000-20*temp, min 1000) ms with a sideways drift, fading between two random opacities.
  _bubbles(t) {
    const key = Math.round(t / 5);
    if (this._bubKey === key) return;
    this._bubKey = key;
    const bub = this.$(".mkc-bubbles");
    bub.innerHTML = "";
    const temp = key * 5, w = this.offsetWidth || 380, r = w / 1080;
    let seed = 7 + key;
    const rnd = () => { seed = (seed * 9301 + 49297) % 233280; return seed / 233280; };
    const count = Math.min(40, Math.max(20, Math.round(temp / 2 + 20))), speed = Math.max(1000, 3000 - 20 * temp);
    const maxsize = Math.min(150, Math.max(5, 2 * temp - 27));
    for (let i = 0; i < count; i++) {
      const b = document.createElement("div");
      const d = (rnd() * maxsize + 5) * r;
      let o1 = rnd(); if (o1 < 0.3) o1 = 0;
      b.className = "b"; b.style.width = b.style.height = `${d.toFixed(1)}px`; b.style.left = `${(rnd() * 100).toFixed(1)}%`;
      b.style.setProperty("--d", `${speed}ms`); b.style.setProperty("--delay", `${Math.round(rnd() * speed)}ms`);
      b.style.setProperty("--o1", o1.toFixed(2)); b.style.setProperty("--o2", rnd().toFixed(2));
      b.style.setProperty("--dx", `${((rnd() > 0.5 ? 1 : -1) * rnd() * 100 * r).toFixed(1)}px`);
      bub.appendChild(b);
    }
  }

  _tempText(t) {
    const p = CLASSIC_PRESETS.find((x) => x.t === Math.round(t));
    return `${Math.round(t)} ℃${p && p.hint ? " " + p.hint : ""}`;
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
    if (connected && !fault && t !== null) [, bg, bubble] = CLASSIC_BANDS.find(([max]) => t <= max);
    head.style.setProperty("--mkc-bg", bg); head.style.setProperty("--mkc-bub", bubble);
    const heating = connected && !fault && (status === "heating" || status === "boiling");
    head.classList.toggle("heating", heating);
    if (heating && t !== null) this._bubbles(t);

    const boiling = connected && !fault && t !== null && ((heating && t >= 98) || t >= 100);
    const icon = this.$(".mkc-icon"), num = this.$(".mkc-temp");
    let statusText = "";
    icon.classList.toggle("jug", boiling && connected && !fault);
    if (!connected) { icon.innerHTML = svg("link"); statusText = "Device isn't connected"; }
    else if (fault) { icon.innerHTML = svg("link"); statusText = FAULT_TEXT[fault] || FAULT_TEXT.unknown; }
    else if (boiling) { icon.innerHTML = svg("jug"); statusText = "Boiling"; }
    else {
      const mins = this._num("keep_warm_elapsed");
      if (status === "keeping_warm" || (status === "cooling_down" && this._on("done"))) {
        // Plugin: has_warm_time + h + " h " + m + " minute"; plain "Keeping warm" before the first minute.
        const h = mins ? Math.floor(mins / 60) : 0, m = mins ? Math.round(mins % 60) : 0;
        statusText = h ? `Warming ${h} h ${m} minute` : m > 0 ? `Warming ${m} minute` : "Keeping warm";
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
  { t: 90, name: "Coffee", icon: "fCoffee" },
  { t: 80, name: "White tea", icon: "fTea" },
  { t: 70, name: "Baby rice flour", icon: "fRice" },
  { t: 50, name: "Milk powder", icon: "fMilk" },
];

class MiKettleViomiLayout extends _KettleLayoutBase {
  _build() {
    this.innerHTML = `
      <style>
        ha-card.mkv { position: relative; overflow: hidden; border-radius: 16px; padding: 0; background: #fff;
          --v-fg:#787878; --v-val:#686868; --v-name:rgba(0,0,0,.8); --v-sheet:#f7f7f7; --v-row:#fff; --v-sep:rgba(0,0,0,.15); --v-txt:#333;
          --v-ch:rgba(0,0,0,.2); --v-off:#4D4D4D; --v-ink:0,0,0; --v-swoff:#f0f0f0; --v-swedge:rgba(0,0,0,.1); }
        ha-card.mkv.dark { background:#000; --v-fg:#9a9a9a; --v-val:#d0d0d0; --v-name:#eee; --v-sheet:#000; --v-row:#1c1c1e; --v-sep:rgba(255,255,255,.15);
          --v-txt:#eee; --v-ch:rgba(255,255,255,.3); --v-off:#9a9a9a; --v-ink:255,255,255; --v-swoff:#3a3a3c; --v-swedge:rgba(255,255,255,.12); }
        .mkv-top { position: relative; overflow: hidden; padding-bottom: 40px; container-type: inline-size; }
        /* Five balls, 336/375 of the width, at the plugin's bottom-right offsets (FloatBalls), lowered by 24cqw because the
           card's top area is shorter than a phone screen (the top ball starts about half-way down, as in the plugin);
           gradient top-left -> bottom-right. */
        .mkv-ball { position: absolute; width: 89.6cqw; height: 89.6cqw; border-radius: 50%; pointer-events: none;
          background: linear-gradient(135deg, color-mix(in srgb, var(--v-c) 40%, transparent), color-mix(in srgb, var(--v-c) 8%, transparent));
          transition: transform .5s ease, background .7s ease; }
        .mkv-ball.b1 { right: -15.5cqw; bottom: -39.5cqw;
          background: linear-gradient(135deg, transparent, color-mix(in srgb, var(--v-c) 40%, transparent)); }
        .mkv-ball.b2 { right: 0; bottom: -68.8cqw; } .mkv-ball.b3 { right: -3.7cqw; bottom: -86.9cqw; }
        .mkv-ball.b4 { right: -44.8cqw; bottom: -24cqw; } .mkv-ball.b5 { right: -62.9cqw; bottom: -27.7cqw; }
        /* With a panel open the balls drop towards the bottom-left (rotateCircle(1)). */
        .mkv-top.panel .b1 { transform: translate(-20.8cqw, 15.5cqw) rotate(45deg); }
        .mkv-top.panel .b2 { transform: translate(-26.7cqw, -3.2cqw); } .mkv-top.panel .b3 { transform: translate(-50.1cqw, -2.1cqw); }
        .mkv-top.panel .b4 { transform: translate(-28.5cqw, 41.6cqw); } .mkv-top.panel .b5 { transform: translate(-28cqw, 57cqw); }
        .mkv-name { position: relative; text-align: center; padding: 14px 16px 0; font-size: 15px; color: var(--v-name);
          white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .mkv-status { position: relative; text-align: center; font-size: 12px; color: var(--v-fg); margin-top: 6px; min-height: 30px; }
        .mkv-pill { display: inline-flex; align-items: center; height: 30px; padding: 0 14px; box-sizing: border-box; border-radius: 20px;
          box-shadow: inset 0 0 0 1px rgba(var(--v-ink),.2); }
        .mkv-main { position: relative; padding: 14px 20px 0 38px; transition: opacity .5s; }
        .mkv-label { font-size: 20px; color: var(--v-fg); }
        .mkv-num { font-size: 72px; font-weight: 500; line-height: 1.05; margin-top: 7px; font-variant-numeric: tabular-nums; color: var(--v-band, #96A2B5); transition: color .7s; }
        .mkv-off-icon { width: 48px; height: 48px; color: var(--v-off); margin: 7px 0 0; }
        .mkv-off-icon svg { width: 100%; height: 100%; }
        .mkv-rows { position: relative; padding: 20px 20px 0 38px; }
        .mkv-r { display: flex; align-items: center; cursor: pointer; transition: opacity .5s; color: var(--v-fg); }
        .mkv-r.mode { height: 40px; } .mkv-r.hours { margin-top: 25px; } .mkv-r.temp { margin-top: 30px; }
        .mkv-r .k { flex: 1; min-width: 0; } .mkv-r .k .t { font-size: 16px; color: var(--v-fg); }
        /* ItemView: the value sits under its title; "h" bottom-aligned, "℃" top-aligned. */
        .mkv-r .v { display: flex; margin-top: 10px; font-size: 30px; line-height: 1.1; font-weight: 500; color: var(--v-val); font-variant-numeric: tabular-nums; }
        .mkv-r .v small { font-size: 14px; font-weight: 400; margin-left: 2px; line-height: 1; }
        .mkv-r.hours .v { align-items: flex-end; } .mkv-r.hours .v small { margin-bottom: 4px; }
        .mkv-r.temp .v { align-items: flex-start; } .mkv-r.temp .v small { margin-top: 4px; }
        .mkv-r .ch { width: 26px; height: 26px; margin-right: -8px; flex: none; color: var(--v-ch); transition: opacity .3s; }
        .mkv-r .ch svg { width: 100%; height: 100%; display: block; stroke-width: 1.2; }
        .mkv-top.panel .mkv-main { opacity: .3; } .mkv-top.panel .mkv-r { opacity: .5; } .mkv-top.panel .mkv-r.sel { opacity: 1; }
        .mkv-top.panel .mkv-r .ch { opacity: 0; }
        .mkv-top.off .mkv-r { pointer-events: none; }

        /* Side panels float over the page with no sheet behind them (MenuView, transparent modal). */
        .mkv-panel { position: absolute; right: 0; top: 50%; transform: translate(105%, -50%); opacity: 0;
          transition: transform .5s ease, opacity .5s ease; z-index: 5; }
        .mkv-panel.open { transform: translate(0, -50%); opacity: 1; }
        .mkv-modes { width: 118px; display: flex; flex-direction: column; align-items: center; gap: 20px; }
        .mkv-mode { display: flex; flex-direction: column; align-items: center; cursor: pointer; font-size: 13px; color: rgb(109,109,109); text-align: center; }
        ha-card.mkv.dark .mkv-mode { color: #b0b0b0; }
        .mkv-mode .c { width: 50px; height: 50px; border-radius: 50%; background: #fff; box-shadow: 0 1px 6px rgba(0,0,0,.14);
          display: flex; align-items: center; justify-content: center; color: #219CF8; }
        .mkv-mode .c svg { width: 30px; height: 30px; }
        .mkv-ruler { position: relative; width: 88px; height: 208px; }
        .mkv-ruler .scroll { height: 100%; overflow-y: scroll; scroll-snap-type: y mandatory; scrollbar-width: none; }
        .mkv-ruler .scroll::-webkit-scrollbar { display: none; }
        .mkv-ruler .pad { height: 96px; }
        .mkv-ruler .tick { height: 16px; scroll-snap-align: center; display: flex; align-items: center; justify-content: flex-end;
          padding-right: 20px; box-sizing: border-box; font-size: 14px; color: rgb(150,150,150); white-space: nowrap; }
        .mkv-ruler .tick i { display: block; flex: none; width: 20px; height: 2px; margin-left: 5px; background: rgb(150,150,150); }
        .mkv-ruler .tick.sel, .mkv-ruler .tick.sel span { color: #ee7575; } .mkv-ruler .tick.sel i { width: 25px; background: #ee7575; }

        /* Shortcut settings, after the plugin's settings page section. */
        .mkv-settings { background: var(--v-sheet); padding: 0 0 8px; }
        .mkv-h { height: 32px; display: flex; align-items: center; font-size: 11px; color: rgba(var(--v-ink),.5); padding: 0 24px; background: var(--v-row);
          border-top: .5px solid var(--v-sep); }
        .mkv-s { position: relative; background: var(--v-row); padding: 15px 24px; display: flex; align-items: center; gap: 12px; cursor: pointer;
          color: var(--v-txt); font-size: 15px; }
        .mkv-s::before { content: ""; position: absolute; left: 24px; right: 0; top: 0; height: .5px; background: var(--v-sep); }
        .mkv-s .tx { flex: 1; } .mkv-s .d { font-size: 11px; line-height: 14px; color: #BABABA; margin-top: 4px; }
        .mkv-radio { width: 12px; height: 12px; box-sizing: border-box; border-radius: 50%; border: 1.5px solid rgb(225,225,225); background: #fff; flex: none; }
        ha-card.mkv.dark .mkv-radio { border-color: #555; background: transparent; }
        .mkv-radio.on, ha-card.mkv.dark .mkv-radio.on { background: #24CCDA; }
        .mkv-sw { width: 44px; height: 24px; box-sizing: border-box; border-radius: 12px; background: var(--v-swoff); position: relative; flex: none;
          border: .5px solid var(--v-swedge); transition: background .2s; }
        .mkv-sw::after { content: ""; position: absolute; top: 2.5px; left: 2.5px; width: 18px; height: 18px; box-sizing: border-box; border-radius: 50%; background: #fff;
          border: .5px solid rgba(0,0,0,.1); transition: transform .2s; }
        .mkv-sw.on { background: #24CCDA; } .mkv-sw.on::after { transform: translateX(19px); }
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
            <div class="mkv-off-icon" hidden>${svg("linkSolid")}</div>
          </div>
          <div class="mkv-rows">
            <div class="mkv-r mode" data-panel="mode"><div class="k"><span class="t" id="mkv-mode"></span></div><div class="ch">${svg("chevronL")}</div></div>
            <div class="mkv-r hours" data-panel="hours"><div class="k"><div class="t">Keep warm time</div><div class="v" id="mkv-hours"></div></div><div class="ch">${svg("chevronL")}</div></div>
            <div class="mkv-r temp" data-panel="temp"><div class="k"><div class="t">Water temperature</div><div class="v" id="mkv-temp"></div></div><div class="ch">${svg("chevronL")}</div></div>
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
    VIOMI_MODES.forEach((m) => {
      const el = document.createElement("div");
      el.className = "mkv-mode"; el.innerHTML = `<div class="c">${svg(m.icon)}</div>${m.name}`;
      el.addEventListener("click", () => { this._call("number", "set_value", "keep_warm_temperature", { value: m.t }); this._close(); });
      modes.appendChild(el);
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

  // PickerView: labels every n ticks; the centred tick (label and bar) turns #ee7575 and its bar grows to 25 px;
  // neighbours fade from .6 to .1 alpha with distance.
  _ruler(name, key, min, max, step, labelEvery, fmt) {
    const root = this.$(`#mkv-p-${name} .mkv-ruler`);
    const values = [];
    for (let v = min; v <= max + 1e-9; v += step) values.push(Math.round(v * 10) / 10);
    root.innerHTML = `<div class="scroll"><div class="pad"></div>${values.map((v, i) =>
      `<div class="tick"><span>${i % labelEvery === 0 ? fmt(v) : ""}</span><i></i></div>`).join("")}<div class="pad"></div></div>`;
    const sc = root.querySelector(".scroll");
    const ticks = [...sc.querySelectorAll(".tick")];
    const paint = (idx) => ticks.forEach((t, i) => {
      const d = Math.abs(i - idx);
      t.classList.toggle("sel", d === 0);
      const c = d === 0 ? "" : `rgba(var(--v-ink),${Math.max(0.1, 0.7 - d * 0.1).toFixed(1)})`;
      t.style.color = c; t.querySelector("i").style.background = c;
    });
    let timer = null;
    sc.addEventListener("scroll", () => {
      this._busy[key] = true;
      const idx = Math.max(0, Math.min(values.length - 1, Math.round(sc.scrollTop / 16)));
      paint(idx);
      clearTimeout(timer);
      timer = setTimeout(() => { this._busy[key] = false; this._call("number", "set_value", key, { value: values[idx] }); }, 500);
    });
    root._set = (v) => { const idx = values.findIndex((x) => x >= v - 1e-9); if (idx >= 0 && !this._busy[key]) { sc.scrollTop = idx * 16; paint(idx); } };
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
    this.$("#mkv-mode").textContent = !connected ? "--" : mode ? mode.name : "Custom";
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
 * Wi-Fi kettles: Smart Kettle 2 Pro (v19-v21, plugin com.viomi.kettleAT) and Kettle 3
 * Pro (ym3pro, its own plugin with the same skeleton). Main screen after the plugins:
 * gradient by water temperature with a wave the cards sit in, then cards: fault, what
 * is running, Heat and Boil ("General mode"; the 3 Pro has one Heat card whose
 * temperature goes on to Boil) and the user's "Extension modes". A card can't open
 * the plugin's mode page, so each mode has Start and Heat/Boil open their settings
 * in place.
 * Colours (LinearGradientView): low #32BAC0->#DEFEFF, medium #FF7D00->#FFC564, high
 * #D2290C->#FFC382, off #647791->#88ACCC; levels <=40, <=80, >80; accent #32BAC0.
 * =================================================================================== */
const WIFI_ACCENT = "#32BAC0";
const WIFI_LEVELS = {
  off: ["#647791", "#88ACCC"], low: ["#32BAC0", "#DEFEFF"], medium: ["#FF7D00", "#FFC564"], high: ["#D2290C", "#FFC382"],
};
// Wave and "water" fill (WaveAnimationStyle), light and dark. At the high level the app shows the
// boiling GIF instead (WaveAnimationGit 11441, the same bubblestyle3.gif as v12, #FFF6B0 at 0.3).
const WIFI_WATER = {
  off: ["255,255,255", "136,172,204"], low: ["255,255,255", "0,231,247"],
  medium: ["255,246,176", "255,246,161"], high: ["255,246,176", "255,246,176"],
};
const WIFI_BUBBLE = { low: "#FFFFFF", medium: "#FFF6B0", high: "#FFDB82" };
const WIFI_STATUS = { idle: "Standby…", heating: "", boiling: "Boiling…", cooling_down: "Cooling down…", keeping_warm: "" };
const WIFI3_STATUS = { idle: "Standby", heating: "Heating", boiling: "Boiling", cooling_down: "Cooling down", keeping_warm: "Keeping warm" };
const WIFI_COOLING_SUB = "Start keeping warm after the water cools down to the keep-warm temperature";
const WIFI_WORKING = { heating: "Heating…", boiling: "Heating…", cooling_down: "Scheduling keep-warm…", keeping_warm: "Keeping warm…" };
const WIFI3_WORKING = { heating: "Heating...", boiling: "Boiling...", cooling_down: "Scheduling keep-warm…", keeping_warm: "Keeping warm..." };
const WIFI_SUB = { Heat: "Heat the purified water to the set temperature", Boil: "Heat the tap water to the boiling state" };
const WIFI3_HEAT_SUB = "Heat to boiling or the set temperature";
const WIFI_STOP_ASK = "Caution: Stopping heating will also cancel the keep warm task. Still stop heating?";
const WIFI3_STOP_ASK = "Stopping heating will also cancel the keep warm task. Confirm to stop heating";
const WIFI_FAULT = { sensor: "E1: Sensor error", heating: "E2: Heating error" };
const WIFI3_FAULT = { sensor: "Sensor error", heating: "Heating error" };
const WIFI3_FAULT_TIP = "Please unplug the device and remove the kettle, fill the kettle with cold water, and let it sit for three minutes. Then reconnect the power and restart the heating process. If the issue persists, contact our after-sales service professionals for assistance";
const WIFI_KEEP_AUTO = "Automatically keep warm after reaching the set temperature";
// Line icons after the plugin's modeicon images (white on a teal circle).
const WIFI_ICON = {
  heat: '<path d="M6 11h12v4.5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4z"/><path d="M4.5 11h15"/><path d="M10 8c-.7-.8.6-1.6 0-2.6M14 8c-.7-.8.6-1.6 0-2.6"/>',
  boil: '<path d="M6 11h12v4.5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4z"/><path d="M4.5 11h15"/><path d="M8.5 8c-.7-.8.6-1.6 0-2.6M12 8c-.7-.8.6-1.6 0-2.6M15.5 8c-.7-.8.6-1.6 0-2.6"/>',
  mode: '<rect x="6" y="4.5" width="12" height="15" rx="2.5"/><path d="M14 4.5v5"/>',
  stopHeat: '<rect x="5" y="5" width="14" height="14" rx="3.5"/><circle cx="9.5" cy="14" r="1.3" fill="currentColor"/><circle cx="13.8" cy="12.3" r="1" fill="currentColor"/><circle cx="12.5" cy="9.3" r=".7" fill="currentColor"/>',
  stopWarm: '<path d="M6 11h12v4.5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4z"/><path d="M4 10.5h16"/><circle cx="12" cy="7.5" r="1.1" fill="currentColor"/><circle cx="8.5" cy="8.8" r=".8" fill="currentColor"/>',
  warn: '<path d="M12 3.2L22 20.5H2z" fill="currentColor" stroke="currentColor" stroke-linejoin="round"/><path d="M12 9.5v5" stroke="#fff" stroke-width="2"/><circle cx="12" cy="17.3" r="1.1" fill="#fff" stroke="none"/>',
  chevron: '<path d="M9.5 6l6 6-6 6"/>',
};
const wsvg = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${WIFI_ICON[n]}</svg>`;
const fillRange = (r) => r.style.setProperty("--p", `${((r.value - r.min) / (r.max - r.min)) * 100}%`);
const hoursText = (h) => `${Number.isInteger(h) ? h : h.toFixed(1)} h`;
const BOIL_STOP = 91;   // the 3 Pro's heating slider: 40..90, then "Boil" (99 °C)
// One long swell per 1.5 card widths (the app's wavelength), as a repeating background:
// moving a wide strip instead blinks in Safari.
const WIFI_WAVE = (cls) => `<div class="mkw-wave ${cls}"></div>`;
const wifiWaveTile = (rgba) => `url("data:image/svg+xml,${encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 47" preserveAspectRatio="none"><path fill="${rgba}" d="M0 22Q75 8 150 22T300 22V47H0z"/></svg>`)}")`;

class MiKettleWifiLayout extends _KettleLayoutBase {
  _build() {
    this._open = null;  // "Heat" or "Boil" while its settings are shown
    this._p3 = /\.ym3pro$/.test(this._config.model || "");
    this.innerHTML = `
      <style>
        ha-card.mkw { overflow: hidden; border-radius: 16px; padding: 0; color: #000;
          --w-card:#fff; --w-fg:#2C2C2C; --w-fg2:#999; --w-off:#CDCDCD; --w-sep:rgba(0,0,0,.05); --w-track:#E5E5E5; --w-btn:#F5F5F5;
          --w-btnfg:#4C4C4C; --w-head:#999; --w-go:#32BAC0; --w-sw:#40BFC5;
          --w-base:#647791; --w-glow:#88ACCC; --w-water:255,255,255; --w-bub:#fff;
          transition: --w-base 2s ease, --w-glow 2s ease;
          background: linear-gradient(180deg, var(--w-base) 0%, var(--w-glow) 100%); }
        ha-card.mkw.dark { --w-card:#1A1A1A; --w-fg:rgba(255,255,255,.9); --w-fg2:rgba(255,255,255,.4); --w-off:rgba(255,255,255,.25);
          --w-sep:rgba(255,255,255,.1); --w-track:rgba(255,255,255,.2); --w-btn:#333; --w-btnfg:#B3B3B3; --w-head:rgba(255,255,255,.7);
          --w-go:#25A9AF; --w-sw:#25A9AF; background:#000; }
        @property --w-base { syntax: "<color>"; inherits: true; initial-value: #647791; }
        @property --w-glow { syntax: "<color>"; inherits: true; initial-value: #88ACCC; }
        .mkw-hero { position: relative; padding: 20px 20px 52px; text-align: center; color: #fff; overflow: hidden; }
        .mkw-hero .mkw-fg { position: relative; z-index: 2; }
        .mkw-title { font-size: 17px; font-weight: 600; }
        .mkw-sub { font-size: 12px; opacity: .8; min-height: 16px; margin-top: 2px; }
        .mkw-cap { font-size: 13px; line-height: 18px; margin-top: 14px; }
        .mkw-temp { line-height: 96px; height: 96px; }
        .mkw-temp .num { position: relative; display: inline-block; font-size: 80px; font-weight: 400; font-variant-numeric: tabular-nums; }
        .mkw-temp .unit { position: absolute; top: 17px; right: -22px; font-size: 18px; line-height: 1; }
        .mkw-temp.lift { height: auto; line-height: 50px; margin: 22px 0 24px; }
        .mkw-temp.lift .num { font-size: 36px; font-weight: 500; }
        .mkw-temp.lift .unit, .mkw-temp.none .unit { display: none; }
        .mkw-temp.none .num { font-size: 40px; letter-spacing: 6px; }
        .mkw-hero.lift .mkw-cap { visibility: hidden; height: 0; margin: 0; }
        .mkw-status { font-size: 13px; line-height: 18px; min-height: 18px; }
        .mkw-bubbles { position: absolute; inset: 0; z-index: 1; pointer-events: none; }
        .mkw-bubbles .b { position: absolute; bottom: -12px; border-radius: 50%; background: var(--w-bub); opacity: 0;
          animation: mkw-rise calc(2s * var(--f)) ease-in var(--d) infinite; }
        .mkw-hero:not(.bubbling) .mkw-bubbles .b { animation: none; }
        @keyframes mkw-rise { 0% { transform: translateY(0) scale(.5); opacity: 0; } 20% { opacity: .7; }
          100% { transform: translateY(-220px) scale(1.1); opacity: 0; } }
        .mkw-wave { position: absolute; left: 0; right: 0; bottom: -1px; height: 47px; z-index: 1; pointer-events: none;
          background: var(--w-wave1) repeat-x 0 0 / 150% 47px; animation: mkw-drift 3s linear infinite; }
        .mkw-wave.w2 { background-image: var(--w-wave2); animation-duration: 5s; animation-direction: reverse; }
        /* high level: the boiling surface, its top where the wave band starts (11441: full width, 440u tall,
           0.3, sliding in with fadeInUpBig); redrawn like the Pro card's */
        .mkw-boil { position: absolute; left: 0; right: 0; bottom: -1px; height: 48px; z-index: 1; pointer-events: none;
          overflow: hidden; display: none; animation: mkp-in-big 1s ease both; }
        .mkw-boil svg { display: block; width: 100%; height: auto; fill: #FFF6B0; opacity: .3; }
        .mkw-boil circle { animation: 1.23s linear infinite; }
        .mkw-hero.high .mkw-wave { display: none; }
        .mkw-hero.high .mkw-boil { display: block; }
        @keyframes mkp-in-big { from { opacity: 0; transform: translateY(2000px); } to { opacity: 1; transform: translateY(0); } }
        ${PRO_BOIL_BUMPS.map(proBumpKeyframes).join("\n        ")}
        /* with a 150% tile, -300% is one tile; layer 1 drifts left, layer 2 right, as in the app */
        @keyframes mkw-drift { from { background-position: -300% 0; } to { background-position: 0% 0; } }
        .mkw-body { padding: 0 12px 12px; display: flex; flex-direction: column; gap: 12px;
          background: linear-gradient(180deg, rgba(var(--w-water), .3) 0%, rgba(var(--w-water), .3) 55%, rgba(224,224,224,.5) 100%); }
        ha-card.mkw.dark .mkw-body { background: rgba(var(--w-water), .08); }
        .mkw-card { background: var(--w-card); border-radius: 12px; overflow: hidden; }
        .mkw-head { display: flex; align-items: center; height: 45px; margin-left: 20px; font-size: 12.5px; font-weight: 600;
          color: var(--w-head); border-bottom: .5px solid var(--w-sep); }
        .mkw-row { position: relative; display: flex; align-items: center; gap: 12px; padding: 18px 14px 20px 20px; }
        .mkw-row + .mkw-row::before, .mkw-row + .mkw-set + .mkw-row::before {
          content: ""; position: absolute; top: 0; left: 24px; right: 0; border-top: .5px solid var(--w-sep); }
        .mkw-head + .mkw-row::before { display: none; }
        .mkw-row.tap { cursor: pointer; -webkit-tap-highlight-color: transparent; }
        .mkw-ic { width: 42px; height: 42px; border-radius: 50%; background: var(--w-go); color: #fff; flex: none;
          display: flex; align-items: center; justify-content: center; }
        .mkw-ic svg { width: 24px; height: 24px; }
        .mkw-txt { flex: 1; min-width: 0; }
        .mkw-txt .t { font-size: 16px; line-height: 22px; font-weight: 500; color: var(--w-fg); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .mkw-txt .s { font-size: 13px; line-height: 18px; color: var(--w-fg2); margin-top: 1px; overflow: hidden;
          display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
        .mkw-row.work .t { white-space: normal; }
        .mkw-row.off { pointer-events: none; }
        .mkw-row.off .mkw-ic, .mkw-row.off .mkw-ch { opacity: .3; }
        .mkw-row.off .t { color: #999; } .mkw-row.off .s { color: var(--w-off); }
        .mkw-fault { display: flex; align-items: center; gap: 10px; min-height: 62px; padding: 10px 20px; box-sizing: border-box;
          border-radius: 10.5px; background: var(--w-card); }
        .mkw-fault svg { width: 22px; height: 22px; color: #FF9B05; flex: none; }
        .mkw-fault .t { font-size: 15.5px; color: var(--w-fg); }
        .mkw-fault .s { font-size: 13px; color: var(--w-fg2); margin-top: 3px; line-height: 18px; }
        .mkw-go { flex: none; height: 32px; min-width: 58px; padding: 0 12px; border-radius: 16px; border: none; font: inherit; font-size: 13px;
          background: var(--w-go); color: #fff; cursor: pointer; transition: opacity .2s, transform .1s; }
        .mkw-go.stop { background: var(--w-btn); color: var(--w-btnfg); }
        .mkw-go:active:not([disabled]) { transform: scale(.96); }
        .mkw-go[disabled] { opacity: .5; cursor: default; }
        .mkw-row.off .mkw-go { opacity: .5; }
        .mkw-go.busy { animation: mkw-pulse 1s ease-in-out infinite; }
        @keyframes mkw-pulse { 50% { opacity: .5; } }
        .mkw-ask { padding: 18px 20px 14px; font-size: 14px; line-height: 1.45; color: var(--w-fg); }
        .mkw-ask .btns { display: flex; justify-content: flex-end; gap: 10px; margin-top: 12px; }
        .mkw-ch { width: 16px; height: 16px; color: var(--w-fg2); flex: none; transition: transform .25s; }
        .mkw-row.open .mkw-ch { transform: rotate(90deg); }
        .mkw-set { display: none; padding: 0 20px 16px; }
        .mkw-set.open { display: block; }
        .mkw-line { display: flex; align-items: center; justify-content: space-between; gap: 12px; font-size: 14px; color: var(--w-fg); margin: 12px 0 8px; }
        .mkw-line .v { color: var(--w-fg2); flex: none; }
        .mkw-line.dim, .mkw-range:disabled { opacity: .4; }
        .mkw-range { -webkit-appearance: none; appearance: none; width: 100%; height: 26px; margin: 0; background: transparent; cursor: pointer;
          --p: 50%; }
        .mkw-range:disabled { cursor: default; }
        .mkw-range::-webkit-slider-runnable-track { height: 4px; border-radius: 2px;
          background: linear-gradient(90deg, var(--w-go) var(--p), var(--w-track) var(--p)); }
        .mkw-range::-moz-range-track { height: 4px; border-radius: 2px; background: var(--w-track); }
        .mkw-range::-moz-range-progress { height: 4px; border-radius: 2px; background: var(--w-go); }
        .mkw-range::-webkit-slider-thumb { -webkit-appearance: none; width: 22px; height: 22px; margin-top: -9px; border-radius: 50%;
          background: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.25); border: none; }
        .mkw-range::-moz-range-thumb { width: 22px; height: 22px; border-radius: 50%; background: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.25); border: none; }
        .mkw-sw { position: relative; width: 44px; height: 26px; border-radius: 13px; background: var(--w-track); cursor: pointer; transition: background .2s; flex: none; }
        .mkw-sw::after { content: ""; position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 50%; background: #fff; transition: left .2s; box-shadow: 0 1px 3px rgba(0,0,0,.2); }
        .mkw-sw.on { background: var(--w-sw); } .mkw-sw.on::after { left: 21px; }
        .mkw-sw.dis { opacity: .4; pointer-events: none; }

        /* Kettle 3 Pro (its plugin's shapes and type) */
        ha-card.mkw.p3 { --w-fg:#000; --w-fg2:rgba(0,0,0,.6); --w-sep:rgba(0,0,0,.07); --w-head:#8C93B0; }
        ha-card.mkw.p3.dark { --w-fg:rgba(255,255,255,.9); --w-fg2:rgba(255,255,255,.5); --w-sep:rgba(255,255,255,.07); --w-head:#787E96; }
        .p3 .mkw-cap { font-size: 12.5px; }
        .p3 .mkw-temp .num { font-size: 83px; } .p3 .mkw-temp .unit { top: 23px; right: -23px; }
        .p3 .mkw-card { border-radius: 17px; }
        .p3 .mkw-head { height: 56px; margin: 0 21px; font-size: 14.6px; font-weight: 400; border-bottom: none; }
        .p3 .mkw-row { min-height: 83px; box-sizing: border-box; padding: 14.6px 21px; gap: 17px; }
        .p3 .mkw-row + .mkw-row::before, .p3 .mkw-row + .mkw-set + .mkw-row::before { left: 21px; right: 21px; border-top: 1px solid var(--w-sep); }
        .p3 .mkw-txt .t { font-size: 17.7px; line-height: 24px; }
        .p3 .mkw-txt .s { font-size: 14.6px; line-height: 19.8px; }
        .p3 .mkw-row.off { opacity: .3; } .p3 .mkw-row.off .mkw-ic, .p3 .mkw-row.off .mkw-ch { opacity: 1; }
        .p3 .mkw-row.off .t { color: var(--w-fg); } .p3 .mkw-row.off .s { color: var(--w-fg2); } .p3 .mkw-row.off .mkw-go { opacity: 1; }
        .p3 .mkw-ic.inv { background: rgba(51,194,194,.1); color: ${WIFI_ACCENT}; }
        .p3.dark .mkw-ic.inv { background: rgba(41,173,173,.1); }
        .p3 .mkw-fault { min-height: 73px; padding: 20.8px; border-radius: 16px; align-items: flex-start; }
        .p3 .mkw-fault svg { color: #FFB43C; }
        .p3 .mkw-fault .t { font-size: 17.7px; line-height: 24px; }
        .p3 .mkw-fault .s { font-size: 14.6px; line-height: 19.8px; -webkit-line-clamp: 5; }
      </style>
      <ha-card class="mkw${this._p3 ? " p3" : ""}">
        <div class="mkw-hero">
          <div class="mkw-bubbles"></div>
          ${WIFI_WAVE("w1")}${WIFI_WAVE("w2")}
          <div class="mkw-boil"><svg viewBox="0 0 360 140">
            <rect x="0" y="${PRO_BOIL_BODY}" width="360" height="${140 - PRO_BOIL_BODY}"/>
            ${PRO_BOIL_BUMPS.map(([cx, r, mid], i) => `<circle cx="${cx}" cy="${mid}" r="${r}" style="animation-name:mkp-bump${i}"/>`).join("")}
          </svg></div>
          <div class="mkw-fg">
            <div class="mkw-title">${this._config.name || (this._p3 ? "Kettle 3 Pro" : "Smart Kettle 2 Pro")}</div>
            <div class="mkw-sub"></div>
            <div class="mkw-cap">Current water temperature</div>
            <div class="mkw-temp"><span class="num"><span class="n">--</span><span class="unit">℃</span></span></div>
            <div class="mkw-status"></div>
          </div>
        </div>
        <div class="mkw-body"></div>
      </ha-card>`;
    const bub = this.$(".mkw-bubbles");
    for (const [d, left, f, delay] of [[10,"14%",1,0],[7,"27%",1.2,.9],[14,"43%",.85,.3],[9,"58%",1.1,1.5],[12,"71%",.95,.6],[8,"84%",1.25,1.2]]) {
      const b = document.createElement("div");
      b.className = "b"; b.style.width = b.style.height = `${d}px`; b.style.left = left;
      b.style.setProperty("--f", f); b.style.setProperty("--d", `${delay}s`);
      bub.appendChild(b);
    }
    this.$(".mkw-body").addEventListener("click", (ev) => this._click(ev));
    this.$(".mkw-body").addEventListener("change", (ev) => this._change(ev));
    this.$(".mkw-body").addEventListener("input", (ev) => this._input(ev));
  }

  _modes() {
    // An unavailable entity has no attributes: keep showing the last known modes
    // (or plain Heat and Boil), greyed out, like the app does while offline.
    const id = this._e("mode");
    const s = id && this._hass.states[id];
    const modes = s && s.attributes && s.attributes.modes;
    if (modes && modes.length) this._lastModes = modes;
    return this._lastModes || [
      { name: "Heat", temperature: 90, keep_warm: false }, { name: "Boil", temperature: 99, keep_warm: false },
    ];
  }
  _running() { const r = this._st("mode"); return r && r !== "Off" && r !== "unavailable" && r !== "unknown" ? r : null; }
  _summary(m) {
    if (this._p3 && m.name === "Heat") return WIFI3_HEAT_SUB;
    if (WIFI_SUB[m.name]) return WIFI_SUB[m.name];
    const t = m.temperature === 99 ? "Boil" : `${m.temperature} ℃`;
    return m.keep_warm ? `${t} | Keep warm for ${hoursText(m.keep_warm_hours)}` : t;
  }
  _level() {
    // Like the app: lifted shows the offline colours.
    if (!this._connected() || this._on("lifted")) return "off";
    const t = this._num("current_temperature");
    if (t === null) return "off";
    return t > 80 ? "high" : t > 40 ? "medium" : "low";
  }

  _row(m, icon, opts = {}) {
    const running = this._running() === m.name || (this._p3 && m.name === "Heat" && this._running() === "Boil");
    const warm = ["cooling_down", "keeping_warm"].includes(this._st("status"));
    const label = running ? (warm ? "Cancel" : "Stop") : "Start";
    const off = opts.off ? " off" : "";
    const stopBlocked = running && opts.stopBlocked;
    return `<div class="mkw-row${opts.tap ? " tap" : ""}${off}${this._open === m.name ? " open" : ""}" data-open="${opts.tap ? m.name : ""}">
        <div class="mkw-ic">${wsvg(icon)}</div>
        <div class="mkw-txt"><div class="t">${m.name}</div><div class="s">${this._summary(m)}</div></div>
        <button class="mkw-go${running ? " stop" : ""}" data-mode="${running ? "Off" : m.name}" ${(opts.blocked && !running) || stopBlocked || opts.off ? "disabled" : ""}>${label}</button>
        ${opts.tap ? `<svg class="mkw-ch" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">${WIFI_ICON.chevron}</svg>` : ""}
      </div>`;
  }

  _slider(label, key, min, max, step, value, unit, opts = {}) {
    const v = value ?? min;
    const shown = opts.show ? opts.show(v) : value === null ? "--" : `${v}${unit}`;
    return `<div class="mkw-line${opts.dim ? " dim" : ""}"><span>${label}</span><span class="v" data-v="${key}">${shown}</span></div>
      <input class="mkw-range" type="range" min="${min}" max="${max}" step="${step}" value="${v}" data-num="${key}" data-unit="${unit}"
        ${opts.boil ? 'data-boil="1"' : ""} ${opts.dim || value === null ? "disabled" : ""}>`;
  }

  _settings(which) {
    const p = which === "Heat" ? "heat" : "boil";
    const kwKey = `${p}_keep_warm`;
    if (!this._e(kwKey)) return "";
    const open = this._open === which ? " open" : "";
    const avail = this._avail(kwKey);
    const kw = this._on(kwKey);
    const heat = this._num("heat_temperature");
    const wt = this._num(`${p}_keep_warm_temperature`), wh = this._num(`${p}_keep_warm_hours`);
    let html = "";
    if (which === "Heat") {
      // The 3 Pro's slider goes on to "Boil" (99 °C) after 90, like its app.
      const pos = heat === null ? null : (heat > 90 ? BOIL_STOP : heat);
      html += this._p3
        ? this._slider("Heating temperature", "heat_temperature", 40, BOIL_STOP, 1, pos, " ℃",
            { boil: true, show: (v) => (pos === null ? "--" : Number(v) >= BOIL_STOP ? "Boil" : `${v} ℃`) })
        : this._slider("Heating temperature", "heat_temperature", 40, 90, 1, heat, " ℃");
    }
    // The keep-warm temperature can't be above the heating temperature.
    const wtMax = which === "Heat" && heat !== null ? Math.max(40, Math.min(90, heat)) : 90;
    html += `<div class="mkw-line"><span>${WIFI_KEEP_AUTO}</span><div class="mkw-sw${kw ? " on" : ""}${avail ? "" : " dis"}" data-sw="${kwKey}"></div></div>`;
    html += this._slider("Keep warm temperature", `${p}_keep_warm_temperature`, 40, wtMax, 1, wt === null ? null : Math.min(wt, wtMax), " ℃", { dim: !kw });
    html += this._slider("Keep warm duration", `${p}_keep_warm_hours`, 1, 24, 0.5, wh, " h", { dim: !kw });
    return `<div class="mkw-set${open}">${html}</div>`;
  }

  _update() {
    if (!this._hass) return;
    if (this._dragging) return;   // don't rebuild under a moving slider
    const p3 = this._p3;
    const card = this.$("ha-card.mkw");
    const dark = this._dark();
    card.classList.toggle("dark", dark);
    const lvl = this._level();
    const [base, glow] = WIFI_LEVELS[lvl];
    card.style.setProperty("--w-base", base);
    card.style.setProperty("--w-glow", glow);
    const water = WIFI_WATER[lvl][dark ? 1 : 0];
    card.style.setProperty("--w-water", water);
    if (this._waterTile !== water) {
      this._waterTile = water;
      card.style.setProperty("--w-wave1", wifiWaveTile(`rgba(${water},.2)`));
      card.style.setProperty("--w-wave2", wifiWaveTile(`rgba(${water},.3)`));
    }
    card.style.setProperty("--w-bub", WIFI_BUBBLE[lvl] || "#fff");

    const status = this._st("status");
    const online = this._connected();
    const lifted = online && this._on("lifted");
    const t = this._num("current_temperature");
    const hero = this.$(".mkw-hero");
    // Bubbles while heating; while boiling only at the hot level (getBubbleStatus).
    hero.classList.toggle("bubbling", lvl !== "off" && (status === "heating" || (status === "boiling" && lvl === "high")));
    if (this._heroLvl !== lvl && lvl === "high" && this._heroLvl !== undefined) {
      const b = this.$(".mkw-boil"); b.style.animation = "none"; void b.offsetWidth; b.style.animation = "";
    }
    this._heroLvl = lvl;
    hero.classList.toggle("high", lvl === "high");
    hero.classList.toggle("lift", lifted);
    const temp = this.$(".mkw-temp");
    temp.classList.toggle("lift", lifted);
    temp.classList.toggle("none", !lifted && (lvl === "off" || t === null));
    this.$(".mkw-temp .n").textContent = lifted ? "Kettle lifted" : lvl === "off" || t === null ? "--" : Math.round(t);
    if (p3) {
      // The 3 Pro shows the state under the name, not under the number.
      this.$(".mkw-sub").textContent = !online ? "Offline" : lifted ? "Kettle lifted" : (WIFI3_STATUS[status] ?? "");
      this.$(".mkw-status").textContent = "";
    } else {
      this.$(".mkw-status").textContent = lifted ? "" : !online ? "Offline" : (WIFI_STATUS[status] ?? "");
    }

    const fault = this._fault();
    const working = online && !lifted && (p3 ? WIFI3_WORKING : WIFI_WORKING)[status];
    const cantHandle = !online || lifted || !!fault;
    const heatingNow = status === "heating" || status === "boiling";
    const blocked = cantHandle || heatingNow;
    // The 3 Pro can't be stopped while boiling (its mode page disables Stop then).
    const stopBlocked = !!fault || (p3 && status === "boiling");
    const modes = this._modes();
    const boil = modes.find((m) => m.name === "Boil"), heat = modes.find((m) => m.name === "Heat");
    const custom = modes.filter((m) => m !== boil && m !== heat);

    let html = "";
    if (online && fault) {
      html += `<div class="mkw-fault">${wsvg("warn")}<div class="mkw-txt"><div class="t">${(p3 ? WIFI3_FAULT : WIFI_FAULT)[fault] || "Fault"}</div>
        ${p3 ? `<div class="s">${WIFI3_FAULT_TIP}</div>` : ""}</div></div>`;
    }
    if (this._asking && !heatingNow) this._asking = false;
    if (this._asking) {
      html += `<div class="mkw-card"><div class="mkw-ask">${p3 ? WIFI3_STOP_ASK : WIFI_STOP_ASK}
        <div class="btns"><button class="mkw-go stop" data-ask="no">Cancel</button><button class="mkw-go" data-mode="Off">OK</button></div></div></div>`;
    } else if (working) {
      const warm = status === "cooling_down" || status === "keeping_warm";
      html += `<div class="mkw-card"><div class="mkw-row work"><div class="mkw-ic${p3 ? " inv" : ""}">${wsvg(warm ? "stopWarm" : "stopHeat")}</div>
        <div class="mkw-txt"><div class="t">${working}</div>${status === "cooling_down" ? `<div class="s">${WIFI_COOLING_SUB}</div>` : ""}</div>
        <button class="mkw-go stop" data-mode="Off" ${stopBlocked ? "disabled" : ""}>${warm ? "Cancel" : "Stop"}</button></div></div>`;
    }
    const rowOpts = { tap: true, blocked, off: cantHandle, stopBlocked };
    if (p3) {
      if (heat) html += `<div class="mkw-card">${this._row(heat, "heat", rowOpts)}${this._settings("Heat")}</div>`;
    } else if (heat || boil) {
      html += `<div class="mkw-card"><div class="mkw-head">General mode</div>
        ${heat ? this._row(heat, "heat", rowOpts) + this._settings("Heat") : ""}
        ${boil ? this._row(boil, "boil", rowOpts) + this._settings("Boil") : ""}</div>`;
    }
    if (custom.length) {
      html += `<div class="mkw-card"><div class="mkw-head">Extension modes</div>
        ${custom.map((m) => this._row(m, "mode", { blocked, off: cantHandle, stopBlocked })).join("")}</div>`;
    }
    const body = this.$(".mkw-body");
    if (body.innerHTML !== html) { body.innerHTML = html; body.querySelectorAll(".mkw-range").forEach(fillRange); }
  }

  _needsAsk(mode) {
    if (mode !== "Off" || this._asking) return false;
    const st = this._st("status");
    const id = this._e("status"), s = id && this._hass.states[id];
    return (st === "heating" || st === "boiling") && !!(s && s.attributes && s.attributes.auto_keep_warm);
  }

  _click(ev) {
    const go = ev.target.closest(".mkw-go");
    if (go) {
      ev.stopPropagation();
      if (go.disabled) return;
      if (go.dataset.ask === "no") { this._asking = false; this._update(); return; }
      if (this._needsAsk(go.dataset.mode)) { this._asking = true; this._update(); return; }
      this._asking = false;
      go.classList.add("busy");
      Promise.resolve(this._hass.callService("select", "select_option", { entity_id: this._e("mode"), option: go.dataset.mode }))
        .catch((err) => this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true,
          detail: { message: (err && err.message) || "The kettle didn't respond" } })))
        .finally(() => go.classList.remove("busy"));
      return;
    }
    const sw = ev.target.closest(".mkw-sw");
    if (sw) { this._toggle(sw.dataset.sw, !sw.classList.contains("on")); return; }
    const row = ev.target.closest(".mkw-row.tap");
    if (row && !row.classList.contains("off")) { this._open = this._open === row.dataset.open ? null : row.dataset.open; this._update(); }
  }

  _input(ev) {
    const r = ev.target.closest(".mkw-range");
    if (!r) return;
    this._dragging = true;
    fillRange(r);
    const v = this.$(`[data-v="${r.dataset.num}"]`);
    if (v) v.textContent = r.dataset.boil && Number(r.value) >= BOIL_STOP ? "Boil" : `${r.value}${r.dataset.unit}`;
  }

  _change(ev) {
    const r = ev.target.closest(".mkw-range");
    if (!r) return;
    this._dragging = false;
    const value = r.dataset.boil && Number(r.value) >= BOIL_STOP ? 99 : parseFloat(r.value);
    this._call("number", "set_value", r.dataset.num, { value });
  }
}
customElements.define("mi-kettle-layout-wifi", MiKettleWifiLayout);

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
  // Wi-Fi kettles
  mode: "select.mode", program: "sensor.program", lifted: "binary_sensor.lifted",
  heat_temperature: "number.heat_temperature", heat_keep_warm: "switch.heat_keep_warm",
  heat_keep_warm_temperature: "number.heat_keep_warm_temperature", heat_keep_warm_hours: "number.heat_keep_warm_hours",
  boil_keep_warm: "switch.boil_keep_warm", boil_keep_warm_temperature: "number.boil_keep_warm_temperature",
  boil_keep_warm_hours: "number.boil_keep_warm_hours",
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
    const regModel = ((device && device.model) || "").match(/(yunmi|xiaomi)\.kettle\.\w+/);
    const model = c.model || attrs.model || (regModel ? regModel[0] : "");
    const num = parseInt((model.match(/\.v(\d+)$/) || [0, 12])[1], 10);
    // Only the Wi-Fi kettles have the Mode select.
    const wifi = !!ids.mode || num >= 19 || model.endsWith(".ym3pro");
    const family = wifi ? "wifi" : attrs.family || (num <= 8 ? "legacy" : num >= 13 ? "spec" : "pro");
    let layout = c.layout;
    if (!layout) layout = wifi ? "wifi" : family === "legacy" ? (num === 6 || num === 7 ? "viomi" : "classic") : "pro";
    const name = c.name || (device && (device.name_by_user || device.name)) ||
      (family === "legacy" ? "Mi Kettle" : wifi ? "Smart Kettle" : "Mi Smart Kettle Pro");
    return { ...ids, layout, family, model, name, prefix: c.prefix, full_height: !!c.full_height };
  }

  set hass(hass) {
    const cfg = this._resolve(hass);
    const key = JSON.stringify(cfg);
    if (key !== this._key) {
      this._key = key;
      const tag = { classic: "mi-kettle-layout-classic", viomi: "mi-kettle-layout-viomi", wifi: "mi-kettle-layout-wifi" }[cfg.layout] || "mi-kettle-layout-pro";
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
