"""Emkay with the house: this device is the ears, the voice and the face, and
an Emkay Home thinks.

    emkay-house status              where Emkay thinks, and with which house
    emkay-house is self|house       for systemd's ExecCondition (exit 0 or 1)
    emkay-house pair LINK           pair with a house and think with it: the
                                    house's "Add an Emkay" link
                                    (http://<house>/#t=…), or a pairing link
                                    (…#hivemind=…)
    emkay-house self | house        think here, or with the paired house
    emkay-house forget              forget the house and think here
    emkay-house run                 the bridge (emkay-house.service)
    emkay-house page [PORT]         the page to do it from, on port 8080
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
import json
import os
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
HOUSE = CONF / "house.json"       # the pairing link: host, port, path, key, password, siteId, lang …
CA = CONF / "house-ca.crt"        # the house's own root certificate (Caddy's tls internal)
MODE = CONF / "mode"              # "house" or "self"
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
        "pt": "Agora não consigo chegar à casa.",
    },
    "code": {
        "en": "The code is {0}. Again: {0}.", "da": "Koden er {0}. Igen: {0}.",
        "de": "Der Code ist {0}. Noch einmal: {0}.", "sv": "Koden är {0}. Igen: {0}.",
        "nb": "Koden er {0}. Igjen: {0}.", "nl": "De code is {0}. Nog een keer: {0}.",
        "fr": "Le code est {0}. Je répète : {0}.", "es": "El código es {0}. Otra vez: {0}.",
        "it": "Il codice è {0}. Di nuovo: {0}.", "pt": "O código é {0}. Outra vez: {0}.",
    },
}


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


def mode():
    try:
        m = MODE.read_text().strip()
    except OSError:
        m = ""
    return "house" if m == "house" and HOUSE.exists() else "self"


def set_mode(m):
    CONF.mkdir(parents=True, exist_ok=True)
    MODE.write_text(m + "\n")
    switch()


def switch():
    """Start what the mode runs and stop the other (emkay's user services)."""
    on, off = ("emkay-house", "ovos-core") if mode() == "house" else ("ovos-core", "emkay-house")
    for verb, unit in (("stop", off), ("start", on)):
        subprocess.run(["systemctl", "--user", "--no-block", verb, f"{unit}.service"], check=False)


def bridge_state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def status():
    li = link() or {}
    return {"mode": mode(), "paired": bool(li), "house": li.get("host"), "name": li.get("siteId"),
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
    CONF.mkdir(parents=True, exist_ok=True)
    if checked.get("ca"):
        CA.write_text(checked["ca"])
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


#: Piper's voice for each language, as Emkay's own (emkay-voice/emkay
#: web/brains/hivemind-brain.js VOICES). Named, because Piper's "default"
#: picks by a short name two languages can share: Danish's
#: "talesyntese-medium" is also Norwegian's, and Danish came out Norwegian.
VOICES = {
    "en": "en_GB-alan-low", "da": "da_DK-talesyntese-medium", "de": "de_DE-thorsten-medium",
    "es": "es_ES-davefx-medium", "fr": "fr_FR-siwis-medium", "it": "it_IT-paola-medium",
    "nl": "nl_NL-pim-medium", "pt-pt": "pt_PT-tugão-medium", "pt-br": "pt_BR-faber-medium",
    "ca": "ca_ES-upc_ona-medium", "sv": "sv_SE-nst-medium", "nb": "no_NO-talesyntese-medium",
}


def voice_for(lang, house_voice=None):
    if house_voice:
        return house_voice
    lang = lang.lower()
    return VOICES.get(lang) or VOICES.get(lang.split("-")[0])


def set_lang(lang, voice=None):
    """The house's language, so this device hears and speaks it too – with
    the house's own voice for it when the house names one."""
    try:
        conf = json.loads(USER_CONF.read_text()) if USER_CONF.exists() else {}
    except ValueError:
        return
    piper = conf.setdefault("tts", {}).setdefault("ovos-tts-plugin-piper", {})
    voice = voice_for(lang, voice)
    if conf.get("lang") != lang or (voice and piper.get("voice") != voice):
        conf["lang"] = lang
        if voice:
            conf["tts"].setdefault("module", "ovos-tts-plugin-piper")
            piper["voice"] = voice
        USER_CONF.parent.mkdir(parents=True, exist_ok=True)
        USER_CONF.write_text(json.dumps(conf, indent=2))
        subprocess.run(["systemctl", "--user", "--no-block", "restart",
                        "ovos-listener.service", "ovos-audio.service"], check=False)


def forget():
    HOUSE.unlink(missing_ok=True)
    CA.unlink(missing_ok=True)
    set_mode("self")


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

    class Down:
        """This device's bus, as the house's protocol sees it. What the
        house sends down comes in the house's session for this device, but
        the device's own services – the voice, music, PHAL – act only on
        the device's own session ("default"), so it is put on that one."""
        def __init__(self, bus):
            self._bus = bus

        def __getattr__(self, name):
            return getattr(self._bus, name)

        def emit(self, message, *args, **kwargs):
            sess = (message.context or {}).get("session")
            if isinstance(sess, dict):
                message.context["session"] = {**sess, "session_id": "default"}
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

    def up(m):
        proto = getattr(hm, "protocol", None)
        dest = m.context.get("destination")
        dest = dest if isinstance(dest, list) else [dest]
        if proto is not None and getattr(proto, "node_id", None) in dest:
            return      # a reply to the house: its protocol sends it already
        if not hm.connected_event.is_set() or not hm.handshake_event.is_set():
            if m.msg_type == "recognizer_loop:utterance":
                local.emit(Message("speak", {"utterance": say("unreachable", lang), "lang": lang}))
            return
        ctx = {}
        if m.msg_type == "recognizer_loop:utterance":
            # the session the house last gave back (active skills, a skill
            # waiting for an answer), with this device's site and the
            # language it heard – as Emkay in a browser sends it
            # (hivemind.js); without a language the house hears English
            sess = dict(getattr(hm, "hub_session", None) or {})
            mode_ = sess.get("response_mode")
            if isinstance(mode_, dict) and mode_.get("expires_at", float("inf")) <= time.time():
                sess.pop("response_mode")
            sess.update(session_id=hm.session_id, site_id=li.get("siteId") or "emkay",
                        lang=m.data.get("lang") or lang)
            ctx["session"] = sess
        try:
            hm.emit(HiveMessage(HiveMessageType.BUS, Message(m.msg_type, m.data, ctx)))
        except (ValueError, RuntimeError) as e:
            print(f"could not send {m.msg_type} to the house: {e}", file=sys.stderr)
            if m.msg_type == "recognizer_loop:utterance":
                local.emit(Message("speak", {"utterance": say("unreachable", lang), "lang": lang}))

    for t in UP:
        local.on(t, up)

    def watch():
        was = None
        while True:
            now = hm.connected_event.is_set() and hm.handshake_event.is_set()
            if now != was:
                _write_state(connected=now, host=li["host"])
                print(("connected to" if now else "waiting for") + f" the house at {li['host']}", flush=True)
                was = now
            time.sleep(2)

    threading.Thread(target=watch, daemon=True).start()
    try:
        hm.connect(bus=Down(local), site_id=li.get("siteId"))     # retries until the house answers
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


def speak(text, lang):
    from ovos_bus_client import Message, MessageBusClient
    bus = MessageBusClient()
    bus.run_in_thread()
    if bus.connected_event.wait(10):
        bus.emit(Message("speak", {"utterance": text, "lang": lang}))
        time.sleep(0.5)
    bus.close()


def run_page(port=8080):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    codes = Codes()

    class Page(BaseHTTPRequestHandler):
        def _send(self, status, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):     # the journal gets what matters only
            pass

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/status":
                return self._send(200, status())
            self._send(404, {"error": "not here"})

        def do_POST(self):
            # only this page's own script: a form elsewhere can't send JSON here
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self._send(415, {"error": "json only"})
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536)) or b"{}")
                if self.path == "/api/check":
                    c = check(body.get("link"))
                    return self._send(200, {"host": c["host"], "fingerprint": c["fingerprint"]})
                if self.path == "/api/code":
                    codes.new()
                    return self._send(200, {"ok": True, "seconds": CODE_SECONDS})
                if self.path == "/api/do":
                    action = body.get("action")
                    if action not in ("pair", "self", "house", "forget"):
                        return self._send(400, {"error": "what should I do?"})
                    if action == "house" and not HOUSE.exists():
                        return self._send(400, {"error": "pair with a house first"})
                    checked = check(body.get("link")) if action == "pair" else None
                    codes.take(body.get("digits"))
                    if action == "pair":
                        pair(checked)
                        print(f"paired with the house at {checked['host']}", flush=True)
                    elif action == "forget":
                        forget()
                        print("forgot the house", flush=True)
                    else:
                        set_mode(action)
                        print(f"thinks {'with the house' if action == 'house' else 'here'} now", flush=True)
                    return self._send(200, status())
                self._send(404, {"error": "not here"})
            except ValueError as e:
                self._send(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001 - said on the page, and in the journal
                print(f"{self.path}: {e!r}", file=sys.stderr, flush=True)
                self._send(500, {"error": str(e)})

    server = ThreadingHTTPServer(("0.0.0.0", port), Page)
    print(f"the house page on port {port}", flush=True)
    server.serve_forever()


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "is":
        return 0 if len(argv) > 2 and mode() == argv[2] else 1
    if cmd == "status":
        print(json.dumps(status(), indent=1))
        return 0
    if cmd == "pair" and len(argv) > 2:
        c = check(argv[2])
        if c["fingerprint"]:
            print(f"the house at {c['host']}, certificate {c['fingerprint']}")
        li = pair(c)
        print(f"paired: {li['host']} as {li.get('siteId')} – Emkay thinks with the house now")
        return 0
    if cmd in ("self", "house"):
        if cmd == "house" and not HOUSE.exists():
            print("pair with a house first: emkay-house pair LINK", file=sys.stderr)
            return 1
        set_mode(cmd)
        return 0
    if cmd == "forget":
        forget()
        return 0
    if cmd == "run":
        return run_bridge()
    if cmd == "page":
        run_page(int(argv[2]) if len(argv) > 2 else 8080)
        return 0
    print(__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except ValueError as e:
        print(f"emkay-house: {e}", file=sys.stderr)
        sys.exit(1)
