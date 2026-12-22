// The device's page as ovos-gui-web's settings shell with no face (emkay-bootable#18): ⚙ with the device's own
// pages – Where Emkay thinks first – drawn as Emkay and Emkay Home draw theirs (design guide/one-look.md). The pages
// are answered by this server under /panel/ in every mode, also with Home Assistant, when no control panel runs.
const lib = await import("/gui-web/ovos-gui-web.js");

const lang = () => navigator.language || "en";
const panel = lib.httpPanel("/panel/");
const BACK = { en: "‹ Back", da: "‹ Tilbage", de: "‹ Zurück", sv: "‹ Tillbaka", nb: "‹ Tilbake" };

// from Emkay Assist's corner on the device's own screen: a way back to the dashboard
function backLink() {
  const back = new URLSearchParams(location.search).get("back");
  if (!back || !/^https?:\/\//.test(back) || !["127.0.0.1", "localhost"].includes(location.hostname)) return [];
  const a = Object.assign(document.createElement("a"), { className: "back", href: back });
  a.textContent = BACK[lang().slice(0, 2)] || BACK.en;
  return [a];
}

let settings;
const host = lib.mountPages(document.getElementById("pages"), {
  front: ["settings"],
  onEmpty: () => void settings.open(),
});
settings = lib.createSettings(host, { panel, lang });
for (const a of backLink()) {
  Object.assign(a.style, { position: "fixed", left: "16px", top: "12px", zIndex: "10" });
  document.body.append(a);
}
// one page so far: open it at once; with more, ⚙ shows them as tiles
const nav = await panel.nav().catch(() => null);
const pages = nav?.pages ?? [];
if (pages.length === 1) await settings.page(pages[0], () => void settings.open());
else await settings.open();
