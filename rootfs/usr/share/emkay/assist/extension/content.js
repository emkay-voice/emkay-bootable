// Emkay Assist's extension, in Home Assistant's page (only the one the device
// is logged in to – nothing happens on any other site):
//
// 1. the login: the device's Home Assistant login (from panel.py, through the
//    background) is put where Home Assistant's own page keeps its login,
//    localStorage "hassTokens", and the page loaded once more – so the
//    dashboard opens logged in, with no typing on the screen. Home
//    Assistant's page renews the token itself from then on.
// 2. the face: Emkay's face over the dashboard, following Linux Voice
//    Assistant (face.js). Not an iframe (Home Assistant's X-Frame-Options
//    would stop it) and not a second window (cage shows one): the face is put
//    into the page.
(() => {
  chrome.runtime.sendMessage({ type: "session" }, (s) => {
    if (chrome.runtime.lastError || !s || !s.url) return;
    if (location.origin !== new URL(s.url).origin) return;
    const t = s.tokens;
    if (t && t.refresh_token) {
      let have = null;
      try { have = JSON.parse(localStorage.getItem("hassTokens") || "null"); } catch (e) { /* none */ }
      // once a minute at most: a login taken back in Home Assistant would
      // otherwise go round and round (its login page shows instead; log in
      // again on the phone)
      const tried = Number(sessionStorage.getItem("emkayAssistLogin") || 0);
      if ((!have || have.refresh_token !== t.refresh_token) && Date.now() - tried > 60000) {
        sessionStorage.setItem("emkayAssistLogin", String(Date.now()));
        localStorage.setItem("hassTokens", JSON.stringify(t));
        // to the dashboard, not a reload: Home Assistant's page may have
        // gone on to its own login page meanwhile
        location.replace(s.url + (s.dashboard || "/"));
        return;
      }
    }
    // no scrollbar on a touch screen: Home Assistant's page kept its white one at the
    // edge, also beside the face (the face covers the page, not its scrollbar)
    const bare = document.createElement("style");
    bare.textContent = "html,body{scrollbar-width:none!important}::-webkit-scrollbar{display:none!important;width:0!important;height:0!important}";
    (document.head || document.documentElement).append(bare);
    const mount = () => {
      import(chrome.runtime.getURL("face.js"))
        .then((m) => m.assistFace(document.body, {
          dashboard: true, screen: s.screen || "face", sleep: s.sleep, face: s.face || "emkay",
          // the screensaver's page and the screen's light, from the device (panel.py)
          saverPage: () => new Promise((ok) => chrome.runtime.sendMessage({ type: "hygge" },
            (html) => ok(chrome.runtime.lastError ? null : html))),
          light: (on) => chrome.runtime.sendMessage({ type: "backlight", on }, () => void chrome.runtime.lastError),
        }))
        .catch((e) => console.warn("Emkay Assist: no face", e));
    };
    if (document.body) mount();
    else document.addEventListener("DOMContentLoaded", mount, { once: true });
    // the screen, the face, the screensaver or the night chosen on the phone: here within a few seconds
    setInterval(() => {
      chrome.runtime.sendMessage({ type: "session" }, (now) => {
        if (chrome.runtime.lastError || !now) return;
        if ((now.screen || "face") !== (s.screen || "face")
            || JSON.stringify(now.sleep || {}) !== JSON.stringify(s.sleep || {})
            || (now.face || "emkay") !== (s.face || "emkay")) location.reload();
      });
    }, 15000);
  });
})();
