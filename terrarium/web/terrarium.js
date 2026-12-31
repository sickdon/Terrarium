/*! Terrarium — your server, drawn as a living garden. MIT License. */
// Usage: <div data-terrarium data-state-url="/api/garden"></div>  (+ terrarium.css)
// Optional: <ol data-terrarium-diary data-diary-url="/api/diary"></ol>
// No dependencies, no inline scripts or styles: works under a strict Content-Security-Policy.
// The state URL is polled every 60 s; on 401/403 polling stops and a notice asks to reload.
// Optional: data-history-url="/api/history" on the garden: a time slider for the last 24 hours.
// A server started with TERRARIUM_TOKEN is opened as  http://host:8080/#token=<token>  (the hash never
// reaches the server logs); the token is then sent as  Authorization: Bearer.
// More options after the #, joined with &:  kiosk (a wall screen: the garden fills it, pans by itself,
// keeps the screen on, dims at night, dim=off to keep it bright)  cycle=30 (with kiosk, go to the next
// garden of the greenhouse every 30 s)  season=winter|spring|summer|autumn (instead of the real one)
// fps=10 (fewer frames per second, for old tablets).
// Plain ES2017 and no API newer than Safari 12: it runs on old iPads.
(() => {
  "use strict";
  const root = document.querySelector("[data-terrarium]");
  if (!root) return;
  const TOKEN = (/(?:^#|[#&])token=([^&]+)/.exec(location.hash) || [])[1] || "";
  const AUTH = TOKEN ? { Authorization: `Bearer ${decodeURIComponent(TOKEN)}` } : {};
  const OPT = {};
  location.hash.replace(/^#/, "").split("&").forEach((kv) => {
    if (!kv) return;
    const i = kv.indexOf("=");
    try { OPT[decodeURIComponent(i < 0 ? kv : kv.slice(0, i))] = i < 0 ? "" : decodeURIComponent(kv.slice(i + 1)); } catch (e) { /* not ours */ }
  });
  const HASH_KIOSK = "kiosk" in OPT;
  let KIOSK = HASH_KIOSK;                                   // also while in full screen (the ⛶ button)
  // a page that comes with its own title (the online demo, for search engines) keeps it
  const KEEP_TITLE = !!document.querySelector('meta[name="terrarium-keep-title"]');
  // words: English here, translated by i18n.js when the page loads it (#lang=, TERRARIUM_LANG, the browser)
  const I18N = window.TerrariumI18n;
  let LANG = I18N ? I18N.pick() : "en";
  let tr = I18N ? I18N.make(LANG) : (x) => x;
  if (KIOSK) document.documentElement.classList.add("tr-kiosk");

  // ================================================================== constants
  // The garden is at least 480 x 270 pixels and grows wider with the plants: every plant has a slot of
  // its own, so a big server is a longer garden, never a squashed one. It is shown at least 1.6 screen
  // points per pixel; when that is wider than the page, it scrolls sideways (swipe on a phone).
  const H = 270, MIN_W = 480, SLOT = 15, MIN_SCALE = 1.6;
  const KIOSK_MIN_W = 380;                                  // a garden on a 4:3 screen, without panning
  const HORIZON = 152, BASE = 210, BOX_H = 13, PATH_Y = 248;
  const BEDS_X0 = 10;
  let W = MIN_W, BEDS_X1 = 0, SIGN_X = 0, POND = null;
  function setWidth(w) {
    W = w; BEDS_X1 = W - 142; SIGN_X = W - 134;
    POND = { x0: W - 90, x1: W - 8, y0: 192, y1: 240 };
  }
  setWidth(MIN_W);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const FPS_MS = 1000 / clamp(Number(OPT.fps) || 20, 2, 30);
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ================================================================== DOM
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function kids(node, ...children) {            // replaceChildren(), which Safari has only since 14
    while (node.firstChild) node.removeChild(node.firstChild);
    node.append(...children);
  }
  const hud = el("div", "tr-hud");
  const stage = el("figure", "tr-stage");
  const scroller = el("div", "tr-scroller");
  const cv = el("canvas", "tr-canvas");
  cv.width = W; cv.height = H;
  cv.setAttribute("role", "img");
  cv.setAttribute("aria-label", tr("Animated garden drawn from the server metrics. Hover or tap anything to see what it means."));
  const card = el("div", "tr-card");
  card.hidden = true;
  const caption = el("figcaption", "tr-caption", tr("Waking the garden up…"));
  const alertBox = el("p", "tr-alert");
  alertBox.hidden = true;
  alertBox.setAttribute("role", "status");
  // the time slider: the last 24 hours of the garden, from the samples of the server
  const timeBar = el("div", "tr-time");
  timeBar.hidden = true;
  const playBtn = el("button", "tr-time-play", "▶");
  playBtn.type = "button";
  playBtn.setAttribute("aria-label", tr("Play the last 24 hours"));
  const range = el("input", "tr-time-range");
  range.type = "range"; range.min = "0"; range.max = "1"; range.value = "1"; range.step = "1";
  range.setAttribute("aria-label", tr("Time: drag back to see the garden as it was"));
  const timeLabel = el("span", "tr-time-label", tr("Live"));
  const liveBtn = el("button", "tr-time-live", tr("● Live"));
  liveBtn.type = "button"; liveBtn.hidden = true;
  timeBar.append(playBtn, range, timeLabel, liveBtn);
  scroller.append(cv);
  const fsBtn = el("button", "tr-fs");
  fsBtn.type = "button";
  stage.append(scroller, card, caption, fsBtn);
  kids(root, hud, stage, timeBar, alertBox);            // drops any "loading" placeholder
  const ctx = cv.getContext("2d");
  const world = document.createElement("canvas");
  world.width = W; world.height = H;
  const wg = world.getContext("2d");

  // ================================================================== utilities
  function prng(seed) {                          // mulberry32
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const lerp = (a, b, t) => a + (b - a) * t;
  const rgb = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const hex = (c) => "#" + c.map((v) => clamp(Math.round(v), 0, 255).toString(16).padStart(2, "0")).join("");
  const mix = (a, b, t) => { const x = rgb(a), y = rgb(b); return hex(x.map((v, i) => lerp(v, y[i], t))); };
  function px(g, x, y, c, w = 1, h = 1) { g.fillStyle = c; g.fillRect(Math.round(x), Math.round(y), w, h); }
  // Off-screen layers are drawn once and reused. Browsers may throw their pixels away (Chrome on
  // Android does it to a tab in the background): then every layer is drawn again.
  let layersLost = false;
  function canvas(w, h) {
    const c = document.createElement("canvas"); c.width = w; c.height = h;
    c.addEventListener("contextlost", () => { layersLost = true; });
    c.addEventListener("contextrestored", () => { layersLost = true; });
    return c;
  }
  // a tiny probe whose single pixel is always opaque: if it reads transparent, the layers are gone
  const probe = canvas(1, 1), probeG = probe.getContext("2d", { willReadFrequently: true });
  probeG.fillStyle = "#010203"; probeG.fillRect(0, 0, 1, 1);

  // ================================================================== 3x5 pixel font
  const FONT = {
    A: "010101111101101", B: "110101110101110", C: "011100100100011", D: "110101101101110", E: "111100110100111",
    F: "111100110100100", G: "011100101101011", H: "101101111101101", I: "111010010010111", J: "001001001101010",
    K: "101101110101101", L: "100100100100111", M: "101111111101101", N: "110101101101101", O: "010101101101010",
    P: "110101110100100", Q: "010101101110011", R: "110101110101101", S: "011100010001110", T: "111010010010010",
    U: "101101101101111", V: "101101101101010", W: "101101111111101", X: "101101010101101", Y: "101101010010010",
    Z: "111001010100111", 0: "111101101101111", 1: "010110010010111", 2: "110001010100111", 3: "110001010001110",
    4: "101101111001001", 5: "111100110001110", 6: "011100111101111", 7: "111001010010010", 8: "111101111101111",
    9: "111101111001110", "-": "000000111000000", ".": "000000000000010", "+": "000010111010000",
    "%": "101001010100101", "!": "010010010000010", ":": "000010000010000", "_": "000000000000111",
    "/": "001001010100100", " ": "000000000000000",
  };
  const textWidth = (s) => s.length * 4 - 1;
  function text(g, s, x, y, c) {
    for (const ch of s.toUpperCase()) {
      const gl = FONT[ch] || FONT["?"] || FONT[" "];
      for (let i = 0; i < 15; i++) if (gl[i] === "1") px(g, x + (i % 3), y + ((i / 3) | 0), c);
      x += 4;
    }
  }

  // ================================================================== formatting
  const fmtPct = (v) => v == null ? "—" : (v < 10 ? v.toFixed(1) : Math.round(v)) + "%";
  function fmtBytes(n) {
    if (n == null) return "—";
    const u = ["B", "KB", "MB", "GB", "TB"];
    let i = 0;
    while (Math.abs(n) >= 1000 && i < u.length - 1) { n /= 1000; i++; }
    return i ? `${n.toFixed(n < 10 ? 1 : 0)} ${u[i]}` : `${Math.round(n)} B`;
  }
  const fmtRate = (n) => n == null ? "—" : fmtBytes(n) + "/s";
  function fmtDays(d) {
    if (d == null) return "unknown";
    if (d < 1) { const h = Math.max(1, Math.round(d * 24)); return h === 1 ? "1 hour" : `${h} hours`; }
    return `${d.toFixed(d < 10 ? 1 : 0)} days`;
  }
  // Clocks show the machine's local time (its time zone comes with the garden). A machine in UTC has no
  // place of its own: then the browser's time zone is used, for the clocks and for the sky.
  let TZ;
  const inTz = (o) => (TZ ? Object.assign({ timeZone: TZ }, o) : o);
  const fmtTime = (date) => date ? date.toLocaleTimeString([], inTz({ hour: "2-digit", minute: "2-digit" })) : "—";
  const dayKey = (d) => d.toLocaleDateString("en-CA", inTz({ year: "numeric", month: "2-digit", day: "2-digit" }));
  function fmtWhen(sec) {                       // "14:05", "yesterday 14:05", "Tue 14:05"
    const d = new Date(sec * 1000);
    const days = Math.round((Date.parse(dayKey(new Date())) - Date.parse(dayKey(d))) / 86400000);
    return (days === 0 ? "" : days === 1 ? "yesterday " : d.toLocaleDateString([], inTz({ weekday: "short" })) + " ") + fmtTime(d);
  }

  // ================================================================== sun and moon
  const RAD = Math.PI / 180;
  let LAT = 45, LON = -new Date().getTimezoneOffset() / 4;     // rough guess until the server says
  function validTz(z) {
    try { if (z) { new Date().toLocaleTimeString([], { timeZone: z }); return z; } } catch (e) { /* unknown here */ }
    return undefined;
  }
  // a machine in UTC: the place of the browser's time zone, asked to the server once (it has the tz table)
  let placeAsked = false;
  async function findPlace() {
    if (placeAsked) return;
    placeAsked = true;
    let tz = "";
    try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { return; }
    if (!tz) return;
    try {
      const url = (root.dataset.placeUrl || "/api/place") + "?tz=" + encodeURIComponent(tz);
      const r = await fetch(url, { credentials: "same-origin", headers: { Accept: "application/json", ...AUTH } });
      const p = r.ok ? await r.json() : null;
      if (p && typeof p.lat === "number") { LAT = p.lat; LON = p.lon; redrawLayers(); if (G) { renderHud(); renderCaption(); } }
    } catch (e) { /* the rough guess stays */ }
  }
  function astro(ms) {
    const d = ms / 86400000 - 10957.5;
    const g = (357.529 + 0.98560028 * d) * RAD;
    const q = 280.459 + 0.98564736 * d;
    const L = (q + 1.915 * Math.sin(g) + 0.020 * Math.sin(2 * g)) * RAD;
    const e = (23.439 - 0.00000036 * d) * RAD;
    const ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L)) / RAD;
    const dec = Math.asin(Math.sin(e) * Math.sin(L));
    const gmst = (18.697374558 + 24.06570982441908 * d) % 24;
    const norm = (a) => ((a % 360) + 540) % 360 - 180;
    const ha = norm(gmst * 15 + LON - ra);
    const elev = (h) => Math.asin(Math.sin(LAT * RAD) * Math.sin(dec) + Math.cos(LAT * RAD) * Math.cos(dec) * Math.cos(h * RAD)) / RAD;
    const age = (((ms - 947182440000) / 86400000) % 29.530588853 + 29.530588853) % 29.530588853;
    const phase = age / 29.530588853;
    const mha = norm(ha - phase * 360);
    return { sun: { ha, el: elev(ha) }, moon: { ha: mha, el: elev(mha), phase } };
  }
  // the name of the weather follows the real sun: "sunny" only while the sun is up
  // in winter the storm (load well above the cores) is a snowstorm; the rain stays rain
  const blizzard = (ms) => !!G && G.weather === "stormy" && season(ms == null ? nowMs() : ms) === "winter";
  function skyLook(wx, el, ms) {
    const phase = el > 6 ? "day" : (el > -6 ? "twilight" : "night");
    const cap = (t) => t[0].toUpperCase() + t.slice(1);
    if (wx === "stormy" && season(ms == null ? nowMs() : ms) === "winter") return { name: "snowstorm", label: "Snowstorm", icon: "🌨" };
    if (wx === "sunny") {
      const name = phase === "day" ? "sunny" : (phase === "twilight" ? "clear sky" : "clear night");
      return { name, label: cap(name), icon: { day: "☀", twilight: "🌇", night: "🌙" }[phase] };
    }
    if (wx === "breezy" && phase !== "day") return { name: "breezy", label: "Breezy", icon: phase === "night" ? "🌙" : "🌇" };
    const icon = { breezy: "🌤", cloudy: "☁", rainy: "🌧", stormy: "⛈" }[wx] || "?";
    return { name: wx, label: wx === "unknown" ? "No data" : cap(wx), icon };
  }
  const skyPos = (ha, el) => ({ x: W / 2 + ha / 100 * 220, y: HORIZON - 6 - el / 70 * 150 });
  function sunTimes() {                          // the sunrise and the sunset nearest to now, wherever the garden is
    const start = Date.now() - 12 * 3600000;
    let rise = null, set = null, prev = astro(start).sun.el;
    for (let m = 5; m <= 1440; m += 5) {
      const e = astro(start + m * 60000).sun.el;
      if (prev < -0.833 && e >= -0.833) rise = new Date(start + m * 60000);
      if (prev >= -0.833 && e < -0.833) set = new Date(start + m * 60000);
      prev = e;
    }
    return { rise, set };
  }
  // The real season for your location, from the date (meteorological: winter is Dec-Feb in the north).
  // It is scenery, like the sky: it says nothing about the server. Near the equator there is none.
  const SEASONS = ["winter", "spring", "summer", "autumn"];
  function season(ms) {
    if (SEASONS.includes(OPT.season)) return OPT.season;
    if (Math.abs(LAT) < 23.5) return "summer";
    const month = Number(new Date(ms).toLocaleDateString("en-US", inTz({ month: "numeric" }))) - 1;   // the machine's date
    const i = Math.floor(((month + 1) % 12) / 3);                            // Dec-Feb 0, Mar-May 1...
    return SEASONS[LAT >= 0 ? i : (i + 2) % 4];
  }
  function moonName(p) {
    const n = ["New moon", "Waxing crescent", "First quarter", "Waxing gibbous", "Full moon", "Waning gibbous", "Last quarter", "Waning crescent"];
    return n[Math.round(p * 8) % 8];
  }

  // ================================================================== state
  let G = null;                 // the garden shown: the live one, or the one of the time slider
  let LIVE = null;              // the last garden JSON from the server
  let TL = null;                // the time-lapse: {names, sites, frames, idx (null = live), weather_text}
  const nowMs = () => (TL && TL.idx != null ? TL.frames[TL.idx].t * 1000 : Date.now());
  let plants = [];              // laid-out plants
  let bedBoxes = [];            // laid-out beds
  let hits = [];                // hover regions, rebuilt every frame
  let pointer = null;           // {x, y} in canvas pixels
  let pinned = false;           // tapped on touch screens
  let hovered = null;
  let stopped = false;
  let lightning = 0;
  const lightFrom = { dark: 0, dusk: 0, overcast: 0 };

  // palettes: [light, mid, dark]
  const PETALS = [["#ff8a95", "#e84a5f", "#a8283d"], ["#ffc46b", "#ff9f1c", "#c46d00"], ["#fff07a", "#ffd23f", "#c9a218"],
    ["#e0b3ff", "#c77dff", "#8a4fc4"], ["#a3e7ff", "#4cc9f0", "#1f8fb8"], ["#ffb3d1", "#ff70a6", "#c43f78"],
    ["#ffffff", "#ecebe4", "#b9b6a8"], ["#ff9e7a", "#ff6b35", "#c2421a"]];
  const SICK = "#a59f8a";
  const AUTUMN = ["#f3d36b", "#c9822a", "#7a4316"];      // a butterfly whose certificate expires soon

  // ================================================================== layout
  function layout() {
    plants = []; bedBoxes = [];
    const beds = (G && G.beds) || [];
    const total = beds.reduce((n, b) => n + b.plants.length, 0);
    const gap = 10;
    const need = total ? BEDS_X0 + total * SLOT + gap * (beds.length - 1) + 142 : MIN_W;   // + the sign and the pond
    let w = Math.max(MIN_W, Math.ceil(need));
    if (KIOSK) {                                  // the screen's shape: a wider meadow, or a narrower one on a 4:3 tablet
      const k = kioskSize();
      w = Math.max(Math.ceil(need), KIOSK_MIN_W, Math.floor(k.w * H / k.h));
    }
    if (w !== W) resize(w);
    if (!total) return;
    const span = BEDS_X1 - BEDS_X0 - gap * (beds.length - 1);
    const step = clamp(span / total, SLOT, 26);
    let x = BEDS_X0 + Math.max(0, (span - step * total) / 2);
    for (const b of beds) {
      const x0 = x;
      for (const p of b.plants) {
        const r = prng(p.seed);
        plants.push({ p, live: p, bed: b, x: Math.round(x + step / 2 + (r() - .5) * step * .25), r: p.seed });
        x += step;
      }
      bedBoxes.push({ b, x0: Math.round(x0) - 2, x1: Math.round(x) + 2 });
      x += gap;
    }
  }

  // ================================================================== cached layers
  let skyCache = null, skyKey = "";
  function skyLayer(a) {
    const el = a.sun.el;
    const day = clamp((el + 4) / 16, 0, 1);
    const dusk = clamp(1 - Math.abs(el - 1) / 10, 0, 1);
    const wx = G ? G.weather : "unknown";
    const over = { cloudy: .3, rainy: .6, stormy: .8 }[wx] || 0;
    const key = [Math.round(day * 20), Math.round(dusk * 20), wx].join();
    if (skyCache && key === skyKey) return skyCache;
    skyKey = key;
    const c = skyCache || canvas(W, HORIZON + 12);
    skyCache = c;
    const g = c.getContext("2d");
    const top = mix(mix("#070b1f", "#3f8fd8", day), "#4a5260", over * day * .9);
    let bottom = mix(mix("#18214a", "#bfe6f7", day), "#8d95a0", over * day * .8);
    if (dusk > 0) bottom = mix(bottom, "#ff9a62", dusk * .75);
    const mid = dusk > 0 ? mix(mix(top, bottom, .55), "#c86b8a", dusk * .45) : mix(top, bottom, .55);
    const img = g.createImageData(c.width, c.height);
    const bayer = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
    const bands = 14;
    for (let y = 0; y < c.height; y++) {
      const t = y / (c.height - 1);
      for (let x = 0; x < c.width; x++) {
        const f = t * bands, b0 = Math.floor(f), frac = f - b0;
        const th = (bayer[(y & 3) * 4 + (x & 3)] + .5) / 16;
        const tt = clamp((b0 + (frac > th ? 1 : 0)) / bands, 0, 1);
        const col = tt < .55 ? rgb(mix(top, mid, tt / .55)) : rgb(mix(mid, bottom, (tt - .55) / .45));
        const i = (y * c.width + x) * 4;
        img.data[i] = col[0]; img.data[i + 1] = col[1]; img.data[i + 2] = col[2]; img.data[i + 3] = 255;
      }
    }
    g.putImageData(img, 0, 0);
    return c;
  }

  let sceneCache = null, sceneSeason = "";
  function sceneLayer() {
    const ssn = season(nowMs());
    if (sceneCache && ssn === sceneSeason) return sceneCache;
    sceneSeason = ssn;
    const winter = ssn === "winter", autumn = ssn === "autumn", spring = ssn === "spring";
    const c = canvas(W, H), g = c.getContext("2d");
    const r = prng(5), rs = prng(11);
    const SNOW = "#eef4f8", SNOW2 = "#d3e0ea";
    // far mountains
    for (let x = 0; x < W; x++) {
      const y = HORIZON - 30 - 10 * Math.sin(x * .013 + 1) - 6 * Math.sin(x * .037 + 2) - 3 * Math.sin(x * .09);
      px(g, x, y, "#9db8c9", 1, H);
      if (y < HORIZON - 46) px(g, x, y, "#e8f1f5", 1, 1);                  // a little snow on the peaks
      if (winter) px(g, x, y, SNOW, 1, Math.max(1, Math.round(HORIZON - 34 - y)));   // in winter, down the slopes
    }
    for (let x = 0; x < W; x++) px(g, x, HORIZON - 22 - 4 * Math.sin(x * .02 + 4), "#8fb0bd", 1, H);
    // rolling hills with trees
    const hill = (x) => HORIZON - 10 - 6 * Math.sin(x * .021 + 1.3) - 3 * Math.sin(x * .055 + .4);
    for (let x = 0; x < W; x++) {
      const y = hill(x);
      px(g, x, y, winter ? "#8fae86" : (autumn ? "#8ea55e" : "#76a866"), 1, H);
      px(g, x, y, winter ? SNOW : (autumn ? "#a7b56a" : "#8cbc74"), 1, winter ? 2 : 1);
    }
    const crown = winter ? ["#6f8f6a", "#4f6f4c"] : (autumn ? ["#d98a2b", "#a4521f"] : ["#5d9448", "#3f6f33"]);
    for (let i = 0; i < 26; i++) {
      const tx = r() * W, ty = hill(tx) + 1, s = 2 + (r() * 3 | 0);
      const leaves = autumn && i % 3 === 1 ? ["#e0b13a", "#b07a1f"] : crown;
      px(g, tx, ty - s - 1, "#4d7d3e", 1, s + 1);
      for (let dy = -s; dy <= s; dy++)
        for (let dx = -s; dx <= s; dx++)
          if (dx * dx + dy * dy <= s * s) {
            let col = dx + dy < 0 ? leaves[0] : leaves[1];
            if (winter && dy <= -s + 1) col = SNOW;                              // snow on the crowns
            if (spring && ((dx * 5 + dy * 3 + i) % 7 === 0)) col = i % 2 ? "#ffd6e6" : "#ffffff";   // blossom
            px(g, tx + dx, ty - s * 2 + dy, col);
          }
    }
    for (let x = 0; x < W; x++) px(g, x, HORIZON - 2 - 2 * Math.sin(x * .04), winter ? "#7fa274" : "#62a04f", 1, H);
    // lawn
    const lawn = winter ? ["#8cb07e", "#557a4c"] : (autumn ? ["#86ad55", "#4f7f34"] : ["#6db554", "#3f8434"]);
    for (let y = HORIZON; y < H; y++) {
      const t = (y - HORIZON) / (H - HORIZON);
      px(g, 0, y, mix(lawn[0], lawn[1], t), W, 1);
    }
    for (let i = 0; i < 1600 * W / MIN_W; i++) {
      const x = r() * W, y = HORIZON + r() * (H - HORIZON);
      px(g, x, y, r() > .5 ? (winter ? "#a9c6a0" : "#7cc35f") : (winter ? "#4f7346" : "#3c7a30"));
    }
    if (winter) for (let i = 0; i < 700 * W / MIN_W; i++) {                  // patches of snow on the lawn
      const x = rs() * W, y = HORIZON + 2 + rs() * (H - HORIZON - 4), w = 2 + (rs() * 6 | 0);
      px(g, x, y, rs() > .35 ? SNOW : SNOW2, w, 1);
    }
    if (autumn) for (let i = 0; i < 260 * W / MIN_W; i++) {                  // fallen leaves
      px(g, rs() * W, HORIZON + 4 + rs() * (H - HORIZON - 6), ["#d9822b", "#b5521f", "#e0b13a", "#8a4a1c"][rs() * 4 | 0]);
    }
    // a dark hedge behind the beds: the flowers stand out against it
    for (let x = 0; x < BEDS_X1 + 48; x++) {
      const top = BASE - 26 - Math.round(2 * Math.sin(x * .21) + 1.5 * Math.sin(x * .57 + 1));
      for (let y = top; y < BASE; y++) {
        const n = (Math.sin(x * 1.31 + y * .73) + Math.sin(x * .37 - y * 1.9)) * .5;
        let c = y === top ? "#3f7a34" : (n > .55 ? "#2f6428" : (n < -.6 ? "#1d4219" : "#26521f"));
        if (winter && y <= top + 1 + ((x * 7) % 3 === 0 ? 1 : 0)) c = y === top ? SNOW : SNOW2;          // snow on the hedge
        if (autumn && n > .7) c = (x + y) % 3 ? "#8a4a1c" : "#b5651d";
        px(g, x, y, c);
      }
    }
    for (let i = 0; i < 90 * W / MIN_W; i++) px(g, r() * (BEDS_X1 + 48), BASE - 24 + r() * 22, r() > .5 ? "#3c7a32" : "#183815");
    if (spring) for (let i = 0; i < 70 * W / MIN_W; i++) px(g, rs() * (BEDS_X1 + 48), BASE - 25 + rs() * 20, rs() > .5 ? "#ffd6e6" : "#fff7fb");   // blossom
    // gravel path
    for (let x = 0; x < W; x++) {
      const y0 = PATH_Y + Math.round(Math.sin(x * .03) * 1.5);
      px(g, x, y0, "#b99f74", 1, 12); px(g, x, y0, winter ? SNOW : "#d8c49a", 1, 1);
    }
    for (let i = 0; i < 260; i++) px(g, r() * W, PATH_Y + 2 + r() * 9, r() > .5 ? "#e8d8b0" : "#9a8158");
    // pond basin with stones
    const { x0, x1, y0, y1 } = POND, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, rx = (x1 - x0) / 2, ry = (y1 - y0) / 2;
    for (let y = y0 - 2; y <= y1 + 2; y++)
      for (let x = x0 - 3; x <= x1 + 3; x++) {
        const e = ((x - cx) / (rx + 3)) ** 2 + ((y - cy) / (ry + 2)) ** 2;
        if (e > 1) continue;
        if (e > .78) {
          const s = (Math.sin(x * 1.7) + Math.cos(y * 2.3)) > .4;
          px(g, x, y, s ? "#c8c3b4" : (y < cy ? "#a8a394" : "#7f7a6c"));
        } else px(g, x, y, mix("#5a4632", "#3d2f22", (y - y0) / (y1 - y0)));
      }
    sceneCache = c;
    return c;
  }

  let bedCache = null, bedKey = "";
  function bedLayer() {
    const key = bedBoxes.map((b) => b.b.project + b.x0 + "-" + b.x1).join("|");
    if (bedCache && key === bedKey) return bedCache;
    bedKey = key;
    const c = canvas(W, H), g = c.getContext("2d");
    for (const bb of bedBoxes) {
      const { x0, x1 } = bb, w = x1 - x0;
      px(g, x0, BASE - 2, "#4a301b", w, 3);                                 // soil
      for (let x = x0 + 1; x < x1 - 1; x += 2) px(g, x, BASE - 2 - (x % 3 === 0 ? 1 : 0), "#5e3d22");
      px(g, x0 - 1, BASE, "#7a4f2b", w + 2, BOX_H);                         // planter box
      px(g, x0 - 1, BASE, "#a8743f", w + 2, 1);
      px(g, x0 - 1, BASE + 5, "#5e3a1e", w + 2, 1);
      px(g, x0 - 1, BASE + BOX_H - 1, "#4a2d16", w + 2, 1);
      px(g, x0 - 1, BASE, "#5e3a1e", 1, BOX_H); px(g, x1, BASE, "#5e3a1e", 1, BOX_H);
      for (let x = x0 + 3; x < x1 - 2; x += 9) px(g, x, BASE + 2, "#8d5c32", 3, 1);
      // name plaque
      let name = bb.b.project.toUpperCase();
      const room = Math.max(3, Math.floor((w - 6) / 4));
      if (name.length > room) name = name.slice(0, Math.max(1, room - 1)) + ".";
      const tw = textWidth(name), pxl = Math.round(x0 + (w - tw) / 2) - 2;
      px(g, pxl, BASE + 3, "#3b2412", tw + 4, 9);
      px(g, pxl + 1, BASE + 4, "#e9d6a8", tw + 2, 7);
      text(g, name, pxl + 2, BASE + 5, "#3b2412");
      bb.plaque = { x0: pxl, y0: BASE + 3, x1: pxl + tw + 4, y1: BASE + 12 };
    }
    bedCache = c;
    return c;
  }

  const cloudSprites = new Map();
  function cloudSprite(i, tone) {
    const key = i + ":" + tone;
    if (cloudSprites.has(key)) return cloudSprites.get(key);
    const r = prng(900 + i);
    const w = 44 + (r() * 46 | 0), h = 26;
    const c = canvas(w, h), g = c.getContext("2d");
    const blobs = [];
    for (let k = 0; k < 7; k++) blobs.push([6 + r() * (w - 12), 14 + r() * 4, 5 + r() * 8]);
    const [hi, mid, lo] = tone;
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        let inside = false, top = false;
        for (const [bx, by, br] of blobs) {
          const d = (x - bx) ** 2 + (y - by) ** 2;
          if (d <= br * br) { inside = true; if (d <= (br - 2) ** 2 && y < by - br * .3) top = true; }
        }
        if (!inside || y > 21) continue;
        px(g, x, y, y > 18 ? lo : (top ? hi : mid));
      }
    cloudSprites.set(key, c);
    return c;
  }

  // ================================================================== sky
  function drawStars(t, dark) {
    if (dark < .05) return;
    const r = prng(7);
    for (let i = 0; i < 110; i++) {
      const x = r() * W, y = r() * (HORIZON - 30), f = r();
      ctx.globalAlpha = dark * (.5 + .5 * Math.sin(t * (1 + f * 2) + f * 40)) * (f > .8 ? 1 : .65);
      px(ctx, x, y, f > .92 ? "#ffe9a8" : "#ffffff", f > .97 ? 2 : 1, 1);
    }
    ctx.globalAlpha = 1;
    // a rare shooting star
    const cycle = t % 23;
    if (dark > .7 && cycle < 1.2 && !reduced) {
      const sr = prng(Math.floor(t / 23)), sx = 60 + sr() * 300, sy = 10 + sr() * 50, k = cycle / 1.2;
      for (let j = 0; j < 10; j++) {
        ctx.globalAlpha = (1 - j / 10) * (1 - k);
        px(ctx, sx + k * 60 - j * 2, sy + k * 20 - j * .7, "#ffffff");
      }
      ctx.globalAlpha = 1;
    }
  }

  function disc(g, cx, cy, r, color) {
    for (let dy = -r; dy <= r; dy++)
      for (let dx = -r; dx <= r; dx++)
        if (dx * dx + dy * dy <= r * r + r * .8) px(g, cx + dx, cy + dy, color(dx, dy, r));
  }

  function drawSunMoon(a) {
    const out = {};
    const over = G ? ({ cloudy: .25, rainy: .6, stormy: .8 }[G.weather] || 0) : 0;
    ctx.globalAlpha = 1 - over * .85;
    if (a.sun.el > -4) {
      const s = skyPos(a.sun.ha, a.sun.el), low = a.sun.el < 8;
      for (const [rr, al] of [[22, .08], [15, .12], [10, .18]]) {
        ctx.fillStyle = low ? `rgba(255,170,90,${al})` : `rgba(255,240,170,${al})`;
        ctx.beginPath(); ctx.arc(Math.round(s.x), Math.round(s.y), rr, 0, Math.PI * 2); ctx.fill();
      }
      disc(ctx, Math.round(s.x), Math.round(s.y), 7, (dx, dy) => low ? (dx + dy < -3 ? "#ffd39a" : "#ffa04a") : (dx + dy < -3 ? "#ffffff" : "#fff3b0"));
      out.sun = { x0: s.x - 9, y0: s.y - 9, x1: s.x + 9, y1: s.y + 9 };
    }
    if (a.moon.el > -3 && a.sun.el < 6) {
      const m = skyPos(a.moon.ha, a.moon.el), f = a.moon.phase;
      ctx.fillStyle = "rgba(220,230,255,.07)";
      ctx.beginPath(); ctx.arc(Math.round(m.x), Math.round(m.y), 14, 0, Math.PI * 2); ctx.fill();
      disc(ctx, Math.round(m.x), Math.round(m.y), 6, (dx, dy, r) => {
        const xn = dx / Math.sqrt(Math.max(.01, r * r - dy * dy + r * .8));
        const lit = f < .5 ? xn > Math.cos(2 * Math.PI * f) : xn < -Math.cos(2 * Math.PI * f);
        if (!lit) return "#1d2443";
        return ((dx * 7 + dy * 3) % 9 === 0 || (dx === 2 && dy === -1)) ? "#cfcab8" : "#f3f0e2";
      });
      out.moon = { x0: m.x - 8, y0: m.y - 8, x1: m.x + 8, y1: m.y + 8 };
    }
    ctx.globalAlpha = 1;
    return out;
  }

  function drawClouds(t, wind, dark) {
    const wx = G ? G.weather : "unknown";
    const n = { sunny: 1, breezy: 3, cloudy: 6, rainy: 8, stormy: 10 }[wx] || 0;
    const grey = { rainy: .5, stormy: .75 }[wx] || (wx === "cloudy" ? .15 : 0);
    const night = Math.round(clamp(dark, 0, 1) * 4) / 4;
    const tone = [mix(mix("#ffffff", "#7d8494", grey), "#2a3150", night * .8),
      mix(mix("#eef1f5", "#646b7a", grey), "#222842", night * .8),
      mix(mix("#c9d0db", "#474d5c", grey), "#1a1f36", night * .8)];
    const r = prng(11);
    for (let i = 0; i < n; i++) {
      const sp = cloudSprite(i, tone);
      const speed = 2 + r() * 2 + wind * 10, y = 6 + r() * 70;
      const x = ((r() * (W + 120) + t * speed) % (W + 120)) - 100;
      ctx.drawImage(sp, Math.round(x), Math.round(y));
    }
  }

  // ================================================================== plants
  // Every plant of a species looks the same: one colour, one set of leaves, and all of them about as
  // tall as the sunflower, so every flower stands out at a glance. Only the
  // status changes it (open flower, bud, half open, sick, wilted, dormant). The species comes from the
  // container's name, so a container keeps its flower across visits. Its age is in the hover card.
  const FLORA = {
    tulip: { h: 38, stem: 2, pal: ["#ff8f8f", "#e63946", "#b3172e", "#7a0d1f"],
      leaves: [[0, -1, 11], [0, 1, 10], [1, -1, 7], [11, 1, 8], [20, -1, 6]] },
    rose: { h: 38, stem: 2, pal: ["#ffc2d6", "#f2649a", "#c22e6b", "#86164a"], thorns: true,
      leaves: [[2, -1, 4], [10, 1, 5], [17, -1, 5], [24, 1, 5], [30, -1, 4]] },
    daisy: { h: 37, stem: 2, pal: ["#ffffff", "#f3f1e7", "#cfcab8", "#a8a290"],
      leaves: [[0, -1, 6], [0, 1, 6], [1, -1, 4], [1, 1, 4], [12, 1, 4], [22, -1, 3]] },
    sunflower: { h: 40, stem: 2, pal: ["#fff27a", "#ffd23f", "#e0a116", "#a86e08"],
      leaves: [[6, -1, 8], [13, 1, 8], [21, -1, 7], [28, 1, 6]] },
    lavender: { h: 37, stem: 1, pal: ["#d7b8ff", "#a77be8", "#7b4fc4", "#55308f"],
      leaves: [[0, -1, 4], [0, 1, 4], [1, -1, 3], [1, 1, 3], [4, -1, 3], [5, 1, 3], [10, -1, 3]] },
    bush: { h: 22, pal: ["#bcdcff", "#7eb3f2", "#4f86d1", "#335fa3"] },         // a hydrangea grown as a little tree
    cactus: { h: 34, pal: ["#ffb3e6", "#f05bc4", "#b8308f", "#7d1a60"] },
  };
  const SPECIES = ["daisy", "tulip", "sunflower", "rose", "lavender", "bush", "cactus"];   // by seed: never reorder

  // open flowers, buds and half-open buds: a b c d = light to dark petals, g h = sepal greens
  const SPRITES = {
    tulip: {
      open: ["..a...a..", ".ab.a.bc.", ".abbabbc.", "aabbabbcc", "abbbabbcc", "abbbabbcd", "abbbbbccd", ".bbbbbcd.", "..bbccd..", "...ccd..."],
      half: [".a...a.", ".ab.bc.", "aabbbcc", "abbabcc", "abbabcd", "abbbbcd", ".bbbcd.", "..bcd..", "...d..."],
      bud: ["..a..", ".aab.", ".abc.", "aabcc", "abbcd", "abbcd", ".bcd.", "..d.."],
    },
    rose: {
      open: ["..abbba..", ".abccccb.", "abcaabccb", "bcabbacdb", "bcbcdbacb", "bcbddbcdb", ".bccbccb.", "..bcccb..", ".h.ddd.h.", "..hg.gh.."],
      half: ["..ab...", ".abbcb.", "abcacbc", "abccbcd", ".bcccd.", "hgbcdgh", ".h.g.h."],
      bud: [".ab..", "abbc.", "abccd", ".bcd.", ".hgh.", "h.g.h"],
    },
  };
  function sprite(g, rows, x, y, map) {
    rows.forEach((row, j) => { for (let i = 0; i < row.length; i++) if (map[row[i]]) px(g, x + i, y + j, map[row[i]]); });
  }
  // a dark one-pixel outline around a flower head makes it readable on grass and hedge alike
  const OUTLINE = "rgba(28,16,12,.82)";
  function outlined(g, cells) {
    const taken = new Set(cells.map(([x, y]) => `${x},${y}`));
    for (const [x, y] of cells)
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const k = `${x + dx},${y + dy}`;
        if (!taken.has(k)) { taken.add(k); px(g, x + dx, y + dy, OUTLINE); }
      }
    for (const [x, y, c] of cells) px(g, x, y, c);
  }
  function spriteCells(rows, x, y, map) {
    const out = [];
    rows.forEach((row, j) => { for (let i = 0; i < row.length; i++) if (map[row[i]]) out.push([x + i, y + j, map[row[i]]]); });
    return out;
  }

  // colours of one species for one status
  function tint(pal, st) {
    if (st === "sick") return pal.map((c) => mix(c, SICK, .6));
    if (st === "wilted") return ["#b08a5a", "#8f6a3e", "#6e4c28", "#4f3418"];
    if (st === "dormant") return pal.map((c) => mix(c, "#c9d3b8", .7));
    return pal;
  }
  const GREENS = { a: ["#82d95c", "#3f9a3a"], sick: ["#bdb055", "#8f8633"], wilted: ["#a07a48", "#7a5530"], dormant: ["#a9bd92", "#7f9868"] };

  function leaf(g, x, y, side, len, light, dark) {
    for (let j = 0; j < len; j++) {
      const yy = y - Math.floor(j * .6);
      const thick = Math.max(1, Math.round(Math.sin(Math.PI * (j + .5) / len) * (len > 5 ? 2.6 : 1.8)));
      for (let k = 0; k < thick; k++) px(g, x + side * (1 + j), yy - k, k === thick - 1 ? light : dark);
      if (j > 1 && j < len - 1) px(g, x + side * (1 + j), yy + 1 - (j % 2), mix(dark, "#1f3f1f", .35));
    }
  }

  // radial head (daisy, sunflower): r = radius, n = petals
  function radial(g, x, cy, r, n, pet, centre, seeds) {
    const cells = [], put = (X, Y, c) => cells.push([X, Y, c]);
    for (let dy = -r - 1; dy <= r + 1; dy++)
      for (let dx = -r - 1; dx <= r + 1; dx++) {
        const d = Math.sqrt(dx * dx + dy * dy);
        if (d > r + .5) continue;
        const inner = r * (seeds ? .5 : .36);
        if (d <= inner) {
          const dot = seeds && ((dx * 3 + dy * 5) & 3) === 0;
          put(x + dx, cy + dy, dot ? "#2e1a0a" : (dx + dy < 0 ? centre[0] : centre[1]));
          continue;
        }
        if (Math.cos(Math.atan2(dy, dx) * n) < -.3 && d > inner + 1) continue;   // gaps between petals
        put(x + dx, cy + dy, dx + dy < -1 ? pet[0] : (dx + dy > 2 ? pet[2] : pet[1]));
      }
    outlined(g, cells);
  }

  // the head of a flowering species on top of its stem; returns its top y
  function head(g, kind, x, y, st, pal, t, phase) {
    const map = { a: pal[0], b: pal[1], c: pal[2], d: pal[3], g: "#56a84a", h: "#2f7a32" };
    const open = st === "blooming" || st === "sick", half = st === "starting";
    if (SPRITES[kind]) {
      const rows = SPRITES[kind][open ? "open" : (half ? "half" : "bud")];
      outlined(g, spriteCells(rows, x - (rows[0].length >> 1), y - rows.length + 1, map));
      if (!open) px(g, x - 1, y + 1, "#2f7a32", 3, 1);                          // the sepals under a bud
      return y - rows.length;
    }
    if (kind === "daisy" || kind === "sunflower") {
      const big = kind === "sunflower";
      if (open) {
        const r = big ? 7 : 5, cy = y - r;
        radial(g, x, cy, r, big ? 16 : 10, pal, big ? ["#7a4a22", "#4a2a12"] : ["#ffe066", "#d49a1e"], big);
        if (st === "blooming" && !reduced && Math.sin(t * 1.3 + phase) > .97) px(g, x + r + 1, cy - r - 1, "#ffffff");
        return cy - r - 2;
      }
      const r = big ? (half ? 5 : 4) : (half ? 4 : 3), cy = y - r;           // a green calyx, petals peeking out
      const tip = st === "dormant" ? pal[2] : pal[1], n = half ? 10 : 6, cells = [];
      for (let k = 0; k < n; k++) {                                              // petal tips around it
        const an = (k / n) * Math.PI * 2 - Math.PI / 2, rr = r + (half ? 1.6 : .8);
        const X = x + Math.round(Math.cos(an) * rr), Y = cy + Math.round(Math.sin(an) * rr * (half ? 1 : .8));
        cells.push([X, Y, tip]); if (half) cells.push([X + 1, Y, tip]);
      }
      for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) {
        const d = dx * dx + dy * dy;
        if (d > r * r + 1) continue;
        const stripe = ((dx + 9) % 3 === 0) && d < r * r - 1;                    // sepal lines
        cells.push([x + dx, cy + dy, stripe ? "#2f7a32" : (dx + dy < 0 ? "#7fcf5a" : "#3f8f3a")]);
      }
      if (big) for (const [X, Y] of [[0, 0], [1, 0], [0, 1], [1, 1]]) cells.push([x - 1 + X, cy - 1 + Y, half ? "#e0a116" : "#2f7a32"]);
      outlined(g, cells);                                                        // a sunflower shows its disc
      return cy - r - 3;
    }
    return y;
  }

  function drawPlant(g, P, t, wind) {
    if (P.p.absent) { P.box = null; return; }                  // the time slider: it was not there then
    const p = P.p, st = p.status;
    const kind = SPECIES[p.seed % SPECIES.length], F = FLORA[kind];
    const pal = tint(F.pal, st);
    const wilted = st === "wilted", sick = st === "sick", dormant = st === "dormant";
    const leafC = GREENS[wilted ? "wilted" : (sick ? "sick" : (dormant ? "dormant" : "a"))];
    const stemC = wilted ? ["#8a6a40", "#6b4a2a"] : (dormant ? ["#8fa678", "#6f8a5c"] : (sick ? ["#8f9a48", "#6f7a34"] : ["#4f9a3f", "#2d6a2f"]));
    const phase = P.x * .09;                                    // the wind travels across the garden
    const sway = reduced ? 0 : Math.sin(t * (1.1 + wind * 2.4) - phase) * (.6 + wind * 2.4);
    const x0 = P.x;

    if (kind === "bush") {                                      // a hydrangea on a short trunk: the same for all
      const rx = 9, ry = 7, cx = Math.round(x0 + sway * .5), cy = BASE - F.h - ry + 1;
      const bark = wilted ? ["#7a5a36", "#5a3e22"] : ["#8a6a48", "#5e4630"];
      for (let i = 0; i <= F.h - 2; i++) {                     // the trunk leans with the head
        const tx = Math.round(x0 + sway * .5 * (i / F.h));
        px(g, tx, BASE - 2 - i, bark[1]); px(g, tx + 1, BASE - 2 - i, bark[0]);
      }
      for (let dy = -ry; dy <= ry; dy++)
        for (let dx = -rx; dx <= rx; dx++) {
          if ((dx / rx) ** 2 + (dy / ry) ** 2 > 1) continue;
          if (wilted && ((dx * 7 + dy * 3) & 3) === 0) continue;
          const shade = dx + dy * 1.3 < -rx * .4 ? 0 : (dx + dy > rx * .5 ? 2 : 1);
          const dither = ((dx + dy) & 1) && shade === 1 && ((dx * 3 + dy) % 5 === 0);
          px(g, cx + dx, cy + dy, dither ? leafC[0] : [leafC[0], leafC[1], mix(leafC[1], "#1f3f1f", .4)][shade]);
        }
      for (const [fx, fy] of [[-5, -2], [1, -4], [5, 0], [-1, 2], [-6, 3]]) {   // mophead flower clusters
        const bx = cx + fx, by = cy + fy;
        if (st === "blooming" || sick) {
          for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
            if (dx * dx + dy * dy > 5) continue;
            const c = dx + dy < -1 ? pal[0] : (dx + dy > 1 ? pal[2] : (((dx + dy) & 1) ? pal[1] : pal[0]));
            px(g, bx + dx, by + dy, c);
          }
          px(g, bx + 1, by + 1, pal[3]);
        } else if (st === "green" || st === "starting") {
          const c = st === "starting" ? mix(pal[1], "#a8d66a", .5) : "#b8e07a";
          px(g, bx - 1, by, c, 3, 1); px(g, bx, by - 1, c, 1, 3);
        } else if (wilted) px(g, bx, by, "#6e4c28", 2, 1);
      }
      return hit(P, cx - rx - 1, cy - ry - 1, cx + rx + 1, BASE, cy - ry - 1, kind);
    }

    // the stem, bent when wilted or sick
    const h = F.h, pts = [];
    for (let i = 0; i <= h; i++) {
      const k = i / h;
      let dx = sway * k * k, dy = 0;
      if (wilted && k > .4) { const q = (k - .4) * h; dx += q * .85; dy = q ** 1.35 * .3; }
      if (sick && k > .65) dx += (k - .65) * h * .35;
      pts.push([x0 + dx, BASE - 2 - i + dy]);
    }
    const top = pts[pts.length - 1];

    if (kind === "cactus") {
      const body = wilted ? ["#a99a62", "#8d7a4c", "#6b5a34"] : (sick ? ["#a6b07a", "#8a955c", "#6a7442"] : (dormant ? ["#9cc4a6", "#7aa585", "#5a8366"] : ["#6fc28a", "#3c9a5f", "#24703f"]));
      for (const [sx, sy] of pts) { px(g, sx - 2, sy, body[2]); px(g, sx - 1, sy, body[1]); px(g, sx, sy, body[0]); px(g, sx + 1, sy, body[1]); px(g, sx + 2, sy, body[2]); }
      px(g, top[0] - 1, top[1] - 1, body[1], 3, 1);
      const a = pts[14], b = pts[20];
      px(g, a[0] - 6, a[1], body[1], 4, 2); px(g, a[0] - 6, a[1] - 8, body[0], 2, 8); px(g, a[0] - 7, a[1] - 8, body[2], 1, 9);
      px(g, b[0] + 3, b[1], body[1], 4, 2); px(g, b[0] + 5, b[1] - 7, body[0], 2, 7); px(g, b[0] + 7, b[1] - 7, body[2], 1, 8);
      for (let i = 2; i < h; i += 3) { px(g, pts[i][0] - 3, pts[i][1], "#e8f0d0"); px(g, pts[i][0] + 3, pts[i][1] - 1, "#e8f0d0"); }
      let headTop = top[1] - 2;
      if (st === "blooming" || sick) {
        px(g, top[0] - 2, top[1] - 3, pal[1], 5, 2); px(g, top[0] - 1, top[1] - 5, pal[0], 3, 2);
        px(g, top[0] - 3, top[1] - 4, pal[2]); px(g, top[0] + 3, top[1] - 4, pal[2]); px(g, top[0], top[1] - 3, "#ffe066");
        headTop = top[1] - 6;
      } else if (st === "green" || st === "starting") {
        px(g, top[0] - (st === "starting" ? 1 : 0), top[1] - 3, pal[1], st === "starting" ? 3 : 1, 2); headTop = top[1] - 4;
      }
      return hit(P, top[0] - 8, headTop - 1, top[0] + 8, BASE, headTop, kind);
    }

    // stem and leaves (fixed for the species)
    for (const [sx, sy] of pts) { px(g, sx, sy, stemC[1]); if (F.stem > 1) px(g, sx + 1, sy, stemC[0]); }
    for (const [at, side, len] of F.leaves) {
      const [sx, sy] = pts[Math.min(at, h)];
      leaf(g, sx + (side > 0 && F.stem > 1 ? 1 : 0), at === 0 ? BASE - 3 : sy, side, len, leafC[0], leafC[1]);
    }
    if (F.thorns) for (let i = 5; i < h - 4; i += 5) px(g, pts[i][0] + (i % 2 ? 1 : -1), pts[i][1], mix(stemC[1], "#5a2a1a", .5));

    if (kind === "lavender") {                                  // a clump of three spikes, green until they flower
      const lav = st === "blooming" || sick ? [pal[0], pal[1], pal[2]] : (wilted ? ["#8a6a48", "#6b4a2a", "#553820"]
        : (st === "starting" ? [mix(pal[1], "#8fbf6a", .45), mix(pal[2], "#6a9a4a", .5), "#6a9a4a"] : ["#a7cf86", "#8fbf6a", "#6a9a4a"]));
      const spikes = [[0, 1], [-1, .78], [1, .7]];
      let topY = top[1];
      for (const [side, f] of spikes) {
        const hh = Math.round(h * f), sp = [];
        for (let i = 0; i <= hh; i++) { const k = i / hh; sp.push([pts[Math.min(i, h)][0] + side * Math.round(k * k * 4), BASE - 2 - i + (pts[Math.min(i, h)][1] - (BASE - 2 - Math.min(i, h)))]); }
        if (side) for (const [sx, sy] of sp.slice(0, Math.round(hh * .6))) px(g, sx, sy, stemC[1]);
        for (let i = Math.round(hh * .5); i <= hh; i += 2) {
          const [sx, sy] = sp[i], w = i > hh - 3 ? 0 : 1;
          px(g, sx - w - 1, sy, lav[2]); px(g, sx - w, sy, lav[1], 1 + w, 1); px(g, sx + 1, sy, lav[0], 1 + w, 1); px(g, sx, sy - 1, lav[1], 2, 1);
        }
        topY = Math.min(topY, sp[hh][1]);
      }
      return hit(P, Math.min(x0, top[0]) - 8, topY - 3, Math.max(x0, top[0]) + 8, BASE, topY - 3, kind);
    }

    let headTop;
    if (wilted) {                                               // the head hangs, petals lie on the soil
      px(g, top[0] - 1, top[1], pal[1], 3, 3); px(g, top[0], top[1] + 3, pal[2], 1, 2); px(g, top[0] - 1, top[1] + 1, pal[3]);
      px(g, x0 + 5, BASE - 3, pal[1]); px(g, x0 + 7, BASE - 2, pal[0]); px(g, x0 - 4, BASE - 3, pal[1]);
      headTop = Math.min(...pts.map((q) => q[1])) - 1;
    } else {
      headTop = head(g, kind, Math.round(top[0]), Math.round(top[1]), st, pal, t, phase);
    }
    const xs = pts.map((q) => q[0]);
    return hit(P, Math.min(...xs) - 6, headTop, Math.max(...xs) + 6, BASE, headTop, kind);
  }

  function hit(P, x0, y0, x1, y1, headTop, kind) {
    P.box = { x0, y0, x1, y1 };
    P.headTop = headTop;
    P.kind = kind;
    hits.push({ kind: "plant", ref: P, x0, y0, x1, y1, z: 3 });
  }

  function drawMarker(g, P, t) {
    if (!P.box) return;
    const st = P.p.status, x = Math.round((P.box.x0 + P.box.x1) / 2), bob = reduced ? 0 : Math.round(Math.sin(t * 3 + P.x) * 1);
    const y = Math.round(P.headTop) - 8 + bob;
    if (st === "sick") {                                        // yellow warning triangle
      const rows = ["...k...", "..kyk..", "..kyk..", ".kykyk.", ".kyyyk.", "kykkkyk", "kkkkkkk"];
      rows.forEach((row, j) => { for (let i = 0; i < 7; i++) if (row[i] !== ".") px(g, x - 3 + i, y + j - 2, row[i] === "k" ? "#3a2a00" : "#ffcf33"); });
      px(g, x, y, "#3a2a00", 1, 2); px(g, x, y + 3, "#3a2a00");
    } else if (st === "wilted") {                               // red circle with a cross
      disc(g, x, y + 1, 3, () => "#d93a2f");
      for (let k = -1; k <= 1; k++) { px(g, x + k, y + 1 + k, "#ffffff"); px(g, x + k, y + 1 - k, "#ffffff"); }
    } else if (st === "dormant") {                              // floating z
      const k = reduced ? 0 : (t * .6 + P.x * .01) % 1;
      g.globalAlpha = 1 - k * .7;
      text(g, "Z", x + 1 + Math.round(k * 3), y + 2 - Math.round(k * 6), "#cfe6ff");
      g.globalAlpha = 1;
    } else if (st === "starting") {
      for (let i = 0; i < 3; i++) if (Math.floor(t * 3) % 4 > i || reduced) px(g, x - 3 + i * 3, y + 3, "#9ad0ff", 2, 2);
    }
  }

  // a bee visits every plant created less than a day ago: a deploy, or a container recreated
  const isNew = (p) => p.age_days != null && p.age_days < 1 && p.status !== "wilted" && p.status !== "dormant";
  function drawBees(g, t, dark) {
    if (dark > .6) return;                                      // bees sleep at night
    const young = plants.filter((P) => P.box && isNew(P.p)).sort((a, b) => a.p.age_days - b.p.age_days).slice(0, 8);
    young.forEach((P, i) => {
      const cx = (P.box.x0 + P.box.x1) / 2, cy = P.headTop - 3, tt = reduced ? i * 2 : t;
      const x = Math.round(cx + Math.cos(tt * 2.2 + P.x) * 7), y = Math.round(cy + Math.sin(tt * 4.1 + i) * 3);
      const wing = reduced || Math.sin(tt * 40 + i) > 0;
      px(g, x - 1, y - 1, "#2b2116", 6, 4);                                  // outline, so it shows on any flower
      px(g, x, y, "#ffcf33", 4, 2); px(g, x + 1, y, "#2b2116", 1, 2); px(g, x + 3, y, "#2b2116", 1, 2);   // striped body
      px(g, x + 4, y, "#2b2116", 1, 2);                                      // the head
      px(g, x + 1, y - (wing ? 3 : 2), "#f4fbff", 2, 2);                     // wings
    });
  }

  function drawHighlight(g, box) {
    const { x0, y0, x1, y1 } = box, c = "#ffffff", L = 3;
    for (const [x, y, dx, dy] of [[x0, y0, 1, 1], [x1, y0, -1, 1], [x0, y1, 1, -1], [x1, y1, -1, -1]]) {
      px(g, x, y, c, 1, 1);
      for (let i = 1; i < L; i++) { px(g, x + dx * i, y, c); px(g, x, y + dy * i, c); }
    }
  }

  // ================================================================== pond, sign, weeds, snails
  function drawPond(g, t, wind, sky) {
    const disk = G && G.host ? G.host.disk : null;
    const { x0, x1, y0, y1 } = POND, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, rx = (x1 - x0) / 2 - 1, ry = (y1 - y0) / 2 - 1;
    hits.push({ kind: "pond", x0: x0 - 3, y0: y0 - 3, x1: x1 + 3, y1: y1 + 3, z: 2 });
    if (disk == null) return;
    const level = y1 - 3 - (y1 - y0 - 6) * clamp(disk / 100, 0, 1);
    const surface = Math.ceil(level);
    const rain = G.weather === "rainy" || G.weather === "stormy";
    for (let y = surface; y <= y1; y++)
      for (let x = x0; x <= x1; x++) {
        if (((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 > 1) continue;
        const depth = (y - surface) / (y1 - surface + 1);
        let c = depth < .12 ? mix(sky, "#5fb0de", .5) : mix("#3f8fc4", "#1f5a85", depth);
        const tick = reduced ? 0 : Math.floor(t * (1 + wind * 2));
        if (((x + tick) % 17 < 3) && ((y * 7 + Math.floor(x / 17) * 5 + tick) % 11 === 0)) c = "#bfe4f5";
        px(g, x, y, c);
      }
    // edges of the surface
    for (let x = x0; x <= x1; x++) if (((x - cx) / rx) ** 2 + ((surface - cy) / ry) ** 2 <= 1) px(g, x, surface, "#d6eef8");
    // rain rings
    if (rain && !reduced) {
      const rr = prng(Math.floor(t * 4));
      for (let i = 0; i < 4; i++) {
        const rxx = x0 + 10 + rr() * (x1 - x0 - 20), ryy = surface + 3 + rr() * Math.max(1, y1 - surface - 8), k = (t * 4) % 1;
        const s = 1 + Math.round(k * 3);
        g.globalAlpha = 1 - k;
        px(g, rxx - s, ryy, "#d6eef8", s * 2 + 1, 1);
        g.globalAlpha = 1;
      }
    }
    // lily pads, a flower and the frog ride the surface
    const ly = Math.max(surface, y0 + 5);
    if (ly < y1 - 3) {
      px(g, cx - 18, ly, "#3f9a48", 8, 2); px(g, cx - 17, ly - 1, "#5cb85c", 5, 1); px(g, cx - 14, ly, "#2a6f9e");
      px(g, cx + 4, ly + 2, "#3f9a48", 7, 2); px(g, cx + 5, ly + 1, "#5cb85c", 5, 1);
      px(g, cx - 15, ly - 2, "#ffb3d1", 3, 1); px(g, cx - 14, ly - 3, "#ff70a6");
      const fx = cx + 5, fy = ly - 3, blink = Math.floor(t * 1.3) % 9 === 0;
      px(g, fx, fy, "#4caf50", 5, 3); px(g, fx + 1, fy + 1, "#8bd17c", 3, 1);
      px(g, fx, fy - 1, blink ? "#4caf50" : "#111111"); px(g, fx + 4, fy - 1, blink ? "#4caf50" : "#111111");
      px(g, fx - 1, fy - 1, "#4caf50"); px(g, fx + 5, fy - 1, "#4caf50");
    }
    // cattails on the left bank
    for (let i = 0; i < 3; i++) {
      const bx = x0 + 2 + i * 3, sw = reduced ? 0 : Math.sin(t * 1.4 + i) * (.5 + wind);
      for (let k = 0; k < 16 + i * 3; k++) px(g, bx + sw * k / 16, y0 + 10 - k, "#5c8a3a");
      px(g, bx - 1 + sw, y0 - 6 - i * 3, "#6b4a2c", 2, 4);
    }
    if (disk >= 80) {                                          // overflowing
      for (let i = 0; i < 6; i++) {
        const k = reduced ? 0 : ((t * .8 + i / 6) % 1);
        px(g, x0 - 2 - k * 12, y1 - 6 + i + k * 4, "#5fb0de", 2, 1);
        px(g, x1 + 1 + k * 4, y0 + 8 + i * 4, "#5fb0de", 1, 2);
      }
      px(g, x0 - 22, y1 + 2, "#5fb0de", 14, 2); px(g, x0 - 20, y1 + 1, "#a8d8f0", 8, 1);
    }
    return level;
  }

  function drawSign(g) {
    const u = G && G.updates;
    if (!u || !u.reboot_required) return;
    const x = SIGN_X, y = BASE - 40;
    px(g, x + 4, y + 18, "#5e3a1e", 2, 26); px(g, x + 28, y + 18, "#5e3a1e", 2, 26);
    px(g, x - 1, y - 1, "#4a2d16", 36, 21);
    px(g, x, y, "#d9b47c", 34, 19);
    for (let i = 0; i < 4; i++) px(g, x + 1, y + 4 + i * 4, "#c9a26a", 32, 1);
    px(g, x + 1, y + 1, "#4a2d16"); px(g, x + 32, y + 1, "#4a2d16");
    const it = LANG === "it", word = it ? "RIAVVIO" : "REBOOT";
    text(g, word, x + Math.round((34 - textWidth(word)) / 2), y + 3, "#8a1f12");
    let days = u.reboot_days == null ? (it ? "SERVE" : "NEEDED") : (u.reboot_days_capped ? (it ? "30+ GG" : "30+ DAYS")
      : (it ? `${u.reboot_days} ${u.reboot_days === 1 ? "GIORNO" : "GIORNI"}` : `${u.reboot_days} DAY${u.reboot_days === 1 ? "" : "S"}`));
    if (textWidth(days) > 33) days = `${u.reboot_days} GG`;                         // the sign is 34 pixels wide
    text(g, days, x + Math.round((34 - textWidth(days)) / 2), y + 11, "#3b2412");
    hits.push({ kind: "sign", x0: x - 1, y0: y - 1, x1: x + 35, y1: y + 44, z: 4 });
  }

  // Network level for the windsock and the wind lines: one more stripe for every ten times the traffic.
  // 100 B/s or less = 0 (limp), 1 KB/s = 1, 10 KB/s = 2, 100 KB/s = 3, 1 MB/s = 4, 10 MB/s or more = 5.
  const netLevel = (bps) => clamp((Math.log10((bps || 0) + 1) - 2) / 5, 0, 1);

  function drawWindsock(g, t) {
    const host = G && G.host;
    if (!host || host.net_bps == null) return;
    const lv = netLevel(host.net_bps), x = W - 95, top = BASE - 66;
    px(g, x, top, "#a3a9b1", 2, BASE + 2 - top); px(g, x + 1, top, "#6b7078", 1, BASE + 2 - top);   // the pole
    px(g, x - 1, top - 2, "#d6dae0", 4, 2);
    const flutter = reduced ? 0 : Math.sin(t * (3 + lv * 6)) * (2 + lv * 4) * Math.PI / 180;
    const a = (1 - lv) * 80 * Math.PI / 180 + flutter;                        // 80° = hanging, 0° = straight out
    const len = 16 + lv * 12, dx = Math.cos(a), dy = Math.sin(a), nx = -dy, ny = dx;
    const ox = x + 2, oy = top + 2, seen = new Map();
    for (let d = 0; d <= len; d += .4) {
      const k = d / len, hw = (4.5 - 2.5 * k) * (.6 + .4 * lv);
      const red = Math.min(4, Math.floor(k * 5)) % 2 === 0;                  // five stripes: red, white, red, white, red
      for (let w = -hw; w <= hw; w += .4) {
        const X = Math.round(ox + dx * d + nx * w), Y = Math.round(oy + dy * d + ny * w), shade = w > hw * .3;
        seen.set(`${X},${Y}`, [X, Y, red ? (shade ? "#b8301c" : "#ef4f33") : (shade ? "#c9c3b6" : "#f4efe4")]);
      }
    }
    outlined(g, [...seen.values()]);
    px(g, ox - 1, oy - 4, "#4a4f56", 2, 9);                                   // the ring at the mouth
    hits.push({ kind: "windsock", x0: x - 4, y0: top - 6, x1: x + 6 + Math.round(len * Math.max(dx, .35)), y1: top + 34, z: 4 });
  }

  function drawWindLines(g, t, dark) {
    const host = G && G.host;
    if (!host || host.net_bps == null) return;
    const lv = netLevel(host.net_bps), n = Math.round(lv * 12);
    if (!n) return;
    const speed = 60 + lv * 220, len = Math.round(8 + lv * 14);
    const c = dark > .5 ? "rgba(200,215,255,.55)" : "rgba(255,255,255,.85)";
    for (let i = 0; i < n; i++) {
      const r = prng(700 + i), y = Math.round(40 + r() * 190), off = r() * (W + 80);
      const x = Math.round(reduced ? off : ((t * speed * (.8 + r() * .4) + off) % (W + 80)) - 40);
      px(g, x, y, c, len, 1);                                                // a streak, left to right
      px(g, x + len, y - 1, c, 2, 1); px(g, x + len + 2, y - 2, c, 1, 1);     // and its little curl
      if (i % 3 === 0) px(g, x + 6, y + 3, c, Math.round(len * .6), 1);
    }
  }

  function drawWeeds(g, t, wind) {
    const u = G && G.updates;
    if (!u) return;
    const r = prng(29), all = [];
    for (let i = 0; i < u.weeds; i++) all.push(false);
    for (let i = 0; i < u.thistles; i++) all.push(true);
    all.forEach((thistle, i) => {
      const x = 6 + r() * (BEDS_X1 + 32), y = BASE + BOX_H + 4 + r() * (PATH_Y - BASE - BOX_H - 6), h = 4 + (r() * 5 | 0);
      const sw = reduced ? 0 : Math.sin(t * 2 + i) * (.4 + wind);
      // jagged rosette
      for (let k = -3; k <= 3; k++) px(g, x + k, y - (Math.abs(k) % 2), thistle ? "#4f6f3a" : "#2f6a24");
      px(g, x - 2, y - 2, thistle ? "#5f7f48" : "#3f8a2c"); px(g, x + 2, y - 2, thistle ? "#5f7f48" : "#3f8a2c");
      for (let k = 0; k < h; k++) px(g, x + sw * k / h, y - 1 - k, thistle ? "#5f7f48" : "#3f7a2a");
      const hx = x + sw, hy = y - h - 2;
      if (thistle) {
        px(g, hx - 1, hy, "#9b59b6", 3, 2); px(g, hx, hy - 1, "#c38be0"); px(g, hx - 1, hy + 2, "#5f7f48", 3, 1);
        px(g, hx - 2, hy + 1, "#c9d1a8"); px(g, hx + 2, hy + 1, "#c9d1a8");
      } else if (i % 3 === 0) {
        px(g, hx - 1, hy - 1, "#f4f4f0", 3, 3); px(g, hx, hy, "#d8d8d0");
      } else {
        px(g, hx - 1, hy, "#ffd23f", 3, 2); px(g, hx, hy - 1, "#ffe680");
      }
      hits.push({ kind: "weed", thistle, x0: x - 4, y0: hy - 2, x1: x + 4, y1: y + 1, z: 4 });
    });
  }

  function drawSnails(g, t) {
    const s = (G && G.snails) || [];
    s.slice(0, 8).forEach((name, i) => {
      const speed = 1.2 + (i % 3) * .4;
      const x = Math.round(((t * speed + i * 67) % (W + 30)) - 15), y = PATH_Y + 8 - (i % 2) * 3;
      for (let k = 1; k < 10; k++) { g.globalAlpha = .25 * (1 - k / 10); px(g, x - k * 2, y + 1, "#e8f4ff", 2, 1); }
      g.globalAlpha = 1;
      px(g, x, y, "#d8c08a", 9, 2); px(g, x + 8, y - 2, "#d8c08a", 1, 2); px(g, x + 6, y - 3, "#d8c08a", 1, 3);
      px(g, x + 8, y - 3, "#3b2a18"); px(g, x + 6, y - 4, "#3b2a18");
      px(g, x + 1, y - 5, "#a0522d", 5, 5); px(g, x + 2, y - 6, "#a0522d", 3, 1);
      px(g, x + 2, y - 4, "#e0a060", 3, 3); px(g, x + 3, y - 3, "#a0522d");
      hits.push({ kind: "snail", name, x0: x - 1, y0: y - 7, x1: x + 10, y1: y + 2, z: 6 });
    });
  }

  // ================================================================== butterflies and fireflies
  function drawFlyers(t, dark) {
    const s = G && G.sites;
    if (!s) return;
    const up = s.list.filter((x) => x.up), down = s.list.filter((x) => !x.up);
    up.forEach((site, i) => {
      const r = prng(400 + i), fx = .11 + r() * .12, fy = .19 + r() * .15, ph = r() * 6;
      const tt = reduced ? ph * 10 : t;
      const x = W * .42 + Math.sin(tt * fx + ph) * W * .35 + Math.sin(tt * fx * 2.7) * 18;
      const y = 140 + Math.sin(tt * fy + ph * 2) * 34 + Math.sin(tt * 1.7 + i) * 3;
      if (dark > .55) {
        const on = Math.sin(tt * 2.1 + ph * 3) > -.3 || reduced;
        if (on) {
          const X = Math.round(x), Y = Math.round(y);
          const amber = site.cert_warn;                    // an amber firefly: its certificate expires soon
          ctx.fillStyle = amber ? "rgba(255,170,60,.14)" : "rgba(210,255,110,.12)"; ctx.fillRect(X - 5, Y - 3, 11, 7); ctx.fillRect(X - 3, Y - 5, 7, 11);
          ctx.fillStyle = amber ? "rgba(255,180,80,.35)" : "rgba(220,255,130,.3)"; ctx.fillRect(X - 2, Y - 2, 5, 5);
          ctx.fillStyle = amber ? "#ffd08a" : "#f6ffb0"; ctx.fillRect(X - 1, Y - 1, 2, 2);
        }
      } else {
        const pal = site.cert_warn ? AUTUMN : PETALS[(i * 3 + 1) % PETALS.length], open = reduced || Math.sin(t * 16 + i) > 0;
        px(ctx, x, y - 1, "#2b2b2b", 1, 4);
        if (open) {
          px(ctx, x - 3, y - 2, pal[1], 3, 2); px(ctx, x + 1, y - 2, pal[1], 3, 2);
          px(ctx, x - 2, y, pal[2], 2, 2); px(ctx, x + 1, y, pal[2], 2, 2);
          px(ctx, x - 3, y - 2, pal[0]); px(ctx, x + 3, y - 2, pal[0]);
        } else { px(ctx, x - 1, y - 2, pal[1], 1, 3); px(ctx, x + 1, y - 2, pal[1], 1, 3); }
        px(ctx, x - 1, y - 3, "#2b2b2b"); px(ctx, x + 1, y - 3, "#2b2b2b");
      }
      hits.push({ kind: "site", site, x0: x - 5, y0: y - 5, x1: x + 5, y1: y + 4, z: 7 });
    });
    down.forEach((site, i) => {                                // fallen on the path
      const x = 150 + i * 41, y = PATH_Y + 5;
      px(ctx, x - 3, y, "#9a9a9a", 3, 2); px(ctx, x + 1, y, "#9a9a9a", 3, 2); px(ctx, x, y - 1, "#333333", 1, 3);
      hits.push({ kind: "site", site, x0: x - 5, y0: y - 4, x1: x + 5, y1: y + 4, z: 7 });
    });
  }

  // ================================================================== weather effects
  function drawRain(t, wind) {
    const n = G && G.weather === "stormy" ? 220 : (G && G.weather === "rainy" ? 130 : 0);
    if (!n) return;
    if (blizzard()) { drawBlizzard(t, wind); return; }
    const r = prng(77), slant = .15 + wind * .45;
    ctx.fillStyle = "rgba(200,220,255,.55)";
    for (let i = 0; i < n; i++) {
      const v = 120 + r() * 60, x0 = r() * (W + 60);
      const y = reduced ? r() * H : (r() * H + t * v) % H;
      const x = ((x0 - y * slant) % (W + 60) + W + 60) % (W + 60);
      ctx.fillRect(Math.round(x), Math.round(y), 1, 4);
    }
    if (reduced) return;
    const s = prng(Math.floor(t * 6));
    ctx.fillStyle = "rgba(220,235,255,.7)";
    for (let i = 0; i < 18; i++) {
      const x = s() * W, y = HORIZON + 10 + s() * (H - HORIZON - 12);
      ctx.fillRect(Math.round(x) - 1, Math.round(y), 1, 1); ctx.fillRect(Math.round(x) + 1, Math.round(y), 1, 1); ctx.fillRect(Math.round(x), Math.round(y) - 1, 1, 1);
    }
  }

  // the winter storm: thick snow driven sideways by a strong wind, no lightning
  function drawBlizzard(t, wind) {
    const r = prng(78), push = 60 + wind * 50, n = Math.round(700 * W / MIN_W);
    for (let i = 0; i < n; i++) {
      const v = 30 + r() * 30, x0 = r() * (W + 80), big = r() > .65, ph = r() * 6;
      const y = reduced ? r() * H : (r() * H + t * v) % H;
      const x = ((x0 + (reduced ? 0 : t * push) + y * .9 + Math.sin(t * 2 + ph) * 3) % (W + 80) + W + 80) % (W + 80) - 40;
      ctx.fillStyle = big ? "rgba(255,255,255,.95)" : "rgba(232,240,250,.8)";
      ctx.fillRect(Math.round(x), Math.round(y), big ? 2 : 1, big ? 2 : 1);
    }
    if (reduced) return;
    const s = prng(Math.floor(t * 3));                           // gusts: pale streaks of blown snow
    ctx.fillStyle = "rgba(240,246,255,.45)";
    for (let i = 0; i < 30 * W / MIN_W; i++) {
      const x = s() * W, y = s() * H;
      ctx.fillRect(Math.round(x), Math.round(y), 10 + Math.round(s() * 14), 1);
    }
  }

  function drawLightning(t) {
    if (!G || G.weather !== "stormy" || reduced || blizzard()) return;
    if (lightning <= 0 && Math.random() < .005) lightning = 7;
    if (lightning <= 0) return;
    ctx.fillStyle = `rgba(255,255,255,${lightning / 16})`;
    ctx.fillRect(0, 0, W, H);
    if (lightning > 3) {
      const r = prng(Math.floor(t)); let x = 60 + r() * (W - 150), y = 0;
      ctx.fillStyle = "#fffbe0";
      while (y < HORIZON - 4) {
        ctx.fillRect(Math.round(x), y, 2, 5);
        if (r() < .18) { let bx = x, by = y; for (let k = 0; k < 5; k++) { bx += (r() - .3) * 6; by += 4; ctx.fillRect(Math.round(bx), by, 1, 4); } }
        x += (r() - .5) * 8; y += 5;
      }
    }
    lightning--;
  }

  // memory above 75%: mist over the meadow and the hedge, behind the planters and the plants
  function drawMist(g, t) {
    const ram = G && G.host ? G.host.ram : null;
    if (ram == null || ram < 75) return;
    const k = clamp((ram - 75) / 25, 0, 1);
    g.fillStyle = `rgba(236,240,246,${.12 + .22 * k})`;                     // a veil on the far hills
    g.fillRect(0, HORIZON - 12, W, BASE - HORIZON + 4);
    for (let band = 0; band < 4; band++) {
      const y = HORIZON + 2 + band * 13, off = reduced ? 0 : (t * (2 + band)) % 160;
      g.fillStyle = `rgba(240,243,248,${.22 + .3 * k})`;
      for (let x = -160; x < W + 160; x += 70) {
        g.beginPath(); g.ellipse(Math.round(x + off + band * 30), y, 44, 7, 0, 0, Math.PI * 2); g.fill();
        g.beginPath(); g.ellipse(Math.round(x + off + band * 30 + 22), y - 4, 26, 5, 0, 0, Math.PI * 2); g.fill();
      }
    }
  }

  function drawLeaves(t, wind) {                       // autumn: a few leaves drift across the garden
    if (season(nowMs()) !== "autumn" || reduced) return;
    const r = prng(91);
    for (let i = 0; i < 7; i++) {
      const sp = 9 + r() * 8, x0 = r() * (W + 80), ph = r() * 6;
      const x = ((x0 + t * sp * (1 + wind * 2)) % (W + 80)) - 40, y = HORIZON - 20 + ((t * (6 + r() * 5) + r() * 140) % 130);
      const c = ["#d9822b", "#b5521f", "#e0b13a"][i % 3], flip = Math.sin(t * 3 + ph) > 0;
      px(ctx, x + Math.sin(t * 1.3 + ph) * 6, y, c, flip ? 2 : 1, flip ? 1 : 2);
    }
  }

  function drawGrass(g, t, wind) {
    const r = prng(3);
    for (let i = 0; i < 220; i++) {
      const x = r() * W, y = HORIZON + 6 + r() * (H - HORIZON - 6), h = 2 + (r() * 3 | 0);
      if (y > PATH_Y - 1 && y < PATH_Y + 13) continue;
      if (x > POND.x0 - 4 && x < POND.x1 + 4 && y > POND.y0 - 3 && y < POND.y1 + 3) continue;
      const bend = reduced ? 0 : Math.sin(t * (1.2 + wind * 3) + x * .07) * wind * 2;
      for (let k = 0; k < h; k++) px(g, x + bend * (k / h), y - k, k === h - 1 ? "#8fd16a" : "#4b9140");
    }
  }

  // ================================================================== frame
  function frame(ms) {
    const t = ms / 1000;
    if (layersLost || probeG.getImageData(0, 0, 1, 1).data[3] === 0) redrawLayers();
    const a = astro(nowMs());
    const host = G && G.host;
    const wind = host ? clamp(Math.log10((host.net_bps || 0) + 1) / 7, 0, 1) : .1;
    const sunEl = a.sun.el;
    const dark = 1 - clamp((sunEl + 4) / 16, 0, 1);
    hits = [];
    // sky
    const sky = skyLayer(a);
    ctx.drawImage(sky, 0, 0);
    drawStars(t, dark);
    const lights = drawSunMoon(a);
    drawClouds(t, wind, dark);
    // world
    wg.clearRect(0, 0, W, H);
    wg.drawImage(sceneLayer(), 0, 0);
    drawGrass(wg, t, wind);
    const skyColor = (() => { const d = sky.getContext("2d").getImageData(W / 2, 4, 1, 1).data; return hex([d[0], d[1], d[2]]); })();
    drawWindLines(wg, t, dark);
    drawMist(wg, t);
    drawPond(wg, t, wind, skyColor);
    drawWindsock(wg, t);
    wg.drawImage(bedLayer(), 0, 0);
    for (const bb of bedBoxes) if (bb.plaque) hits.push({ kind: "bed", ref: bb, ...bb.plaque, z: 5 });
    drawSign(wg);
    for (const P of plants) drawPlant(wg, P, t, wind);
    drawWeeds(wg, t, wind);
    drawSnails(wg, t);
    for (const P of plants) drawMarker(wg, P, t);
    drawBees(wg, t, dark);
    // ambient light: night blue, warm dusk, grey overcast
    const over = G ? ({ cloudy: .08, rainy: .2, stormy: .32 }[G.weather] || 0) : 0;
    const whiteout = blizzard() ? .3 : 0;                         // a snowstorm greys the garden out to white
    wg.globalCompositeOperation = "source-atop";
    if (dark > 0) {
      wg.fillStyle = sunEl > -6 && sunEl < 6 ? `rgba(95,45,70,${.38 * dark})` : `rgba(6,12,40,${.56 * dark})`;
      wg.fillRect(0, 0, W, H);
    }
    if (over) { wg.fillStyle = `rgba(55,65,85,${over})`; wg.fillRect(0, 0, W, H); }
    if (whiteout) { wg.fillStyle = `rgba(225,232,242,${whiteout * (1 - .6 * dark)})`; wg.fillRect(0, 0, W, H); }
    if (!G || !G.available) { wg.fillStyle = "rgba(10,10,20,.6)"; wg.fillRect(0, 0, W, H); }
    wg.globalCompositeOperation = "source-over";
    // moonlight on the pond after the tint, so it stays bright
    if (lights.moon && dark > .5 && G && G.host) {
      const mx = clamp((lights.moon.x0 + lights.moon.x1) / 2, POND.x0 + 12, POND.x1 - 12);
      for (let k = 0; k < 5; k++) { wg.globalAlpha = .5 - k * .08; px(wg, mx - 2 + (k % 2), POND.y1 - 14 + k * 2, "#e8eeff", 4 - (k % 2) * 2, 1); }
      wg.globalAlpha = 1;
    }
    ctx.drawImage(world, 0, 0);
    drawFlyers(t, dark);
    drawLeaves(t, wind);
    drawRain(t, wind);
    drawLightning(t);
    // hover regions for the sky, the sun and the moon, the air
    if (lights.sun) hits.push({ kind: "sun", ...lights.sun, z: 6 });
    if (lights.moon) hits.push({ kind: "moon", ...lights.moon, z: 6 });
    hits.push({ kind: "sky", x0: 0, y0: 0, x1: W, y1: HORIZON - 26, z: 0 });
    hits.push({ kind: "air", x0: 0, y0: HORIZON - 26, x1: W, y1: H, z: 0 });
    // hover
    hovered = pointer ? pick(pointer.x, pointer.y) : null;
    if (hovered && hovered.kind === "plant" && hovered.ref.box) drawHighlight(ctx, hovered.ref.box);
    else if (hovered && ["bed", "sign", "snail", "site", "weed", "sun", "moon", "windsock"].includes(hovered.kind)) drawHighlight(ctx, hovered);
    showCard(hovered, a);
  }

  function pick(x, y) {
    let best = null;
    for (const h of hits) if (x >= h.x0 && x <= h.x1 && y >= h.y0 && y <= h.y1 && (!best || h.z >= best.z)) best = h;
    return best;
  }

  // ================================================================== hover card
  const TONE = { blooming: "ok", green: "ok", starting: "info", sick: "warn", wilted: "bad", dormant: "muted" };
  const LABEL = { blooming: "Healthy", green: "Running", starting: "Starting", sick: "Unhealthy", wilted: "Stopped", dormant: "Dormant" };
  let lastCardKey = "";

  function cardContent(h, a) {
    const host = G && G.host, u = G && G.updates;
    switch (h.kind) {
      case "plant": {
        const p = h.ref.p;
        const rows = [["Garden bed", p.project, true], ["Age", p.age_days == null ? "unknown" : fmtDays(p.age_days)]];
        if (p.restarts) rows.push(["Restarts", String(p.restarts)]);
        if (p.image) rows.push([isPve() ? "Guest" : "Image", p.image, true]);
        if (p.status_text) rows.push([isPve() ? "Proxmox says" : "Docker says", p.status_text, true]);
        rows.push(["Drawn as", h.ref.kind === "bush" ? "hydrangea" : h.ref.kind]);
        const note = p.meaning + (isNew(p) ? " A bee is visiting: it was created less than a day ago (a deploy, or the container was recreated)." : "");
        if (TL && TL.idx != null) rows.unshift(["At", tr(fmtWhen(TL.frames[TL.idx].t)), true]);
        return { title: p.name, mono: true, pill: [LABEL[p.status], TONE[p.status]], note, rows };
      }
      case "bed": {
        const b = h.ref.b, s = b.summary || {};
        const rows = Object.keys(LABEL).filter((k) => s[k]).map((k) => [LABEL[k], String(s[k])]);
        const bad = (s.sick || 0) + (s.wilted || 0);
        const pve = isPve(), n = b.plants.length;
        const sub = pve ? `${BED_NAMES[b.project] ? "Proxmox" : "Proxmox pool"} · ${n} guest${n === 1 ? "" : "s"}`
          : `Compose project · ${n} container${n === 1 ? "" : "s"}`;
        const own = pve && BED_NAMES[b.project];
        return { title: own ? BED_NAMES[b.project] : b.project, raw: !own, sub, pill: bad ? [`${bad} need attention`, "warn"] : ["All fine", "ok"], rows };
      }
      case "pond":
        if (!host) return { title: "Pond", note: "Disk usage is not available." };
        return { title: "Pond = disk", pill: [fmtPct(host.disk) + " used", host.disk >= 90 ? "bad" : (host.disk >= 80 ? "warn" : "ok")],
          rows: [["Free", fmtBytes(host.disk_free)], ["Size", fmtBytes(host.disk_total)]],
          note: host.disk >= 80 ? "Over 80%: the pond is overflowing. Time to clean up images and caches." : "The water level follows the disk usage of /." };
      case "sky": case "sun": case "moon": {
        if (h.kind === "moon") {
          const f = a.moon.phase, lit = Math.round((1 - Math.cos(2 * Math.PI * f)) / 2 * 100);
          return { title: moonName(f), sub: "The real moon, where the server is", rows: [["Illuminated", lit + "%"]] };
        }
        if (h.kind === "sun") {
          const s = sunTimes();
          return { title: "The sun", sub: "Real position where the server is", rows: [["Elevation", `${Math.round(a.sun.el)}°`], ["Sunrise", fmtTime(s.rise)], ["Sunset", fmtTime(s.set)]] };
        }
        if (!host) return { title: "Sky", note: "CPU data is not available." };
        const ssn = season(nowMs());
        return { title: "Sky = CPU", pill: [skyLook(G.weather, a.sun.el).name, { stormy: "bad", rainy: "warn", cloudy: "info" }[G.weather] || "ok"],
          note: G.weather_text + (blizzard() ? " In winter the storm is a snowstorm." : ""),
          rows: [["CPU", fmtPct(host.cpu)], ["Load (1/5/15 min)", [host.load1, host.load5, host.load15].map((v) => v == null ? "—" : v.toFixed(2)).join(" / ")], ["Cores", String(host.cores)],
            ["Season", `${ssn[0].toUpperCase() + ssn.slice(1)}: scenery from the date, not a metric`]] };
      }
      case "windsock": {
        const lv = Math.round(netLevel(host.net_bps) * 5);
        return { title: "Windsock = network", pill: [fmtRate(host.net_bps), "info"],
          rows: [["Level", `${lv} of 5 stripes`], ["Scale", "each stripe = ten times the traffic"], ["1 · 2 · 3 · 4 · 5", "1 KB/s · 10 KB/s · 100 KB/s · 1 MB/s · 10 MB/s"]],
          note: "Limp when the network is quiet, straight out when it is busy. The white lines are the same wind: more and faster with more traffic." };
      }
      case "air":
        if (!host) return { title: "Garden", note: "Host data is not available." };
        return { title: "Air = memory and network", rows: [["Memory", `${fmtPct(host.ram)}${host.ram_total ? ` · ${fmtBytes(host.ram_used)} of ${fmtBytes(host.ram_total)}` : ""}`],
          ...(host.swap != null ? [["Swap", fmtPct(host.swap)]] : []), ["Network", fmtRate(host.net_bps)], ...(host.uptime_s ? [["Uptime", fmtDays(host.uptime_s / 86400)]] : [])],
        note: "Network = the windsock and the wind lines. Memory = mist behind the planters, from 75% used, thicker towards 100%." };
      case "site": {
        const s = h.site, rows = s.latency_ms != null ? [["Response time", `${s.latency_ms} ms`]] : [];
        if (s.cert_error) rows.push(["Certificate", tr("not valid: {why}").replace("{why}", s.cert_error), true]);
        else if (s.cert_days != null) {
          const on = s.cert_expires ? ` (${new Date(s.cert_expires * 1000).toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" })})` : "";
          rows.push(["Certificate", tr(s.cert_days < 0 ? "expired" : `expires in ${s.cert_days} day${s.cert_days === 1 ? "" : "s"}`) + on, true]);
        }
        const note = !s.up ? "A grey butterfly on the path: the site does not answer."
          : (s.cert_warn ? "Autumn-coloured wings (an amber firefly at night): its certificate expires soon, or is not valid. Renew it." : "A butterfly by day, a firefly by night.");
        return { title: s.url.replace(/^https?:\/\//, "").replace(/\/$/, ""), raw: true, sub: "Website check",
          pill: !s.up ? ["Down", "bad"] : (s.cert_warn ? ["Certificate", "warn"] : ["Up", "ok"]), rows, note };
      }
      case "weed":
        return { title: h.thistle ? "Thistle = security update" : "Weed = pending updates", pill: [`${u.pending} pending`, u.security ? "warn" : "info"],
          rows: [["Security updates", String(u.security)], ["Drawn as", `${u.weeds} weed${u.weeds === 1 ? "" : "s"} (1 per ${4} updates) + ${u.thistles} thistle${u.thistles === 1 ? "" : "s"}`]] };
      case "sign":
        return { title: "Reboot required", pill: [u.reboot_days == null ? "pending" : (u.reboot_days_capped ? "30+ days" : `${u.reboot_days} days`), "warn"],
          rows: u.reboot_reason ? [["Why", u.reboot_reason, true]] : [],
          note: "Installed updates (often a new kernel) wait for a reboot. The sign goes away after it." };
      case "snail":
        return { title: h.name, mono: true, sub: "Snail = a container outside any project", note: "One-off containers, test runs and plain docker run." };
      default:
        return null;
    }
  }

  function showCard(h, a) {
    if (!h || !G) { if (!card.hidden) { card.hidden = true; lastCardKey = ""; } return; }
    const c = cardContent(h, a);
    if (!c) { card.hidden = true; return; }
    const key = JSON.stringify(c);
    if (key !== lastCardKey) {
      lastCardKey = key;
      kids(card);
      const head = el("div", "tr-card-head");
      head.append(el("strong", c.mono ? "tr-card-title tr-mono" : "tr-card-title", c.mono || c.raw ? c.title : tr(c.title)));
      if (c.pill) head.append(el("span", `tr-pill tr-${c.pill[1]}`, tr(c.pill[0])));
      card.append(head);
      if (c.sub) card.append(el("div", "tr-card-sub", tr(c.sub)));
      if (c.note) card.append(el("p", "tr-card-note", tr(c.note)));
      if (c.rows && c.rows.length) {
        const dl = el("dl", "tr-card-rows");
        for (const [k, v, raw] of c.rows) dl.append(el("dt", "", tr(k)), el("dd", "", raw ? v : tr(v)));   // raw: names, Docker's words
        card.append(dl);
      }
    }
    card.hidden = false;
    const b = cv.getBoundingClientRect(), st = stage.getBoundingClientRect(), sx = b.width / W, sy = b.height / H;
    const cw = card.offsetWidth, ch = card.offsetHeight;
    const px0 = b.left - st.left + pointer.x * sx, py0 = b.top - st.top + pointer.y * sy;   // in the visible stage
    let left = px0 + 14, top = py0 - ch - 12;
    if (left + cw > st.width - 6) left = px0 - cw - 14;
    if (top < 6) top = py0 + 18;
    card.style.left = `${clamp(left, 6, Math.max(6, st.width - cw - 6))}px`;
    card.style.top = `${clamp(top, 6, Math.max(6, st.height - ch - 6))}px`;
  }

  function where(ev) {
    const b = cv.getBoundingClientRect();
    return { x: (ev.clientX - b.left) * W / b.width, y: (ev.clientY - b.top) * H / b.height };
  }
  if (window.PointerEvent) {
    cv.addEventListener("pointermove", (ev) => { if (ev.pointerType === "mouse") { pointer = where(ev); if (reduced) frame(performance.now()); } });
    cv.addEventListener("pointerleave", (ev) => { if (ev.pointerType === "mouse" && !pinned) { pointer = null; card.hidden = true; } });
  }
  function tap(ev) {
    const p = where(ev);
    if (pinned && pointer && Math.hypot(p.x - pointer.x, p.y - pointer.y) < 4) { pinned = false; pointer = null; card.hidden = true; return; }
    pointer = p; pinned = ev.pointerType !== "mouse";
    if (reduced) frame(performance.now());
  }
  let downAt = null;                       // on touch screens a tap shows a card, a swipe scrolls the garden
  if (window.PointerEvent) {
    cv.addEventListener("pointerdown", (ev) => { if (ev.pointerType === "mouse") tap(ev); else downAt = [ev.clientX, ev.clientY]; });
    cv.addEventListener("pointerup", (ev) => {
      if (ev.pointerType !== "mouse" && downAt && Math.hypot(ev.clientX - downAt[0], ev.clientY - downAt[1]) < 10) tap(ev);
      downAt = null;
    });
    cv.addEventListener("pointercancel", () => { downAt = null; });
  } else {                                 // Safari before 13 (old iPads): touch events
    const one = (ev) => { const t = ev.changedTouches[0]; return { clientX: t.clientX, clientY: t.clientY, pointerType: "touch" }; };
    cv.addEventListener("touchstart", (ev) => { const t = one(ev); downAt = [t.clientX, t.clientY]; }, { passive: true });
    cv.addEventListener("touchend", (ev) => {
      const t = one(ev);
      if (downAt && Math.hypot(t.clientX - downAt[0], t.clientY - downAt[1]) < 10) tap(t);
      downAt = null;
    });
    cv.addEventListener("touchcancel", () => { downAt = null; });
  }
  scroller.addEventListener("scroll", () => { if (pinned) { pinned = false; pointer = null; card.hidden = true; } }, { passive: true });

  // ================================================================== HUD
  function tile(label, value, sub, pct, tone, hint) {
    const d = el("div", `tr-tile tr-${tone || "muted"}`);
    const top = el("div", "tr-tile-top");
    top.append(el("span", "tr-tile-label", tr(label)), el("span", "tr-tile-hint", tr(hint)));
    d.append(top, el("div", "tr-tile-value", tr(value)));
    if (pct != null) {
      const bar = el("div", "tr-bar"), fill = el("i");
      fill.style.width = `${clamp(pct, 0, 100)}%`;
      bar.append(fill); d.append(bar);
    }
    if (sub) d.append(el("div", "tr-tile-sub", tr(sub)));
    return d;
  }
  const tone3 = (v, warn, bad) => v == null ? "muted" : (v >= bad ? "bad" : (v >= warn ? "warn" : "ok"));
  function renderHud() {
    kids(hud);
    if (!G || !G.available) { hud.append(tile("Status", "No data", "the data source does not answer", null, "muted", "")); return; }
    const h = G.host;
    const look = skyLook(G.weather, astro(nowMs()).sun.el);
    hud.append(tile("Weather", `${look.icon} ${tr(look.label)}`, G.weather_text, null, { stormy: "bad", rainy: "warn", cloudy: "info" }[G.weather] || "ok", "sky"));
    if (h) {
      hud.append(tile("CPU", fmtPct(h.cpu), `${h.cores} core${h.cores === 1 ? "" : "s"}`, h.cpu, tone3(h.cpu, 50, 85), "clouds · rain"));
      const lp = h.load1 != null ? h.load1 / h.cores * 100 : null;
      hud.append(tile("Load", h.load1 == null ? "—" : h.load1.toFixed(2), `${h.cores} cores = 100%`, lp, tone3(lp, 100, 150), "storm"));
      hud.append(tile("Memory", fmtPct(h.ram), h.ram_total ? `${fmtBytes(h.ram_used)} of ${fmtBytes(h.ram_total)}` : "", h.ram, tone3(h.ram, 75, 90), "mist"));
      hud.append(tile("Disk", fmtPct(h.disk), h.disk_free != null ? `${fmtBytes(h.disk_free)} free of ${fmtBytes(h.disk_total)}` : "", h.disk, tone3(h.disk, 80, 90), "pond"));
      hud.append(tile("Network", fmtRate(h.net_bps), "in + out", clamp(Math.log10((h.net_bps || 0) + 1) / 7 * 100, 0, 100), "info", "wind"));
    }
    if (G.sites) {
      const s = G.sites;
      const sub = s.total - s.up ? `${s.total - s.up} down` : (s.cert_warn ? `${s.cert_warn} certificate${s.cert_warn === 1 ? "" : "s"} expiring` : "all answering");
      hud.append(tile("Sites", `${s.up}/${s.total} up`, sub, s.total ? s.up / s.total * 100 : null, s.up < s.total ? "bad" : (s.cert_warn ? "warn" : "ok"), "butterflies"));
    }
    const plantsAll = (G.beds || []).flatMap((b) => b.plants);
    if (G.beds) {
      const bad = plantsAll.filter((p) => p.status === "sick" || p.status === "wilted").length;
      const hidden = G.plants_total > plantsAll.length ? ` · ${G.plants_total - plantsAll.length} not drawn` : "";
      hud.append(tile(isPve() ? "Guests" : "Containers", `${G.plants_total || plantsAll.length}`, (bad ? `${bad} need attention` : `${plantsAll.filter((p) => p.status === "blooming").length} healthy`) + hidden, null, bad ? "warn" : "ok", "plants"));
    }
    if (G.updates) {
      const u = G.updates;
      const sub = u.reboot_required ? `reboot needed${u.reboot_days != null ? ` · ${u.reboot_days_capped ? "30+" : u.reboot_days} d` : ""}` : `${u.security} security`;
      hud.append(tile("Updates", `${u.pending}`, sub, null, u.security || u.reboot_required ? "warn" : (u.pending ? "info" : "ok"), "weeds"));
    }
  }

  const isPve = () => !!(G && G.sources && G.sources.containers === "proxmox");
  const BED_NAMES = { vms: "Virtual machines", lxc: "LXC containers" };
  function renderTitle() {
    const name = document.querySelector("[data-terrarium-name]");
    if (name && G && G.name) { name.textContent = G.name; if (!KEEP_TITLE) document.title = `${G.name} · Terrarium`; }
    const back = document.querySelector("[data-terrarium-back]");
    if (back && TOKEN) back.href = `/#token=${TOKEN}`;
  }

  function renderCaption() {
    if (!G || !G.available) { caption.textContent = tr("The data source does not answer: the garden is in the dark."); return; }
    const d = new Date((G.generated_at || 0) * 1000);
    if (KIOSK) { caption.textContent = `${G.name ? G.name + " · " : ""}${fmtTime(d)}`; return; }
    if (TL && TL.idx != null) { caption.textContent = tr("⏪ {t} · the garden as it was").replace("{t}", tr(fmtWhen(TL.frames[TL.idx].t))); return; }
    const narrow = root.clientWidth < 560;
    caption.textContent = tr(narrow ? `${fmtTime(d)} · ${scrollable ? "swipe ↔ · " : ""}tap anything`
      : `Updated ${fmtTime(d)} · ${scrollable ? "scroll ↔ for the whole garden · " : ""}hover or tap anything`);
  }

  // ================================================================== data
  async function load() {
    if (stopped || document.hidden) return;
    try {
      const r = await fetch(root.dataset.stateUrl, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json", ...AUTH } });
      const json = (r.headers.get("content-type") || "").includes("application/json");
      if (r.status === 401 || r.status === 403 || !json) {
        stopped = true;
        const body = json ? await r.json().catch(() => ({})) : {};
        alertBox.textContent = tr(body.error === "token"
          ? (TOKEN ? "The token in the address is not the right one." : "This Terrarium is protected: open it with #token=… at the end of the address.")
          : "Session expired: reload the page to wake the garden up.");
        alertBox.hidden = false;
        return;
      }
      if (!r.ok) throw new Error(String(r.status));
      LIVE = G = await r.json();
      if (I18N && LIVE.lang) setLang(I18N.pick(LIVE.lang));
      if (G.location && typeof G.location.lat === "number") { LAT = G.location.lat; LON = G.location.lon; TZ = validTz(G.timezone); }
      else { TZ = undefined; if (!placeAsked) { await findPlace(); } }
      layout();
      if (TL && TL.idx != null) showFrame(TL.idx);
      renderHud(); renderCaption(); renderTitle(); dim();
      alertBox.hidden = G.reachable !== false;
      if (G.reachable === false) {
        const since = G.unreachable_since ? ` since ${fmtTime(new Date(G.unreachable_since * 1000))}` : "";
        const why = G.error ? tr(" ({e})").replace("{e}", tr(G.error)) : "";
        alertBox.textContent = tr(G.available ? "This server has not answered{a}. What you see is the last known state."
          : "This server has not answered{a}. There is nothing to show yet.").replace("{a}", (since ? tr(since) : "") + why);
      }
      if (reduced) frame(performance.now());
    } catch (e) {
      alertBox.textContent = tr("Refresh failed: retrying in a minute.");
      alertBox.hidden = false;
    }
  }

  async function loadDiary() {
    const box = document.querySelector("[data-terrarium-diary]");
    if (!box || !box.dataset.diaryUrl) return;
    try {
      const r = await fetch(box.dataset.diaryUrl, { credentials: "same-origin", cache: "no-store", headers: AUTH });
      if (!r.ok) return;
      const pages = await r.json();
      kids(box);
      if (!pages.length) { box.append(el("li", "tr-diary-empty", tr("The first page will appear after the first night."))); return; }
      for (const p of pages) {
        const li = el("li", `tr-page tr-w-${String(p.weather).replace(/[^a-z]/g, "")}`);   // pages can come from another server
        const h = el("h3");
        const time = el("time", "", p.title);
        time.setAttribute("datetime", p.day);
        h.append(time, el("span", "tr-page-weather", p.weather));
        li.append(h, el("p", "", p.text));
        box.append(li);
      }
    } catch (e) { /* the diary is optional */ }
  }

  function setLang(l) {
    if (!I18N) return;
    const changed = l !== LANG;
    LANG = l; tr = I18N.make(l);
    I18N.page(tr);
    document.documentElement.lang = l;
    if (!changed) return;
    caption.textContent = tr("Waking the garden up…");
    fsBtn.title = tr(fsBtn.textContent === "✕" ? "Exit full screen" : "Full screen"); fsBtn.setAttribute("aria-label", fsBtn.title);
    timeLabel.textContent = tr(TL && TL.idx != null ? fmtWhen(TL.frames[TL.idx].t) : "Live");
    liveBtn.textContent = tr("● Live");
    lastCardKey = "";
  }
  setLang(LANG);

  // ================================================================== time slider
  const STATUS_OF = { b: "blooming", g: "green", s: "starting", k: "sick", w: "wilted", d: "dormant" };
  let playing = null;
  async function loadHistory() {
    const url = root.dataset.historyUrl;
    if (!url || KIOSK) return;
    try {
      const r = await fetch(url, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json", ...AUTH } });
      if (!r.ok) return;
      const h = await r.json();
      const frames = (h.frames || []).filter((f) => f.p != null || f.cpu != null);
      if (frames.length < 3) { timeBar.hidden = true; return; }
      const idx = TL ? TL.idx : null;
      TL = { names: h.names || [], sites: h.sites || [], frames, weather_text: h.weather_text || {}, idx: null };
      TL.at = {};
      TL.names.forEach((n, i) => { TL.at[n] = i; });
      range.max = String(frames.length);
      if (idx == null) range.value = range.max;
      else showFrame(Math.min(idx, frames.length - 1));
      timeBar.hidden = false;
    } catch (e) { /* the slider is optional */ }
  }
  // the garden at one sample: the live garden, with the numbers and the plant states of then
  function showFrame(i) {
    if (!TL || !LIVE) return;
    TL.idx = i;
    const f = TL.frames[i], ago = (Date.now() / 1000 - f.t) / 86400;
    const v = Object.assign({}, LIVE, { generated_at: f.t });
    if (LIVE.host) {
      const h = v.host = Object.assign({}, LIVE.host);
      for (const [k, x] of [["cpu", f.cpu], ["ram", f.ram], ["disk", f.disk], ["load1", f.load1], ["net_bps", f.net]]) h[k] = x == null ? null : x;
      if (f.cores) h.cores = f.cores;
      h.load5 = h.load15 = null;
      h.ram_used = h.ram_total && f.ram != null ? h.ram_total * f.ram / 100 : null;
      h.disk_free = h.disk_total && f.disk != null ? h.disk_total * (1 - f.disk / 100) : null;
    }
    v.weather = f.w || "unknown";
    v.weather_text = TL.weather_text[v.weather] || LIVE.weather_text;
    if (LIVE.sites && f.s != null) {
      const list = LIVE.sites.list.map((x) => {
        const j = TL.sites.indexOf(x.url), d = j < 0 ? "." : f.s[j];
        return Object.assign({}, x, { up: d === "1" ? true : (d === "0" ? false : x.up), latency_ms: null });
      });
      v.sites = Object.assign({}, LIVE.sites, { list, up: list.filter((x) => x.up).length });
    }
    if (LIVE.updates && f.u != null) {
      const sec = f.sec || 0;
      v.updates = Object.assign({}, LIVE.updates, { pending: f.u, security: sec, reboot_required: !!f.rb, reboot_days: null,
        weeds: Math.min(30, Math.ceil(Math.max(0, f.u - sec) / 4)), thistles: Math.min(30, sec) });
    }
    v.snails = Array.isArray(f.sn) ? f.sn : [];
    for (const P of plants) {
      const j = TL.at[P.live.name], c = f.p == null || j == null ? "." : f.p[j];
      if (c === "." || !STATUS_OF[c]) { P.p = Object.assign({}, P.live, { absent: f.p != null }); continue; }
      const st = STATUS_OF[c], age = P.live.age_days == null ? null : P.live.age_days - ago;
      P.p = Object.assign({}, P.live, { status: st, meaning: (LIVE.statuses || {})[st] || P.live.meaning,
        age_days: age == null || age < 0 ? null : age, restarts: 0, status_text: null });
    }
    G = v;
    range.value = String(i);
    timeLabel.textContent = tr(fmtWhen(f.t));
    liveBtn.hidden = false;
    renderHud(); renderCaption();
    if (reduced) frame(performance.now());
  }
  function goLive() {
    stopPlay();
    if (TL) TL.idx = null;
    for (const P of plants) P.p = P.live;
    G = LIVE;
    range.value = range.max;
    timeLabel.textContent = tr("Live");
    liveBtn.hidden = true;
    renderHud(); renderCaption();
    if (reduced) frame(performance.now());
  }
  function stopPlay() { if (playing) { clearInterval(playing); playing = null; playBtn.textContent = "▶"; } }
  range.addEventListener("input", () => {
    stopPlay();
    const i = Number(range.value);
    if (!TL || i >= TL.frames.length) goLive(); else showFrame(i);
  });
  liveBtn.addEventListener("click", goLive);
  playBtn.addEventListener("click", () => {
    if (playing) { stopPlay(); return; }
    if (!TL) return;
    let i = TL.idx == null ? 0 : TL.idx;
    playBtn.textContent = "❚❚";
    showFrame(i);
    playing = setInterval(() => {                       // 24 hours in about half a minute
      i += 1;
      if (i >= TL.frames.length) goLive(); else showFrame(i);
    }, 110);
  });

  // ================================================================== kiosk: a wall screen
  let panX = 0, panDir = 1, panWait = 4000, lastPan = 0;
  function pan(ms) {
    const dt = Math.min(200, ms - lastPan);
    lastPan = ms;
    if (!KIOSK || !scrollable || pinned) return;
    if (panWait > 0) { panWait -= dt; return; }
    const max = scroller.scrollWidth - scroller.clientWidth;
    panX = clamp(panX + panDir * dt * .025, 0, max);             // 25 screen pixels a second
    if (panX >= max || panX <= 0) { panDir = -panDir; panWait = 8000; }
    scroller.scrollLeft = Math.round(panX);
  }
  function dim() {
    const on = HASH_KIOSK && OPT.dim !== "off" && astro(Date.now()).sun.el < -6;    // a wall screen, not the ⛶ button
    document.documentElement.classList.toggle("tr-dim", on);
  }
  let wakeLock = null;
  async function keepAwake() {
    try {
      if (KIOSK && navigator.wakeLock && !document.hidden && !wakeLock) {
        wakeLock = await navigator.wakeLock.request("screen");
        wakeLock.addEventListener("release", () => { wakeLock = null; });
      }
    } catch (e) { /* not allowed here (plain http), never mind */ }
  }
  if (KIOSK) {
    keepAwake();
    setInterval(dim, 60000);
    let shift = 0;                                           // a pixel or two now and then: no burn-in
    setInterval(() => {
      shift = (shift + 1) % 4;
      const main = root.closest("main") || root;
      main.style.transform = `translate(${[0, 2, 2, 0][shift]}px, ${[0, 0, 2, 2][shift]}px)`;
    }, 300000);
    setTimeout(() => location.reload(), 6 * 3600 * 1000);   // a long-running screen picks up new versions
    const every = Number(OPT.cycle);
    if (every >= 10) setTimeout(nextGarden, every * 1000);
  }
  async function nextGarden() {                            // kiosk with cycle=: the next garden, then the greenhouse
    try {
      const r = await fetch(root.dataset.greenhouseUrl || "/api/greenhouse", { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json", ...AUTH } });
      const ids = (await r.json()).gardens.map((g) => g.id);
      if (ids.length < 2) return;
      const here = root.dataset.garden || decodeURIComponent((/[?&]g=([^&]+)/.exec(root.dataset.stateUrl) || [])[1] || "");
      const i = ids.indexOf(here || ids[0]);
      const back = document.querySelector("[data-terrarium-back]");
      location.href = (i < 0 || i + 1 >= ids.length ? (back ? back.getAttribute("href") : "/")
        : (root.dataset.gardenUrl || "/g/{id}").replace("{id}", encodeURIComponent(ids[i + 1]))) + location.hash;
    } catch (e) { setTimeout(nextGarden, 60000); }
  }

  let last = 0;
  function loop(ms) {
    if (ms - last >= FPS_MS) { last = ms; frame(ms); pan(ms); }
    requestAnimationFrame(loop);
  }
  function resize(w) {
    setWidth(w);
    cv.width = W; world.width = W;
    redrawLayers();
    fit();
  }
  let scrollable = false;
  function fit() {
    const avail = scroller.clientWidth || root.clientWidth || W;
    const min = window.matchMedia && window.matchMedia("(pointer: fine)").matches ? 1.25 : MIN_SCALE;   // fingers need bigger
    let scale = Math.max(avail / W, min);
    if (KIOSK) scale = Math.max(.5, kioskSize().h / H);     // the whole height of the screen; pan if still wider
    cv.style.width = `${Math.round(W * scale)}px`;
    cv.style.height = `${Math.round(H * scale)}px`;
    scrollable = Math.round(W * scale) > avail + 1;
    stage.classList.toggle("tr-scrolls", scrollable);
    renderCaption();
  }
  // the wall screen and full screen take all the room under the indicators: as tall as the screen, and as wide,
  // the meadow growing sideways (a garden with many plants stays wider, and pans)
  function kioskSize() {
    const w = scroller.clientWidth || root.clientWidth || window.innerWidth;
    const top = stage.getBoundingClientRect().top;
    return { w, h: Math.max(H * .5, window.innerHeight - top - 8) };
  }
  function relayout() {
    if (G) { layout(); if (TL && TL.idx != null) showFrame(TL.idx); }
    fit();
  }
  window.addEventListener("resize", () => (KIOSK ? relayout() : fit()));

  // ================================================================== full screen
  // The ⛶ button: the garden alone (indicators and picture) in the browser's full screen, with the
  // wall-screen look of #kiosk; Esc or ✕ to leave. Only the garden, so it works inside any page (a panel
  // with its own menu). Without the Fullscreen API (iPhone) the garden covers the page instead.
  const fsEl = () => document.fullscreenElement || document.webkitFullscreenElement;
  function setFull(on) {
    KIOSK = on || HASH_KIOSK;
    document.documentElement.classList.toggle("tr-kiosk", KIOSK);
    root.classList.toggle("tr-full", on);
    const label = tr(on ? "Exit full screen" : "Full screen");
    fsBtn.textContent = on ? "✕" : "⛶"; fsBtn.title = label; fsBtn.setAttribute("aria-label", label);
    if (KIOSK) keepAwake(); else if (wakeLock) wakeLock.release();
    dim(); relayout();
  }
  function toggleFull() {
    if (fsEl()) { (document.exitFullscreen || document.webkitExitFullscreen).call(document); return; }
    if (KIOSK && !HASH_KIOSK) { setFull(false); return; }
    const req = root.requestFullscreen || root.webkitRequestFullscreen;
    if (!req) { setFull(true); return; }
    try { const p = req.call(root); if (p && p.catch) p.catch(() => setFull(true)); } catch (e) { setFull(true); }
  }
  fsBtn.hidden = HASH_KIOSK;
  fsBtn.addEventListener("click", toggleFull);
  for (const ev of ["fullscreenchange", "webkitfullscreenchange"]) document.addEventListener(ev, () => setFull(!!fsEl()));
  document.addEventListener("keydown", (e) => {
    if ((e.key === "f" || e.key === "F") && !e.ctrlKey && !e.metaKey && !e.altKey && !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) toggleFull();
  });
  setFull(false);
  if (window.ResizeObserver) new ResizeObserver(fit).observe(scroller);
  fit();

  function redrawLayers() {
    layersLost = false;
    skyCache = null; skyKey = ""; sceneCache = null; bedCache = null; bedKey = ""; cloudSprites.clear();
    probeG.fillStyle = "#010203"; probeG.fillRect(0, 0, 1, 1);
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { redrawLayers(); load(); keepAwake(); } });
  window.addEventListener("pageshow", redrawLayers);
  load().then(() => { loadHistory(); if (KIOSK) fit(); }); loadDiary();
  setInterval(loadHistory, 600000);
  setInterval(load, 60000);   // also refreshes the HUD, so the weather name follows sunset within a minute
  if (reduced) { frame(0); setInterval(() => frame(performance.now()), 60000); }
  else requestAnimationFrame(loop);
})();
