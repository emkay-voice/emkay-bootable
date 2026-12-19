// Emkay's face for Emkay Assist: ovos-gui-web's faceOnly, following Linux
// Voice Assistant through its peripheral API (ws://127.0.0.1:6055/v2).
//
//   import { assistFace } from "./face.js";
//   assistFace(document.body, { hide: true });
//
// With hide, the face slides down over the page when LVA wakes up and away
// again when it has been idle a few seconds – over Home Assistant's
// dashboard, so the dashboard is free when nobody talks. Without, it stays
// (the device's own screen page). A tap on the face talks (listening_start).
const LVA = "ws://127.0.0.1:6055/v2";
const IDLE_HIDE_MS = 4000;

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
.emkay-assist { position: fixed; z-index: 2147483647; left: 0; right: 0; top: 0; height: 46vh;
  display: flex; align-items: center; justify-content: center; pointer-events: none;
  background: linear-gradient(#05070af2 70%, #05070a00); transform: translateY(-105%);
  transition: transform .35s ease; }
.emkay-assist.on { transform: none; pointer-events: auto; }
.emkay-assist.stay { height: 100vh; background: #05070a; transform: none; pointer-events: auto; }
.emkay-assist canvas { height: 70%; max-width: 90vw; aspect-ratio: 3 / 2; cursor: pointer; }
.emkay-assist .said { position: absolute; bottom: 8%; left: 6%; right: 6%; text-align: center;
  color: #c8d2e0; font: 500 2.4vh/1.35 system-ui, sans-serif; text-shadow: 0 1px 2px #000; }
.emkay-assist-muted { position: fixed; z-index: 2147483647; right: 1.2vh; top: 1.2vh; padding: .4vh 1.2vh;
  border-radius: 99px; background: #c0392bdd; color: #fff; font: 600 1.8vh system-ui, sans-serif; display: none; }
.emkay-assist-muted.on { display: block; }
`;

export async function assistFace(parent, { hide = true, lib = "./face/ovos-gui-web.js", onEvent = null } = {}) {
  const style = document.createElement("style");
  style.textContent = CSS;
  const box = document.createElement("div");
  box.className = "emkay-assist" + (hide ? "" : " stay");
  const canvas = document.createElement("canvas");
  canvas.width = 900;
  canvas.height = 600;
  const said = document.createElement("div");
  said.className = "said";
  const muted = document.createElement("div");
  muted.className = "emkay-assist-muted";
  muted.textContent = "🎙 ✕";
  box.append(canvas, said);
  (document.head || document.documentElement).append(style);
  parent.append(box, muted);

  const { faceOnly } = await import(new URL(lib, import.meta.url).href);
  const face = await faceOnly(canvas, "emkay");
  const c = face.controller;
  let ws = null;
  let hideTimer = 0;
  let wait = 1000;

  const show = (on) => {
    if (!hide) return;
    clearTimeout(hideTimer);
    if (on) box.classList.add("on");
    else hideTimer = setTimeout(() => { box.classList.remove("on"); said.textContent = ""; }, IDLE_HIDE_MS);
  };

  const state = (s) => {
    if (s === "pipeline_error") { c.setMode("rest"); face.express("sad", 2); return show(false); }
    if (s === "wake_word_rejected") { c.setMode("rest"); face.express("confused", 1.5); return show(false); }
    const mode = MODE[s] || "rest";
    c.setMode(mode);
    if (mode === "speaking") c.playVisemes(talking());
    if (s === "wake_word") face.express("surprised", 0.6);
    show(mode !== "rest");
  };

  canvas.addEventListener("click", () => {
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
      show(false);
      wait = Math.min(wait * 2, 15000);
      setTimeout(connect, wait);
    };
  };
  connect();
  return { face, box, said };
}
