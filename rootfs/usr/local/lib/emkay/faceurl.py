"""
What the face (ovos-gui-web) is told about this device, in its address: the
language, Emkay's corner chips (listening, "what happened?") and where it
hears, thinks and speaks – so the chips say "in the house" when the house
does it. The screen (screen_server.py, /face) and the face on the network
(face_web.py) ask here.
"""
import json
import subprocess
import urllib.parse
from pathlib import Path

USER_CONF = Path.home() / ".config/mycroft/mycroft.conf"
SYS_CONF = Path("/etc/mycroft/mycroft.conf")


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


def params():
    conf = _conf()
    q = {"face": "emkay", "speech": "always", "captions": "0",
         "corners": "listen,activity", "lang": conf.get("lang") or "en-US"}
    if _mode() == "house":
        q["think"] = "house"
        if conf.get("emkay_house_speech"):     # house.speech_in_house: the house hears and speaks
            q["hear"] = q["voice"] = "house"
    return urllib.parse.urlencode(q, safe=",")
