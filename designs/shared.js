/* Shared by index.html and menubar.html: themes, the looping demo call, and the wave styles. */
const SANS = '-apple-system, "SF Pro Text", "Segoe UI", system-ui, sans-serif';
const ROUND = '"SF Pro Rounded", ui-rounded, "Nunito", ' + SANS;
const SERIF = '"Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif';
const MONO = '"SF Mono", ui-monospace, Menlo, Consolas, monospace';
const base = { font: SANS, head: SANS, track: "-0.02em", case: "none", r: "8px", rb: "14px", rc: "12px", rp: "999px", bw: "1px", ok: "#4fd08a", bad: "#ff7d6e" };
const THEMES = {
  midnight: { bg: "#0a0c11", panel: "#12151d", ink: "#eef0f5", muted: "#8b91a1", line: "#242938", a: "#8ea2ff", a2: "#c08bff", t: "#3fe0b8", t2: "#7fd3ff", abg: "#1a2040", tbg: "#10302b", warn: "#f5b950", warnbg: "#33270e", stage: "radial-gradient(120% 140% at 50% 0%, #161b2c 0%, #0a0c11 62%)" },
  paper: { bg: "#f6f3ec", panel: "#fffdf8", ink: "#1d1b17", muted: "#77705f", line: "#e2dccd", a: "#3f5be0", a2: "#8a4fe0", t: "#0b8f72", t2: "#1c86c9", abg: "#e8ecff", tbg: "#dcf3ec", warn: "#a96200", warnbg: "#fff1d2", stage: "linear-gradient(#fffdf8, #f0ebdf)", head: SERIF, ok: "#17854a", bad: "#c0392b" },
  terminal: { bg: "#030605", panel: "#07100c", ink: "#b6ffcf", muted: "#4f8f68", line: "#123222", a: "#39ff88", a2: "#9dffbf", t: "#ffd866", t2: "#ffb347", abg: "#08170f", tbg: "#17140a", warn: "#ffd866", warnbg: "#1a1708", stage: "#030605", font: MONO, head: MONO, track: "0", r: "2px", rb: "2px", rc: "2px", rp: "2px", script: true, ok: "#39ff88" },
  amber: { bg: "#0b0703", panel: "#150d05", ink: "#ffcf87", muted: "#9c7440", line: "#3a2610", a: "#ffb000", a2: "#ffd27a", t: "#ff6a3d", t2: "#ff9d7a", abg: "#1b1207", tbg: "#1f0f08", warn: "#fff0a8", warnbg: "#241a08", stage: "radial-gradient(90% 120% at 50% 50%, #1c1206 0%, #0b0703 75%)", font: MONO, head: MONO, track: "0.02em", case: "uppercase", r: "0", rb: "0", rc: "0", rp: "0", script: true, ok: "#ffb000" },
  ink: { bg: "#ffffff", panel: "#ffffff", ink: "#000000", muted: "#555555", line: "#000000", a: "#000000", a2: "#555555", t: "#e5002b", t2: "#ff5a76", abg: "#f1f1f1", tbg: "#ffe9ed", warn: "#e5002b", warnbg: "#fff3f5", stage: "#ffffff", head: '"Helvetica Neue", Helvetica, Arial, sans-serif', track: "-0.04em", case: "uppercase", r: "0", rb: "0", rc: "0", rp: "0", bw: "2px", ok: "#000000", bad: "#e5002b" },
  neon: { bg: "#0d0420", panel: "#170a33", ink: "#f6ecff", muted: "#9a86c2", line: "#33205e", a: "#ff3df2", a2: "#ff9af8", t: "#2ef5ff", t2: "#8dfbff", abg: "#2a0c45", tbg: "#07304a", warn: "#ffe14a", warnbg: "#33290a", stage: "radial-gradient(110% 130% at 50% 100%, #3a0e63 0%, #0d0420 65%)", rb: "18px", rc: "16px" },
  ocean: { bg: "#041523", panel: "#082234", ink: "#e6f4ff", muted: "#7fa3bd", line: "#12384f", a: "#59c2ff", a2: "#a6e1ff", t: "#3ff0c9", t2: "#b5ffe9", abg: "#0b3552", tbg: "#073b38", warn: "#ffd27a", warnbg: "#2c2610", stage: "linear-gradient(180deg, #0a2c44 0%, #041523 80%)", rb: "18px" },
  sunset: { bg: "#180b12", panel: "#24101a", ink: "#ffeee6", muted: "#b58a8a", line: "#40202b", a: "#ff8a4c", a2: "#ffc46b", t: "#ff5c9a", t2: "#ffa3c7", abg: "#3a1a14", tbg: "#3d1226", warn: "#ffe08a", warnbg: "#332410", stage: "linear-gradient(180deg, #4a1930 0%, #180b12 78%)", rb: "16px" },
  frost: { bg: "#eaf0f6", panel: "#ffffff", ink: "#14202e", muted: "#6c7f93", line: "#d3deea", a: "#2f6fed", a2: "#7aa7ff", t: "#12a594", t2: "#6fd6c7", abg: "#e1ebff", tbg: "#dcf5f1", warn: "#b86a00", warnbg: "#fff3da", stage: "linear-gradient(135deg, #ffffff 0%, #dfe9f5 100%)", font: ROUND, head: ROUND, rb: "20px", rc: "18px", r: "12px", ok: "#17854a", bad: "#c0392b" },
  forest: { bg: "#0b130d", panel: "#122017", ink: "#ecf5e6", muted: "#8aa087", line: "#23372a", a: "#b7f36b", a2: "#e3ffb0", t: "#f0c987", t2: "#ffe7bd", abg: "#1b3018", tbg: "#30281a", warn: "#ffd97a", warnbg: "#2d2710", stage: "radial-gradient(120% 120% at 20% 0%, #1b3a22 0%, #0b130d 70%)" },
  newsprint: { bg: "#f3ecdd", panel: "#faf5ea", ink: "#1a1612", muted: "#6e6557", line: "#c9bea8", a: "#1a1612", a2: "#5b5347", t: "#b3261e", t2: "#de6a5f", abg: "#e9e0cc", tbg: "#f6ddd9", warn: "#b3261e", warnbg: "#f8e6df", stage: "#f3ecdd", font: SERIF, head: SERIF, track: "-0.01em", r: "2px", rb: "2px", rc: "2px", rp: "2px", script: true, ok: "#3d6b2f", bad: "#b3261e" },
  graphite: { bg: "#17181a", panel: "#1f2023", ink: "#f2f2f2", muted: "#9a9b9f", line: "#303236", a: "#f2f2f2", a2: "#a9abb0", t: "#ffd60a", t2: "#ffe873", abg: "#2a2b2f", tbg: "#33300f", warn: "#ffd60a", warnbg: "#2c2a12", stage: "#17181a", r: "6px", rb: "8px", rc: "8px" },
  candy: { bg: "#fff5f8", panel: "#ffffff", ink: "#35202b", muted: "#9a7f8b", line: "#f6dbe5", a: "#ff5fa2", a2: "#ffa6cc", t: "#22b8a6", t2: "#8fe3d8", abg: "#ffe3ef", tbg: "#daf6f2", warn: "#c97a00", warnbg: "#fff2d6", stage: "linear-gradient(135deg, #fff0f6 0%, #eafaf7 100%)", font: ROUND, head: ROUND, rb: "22px", rc: "20px", r: "14px", ok: "#1f9d6b", bad: "#e0456b" },
  mocha: { bg: "#17110d", panel: "#221912", ink: "#f6e9da", muted: "#a58f79", line: "#3a2b1f", a: "#e8b27a", a2: "#f7d8b2", t: "#9ad1c0", t2: "#cdebe2", abg: "#33241a", tbg: "#1d2f2b", warn: "#ffd98a", warnbg: "#30260f", stage: "radial-gradient(100% 130% at 50% 0%, #33241a 0%, #17110d 70%)", head: SERIF, rb: "12px" },
};
const WAVE_NAMES = { strands: "flowing lines", bars: "mirrored bars", history: "scrolling history", orb: "glowing orb", ring: "ring", dots: "dots", scope: "scope line", aurora: "filled ribbons", lanes: "two lanes", blocks: "pixel blocks" };
const LAYOUT_NAMES = { top: "wave on top", split: "side by side", bottom: "wave at the bottom", cards: "cards", immersive: "full-bleed", focus: "focus" };
const D = (name, theme, layout, wave) => ({ name, theme, layout, wave });
const DESIGNS = [
  D("Midnight Flow", "midnight", "top", "strands"), D("Midnight Bars", "midnight", "top", "bars"), D("Midnight Orb", "midnight", "focus", "orb"),
  D("Midnight Studio", "midnight", "split", "history"), D("Midnight Aurora", "midnight", "immersive", "aurora"), D("Midnight Cards", "midnight", "cards", "lanes"),
  D("Paper Ribbon", "paper", "top", "aurora"), D("Paper Ledger", "paper", "bottom", "history"), D("Paper Split", "paper", "split", "bars"), D("Paper Quiet", "paper", "focus", "ring"),
  D("Terminal Scope", "terminal", "top", "scope"), D("Terminal Blocks", "terminal", "split", "blocks"), D("Terminal Tape", "terminal", "bottom", "history"), D("Terminal Core", "terminal", "focus", "ring"),
  D("Amber CRT", "amber", "top", "scope"), D("Amber Console", "amber", "cards", "blocks"), D("Amber Monitor", "amber", "immersive", "scope"),
  D("Ink Poster", "ink", "top", "bars"), D("Ink Swiss", "ink", "split", "lanes"), D("Ink Signal", "ink", "bottom", "scope"), D("Ink Dot", "ink", "focus", "dots"),
  D("Neon Pulse", "neon", "immersive", "bars"), D("Neon Orb", "neon", "focus", "orb"), D("Neon Arcade", "neon", "top", "blocks"), D("Neon Halo", "neon", "split", "ring"),
  D("Ocean Swell", "ocean", "immersive", "strands"), D("Ocean Depth", "ocean", "top", "aurora"), D("Ocean Sonar", "ocean", "focus", "ring"), D("Ocean Deck", "ocean", "cards", "history"),
  D("Sunset Ribbon", "sunset", "immersive", "aurora"), D("Sunset Glow", "sunset", "focus", "orb"), D("Sunset Radio", "sunset", "bottom", "bars"), D("Sunset Lines", "sunset", "split", "strands"),
  D("Frost Glass", "frost", "cards", "strands"), D("Frost Pebble", "frost", "focus", "dots"), D("Frost Calm", "frost", "top", "aurora"), D("Frost Desk", "frost", "split", "lanes"),
  D("Forest Canopy", "forest", "immersive", "strands"), D("Forest Rings", "forest", "split", "ring"), D("Forest Trail", "forest", "bottom", "dots"),
  D("Newsprint Wire", "newsprint", "top", "scope"), D("Newsprint Column", "newsprint", "split", "history"), D("Newsprint Bulletin", "newsprint", "bottom", "bars"),
  D("Graphite Meter", "graphite", "top", "lanes"), D("Graphite Studio", "graphite", "cards", "bars"), D("Graphite Focus", "graphite", "focus", "dots"), D("Graphite Tape", "graphite", "bottom", "history"),
  D("Candy Bubble", "candy", "focus", "orb"), D("Candy Pop", "candy", "cards", "dots"), D("Mocha Lounge", "mocha", "top", "strands"),
];

/* ---------------------------------------------------------------- the demo call */
const LINES = [
  ["a", "Hi, this is an AI assistant calling on behalf of Alex."],
  ["t", "Thanks for calling. How can I help today?"],
  ["a", "He was charged twice for last month. Could you refund the extra charge?"],
  ["t", "I can. I just need the last four digits of the card on file."],
  ["a", "One moment while I check on that."],
  ["a", "Thanks for holding. He'd rather confirm that himself, so I'll bring him on the line."],
];
// each step: [seconds, who is audible, line index or -1, label]
const STEPS = [[3.2, "a", 0], [0.5, "", -1], [2.6, "t", 1], [0.6, "th", -1], [4.2, "a", 2], [0.5, "", -1], [3.2, "t", 3], [0.6, "th", -1], [2.0, "a", 4], [4.2, "w", -1], [4.4, "a", 5], [1.2, "", -1]];
const TOTAL = STEPS.reduce((s, x) => s + x[0], 0);
const demo = { step: 0, frac: 0, a: 0, t: 0, phase: 0, hist: Array.from({ length: 150 }, (_, i) => { const v = 0.25 + 0.5 * Math.abs(Math.sin(i * 0.9)) * Math.abs(Math.sin(i * 0.13)); return Math.floor(i / 34) % 2 ? [0, v] : [v, 0]; }), lastHist: 0, deciding: false, picked: false, key: "" };
function advance(now) {
  let t = (now / 1000) % TOTAL, i = 0;
  while (t > STEPS[i][0]) { t -= STEPS[i][0]; i++; }
  const [dur, who] = STEPS[i]; demo.step = i; demo.frac = t / dur; demo.phase = now / 1000;
  const p = demo.phase, env = 0.3 + 0.55 * Math.abs(Math.sin(p * 9.1)) * (0.62 + 0.38 * Math.sin(p * 3.3 + 1)) + 0.12 * Math.sin(p * 23);
  const ta = who === "a" ? Math.max(0, env) : 0, tt = who === "t" ? Math.max(0, env * 0.95) : 0;
  demo.a += (ta - demo.a) * (ta > demo.a ? 0.5 : 0.16); demo.t += (tt - demo.t) * (tt > demo.t ? 0.5 : 0.16);
  demo.deciding = who === "w"; demo.picked = who === "w" && demo.frac > 0.78;
  if (now - demo.lastHist > 60) { demo.lastHist = now; demo.hist.push([demo.a, demo.t]); if (demo.hist.length > 150) demo.hist.shift(); }
  const typed = who === "a" ? Math.floor(Math.min(1, demo.frac * 1.25) * LINES[STEPS[i][2]][1].length / 3) : 0;
  demo.key = i + ":" + typed + ":" + (demo.picked ? 1 : 0);
}
function transcriptFor() {
  const out = []; let shown = 0;
  for (let i = 0; i <= demo.step; i++) {
    const [, who, li] = STEPS[i]; if (li < 0) continue;
    const done = i < demo.step, text = LINES[li][1];
    if (who === "t") { if (done) out.push(["t", text, false]); }
    else out.push(["a", done ? text : text.slice(0, Math.ceil(Math.min(1, demo.frac * 1.25) * text.length)), !done]);
    shown++;
  }
  if (demo.step >= 9) out.splice(out.length - (demo.step > 9 ? 1 : 0), 0, ["s", demo.step > 9 || demo.picked ? "You answered: I'll take the call" : "The agent is asking you a question", false]);
  return out.slice(-5);
}
function speakerFor() {
  const who = STEPS[demo.step][1];
  return who === "a" ? ["a", "Marco", " is speaking"] : who === "t" ? ["t", "Acme Internet", " is speaking"] : who === "w" ? ["w", "Waiting on your decision", ""] : who === "th" ? ["", "", "Thinking"] : ["", "", "Listening"];
}

/* ---------------------------------------------------------------- wave styles */
const N = (i, t, s) => 0.55 + 0.45 * Math.sin(i * 1.7 + t * (s || 8)) * Math.sin(i * 0.37 + t * 3.1);
function rr(g, x, y, w, h, r) { r = Math.min(r, Math.abs(w) / 2, Math.abs(h) / 2); g.beginPath(); g.roundRect ? g.roundRect(x, y, w, h, r) : g.rect(x, y, w, h); g.fill(); }
const WAVES = {
  strands(g, w, h, c, o) {
    const mid = h * o.mid;
    for (const [lv, a, b, sh] of [[demo.t, c.t, c.t2, 1.7], [demo.a, c.a, c.a2, 0]]) {
      const amp = (0.012 + lv * 0.34) * h;
      for (const [k, col, f, sp, lw, al, off] of [[1, a, 1.35, 3.1, 2.6, 0.95, 0], [0.72, b, 2.1, -2.3, 1.8, 0.6, 1.1], [0.45, a, 3.2, 4.2, 1.2, 0.38, 2.4]]) {
        g.beginPath();
        for (let x = 0; x <= w; x += 5) { const u = x / w, e = Math.pow(Math.sin(Math.PI * u), 1.6); const y = mid + (Math.sin(u * f * 6.283 + demo.phase * sp + sh + off) + 0.28 * Math.sin(u * f * 17 - demo.phase * sp * 1.3)) * amp * k * e; x ? g.lineTo(x, y) : g.moveTo(x, y); }
        g.strokeStyle = col; g.lineWidth = lw; g.globalAlpha = al; g.stroke();
      }
    }
  },
  bars(g, w, h, c, o) {
    const n = 56, mid = h * o.mid, bw = w / n * 0.56, lead = demo.a >= demo.t ? "a" : "t", lv = Math.max(demo.a, demo.t);
    for (let i = 0; i < n; i++) { const e = Math.pow(Math.sin(Math.PI * (i + 0.5) / n), 0.9), v = (0.02 + lv * N(i, demo.phase) * 0.42 * e) * h; g.globalAlpha = 0.35 + 0.65 * e; g.fillStyle = i % 2 ? c[lead] : c[lead + "2"]; rr(g, i * w / n + (w / n - bw) / 2, mid - v, bw, v * 2, o.sharp ? 0 : bw / 2); }
  },
  history(g, w, h, c, o) {
    const n = 110, mid = h * o.mid, step = w / n, H = demo.hist;
    for (let i = 0; i < n; i++) { const s = H[H.length - n + i]; if (!s) continue; const lead = s[0] >= s[1] ? "a" : "t", v = (0.015 + Math.max(s[0], s[1]) * 0.4 * (0.75 + 0.25 * Math.sin(i * 2.3))) * h; g.globalAlpha = 0.25 + 0.75 * i / n; g.fillStyle = c[lead]; rr(g, i * step + step * 0.2, mid - v, step * 0.6, v * 2, o.sharp ? 0 : 2); }
    g.globalAlpha = 1; g.fillStyle = c.ink; g.fillRect(w - 2, mid - h * 0.4, 2, h * 0.8);
  },
  orb(g, w, h, c, o) {
    const cx = w / 2, cy = h * (o.mid + 0.02), R = Math.min(w, h) * 0.2;
    for (const [lv, col, col2, k] of [[demo.t, c.t, c.t2, 1.18], [demo.a, c.a, c.a2, 1]]) {
      const r = R * k * (0.82 + lv * 0.55), grad = g.createRadialGradient(cx, cy, r * 0.1, cx, cy, r * 1.9);
      grad.addColorStop(0, col); grad.addColorStop(0.45, col2 + "55"); grad.addColorStop(1, col2 + "00");
      g.globalAlpha = 0.25 + lv * 0.6; g.fillStyle = grad; g.beginPath(); g.arc(cx, cy, r * 1.9, 0, 6.283); g.fill();
      g.globalAlpha = 0.5 + lv * 0.5; g.beginPath();
      for (let i = 0; i <= 80; i++) { const th = i / 80 * 6.283, rad = r * (1 + lv * 0.16 * Math.sin(th * 3 + demo.phase * 4 + k) + lv * 0.08 * Math.sin(th * 7 - demo.phase * 6)); const x = cx + Math.cos(th) * rad, y = cy + Math.sin(th) * rad; i ? g.lineTo(x, y) : g.moveTo(x, y); }
      g.fillStyle = col; g.fill();
    }
  },
  ring(g, w, h, c, o) {
    const cx = w / 2, cy = h * (o.mid + 0.02), R = Math.min(w, h) * 0.2, n = 84;
    for (const [lv, col, base, len] of [[demo.a, c.a, R, 0.42], [demo.t, c.t, R * 0.72, -0.3]]) {
      g.strokeStyle = col; g.lineWidth = o.sharp ? 3 : 2.4; g.lineCap = o.sharp ? "butt" : "round";
      for (let i = 0; i < n; i++) { const th = i / n * 6.283 - 1.5708, v = (0.03 + lv * N(i, demo.phase, 6)) * R * len; g.globalAlpha = 0.45 + 0.55 * lv; g.beginPath(); g.moveTo(cx + Math.cos(th) * base, cy + Math.sin(th) * base); g.lineTo(cx + Math.cos(th) * (base + v), cy + Math.sin(th) * (base + v)); g.stroke(); }
    }
    g.lineCap = "butt";
  },
  dots(g, w, h, c, o) {
    const n = 34, gap = w / (n + 3);
    for (const [lv, col, y] of [[demo.a, c.a, h * (o.mid - 0.09)], [demo.t, c.t, h * (o.mid + 0.11)]]) {
      for (let i = 0; i < n; i++) { const e = Math.pow(Math.sin(Math.PI * (i + 0.5) / n), 0.8), r = 2.2 + lv * N(i, demo.phase, 7) * gap * 0.62 * e; g.globalAlpha = 0.3 + 0.7 * Math.min(1, lv * 1.6 + 0.12); g.fillStyle = col; if (o.sharp) g.fillRect(gap * (i + 2) - r, y - r, r * 2, r * 2); else { g.beginPath(); g.arc(gap * (i + 2), y, r, 0, 6.283); g.fill(); } }
    }
  },
  scope(g, w, h, c, o) {
    const mid = h * o.mid;
    g.globalAlpha = 0.5; g.strokeStyle = c.line; g.lineWidth = 1;
    for (let i = 1; i < 10; i++) { g.beginPath(); g.moveTo(i * w / 10, 0); g.lineTo(i * w / 10, h); g.stroke(); }
    for (let i = 1; i < 4; i++) { g.beginPath(); g.moveTo(0, i * h / 4); g.lineTo(w, i * h / 4); g.stroke(); }
    for (const [lv, col, f] of [[demo.t, c.t, 31], [demo.a, c.a, 23]]) {
      const amp = (0.006 + lv * 0.3) * h; g.beginPath();
      for (let x = 0; x <= w; x += 3) { const u = x / w, y = mid + (Math.sin(u * f + demo.phase * 14) * 0.6 + Math.sin(u * f * 2.9 - demo.phase * 21) * 0.3 + Math.sin(u * f * 7.1 + demo.phase * 33) * 0.14) * amp * Math.pow(Math.sin(Math.PI * u), 0.5); x ? g.lineTo(x, y) : g.moveTo(x, y); }
      g.globalAlpha = 1; g.strokeStyle = col; g.lineWidth = 2; g.shadowColor = col; g.shadowBlur = o.glow ? 12 : 0; g.stroke(); g.shadowBlur = 0;
    }
  },
  aurora(g, w, h, c, o) {
    const mid = h * o.mid;
    for (const [lv, col, col2, sh] of [[demo.t, c.t, c.t2, 2.1], [demo.a, c.a, c.a2, 0]]) {
      const amp = (0.02 + lv * 0.36) * h, grad = g.createLinearGradient(0, mid - amp, 0, mid + amp);
      grad.addColorStop(0, col2 + "00"); grad.addColorStop(0.5, col); grad.addColorStop(1, col2 + "00");
      g.beginPath();
      for (let x = 0; x <= w; x += 6) { const u = x / w, e = Math.pow(Math.sin(Math.PI * u), 1.3), y = mid - (0.55 + 0.45 * Math.sin(u * 5.2 + demo.phase * 2.2 + sh)) * amp * e; x ? g.lineTo(x, y) : g.moveTo(x, y); }
      for (let x = w; x >= 0; x -= 6) { const u = x / w, e = Math.pow(Math.sin(Math.PI * u), 1.3); g.lineTo(x, mid + (0.55 + 0.45 * Math.sin(u * 4.1 - demo.phase * 1.8 + sh)) * amp * e); }
      g.closePath(); g.globalAlpha = 0.3 + lv * 0.55; g.fillStyle = grad; g.fill();
    }
  },
  lanes(g, w, h, c, o) {
    const n = 64, bw = w / n;
    for (const [lv, col, y0, label] of [[demo.a, c.a, h * (o.mid - 0.02), "AGENT"], [demo.t, c.t, h * (o.mid + 0.3), "THEM"]]) {
      g.globalAlpha = 0.5; g.fillStyle = c.line; g.fillRect(0, y0, w, 1);
      for (let i = 0; i < n; i++) { const v = (0.01 + lv * N(i, demo.phase) * 0.26) * h; g.globalAlpha = 0.9; g.fillStyle = col; rr(g, i * bw + bw * 0.22, y0 - v, bw * 0.56, v, o.sharp ? 0 : 2); }
      g.globalAlpha = 0.7; g.fillStyle = c.muted; g.font = "600 10px " + o.font; g.fillText(label, 14, y0 + 14);
    }
  },
  blocks(g, w, h, c, o) {
    const cols = 40, rows = 9, cw = w / cols, ch = Math.min(cw, h * 0.62 / rows), y0 = h * (o.mid + 0.3), lead = demo.a >= demo.t ? "a" : "t", lv = Math.max(demo.a, demo.t);
    for (let i = 0; i < cols; i++) { const lit = Math.round(lv * N(i, demo.phase, 6) * rows * Math.pow(Math.sin(Math.PI * (i + 0.5) / cols), 0.6)); for (let r = 0; r < rows; r++) { g.globalAlpha = r < lit ? 1 : 0.1; g.fillStyle = r < lit ? (r > rows * 0.66 ? c[lead + "2"] : c[lead]) : c.muted; g.fillRect(i * cw + 2, y0 - (r + 1) * ch + 2, cw - 4, ch - 4); } }
  },
};

