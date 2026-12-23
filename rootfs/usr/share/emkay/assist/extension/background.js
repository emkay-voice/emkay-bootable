// Emkay Assist's extension, its background: the device's Home Assistant login
// (panel.py's /session, which answers the device itself only), for the
// content script in Home Assistant's page. An extension's own request, so the
// page's rules (CORS, local network) don't apply.
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg && msg.type === "session") {
    fetch("http://127.0.0.1/session", { cache: "no-store" })
      .then((r) => r.json())
      .then((s) => reply(s))
      .catch(() => reply(null));
    return true;   // the reply comes later
  }
  if (msg && msg.type === "hygge") {
    // the screensaver's page (ovos-skill-hygge's scenes), made by the device
    fetch("http://127.0.0.1/hygge", { cache: "no-store" })
      .then((r) => (r.ok ? r.text() : null))
      .then((html) => reply(html))
      .catch(() => reply(null));
    return true;
  }
  if (msg && msg.type === "backlight") {
    // the night: the screen's light off, and on again when it wakes
    fetch("http://127.0.0.1/backlight", { method: "POST", headers: { "Content-Type": "application/json" },
                                          body: JSON.stringify({ on: Boolean(msg.on) }) })
      .then(() => reply(true))
      .catch(() => reply(false));
    return true;
  }
  return false;
});
