"""Emkay's own things on its device in Home Assistant – the extras of
ovos-PHAL-plugin-esphome, which serves the device (ESPHome, port 6054) with the
machine's sensors and, while OpenVoiceOS runs here, its voice: what it hears and
says, the volume, the microphone.

    Update                Emkay's own image (emkay-update): the new version, Install,
                          how far it is – also under Settings → Updates
    Where Emkay thinks    here, with the house, Home Assistant – the places it can
    The device is         with the house or Home Assistant: display or speaker
    Face                  the face on the screen (ovos-gui-web's packs), in every mode
    Start Emkay again     the services; Start the device again; Turn off
    Screen                a light: on/off and brightness, the display's backlight
    Screen shows          with Home Assistant as Emkay's brain: Emkay's face or the dashboard

When Home Assistant is turned away by the encryption – it had the device before the key, or
has an old key – the device says where the key is, shows it on the screen and leaves a note in
Home Assistant (emkay-house ha-refused, #25): Home Assistant itself only asks for a key.

Root's steps are asked for as the device's page asks for them: a file in
/run/emkay-update-ask (check, apply) or /run/emkay-ask (services, reboot,
poweroff) – the device runs as emkay. Choosing where Emkay thinks runs
emkay-house; emkay-mode starts this device again, with what the new mode has.

Run by emkay-esphome.service (/usr/local/sbin/emkay-esphome).
"""
import glob
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import sys

from ovos_phal_plugin_esphome import CONFIG, Button, Light, Select, Update

sys.path.insert(0, "/usr/local/lib/emkay")
import faceurl  # noqa: E402 - the device's face: the same file the screen reads

REPO = "https://github.com/emkay-voice/emkay-bootable/releases"
HOUSE = Path.home() / ".config/emkay/house.json"
# systemctl --user from emkay's system service needs emkay's own manager
os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")

#: what Home Assistant shows, in the device's language (the entity names) – neutral words:
#: Emkay is in what comes from the device itself (its maker, model, name and its update's title)
WORDS = {
    "en": {"faceof": "Face", "form": "The device is", "display": "Display", "speaker": "Speaker",
           "think": "Brain", "self": "Here, on the device", "house": "With the house", "ha": "Home Assistant",
           "update": "Firmware", "restart": "Restart", "reboot": "Restart the device", "poweroff": "Turn off",
           "screen": "Screen", "shows": "Screen shows", "face": "The face", "dashboard": "Dashboard",
           "temp": "Temperature", "memory": "Memory in use", "disk": "Free space", "wifi": "Wi-Fi signal"},
    "da": {"faceof": "Ansigt", "form": "Enheden er", "display": "Skærm", "speaker": "Højttaler",
           "think": "Hjerne", "self": "Her, på enheden", "house": "Med huset", "ha": "Home Assistant",
           "update": "Firmware", "restart": "Genstart", "reboot": "Genstart enheden", "poweroff": "Sluk",
           "screen": "Skærm", "shows": "Skærmen viser", "face": "Ansigtet", "dashboard": "Dashboard",
           "temp": "Temperatur", "memory": "Hukommelse i brug", "disk": "Ledig plads", "wifi": "Wi-Fi-signal"},
    "de": {"faceof": "Gesicht", "form": "Das Gerät ist", "display": "Display", "speaker": "Lautsprecher",
           "think": "Gehirn", "self": "Hier, auf dem Gerät", "house": "Mit dem Haus", "ha": "Home Assistant",
           "update": "Firmware", "restart": "Neu starten", "reboot": "Gerät neu starten", "poweroff": "Ausschalten",
           "screen": "Bildschirm", "shows": "Bildschirm zeigt", "face": "Das Gesicht", "dashboard": "Dashboard",
           "temp": "Temperatur", "memory": "Belegter Speicher", "disk": "Freier Platz", "wifi": "WLAN-Signal"},
    "sv": {"faceof": "Ansikte", "form": "Enheten är", "display": "Skärm", "speaker": "Högtalare",
           "think": "Hjärna", "self": "Här, på enheten", "house": "Med huset", "ha": "Home Assistant",
           "update": "Firmware", "restart": "Starta om", "reboot": "Starta om enheten", "poweroff": "Stäng av",
           "screen": "Skärm", "shows": "Skärmen visar", "face": "Ansiktet", "dashboard": "Instrumentpanel",
           "temp": "Temperatur", "memory": "Minne som används", "disk": "Ledigt utrymme", "wifi": "Wi-Fi-signal"},
    "nb": {"faceof": "Ansikt", "form": "Enheten er", "display": "Skjerm", "speaker": "Høyttaler",
           "think": "Hjerne", "self": "Her, på enheten", "house": "Med huset", "ha": "Home Assistant",
           "update": "Fastvare", "restart": "Start på nytt", "reboot": "Start enheten på nytt", "poweroff": "Slå av",
           "screen": "Skjerm", "shows": "Skjermen viser", "face": "Ansiktet", "dashboard": "Dashbord",
           "temp": "Temperatur", "memory": "Minne i bruk", "disk": "Ledig plass", "wifi": "Wi-Fi-signal"},
    "nl": {"faceof": "Gezicht", "form": "Het apparaat is", "display": "Scherm", "speaker": "Luidspreker",
           "think": "Brein", "self": "Hier, op het apparaat", "house": "Met het huis", "ha": "Home Assistant",
           "update": "Firmware", "restart": "Herstarten", "reboot": "Apparaat herstarten", "poweroff": "Uitschakelen",
           "screen": "Scherm", "shows": "Scherm toont", "face": "Het gezicht", "dashboard": "Dashboard",
           "temp": "Temperatuur", "memory": "Geheugen in gebruik", "disk": "Vrije ruimte", "wifi": "Wifi-signaal"},
    "fr": {"faceof": "Visage", "form": "L'appareil est", "display": "Écran", "speaker": "Haut-parleur",
           "think": "Cerveau", "self": "Ici, sur l'appareil", "house": "Avec la maison", "ha": "Home Assistant",
           "update": "Micrologiciel", "restart": "Redémarrer", "reboot": "Redémarrer l'appareil", "poweroff": "Éteindre",
           "screen": "Écran", "shows": "L'écran montre", "face": "Le visage", "dashboard": "Tableau de bord",
           "temp": "Température", "memory": "Mémoire utilisée", "disk": "Espace libre", "wifi": "Signal Wi-Fi"},
    "es": {"faceof": "Cara", "form": "El dispositivo es", "display": "Pantalla", "speaker": "Altavoz",
           "think": "Cerebro", "self": "Aquí, en el dispositivo", "house": "Con la casa", "ha": "Home Assistant",
           "update": "Firmware", "restart": "Reiniciar", "reboot": "Reiniciar el dispositivo", "poweroff": "Apagar",
           "screen": "Pantalla", "shows": "La pantalla muestra", "face": "La cara", "dashboard": "Panel",
           "temp": "Temperatura", "memory": "Memoria en uso", "disk": "Espacio libre", "wifi": "Señal wifi"},
    "it": {"faceof": "Volto", "form": "Il dispositivo è", "display": "Schermo", "speaker": "Altoparlante",
           "think": "Cervello", "self": "Qui, sul dispositivo", "house": "Con la casa", "ha": "Home Assistant",
           "update": "Firmware", "restart": "Riavvia", "reboot": "Riavvia il dispositivo", "poweroff": "Spegni",
           "screen": "Schermo", "shows": "Lo schermo mostra", "face": "Il volto", "dashboard": "Dashboard",
           "temp": "Temperatura", "memory": "Memoria in uso", "disk": "Spazio libero", "wifi": "Segnale Wi-Fi"},
    "pt": {"faceof": "Rosto", "form": "O dispositivo é", "display": "Ecrã", "speaker": "Altifalante",
           "think": "Cérebro", "self": "Aqui, no dispositivo", "house": "Com a casa", "ha": "Home Assistant",
           "update": "Firmware", "restart": "Reiniciar", "reboot": "Reiniciar o dispositivo", "poweroff": "Desligar",
           "screen": "Ecrã", "shows": "O ecrã mostra", "face": "O rosto", "dashboard": "Painel",
           "temp": "Temperatura", "memory": "Memória em uso", "disk": "Espaço livre", "wifi": "Sinal Wi-Fi"},
    "ca": {"faceof": "Cara", "form": "El dispositiu és", "display": "Pantalla", "speaker": "Altaveu",
           "think": "Cervell", "self": "Aquí, al dispositiu", "house": "Amb la casa", "ha": "Home Assistant",
           "update": "Microprogramari", "restart": "Reinicia", "reboot": "Reinicia el dispositiu", "poweroff": "Apaga",
           "screen": "Pantalla", "shows": "La pantalla mostra", "face": "La cara", "dashboard": "Tauler",
           "temp": "Temperatura", "memory": "Memòria en ús", "disk": "Espai lliure", "wifi": "Senyal wifi"},
    "gl": {"faceof": "Cara", "form": "O dispositivo é", "display": "Pantalla", "speaker": "Altofalante",
           "think": "Cerebro", "self": "Aquí, no dispositivo", "house": "Coa casa", "ha": "Home Assistant",
           "update": "Firmware", "restart": "Reiniciar", "reboot": "Reiniciar o dispositivo", "poweroff": "Apagar",
           "screen": "Pantalla", "shows": "A pantalla mostra", "face": "A cara", "dashboard": "Panel",
           "temp": "Temperatura", "memory": "Memoria en uso", "disk": "Espazo libre", "wifi": "Sinal wifi"},
    "eu": {"faceof": "Aurpegia", "form": "Gailua da", "display": "Pantaila", "speaker": "Bozgorailua",
           "think": "Garuna", "self": "Hemen, gailuan", "house": "Etxearekin", "ha": "Home Assistant",
           "update": "Firmwarea", "restart": "Berrabiarazi", "reboot": "Berrabiarazi gailua", "poweroff": "Itzali",
           "screen": "Pantaila", "shows": "Pantailak erakusten du", "face": "Aurpegia", "dashboard": "Aginte-panela",
           "temp": "Tenperatura", "memory": "Erabilitako memoria", "disk": "Leku librea", "wifi": "Wifi seinalea"},
}


def read(path, default=""):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}


def env(path):
    return dict(line.split("=", 1) for line in read(path).splitlines() if "=" in line)


def house(*args):
    return subprocess.run(["/usr/local/bin/emkay-house", *args], capture_output=True, text=True)


def ask(folder, what):
    try:
        (Path(folder) / what).touch()
    except OSError as e:
        print(f"could not ask for {what}: {e}", flush=True)


def assist(path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:8089{path}", method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=5).read() or b"{}")
    except (OSError, ValueError):
        return None


def lang():
    code = read_json(Path.home() / ".config/mycroft/mycroft.conf").get("lang") or "en-us"
    return code.lower().split("-")[0]


def update():
    rel = env("/etc/emkay-release")
    build = rel.get("EMKAY_BUILD", "")
    checked = read_json("/var/lib/emkay/update-check.json")
    st = read_json("/run/emkay-update/state.json")
    busy = st.get("step") in ("checking", "downloading", "writing", "restarting", "bootloader") \
        and time.time() - st.get("at", 0) < 3600
    ab = Path("/etc/emkay-layout").exists()
    return {"current": build, "latest": (checked.get("new") or build) if ab else build, "title": "Emkay",
            "url": f"{REPO}/tag/{rel.get('EMKAY_BOOTABLE_VERSION', 'dev')}",
            "summary": ("Emkay's image, written to the other side of the card and tried once"
                        if ab else "This device can't update itself: write the new image"),
            "busy": busy, "progress": st.get("progress") if busy else None}


def backlight():
    found = sorted(glob.glob("/sys/class/backlight/*"))
    return found[0] if found else None


def screen_get():
    bl = backlight()
    top = int(read(f"{bl}/max_brightness", "255") or 255)
    now = int(read(f"{bl}/brightness", "0") or 0)
    return now > 0, max(now, 1) / top


def screen_set(on, brightness):
    bl = backlight()
    top = int(read(f"{bl}/max_brightness", "255") or 255)
    level = brightness if brightness is not None else 1.0
    Path(f"{bl}/brightness").write_text(str(max(1, round(top * max(0.05, min(1.0, level)))) if on else 0))


#: Home Assistant tries again every few seconds; emkay-house decides when it is said again
REFUSED_SECONDS = 600
_refused_at = [0.0]


def refused(why):
    if time.time() - _refused_at[0] < REFUSED_SECONDS:
        return
    _refused_at[0] = time.time()
    subprocess.Popen(["/usr/local/bin/emkay-house", "ha-refused", why], start_new_session=True)


def entities(device, config):
    device.on_refused = refused
    w = WORDS.get(lang(), WORDS["en"])
    mode = house("mode").stdout.strip() or "self"
    places = [m for m in ("self", "house", "ha")
              if m == "ha" or m == "self" and house("can-self").returncode == 0 or m == "house" and HOUSE.exists()]
    by_label = {w[m]: m for m in places}

    def think(label):
        m = by_label.get(label)
        if m and m != mode:
            # emkay-house switches the services; emkay-mode starts this device again
            subprocess.Popen(["/usr/local/bin/emkay-house", m], start_new_session=True)

    def restart_emkay():
        subprocess.run(["systemctl", "--user", "--no-block", "restart", "ovos.service", "lva.service"], check=False)
        ask("/run/emkay-ask", "services")

    form = house("form").stdout.strip() or "display"

    def be(label):
        f = "speaker" if label == w["speaker"] else "display"
        if f != form:
            subprocess.Popen(["/usr/local/bin/emkay-house", "form", f], start_new_session=True)

    by_face = {v: k for k, v in faceurl.FACES.items()}

    def show_face(label):
        if label in by_face:
            faceurl.FACE.parent.mkdir(parents=True, exist_ok=True)
            faceurl.FACE.write_text(by_face[label] + "\n")     # emkay-face-chosen.path shows it

    made = [
        Update("emkay", w["update"], update,
               install=lambda: ask("/run/emkay-update-ask", "apply"),
               check=lambda: ask("/run/emkay-update-ask", "check")),
        Select("thinks", w["think"], [w[m] for m in places], lambda: w.get(mode), think,
               icon="mdi:brain", category=CONFIG),
        *([Select("form", w["form"], [w["display"], w["speaker"]], lambda: w[form], be,
                  icon="mdi:tablet-dashboard", category=CONFIG)] if mode in ("house", "ha") else []),
        Button("restart_emkay", w["restart"], restart_emkay, device_class="restart", category=CONFIG,
               icon="mdi:refresh"),
        Button("restart", w["reboot"], lambda: ask("/run/emkay-ask", "reboot"), device_class="restart",
               category=CONFIG),
        Button("poweroff", w["poweroff"], lambda: ask("/run/emkay-ask", "poweroff"), category=CONFIG,
               icon="mdi:power"),
    ]
    made.append(Select("face", w["faceof"], list(faceurl.FACES.values()), lambda: faceurl.FACES[faceurl.face()],
                       show_face, icon="mdi:emoticon-outline", category=CONFIG))
    if backlight():
        made.append(Light("screen", w["screen"], screen_get, screen_set, icon="mdi:monitor"))
    if mode == "ha" and form == "speaker":
        made.append(Select(
            "screen_shows", w["shows"], [w["face"], w["dashboard"]],
            lambda: w["dashboard" if (assist("/status") or {}).get("screen") == "dashboard" else "face"],
            lambda label: assist("/screen", {"screen": "dashboard" if label == w["dashboard"] else "face"}),
            icon="mdi:monitor-dashboard", category=CONFIG))
    return made
