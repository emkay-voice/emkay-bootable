"""The device's own settings as described pages (emkay-bootable#18).

Emkay, Emkay Home and a device look alike (emkay-voice/design, guide/one-look.md):
every setting is a page described in a controlpanel.json and drawn by
ovos-gui-web's settings shell. A device's own pages – where Emkay thinks,
Emkay Assist – must work in every mode, also with Home Assistant, when no
OpenVoiceOS and no control panel run. So the device's page (port 80,
house.py page) answers them itself, with the control panel's own HTTP API
under /panel/ (docs/for-other-uis.md in ovos-control-panel), and the
control panel's own code checks the files and maps each request to its
message (ovos_webui.described) – only the answers come from here, not the bus.

    GET  /panel/api/nav                    the menu: the device's pages
    GET  /panel/api/cp/<id>/page?lang=da   a page, checked, with its words
    POST /panel/api/cp/<id>/query          {"ref", "params"}
    POST /panel/api/cp/<id>/options        {"ref", "field"}
    POST /panel/api/cp/<id>/act            {"ref", "key"}
    POST /panel/api/cp/<id>/act-open       the same, for "privileged": false
    GET  /panel/api/cp/<id>/form?ref=      a form's values
    POST /panel/api/cp/<id>/form           {"ref", "values"}
    GET  /panel/static/i18n/<lang>.json    the panel's common words

There is no access token: what changes where Emkay thinks is confirmed with
the four digits the device says aloud, unless it comes from the device's own
screen (127.0.0.1) – being in the room.
"""
import json
import os
from pathlib import Path

PAGES = Path(os.environ.get("EMKAY_PAGES", "/usr/share/emkay/pages"))

#: message -> fn(data, here) -> answer; filled by the page server (house.py)
HANDLERS = {}
#: page id -> whether it is of use now (house.py: where Emkay thinks); all by default
SHOWN = lambda page_id: True  # noqa: E731


def _described():
    from ovos_webui import described
    return described


class Page:
    def __init__(self, root):
        d = _described()
        self.root = root
        self.raw = json.loads((root / "controlpanel.json").read_text())
        self.id = self.raw["id"]
        self.page, self.refs = d.check(self.raw, "emkay-bootable")
        self.strings = d.strings(root)
        self.page["en"] = d.english(self.raw, self.strings)
        self.icon = d.icon(root, self.raw.get("icon"))      # the tile's picture, as the panel's menu has it

    def nav(self):
        en = self.page["en"]
        title = self.raw.get("title")
        return {"id": self.id, "path": "/" + self.id, "key": title, "label": en.get(title, title),
                "group": self.raw.get("group", "device"), "icon": self.icon, "described": True,
                "order": self.raw.get("order", 100)}


_pages = None


def pages():
    global _pages
    if _pages is None:
        _pages = {}
        for root in sorted(p for p in PAGES.iterdir() if (p / "controlpanel.json").is_file()) if PAGES.is_dir() else []:
            try:
                page = Page(root)
                _pages[page.id] = page
            except Exception as e:  # noqa: BLE001 - a broken page is left out, and said
                print(f"devicepanel: {root.name}: {e}", flush=True)
    return _pages


class Refused(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status, self.detail = status, detail


def _ask(msg, data, here):
    fn = HANDLERS.get(msg)
    if fn is None:
        raise Refused(504, f"nothing answers {msg} here")
    try:
        answer = fn(dict(data), here)
    except (ValueError, LookupError) as e:
        raise Refused(400, str(e)[:300]) from None
    answer = answer if isinstance(answer, dict) else {}
    if answer.get("error"):
        raise Refused(400, str(answer["error"])[:300])
    return answer


def nav():
    ps = sorted((p for p in pages().values() if SHOWN(p.id)), key=lambda p: (p.raw.get("order", 100), p.id))
    return {"groups": [{"id": "device", "key": "nav.group.device", "label": "Device", "order": 1}],
            "pages": [p.nav() for p in ps], "pinned": [p.id for p in ps]}


def handle(method, path, query, body, here, host=""):
    """(status, answer) for a request under /panel/api/ (path without that prefix)."""
    d = _described()
    if method == "GET" and path == "nav":
        return 200, nav()
    if method == "GET" and path == "pages":
        return 200, [p.nav() for p in pages().values() if SHOWN(p.id)]
    parts = path.split("/")
    if len(parts) < 3 or parts[0] != "cp":
        return 404, {"detail": "not here"}
    page = pages().get(parts[1])
    if page is None:
        return 404, {"detail": "no such page"}
    what = "/".join(parts[2:])
    try:
        if method == "GET" and what == "page":
            code = (query.get("lang") or "en").replace("_", "-").lower().split("-")[0]
            table = dict(page.strings.get("en") or {}, **(page.strings.get(code) or {}))
            return 200, {"page": page.page, "lang": code, "strings": table}
        if method == "POST" and what == "query":
            decl = page.refs.get(str(body.get("ref", "")))
            if decl is None or not (decl["kind"] == "query" or decl["kind"] == "form" and "query" in decl["block"]):
                return 400, {"detail": "that part asks for nothing"}
            return 200, _ask(decl["block"]["query"], d._params(decl, body.get("params")), here)  # noqa: SLF001
        if method == "POST" and what == "options":
            decl = page.refs.get(str(body.get("ref", "")))
            field = next((f for f in (decl or {}).get("block", {}).get("fields", [])
                          if f["name"] == body.get("field")), None) if decl and decl["kind"] == "form" else None
            if not field or "options_from" not in field:
                return 400, {"detail": "that field has no options to ask for"}
            return 200, _ask(field["options_from"]["query"], {}, here)
        if method == "POST" and what in ("act", "act-open"):
            msg, data, decl = d.message_for(page.refs, str(body.get("ref", "")), body)
            if decl["kind"] == "query" or decl.get("download"):
                return 400, {"detail": "that part is not an action"}
            if decl.get("host"):
                # only a plain name or address, as the panel does (framing._hostname)
                h = (host or "").strip()
                name = h[:h.find("]") + 1] if h.startswith("[") else h.split(":")[0]
                data["host"] = name if name and all(c.isalnum() or c in ".-[]:" for c in name) else ""
            return 200, _ask(msg, data, here)
        if method == "GET" and what == "form":
            decl = page.refs.get(query.get("ref", ""))
            if decl is None or decl["kind"] != "form":
                return 400, {"detail": "that part is not a form"}
            block = decl["block"]
            values = _ask(block["query"], {}, here) if "query" in block else {}
            out = {f["name"]: values.get(f["name"], f.get("default")) for f in block["fields"]
                   if values.get(f["name"], f.get("default")) is not None}
            if block.get("show"):
                cond = block["show"]
                shown = bool(values.get(cond.lstrip("!")))
                return 200, {"values": out, "shown": shown != cond.startswith("!")}
            return 200, {"values": out}
        if method == "POST" and what == "form":
            decl = page.refs.get(str(body.get("ref", "")))
            if decl is None or decl["kind"] != "form" or "send" not in decl["block"]:
                return 400, {"detail": "that part is not a form"}
            values = d.form_values(decl, body.get("values"))
            return 200, _ask(decl["block"]["send"], values, here)
    except d.DescribedError as e:
        return 400, {"detail": str(e)}
    except Refused as e:
        return e.status, {"detail": e.detail}
    return 404, {"detail": "not here"}


def nav_icon(name):
    """One of the control panel's own menu icons (static/nav/…): the stand-in for a page
    without its own, and All settings' – the bytes, or None."""
    from ovos_webui import __file__ as webui
    if not name.endswith(".svg") or "/" in name or name.startswith("."):
        return None
    f = Path(webui).parent / "static" / "nav" / name
    return f.read_bytes() if f.is_file() else None


def i18n(lang):
    """The control panel's common words (Save, Done …) in a language."""
    from ovos_webui import __file__ as webui
    short = "".join(c for c in (lang or "en").lower().split(".")[0].split("-")[0] if c.isalpha())[:8] or "en"
    f = Path(webui).parent / "static" / "i18n" / f"{short}.json"
    try:
        words = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except ValueError:
        words = {}
    # and the device's pages' titles in it: the menu's tiles are named from these words (nav's "key")
    for page in pages().values():
        title = page.raw.get("title")
        said = (page.strings.get(short) or {}).get(title)
        if title and said:
            words[title] = said
    return json.dumps(words, ensure_ascii=False).encode()
