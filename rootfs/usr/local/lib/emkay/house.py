"""Emkay with the house: this device is the ears, the voice and the face, and
an Emkay Home thinks.

    emkay-house status              where Emkay thinks, and with which house
    emkay-house is self|house       for systemd's ExecCondition (exit 0 or 1)
    emkay-house find                the Emkay Homes on this network
    emkay-house pair LINK           pair with a house and think with it: the
                                    house's "Add an Emkay" link
                                    (http://<house>/#t=…), or a pairing link
                                    (…#hivemind=…)
    emkay-house self | house | ha   think here, with the paired house, or with
                                    Home Assistant (Emkay Assist)
    emkay-house mode                where it thinks now (self, house, ha, setup)
    emkay-house forget              forget the house and think here
    emkay-house run                 the bridge (emkay-house.service)
    emkay-house ha-refused WHY      Home Assistant was turned away by the encryption ("no key",
                                    "another key"): say, show and tell Home Assistant where the
                                    key is – once a day at most (emkay-esphome, #25)
    emkay-house page [PORT]         the device's page, on port 80:
                                    http://emkay-NNNN.local
                                    (emkay-house-page.service)

As emkay, on emkay's virtualenv (/usr/local/bin/emkay-house).

The same as Emkay's HiveMind brain in a browser (emkay-voice/emkay
web/brains/hivemind-brain.js, emkay#11): the house's "Add an Emkay" gives a
one-time code, the device trades it for a HiveMind client of its own
(/api/redeem) and connects to hivemind-core at wss://<house>/hivemind. Here
OpenVoiceOS' own listener (wake word, speech recognition), ovos-audio (the
voice), PHAL (buttons, LEDs, volume) and the face stay on the device;
ovos-core – the skills, and most of the memory – does not run (its
ExecCondition asks `emkay-house is self`), and this bridge carries what was
heard up to the house and what the house says back down. The house's answers
reach this bus through hivemind-bus-client's own protocol, which also sends
back the replies to what the house asked (volume, the microphone).

Every change – pairing, thinking here or with the house, forgetting it – is
confirmed with four digits the device says aloud: only someone in the room
can make it listen for a house.
"""
import base64
import hashlib
import io
import json
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CONF = Path.home() / ".config/emkay"
HA_KEY = CONF / "ha-key"           # the Emkay device in Home Assistant: its ESPHome key (emkay-esphome makes the first)
HA_ENCRYPTION = CONF / "ha-encryption"   # "on" (also when missing) or "off" – emkay-ha-key.path follows it
HA_TOLD = CONF / "ha-key-told.json"   # when the device last said where its key is, and for which key
HOUSE = CONF / "house.json"       # the pairing link: host, port, path, key, password, siteId, lang …
CA = CONF / "house-ca.crt"        # the house's own root certificate (Caddy's tls internal)
MODE = CONF / "mode"              # "house" or "self"
FORM = CONF / "form"              # "display" (the default) or "speaker": what the device is when it thinks elsewhere
USER_CONF = Path.home() / ".config/mycroft/mycroft.conf"
STATE = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "emkay-house.json"   # the bridge: connected?

#: What goes up to the house – what Emkay Home lets a paired Emkay send
#: (emkay-home emkay_home/hive.py ALLOWED). Replies to the house's own
#: questions go up by themselves (hivemind-bus-client's slave protocol).
UP = ["recognizer_loop:utterance", "recognizer_loop:record_begin", "recognizer_loop:record_end",
      "recognizer_loop:audio_output_start", "recognizer_loop:audio_output_end"]

SAY = {
    "unreachable": {
        "en": "I can't reach the house right now.", "da": "Jeg kan ikke nå huset lige nu.",
        "de": "Ich erreiche das Haus gerade nicht.", "sv": "Jag når inte huset just nu.",
        "nb": "Jeg når ikke huset akkurat nå.", "nl": "Ik kan het huis nu niet bereiken.",
        "fr": "Je n'arrive pas à joindre la maison pour l'instant.",
        "es": "Ahora mismo no puedo llegar a la casa.", "it": "Ora non riesco a raggiungere la casa.",
        "pt": "Agora não consigo chegar à casa.", "ca": "Ara mateix no puc arribar a la casa.",
        "gl": "Agora mesmo non podo chegar á casa.", "eu": "Orain ezin dut etxera iritsi.",
    },
    "code": {
        "en": "The code is {0}. Again: {0}.", "da": "Koden er {0}. Igen: {0}.",
        "de": "Der Code ist {0}. Noch einmal: {0}.", "sv": "Koden är {0}. Igen: {0}.",
        "nb": "Koden er {0}. Igjen: {0}.", "nl": "De code is {0}. Nog een keer: {0}.",
        "fr": "Le code est {0}. Je répète : {0}.", "es": "El código es {0}. Otra vez: {0}.",
        "it": "Il codice è {0}. Di nuovo: {0}.", "pt": "O código é {0}. Outra vez: {0}.",
        "ca": "El codi és {0}. Un altre cop: {0}.", "gl": "O código é {0}. Outra vez: {0}.",
        "eu": "Kodea {0} da. Berriro: {0}.",
    },
    "hello": {
        "en": "Hello! This is how I sound.", "da": "Hej! Sådan lyder jeg.",
        "de": "Hallo! So klinge ich.", "sv": "Hej! Så här låter jag.",
        "nb": "Hei! Slik høres jeg ut.", "nl": "Hallo! Zo klink ik.",
        "fr": "Bonjour ! Voilà ma voix.", "es": "¡Hola! Así sueno yo.",
        "it": "Ciao! Ecco come suono.", "pt": "Olá! É assim que eu soo.",
        "ca": "Hola! Així sono jo.", "gl": "Ola! Así soo eu.",
        "eu": "Kaixo! Horrela entzuten naiz.",
    },
}


#: Home Assistant was turned away by the encryption (#25): where the key is – {0} the address,
#: {1} and {2} the device's page and its part (the page's own words, emkay-device's locale)
SAY.update({
    "ha_key": {
        "en": "Home Assistant is asking for my key. It is on my page, {0}, under {1}, {2}.",
        "da": "Home Assistant beder om min nøgle. Den står på min side, {0}, under {1}, {2}.",
        "de": "Home Assistant fragt nach meinem Schlüssel. Er steht auf meiner Seite, {0}, unter {1}, {2}.",
        "sv": "Home Assistant ber om min nyckel. Den finns på min sida, {0}, under {1}, {2}.",
        "nb": "Home Assistant ber om nøkkelen min. Den står på siden min, {0}, under {1}, {2}.",
        "nl": "Home Assistant vraagt om mijn sleutel. Die staat op mijn pagina, {0}, onder {1}, {2}.",
        "fr": "Home Assistant demande ma clé. Elle se trouve sur ma page, {0}, sous {1}, {2}.",
        "es": "Home Assistant pide mi clave. Está en mi página, {0}, en {1}, {2}.",
        "it": "Home Assistant chiede la mia chiave. È sulla mia pagina, {0}, sotto {1}, {2}.",
        "pt": "O Home Assistant pede a minha chave. Está na minha página, {0}, em {1}, {2}.",
        "ca": "Home Assistant demana la meva clau. És a la meva pàgina, {0}, a {1}, {2}.",
        "gl": "Home Assistant pide a miña chave. Está na miña páxina, {0}, en {1}, {2}.",
        "eu": "Home Assistantek nire gakoa eskatzen du. Nire orrian dago, {0}, {1}, {2} atalean.",
    },
    # the address aloud: emkay 7942 dot local
    "dot": {"en": "dot", "da": "punktum", "de": "Punkt", "sv": "punkt", "nb": "punktum", "nl": "punt",
            "fr": "point", "es": "punto", "it": "punto", "pt": "ponto", "ca": "punt", "gl": "punto",
            "eu": "puntu"},
    # in Home Assistant (a notification, Markdown): {0} the device, {1} its page, {2} and {3} where on it
    "ha_key_title": {
        "en": "Emkay {0} needs its key", "da": "Emkay {0} mangler sin nøgle",
        "de": "Emkay {0} braucht seinen Schlüssel", "sv": "Emkay {0} behöver sin nyckel",
        "nb": "Emkay {0} trenger nøkkelen sin", "nl": "Emkay {0} heeft zijn sleutel nodig",
        "fr": "Emkay {0} a besoin de sa clé", "es": "Emkay {0} necesita su clave",
        "it": "Emkay {0} ha bisogno della sua chiave", "pt": "O Emkay {0} precisa da sua chave",
        "ca": "Emkay {0} necessita la seva clau", "gl": "Emkay {0} precisa a súa chave",
        "eu": "Emkay {0}(e)k bere gakoa behar du",
    },
    "ha_key_note": {
        "en": "The Emkay device {0} is encrypted, and Home Assistant needs its key to reach it. "
              "The key is on the device's page, [{1}]({1}), under **{2} → {3}**. "
              "The page is unlocked with the code the device says aloud.",
        "da": "Emkay-enheden {0} er krypteret, og Home Assistant skal bruge dens nøgle for at nå den. "
              "Nøglen står på enhedens side, [{1}]({1}), under **{2} → {3}**. "
              "Siden låses op med den kode, enheden siger højt.",
        "de": "Das Emkay-Gerät {0} ist verschlüsselt, und Home Assistant braucht seinen Schlüssel. "
              "Der Schlüssel steht auf der Seite des Geräts, [{1}]({1}), unter **{2} → {3}**. "
              "Die Seite wird mit dem Code entsperrt, den das Gerät laut sagt.",
        "sv": "Emkay-enheten {0} är krypterad, och Home Assistant behöver dess nyckel för att nå den. "
              "Nyckeln finns på enhetens sida, [{1}]({1}), under **{2} → {3}**. "
              "Sidan låses upp med koden som enheten säger högt.",
        "nb": "Emkay-enheten {0} er kryptert, og Home Assistant trenger nøkkelen for å nå den. "
              "Nøkkelen står på enhetens side, [{1}]({1}), under **{2} → {3}**. "
              "Siden låses opp med koden enheten sier høyt.",
        "nl": "Het Emkay-apparaat {0} is versleuteld, en Home Assistant heeft de sleutel nodig. "
              "De sleutel staat op de pagina van het apparaat, [{1}]({1}), onder **{2} → {3}**. "
              "De pagina gaat open met de code die het apparaat hardop zegt.",
        "fr": "L'appareil Emkay {0} est chiffré, et Home Assistant a besoin de sa clé. "
              "La clé se trouve sur la page de l'appareil, [{1}]({1}), sous **{2} → {3}**. "
              "La page se déverrouille avec le code que l'appareil dit à voix haute.",
        "es": "El dispositivo Emkay {0} está cifrado, y Home Assistant necesita su clave. "
              "La clave está en la página del dispositivo, [{1}]({1}), en **{2} → {3}**. "
              "La página se desbloquea con el código que el dispositivo dice en voz alta.",
        "it": "Il dispositivo Emkay {0} è cifrato, e Home Assistant ha bisogno della sua chiave. "
              "La chiave è sulla pagina del dispositivo, [{1}]({1}), sotto **{2} → {3}**. "
              "La pagina si sblocca con il codice che il dispositivo dice ad alta voce.",
        "pt": "O dispositivo Emkay {0} está cifrado, e o Home Assistant precisa da sua chave. "
              "A chave está na página do dispositivo, [{1}]({1}), em **{2} → {3}**. "
              "A página desbloqueia-se com o código que o dispositivo diz em voz alta.",
        "ca": "El dispositiu Emkay {0} està xifrat, i Home Assistant necessita la seva clau. "
              "La clau és a la pàgina del dispositiu, [{1}]({1}), a **{2} → {3}**. "
              "La pàgina es desbloqueja amb el codi que el dispositiu diu en veu alta.",
        "gl": "O dispositivo Emkay {0} está cifrado, e Home Assistant precisa a súa chave. "
              "A chave está na páxina do dispositivo, [{1}]({1}), en **{2} → {3}**. "
              "A páxina desbloquéase co código que o dispositivo di en voz alta.",
        "eu": "Emkay {0} gailua zifratuta dago, eta Home Assistantek bere gakoa behar du. "
              "Gakoa gailuaren orrian dago, [{1}]({1}), **{2} → {3}** atalean. "
              "Orria gailuak ozen esaten duen kodearekin desblokeatzen da.",
    },
})


def say(what, lang, *args):
    texts = SAY[what]
    return texts.get(lang.split("-")[0].lower(), texts["en"]).format(*args)


def device_lang():
    for path in (USER_CONF, Path("/etc/mycroft/mycroft.conf")):
        try:
            lang = json.loads(path.read_text()).get("lang")
            if lang:
                return lang
        except (OSError, ValueError):
            pass
    return "en-US"


# --- where Emkay thinks -----------------------------------------------------

def link():
    try:
        return json.loads(HOUSE.read_text())
    except (OSError, ValueError):
        return None


def can_self():
    """Whether there is memory to think here, with the whole Emkay: 3 GB or
    more (a Raspberry Pi with 4 GB). A Mark II's 2 GB isn't (#3, #10)."""
    try:
        kb = int(next(l.split()[1] for l in Path("/proc/meminfo").read_text().splitlines()
                      if l.startswith("MemTotal:")))
    except (OSError, StopIteration, ValueError):
        return False
    return kb >= 2900000


def offered():
    """Where this device can think: the house and Home Assistant always,
    here only with the memory for it."""
    return (["self"] if can_self() else []) + ["house", "ha"]


def mode():
    """self, house, ha – or setup: not chosen yet on a device that can't
    think itself. As /usr/local/bin/emkay-house answers it in the shell."""
    try:
        m = MODE.read_text().strip()
    except OSError:
        m = ""
    if m == "ha":
        return "ha"
    if m == "house" and HOUSE.exists():
        return "house"
    return "self" if can_self() else "setup"


def form():
    """What the device is when the house or Home Assistant thinks: display (its own
    skills in a small ovos-core) or speaker (ears, mouth and face).
    As /usr/local/bin/emkay-house answers it in the shell."""
    try:
        chosen = FORM.read_text().strip()
    except OSError:
        chosen = ""
    if chosen in ("speaker", "display"):
        return chosen
    # until chosen: a display with the house, Emkay Assist with Home Assistant (as before #22)
    try:
        return "speaker" if MODE.read_text().strip() == "ha" else "display"
    except OSError:
        return "display"


def is_assist(m=None, f=None):
    """Emkay Assist: Home Assistant thinks and the device is a speaker – Linux Voice
    Assistant runs instead of OpenVoiceOS."""
    return (m or mode()) == "ha" and (f or form()) == "speaker"


def display():
    """A display: the house or Home Assistant thinks, and the device keeps its own skills."""
    return mode() in ("house", "ha") and form() == "display"


def set_form(f):
    """Be a speaker or a display; the services follow, the system's through emkay-mode.path."""
    if f not in ("speaker", "display"):
        raise ValueError("speaker or display")
    CONF.mkdir(parents=True, exist_ok=True)
    FORM.write_text(f + "\n")
    switch(mode(), mode())


def set_mode(m):
    """Think somewhere else: the user services here; the system's (the
    panel, the screen, the board) follow through emkay-mode.path."""
    old = mode()
    CONF.mkdir(parents=True, exist_ok=True)
    # "auto": here if it can, else the start guide asks – written, not
    # removed, so emkay-mode.path sees it
    MODE.write_text((m or "auto") + "\n")
    switch(old, mode())


def _user(verb, *units):
    subprocess.run(["systemctl", "--user", "--no-block", verb, *[f"{u}.service" for u in units]], check=False)


def switch(old=None, new=None):
    """Start what the mode runs and stop the rest (emkay's user services).
    Emkay Assist (Home Assistant thinks, the device a speaker) runs Linux Voice
    Assistant and no OpenVoiceOS; the others run OpenVoiceOS – ovos-core here,
    emkay-house with the house, ovos-core beside it as a display, ovos-core with
    Home Assistant as its last stage as a display with Home Assistant – and
    neither until it is chosen."""
    new = new or mode()
    if is_assist(new):
        hybrid_conf(False)
        _user("stop", "ovos")             # every ovos-* is PartOf it, emkay-house too
        _user("start", "lva")
        return
    from_assist = subprocess.run(["systemctl", "--user", "is-active", "-q", "lva.service"]).returncode == 0
    if from_assist:
        _user("stop", "lva")
    if new != "house":
        speech_in_house(False)
    # a display with Home Assistant: the device's skills here, Home Assistant's
    # Assist answers the rest (ovos-assist-pipeline-plugin-brain, through the
    # Emkay device in Home Assistant); with the house the bridge writes its own
    changed = hybrid_conf(True, brain="ha") if new == "ha" else hybrid_conf(False) if new != "house" else False
    if from_assist:
        _user("start", "ovos")            # its wants start again; their ExecCondition picks
        return
    on = {"self": ["ovos-core"], "house": ["emkay-house"] + (["ovos-core"] if display() else []),
          "ha": ["ovos-core"], "setup": []}[new]
    off = [u for u in ("ovos-core", "emkay-house") if u not in on]
    _user("stop", *off)
    if changed and "ovos-core" in on:
        _user("restart", "ovos-core")
    elif on:
        _user("start", *on)


def bridge_state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def status():
    li = link() or {}
    return {"mode": mode(), "offered": offered(), "paired": bool(li), "house": li.get("host"), "name": li.get("siteId"),
            "connected": bool(bridge_state().get("connected")) if mode() == "house" else None}


# --- pairing ----------------------------------------------------------------

def _fragment(url):
    """A link's #a=…&b=… as a dict – unquoted, but a + stays a + (base64)."""
    out = {}
    for part in urllib.parse.urlsplit(url).fragment.split("&"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k] = urllib.parse.unquote(v)
    return out


def _hivemind(fragment_value):
    li = json.loads(base64.b64decode(fragment_value + "=" * (-len(fragment_value) % 4)))
    if not (li.get("host") and li.get("key") and li.get("password")):
        raise ValueError("not a pairing link")
    return li


def fingerprint(pem):
    """SHA-256 as phones and the house page show it (AA:BB:…), to compare by eye."""
    der = ssl.PEM_cert_to_DER_cert(pem)
    h = hashlib.sha256(der).hexdigest().upper()
    return ":".join(h[i:i + 2] for i in range(0, len(h), 2))


def _get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def check(text):
    """What a link leads to, before anything is changed: the house, its
    certificate's fingerprint (shown on the house page too) and its https port.
    Raises ValueError for something that isn't a house's link."""
    text = (text or "").strip()
    u = urllib.parse.urlsplit(text)
    frag = _fragment(text)
    if "hivemind" in frag:
        li = _hivemind(frag["hivemind"])
        return {"kind": "pairing", "host": li["host"], "link": li, "ca": None, "fingerprint": None}
    if not (u.scheme in ("http", "https") and u.hostname and frag.get("t")):
        raise ValueError("not an \"Add an Emkay\" link from an Emkay Home")
    base = f"http://{u.hostname}" + (f":{u.port}" if u.scheme == "http" and u.port else "")
    try:
        info = json.loads(_get(base + "/api/info"))
    except Exception as e:  # noqa: BLE001 - said on the page
        raise ValueError(f"the house at {u.hostname} did not answer ({e})") from e
    pem = None
    try:
        pem = _get(base + "/ca.crt").decode()
        if "BEGIN CERTIFICATE" not in pem:
            pem = None
    except Exception:  # noqa: BLE001 - a house with a certificate of its own has none
        pem = None
    return {"kind": "invite", "host": u.hostname, "code": frag["t"],
            "https_port": int(info.get("https_port") or 443),
            "ca": pem, "fingerprint": fingerprint(pem) if pem else None}


def pair(checked):
    """Trade the house's one-time code for a client of our own, keep it, and
    think with the house."""
    if checked["kind"] == "pairing":
        li = checked["link"]
    else:
        ctx = ssl.create_default_context()
        if checked["ca"]:
            ctx = ssl.create_default_context(cadata=checked["ca"])
        port = checked["https_port"]
        url = f"https://{checked['host']}" + ("" if port == 443 else f":{port}") + "/api/redeem"
        req = urllib.request.Request(url, data=json.dumps({"code": checked["code"]}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
                answer = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 410:
                raise ValueError("the code has been used or has run out – make a new one on the house page") from e
            raise ValueError(f"the house said no ({e.code})") from e
        li = _hivemind(_fragment(answer["url"])["hivemind"])
    return save(li, checked.get("ca"))


def save(li, ca=None):
    """Keep a house's pairing link (and its certificate), and think with it."""
    CONF.mkdir(parents=True, exist_ok=True)
    if ca:
        CA.write_text(ca)
    else:
        CA.unlink(missing_ok=True)
    HOUSE.write_text(json.dumps(li, indent=1))
    HOUSE.chmod(0o600)
    if li.get("lang"):
        set_lang(li["lang"], (li.get("speech") or {}).get("voice"))
    # a new house is a new HiveMind node: forget the old one's pinned key
    for old in (Path.home() / ".config/hivemind/emkay").glob("*"):
        if old.is_file():
            old.unlink()
    set_mode("house")
    return li


# --- finding the house, and asking to join --------------------------------

def _info(host, timeout=0.8):
    """An Emkay Home's /api/info at host, or None."""
    try:
        info = json.loads(_get(f"http://{host}/api/info", timeout))
    except Exception:  # noqa: BLE001 - most addresses are not a house
        return None
    return info if isinstance(info, dict) and "https_port" in info and "langs" in info else None


def find():
    """The Emkay Homes on this device's networks: every address of each /24
    asked for /api/info at once – a house answers in a moment, and a
    network of a home is small. The house needs no new service for it."""
    import ipaddress
    from concurrent.futures import ThreadPoolExecutor
    mine, hosts = set(), []
    out = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"],
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        parts = line.split()
        if "inet" not in parts:
            continue
        iface = ipaddress.ip_interface(parts[parts.index("inet") + 1])
        if iface.network.prefixlen < 22 or iface.ip.is_loopback:
            continue
        mine.add(str(iface.ip))
        net = ipaddress.ip_network(f"{iface.ip}/24", strict=False)
        hosts += [str(h) for h in net.hosts()]
    hosts = [h for h in dict.fromkeys(hosts) if h not in mine]
    with ThreadPoolExecutor(64) as pool:
        found = [(h, i) for h, i in zip(hosts, pool.map(_info, hosts)) if i]
    return [{"host": h, "ready": bool(i.get("setup_done")), "lang": i.get("lang")} for h, i in found]


def _my_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))      # no packet is sent: it only picks the way out
            return s.getsockname()[0]
    except OSError:
        return None


def model():
    """What this device is, for the house page ("Mycroft Mark II")."""
    try:
        kind = dict(l.split("=", 1) for l in Path("/etc/emkay-release").read_text().splitlines() if "=" in l).get("EMKAY_KIND")
    except OSError:
        kind = None
    if kind == "mark2":
        return "Mycroft Mark II"
    try:
        return Path("/proc/device-tree/model").read_text().strip("\0").strip()
    except OSError:
        return "Emkay"


class Asking:
    """Asking a house to join: the house page shows this device, someone
    there lets it in (or not), and this device fetches its pairing link."""
    def __init__(self):
        self.lock = threading.Lock()
        self.state = None            # {"host", "state": asking|waiting|in|refused|gone|failed, "error"}

    def get(self):
        with self.lock:
            return dict(self.state) if self.state else None

    def _set(self, **kw):
        with self.lock:
            self.state = {**(self.state or {}), **kw}

    def start(self, host, name):
        # already asking (a second touch, the phone and the screen at once):
        # that question stands – the house shouldn't see this device twice
        cur = self.get()
        if cur and cur.get("state") in ("asking", "waiting") and cur.get("host") == host:
            return
        self._set(host=host, name=name, state="asking", error=None)
        try:
            self._ask(host, name)
        except Exception:
            self._set(state=None)
            raise

    def _ask(self, host, name):
        info = _info(host, 5)
        if not info:
            raise ValueError(f"no Emkay Home answers at {host}")
        if not info.get("setup_done"):
            raise ValueError("that house isn't set up yet – open its page first")
        try:
            pem = _get(f"http://{host}/ca.crt").decode()
            pem = pem if "BEGIN CERTIFICATE" in pem else None
        except Exception:  # noqa: BLE001 - a house with a certificate of its own
            pem = None
        port = int(info.get("https_port") or 443)
        base = f"https://{host}" + ("" if port == 443 else f":{port}")
        ctx = ssl.create_default_context(cadata=pem) if pem else ssl.create_default_context()
        req = urllib.request.Request(base + "/api/join", method="POST",
                                     data=json.dumps({"name": name, "model": model()}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
                jid = json.loads(r.read())["id"]
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise ValueError("this house is too old to be asked – update Emkay Home, or use its link") from e
            raise ValueError(f"the house said no ({e.code})") from e
        self._set(host=host, name=name, state="waiting", error=None,
                  fingerprint=fingerprint(pem) if pem else None)
        threading.Thread(target=self._wait, args=(base, jid, ctx, pem), daemon=True).start()

    def _wait(self, base, jid, ctx, pem):
        end = time.time() + 600
        while time.time() < end:
            time.sleep(3)
            try:
                with urllib.request.urlopen(f"{base}/api/join?id={urllib.parse.quote(jid)}",
                                            timeout=15, context=ctx) as r:
                    answer = json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code == 410:
                    return self._set(state="gone")
                continue
            except Exception:  # noqa: BLE001 - the house restarting, Wi-Fi: ask again
                continue
            if answer.get("state") == "refused":
                return self._set(state="refused")
            if answer.get("url"):
                try:
                    li = _hivemind(_fragment(answer["url"])["hivemind"])
                    save(li, pem)
                    print(f"the house at {li['host']} let this Emkay in", flush=True)
                    return self._set(state="in")
                except Exception as e:  # noqa: BLE001 - said on the page
                    return self._set(state="failed", error=str(e))
        self._set(state="gone")


# Piper's voice, named for the language (voice.py: "default" made Danish Norwegian)
from voice import voice_for  # noqa: E402 - beside this file in /usr/local/lib/emkay


def formats_for(lang):
    """The clock and the date as the language has them: 24 hours and day-month-year,
    but 12 hours and month-day in American English, year first in Swedish and Basque."""
    code = (lang or "").lower().replace("_", "-")
    if code == "en-us":
        return {"time_format": "half", "date_format": "MDY"}
    if code.split("-")[0] in ("sv", "eu"):
        return {"time_format": "full", "date_format": "YMD"}
    return {"time_format": "full", "date_format": "DMY"}


def set_lang(lang, voice=None):
    """The house's language, so this device hears and speaks it too – with
    the house's own voice for it when the house names one."""
    try:
        conf = json.loads(USER_CONF.read_text()) if USER_CONF.exists() else {}
    except ValueError:
        return
    piper = conf.setdefault("tts", {}).setdefault("ovos-tts-plugin-piper", {})
    voice = voice_for(lang, voice)
    formats = formats_for(lang)
    if conf.get("lang") != lang or (voice and piper.get("voice") != voice) \
            or any(conf.get(k) != v for k, v in formats.items()):
        conf["lang"] = lang
        conf.update(formats)
        if voice:
            conf["tts"].setdefault("module", "ovos-tts-plugin-piper")
            piper["voice"] = voice
        USER_CONF.parent.mkdir(parents=True, exist_ok=True)
        USER_CONF.write_text(json.dumps(conf, indent=2))
        subprocess.run(["systemctl", "--user", "--no-block", "restart",
                        "ovos-listener.service", "ovos-audio.service", "ovos-core.service"], check=False)


def bus_emit(msg_type, data, wait=5):
    """One message on this device's OpenVoiceOS bus; False if it isn't running."""
    from ovos_bus_client import Message, MessageBusClient
    bus = MessageBusClient()
    bus.run_in_thread()
    try:
        if not bus.connected_event.wait(wait):
            return False
        bus.emit(Message(msg_type, data))
        time.sleep(0.5)
        return True
    finally:
        bus.close()


def forget():
    """Forget the house: the device thinks here, or asks again where."""
    HOUSE.unlink(missing_ok=True)
    CA.unlink(missing_ok=True)      # and away from the system's store (emkay-house-ca)
    try:    # no longer borrowing from it either (borrow_from_house)
        bus_emit("ovos.peers.house.leave", {})
    except Exception:  # noqa: BLE001 - OVOS isn't running: peers leaves nothing behind to use
        pass
    set_mode(None)


# --- speech in the house -----------------------------------------------------
#
# A device without the memory to think here (can_self) hears and speaks in the
# house too: Emkay Home serves speech recognition and Piper at /speech/stt/ and
# /speech/tts/ for a paired Emkay (its HiveMind key as a Bearer token), as it
# does for Emkay in a browser. OpenVoiceOS' own server plugins talk to a small
# proxy here, which adds the key and checks the house's own certificate
# authority – the plugins can do neither. The device keeps the wake word, the
# VAD and the playing; Piper stays as the fallback, so "I can't reach the
# house" is still said.

SPEECH_PORT = 8597
SPEECH_KEY = "emkay_house_speech"     # marks what speech_in_house wrote in USER_CONF


def house_speech(li):
    """Where the house hears and speaks, from its /api/house-info – or None."""
    ctx = ssl.create_default_context(cafile=str(CA)) if CA.exists() else ssl.create_default_context()
    port = int(li.get("port") or 443)
    base = f"https://{li['host']}" + ("" if port == 443 else f":{port}")
    req = urllib.request.Request(base + "/api/house-info", headers={"Authorization": f"Bearer {li['key']}"})
    try:
        with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
            info = json.loads(r.read())
    except (OSError, ValueError):
        return None
    sp = info.get("speech") or {}
    if info.get("speech_state") != "ready" or not sp.get("stt") or not sp.get("tts"):
        return None
    return {"stt": sp["stt"], "tts": sp["tts"].rstrip("/"), "ctx": ctx, "key": li["key"]}


# --- hybrid: a few skills of the device's own (docs/hybrid.md, #15) ---------

def borrow_from_house(li, local, every=300):
    """As a display the device plays music itself, like an Emkay that thinks for
    itself: its own OCP (HYBRID_PIPELINE) searches the house's music through
    ovos-media-provider-peer – the music folder, radio, YouTube – and its own
    ovos-media plays it. For that, ovos-PHAL-plugin-peers here joins the house
    with the house's code (/api/peers-code, for a paired Emkay's key). Asked
    again now and then, until the device is in the house."""
    from ovos_bus_client import Message
    port = int(li.get("port") or 443)
    url = f"https://{li['host']}" + ("" if port == 443 else f":{port}") + "/api/peers-code"
    ctx = ssl.create_default_context(cafile=str(CA)) if CA.exists() else ssl.create_default_context()
    while True:
        r = local.wait_for_response(Message("ovos.peers.get", {}), "ovos.peers.get.response", 5)
        if r and r.data.get("house"):
            return
        if r:
            try:
                req = urllib.request.Request(url, headers={"Authorization": f"Bearer {li['key']}"})
                with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
                    code = json.loads(resp.read()).get("code")
                if code:
                    local.emit(Message("ovos.peers.house.join", {"code": code}))
                    print("joining the house to borrow its music", flush=True)
            except (OSError, ValueError) as e:
                print(f"could not borrow from the house yet: {e}", flush=True)
        time.sleep(every)


def own_site(li):
    """Where this device stands, to the house: a site of its own, worked out
    from its access key. Emkay Home works out the same one (its emkays.py) and
    knows the room, so "turn off the light" is the light in this room."""
    return li.get("siteId") or "emkay-" + hashlib.sha256(li["key"].encode()).hexdigest()[:16]


HYBRID_KEY = "emkay_hybrid"          # marks what hybrid_conf wrote in USER_CONF
SKILL_INTENT = re.compile(r"^[^.:\s]+\.[^.:\s]+:")    # "ovos-skill-date-time.openvoiceos:what_time_is_it"
ASK = "emkay.house.ask"              # the house stage's match (emkay-house-pipeline)
FROM_HOUSE = "emkay_from_house"
#: the device's answers to the house's questions about it (emkay-home hive.py ALLOWED)
REPLIES = ("ovos.common_play.SEI.get.response", "mycroft.volume.get.response", "mycroft.mic.get_status.response",
           "ovos.common_play.status.response")
#: what the device's player (ovos-media) does: PLAYING, PAUSED or STOPPED, and what it plays
PLAYER_STATUS = "ovos.common_play.status.response"
PLAYER_KEYS = ("player_state", "media_state", "media_type")
#: the house's buttons (ovos-skill-home-panel here) ask the house's smart home, not the
#: device's own: these go up in this device's session, and the answers come back down
#: (emkay-home hive.py ALLOWED). The device's own ovos-PHAL-plugin-home is off meanwhile.
HOME_ASKS = ("ovos.home.get", "ovos.home.site.get", "ovos.home.set", "ovos.home.scene.activate")
HOME_PLUGIN = "ovos-PHAL-plugin-home"
#: who is here (ovos-people-plugin in the house): the badge in the screen's corner is kept there, and
#: comes down to this device alone
BADGE = ("ovos.gui-web.badge.get", "ovos.gui-web.badge.tap")
TAP = "gui.interaction"              # GUI-1 §7: a tap, up to the house (#16, emkay-home#106)
NAMESPACE = re.compile(r"^[\w-]+\.[\w-]+$")     # a skill's id: ovos-skill-weather.openvoiceos
EVENT = re.compile(r"^[\w.-]{1,80}$")     # context mark on what the bridge puts on this bus from the house
#: stop · the house when it waits for an answer · converse · the device skills · music · the house
HYBRID_PIPELINE = ["ovos-stop-pipeline-plugin-high", "emkay-house-pipeline-high", "ovos-converse-pipeline-plugin",
                   "ovos-padatious-pipeline-plugin-high", "ovos-adapt-pipeline-plugin-high",
                   # music is found and played here, the house's borrowed (borrow_from_house)
                   "ovos-ocp-pipeline-plugin-high", "emkay-house-pipeline-low"]
#: a display with Home Assistant: the same, with Home Assistant's Assist answering the rest
HA_PIPELINE = ["ovos-stop-pipeline-plugin-high", "ovos-converse-pipeline-plugin",
               "ovos-padatious-pipeline-plugin-high", "ovos-adapt-pipeline-plugin-high",
               "ovos-ocp-pipeline-plugin-high", "ovos-assist-pipeline-plugin-brain"]
#: the device's own skills: they show something without being asked, or are
#: about this device and this room; every other skill is the house's
DEVICE_SKILLS = ("ovos-skill-hygge", "ovos-skill-home-panel", "ovos-skill-date-time")


def _skill_ids():
    """The installed skills' ids – the names of their entry points only.
    OPM's find_skill_plugins() loads them, and loading every skill pulled
    numpy, scipy, lxml and the rest into the bridge for good (~60 MB)."""
    try:
        from importlib.metadata import entry_points
        return sorted({ep.name for group in ("opm.skill", "ovos.plugin.skill")   # the old name too
                       for ep in entry_points(group=group)})
    except Exception:  # noqa: BLE001 - without the list, nothing is turned off
        return []


def _own_skill_ids():
    """Skills one installed oneself from GitHub (Emkay Dev): they run on a display too –
    whoever installs a skill on the device wants it there."""
    try:
        from importlib.metadata import entry_points
        own = set()
        for group in ("opm.skill", "ovos.plugin.skill"):
            for ep in entry_points(group=group):
                try:
                    if ep.dist and ep.dist.read_text("direct_url.json"):
                        own.add(ep.name)
                except Exception:  # noqa: BLE001
                    pass
        return own
    except Exception:  # noqa: BLE001
        return set()


# ---- the house's buttons with Home Assistant as the brain (#23) ------------------------
#: Home Assistant's own login, made once on the phone (Emkay Assist's page server keeps it)
HA_LOGIN = Path.home() / ".config/emkay-assist/ha.json"
#: the house's buttons' own long-lived token, made from that login – the device's page never
#: shows it; Home Assistant lists it under the user's profile, where it can be deleted
HA_HOME = CONF / "ha-home.json"


def _ha_login():
    try:
        login = json.loads(HA_LOGIN.read_text())
    except (OSError, ValueError):
        return None
    t = login.get("tokens") or {}
    url = str(login.get("url") or t.get("hassUrl") or "").rstrip("/")
    if not (url and t.get("refresh_token") and t.get("clientId")):
        return None
    return url, t


def ha_home_ready():
    """The house's buttons have their token, for the Home Assistant the device is logged in to."""
    try:
        cur = json.loads(HA_HOME.read_text())
    except (OSError, ValueError):
        return False
    got = _ha_login()
    return bool(cur.get("token")) and (got is None or cur.get("url") == got[0])


def ha_home_token():
    """Make the house's buttons' token from Home Assistant's login – no second login. True when a
    new one was made (ovos-PHAL-plugin-home is then started again to take it)."""
    got = _ha_login()
    if got is None or ha_home_ready():
        return False
    url, t = got
    body = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": t["refresh_token"],
                                   "client_id": t["clientId"]}).encode()
    req = urllib.request.Request(url + "/auth/token", data=body,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15) as r:
        access = json.load(r)["access_token"]
    import websocket  # websocket-client, in OpenVoiceOS' venv as this page is
    ws = websocket.create_connection(re.sub(r"^http", "ws", url) + "/api/websocket", timeout=15)
    try:
        ws.recv()                                     # auth_required
        ws.send(json.dumps({"type": "auth", "access_token": access}))
        if json.loads(ws.recv()).get("type") != "auth_ok":
            raise ValueError("Home Assistant refused the login")
        # its name is one of a kind in Home Assistant: the device and the day
        ws.send(json.dumps({"id": 1, "type": "auth/long_lived_access_token", "lifespan": 3650,
                            "client_name": f"Emkay {socket.gethostname()} – house buttons "
                                           f"({time.strftime('%Y-%m-%d %H:%M')})"}))
        r = json.loads(ws.recv())
    finally:
        ws.close()
    if not r.get("success") or not r.get("result"):
        raise ValueError(str(r.get("error") or "no token"))
    CONF.mkdir(parents=True, exist_ok=True)
    fd = os.open(HA_HOME, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"url": url, "token": r["result"]}, f)
    return True


def watch_ha_home(every=30):
    """While the device is a display with Home Assistant: the token, as soon as there is a login."""
    def run():
        while True:
            try:
                if mode() == "ha" and form() == "display" and ha_home_token():
                    print("the house's buttons: a token from Home Assistant's login", flush=True)
                    _user("restart", "ovos-phal")
            except Exception as e:  # noqa: BLE001 - Home Assistant away a moment: next time
                print("the house's buttons' token:", e, flush=True)
            time.sleep(every)
    threading.Thread(target=run, name="ha-home", daemon=True).start()


def _ha_brand(conf, on):
    """Home Assistant as a brand of the device's home, from HA_HOME – only the one written here."""
    home = conf.setdefault("PHAL", {}).setdefault(HOME_PLUGIN, {})
    brands = home.setdefault("brands", {})
    if on:
        brands["homeassistant"] = {"enabled": True, "credentials_file": str(HA_HOME), "emkay": True}
    elif (brands.get("homeassistant") or {}).get("emkay"):
        brands.pop("homeassistant")
    if not brands:
        home.pop("brands")


def hybrid_conf(on, brain="house"):
    """A display: ovos-core with only the device's own skills, and the brain as
    its last stage – the house (HYBRID_PIPELINE) or Home Assistant (HA_PIPELINE):
    every other installed skill blacklisted. Only the keys written here are
    taken away again."""
    try:
        conf = json.loads(USER_CONF.read_text()) if USER_CONF.exists() else {}
    except ValueError:
        return False
    before = json.dumps(conf, sort_keys=True)
    if on:
        own = _own_skill_ids()
        others = [s for s in _skill_ids() if not s.split(".")[0] in DEVICE_SKILLS and s not in own]
        conf.setdefault("intents", {})["pipeline"] = HA_PIPELINE if brain == "ha" else HYBRID_PIPELINE
        conf.setdefault("skills", {})["blacklisted_skills"] = others
        if brain == "house":
            # the house's smart home answers (HOME_ASKS), not an empty one here
            conf.setdefault("PHAL", {}).setdefault(HOME_PLUGIN, {})["enabled"] = False
            _ha_brand(conf, False)
        else:
            conf.get("PHAL", {}).get(HOME_PLUGIN, {}).pop("enabled", None)
            # Home Assistant as the house's buttons' hub, with the token made from its login (#23)
            _ha_brand(conf, True)
            if conf.get("PHAL", {}).get(HOME_PLUGIN) == {}:
                conf["PHAL"].pop(HOME_PLUGIN)
        conf[HYBRID_KEY] = brain
    elif conf.pop(HYBRID_KEY, False):
        conf.get("intents", {}).pop("pipeline", None)
        conf.get("skills", {}).pop("blacklisted_skills", None)
        conf.get("PHAL", {}).get(HOME_PLUGIN, {}).pop("enabled", None)
        _ha_brand(conf, False)
        if conf.get("PHAL", {}).get(HOME_PLUGIN) == {}:
            conf["PHAL"].pop(HOME_PLUGIN)
        for k in ("intents", "skills", "PHAL"):
            if conf.get(k) == {}:
                conf.pop(k)
    if json.dumps(conf, sort_keys=True) == before:
        return False
    USER_CONF.parent.mkdir(parents=True, exist_ok=True)
    USER_CONF.write_text(json.dumps(conf, indent=2))
    return True


def speech_in_house(on):
    """Point this device's speech at the proxy (on) or back at its own (off).
    Only the keys it wrote itself are taken away again; the listener and the
    voice restart when anything changed."""
    try:
        conf = json.loads(USER_CONF.read_text()) if USER_CONF.exists() else {}
    except ValueError:
        return
    before = json.dumps(conf, sort_keys=True)
    local = f"http://127.0.0.1:{SPEECH_PORT}"
    if on:
        conf["stt"] = {"module": "ovos-stt-plugin-server", "fallback_module": "",
                       "ovos-stt-plugin-server": {"url": f"{local}/stt", "timeout": 15}}
        tts = conf.setdefault("tts", {})
        tts["module"] = "ovos-tts-plugin-server"
        tts["fallback_module"] = "ovos-tts-plugin-piper"
        tts["ovos-tts-plugin-server"] = {"host": f"{local}/tts", "v2": True}
        conf[SPEECH_KEY] = True
    elif conf.pop(SPEECH_KEY, False):
        conf.pop("stt", None)
        tts = conf.get("tts", {})
        tts.pop("ovos-tts-plugin-server", None)
        tts.pop("fallback_module", None)
        tts["module"] = "ovos-tts-plugin-piper"
    if json.dumps(conf, sort_keys=True) == before:
        return
    USER_CONF.parent.mkdir(parents=True, exist_ok=True)
    USER_CONF.write_text(json.dumps(conf, indent=2))
    subprocess.run(["systemctl", "--user", "--no-block", "restart",
                    "ovos-listener.service", "ovos-audio.service"], check=False)


def run_speech_proxy(where):
    """127.0.0.1:SPEECH_PORT: /stt to the house's speech recognition, /tts/…
    to its voice, with this Emkay's key. Only this device can ask."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Proxy(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _go(self, method):
            path, _, query = self.path.partition("?")
            if path == "/stt":
                url = where["stt"]
            elif path.startswith("/tts/"):
                url = where["tts"] + path[len("/tts"):]
            else:
                return self.send_error(404)
            if query:
                url += "?" + query
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else None
            headers = {"Authorization": f"Bearer {where['key']}"}
            if self.headers.get("Content-Type"):
                headers["Content-Type"] = self.headers["Content-Type"]
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers, method=method),
                                            timeout=30, context=where["ctx"]) as r:
                    data, status, ctype = r.read(), r.status, r.headers.get("Content-Type", "")
            except urllib.error.HTTPError as e:
                data, status, ctype = e.read(), e.code, e.headers.get("Content-Type", "")
            except OSError as e:
                print(f"speech in the house: {e}", file=sys.stderr, flush=True)
                return self.send_error(502)
            self.send_response(status)
            if ctype:
                self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._go("GET")

        def do_POST(self):
            self._go("POST")

    server = ThreadingHTTPServer(("127.0.0.1", SPEECH_PORT), Proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()


# --- the bridge -------------------------------------------------------------

def _write_state(**kw):
    try:
        STATE.write_text(json.dumps({**kw, "at": time.time()}))
    except OSError:
        pass


def run_bridge():
    from ovos_bus_client import Message, MessageBusClient
    from hivemind_bus_client.client import HiveMessageBusClient
    from hivemind_bus_client.identity import NodeIdentity
    from hivemind_bus_client.message import HiveMessage, HiveMessageType
    from websocket import WebSocketApp

    li = link()
    if not li:
        print("not paired with a house: emkay-house pair LINK", file=sys.stderr)
        return 1
    path = li.get("path") or "/hivemind"
    cafile = str(CA) if CA.exists() else None

    class House(HiveMessageBusClient):
        """hivemind-core behind the house's Caddy: at a path, with the
        house's own certificate authority."""
        def create_client(self):
            url = self.build_url(key=self.key, host=self.config.host, port=self.config.port,
                                 useragent=self.useragent, ssl=self.config.ssl)
            scheme, rest = url.split("://", 1)
            hostport, query = rest.split("?", 1)
            return WebSocketApp(f"{scheme}://{hostport}{path}?{query}", on_open=self.on_open,
                                on_close=self.on_close, on_error=self.on_error,
                                on_message=self.on_message)

        def _websocket_keepalive_options(self):
            options = super()._websocket_keepalive_options()
            if cafile:
                options["sslopt"] = {"ca_certs": cafile}
            return options

    local = MessageBusClient()
    local.run_in_thread()
    local.connected_event.wait()
    lang = li.get("lang") or device_lang()

    # the house asked something ("is it 3?") and waits for the answer: then the
    # device's pipeline sends the next sentence up before its own skills
    # (emkay-house-pipeline-high asks here, emkay.house.waiting)
    house_waits = {"until": 0.0}
    # the house skills that showed something on this screen: a tap on one goes up (#16)
    house_screens = set()

    class Down:
        """This device's bus, as the house's protocol sees it. What the
        house sends down comes in the house's session for this device, but
        the device's own services – the voice, music, PHAL – act only on
        the device's own session ("default"), so it is put on that one."""
        def __init__(self, bus):
            self._bus = bus
            # the house sends many messages under both their names (speak and
            # ovos.utterance.speak); this bus hears both as one, so the copy
            # would be said – or done – twice. Only the first goes on.
            try:
                from ovos_bus_names import Mirror
                self._mirror = Mirror()
            except ImportError:
                self._mirror = None

        def __getattr__(self, name):
            return getattr(self._bus, name)

        def emit(self, message, *args, **kwargs):
            if self._mirror and self._mirror.is_copy_of(message):
                return
            # a skill's intent in the house ("<skill_id>:<intent>") is the
            # house's to handle: a display has the same skill here (date and
            # time), which would answer it once more
            if SKILL_INTENT.match(message.msg_type or ""):
                return
            if message.msg_type in ("speak", "ovos.utterance.speak") and (message.data or {}).get("expect_response"):
                house_waits["until"] = time.time() + 20
            if message.msg_type.startswith("gui.") and isinstance(message.data, dict):
                ns = message.data.get("__from") or message.data.get("namespace")
                if isinstance(ns, str) and NAMESPACE.match(ns):
                    house_screens.add(ns)
            sess = (message.context or {}).get("session")
            if isinstance(sess, dict):
                message.context["session"] = {**sess, "session_id": "default"}
            message.context[FROM_HOUSE] = True      # not to be sent up again (stopped)
            return self._bus.emit(message, *args, **kwargs)

    # the face and the listener wait for the skills to be ready; here they
    # are in the house, so this device is ready when the bridge is
    def ready(m):
        local.emit(m.response({"status": True}))
    local.on("mycroft.skills.is_ready", ready)
    local.on("mycroft.skills.is_alive", ready)
    local.emit(Message("mycroft.skills.initialized"))
    local.emit(Message("mycroft.ready"))

    hm = House(key=li["key"], password=li["password"], host="wss://" + li["host"],
               port=int(li.get("port") or 443), useragent=f"Emkay {socket.gethostname()}",
               self_signed=False, identity=NodeIdentity(app_name="emkay", shared_fallback=False))
    _write_state(connected=False, host=li["host"])

    # a display: the device's own skills in a small ovos-core, the rest asked in
    # the house through its last stage (emkay-house-pipeline); a speaker: ears, mouth and face
    hyb = display()
    if hybrid_conf(hyb):
        # its skills and pipeline changed: ovos-core starts again with them (or stops, its unit asks)
        subprocess.run(["systemctl", "--user", "--no-block", "restart" if hyb else "stop", "ovos-core.service"],
                       check=False)
        # and PHAL, without the device's own smart home (HOME_ASKS go to the house's)
        subprocess.run(["systemctl", "--user", "--no-block", "restart", "ovos-phal.service"], check=False)
    print("a display: the device's own skills here, the rest in the house" if hyb else "a speaker", flush=True)

    # hear and speak in the house when this device hasn't the memory to think
    if not can_self():
        where = house_speech(li)
        if where:
            run_speech_proxy(where)
            speech_in_house(True)
            print(f"hears and speaks in the house ({where['stt']})", flush=True)
        else:
            speech_in_house(False)
            print("the house doesn't speak: this device hears and speaks itself", flush=True)

    def up(m):
        proto = getattr(hm, "protocol", None)
        dest = m.context.get("destination")
        dest = dest if isinstance(dest, list) else [dest]
        if m.msg_type not in REPLIES and proto is not None and getattr(proto, "node_id", None) in dest:
            return      # a reply to the house: its protocol sends it already
        if not hm.connected_event.is_set() or not hm.handshake_event.is_set():
            if m.msg_type == "recognizer_loop:utterance":
                local.emit(Message("speak", {"utterance": say("unreachable", lang), "lang": lang}))
            return
        ctx = {}
        if m.msg_type == ASK:
            # the house stage matched: the handler is done here (no "I don't
            # understand"), and the sentence goes up as the house hears one
            local.emit(m.forward("mycroft.skill.handler.start", {"name": "emkay-house"}))
            local.emit(m.forward("mycroft.skill.handler.complete", {"name": "emkay-house"}))
            m = Message("recognizer_loop:utterance", {"utterances": m.data.get("utterances") or [],
                                                      "lang": m.data.get("lang") or lang}, m.context)
        if m.msg_type in ("recognizer_loop:utterance", TAP) or m.msg_type in (*REPLIES, *HOME_ASKS, *BADGE):
            if m.msg_type != TAP and m.msg_type not in BADGE:
                house_waits["until"] = 0.0      # answered, or asked anew
            # the session the house last gave back (active skills, a skill
            # waiting for an answer), with this device's site and the
            # language it heard – as Emkay in a browser sends it
            # (hivemind.js); without a language the house hears English
            sess = dict(getattr(hm, "hub_session", None) or {})
            mode_ = sess.get("response_mode")
            if isinstance(mode_, dict) and mode_.get("expires_at", float("inf")) <= time.time():
                sess.pop("response_mode")
            sess.update(session_id=hm.session_id, site_id=own_site(li),
                        lang=m.data.get("lang") or lang)
            ctx["session"] = sess
        try:
            hm.emit(HiveMessage(HiveMessageType.BUS, Message(m.msg_type, m.data, ctx)))
        except (ValueError, RuntimeError) as e:
            print(f"could not send {m.msg_type} to the house: {e}", file=sys.stderr)
            if m.msg_type == "recognizer_loop:utterance":
                local.emit(Message("speak", {"utterance": say("unreachable", lang), "lang": lang}))

    # with the device's own ovos-core, the sentences go up from its last stage
    for t in ([ASK] + [u for u in UP if u != "recognizer_loop:utterance"]) if hyb else UP:
        local.on(t, up)

    def waiting(m):
        """emkay-house-pipeline-high: does the house wait for an answer?"""
        sess = getattr(hm, "hub_session", None) or {}
        mode_ = sess.get("response_mode") if isinstance(sess, dict) else None
        asked = isinstance(mode_, dict) and mode_.get("expires_at", 0) > time.time()
        local.emit(m.response({"waiting": asked or house_waits["until"] > time.time()}))

    def stopped(m):
        """A stop the device took (its stop stage) goes up too, so the house stops
        what it plays and says for this device – stop goes both ways."""
        if (m.context or {}).get(FROM_HOUSE):
            return      # the house's own stop, come down: it is stopping already
        if (m.data or {}).get("intent_name") in ("stop", "global_stop") and m.data.get("utterance"):
            up(Message("recognizer_loop:utterance", {"utterances": [m.data["utterance"]],
                                                     "lang": m.data.get("lang") or lang}, m.context))

    def tapped(raw):
        """A tap on a house skill's screen goes up as GUI-1's gui.interaction (#16): ovos-gui
        here says it as the legacy <namespace>.<event>; the house hands it to the skill."""
        try:
            msg = json.loads(raw) if isinstance(raw, str) else None
        except ValueError:
            return
        if not isinstance(msg, dict):
            return
        msg_type = str(msg.get("type") or "")
        if (msg.get("context") or {}).get(FROM_HOUSE):
            return
        for ns in list(house_screens):
            if msg_type.startswith(ns + ".") and EVENT.match(msg_type[len(ns) + 1:]):
                up(Message(TAP, {"namespace": ns, "event": msg_type[len(ns) + 1:],
                                 "data": msg.get("data") or {}}, msg.get("context") or {}))
                return

    local.on("message", tapped)

    def replied(m):
        """The device's answer to a question the house asked it – which player it has (OCP's
        SEI), the volume, the microphone – goes up in this device's session in the house, at
        once: the house's OCP waits a second for the player, and its session must be this
        device's, not "default" (what the house's messages are put on here)."""
        if (m.context or {}).get(FROM_HOUSE):
            up(m)

    for t in REPLIES:
        local.on(t, replied)

    # what the device's player does, as the house last heard it
    played = {"status": None}

    def player_status(m):
        """A speaker: the device's player tells what it does when it changes – also an outside
        player it drives over MPRIS, such as Music Assistant's – and the house's OCP hears it in
        this device's session. Without it the house takes "pause", "next" and "stop" for nothing
        playing and lets them fall through to a fallback; with it, it sends them down to the
        player here. Only a change goes up."""
        if (m.context or {}).get(FROM_HOUSE):
            return      # the house asked: replied sends it
        status = {k: (m.data or {}).get(k) for k in PLAYER_KEYS if (m.data or {}).get(k) is not None}
        if "player_state" not in status or status == played["status"]:
            return
        if hm.connected_event.is_set() and hm.handshake_event.is_set():
            played["status"] = status
        up(Message(PLAYER_STATUS, status))

    if not hyb:     # a display has OCP here, in its own ovos-core
        local.on(PLAYER_STATUS, player_status)

    def home_asked(m):
        """The screen here asks the house: its smart home for the buttons (HOME_ASKS), who is here (BADGE)."""
        if not (m.context or {}).get(FROM_HOUSE):
            up(m)

    if hyb:
        for t in HOME_ASKS:
            local.on(t, home_asked)
    for t in BADGE:
        local.on(t, home_asked)
    if hyb:
        local.on("emkay.house.waiting", waiting)
        local.on("ovos.intent.matched", stopped)

    def watch():
        was = None
        while True:
            now = hm.connected_event.is_set() and hm.handshake_event.is_set()
            if now != was:
                _write_state(connected=now, host=li["host"])
                print(("connected to" if now else "waiting for") + f" the house at {li['host']}", flush=True)
                was = now
                if now:     # the screen asked when it came up, maybe before there was a house to ask
                    up(Message(BADGE[0], {"id": "people"}))
                    if not hyb:     # a house that came again knows nothing of the player here
                        played["status"] = None
                        local.emit(Message("ovos.common_play.status"))
            time.sleep(2)

    threading.Thread(target=watch, daemon=True).start()
    if hyb:
        threading.Thread(target=borrow_from_house, args=(li, local), daemon=True).start()
    try:
        hm.connect(bus=Down(local), site_id=own_site(li))     # retries until the house answers
    except ConnectionRefusedError as e:
        # the house no longer knows this Emkay (removed on the house page)
        print(f"the house refused this Emkay: {e}", file=sys.stderr)
        _write_state(connected=False, host=li["host"], refused=str(e))
        return 2
    while True:
        time.sleep(3600)


# --- the page ---------------------------------------------------------------

PAGE = Path("/usr/share/emkay/house/index.html")
CODE_SECONDS = 300


class Codes:
    """The four digits the device says aloud: one at a time, three tries, five minutes."""
    def __init__(self):
        self.lock = threading.Lock()
        self.code, self.expires, self.tries, self.said_at = None, 0, 0, 0

    def new(self):
        with self.lock:
            if time.time() - self.said_at < 10:
                raise ValueError("wait a moment before asking for a new code")
            self.code = f"{secrets.randbelow(10000):04d}"
            self.expires, self.tries, self.said_at = time.time() + CODE_SECONDS, 0, time.time()
            code = self.code
        lang = device_lang()
        speak(say("code", lang, ", ".join(code)), lang)

    def take(self, digits):
        with self.lock:
            if not self.code or time.time() > self.expires:
                raise ValueError("ask for a code first – the device says it aloud")
            self.tries += 1
            if str(digits).strip() != self.code:
                if self.tries >= 3:
                    self.code = None
                    raise ValueError("wrong code three times – ask for a new one")
                raise ValueError("wrong code")
            self.code = None


def qr_svg(text):
    """A QR code as SVG, for the start guide (python3-qrcode, Debian's)."""
    import importlib
    sys.path.append("/usr/lib/python3/dist-packages")
    qrcode = importlib.import_module("qrcode")
    svg = importlib.import_module("qrcode.image.svg")
    img = qrcode.make(text or " ", image_factory=svg.SvgPathFillImage, box_size=10, border=2)
    out = io.BytesIO()
    img.save(out)
    return out.getvalue()


def speak(text, lang):
    """Say it on the device: through OpenVoiceOS' voice when it runs, else – with
    Home Assistant, when no OpenVoiceOS runs – with Piper here, straight to the
    speaker, so the code is said in every mode."""
    if not is_assist():
        from ovos_bus_client import Message, MessageBusClient
        bus = MessageBusClient()
        bus.run_in_thread()
        if bus.connected_event.wait(5):
            bus.emit(Message("speak", {"utterance": text, "lang": lang}))
            time.sleep(0.5)
            bus.close()
            return
        bus.close()
    speak_here(text, lang)


def speak_here(text, lang):
    import tempfile
    from ovos_plugin_manager.tts import OVOSTTSFactory
    from voice import voice_for
    try:
        tts = OVOSTTSFactory.create({"module": "ovos-tts-plugin-piper", "lang": lang,
                                     "ovos-tts-plugin-piper": {"voice": voice_for(lang) or voice_for("en")}})
        with tempfile.NamedTemporaryFile(suffix=".wav") as wav:
            tts.get_tts(text, wav.name, lang=lang)
            subprocess.run(["pw-play", wav.name], check=False, timeout=60)
    except Exception as e:  # noqa: BLE001 - the page says to ask again; the journal says why
        print(f"could not say it here: {e!r}", file=sys.stderr, flush=True)


PANEL_PORT = 8088          # OpenVoiceOS' control panel, on the device only (emkay-panel.service)
ASSIST_PORT = 8089         # Emkay Assist's page, on the device only (emkay-assist-panel.service)
PANEL_SECONDS = 3600
PANEL_COOKIE = "emkay_panel"
#: one unlock for all of the device's pages (as Emkay's settings lock): the
#: code the device says aloud, once per visit – or kept in this browser
UNLOCK_COOKIE = "emkay_unlock"
UNLOCK_SECONDS = 30 * 60
UNLOCK_KEEP_SECONDS = 365 * 24 * 3600
UNLOCKS = CONF / "unlocks.json"


class Unlocks:
    """The browsers that said the code: sid -> until (kept ones on disk)."""
    def __init__(self):
        self.lock = threading.Lock()
        try:
            self.sids = {k: float(v) for k, v in json.loads(UNLOCKS.read_text()).items()}
        except (OSError, ValueError, AttributeError):
            self.sids = {}

    def _save(self):
        now = time.time()
        self.sids = {k: v for k, v in self.sids.items() if v > now}
        kept = {k: v for k, v in self.sids.items() if v - now > UNLOCK_SECONDS}
        try:
            UNLOCKS.write_text(json.dumps(kept))
            UNLOCKS.chmod(0o600)
        except OSError:
            pass

    def new(self, keep):
        sid = secrets.token_urlsafe(24)
        with self.lock:
            self.sids[sid] = time.time() + (UNLOCK_KEEP_SECONDS if keep else UNLOCK_SECONDS)
            self._save()
        return sid

    def ok(self, sid):
        with self.lock:
            return bool(sid) and self.sids.get(sid, 0) > time.time()

    def forget(self, sid):
        with self.lock:
            self.sids.pop(sid, None)
            self._save()
#: this page's own paths; the rest is the control panel's, when it is open
OWN = ("/", "/index.html", "/shell.js", "/icon.svg", "/favicon.ico", "/screen", "/ha-key")
OWN_PREFIX = ("/panel/", "/gui-web/", "/qr.svg", "/think/")
#: with Home Assistant, Emkay Assist's: its login coming back from Home Assistant …
ASSIST_PUBLIC = ("/auth/callback",)
#: … and, for the device's own screen only, the screen and the login it puts in the dashboard
ASSIST_HERE = ("/screen", "/session", "/status", "/assist-face.js", "/hygge", "/backlight")
ASSIST_HERE_PREFIX = ("/face/",)
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
       "transfer-encoding", "upgrade", "content-length", "date", "server"}


FULL_PORT = 8500           # the whole control panel, on the network (emkay-panel-full.service)
FULL_FLAG = CONF / "panel-full"     # "on" or "off" – emkay-panel-full.path follows it
MIN_KEY = 8                # the control panel's own shortest token (ovos_webui.auth)


def panel_token():
    """The control panel's token (webui.access_token) – the settings' code, as in Emkay."""
    try:
        return str(json.loads(USER_CONF.read_text()).get("webui", {}).get("access_token") or "")
    except (OSError, ValueError):
        return ""


def set_panel_token(key):
    try:
        conf = json.loads(USER_CONF.read_text())
    except (OSError, ValueError):
        conf = {}
    conf.setdefault("webui", {})["access_token"] = key
    USER_CONF.parent.mkdir(parents=True, exist_ok=True)
    USER_CONF.write_text(json.dumps(conf, indent=2, ensure_ascii=False))


def full_on():
    try:
        return FULL_FLAG.read_text().strip() == "on"
    except OSError:
        return False


def ha_encrypted():
    try:
        return HA_ENCRYPTION.read_text().strip() != "off"
    except OSError:
        return True


def ha_encryption(on, new=False):
    """The Emkay device in Home Assistant, encrypted or not – and with a new key. It starts again with it."""
    CONF.mkdir(parents=True, exist_ok=True)
    if new:
        made = HA_KEY.with_name(HA_KEY.name + ".new")
        made.unlink(missing_ok=True)
        with os.fdopen(os.open(made, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(base64.b64encode(secrets.token_bytes(32)).decode() + "\n")
        made.replace(HA_KEY)
    HA_ENCRYPTION.write_text("on\n" if on else "off\n")


#: the device's page in a language: its own words for the device's part and for Home Assistant's
DEVICE_LOCALE = Path("/usr/share/emkay/pages/emkay-device/locale")
HA_TELL_SECONDS = 24 * 3600       # Home Assistant tries again every few seconds; it is said once a day


def ha_key_where(lang):
    """Where the key is on the device's page, in its own words: ("Enheden", "I Home Assistant")."""
    lang = (lang or "en-us").lower()
    found = sorted(DEVICE_LOCALE.glob(f"{lang}/*.json")) or \
        sorted(DEVICE_LOCALE.glob(f"{lang.split('-')[0]}-*/*.json")) or sorted(DEVICE_LOCALE.glob("en-us/*.json"))
    try:
        words = json.loads(found[0].read_text(encoding="utf-8"))
    except (IndexError, OSError, ValueError):
        words = {}
    return words.get("device.title", "Device"), words.get("device.ha.title", "In Home Assistant")


def ha_key_address():
    return f"http://{socket.gethostname()}.local/"


def _key_mark():
    """Which key was told about – a hash, never the key itself."""
    import hashlib
    try:
        key = HA_KEY.read_text().strip()
    except OSError:
        key = ""
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def ha_refused(why, now=None):
    """Home Assistant was turned away ("no key" or "another key"): the device says where its
    key is, shows it on the screen, and – where it is logged in to Home Assistant (#23) – leaves
    a notification there. Once a day at most for the same key; a new key is told at once."""
    if not ha_encrypted():
        return False
    now = time.time() if now is None else now
    mark = _key_mark()
    try:
        told = json.loads(HA_TOLD.read_text())
    except (OSError, ValueError):
        told = {}
    if told.get("key") == mark and now - float(told.get("at") or 0) < HA_TELL_SECONDS:
        return False
    CONF.mkdir(parents=True, exist_ok=True)
    HA_TOLD.write_text(json.dumps({"at": now, "key": mark, "why": why}) + "\n")
    print(f"Home Assistant was turned away ({why}): telling where the key is", flush=True)
    lang = device_lang()
    page, part = ha_key_where(lang)
    name = socket.gethostname()
    try:
        _ask_root_screen("ha-key")
    except OSError as e:
        print(f"could not show it on the screen: {e}", file=sys.stderr, flush=True)
    try:
        ha_key_notify(lang, name, page, part)
    except Exception as e:  # noqa: BLE001 - the voice and the screen still tell it
        print(f"no notification in Home Assistant: {e!r}", file=sys.stderr, flush=True)
    spoken = f"{name.replace('-', ' ')} {say('dot', lang)} local"
    speak(say("ha_key", lang, spoken, page, part), lang)
    return True


def _ask_root_screen(what):
    """The screen shows the key's card ("ha-key") or goes back ("back") – emkay-ask-screen.path."""
    f = Path("/run/emkay-ask/screen")
    f.write_text(what + "\n")


def ha_key_notify(lang, name, page, part):
    """A notification in Home Assistant, with the house's buttons' token (ha-home.json), where the
    device has one: Home Assistant's own message only says it wants a key."""
    try:
        home = json.loads(HA_HOME.read_text())
    except (OSError, ValueError):
        return False
    if not (home.get("url") and home.get("token")):
        return False
    body = {"notification_id": f"emkay_{re.sub(r'[^a-z0-9]', '_', name.lower())}_key",
            "title": say("ha_key_title", lang, name),
            "message": say("ha_key_note", lang, name, ha_key_address(), page, part)}
    req = urllib.request.Request(home["url"].rstrip("/") + "/api/services/persistent_notification/create",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {home['token']}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10):
        return True


def bare_host(host):
    """The name in a Host header, without its port – the page is on port 80."""
    host = str(host or "").strip() or socket.gethostname() + ".local"
    return re.sub(r":\d+$", "", host) if not host.endswith("]") else host


def run_page(port=80):
    """The device's page: its settings as described pages, drawn as Emkay and Emkay
    Home draw theirs, with OpenVoiceOS' control panel – or, with Home Assistant,
    Emkay Assist's page – behind it, on the device only."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    codes = Codes()
    watch_ha_home()
    unlocks = Unlocks()
    asking = Asking()
    import devicepanel

    # the device's own pages (devicepanel.py, emkay-bootable#18): the same
    # work as this page's /api/…, answered for ovos-gui-web's settings shell
    def as_label(e):
        """The page's words for the code's errors (devicepanel draws a label in the reader's language)."""
        text = str(e)
        for start, key in (("ask for a code first", "where.err.code"), ("wrong code three", "where.err.three"),
                           ("wrong code", "where.err.wrong"), ("wait a moment", "where.err.wait")):
            if text.startswith(start):
                return ValueError(key)
        return e

    def take(data, here):
        if not here:
            try:
                codes.take(data.get("code"))
            except ValueError as e:
                raise as_label(e) from None

    def where_status(_d, _h):
        st = status()
        ask = asking.get() or {}
        return {**st, "house": st.get("house") or "", "link": "on" if st.get("connected") else "off",
                "can_self": can_self(), "asking": ask.get("state") in ("asking", "waiting"),
                "in_house": st.get("mode") == "house",
                "name": socket.gethostname(), "model": model(), "ip": _my_ip()}

    def where_code(_d, _h):
        try:
            codes.new()
        except ValueError as e:
            raise as_label(e) from None
        return {"seconds": CODE_SECONDS}

    def where_change(d, here):
        m = d.get("mode")
        if m not in ("self", "house", "ha"):
            raise ValueError("what should I do?")
        if m == "house" and not HOUSE.exists():
            raise ValueError("where.err.house")
        if m == "self" and not can_self():
            raise ValueError("where.err.small")
        take(d, here)
        set_mode(m)
        return {"ok": True}

    def where_form(d, here):
        f = d.get("form")
        if f not in ("speaker", "display"):
            raise ValueError("speaker or display")
        take(d, here)
        set_form(f)
        return {"ok": True}

    def where_houses(_d, _h):
        return {"items": [{"host": h["host"], "label": h["host"] + ("" if h.get("ready") else " …")} for h in find()]}

    def where_join(d, here):
        host = str(d.get("house") or "").strip()
        if not host:
            raise ValueError("which house?")
        take(d, here)
        asking.start(host, str(d.get("name") or "").strip()[:40] or socket.gethostname())
        return {"ok": True}

    def where_pair(d, here):
        checked = check(d.get("link"))
        take(d, here)
        pair(checked)
        return {"ok": True}

    def where_forget(d, here):
        take(d, here)
        forget()
        return {"ok": True}

    # Emkay Assist's page (emkay-assist): its settings live with Emkay Assist's own page server
    # (assist/panel.py on 127.0.0.1:8089, running with Home Assistant only), so they are asked there
    def assist(path, body=None, host=None):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", ASSIST_PORT, timeout=10)
        headers = {"Content-Type": "application/json"}
        if host:
            headers["Host"] = host
        try:
            conn.request("POST" if body is not None else "GET", path,
                         json.dumps(body).encode() if body is not None else None, headers)
            r = conn.getresponse()
            data = json.loads(r.read() or b"{}")
        except (OSError, ValueError):
            return None
        if r.status >= 400:
            raise ValueError(str(data.get("error") or r.status))
        return data

    def assist_status(_d, _h):
        st = assist("/status") if is_assist() else None
        if not st:
            return {"running": False}
        seen = _happened()
        return {"running": True, "ha": st.get("ha", ""), "logged_in": st.get("logged_in", False),
                "connected": bool(seen.get("ha")), "since": seen.get("since", ""),
                "link": "on" if seen.get("ha") else "off",
                "logged": "yes" if st.get("logged_in") else "no", "dashboard": st.get("dashboard", ""),
                "screen": st.get("screen", "face"), "can_login": bool(st.get("ha")),
                "ssh": bool(st.get("ssh")), "ssh_off": not st.get("ssh")}

    def _happened():
        try:
            return json.loads((Path.home() / ".config/emkay-assist/happened.json").read_text())
        except (OSError, ValueError):
            return {}

    def assist_happened(_d, _h):
        """The last sentences Home Assistant heard here, and its answers (emkay-assist-ha)."""
        return {"items": _happened().get("items", [])[:20] if is_assist() else []}

    def assist_restart(d, here):
        take(d, here)
        subprocess.run(["systemctl", "--user", "--no-block", "restart", "lva.service"], check=False)
        _ask_root("services")       # the screen, the board, the screen's light in Home Assistant
        return {"ok": True}

    def assist_values(_d, _h):
        st = assist_status(None, None)
        found = (assist("/status") or {}).get("discovered") or [] if st.get("running") and not st.get("ha") else []
        # Home Assistant found on the network (mDNS) fills the address the first time
        return {k: st.get(k) for k in ("running", "dashboard", "screen")} | {"url": st.get("ha") or (found[0] if found else "")}

    def assist_save(d, _h):
        st = assist("/status")
        if st is None:
            raise ValueError("assist.off")
        url = str(d.get("url") or "").strip()
        if url and url != st.get("ha"):
            assist("/ha", {"url": url})      # remembers the address; the login is its own button
        assist("/dashboard", {"path": str(d.get("dashboard") or "")})
        if d.get("screen") in ("face", "dashboard"):
            assist("/screen", {"screen": d["screen"]})
        return {"ok": True}

    def assist_sleep_values(_d, _h):
        st = assist("/status") or {}
        return {"running": bool(st)} | {k: st.get(k) for k in ("saver", "minutes", "night", "night_from", "night_to")
                                        if st.get(k) is not None}

    def assist_sleep_save(d, _h):
        if assist("/status") is None:
            raise ValueError("assist.off")
        assist("/sleep", {k: d[k] for k in ("saver", "minutes", "night", "night_from", "night_to") if k in d})
        return {"ok": True}

    # Home Assistant's login on "Where Emkay thinks", for a speaker and a display alike: one
    # login on the phone; the house's buttons get their own token from it by themselves (#23)
    def ha_status(_d, _h):
        if mode() != "ha":
            return {"ha_mode": False}
        st = assist("/status") or {}
        logged = bool(st.get("logged_in"))
        ready = ha_home_ready()
        return {"ha_mode": True, "ha": st.get("ha", ""), "logged_in": logged, "not_logged_in": not logged,
                "can_login": bool(st.get("ha")) and not logged, "no_address": not st.get("ha"),
                "logged": "yes" if logged else "no", "display": form() == "display",
                "home": "yes" if ready else ("waiting" if logged else "no")}

    def ha_values(_d, _h):
        st = (assist("/status") or {}) if mode() == "ha" else {}
        found = [x if isinstance(x, str) else (x or {}).get("url", "") for x in st.get("discovered") or []]
        return {"url": st.get("ha") or next((u for u in found if u), ""), "ha_mode": mode() == "ha",
                "found": found}

    def ha_url(d, host):
        url = str(d.get("url") or "").strip()
        if not url:
            raise ValueError("where.ha.url.none")
        assist("/ha", {"url": url}, host=str(host or "").strip() or None)
        return {"ok": True}

    def assist_authorize(d, _h):
        st = assist("/status")
        if not st or not st.get("ha"):
            raise ValueError("assist.ha.none")
        host = str(d.get("host") or "").strip() or socket.gethostname() + ".local"
        got = assist("/ha", {"url": st["ha"]}, host=host)
        return {"authorize": (got or {}).get("authorize", "")}

    # Emkay Dev (emkay-dev): Emkay Terminal, as in Emkay and Emkay Home – emkay_terminal.serve and
    # its window (.web) on port 8091, for an hour from when it is turned on (emkay-terminal.service)
    DEV_UNTIL = CONF / "emkay-dev.until"
    TOKENS = CONF / "terminal.tokens"
    DEV_SECONDS = 3600

    def dev_until():
        try:
            t = float(DEV_UNTIL.read_text().strip())
        except (OSError, ValueError):
            return 0
        return t if t > time.time() else 0

    def dev_status(_d, _h):
        until = dev_until()
        # in every mode: in Emkay Assist the bus runs for the terminal alone
        return {"on": bool(until), "state": "on" if until else "off", "can_terminal": True,
                "can_open": bool(until),
                "until": time.strftime("%H:%M", time.localtime(until)) if until else ""}

    def dev_on(d, here):
        take(d, here)
        CONF.mkdir(parents=True, exist_ok=True)
        DEV_UNTIL.write_text(f"{time.time() + DEV_SECONDS:.0f}\n")
        subprocess.run(["systemctl", "--user", "--no-block", "restart", "emkay-terminal.service"], check=False)
        return {"ok": True}

    def dev_off(_d, _h):
        DEV_UNTIL.unlink(missing_ok=True)
        TOKENS.unlink(missing_ok=True)
        subprocess.run(["systemctl", "--user", "--no-block", "stop", "emkay-terminal.service"], check=False)
        return {"ok": True}

    # Emkay Dev: a skill (or plugin) of one's own, from GitHub or another git host, or by
    # its name on PyPI – as Emkay Dev does in Emkay, so Emkay Blocks' and Emkay Code's skills
    # come to the device too. pip into OpenVoiceOS' venv, then ovos-core starts again with it;
    # emkay-update installs it again after an update, from where it came.
    PIP = Path.home() / ".venvs/ovos/bin/pip"
    GIT_URL = re.compile(r"^(git\+)?https://[\w.-]+/[\w.-]+/[\w.-]+?(\.git)?/?(@[\w./-]+)?$")
    PYPI_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,80}$")
    installing = {"state": "idle", "text": "", "progress": 0, "name": ""}

    def dev_spec(raw):
        raw = raw.strip()
        if GIT_URL.match(raw):
            url = raw if raw.startswith("git+") else "git+" + raw.rstrip("/")
            return url
        if PYPI_NAME.match(raw):
            return raw
        raise ValueError("dev.install.bad")

    def dev_install(d, here):
        if not dev_until():
            raise ValueError("dev.state.off")
        if is_assist():
            raise ValueError("dev.no_ovos")
        if installing["state"] == "running":
            raise ValueError("dev.install.busy")
        spec = dev_spec(str(d.get("url") or ""))
        take(d, here)

        def run():
            installing.update(state="running", text="dev.install.running", progress=30, name=spec)
            r = subprocess.run([str(PIP), "install", "--pre", "-q", "--progress-bar", "off", spec],
                               capture_output=True, text=True, timeout=1800)
            if r.returncode == 0:
                installing.update(state="done", text="dev.install.done", progress=100)
                subprocess.run(["systemctl", "--user", "--no-block", "restart", "ovos-core.service"], check=False)
            else:
                print("pip:", r.stderr[-2000:], flush=True)
                installing.update(state="failed", text="dev.install.failed", progress=0)
        threading.Thread(target=run, daemon=True).start()
        return {"ok": True}

    def dev_installed(_d, _h):
        """What came from GitHub (pip freeze's 'name @ git+…')."""
        if is_assist():
            return {"items": []}
        r = subprocess.run([str(PIP), "freeze", "--exclude-editable"], capture_output=True, text=True)
        items = []
        for line in r.stdout.splitlines():
            if " @ git+" in line:
                name, url = line.split(" @ ", 1)
                items.append({"id": name, "name": name, "from": url.removeprefix("git+").split("@")[0]})
        return {"items": items}

    def dev_remove(d, here):
        name = str(d.get("id") or "")
        if not PYPI_NAME.match(name) or name not in {i["id"] for i in dev_installed(None, None)["items"]}:
            raise ValueError("dev.install.bad")
        take(d, here)
        subprocess.run([str(PIP), "uninstall", "-y", "-q", name], check=False)
        subprocess.run(["systemctl", "--user", "--no-block", "restart", "ovos-core.service"], check=False)
        return {"ok": True}

    def dev_terminal(d, _h):
        if not dev_until():
            raise ValueError("dev.state.off")
        token = secrets.token_urlsafe(24)
        with open(TOKENS, "a") as f:
            f.write(token + "\n")
        os.chmod(TOKENS, 0o600)
        host = bare_host(d.get("host"))
        back = urllib.parse.quote(f"http://{host}/", safe="")
        return {"url": f"http://{host}:8091/?t={token}&lang={device_lang()}&back={back}"}

    # the control panel (under Emkay Dev): OpenVoiceOS' control panel listens on the device only
    # (127.0.0.1:8088) and is reached through this page on port 80 – for an hour from when it
    # is opened with the spoken code; on the device's own screen without one
    panel = {"until": 0, "tokens": {}, "sessions": set()}

    def panel_until():
        return panel["until"] if panel["until"] > time.time() and not is_assist() else 0

    def panel_status(_d, _h):
        until = panel_until()
        running = not is_assist()
        return {"running": running, "on": bool(until), "state": "on" if until else "off",
                "can_open": bool(until), "can_on": running and not until,
                "until": time.strftime("%H:%M", time.localtime(until)) if until else ""}

    def panel_on(d, here):
        if is_assist():
            raise ValueError("panel.ha")
        take(d, here)
        panel["until"] = time.time() + PANEL_SECONDS
        return {"ok": True}

    def panel_off(_d, _h):
        panel.update(until=0, tokens={}, sessions=set())
        return {"ok": True}

    def panel_open(d, _h):
        if not panel_until():
            raise ValueError("panel.state.off")
        token = secrets.token_urlsafe(24)
        panel["tokens"][token] = time.time() + 60      # once, within a minute
        return {"url": f"http://{bare_host(d.get('host'))}/settings/?t={token}"}

    # the whole control panel (Emkay Dev, for those who know OpenVoiceOS): OpenVoiceOS' own panel
    # on port 8500, as in OVOS' guide and on Emkay Home (emkay-panel-full.service). Only with
    # the settings' code – the control panel's own token, as in Emkay – and on until turned off
    def full_status(d, _h):
        on = full_on() and not is_assist()
        has = bool(panel_token())
        return {"can": not is_assist(), "on": on, "state": "on" if on else "off", "has_code": has,
                "show_set": not is_assist() and not on and not has,
                "show_on": not is_assist() and not on and has,
                "url": f"http://{bare_host(d.get('host') if isinstance(d, dict) else None)}:{FULL_PORT}/"}

    def full_switch_on(d, here):
        if is_assist():
            raise ValueError("dev.no_bus")
        key = str(d.get("key") or "")
        token = panel_token()
        if token:
            if not secrets.compare_digest(key.encode(), token.encode()):
                raise ValueError("full.err.key")
        elif len(key) < MIN_KEY:
            raise ValueError("full.err.short")
        take(d, here)
        if not token:
            set_panel_token(key)
        CONF.mkdir(parents=True, exist_ok=True)
        FULL_FLAG.write_text("on\n")       # emkay-panel-full.path starts it, and it stays on
        return {"ok": True}

    def full_switch_off(_d, _h):
        CONF.mkdir(parents=True, exist_ok=True)
        FULL_FLAG.write_text("off\n")
        return {"ok": True}

    devicepanel.HANDLERS.update({
        "ovos.emkay_device.full.status": full_status, "ovos.emkay_device.full.on": full_switch_on,
        "ovos.emkay_device.full.off": full_switch_off,
    })

    # --- Update (the Update page): emkay-update runs as root in its own units; this only asks
    #     (a file in /run/emkay-update-ask) and reads how far it is
    def _read(path):
        try:
            return json.loads(Path(path).read_text())
        except (OSError, ValueError):
            return {}

    def _release():
        try:
            return dict(l.split("=", 1) for l in Path("/etc/emkay-release").read_text().splitlines() if "=" in l)
        except OSError:
            return {}

    def _ask(what):
        ask = Path("/run/emkay-update-ask")
        if not ask.is_dir():
            raise ValueError("update.err.none")
        (ask / what).touch()

    def _short(build):
        # 202612221600-f881d5b -> 22.12 16:00 (f881d5b)
        b = str(build or "")
        m = re.match(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})-(\w+)$", b)
        return f"{m[3]}.{m[2]}.{m[1]} {m[4]}:{m[5]} ({m[6]})" if m else b

    def update_info():
        rel = _release()
        build = rel.get("EMKAY_BUILD", "")
        checked = _read("/var/lib/emkay/update-check.json")
        st = _read("/run/emkay-update/state.json")
        last = _read("/var/lib/emkay/update-last.json")
        new = checked.get("new") if checked.get("new") and checked.get("new") != build else None
        step = st.get("step", "idle")
        # a step left behind by a run that died (no unit runs now) is no step
        busy = step in ("checking", "downloading", "writing", "restarting", "bootloader")
        if busy and time.time() - st.get("at", 0) > 600 and step != "writing":
            busy, step = False, "idle"
        return {"ab": Path("/etc/emkay-layout").exists() and not Path("/var/lib/emkay/no-second-side").exists(),
                "build": _short(build), "channel": rel.get("EMKAY_BOOTABLE_VERSION", ""),
                "new": bool(new), "new_build": _short(new), "mb": checked.get("mb") or 0,
                "checked": time.strftime("%d.%m %H:%M", time.localtime(checked["at"])) if checked.get("at") else "",
                "check_failed": bool(checked.get("error")),
                "busy": busy, "step": step, "progress": st.get("progress"), "error": st.get("error", ""),
                "last_ok": bool(last.get("ok")) and last.get("build") == build
                and time.time() - last.get("at", 0) < 86400,
                "last_failed": last.get("ok") is False and time.time() - last.get("at", 0) < 86400}

    def update_status(_d, _h):
        i = update_info()
        i["state"] = "busy" if i["busy"] else "new" if i["new"] else "ok"
        i["can_apply"] = i["ab"] and i["new"] and not i["busy"]
        i["can_check"] = i["ab"] and not i["busy"]
        return i

    def update_job(_d, _h):
        i = update_info()
        if i["busy"]:
            return {"state": "running", "text": f"update.job.{i['step']}", "progress": i["progress"],
                    "mb": i.get("mb", 0)}
        if i["step"] == "failed":
            return {"state": "failed", "text": "update.job.failed", "error": i["error"]}
        return {"state": "idle"}

    def update_check(_d, _h):
        _ask("check")
        return {"ok": True}

    def update_apply(d, here):
        take(d, here)
        if not update_info()["new"]:
            raise ValueError("update.err.nothing")
        _ask("apply")
        return {"ok": True}

    # --- The device (emkay-device): how it is, and starting it again. Root's steps (start the
    #     device again, turn it off, start the system's services again) are asked for with a file
    #     in /run/emkay-ask, as the updates are (emkay-ask@.path); this page never runs as root
    def _ask_root(what):
        ask = Path("/run/emkay-ask")
        if not ask.is_dir():
            raise ValueError("device.err.none")
        (ask / what).touch()

    def _read_first(path, default=""):
        try:
            return Path(path).read_text().strip()
        except OSError:
            return default

    def device_face(d, _h):
        import faceurl
        name = str(d.get("face") or "")
        if name not in faceurl.FACES:
            raise ValueError("which face?")
        faceurl.FACE.parent.mkdir(parents=True, exist_ok=True)
        faceurl.FACE.write_text(name + "\n")      # emkay-face-chosen.path shows it on the screen
        return {"ok": True}

    def device_status(_d, _h):
        import shutil
        up = float((_read_first("/proc/uptime", "0") or "0").split()[0])
        days, rest = divmod(int(up), 86400)
        hours, rest = divmod(rest, 3600)
        mem = {}
        for line in _read_first("/proc/meminfo").splitlines():
            k, _, v = line.partition(":")
            mem[k] = int(v.split()[0]) if v.split() else 0
        total, avail = mem.get("MemTotal", 0) // 1024, mem.get("MemAvailable", 0) // 1024
        disk = shutil.disk_usage("/data" if Path("/data").is_dir() else "/")
        temp = _read_first("/sys/class/thermal/thermal_zone0/temp")
        wifi = ""
        for line in _read_first("/proc/net/wireless").splitlines()[2:]:
            parts = line.split()
            if len(parts) > 3:
                try:
                    wifi = f"{int(float(parts[3].rstrip('.')))} dBm"
                except ValueError:
                    pass
        return {"name": socket.gethostname(), "model": model(), "ip": _my_ip(), "wifi": wifi,
                "has_wifi": bool(wifi),
                "up": (f"{days} d " if days else "") + f"{hours}:{rest // 60:02d}",
                "memory": f"{total - avail} / {total} MB", "disk": f"{disk.free // (1 << 30)} GB",
                "temp": f"{int(temp) / 1000:.0f} °C" if temp.isdigit() else "", "has_temp": temp.isdigit()}

    def device_restart(d, here):
        take(d, here)
        # emkay's own (OpenVoiceOS, or Linux Voice Assistant: each asks where Emkay thinks) …
        subprocess.run(["systemctl", "--user", "--no-block", "restart", "ovos.service", "lva.service"], check=False)
        # … and the system's: the screen, the panel, the board (emkay-mode, as root)
        _ask_root("services")
        return {"ok": True}

    def device_reboot(d, here):
        take(d, here)
        _ask_root("reboot")
        return {"ok": True}

    def device_poweroff(d, here):
        take(d, here)
        _ask_root("poweroff")
        return {"ok": True}

    # the Emkay device in Home Assistant: its key, for those who have unlocked the page only
    def device_ha(_d, here):
        on = ha_encrypted()
        key = _read_first(HA_KEY) if on and here else ""
        return {"on": on, "state": "on" if on else "off", "key": key, "has_key": bool(key)}

    def device_ha_set(on, new=False):
        def do(d, here):
            take(d, here)
            ha_encryption(on, new)
            return {"ok": True}
        return do

    def device_hello(_d, _h):
        lang = device_lang()
        threading.Thread(target=speak, args=(say("hello", lang), lang), daemon=True).start()
        return {"ok": True}

    devicepanel.HANDLERS.update({
        "ovos.emkay_device.device.status": device_status, "ovos.emkay_device.device.restart": device_restart,
        "ovos.emkay_device.device.face.values": lambda _d, _h: {"face": __import__("faceurl").face()},
        "ovos.emkay_device.device.face": device_face,
        "ovos.emkay_device.device.reboot": device_reboot, "ovos.emkay_device.device.poweroff": device_poweroff,
        "ovos.emkay_device.device.hello": device_hello,
        "ovos.emkay_device.device.ha": device_ha, "ovos.emkay_device.device.ha.new": device_ha_set(True, new=True),
        "ovos.emkay_device.device.ha.on": device_ha_set(True), "ovos.emkay_device.device.ha.off": device_ha_set(False),
    })

    # the pages of use where Emkay thinks now: OpenVoiceOS' control panel only where OpenVoiceOS
    # runs, Emkay Assist's only with Home Assistant
    def shown(page_id):
        # Emkay Assist (Home Assistant, a speaker) has no OpenVoiceOS, and its own page
        if page_id == "emkay-assist":
            return is_assist()
        return True

    devicepanel.SHOWN = shown

    devicepanel.HANDLERS.update({
        "ovos.emkay_device.update.status": update_status, "ovos.emkay_device.update.job": update_job,
        "ovos.emkay_device.update.check": update_check, "ovos.emkay_device.update.apply": update_apply,
    })

    devicepanel.HANDLERS.update({
        "ovos.emkay_device.panel.status": panel_status, "ovos.emkay_device.panel.on": panel_on,
        "ovos.emkay_device.panel.off": panel_off, "ovos.emkay_device.panel.open": panel_open,
    })

    devicepanel.HANDLERS.update({
        "ovos.emkay_device.dev.status": dev_status, "ovos.emkay_device.dev.on": dev_on,
        "ovos.emkay_device.dev.install": dev_install,
        "ovos.emkay_device.dev.install.job": lambda _d, _h: {k: installing[k] for k in ("state", "text", "progress")},
        "ovos.emkay_device.dev.installed": dev_installed, "ovos.emkay_device.dev.remove": dev_remove,
        "ovos.emkay_device.dev.off": dev_off, "ovos.emkay_device.dev.terminal": dev_terminal,
    })

    A = "ovos.emkay_device.assist."
    devicepanel.HANDLERS.update({
        A + "status": assist_status, A + "values": assist_values, A + "save": assist_save,
        A + "sleep.values": assist_sleep_values, A + "sleep.save": assist_sleep_save,
        A + "authorize": assist_authorize, A + "happened": assist_happened, A + "restart": assist_restart,
        A + "logout": lambda _d, _h: assist("/logout", {}) or {},
        A + "ssh": lambda d, _h: assist("/ssh", {"on": bool(d.get("on"))}) or {},
    })

    B = "ovos.emkay_device.where."
    devicepanel.HANDLERS.update({
        B + "status": where_status, B + "code": where_code,
        B + "change.values": lambda _d, _h: {"mode": mode() if mode() in ("self", "house", "ha") else ""},
        B + "change": where_change, B + "houses": where_houses,
        B + "form.values": lambda _d, _h: {"form": form(), "elsewhere": mode() in ("house", "ha")},
        B + "form": where_form,
        B + "join.values": lambda _d, _h: {"paired": HOUSE.exists()},
        B + "ha.status": ha_status, B + "ha.values": ha_values, B + "ha.url": ha_url,
        B + "join": where_join, B + "pair": where_pair, B + "forget": where_forget,
    })

    class Page(BaseHTTPRequestHandler):
        def _send(self, status, body, ctype="application/json", headers=()):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            for k, v in headers:
                self.send_header(k, v)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):     # the journal gets what matters only
            pass

        def _here(self):
            """A touch on the device's own screen (the start guide) is being
            in the room: no spoken code for it."""
            return self.client_address[0] in ("127.0.0.1", "::1")

        def _take(self, digits):
            if not self._unlocked():
                codes.take(digits)

        def _cookie(self, name):
            from http.cookies import SimpleCookie
            c = SimpleCookie()
            try:
                c.load(self.headers.get("Cookie") or "")
            except Exception:  # noqa: BLE001 - a cookie we can't read is no cookie
                return ""
            return c[name].value if name in c else ""

        def _unlocked(self):
            """On the device's own screen, or a browser that said the code (one unlock)."""
            return self._here() or unlocks.ok(self._cookie(UNLOCK_COOKIE))

        def _unlock(self, method, body):
            """GET: locked or not; POST {"say": true}: the device says a code;
            POST {"code", "keep"}: unlock this browser; DELETE: lock it again."""
            if method == "GET":
                return self._send(200, {"locked": not self._unlocked()})
            if method == "DELETE":
                unlocks.forget(self._cookie(UNLOCK_COOKIE))
                return self._send(200, {"locked": not self._here()},
                                  headers=[("Set-Cookie", f"{UNLOCK_COOKIE}=; Path=/; Max-Age=0; SameSite=Strict")])
            if body.get("say"):
                try:
                    codes.new()
                except ValueError as e:
                    return self._send(429, {"detail": str(e)})
                return self._send(200, {"seconds": CODE_SECONDS})
            try:
                codes.take(body.get("code"))
            except ValueError as e:
                return self._send(403, {"detail": str(e)})
            keep = bool(body.get("keep"))
            sid = unlocks.new(keep)
            age = UNLOCK_KEEP_SECONDS if keep else UNLOCK_SECONDS
            return self._send(200, {"locked": False}, headers=[(
                "Set-Cookie", f"{UNLOCK_COOKIE}={sid}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict")])

        def _panel(self, method):
            """The device's pages under /panel/ (devicepanel.py)."""
            u = urllib.parse.urlsplit(self.path)
            if u.path == "/panel/static/branding.json":
                return self._send(200, {"name": "Emkay", "logo": "/icon.svg"})   # its picture in the head, as the house's
            if u.path.startswith("/panel/static/nav/"):
                svg = devicepanel.nav_icon(u.path.rsplit("/", 1)[-1])
                return self._send(200, svg, "image/svg+xml") if svg else self._send(404, {"error": "not here"})
            if u.path.startswith("/panel/static/i18n/"):
                return self._send(200, devicepanel.i18n(u.path.rsplit("/", 1)[-1]))
            body = {}
            if method == "POST":
                try:
                    body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536)) or b"{}")
                except ValueError:
                    return self._send(400, {"detail": "not json"})
            if u.path == "/panel/api/unlock":
                return self._unlock(method, body)
            if u.path == "/panel/api/front" and method == "GET":
                # the front of the device's page: how it is, a line under each tile (shell.js)
                st = where_status({}, False)
                return self._send(200, {"name": st["name"], "model": st["model"], "ip": st["ip"],
                                        "mode": st.get("mode"), "house": st.get("house") or "",
                                        "connected": bool(st.get("connected")),
                                        "form": form() if mode() in ("house", "ha") else "",
                                        "face": __import__("faceurl").face(),
                                        "dev": dev_status({}, False)["state"],
                                        "panel": panel_status({}, False)["state"],
                                        "update": update_status({}, False)["state"]})
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            status_, answer = devicepanel.handle(method, u.path[len("/panel/api/"):], q, body, self._unlocked(),
                                                 self.headers.get("Host") or "")
            return self._send(status_, answer)

        # --- behind the page: the control panel, or with Home Assistant Emkay Assist's page ---
        def _own(self, path):
            return path in OWN or path.startswith(OWN_PREFIX)

        def _assist(self, path):
            """Emkay Assist's page has this path (with Home Assistant only)."""
            if not is_assist():
                return False
            return path in ASSIST_PUBLIC or self._here() and (path in ASSIST_HERE or path.startswith(ASSIST_HERE_PREFIX))

        def _redirect(self, where, cookie=None):
            self.send_response(302)
            self.send_header("Location", where)
            self.send_header("Cache-Control", "no-store")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _panel_allowed(self):
            if is_assist():
                return False
            if self._here():
                return True
            from http.cookies import SimpleCookie
            c = SimpleCookie()
            try:
                c.load(self.headers.get("Cookie") or "")
            except Exception:  # noqa: BLE001 - a cookie we can't read is no cookie
                return False
            sid = c[PANEL_COOKIE].value if PANEL_COOKIE in c else ""
            return bool(panel_until()) and sid in panel["sessions"]

        def _behind(self, method):
            """What isn't this page's own: the control panel while it is open, or Emkay Assist's."""
            u = urllib.parse.urlsplit(self.path)
            if self._assist(u.path):
                return self._forward(method, ASSIST_PORT, self.path)
            if is_assist():                      # no OpenVoiceOS, so no control panel
                return self._send(404, {"error": "not here"})
            upstream = self.path
            if u.path in ("/settings", "/settings/"):
                t = urllib.parse.parse_qs(u.query).get("t", [""])[0]
                if t:
                    if panel["tokens"].pop(t, 0) > time.time() and panel_until():
                        sid = secrets.token_urlsafe(24)
                        panel["sessions"].add(sid)
                        return self._redirect("/settings/", f"{PANEL_COOKIE}={sid}; Path=/; HttpOnly; "
                                                            f"SameSite=Strict; Max-Age={PANEL_SECONDS}")
                    return self._redirect("/")
                upstream = "/"
            if not self._panel_allowed():
                if method == "GET" and "text/html" in (self.headers.get("Accept") or ""):
                    return self._redirect("/")      # this page: Control panel opens it with the code
                return self._send(401, {"detail": "open the control panel on the device's page first"})
            return self._forward(method, PANEL_PORT, upstream)

        def _forward(self, method, to, upstream):
            import http.client
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else None
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
            conn = http.client.HTTPConnection("127.0.0.1", to, timeout=None)
            try:
                conn.request(method, upstream, body, headers)
                r = conn.getresponse()
            except OSError:
                return self._send(502, {"detail": "nothing answers behind the page"})
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in HOP:
                    self.send_header(k, v)
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            try:
                while chunk := r.read1(65536):     # also the panel's events, as they come
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except OSError:
                pass
            finally:
                conn.close()

        def do_PUT(self):
            return self._behind("PUT")

        def do_DELETE(self):
            if self.path.split("?")[0] == "/panel/api/unlock" and not is_assist():
                return self._unlock("DELETE", {})
            return self._behind("DELETE")

        def do_PATCH(self):
            return self._behind("PATCH")

        def do_GET(self):
            path = self.path.split("?")[0]
            if self._assist(path) or not self._own(path):
                return self._behind("GET")
            if self.path.startswith("/panel/"):
                return self._panel("GET")
            if path in ("/", "/index.html"):
                # in the device's language, as its voice – not the browser's (emkay-bootable: one language)
                html = PAGE.read_text().replace('<html lang="en">', f'<html lang="{device_lang()}">', 1)
                return self._send(200, html.encode(), "text/html; charset=utf-8")
            if path == "/shell.js":
                return self._send(200, (PAGE.parent / "shell.js").read_bytes(), "text/javascript")
            if path.startswith("/gui-web/"):      # ovos-gui-web's library, as the screen has it
                lib = Path("/usr/share/emkay/screen/lib")
                f = (lib / path[len("/gui-web/"):]).resolve()
                if str(f).startswith(str(lib) + "/") and f.is_file():
                    kind = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                            ".json": "application/json"}.get(f.suffix, "application/octet-stream")
                    return self._send(200, f.read_bytes(), kind)
                return self._send(404, {"error": "not here"})
            if self.path.split("?")[0] == "/screen" and self._here():
                return self._send(200, (PAGE.parent / "screen.html").read_bytes(), "text/html; charset=utf-8")
            # Home Assistant was turned away (#25): where the key is, on the device's own screen
            if path == "/ha-key" and self._here():
                return self._send(200, (PAGE.parent / "ha-key.html").read_bytes(), "text/html; charset=utf-8")
            if path == "/think/api/ha-key" and self._here():
                lang = device_lang()
                page, part = ha_key_where(lang)
                return self._send(200, {"lang": lang, "name": socket.gethostname(), "address": ha_key_address(),
                                        "page": page, "part": part})
            if path in ("/icon.svg", "/favicon.ico"):       # Emkay's icon, as the tab's icon and at the top
                return self._send(200, Path("/usr/share/emkay/logo.svg").read_bytes(), "image/svg+xml")
            if self.path.startswith("/qr.svg?"):
                return self._send(200, qr_svg(urllib.parse.parse_qs(self.path.split("?", 1)[1]).get("text", [""])[0]),
                                  "image/svg+xml")
            if self.path == "/think/api/status":
                return self._send(200, {**status(), "asking": asking.get(), "lang": device_lang(),
                                        "device": {"name": socket.gethostname(), "model": model(),
                                                   "ip": _my_ip()}})
            if self.path == "/think/api/find":
                return self._send(200, {"houses": find()})
            self._send(404, {"error": "not here"})

        def do_POST(self):
            path = self.path.split("?")[0]
            if self._assist(path) or not self._own(path):
                return self._behind("POST")
            # only this page's own script: a form elsewhere can't send JSON here
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self._send(415, {"error": "json only"})
            if self.path.startswith("/panel/api/"):
                return self._panel("POST")
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536)) or b"{}")
                if self.path == "/think/api/check":
                    c = check(body.get("link"))
                    return self._send(200, {"host": c["host"], "fingerprint": c["fingerprint"]})
                if self.path == "/think/api/ha-key/done" and self._here():
                    _ask_root_screen("back")
                    return self._send(200, {"ok": True})
                if self.path == "/think/api/code":
                    codes.new()
                    return self._send(200, {"ok": True, "seconds": CODE_SECONDS})
                if self.path == "/think/api/ask":
                    host = str(body.get("host") or "").strip()
                    name = str(body.get("name") or "").strip()[:40] or socket.gethostname()
                    if not host:
                        return self._send(400, {"error": "which house?"})
                    self._take(body.get("digits"))
                    asking.start(host, name)
                    print(f"asked the house at {host} to let {name} in", flush=True)
                    return self._send(200, {"ok": True})
                if self.path == "/think/api/do":
                    action = body.get("action")
                    if action not in ("pair", "self", "house", "ha", "forget"):
                        return self._send(400, {"error": "what should I do?"})
                    if action == "house" and not HOUSE.exists():
                        return self._send(400, {"error": "pair with a house first"})
                    if action == "self" and not can_self():
                        return self._send(400, {"error": "this device hasn't the memory to think itself"})
                    checked = check(body.get("link")) if action == "pair" else None
                    self._take(body.get("digits"))
                    if action == "pair":
                        pair(checked)
                        print(f"paired with the house at {checked['host']}", flush=True)
                    elif action == "forget":
                        forget()
                        print("forgot the house", flush=True)
                    else:
                        set_mode(action)
                        print(f"thinks {dict(self='here', house='with the house', ha='with Home Assistant')[action]} now",
                              flush=True)
                    return self._send(200, status())
                self._send(404, {"error": "not here"})
            except ValueError as e:
                self._send(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001 - said on the page, and in the journal
                print(f"{self.path}: {e!r}", file=sys.stderr, flush=True)
                self._send(500, {"error": str(e)})

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    server = Server(("0.0.0.0", port), Page)
    print(f"the device's page on port {port}", flush=True)
    server.serve_forever()


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "is":
        return 0 if len(argv) > 2 and mode() == argv[2] else 1
    if cmd == "mode":
        print(mode())
        return 0
    if cmd == "panel-full":
        # for emkay-panel-full.service's ExecCondition: turned on, OpenVoiceOS running, and the
        # control panel has its token – never open on the network without one
        return 0 if full_on() and not is_assist() and len(panel_token()) >= MIN_KEY else 1
    if cmd == "status":
        print(json.dumps(status(), indent=1))
        return 0
    if cmd == "find":
        for h in find():
            print(f"{h['host']}\t{'ready' if h['ready'] else 'not set up yet'}\t{h.get('lang') or ''}")
        return 0
    if cmd == "pair" and len(argv) > 2:
        c = check(argv[2])
        if c["fingerprint"]:
            print(f"the house at {c['host']}, certificate {c['fingerprint']}")
        li = pair(c)
        print(f"paired: {li['host']} as {li.get('siteId')} – Emkay thinks with the house now")
        return 0
    if cmd in ("self", "house", "ha"):
        if cmd == "house" and not HOUSE.exists():
            print("pair with a house first: emkay-house pair LINK", file=sys.stderr)
            return 1
        if cmd == "self" and not can_self():
            print("this device hasn't the memory to think itself (3 GB)", file=sys.stderr)
            return 1
        set_mode(cmd)
        return 0
    if cmd == "form" and len(argv) > 2:
        set_form(argv[2])
        return 0
    if cmd == "forget":
        forget()
        return 0
    if cmd == "run":
        return run_bridge()
    if cmd == "ha-refused":
        ha_refused(argv[2] if len(argv) > 2 else "no key")
        return 0
    if cmd == "page":
        run_page(int(argv[2]) if len(argv) > 2 else 80)
        return 0
    print(__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except ValueError as e:
        print(f"emkay-house: {e}", file=sys.stderr)
        sys.exit(1)
