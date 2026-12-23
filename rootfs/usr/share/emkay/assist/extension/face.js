// Emkay's screen for Emkay Assist: ovos-gui-web's own display – the same face,
// speech bubbles and what was heard as Emkay everywhere else – driven by Linux
// Voice Assistant instead of OVOS. LVA's peripheral API (127.0.0.1:6055: v2 for
// the state and the commands, v1 for the words and a ringing timer's name) is
// turned into the bus topics the display follows (ovos.listener.wakeword,
// ovos.utterance.speak, ovos.audio.output.started …) on a core channel of a
// LegacyBridge, so nothing of the display is copied here.
//
//   import { assistFace } from "./face.js";
//   assistFace(document.body, { dashboard: true, screen: "face" });
//
// Without dashboard (the device's own screen page) the face just stays.
// Over Home Assistant's dashboard the screen is one of two, chosen on Emkay
// Assist's page:
//   face        the face fills the screen, as Emkay with the house does; the
//               ▦ corner or a swipe up shows the dashboard, and the face comes
//               back when LVA wakes up, or after two minutes untouched
//   dashboard   the dashboard fills the screen; the face comes over all of it
//               when LVA wakes up, a timer rings or Home Assistant announces
//               something, and goes again a few seconds after
// After quiet minutes the screensaver comes over everything – ovos-skill-hygge's
// scenes (Emkay's clock, or those in season), as with OpenVoiceOS – and at night
// (between two times, chosen on Emkay Assist's page) the screen goes dark. The wake
// word, a ringing timer or any touch ends it; a tap on a scene also talks.
// A tap on the face talks (listening_start), or stops a ringing timer. The
// corners are the same as with the house (ovos-gui-web's corners): where it
// listens – Home Assistant hears, thinks and speaks – and "What happened?",
// with the dashboard (▦) and "Where Emkay thinks" (the device's page, to change it) as
// buttons beside them; no control panel. The display sits in a shadow root,
// so Home Assistant's page and it keep their styles to themselves.
const LVA = "ws://127.0.0.1:6055";
const BACK_MS = 120000;   // face: the dashboard untouched this long, the face again
const GONE_MS = 4000;     // dashboard: the face goes this long after LVA is done
const HEARD_MS = 6000;    // what was heard stays this long
const SLEEP_CHECK_MS = 15000;

const CSS = `
:host { all: initial; }
.root { position: absolute; inset: 0; }
.heard { position: absolute; left: 6%; right: 6%; bottom: max(14px, 3vh); z-index: 5; margin: 0; text-align: center;
  color: #a9b4c2; font: 500 clamp(16px, 3vh, 26px)/1.35 system-ui, sans-serif; pointer-events: none;
  opacity: 0; transition: opacity .25s; }
.heard.on { opacity: 1; }
.heard::before { content: "“"; } .heard::after { content: "”"; }
.muted { position: absolute; z-index: 6; left: 50%; transform: translateX(-50%); top: 2vh; padding: .4vh 1.2vh; border-radius: 99px;
  background: #c0392bdd; color: #fff; font: 600 1.8vh system-ui, sans-serif; display: none; }
.muted.on { display: block; }
`;

/** The corner buttons' words: Home Assistant's language, else the browser's. */
const WORDS = {
  en: { board: "The house's buttons", think: "Where Emkay thinks", back: "Back to Emkay" },
  da: { board: "Husets knapper", think: "Hvor Emkay tænker", back: "Tilbage til Emkay" },
  de: { board: "Die Knöpfe des Hauses", think: "Wo Emkay denkt", back: "Zurück zu Emkay" },
  sv: { board: "Husets knappar", think: "Var Emkay tänker", back: "Tillbaka till Emkay" },
  nb: { board: "Husets knapper", think: "Hvor Emkay tenker", back: "Tilbake til Emkay" },
};

/** A Channel (ovos-gui-web's gui1/legacy.ts) that only we talk on. */
function channel() {
  return { onMessage: () => {}, onClose: () => {}, open: () => Promise.resolve(), send() {}, close() {} };
}

export async function assistFace(parent, { dashboard = false, screen = "face", lib = "./face/ovos-gui-web.js",
                                           css = "./face/ovos-gui-web.css", face = "emkay",
                                           sleep = null, saverPage = null, light = null } = {}) {
  const onDashboard = dashboard && screen === "dashboard";
  const host = document.createElement("div");
  host.className = "emkay-assist";
  Object.assign(host.style, { position: "fixed", inset: "0", zIndex: "2147483647", background: "#000",
    transition: "transform .35s ease", touchAction: "none" });
  const shadow = host.attachShadow({ mode: "open" });
  const link = Object.assign(document.createElement("link"), { rel: "stylesheet", href: new URL(css, import.meta.url).href });
  const style = Object.assign(document.createElement("style"), { textContent: CSS });
  const root = Object.assign(document.createElement("div"), { className: "root" });
  const heard = Object.assign(document.createElement("p"), { className: "heard" });
  const muted = Object.assign(document.createElement("div"), { className: "muted", textContent: "🎙 ✕" });
  shadow.append(link, style, root, heard, muted);
  parent.append(host);

  let ws = null;
  let ringing = false;
  const send = (command) => { if (ws && ws.readyState === 1) ws.send(JSON.stringify({ command })); };

  const { mount, LegacyBridge, mountCorners } = await import(new URL(lib, import.meta.url).href);
  const core = channel();
  const bridge = new LegacyBridge(channel(), core, { settleMs: 0 });
  const display = mount(root, { transport: () => bridge, face, speech: "always", captions: false,
                                onTalk: () => send(ringing ? "timer_stop" : "listening_start") });
  const bus = (type, data = {}) => core.onMessage(JSON.stringify({ type, data, context: {} }));

  // the dashboard (away) or the face
  let timer = 0;
  const isAway = () => host.style.transform !== "";
  // on the dashboard, a way back to the face at once (else it comes back by itself
  // after a while without a touch): bottom left, where ⌂ was
  const back = document.createElement("button");
  Object.assign(back.style, { position: "fixed", left: "12px", bottom: "12px", zIndex: "2147483646",
    width: "56px", height: "56px", borderRadius: "50%", border: "0", background: "rgba(20,27,36,.85)",
    color: "#fff", font: "26px system-ui, sans-serif", display: "none", cursor: "pointer", boxShadow: "0 0 0 18px transparent" });
  back.textContent = "☺";
  back.addEventListener("click", (e) => { e.stopPropagation(); away(false); }, true);
  function away(on) {
    clearTimeout(timer);
    host.style.transform = on ? "translateY(-105%)" : "";
    back.style.display = on && dashboard ? "block" : "none";
    if (on && !onDashboard) timer = setTimeout(() => away(false), BACK_MS);
  }
  // LVA is done (and no timer rings): on the dashboard screen the face goes
  function done() {
    quietSince = Date.now();
    clearTimeout(timer);
    if (onDashboard && !ringing) timer = setTimeout(() => away(true), GONE_MS);
  }
  if (onDashboard) away(true);

  // the corners, as with the house
  const lang = document.documentElement.lang || navigator.language || "en";
  const w = WORDS[lang.slice(0, 2).toLowerCase()] || WORDS.en;
  const think = () => {
    // the device's own page – a touch here is being in the room, so no code
    location.href = "http://127.0.0.1/?back=" + encodeURIComponent(location.href);
  };
  back.title = back.ariaLabel = w.back;
  document.body.append(back);
  const corners = [{ name: "listen" }, { name: "activity" },
    { name: "think", slot: "bottom-right", icon: "⇄", label: w.think, open: think }];
  // the house's buttons – Home Assistant's dashboard – at bottom left, a little house as with Emkay
  if (dashboard) corners.push({ name: "board", slot: "bottom-left", icon: "⌂", label: w.board, open: () => away(true) });
  try {
    mountCorners(display, corners, { lang, options: { hear: "ha", voice: "ha", think: "ha" } });
  } catch (e) {
    console.warn("Emkay Assist: the corners", e);
  }

  if (dashboard) {
    if (!onDashboard) {
      // touching the dashboard keeps it a while longer
      for (const ev of ["pointerdown", "keydown", "wheel"]) {
        document.addEventListener(ev, (e) => { if (isAway() && !host.contains(e.target)) away(true); },
                                  { capture: true, passive: true });
      }
    }
    let y0 = null;
    host.addEventListener("pointerdown", (e) => { y0 = e.clientY; }, true);
    host.addEventListener("pointerup", (e) => {
      if (y0 !== null && y0 - e.clientY > window.innerHeight / 6) away(true);
      y0 = null;
    }, true);
  }

  let heardTimer = 0;
  const showHeard = (text) => {
    clearTimeout(heardTimer);
    heard.textContent = text || "";
    heard.classList.toggle("on", Boolean(text));
    if (text) heardTimer = setTimeout(() => heard.classList.remove("on"), HEARD_MS);
  };

  // the screensaver and the night
  const rest = { saver: "off", minutes: 5, night: false, night_from: "23:00", night_to: "07:00", ...(sleep || {}) };
  let quietSince = Date.now();
  let sleeping = null;           // null, "saver" or "night"
  const cover = document.createElement("div");
  Object.assign(cover.style, { position: "fixed", inset: "0", zIndex: "2147483647", background: "#000",
    display: "none", cursor: "none" });
  document.body.append(cover);
  const atMinute = (hhmm) => { const [h, m] = String(hhmm).split(":").map(Number); return h * 60 + (m || 0); };
  const isNight = () => {
    if (!rest.night) return false;
    const d = new Date();
    const now = d.getHours() * 60 + d.getMinutes();
    const from = atMinute(rest.night_from), to = atMinute(rest.night_to);
    return from <= to ? now >= from && now < to : now >= from || now < to;
  };
  function stopSleeping() {
    if (sleeping === "night" && light) light(true);
    sleeping = null;
    cover.style.display = "none";
    cover.replaceChildren();
  }
  function wake() {
    quietSince = Date.now();
    if (sleeping) stopSleeping();
  }
  async function fallAsleep(kind) {
    if (kind === "night") {
      cover.replaceChildren();
      cover.style.display = "block";
      sleeping = "night";
      if (light) light(false);
      return;
    }
    const html = saverPage ? await saverPage() : null;
    if (!html || busy || ringing || Date.now() - quietSince < rest.minutes * 60000) return;
    const frame = Object.assign(document.createElement("iframe"), { srcdoc: html });
    Object.assign(frame.style, { border: "0", width: "100%", height: "100%", display: "block" });
    cover.replaceChildren(frame);
    cover.style.display = "block";
    sleeping = "saver";
  }
  setInterval(() => {
    if (busy || ringing || Date.now() - quietSince < rest.minutes * 60000) return;
    const want = isNight() ? "night" : rest.saver !== "off" && saverPage ? "saver" : null;
    if (want === sleeping) return;
    if (sleeping) stopSleeping();
    if (want) fallAsleep(want);
  }, SLEEP_CHECK_MS);
  // a touch on the dark screen or the screensaver only wakes it
  cover.addEventListener("pointerdown", (e) => { e.stopPropagation(); e.preventDefault(); wake(); }, true);
  for (const ev of ["pointerdown", "keydown", "wheel"]) {
    document.addEventListener(ev, () => { quietSince = Date.now(); }, { capture: true, passive: true });
  }
  // a tap on a scene talks, as a tap on the face (hygge's page asks its parent)
  window.addEventListener("message", (e) => {
    const f = cover.querySelector("iframe");
    if (f && e.source === f.contentWindow && e.data && e.data.type === "mycroft.mic.listen") {
      wake();
      send("listening_start");
    }
  });

  // LVA's state, as the display's topics
  let busy = false;
  let speaking = false;
  const state = (s) => {
    if (s !== "idle") wake();
    if (s === "wake_word" || s === "listening") {
      if (!busy) { bus("ovos.listener.wakeword"); showHeard(""); }
      busy = true;
      away(false);
    } else if (s === "speech_detected") {
      busy = true;
    } else if (s === "thinking") {
      bus("ovos.listener.record.ended");
      bus("ovos.utterance.handle");
    } else if (s === "tts" || s === "announce") {
      busy = true;
      away(false);
      if (!speaking) { speaking = true; bus("ovos.audio.output.started"); }
    } else if (s === "pipeline_error") {
      bus("ovos.intent.handler.error");
      speaking = false; busy = false; done();
    } else if (s === "wake_word_rejected") {
      bus("ovos.face.expression", { name: "confused", seconds: 1.5 });
      speaking = false; busy = false; done();
    } else if (s === "idle" && busy) {
      if (speaking) bus("ovos.audio.output.ended");
      bus("ovos.utterance.handled");
      speaking = false; busy = false; done();
    }
  };

  const ring = (name) => {
    ringing = true;
    wake();
    away(false);
    bus("ovos.utterance.speak", { utterance: `⏰ ${name || ""}`.trim() });
    bus("ovos.audio.output.started");
  };
  const stopRinging = () => {
    if (!ringing) return;
    ringing = false;
    bus("ovos.audio.output.ended");
    if (!busy) done();
  };

  // v2: the state, mute and timers' status, and the commands
  const connect = (wait = 1000) => {
    try { ws = new WebSocket(`${LVA}/v2`); } catch (e) { return setTimeout(() => connect(wait), wait); }
    ws.onopen = () => { wait = 1000; };
    ws.onmessage = (m) => {
      let msg;
      try { msg = JSON.parse(m.data); } catch (e) { return; }
      const d = msg.data || {};
      if (msg.event === "state") state(d.state);
      else if (msg.event === "mute_status") muted.classList.toggle("on", d.status === "muted");
      else if (msg.event === "timer_status" && d.status !== "ringing") stopRinging();
    };
    ws.onclose = () => {
      ws = null;
      state("idle");
      setTimeout(() => connect(Math.min(wait * 2, 15000)), wait);
    };
  };
  connect();

  // v1: the words, and which timer rings
  const words = (wait = 1000) => {
    let w;
    try { w = new WebSocket(`${LVA}/v1`); } catch (e) { return setTimeout(() => words(wait), wait); }
    w.onopen = () => { wait = 1000; };
    w.onmessage = (m) => {
      let msg;
      try { msg = JSON.parse(m.data); } catch (e) { return; }
      const d = msg.data || {};
      if (msg.event === "stt_text") {
        showHeard(d.text);
        if (d.text) bus("ovos.utterance.handle", { utterances: [d.text] });
      }
      else if (msg.event === "tts_text" && d.text) {
        // v1 and v2 are two sockets: if the speech already started, start it again with its words
        bus("ovos.utterance.speak", { utterance: d.text });
        if (speaking) bus("ovos.audio.output.started");
      }
      else if (msg.event === "timer_ringing") ring(d.name);
    };
    w.onclose = () => setTimeout(() => words(Math.min(wait * 2, 15000)), wait);
  };
  words();

  return { host, bus };
}
