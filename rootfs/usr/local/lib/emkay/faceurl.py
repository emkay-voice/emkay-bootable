"""
What the face (ovos-gui-web) is told about this device, in its address: the
language, Emkay's corners (listening, "what happened?", the house's buttons) and where it
hears, thinks and speaks – so the chips say "in the house" when the house
does it. The screen (screen_server.py, /face) and the face on the network
(face_web.py) ask here.
"""
import json
import subprocess
import urllib.parse
from pathlib import Path

USER_CONF = Path.home() / ".config/mycroft/mycroft.conf"
#: the house's buttons (ovos-skill-home-panel) one tap away – a word can be misheard
HOME = {"en": "The house's buttons", "da": "Husets knapper", "de": "Die Tasten des Hauses",
        "sv": "Husets knappar", "nb": "Husets knapper", "nl": "De knoppen van het huis",
        "fr": "Les boutons de la maison", "es": "Los botones de la casa", "it": "I pulsanti della casa",
        "pt": "Os botões da casa", "ca": "Els botons de la casa", "gl": "Os botóns da casa",
        "eu": "Etxeko botoiak"}
SETTINGS = {"en": "Settings", "da": "Indstillinger", "de": "Einstellungen", "sv": "Inställningar", "nb": "Innstillinger", "nl": "Instellingen", "fr": "Réglages", "es": "Ajustes", "it": "Impostazioni", "pt": "Definições", "ca": "Configuració", "gl": "Configuración", "eu": "Ezarpenak"}
#: ⚙ – the device's own page (where Emkay thinks, Speaker or Display, the face, the update);
#: a touch on the screen is being in the room, so no code; ?back= brings you back here
DEVICE_PAGE = "http://127.0.0.1/?back={here}"
SYS_CONF = Path("/etc/mycroft/mycroft.conf")
#: the face the device shows (one of ovos-gui-web's packs, chosen on the device's page or in
#: Home Assistant) – the same in every mode, Emkay Assist's face too
FACE = Path.home() / ".config/emkay/face"
#: ovos-gui-web's bundled packs, and the names they are shown by
FACES = {"emkay": "Emkay", "visage": "Visage", "mark1": "Mark 1", "buddy": "Buddy", "robot": "Robot",
         "retro": "Retro", "scanner": "Scanner", "orbit": "Orbit", "pod": "Pod", "led": "LED",
         "camera": "Camera", "hybrid": "Hybrid"}


def face():
    try:
        name = FACE.read_text().strip()
    except OSError:
        return "emkay"
    return name if name in FACES else "emkay"


def _conf():
    conf = {}
    for path in (SYS_CONF, USER_CONF):
        try:
            conf.update(json.loads(path.read_text()))
        except (OSError, ValueError):
            pass
    return conf


def _mode():
    try:
        return subprocess.run(["/usr/local/bin/emkay-house", "mode"], capture_output=True,
                              text=True, timeout=5).stdout.strip() or "self"
    except (OSError, subprocess.SubprocessError):
        return "self"


def corners(conf, mode):
    """The same corners in every mode, as in Emkay: "what happened?" top left, listening and
    ⚙ (the device's own page) top right, and – where home-panel runs on the device (here, or
    as a display with the house or Home Assistant) – the house's buttons bottom left. Bottom
    right is left to the face. Who is here (ovos-people-plugin) stands top middle once somebody
    is on the house's list; ovos-gui-web shows nothing there until the plugin says so."""
    lang = str(conf.get("lang") or "en").lower().split("-")[0]
    items = [{"name": "listen"}, {"name": "activity"}, {"name": "badge:people"},
             {"name": "device", "slot": "top-right", "icon": "⚙", "label": SETTINGS.get(lang, SETTINGS["en"]),
              "open": DEVICE_PAGE}]
    if mode == "self" or mode in ("house", "ha") and conf.get("emkay_hybrid"):
        items.append({"name": "home", "slot": "bottom-left", "icon": "⌂",
                      "label": HOME.get(lang, HOME["en"]), "open": "send:ovos.homepanel.show"})
    return json.dumps(items, ensure_ascii=False, separators=(",", ":"))


def params():
    conf = _conf()
    mode = _mode()
    q = {"face": face(), "speech": "always", "captions": "0",
         # skills' own pages (gui/web/<page>.json), from OVOS' GUI cache (screen_server.py)
         "pages": "http://127.0.0.1:8099/gui/{skill}/web/{page}.json",
         "corners": corners(conf, mode), "lang": conf.get("lang") or "en-US"}
    if mode == "house":
        q["think"] = "house"
        if conf.get("emkay_house_speech"):     # house.speech_in_house: the house hears and speaks
            q["hear"] = q["voice"] = "house"
    elif mode == "ha":
        q["think"] = "ha"                        # a display: Home Assistant answers, the device hears and speaks
    return urllib.parse.urlencode(q, safe=",")
