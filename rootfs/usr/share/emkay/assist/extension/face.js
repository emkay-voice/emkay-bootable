// Emkay's face for Emkay Assist: ovos-gui-web's faceOnly, following Linux
// Voice Assistant through its peripheral API on 127.0.0.1:6055 – v2 for the
// state and the commands, v1 for the words (stt_text, tts_text) and the name
// of a timer that rings, which v2 doesn't send.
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
// Either way what you said and the answer show as speech bubbles, a tap on the
// face talks (listening_start), and a tap while a timer rings stops it.
const LVA = "ws://127.0.0.1:6055";
const BACK_MS = 120000;   // face: the dashboard untouched this long, the face again
const GONE_MS = 4000;     // dashboard: the face goes this long after LVA is done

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
.emkay-assist canvas { height: 62%; max-width: 90vw; aspect-ratio: 3 / 2; cursor: pointer; }
.emkay-assist .bubbles { position: absolute; left: 5%; right: 5%; bottom: 12vh; display: flex;
  flex-direction: column; gap: 1.2vh; pointer-events: none; }
.emkay-assist .bubble { max-width: 78%; padding: 1.2vh 2vh; border-radius: 2.4vh; font: 500 2.6vh/1.35 system-ui, sans-serif;
  opacity: 0; transform: translateY(1vh); transition: opacity .25s, transform .25s; }
.emkay-assist .bubble.on { opacity: 1; transform: none; }
.emkay-assist .you { align-self: flex-end; background: #22a7f0; color: #fff; border-bottom-right-radius: .6vh; }
.emkay-assist .emkay { align-self: flex-start; background: #1d232b; color: #e6edf5; border-bottom-left-radius: .6vh; }
.emkay-assist .board { position: absolute; right: 2vh; bottom: 2vh; width: 7vh; height: 7vh; border: 0;
  border-radius: 1.6vh; background: #141b24; color: #c8d2e0; font: 3.6vh/1 system-ui, sans-serif; cursor: pointer; }
.emkay-assist-muted { position: fixed; z-index: 2147483647; right: 1.2vh; top: 1.2vh; padding: .4vh 1.2vh;
  border-radius: 99px; background: #c0392bdd; color: #fff; font: 600 1.8vh system-ui, sans-serif; display: none; }
.emkay-assist-muted.on { display: block; }
`;

export async function assistFace(parent, { dashboard = false, screen = "face", lib = "./face/ovos-gui-web.js",
                                           onEvent = null } = {}) {
  const onDashboard = dashboard && screen === "dashboard";
  const style = document.createElement("style");
  style.textContent = CSS;
  const box = document.createElement("div");
  box.className = "emkay-assist" + (onDashboard ? " away" : "");
  const canvas = document.createElement("canvas");
  canvas.width = 900;
  canvas.height = 600;
  const bubbles = document.createElement("div");
  bubbles.className = "bubbles";
  const you = Object.assign(document.createElement("div"), { className: "bubble you" });
  const emkay = Object.assign(document.createElement("div"), { className: "bubble emkay" });
  bubbles.append(you, emkay);
  const muted = document.createElement("div");
  muted.className = "emkay-assist-muted";
  muted.textContent = "🎙 ✕";
  box.append(canvas, bubbles);
  (document.head || document.documentElement).append(style);
  parent.append(box, muted);

  const { faceOnly } = await import(new URL(lib, import.meta.url).href);
  const face = await faceOnly(canvas, "emkay");
  const c = face.controller;
  let ws = null;
  let timer = 0;
  let ringing = false;
  let busy = false;

  const say = (el, text) => {
    el.textContent = text || "";
    el.classList.toggle("on", Boolean(text));
  };
  const quiet = () => { say(you, ""); say(emkay, ""); };

  // the dashboard (away) or the face
  function away(on) {
    clearTimeout(timer);
    box.classList.toggle("away", on);
    if (on) quiet();
    if (on && !onDashboard) timer = setTimeout(() => away(false), BACK_MS);
  }
  // LVA is done (and no timer rings): on the dashboard screen the face goes
  function done() {
    clearTimeout(timer);
    if (onDashboard && !ringing) timer = setTimeout(() => away(true), GONE_MS);
  }

  if (dashboard) {
    const board = document.createElement("button");
    board.className = "board";
    board.textContent = "▦";
    board.setAttribute("aria-label", "Dashboard");
    board.addEventListener("click", () => away(true));
    box.append(board);
    if (!onDashboard) {
      // touching the dashboard keeps it a while longer
      for (const ev of ["pointerdown", "keydown", "wheel"]) {
        document.addEventListener(ev, () => {
          if (box.classList.contains("away")) away(true);
        }, { capture: true, passive: true });
      }
    }
    let y0 = null;
    box.addEventListener("pointerdown", (e) => { y0 = e.clientY; });
    box.addEventListener("pointerup", (e) => {
      if (y0 !== null && y0 - e.clientY > window.innerHeight / 6) away(true);
      y0 = null;
    });
  }

  const state = (s) => {
    if (s === "pipeline_error") { c.setMode("rest"); face.express("sad", 2); busy = false; return done(); }
    if (s === "wake_word_rejected") { c.setMode("rest"); face.express("confused", 1.5); busy = false; return done(); }
    const mode = MODE[s] || "rest";
    c.setMode(mode);
    if (mode === "speaking") c.playVisemes(talking());
    if (s === "wake_word") { face.express("surprised", 0.6); quiet(); }
    if (mode !== "rest") { busy = true; away(false); } else if (busy) { busy = false; done(); }
  };

  const ring = (name) => {
    ringing = true;
    away(false);
    face.express("surprised", 1);
    say(emkay, `⏰ ${name || ""}`.trim());
  };
  const stopRinging = () => {
    if (!ringing) return;
    ringing = false;
    say(emkay, "");
    if (!busy) done();
  };

  canvas.addEventListener("click", () => {
    if (box.classList.contains("away") || !ws || ws.readyState !== 1) return;
    ws.send(JSON.stringify({ command: ringing ? "timer_stop" : "listening_start" }));
  });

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
      if (onEvent) onEvent(msg);
    };
    ws.onclose = () => {
      ws = null;
      c.setMode("rest");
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
      if (msg.event === "stt_text") say(you, d.text);
      else if (msg.event === "tts_text") say(emkay, d.text);
      else if (msg.event === "timer_ringing") ring(d.name);
    };
    w.onclose = () => setTimeout(() => words(Math.min(wait * 2, 15000)), wait);
  };
  words();

  return { face, box, bubbles };
}
