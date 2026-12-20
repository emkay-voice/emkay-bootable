// Emkay's face for Emkay Assist: ovos-gui-web's faceOnly, following Linux
// Voice Assistant through its peripheral API (ws://127.0.0.1:6055/v2).
//
//   import { assistFace } from "./face.js";
//   assistFace(document.body, { dashboard: true });
//
// The face fills the screen, as Emkay with the house does. With dashboard
// (over Home Assistant's dashboard), the corner button or a swipe up slides
// it away to show the dashboard; it comes back when LVA wakes up, or when
// the dashboard has been left alone for two minutes. Without, it just stays
// (the device's own screen page). A tap on the face talks (listening_start).
const LVA = "ws://127.0.0.1:6055/v2";
const BACK_MS = 120000;   // the dashboard untouched this long: the face again

const MODE = {
  idle: "rest",
  wake_word: "listening",
  listening: "listening",
  speech_detected: "listening",
  thinking: "thinking",
  tts: "speaking",
  announce: "speaking",
};

// a mouth that talks: LVA says when it speaks, not which sounds; Mycroft's
// viseme codes, about eight a second, for a minute (the state ends it sooner)
function talking() {
  const v = [];
  let t = 0;
  while (t < 60) {
    t += 0.09 + Math.random() * 0.08;
    v.push([String([0, 1, 2, 3, 4, 5][Math.floor(Math.random() * 6)]), t]);
  }
  return v;
}

const CSS = `
.emkay-assist { position: fixed; z-index: 2147483647; inset: 0; display: flex; align-items: center;
  justify-content: center; background: #05070a; transition: transform .35s ease; touch-action: none; }
.emkay-assist.away { transform: translateY(-105%); }
.emkay-assist .board { position: absolute; right: 2vh; bottom: 2vh; width: 7vh; height: 7vh; border: 0;
  border-radius: 1.6vh; background: #141b24; color: #c8d2e0; font: 3.6vh/1 system-ui, sans-serif; cursor: pointer; }
.emkay-assist canvas { height: 70%; max-width: 90vw; aspect-ratio: 3 / 2; cursor: pointer; }
.emkay-assist .said { position: absolute; bottom: 8%; left: 6%; right: 6%; text-align: center;
  color: #c8d2e0; font: 500 2.4vh/1.35 system-ui, sans-serif; text-shadow: 0 1px 2px #000; }
.emkay-assist-muted { position: fixed; z-index: 2147483647; right: 1.2vh; top: 1.2vh; padding: .4vh 1.2vh;
  border-radius: 99px; background: #c0392bdd; color: #fff; font: 600 1.8vh system-ui, sans-serif; display: none; }
.emkay-assist-muted.on { display: block; }
`;

export async function assistFace(parent, { dashboard = false, lib = "./face/ovos-gui-web.js", onEvent = null } = {}) {
  const style = document.createElement("style");
  style.textContent = CSS;
  const box = document.createElement("div");
  box.className = "emkay-assist";
  const canvas = document.createElement("canvas");
  canvas.width = 900;
  canvas.height = 600;
  const said = document.createElement("div");
  said.className = "said";
  const muted = document.createElement("div");
  muted.className = "emkay-assist-muted";
  muted.textContent = "🎙 ✕";
  box.append(canvas, said);
  if (dashboard) {
    const board = document.createElement("button");
    board.className = "board";
    board.textContent = "▦";
    board.setAttribute("aria-label", "Dashboard");
    board.addEventListener("click", () => away(true));
    box.append(board);
  }
  (document.head || document.documentElement).append(style);
  parent.append(box, muted);

  const { faceOnly } = await import(new URL(lib, import.meta.url).href);
  const face = await faceOnly(canvas, "emkay");
  const c = face.controller;
  let ws = null;
  let backTimer = 0;
  let wait = 1000;

  // the dashboard (away) or the face; touching the dashboard keeps it a while
  function away(on) {
    clearTimeout(backTimer);
    box.classList.toggle("away", on);
    if (on) backTimer = setTimeout(() => away(false), BACK_MS);
  }
  if (dashboard) {
    for (const ev of ["pointerdown", "keydown", "wheel"]) {
      document.addEventListener(ev, () => {
        if (box.classList.contains("away")) away(true);
      }, { capture: true, passive: true });
    }
    let y0 = null;
    box.addEventListener("pointerdown", (e) => { y0 = e.clientY; });
    box.addEventListener("pointerup", (e) => {
      if (y0 !== null && y0 - e.clientY > window.innerHeight / 6) away(true);
      y0 = null;
    });
  }

  const state = (s) => {
    if (s === "pipeline_error") { c.setMode("rest"); face.express("sad", 2); return; }
    if (s === "wake_word_rejected") { c.setMode("rest"); face.express("confused", 1.5); return; }
    const mode = MODE[s] || "rest";
    c.setMode(mode);
    if (mode === "speaking") c.playVisemes(talking());
    if (s === "wake_word") face.express("surprised", 0.6);
    if (mode !== "rest") away(false);
  };

  canvas.addEventListener("click", (e) => {
    if (box.classList.contains("away")) return;
    if (ws && ws.readyState === 1) ws.send(JSON.stringify({ command: "listening_start" }));
  });

  const connect = () => {
    try { ws = new WebSocket(LVA); } catch (e) { return setTimeout(connect, wait); }
    ws.onopen = () => { wait = 1000; };
    ws.onmessage = (m) => {
      let msg;
      try { msg = JSON.parse(m.data); } catch (e) { return; }
      const d = msg.data || {};
      if (msg.event === "state") state(d.state);
      else if (msg.event === "mute_status") muted.classList.toggle("on", d.status === "muted");
      if (onEvent) onEvent(msg);
    };
    ws.onclose = () => {
      ws = null;
      c.setMode("rest");
      wait = Math.min(wait * 2, 15000);
      setTimeout(connect, wait);
    };
  };
  connect();
  return { face, box, said };
}
