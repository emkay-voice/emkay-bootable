// Emkay Assist's page on a phone (panel.py): log in to Home Assistant,
// choose the dashboard, ssh on or off.
const TEXTS = {
  en: {
    sub: "A Home Assistant voice satellite with Emkay's face.",
    ha: "Home Assistant",
    found: "Found on your network:",
    none: "Not logged in yet. Type Home Assistant's address, or choose one found on your network.",
    in: "Logged in to {0}. The screen shows its dashboard.",
    failed: "That login didn't work. Try again.",
    login: "Log in to Home Assistant",
    loginWhy: "Home Assistant's own login opens here on your phone, so you never type on Emkay's screen. A user of its own for the screen (not an admin) is a good idea. The login is listed in that user's profile in Home Assistant, under refresh tokens, where you can take it back.",
    logout: "Log out on this device",
    screen: "The screen",
    screenWhy: "What the screen shows when nobody talks. Either way Emkay's face comes when you speak, with what you said and the answer as speech bubbles.",
    screenFace: "Emkay's face – the dashboard a swipe up away",
    screenDash: "The dashboard – the face comes when you speak",
    dash: "The dashboard",
    dashWhy: "Which of Home Assistant's dashboards the screen shows – its path, e.g. /lovelace/0 or /dashboard-kitchen. Empty: Home Assistant's own first page.",
    save: "Save",
    sat: "Voice",
    satWhy: "Home Assistant finds this device by itself: in Settings → Devices & services it shows up under ESPHome – press Configure, then in its options (⚙) allow the device to perform Home Assistant actions – without that it never gets the voice pipeline. The wake word (Hey Emkay to start with, Okay Nabu and others to choose from), the voice pipeline and the volume are set there, on the device's page.",
    sshOn: "SSH is on: ssh emkay@{0}.local",
    sshOff: "SSH is off.",
    turnOn: "Turn on", turnOff: "Turn off",
    whole: "A whole Emkay",
    wholeWhy: "Want more than Assist – Emkay's teachers, games and skills? Let an Emkay Home think instead, on the page for where Emkay thinks.",
    wholeLink: "Where Emkay thinks",
  },
  da: {
    sub: "En stemmesatellit til Home Assistant med Emkays ansigt.",
    ha: "Home Assistant",
    found: "Fundet på dit netværk:",
    none: "Ikke logget ind endnu. Skriv Home Assistants adresse, eller vælg en, der er fundet på dit netværk.",
    in: "Logget ind på {0}. Skærmen viser dets dashboard.",
    failed: "Det login gik ikke. Prøv igen.",
    login: "Log ind i Home Assistant",
    loginWhy: "Home Assistants eget login åbner her på din telefon, så du aldrig skal skrive på Emkays skærm. En bruger alene til skærmen (ikke administrator) er en god idé. Loginnet står i brugerens profil i Home Assistant under refresh tokens, hvor du kan trække det tilbage.",
    logout: "Log ud på denne enhed",
    screen: "Skærmen",
    screenWhy: "Hvad skærmen viser, når ingen taler. Uanset valget kommer Emkays ansigt, når du taler, med det, du sagde, og svaret som talebobler.",
    screenFace: "Emkays ansigt – dashboardet er et stryg op væk",
    screenDash: "Dashboardet – ansigtet kommer, når du taler",
    dash: "Dashboardet",
    dashWhy: "Hvilket af Home Assistants dashboards skærmen viser – dets sti, fx /lovelace/0 eller /dashboard-koekken. Tomt: Home Assistants egen forside.",
    save: "Gem",
    sat: "Stemme",
    satWhy: "Home Assistant finder selv enheden: under Indstillinger → Enheder og tjenester dukker den op under ESPHome – tryk Konfigurer, og sæt så i dens indstillinger (⚙) flueben ved \"Tillad enheden at udføre Home Assistant-handlinger\" – ellers får den aldrig stemme-pipelinen. Vækkeordet (Hey Emkay til at begynde med, Okay Nabu og andre kan vælges), stemme-pipelinen og lydstyrken sættes dér, på enhedens side.",
    sshOn: "SSH er slået til: ssh emkay@{0}.local",
    sshOff: "SSH er slået fra.",
    turnOn: "Slå til", turnOff: "Slå fra",
    whole: "En hel Emkay",
    wholeWhy: "Vil du have mere end Assist – Emkays lærere, spil og skills? Lad et Emkay Home tænke i stedet, på siden for hvor Emkay tænker.",
    wholeLink: "Hvor Emkay tænker",
  },
};
const T = TEXTS[(navigator.language || "en").slice(0, 2)] || TEXTS.en;
const $ = (id) => document.getElementById(id);
document.querySelectorAll("[data-t]").forEach((e) => { e.textContent = T[e.dataset.t] || ""; });
$("sub").textContent = T.sub;
let S = {};

async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  return r.json();
}

function show(s) {
  S = s;
  $("title").textContent = s.name || "Emkay Assist";
  document.title = `${s.name} · Emkay Assist`;
  const failed = new URLSearchParams(location.search).get("login") === "failed";
  $("haState").textContent = s.logged_in ? T.in.replace("{0}", s.ha) : failed ? T.failed : T.none;
  $("haState").className = s.logged_in ? "ok" : failed ? "bad" : "";
  if (!$("haUrl").value) $("haUrl").value = s.ha || (s.discovered || [])[0] || "";
  $("logout").hidden = !s.logged_in;
  const found = $("found");
  found.replaceChildren();
  if (!s.logged_in && (s.discovered || []).length) {
    found.append(Object.assign(document.createElement("p"), { textContent: T.found }));
    for (const url of s.discovered) {
      const b = Object.assign(document.createElement("button"), { className: "pick", type: "button", textContent: url });
      b.onclick = () => { $("haUrl").value = url; };
      found.append(b);
    }
  }
  for (const [id, v] of [["screenFace", "face"], ["screenDash", "dashboard"]]) {
    $(id).textContent = ((s.screen || "face") === v ? "● " : "○ ") + T[id];
  }
  if (document.activeElement !== $("dashPath")) $("dashPath").value = s.dashboard || "";
  $("sshState").textContent = s.ssh ? T.sshOn.replace("{0}", s.name) : T.sshOff;
  $("ssh").textContent = s.ssh ? T.turnOff : T.turnOn;
  $("ver").textContent = `Emkay Assist ${s.version} · ${s.kind}`;
}

async function refresh() {
  try { show(await (await fetch("/status", { cache: "no-store" })).json()); } catch (e) { /* again soon */ }
}

$("login").onclick = async () => {
  const r = await post("/ha", { url: $("haUrl").value });
  if (r.authorize) location.href = r.authorize;
  else $("haState").textContent = T.failed;
};
$("logout").onclick = async () => { await post("/logout"); refresh(); };
$("dashSave").onclick = async () => { await post("/dashboard", { path: $("dashPath").value }); refresh(); };
$("screenFace").onclick = async () => { await post("/screen", { screen: "face" }); refresh(); };
$("screenDash").onclick = async () => { await post("/screen", { screen: "dashboard" }); refresh(); };
$("ssh").onclick = async () => { await post("/ssh", { on: !S.ssh }); setTimeout(refresh, 1500); };

refresh();
setInterval(refresh, 10000);
// Emkay's own face at the top
import("/face/ovos-gui-web.js").then((lib) => lib.faceOnly($("face"), "emkay")).catch(() => {});

// where Emkay thinks: the device's own page, on port 8080
document.getElementById("think").href = `http://${location.hostname}:8080/`;
