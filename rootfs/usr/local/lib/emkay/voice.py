"""Emkay speaks the language it hears: phoonnx' voice follows the language.

    voice.py            set the voice for the language, if it is wrong
                        (emkay-voice.service, at the start and whenever
                        emkay's mycroft.conf changes – emkay-voice.path)

As emkay, on emkay's virtualenv.

The voices are Emkay's own list, phoonnx_voices.py, taken from the Emkay the
image is built from (tools/build.sh): Emkay is Miro and Emkayla is Dii in
every language they have, a free voice where they don't (emkay-voice/emkay
#490, #494). Who speaks is `who` in the plugin's settings, as in Emkay:
"emkay" (the default), "emkayla" or "free".

A device speaks one language, so the voice is named outright (`voice`), with
its pace (`length_scale`: Danish Miro is slowed down) and its speaker where a
voice has several. What is named here is one of Emkay's voices; a voice that
isn't – one the user chose in mycroft.conf, or the house's – is left alone,
and so is a pace that isn't one of Emkay's.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phoonnx_voices as pv  # noqa: E402 - Emkay's list, beside this file

USER_CONF = Path.home() / ".config/mycroft/mycroft.conf"
SYSTEM_CONF = Path("/etc/mycroft/mycroft.conf")
PHOONNX = "ovos-tts-plugin-phoonnx"

#: every voice Emkay names: what this file may change
OURS = {v for voices in (pv.VOICES, *pv.WHO.values()) for v in voices.values()}


def _read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def who(conf):
    """"emkay", "emkayla" or "free"; Emkay where Emkayla has no voice in the language."""
    name = pv.who(conf, PHOONNX)
    return name if pv.has(name, conf.get("lang") or "en-US") else "emkay"


def settings(lang, name="emkay", voice=None):
    """What the plugin is told for a language: {"voice", "length_scale"?, "speaker"?}.
    `voice` is one named elsewhere (the house's); otherwise Emkay's for the language."""
    voice = voice or pv.voice_for(lang, name) or pv.voice_for("en", name)
    out = {"voice": voice}
    if voice in pv.PACE:
        out["length_scale"] = pv.PACE[voice]
    if voice in pv.SPEAKERS:
        out["speaker"] = pv.SPEAKERS[voice]
    return out


def voice_for(lang, house_voice=None):
    """The voice for a language, or the house's when it names one."""
    return house_voice or settings(lang)["voice"]


def fix(user_conf=USER_CONF, system_conf=SYSTEM_CONF):
    """Set the voice for Emkay's language if it is wrong. Returns the voice
    set, or None when nothing was changed."""
    user, system = _read(user_conf), _read(system_conf)
    tts = {**system.get("tts", {}), **user.get("tts", {})}
    if tts.get("module") != PHOONNX:
        return None                       # another TTS: its own business
    own = {**system.get("tts", {}).get(PHOONNX, {}), **user.get("tts", {}).get(PHOONNX, {})}
    lang = user.get("lang") or system.get("lang") or "en-US"
    current = own.get("voice")
    mine = not current or current == "default" or current in OURS
    want = settings(lang, who({"lang": lang, "tts": {PHOONNX: own}}), None if mine else current)
    mine_too = {"length_scale": set(pv.PACE.values()), "speaker": set(pv.SPEAKERS.values())}
    changes, gone = {}, []
    if want["voice"] != current:
        changes["voice"] = want["voice"]
    for key, ours in mine_too.items():
        if key in want and own.get(key) != want[key] and (own.get(key) is None or own.get(key) in ours):
            changes[key] = want[key]
        elif key not in want and own.get(key) in ours:
            gone.append(key)
    if not changes and not gone:
        return None
    mine_conf = user.setdefault("tts", {}).setdefault(PHOONNX, {})
    mine_conf.update(changes)
    for key in gone:
        mine_conf.pop(key, None)
    user_conf.parent.mkdir(parents=True, exist_ok=True)
    user_conf.write_text(json.dumps(user, indent=2, ensure_ascii=False))
    return want["voice"]


# --- the voice page (emkay-voice): Emkay's own page, from the same Emkay -------------------

#: what the page calls who speaks ("free": the voice's own name)
NAMES = {"emkay": "Emkay", "emkayla": "Emkayla", "free": ""}
STT_NAMES = {"ovos-stt-plugin-onnx-asr": "OpenVoiceOS onnx-asr"}


def _merged(user_conf, system_conf):
    user, system = _read(user_conf), _read(system_conf)
    conf = {**system, **user}
    conf["tts"] = {**system.get("tts", {}), **user.get("tts", {})}
    conf["tts"][PHOONNX] = {**system.get("tts", {}).get(PHOONNX, {}), **user.get("tts", {}).get(PHOONNX, {})}
    conf["stt"] = {**system.get("stt", {}), **user.get("stt", {})}
    return conf


def _short(voice):
    """"OpenVoiceOS/pipertts_en-GB_miro" -> "pipertts_en-GB_miro", as Hugging Face calls it."""
    return str(voice or "").split("/")[-1]


def state(user_conf=USER_CONF, system_conf=SYSTEM_CONF):
    """What Emkay's voice page shows (emkay's voice_page.state): who speaks and the
    voice's licence; the ears are the device's own and are only shown."""
    conf = _merged(user_conf, system_conf)
    lang = conf.get("lang") or "en-US"
    module = conf["tts"].get("module") or ""
    stt = conf["stt"].get("module") or ""
    out = {"stt_now": STT_NAMES.get(stt, stt), "stt_get": False, "stt_busy": False,
           "stt_use": False, "stt_back": False, "error_stt": "", "error_tts": ""}
    emkayla = pv.has("emkayla", lang)
    if module != PHOONNX:
        return out | {"tts_now": module, "tts_licence": "", "tts_nc": False, "say_emkay": True,
                      "say_emkayla": emkayla, "say_free": True, "only_emkay": not emkayla}
    name = who(conf)
    current = conf["tts"][PHOONNX].get("voice")
    own = current if current and current != "default" and current not in OURS else None
    voice = own or settings(lang, name)["voice"]
    lic = pv.licence(voice)
    return out | {"tts_now": own or NAMES[name] or _short(voice),
                  "tts_licence": f"{lic} ({_short(voice)})", "tts_nc": lic == pv.NC_ND,
                  "say_emkay": name != "emkay", "say_emkayla": emkayla and name != "emkayla",
                  "say_free": name != "free", "only_emkay": not emkayla}


def choose(name, user_conf=USER_CONF, system_conf=SYSTEM_CONF):
    """Who speaks: "emkay", "emkayla" or "free". Returns whether anything changed."""
    if name not in pv.WHO:
        raise ValueError(f"no such voice: {name}")
    user = _read(user_conf)
    tts = user.setdefault("tts", {})
    own = tts.setdefault(PHOONNX, {})
    if tts.get("module", PHOONNX) == PHOONNX and own.get("who") == name:
        return False
    tts["module"] = PHOONNX
    own["who"] = name
    user_conf.parent.mkdir(parents=True, exist_ok=True)
    user_conf.write_text(json.dumps(user, indent=2, ensure_ascii=False))
    fix(user_conf, system_conf)
    return True


if __name__ == "__main__":
    v = fix()
    print(f"Emkay speaks with {v} now" if v else "the voice fits the language")
    sys.exit(0)
