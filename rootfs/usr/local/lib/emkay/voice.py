"""Emkay speaks the language it hears: Piper's voice follows the language.

    voice.py            set the voice for the language, if it is wrong
                        (emkay-voice.service, at the start and whenever
                        emkay's mycroft.conf changes – emkay-voice.path)

As emkay, on emkay's virtualenv.

Piper's "default" voice picks by a short name, and two languages can share
one: Danish's "talesyntese-medium" is also Norwegian's, so a Danish Emkay
spoke Norwegian (ovos-tts-plugin-piper, archived; phoonnx replaces it). So
the voice is named, as Emkay in a browser names it (emkay-voice/emkay
web/brains/hivemind-brain.js VOICES): when the voice is "default" or belongs
to another language than Emkay's, it is set to the language's own. A voice
chosen for the language – another Danish voice, say – is left alone.
"""
import json
import sys
from pathlib import Path

USER_CONF = Path.home() / ".config/mycroft/mycroft.conf"
SYSTEM_CONF = Path("/etc/mycroft/mycroft.conf")
PIPER = "ovos-tts-plugin-piper"

VOICES = {
    "en": "en_GB-alan-low", "da": "da_DK-talesyntese-medium", "de": "de_DE-thorsten-medium",
    "es": "es_ES-davefx-medium", "fr": "fr_FR-siwis-medium", "it": "it_IT-paola-medium",
    "nl": "nl_NL-pim-medium", "pt-pt": "pt_PT-tugão-medium", "pt-br": "pt_BR-faber-medium",
    "ca": "ca_ES-upc_ona-medium", "sv": "sv_SE-nst-medium", "nb": "no_NO-talesyntese-medium",
    "eu": "eu_ES-antton-medium",
}
#: a language and the language Piper files its voices under
SAME = {"nb": "no", "no": "no"}


def voice_for(lang, house_voice=None):
    if house_voice:
        return house_voice
    lang = lang.lower()
    return VOICES.get(lang) or VOICES.get(lang.split("-")[0])


def _read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _base(lang):
    b = lang.lower().replace("_", "-").split("-")[0]
    return SAME.get(b, b)


def speaks(voice, lang):
    """Whether a Piper voice (da_DK-talesyntese-medium) speaks the language."""
    return bool(voice) and voice != "default" and _base(voice) == _base(lang)


def fix(user_conf=USER_CONF, system_conf=SYSTEM_CONF):
    """Set the voice for Emkay's language if it is wrong. Returns the voice
    set, or None when nothing was changed."""
    user, system = _read(user_conf), _read(system_conf)
    lang = user.get("lang") or system.get("lang") or "en-US"
    tts = {**system.get("tts", {}), **user.get("tts", {})}
    if tts.get("module", PIPER) != PIPER:
        return None                       # another TTS: its own business
    current = {**system.get("tts", {}).get(PIPER, {}), **user.get("tts", {}).get(PIPER, {})}.get("voice")
    if current == "default" and _base(lang) == "en":
        return None                       # Piper's default for English is Alan, Emkay's English voice
    if speaks(current, lang):
        return None
    voice = voice_for(lang)
    if not voice:
        return None
    user.setdefault("tts", {}).setdefault(PIPER, {})["voice"] = voice
    user_conf.parent.mkdir(parents=True, exist_ok=True)
    user_conf.write_text(json.dumps(user, indent=2, ensure_ascii=False))
    return voice


if __name__ == "__main__":
    v = fix()
    print(f"Emkay speaks with {v} now" if v else "the voice fits the language")
    sys.exit(0)
