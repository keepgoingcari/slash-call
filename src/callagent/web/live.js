/* Shared by the window and the menu bar panel: listening in to a call, and joining it from this Mac. */
const CallLive = (() => {
  const state = { listening: null, blocked: false, joined: null, joining: false, muted: false, error: "" };
  let onChange = () => {};
  const changed = () => onChange(state);
  async function post(path, body) {
    const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.detail || "Request failed");
    return data;
  }

  /* ---------------------------------------------------------- listen in */
  const ULAW = new Float32Array(256);
  for (let i = 0; i < 256; i++) { const u = ~i & 0xff; let s = (((u & 0x0f) << 3) + 0x84) << ((u >> 4) & 7); s -= 0x84; ULAW[i] = (u & 0x80 ? -s : s) / 32768; }
  let ctx = null, socket = null, clock = [0, 0];
  function stopListening() {
    if (socket) { socket.onclose = null; socket.close(); socket = null; }
    if (ctx) { ctx.close().catch(() => {}); ctx = null; }
    if (state.listening) { state.listening = null; state.blocked = false; changed(); }
  }
  /* Audio starts by itself once per call. Stopping it by hand keeps it stopped. */
  const auto = new Set();
  function autoListen(c, enabled) {
    if (!enabled || !c || c.simulate || c.status !== "in-progress" || c.owner_on || state.joined || state.joining || auto.has(c.id)) return;
    auto.add(c.id); listen(c.id);
  }
  function listen(callId) {
    stopListening();
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    clock = [0, 0];
    state.listening = callId;
    const mine = ctx;
    const start = () => { if (ctx !== mine || socket) return; state.blocked = false; connect(callId); changed(); };
    if (ctx.state === "running") start();
    else {
      // The browser holds sound back until you have clicked on the page once.
      state.blocked = true;
      const unlock = () => { if (ctx === mine) ctx.resume().then(start).catch(() => {}); };
      unlock(); document.addEventListener("pointerdown", unlock, { once: true }); document.addEventListener("keydown", unlock, { once: true });
    }
    changed();
  }
  function connect(callId) {
    socket = new WebSocket(`ws://${location.host}/ws/audio/${callId}`);
    socket.binaryType = "arraybuffer";
    socket.onmessage = (m) => {
      if (!ctx) return;
      const bytes = new Uint8Array(m.data), track = bytes[0], n = bytes.length - 1;
      if (n <= 0) return;
      const buffer = ctx.createBuffer(1, n, 8000), out = buffer.getChannelData(0);
      for (let i = 0; i < n; i++) out[i] = ULAW[bytes[i + 1]];
      const node = ctx.createBufferSource(); node.buffer = buffer; node.connect(ctx.destination);
      // A small cushion so frames that arrive unevenly still play back smoothly.
      const now = ctx.currentTime; if (clock[track] < now + 0.02 || clock[track] > now + 0.6) clock[track] = now + 0.09;
      node.start(clock[track]); clock[track] += n / 8000;
    };
    socket.onclose = () => { if (state.listening === callId) stopListening(); };
  }

  /* ---------------------------------------------------------- join from this Mac */
  let device = null, leg = null, waiting = null;
  function cleanup() {
    if (waiting) { clearTimeout(waiting); waiting = null; }
    if (device) { try { device.destroy(); } catch (e) { /* already gone */ } device = null; }
    leg = null; state.joined = null; state.joining = false; state.muted = false; changed();
  }
  function canJoin() { return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.RTCPeerConnection); }
  async function join(callId) {
    if (state.joining || state.joined) return;
    state.joining = true; state.error = ""; changed();
    try {
      if (!canJoin()) throw new Error("This window cannot use the microphone.");
      const mic = await navigator.mediaDevices.getUserMedia({ audio: true });   // ask for the microphone before the hand-off
      mic.getTracks().forEach((t) => t.stop());
      if (!window.Twilio) await new Promise((ok, bad) => { const s = document.createElement("script"); s.src = "/vendor/twilio-voice.js"; s.onload = ok; s.onerror = () => bad(new Error("Could not load the calling library.")); document.head.append(s); });
      const { token } = await (await fetch("/api/voice-token")).json().then((d) => { if (!d.token) throw new Error(d.detail || "No Twilio API key yet."); return d; });
      device = new Twilio.Device(token, { codecPreferences: ["opus", "pcmu"], logLevel: "error" });
      device.on("error", (e) => { state.error = e.message || String(e); changed(); });
      device.on("incoming", (call) => {
        if (waiting) { clearTimeout(waiting); waiting = null; }
        leg = call; call.accept();
        stopListening();                                     // the live call carries the audio now
        state.joined = callId; state.joining = false; changed();
        call.on("disconnect", cleanup); call.on("cancel", cleanup); call.on("reject", cleanup);
      });
      await device.register();
      await post(`/api/calls/${callId}/takeover`, { target: "mac" });
      waiting = setTimeout(() => { if (!state.joined) { state.error = "The call did not reach this Mac."; cleanup(); } }, 25000);
    } catch (e) {
      state.error = e && e.name === "NotAllowedError" ? "Microphone access was refused." : (e.message || String(e));
      cleanup();
      throw new Error(state.error);
    }
  }
  async function handBack() {
    if (!state.joined) return;
    await post(`/api/calls/${state.joined}/handback`);
    if (leg) leg.disconnect();
  }
  function toggleMute() { if (!leg) return; state.muted = !state.muted; leg.mute(state.muted); changed(); }
  async function takeOverByPhone(callId) { await post(`/api/calls/${callId}/takeover`, { target: "phone" }); }

  return { state, listen, autoListen, stopListening, join, handBack, toggleMute, takeOverByPhone, canJoin, post, set onChange(fn) { onChange = fn; } };
})();
