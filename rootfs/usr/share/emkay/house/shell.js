// The device's page as ovos-gui-web's settings shell with no face (emkay-bootable#18): ⚙ with the device's own
// pages – Where Emkay thinks first – drawn as Emkay and Emkay Home draw theirs (design guide/one-look.md):
//
//   the front     how the device is (its name, model and address), then its pages as tiles, each with a line
//                 saying how it is there – as Emkay Home's front (emkay-home shell.js)
//   the lock      one unlock for all of the pages, as Emkay's settings lock: the device says four digits aloud,
//                 they are typed once – or kept in this browser. On the device's own screen nothing is locked.
//   the language  the device's, as its voice speaks (the server writes it in <html lang>), not the browser's
//
// The pages are answered by this server under /panel/ in every mode, also with Home Assistant, when no control
// panel runs.
const lib = await import("/gui-web/ovos-gui-web.js");

const lang = () => document.documentElement.lang || navigator.language || "en";
const short = () => lang().toLowerCase().split(/[-_]/)[0];
const panel = lib.httpPanel("/panel/");
const chip = () => lib.CHIP_WORDS[short()] || lib.CHIP_WORDS.en || {};

/** The lock's words: the device says the code aloud, once per visit. */
const LOCK = {
  en: { title: "Emkay says a code", hint: "Listen – the device says four digits aloud now. Type them here.", unlock: "Unlock", wrong: "That isn't the code. Close and open again for a new one.", keep: "Keep the settings unlocked", keepHint: "In this browser. Without it they lock again after half an hour.", lockAgain: "Lock again" },
  da: { title: "Emkay siger en kode", hint: "Lyt – enheden siger fire cifre højt nu. Skriv dem her.", unlock: "Lås op", wrong: "Det er ikke koden. Luk og åbn igen for en ny.", keep: "Hold indstillingerne ulåst", keepHint: "I denne browser. Ellers låses de igen efter en halv time.", lockAgain: "Lås igen" },
  de: { title: "Emkay sagt einen Code", hint: "Hör zu – das Gerät sagt jetzt vier Ziffern laut. Tippe sie hier ein.", unlock: "Entsperren", wrong: "Das ist nicht der Code. Schließen und neu öffnen für einen neuen.", keep: "Einstellungen entsperrt lassen", keepHint: "In diesem Browser. Sonst sperren sie sich nach einer halben Stunde wieder.", lockAgain: "Wieder sperren" },
  sv: { title: "Emkay säger en kod", hint: "Lyssna – enheten säger fyra siffror högt nu. Skriv dem här.", unlock: "Lås upp", wrong: "Det är inte koden. Stäng och öppna igen för en ny.", keep: "Håll inställningarna upplåsta", keepHint: "I den här webbläsaren. Annars låses de igen efter en halvtimme.", lockAgain: "Lås igen" },
  nb: { title: "Emkay sier en kode", hint: "Lytt – enheten sier fire sifre høyt nå. Skriv dem her.", unlock: "Lås opp", wrong: "Det er ikke koden. Lukk og åpne igjen for en ny.", keep: "Hold innstillingene ulåst", keepHint: "I denne nettleseren. Ellers låses de igjen etter en halvtime.", lockAgain: "Lås igjen" },
  nl: { title: "Emkay zegt een code", hint: "Luister – het apparaat zegt nu vier cijfers hardop. Typ ze hier.", unlock: "Ontgrendelen", wrong: "Dat is niet de code. Sluit en open opnieuw voor een nieuwe.", keep: "Instellingen ontgrendeld houden", keepHint: "In deze browser. Anders vergrendelen ze na een half uur weer.", lockAgain: "Weer vergrendelen" },
  fr: { title: "Emkay dit un code", hint: "Écoutez – l'appareil dit quatre chiffres à voix haute. Tapez-les ici.", unlock: "Déverrouiller", wrong: "Ce n'est pas le code. Fermez et rouvrez pour en avoir un nouveau.", keep: "Garder les réglages déverrouillés", keepHint: "Dans ce navigateur. Sinon ils se verrouillent après une demi-heure.", lockAgain: "Verrouiller" },
  es: { title: "Emkay dice un código", hint: "Escucha: el dispositivo dice ahora cuatro cifras en voz alta. Escríbelas aquí.", unlock: "Desbloquear", wrong: "Ese no es el código. Cierra y vuelve a abrir para uno nuevo.", keep: "Mantener los ajustes desbloqueados", keepHint: "En este navegador. Si no, se bloquean de nuevo tras media hora.", lockAgain: "Bloquear de nuevo" },
  it: { title: "Emkay dice un codice", hint: "Ascolta: il dispositivo dice ora quattro cifre ad alta voce. Scrivile qui.", unlock: "Sblocca", wrong: "Non è il codice. Chiudi e riapri per averne uno nuovo.", keep: "Tieni sbloccate le impostazioni", keepHint: "In questo browser. Altrimenti si bloccano di nuovo dopo mezz'ora.", lockAgain: "Blocca di nuovo" },
  pt: { title: "O Emkay diz um código", hint: "Ouça – o dispositivo diz agora quatro algarismos em voz alta. Escreva-os aqui.", unlock: "Desbloquear", wrong: "Esse não é o código. Feche e abra de novo para um novo.", keep: "Manter as definições desbloqueadas", keepHint: "Neste navegador. Caso contrário, bloqueiam de novo após meia hora.", lockAgain: "Bloquear de novo" },
  ca: { title: "L'Emkay diu un codi", hint: "Escolta: el dispositiu diu ara quatre xifres en veu alta. Escriu-les aquí.", unlock: "Desbloqueja", wrong: "Aquest no és el codi. Tanca i torna a obrir per a un de nou.", keep: "Mantén la configuració desbloquejada", keepHint: "En aquest navegador. Si no, es torna a bloquejar al cap de mitja hora.", lockAgain: "Torna a bloquejar" },
  gl: { title: "Emkay di un código", hint: "Escoita: o dispositivo di agora catro cifras en voz alta. Escríbeas aquí.", unlock: "Desbloquear", wrong: "Ese non é o código. Pecha e abre de novo para un novo.", keep: "Manter a configuración desbloqueada", keepHint: "Neste navegador. Se non, bloquéase de novo despois de media hora.", lockAgain: "Bloquear de novo" },
  eu: { title: "Emkayk kode bat esaten du", hint: "Entzun: gailuak lau zenbaki esango ditu ozen orain. Idatzi hemen.", unlock: "Desblokeatu", wrong: "Hori ez da kodea. Itxi eta ireki berriro berri baterako.", keep: "Mantendu ezarpenak desblokeatuta", keepHint: "Nabigatzaile honetan. Bestela, ordu erdi barru blokeatzen dira berriro.", lockAgain: "Blokeatu berriro" },
};
const lw = () => ({ ...LOCK.en, ...(LOCK[short()] || {}) });

async function api(path, method = "GET", body) {
  const r = await fetch(`/panel/api/${path}`, body === undefined ? { method } : {
    method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  return { ok: r.ok, data: await r.json().catch(() => ({})) };
}

let locked = (await api("unlock")).data.locked !== false;
let saidAt = 0;

const lock = {
  locked: () => locked,
  // the lock is drawn: the device says its code (once a minute at most)
  ready: async () => {
    locked = (await api("unlock")).data.locked !== false;
    if (locked && Date.now() - saidAt > 60000) {
      saidAt = Date.now();
      await api("unlock", "POST", { say: true });
    }
  },
  tryCode: async (code, keep) => {
    const r = await api("unlock", "POST", { code: String(code).trim(), keep: !!keep });
    if (r.ok) locked = false;
    else saidAt = 0;        // three wrong: closing and opening again says a new one
    return r.ok;
  },
  codeWords: () => lw(),
};

// --- the front: how the device is, and a line under each tile ---------------------------------------------------
const el = (tag, cls, text) => Object.assign(document.createElement(tag), cls ? { className: cls } : {}, text ? { textContent: text } : {});
const strings = {};
function pageWords(id) {
  strings[id] ??= fetch(`/panel/api/cp/${id}/page?lang=${short()}`).then((r) => r.json()).then((p) => p.strings || {}).catch(() => ({}));
  return strings[id];
}

function front() {
  const top = el("div", "device-front");
  const state = el("p", "device-state");
  state.setAttribute("role", "status");
  top.append(state);
  let stopped = false;
  const paint = async () => {
    const r = await api("front");
    if (!r.ok || stopped) return;
    const f = r.data;
    const [where, dev, upd, device] = await Promise.all(["emkay-where", "emkay-dev", "emkay-update", "emkay-device"].map(pageWords));
    state.classList.toggle("device-bad", f.mode === "house" && !f.connected);
    state.textContent = [f.name, f.model, f.ip].filter(Boolean).join(" · ");
    const lines = {
      // where it thinks, the house, and what the device is (a speaker or a display)
      "emkay-where": [where[`where.mode.${f.mode}`], f.mode === "house" && f.house,
                      f.form && where[`where.form.short.${f.form}`]].filter(Boolean).join(" · "),
      // Emkay Dev, and OpenVoiceOS' control panel when it is open (under Emkay Dev)
      "emkay-dev": [dev[`dev.state.${f.dev}`], f.panel === "on" && dev["panel.state.on"] && `${dev["panel.state"]}: ${dev["panel.state.on"]}`]
                     .filter(Boolean).join(" · "),
      "emkay-device": device[`device.face.${f.face}`] || "",
      "emkay-update": f.update ? upd[`update.state.${f.update}`] || "" : "",
    };
    for (const tile of document.querySelectorAll("#pages .cp-tile")) {
      const line = lines[tile.dataset.page ?? ""];
      if (!line) continue;
      tile.classList.toggle("device-news", tile.dataset.page === "emkay-update" && f.update === "new");
      let hint = tile.querySelector(".cp-from");
      if (!hint) tile.append(hint = el("span", "cp-from"));
      hint.textContent = line;
    }
  };
  setTimeout(() => void paint(), 0);
  const timer = setInterval(() => { if (!document.hidden) void paint(); }, 15000);
  const bottom = [];
  if (!locked && !["127.0.0.1", "localhost"].includes(location.hostname)) {
    const foot = el("div", "device-foot");
    const again = el("button", "", lw().lockAgain);
    again.type = "button";
    again.addEventListener("click", async () => {
      await api("unlock", "DELETE");
      locked = true;
      host.closePage();
    });
    foot.append(again);
    bottom.push(foot);
  }
  return { top: [top], bottom, closed: () => { stopped = true; clearInterval(timer); } };
}

// the key for Home Assistant (the device's page) gets a button that copies it. The page is plain http on the
// network, where the browser has no navigator.clipboard, so the old way is there too
async function copy(text) {
  try { return await navigator.clipboard.writeText(text); } catch { /* the old way */ }
  const box = Object.assign(document.createElement("textarea"), { value: text });
  Object.assign(box.style, { position: "fixed", opacity: "0" });
  document.body.append(box);
  box.select();
  const ok = document.execCommand("copy");
  box.remove();
  if (!ok) throw new Error("not copied");
}
new MutationObserver(() => {
  for (const dd of document.querySelectorAll("#pages .cp-rows dd")) {
    const key = dd.textContent;
    if (dd.children.length || !/^[A-Za-z0-9+/]{43}=$/.test(key)) continue;
    const b = el("button", "device-copy");
    b.type = "button";
    dd.append(" ", b);
    void pageWords("emkay-device").then((w) => {
      b.textContent = w["device.ha.copy"] || "Copy";
      b.addEventListener("click", () => copy(key).then(() => { b.textContent = w["device.ha.copied"] || "Copied"; }, () => {}));
    });
  }
}).observe(document.getElementById("pages"), { childList: true, subtree: true });

// from Emkay Assist's corner on the device's own screen: a way back to the dashboard
function backLink() {
  const back = new URLSearchParams(location.search).get("back");
  if (!back || !/^https?:\/\//.test(back) || !["127.0.0.1", "localhost"].includes(location.hostname)) return [];
  const a = Object.assign(document.createElement("a"), { className: "back", href: back });
  a.textContent = `‹ ${chip()["shell.back"] || "Back"}`;
  return [a];
}

let settings;
const host = lib.mountPages(document.getElementById("pages"), {
  front: ["settings"],
  onEmpty: () => void settings.open(),
});
settings = lib.createSettings(host, {
  panel,
  lang,
  lock,
  words: () => {
    const w = chip();
    return {
      settings: "Emkay", all: w["shell.all"] || "All settings", back: w["shell.back"] || "Back",
      close: w["chip.close"] || "Close", setup: w["shell.setup"] || "Setup", panel: w["shell.panel"] || "Control panel",
    };
  },
  around: front,
});
for (const a of backLink()) {
  Object.assign(a.style, { position: "fixed", left: "16px", top: "12px", zIndex: "10" });
  document.body.append(a);
}
await settings.open();
