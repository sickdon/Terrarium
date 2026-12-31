/*! Terrarium greenhouse — every server, a garden. MIT License. */
// Usage: <div data-terrarium-greenhouse data-url="/api/greenhouse"></div>  (+ terrarium.css)
// Each card links to /g/<id>, the full garden of that server (data-garden-url="/g/{id}" to change it).
// Refreshed every 60 s.
// No dependencies, no inline scripts or styles: works under a strict Content-Security-Policy.
// #kiosk: a wall screen (no header, the screen stays on); #kiosk&cycle=30: show every garden in turn.
(() => {
  "use strict";
  const root = document.querySelector("[data-terrarium-greenhouse]");
  if (!root) return;
  const TOKEN = (/(?:^#|[#&])token=([^&]+)/.exec(location.hash) || [])[1] || "";
  const AUTH = TOKEN ? { Authorization: `Bearer ${decodeURIComponent(TOKEN)}` } : {};
  const HASH_KIOSK = /(?:^#|[#&])kiosk(?:[&=]|$)/.test(location.hash);
  let KIOSK = HASH_KIOSK;                                   // also while in full screen (the ⛶ button)
  // a page that comes with its own title (the online demo, for search engines) keeps it
  const KEEP_TITLE = !!document.querySelector('meta[name="terrarium-keep-title"]');
  const CYCLE = Number((/(?:^#|[#&])cycle=(\d+)/.exec(location.hash) || [])[1] || 0);
  if (KIOSK) document.documentElement.classList.add("tr-kiosk");
  const I18N = window.TerrariumI18n;                      // i18n.js: the words in other languages
  let tr = I18N ? I18N.make(I18N.pick()) : (x) => x;
  if (I18N) I18N.page(tr);
  const fsBtn = document.createElement("button");
  fsBtn.type = "button"; fsBtn.className = "tr-fs tr-fs-page";
  document.body.appendChild(fsBtn);
  let wakeLock = null;
  // ================================================================== full screen
  // The ⛶ button: the browser's full screen with the wall-screen look (#kiosk), live; Esc or ✕ to leave.
  // Without the Fullscreen API (iPhone) it gives the wall-screen look in the page.
  const fsEl = () => document.fullscreenElement || document.webkitFullscreenElement;
  function setFull(on) {
    KIOSK = on || HASH_KIOSK;
    document.documentElement.classList.toggle("tr-kiosk", KIOSK);
    const label = tr(on ? "Exit full screen" : "Full screen");
    fsBtn.textContent = on ? "✕" : "⛶"; fsBtn.title = label; fsBtn.setAttribute("aria-label", label);
    if (KIOSK && navigator.wakeLock && !wakeLock) navigator.wakeLock.request("screen").then((w) => { wakeLock = w; w.addEventListener("release", () => { wakeLock = null; }); }).catch(() => {});
    else if (!KIOSK && wakeLock) wakeLock.release();
  }
  function toggleFull() {
    if (fsEl()) { (document.exitFullscreen || document.webkitExitFullscreen).call(document); return; }
    if (KIOSK && !HASH_KIOSK) { setFull(false); return; }
    const d = document.documentElement, req = d.requestFullscreen || d.webkitRequestFullscreen;
    if (!req) { setFull(true); return; }
    try { const p = req.call(d); if (p && p.catch) p.catch(() => setFull(true)); } catch (e) { setFull(true); }
  }
  fsBtn.hidden = HASH_KIOSK;
  fsBtn.addEventListener("click", toggleFull);
  for (const ev of ["fullscreenchange", "webkitfullscreenchange"]) document.addEventListener(ev, () => setFull(!!fsEl()));
  document.addEventListener("keydown", (e) => {
    if ((e.key === "f" || e.key === "F") && !e.ctrlKey && !e.metaKey && !e.altKey && !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) toggleFull();
  });
  setFull(false);
  const TW = 160, TH = 90;
  const gardenUrl = (id) => (root.dataset.gardenUrl || "/g/{id}").replace("{id}", encodeURIComponent(id));

  // ------------------------------------------------------------------ helpers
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
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const mix = (a, b, t) => "#" + rgb(a).map((v, i) => clamp(Math.round(v + (rgb(b)[i] - v) * t), 0, 255).toString(16).padStart(2, "0")).join("");
  function prng(seed) {
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = Math.imul(a ^ (a >>> 15), a | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const hash = (s) => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };
  const fmtPct = (v) => v == null ? "—" : `${v < 10 ? v.toFixed(1) : Math.round(v)}%`;
  const fmtTime = (s) => new Date(s * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  function fmtAgo(s) {
    const m = Math.max(0, (Date.now() / 1000 - s) / 60);
    if (m < 60) return `${Math.max(1, Math.round(m))} min`;
    if (m < 48 * 60) return `${Math.round(m / 60)} h`;
    return `${Math.round(m / 1440)} days`;
  }

  // Sun elevation in degrees (good to a degree or two: enough to tell day, dusk and night).
  function sunElevation(ms, lat, lon) {
    const RAD = Math.PI / 180, d = ms / 86400000 - 10957.5;
    const g = (357.529 + 0.98560028 * d) * RAD, q = 280.459 + 0.98564736 * d;
    const L = (q + 1.915 * Math.sin(g) + 0.020 * Math.sin(2 * g)) * RAD, e = (23.439 - 0.00000036 * d) * RAD;
    const ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L)) / RAD, dec = Math.asin(Math.sin(e) * Math.sin(L));
    const ha = ((18.697374558 + 24.06570982441908 * d) % 24) * 15 + lon - ra;
    return Math.asin(Math.sin(lat * RAD) * Math.sin(dec) + Math.cos(lat * RAD) * Math.cos(dec) * Math.cos(ha * RAD)) / RAD;
  }

  // ------------------------------------------------------------------ how much a garden needs you
  function plantsOf(g) { return (g.beds || []).flatMap((b) => b.plants); }
  function assess(entry) {
    const g = entry.garden || {}, h = g.host || {}, why = [];
    let score = 0;
    if (!entry.reachable) {
      return { score: 1000, tone: "bad", label: "Not answering",
        why: [entry.since ? `${entry.error || "no answer"} · for ${fmtAgo(entry.since)}` : (entry.error || "no answer")] };
    }
    if (!g.available) return { score: 900, tone: "muted", label: "No data", why: ["the data source does not answer"] };
    const ps = plantsOf(g);
    const wilted = ps.filter((p) => p.status === "wilted").length, sick = ps.filter((p) => p.status === "sick").length;
    const down = g.sites ? g.sites.total - g.sites.up : 0;
    if (wilted) { score += 100 * wilted; why.push(`${wilted} stopped unexpectedly`); }
    if (sick) { score += 80 * sick; why.push(`${sick} unhealthy`); }
    if (down) { score += 90 * down; why.push(`${down} site${down === 1 ? "" : "s"} down`); }
    const certs = (g.sites && g.sites.cert_warn) || 0;
    if (certs) { score += 15 * certs; why.push(`${certs} certificate${certs === 1 ? "" : "s"} expiring`); }
    if (h.disk >= 90) { score += 60; why.push(`disk ${fmtPct(h.disk)}`); } else if (h.disk >= 80) { score += 20; why.push(`disk ${fmtPct(h.disk)}`); }
    if (h.ram >= 90) { score += 30; why.push(`memory ${fmtPct(h.ram)}`); }
    if (g.weather === "stormy") { score += 30; why.push("CPU storm"); }
    const u = g.updates;
    if (u && u.security) { score += 10; why.push(`${u.security} security update${u.security === 1 ? "" : "s"}`); }
    if (u && u.reboot_required) { score += 5; why.push(`reboot waiting${u.reboot_days != null ? ` ${u.reboot_days_capped ? "30+" : u.reboot_days} d` : ""}`); }
    const tone = score >= 80 ? "bad" : (score >= 10 ? "warn" : "ok");
    return { score, tone, label: { bad: "Needs you", warn: "Have a look", ok: "All fine" }[tone], why };
  }

  // ------------------------------------------------------------------ the thumbnail
  const PETALS = ["#e84a5f", "#ff9f1c", "#ffd23f", "#c77dff", "#4cc9f0", "#ff70a6", "#ecebe4", "#ff6b35"];
  // the same species as in the full garden (terrarium.js), each with one colour and one height
  const SPECIES = ["daisy", "tulip", "sunflower", "rose", "lavender", "bush", "cactus"];
  const LOOK = { daisy: ["#ffffff", 9], tulip: ["#e63946", 11], sunflower: ["#ffd23f", 16], rose: ["#f2649a", 12],
    lavender: ["#a77be8", 11], bush: ["#7eb3f2", 0], cactus: ["#f05bc4", 9] };
  function px(g, x, y, c, w = 1, h = 1) { g.fillStyle = c; g.fillRect(Math.round(x), Math.round(y), w, h); }

  function thumb(cv, entry) {
    const g = cv.getContext("2d"), G = entry.garden || {}, host = G.host || {};
    const loc = G.location || {}, lat = typeof loc.lat === "number" ? loc.lat : 45;
    const lon = typeof loc.lon === "number" ? loc.lon : -new Date().getTimezoneOffset() / 4;
    const elev = sunElevation(Date.now(), lat, lon);
    const day = clamp((elev + 4) / 16, 0, 1), dusk = clamp(1 - Math.abs(elev - 1) / 10, 0, 1);
    const wx = G.weather || "unknown", over = { cloudy: .3, rainy: .6, stormy: .8 }[wx] || 0;
    const r = prng(hash(entry.id || "x"));
    const night = 1 - day;
    // sky in dithered-looking bands
    const top = mix(mix("#070b1f", "#3f8fd8", day), "#4a5260", over * day * .9);
    let bot = mix(mix("#18214a", "#bfe6f7", day), "#8d95a0", over * day * .8);
    if (dusk > 0) bot = mix(bot, "#ff9a62", dusk * .7);
    for (let i = 0; i < 9; i++) px(g, 0, i * 6, mix(top, bot, i / 8), TW, 6);
    if (night > .5) for (let i = 0; i < 14; i++) px(g, r() * TW, r() * 40, "#e8ecff");
    // sun or moon
    if (elev > -2) { px(g, 128, 9, over > .5 ? "#e8e2b8" : "#fff4a8", 7, 7); px(g, 127, 10, "#ffe27a", 9, 5); px(g, 129, 8, "#ffe27a", 5, 9); }
    else { px(g, 130, 9, "#e9e6d4", 5, 5); px(g, 132, 9, mix(top, "#000000", .1), 3, 3); }
    // clouds and rain
    const clouds = { breezy: 1, cloudy: 3, rainy: 4, stormy: 5 }[wx] || 0;
    const cloud = mix(mix("#ffffff", "#6d7484", over), "#2a3150", night * .8);
    for (let i = 0; i < clouds; i++) {
      const x = 8 + r() * 120, y = 6 + r() * 22;
      px(g, x, y, cloud, 18, 4); px(g, x + 4, y - 3, cloud, 9, 3);
    }
    if (wx === "rainy" || wx === "stormy") for (let i = 0; i < 40; i++) px(g, r() * TW, 10 + r() * 70, "#9fb7d6", 1, 3);
    // land
    const shade = (c) => mix(c, "#0c1a24", night * .65);
    px(g, 0, 50, shade("#7fb069"), TW, 6);
    for (let x = 0; x < TW; x += 8) px(g, x, 47 + Math.round(2 * Math.sin(x / 19 + 1)), shade("#6aa84f"), 8, 4);
    px(g, 0, 56, shade("#4f9a3f"), TW, TH - 56);
    px(g, 0, 84, shade("#c8b48a"), TW, 3);                                   // the path
    if (host.ram >= 75) for (let i = 0; i < 4; i++) px(g, r() * 120, 58 + r() * 20, "rgba(235,240,245,.35)", 30, 3);
    // pond = disk
    const disk = host.disk;
    if (disk != null) {
      const rim = shade("#8a8f8f"), mud = shade("#3b2c1e"), wet = shade("#4a90d0");
      px(g, 127, 65, rim, 26, 1); px(g, 124, 66, rim, 32, 15); px(g, 127, 81, rim, 26, 1);
      px(g, 126, 67, mud, 28, 13);
      const water = Math.round(clamp(disk, 0, 100) / 100 * 12);
      px(g, 126, 80 - water, wet, 28, water);
      if (water > 2) px(g, 130, 80 - water, shade("#9fd0f5"), 6, 1);
      if (disk >= 80) { px(g, 120, 81, wet, 8, 2); px(g, 152, 81, wet, 6, 2); }
    }
    // beds and plants
    const beds = G.beds || [], total = beds.reduce((n, b) => n + b.plants.length, 0);
    if (total) {
      const gap = 3, span = 112 - gap * (beds.length - 1), step = clamp(span / total, 2, 9);
      let x = 4 + Math.max(0, (span - step * total) / 2);
      for (const b of beds) {
        const x0 = x;
        for (const p of b.plants) {
          const kind = SPECIES[p.seed % SPECIES.length], [petal, tall] = LOOK[kind];
          const cx = Math.round(x + step / 2), hgt = tall, top = 72 - hgt;
          const green = shade(p.status === "sick" ? "#9aa05a" : (p.status === "wilted" ? "#7a4a22" : "#3f8f3a"));
          const bloom = p.status === "blooming" || p.status === "sick";
          const col = p.status === "sick" ? "#a59f8a" : (p.status === "dormant" ? "#d8d4c0" : petal);
          if (kind === "bush") {
            px(g, cx - 3, 67, green, 7, 5); px(g, cx - 2, 66, green, 5, 1);
            if (bloom) { px(g, cx - 2, 67, shade(col), 2, 2); px(g, cx + 1, 68, shade(col), 2, 2); }
          } else if (kind === "cactus") {
            px(g, cx, top, green, 2, hgt); px(g, cx - 2, top + 3, green, 1, 3); px(g, cx + 3, top + 4, green, 1, 3);
            if (bloom) px(g, cx, top - 1, shade(col), 2, 1);
          } else if (p.status === "wilted") {
            const half = Math.round(hgt / 2);
            px(g, cx, 72 - half, green, 1, half); px(g, cx + 1, 72 - half, green, 2, 1); px(g, cx + 2, 73 - half, shade("#5a3518"), 3, 2);
          } else {
            px(g, cx, top, green, 1, hgt);
            px(g, cx - 2, 72 - Math.round(hgt * .4), shade("#6cc24f"), 2, 1); px(g, cx + 1, 72 - Math.round(hgt * .6), shade("#6cc24f"), 2, 1);
            if (kind === "lavender") px(g, cx - 1, top - 1, shade(bloom ? col : "#8fbf6a"), 2, 4);
            else if (bloom) {                                                      // a little open flower
              px(g, cx - 1, top - 3, shade(col), 3, 1); px(g, cx - 2, top - 2, shade(col), 5, 2); px(g, cx - 1, top, shade(col), 3, 1);
              px(g, cx, top - 2, shade(kind === "sunflower" ? "#5a3518" : (kind === "daisy" ? "#ffd23f" : mix(col, "#000000", .3))), 1, 2);
            } else {                                                              // a closed bud
              px(g, cx - 1, top - 3, shade(p.status === "dormant" ? col : mix(col, "#2d6a2f", .35)), 3, 3);
              px(g, cx - 1, top - 1, shade("#2d6a2f"), 3, 1);
            }
          }
          if (p.status === "sick") { px(g, cx + 2, top - 6, "#ffcc33", 1, 3); px(g, cx + 2, top - 2, "#ffcc33"); }
          x += step;
        }
        px(g, x0 - 1, 72, shade("#7a4a22"), x - x0 + 2, 4);
        px(g, x0 - 1, 72, shade("#9c6a3a"), x - x0 + 2, 1);
        x += gap;
      }
    }
    // reboot sign, weeds, butterflies
    const u = G.updates;
    if (u && u.reboot_required) { px(g, 116, 62, "#5e3a1e", 1, 12); px(g, 112, 58, "#d9b47c", 10, 6); px(g, 113, 60, "#8a1f12", 8, 1); }
    if (u) {
      const n = Math.min(12, (u.weeds || 0) + (u.thistles || 0));
      for (let i = 0; i < n; i++) {
        const wx2 = 6 + r() * 108;
        px(g, wx2, 80, shade("#3d6b2a"), 1, 3); px(g, wx2 + 1, 81, shade("#3d6b2a"), 1, 2);
        if (i < (u.thistles || 0)) px(g, wx2, 79, "#9b5de5");
      }
    }
    const s = G.sites;
    if (s) {
      for (let i = 0; i < s.up; i++) px(g, 10 + r() * 140, 28 + r() * 26, night > .5 ? "#d7ff6b" : PETALS[(i * 3 + 1) % 8], 2, 2);
      for (let i = 0; i < s.total - s.up; i++) px(g, 20 + i * 14 + r() * 6, 85, "#9a9a9a", 3, 1);
    }
    // a server that does not answer: the glass is fogged
    if (!entry.reachable || !G.available) {
      px(g, 0, 0, "rgba(130,134,145,.72)", TW, TH);
      for (let y = 4; y < TH; y += 7) for (let x = (y * 3) % 11; x < TW; x += 22) px(g, x, y, "rgba(255,255,255,.35)", 9, 1);
    }
  }

  // ------------------------------------------------------------------ cards
  function stat(label, value, tone) {
    const d = el("span", `tr-gh-stat tr-${tone || "plain"}`);
    d.append(el("span", "tr-gh-stat-k", tr(label)), el("span", "tr-gh-stat-v", value));
    return d;
  }
  const tone3 = (v, warn, bad) => v == null ? "plain" : (v >= bad ? "bad" : (v >= warn ? "warn" : "plain"));

  function card(entry, a) {
    const g = entry.garden || {}, h = g.host || {};
    const link = el("a", `tr-gh-card tr-gh-${a.tone}`);
    link.href = gardenUrl(entry.id) + location.hash;                        // the token and the kiosk options too
    const cv = el("canvas", "tr-gh-thumb");
    cv.width = TW; cv.height = TH;
    cv.setAttribute("role", "img");
    cv.setAttribute("aria-label", `${entry.name}: ${tr(a.label)}${a.why.length ? ", " + a.why.map(tr).join(", ") : ""}`);
    thumb(cv, entry);
    const body = el("div", "tr-gh-body");
    const head = el("div", "tr-gh-head");
    head.append(el("span", "tr-gh-name", entry.name), el("span", `tr-pill tr-${a.tone}`, tr(a.label)));
    const kind = { proxmox: "Proxmox node", remote: "remote", local: "this server" }[entry.kind] || entry.kind;
    body.append(head, el("p", "tr-gh-why", a.why.length ? a.why.map(tr).join(" · ") : tr("Everything is growing.")));
    if (g.available) {
      const stats = el("div", "tr-gh-stats");
      const ps = plantsOf(g);
      const pve = g.sources && g.sources.containers === "proxmox";
      if (g.host) {
        stats.append(stat("CPU", fmtPct(h.cpu), g.weather === "stormy" ? "bad" : tone3(h.cpu, 50, 85)),
          stat("RAM", fmtPct(h.ram), tone3(h.ram, 75, 90)), stat("Disk", fmtPct(h.disk), tone3(h.disk, 80, 90)));
      }
      if (g.beds) stats.append(stat(pve ? "Guests" : "Plants", String(ps.length), ps.some((p) => p.status === "wilted" || p.status === "sick") ? "warn" : "plain"));
      if (g.sites) stats.append(stat("Sites", `${g.sites.up}/${g.sites.total}`, g.sites.up < g.sites.total ? "bad" : "plain"));
      if (g.updates) stats.append(stat("Updates", String(g.updates.pending), g.updates.security ? "warn" : "plain"));
      body.append(stats);
    }
    body.append(el("p", "tr-gh-kind", tr(entry.reachable && g.generated_at ? `${kind} · updated ${fmtTime(g.generated_at)}` : kind)));
    link.append(cv, body);
    return link;
  }

  // ------------------------------------------------------------------ page
  const summary = el("p", "tr-gh-summary", "");
  const grid = el("div", "tr-gh-grid");
  const alertBox = el("p", "tr-alert");
  alertBox.hidden = true;
  kids(root, summary, grid, alertBox);
  let stopped = false, cycling = null;
  if (KIOSK && navigator.wakeLock) navigator.wakeLock.request("screen").catch(() => {});
  if (KIOSK) setTimeout(() => location.reload(), 6 * 3600 * 1000);

  function render(data) {
    const items = (data.gardens || []).map((e) => ({ e, a: assess(e) }));
    items.sort((x, y) => y.a.score - x.a.score || x.e.name.localeCompare(y.e.name));
    kids(grid, ...items.map(({ e, a }) => card(e, a)));
    if (KIOSK && CYCLE >= 10 && !cycling && items.length) {       // then every garden in turn, and back here
      cycling = setTimeout(() => { location.href = gardenUrl(data.gardens[0].id) + location.hash; }, CYCLE * 1000);
    }
    const need = items.filter((i) => i.a.tone === "bad").length, look = items.filter((i) => i.a.tone === "warn").length;
    const parts = [`${items.length} garden${items.length === 1 ? "" : "s"}`];
    if (need) parts.push(`${need} need${need === 1 ? "s" : ""} you`);
    if (look) parts.push(`${look} worth a look`);
    if (!need && !look) parts.push("all fine");
    parts.push(`updated ${fmtTime(data.generated_at || Date.now() / 1000)}`);
    summary.textContent = parts.map(tr).join(" · ");
    if (!KEEP_TITLE) document.title = tr(need ? `(${need}) Greenhouse · Terrarium` : "Greenhouse · Terrarium");
  }

  async function load() {
    if (stopped || document.hidden) return;
    try {
      const r = await fetch(root.dataset.url, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json", ...AUTH } });
      const json = (r.headers.get("content-type") || "").includes("application/json");
      if (r.status === 401 || r.status === 403 || !json) {
        stopped = true;
        const body = json ? await r.json().catch(() => ({})) : {};
        alertBox.textContent = tr(body.error === "token"
          ? (TOKEN ? "The token in the address is not the right one." : "This Terrarium is protected: open it with #token=… at the end of the address.")
          : "Session expired: reload the page.");
        alertBox.hidden = false;
        return;
      }
      if (!r.ok) throw new Error(String(r.status));
      const data = await r.json();
      if (I18N && data.lang) { tr = I18N.make(I18N.pick(data.lang)); I18N.page(tr); document.documentElement.lang = I18N.pick(data.lang); fsBtn.title = tr(fsBtn.textContent === "✕" ? "Exit full screen" : "Full screen"); fsBtn.setAttribute("aria-label", fsBtn.title); }
      render(data);
      alertBox.hidden = true;
    } catch (e) {
      alertBox.textContent = tr("Refresh failed: retrying in a minute.");
      alertBox.hidden = false;
    }
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
  load();
  setInterval(load, 60000);
})();
