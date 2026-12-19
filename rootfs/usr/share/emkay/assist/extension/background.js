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
  return false;
});
