"""The Emkay device in Home Assistant: an ESPHome device of its own, in every mode.

Home Assistant finds it as it finds any ESPHome device (mDNS, _esphomelib._tcp,
port 6054) – nothing to install there. On its device page:

    Update                Emkay's own image (emkay-update): the new version, Install,
                          how far it is – also under Settings → Updates
    Start Emkay again     the services; Start the device again; Turn off
    Screen                a light: on/off and brightness, the display's backlight
    Screen shows          with Home Assistant as Emkay's brain: Emkay's face or the dashboard
    Temperature, Memory in use, Free space, Wi-Fi signal

Root's steps are asked for as the device's page asks for them: a file in
/run/emkay-update-ask (check, apply) or /run/emkay-ask (services, reboot,
poweroff) – this runs as emkay. The ESPHome API itself is Linux Voice
Assistant's (linux_voice_assistant.api_server and .zeroconf, Apache-2.0,
github.com/OHF-Voice/linux-voice-assistant), so it runs in LVA's venv; with
Home Assistant as the brain, LVA is a second device beside this one (the voice).

Run by emkay-esphome.service: ~/lva/.venv/bin/python esphome_device.py
"""
import asyncio
import glob
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path.home() / "lva"))

# pylint: disable=no-name-in-module,wrong-import-position
from aioesphomeapi.api_pb2 import (  # type: ignore[attr-defined]  # noqa: E402
    ButtonCommandRequest,
    DeviceInfoRequest,
    DeviceInfoResponse,
    LightCommandRequest,
    LightStateResponse,
    ListEntitiesButtonResponse,
    ListEntitiesDoneResponse,
    ListEntitiesLightResponse,
    ListEntitiesRequest,
    ListEntitiesSelectResponse,
    ListEntitiesSensorResponse,
    ListEntitiesUpdateResponse,
    SelectCommandRequest,
    SelectStateResponse,
    SensorStateResponse,
    SubscribeHomeAssistantStatesRequest,
    SubscribeStatesRequest,
    UpdateCommandRequest,
    UpdateStateResponse,
)
from aioesphomeapi.model import ColorMode, EntityCategory, UpdateCommand  # noqa: E402
from linux_voice_assistant.api_server import APIServer  # noqa: E402
from linux_voice_assistant.zeroconf import start_discovery  # noqa: E402

PORT = 6054                      # LVA has 6053
REPO = "https://github.com/emkay-voice/emkay-bootable/releases"
EVERY = 10                       # seconds between the sensors' states

#: what Home Assistant shows, in the device's language (the entity names)
WORDS = {
    "en": {"think": "Where Emkay thinks", "self": "Here, on the device", "house": "With the house", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Start Emkay again", "reboot": "Start the device again", "poweroff": "Turn off",
           "screen": "Screen", "shows": "Screen shows", "face": "Emkay's face", "dashboard": "Dashboard",
           "temp": "Temperature", "memory": "Memory in use", "disk": "Free space", "wifi": "Wi-Fi signal"},
    "da": {"think": "Hvor Emkay tænker", "self": "Her, på enheden", "house": "Med huset", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Genstart Emkay", "reboot": "Genstart enheden", "poweroff": "Sluk",
           "screen": "Skærm", "shows": "Skærmen viser", "face": "Emkays ansigt", "dashboard": "Dashboard",
           "temp": "Temperatur", "memory": "Hukommelse i brug", "disk": "Ledig plads", "wifi": "Wi-Fi-signal"},
    "de": {"think": "Wo Emkay denkt", "self": "Hier, auf dem Gerät", "house": "Mit dem Haus", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Emkay neu starten", "reboot": "Gerät neu starten", "poweroff": "Ausschalten",
           "screen": "Bildschirm", "shows": "Bildschirm zeigt", "face": "Emkays Gesicht", "dashboard": "Dashboard",
           "temp": "Temperatur", "memory": "Belegter Speicher", "disk": "Freier Platz", "wifi": "WLAN-Signal"},
    "sv": {"think": "Var Emkay tänker", "self": "Här, på enheten", "house": "Med huset", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Starta om Emkay", "reboot": "Starta om enheten", "poweroff": "Stäng av",
           "screen": "Skärm", "shows": "Skärmen visar", "face": "Emkays ansikte", "dashboard": "Instrumentpanel",
           "temp": "Temperatur", "memory": "Minne som används", "disk": "Ledigt utrymme", "wifi": "Wi-Fi-signal"},
    "nb": {"think": "Hvor Emkay tenker", "self": "Her, på enheten", "house": "Med huset", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Start Emkay på nytt", "reboot": "Start enheten på nytt", "poweroff": "Slå av",
           "screen": "Skjerm", "shows": "Skjermen viser", "face": "Emkays ansikt", "dashboard": "Dashbord",
           "temp": "Temperatur", "memory": "Minne i bruk", "disk": "Ledig plass", "wifi": "Wi-Fi-signal"},
    "nl": {"think": "Waar Emkay denkt", "self": "Hier, op het apparaat", "house": "Met het huis", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Emkay opnieuw starten", "reboot": "Apparaat opnieuw starten", "poweroff": "Uitschakelen",
           "screen": "Scherm", "shows": "Scherm toont", "face": "Emkays gezicht", "dashboard": "Dashboard",
           "temp": "Temperatuur", "memory": "Geheugen in gebruik", "disk": "Vrije ruimte", "wifi": "Wifi-signaal"},
    "fr": {"think": "Où Emkay réfléchit", "self": "Ici, sur l'appareil", "house": "Avec la maison", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Redémarrer Emkay", "reboot": "Redémarrer l'appareil", "poweroff": "Éteindre",
           "screen": "Écran", "shows": "L'écran montre", "face": "Le visage d'Emkay", "dashboard": "Tableau de bord",
           "temp": "Température", "memory": "Mémoire utilisée", "disk": "Espace libre", "wifi": "Signal Wi-Fi"},
    "es": {"think": "Dónde piensa Emkay", "self": "Aquí, en el dispositivo", "house": "Con la casa", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Reiniciar Emkay", "reboot": "Reiniciar el dispositivo", "poweroff": "Apagar",
           "screen": "Pantalla", "shows": "La pantalla muestra", "face": "La cara de Emkay", "dashboard": "Panel",
           "temp": "Temperatura", "memory": "Memoria en uso", "disk": "Espacio libre", "wifi": "Señal wifi"},
    "it": {"think": "Dove pensa Emkay", "self": "Qui, sul dispositivo", "house": "Con la casa", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Riavvia Emkay", "reboot": "Riavvia il dispositivo", "poweroff": "Spegni",
           "screen": "Schermo", "shows": "Lo schermo mostra", "face": "Il volto di Emkay", "dashboard": "Dashboard",
           "temp": "Temperatura", "memory": "Memoria in uso", "disk": "Spazio libero", "wifi": "Segnale Wi-Fi"},
    "pt": {"think": "Onde o Emkay pensa", "self": "Aqui, no dispositivo", "house": "Com a casa", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Reiniciar o Emkay", "reboot": "Reiniciar o dispositivo", "poweroff": "Desligar",
           "screen": "Ecrã", "shows": "O ecrã mostra", "face": "O rosto do Emkay", "dashboard": "Painel",
           "temp": "Temperatura", "memory": "Memória em uso", "disk": "Espaço livre", "wifi": "Sinal Wi-Fi"},
    "ca": {"think": "On pensa l'Emkay", "self": "Aquí, al dispositiu", "house": "Amb la casa", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Reinicia l'Emkay", "reboot": "Reinicia el dispositiu", "poweroff": "Apaga",
           "screen": "Pantalla", "shows": "La pantalla mostra", "face": "La cara de l'Emkay", "dashboard": "Tauler",
           "temp": "Temperatura", "memory": "Memòria en ús", "disk": "Espai lliure", "wifi": "Senyal wifi"},
    "gl": {"think": "Onde pensa Emkay", "self": "Aquí, no dispositivo", "house": "Coa casa", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Reiniciar Emkay", "reboot": "Reiniciar o dispositivo", "poweroff": "Apagar",
           "screen": "Pantalla", "shows": "A pantalla mostra", "face": "A cara de Emkay", "dashboard": "Panel",
           "temp": "Temperatura", "memory": "Memoria en uso", "disk": "Espazo libre", "wifi": "Sinal wifi"},
    "eu": {"think": "Non pentsatzen duen Emkayk", "self": "Hemen, gailuan", "house": "Etxearekin", "ha": "Home Assistant",
           "update": "Emkay", "restart": "Berrabiarazi Emkay", "reboot": "Berrabiarazi gailua", "poweroff": "Itzali",
           "screen": "Pantaila", "shows": "Pantailak erakusten du", "face": "Emkayren aurpegia", "dashboard": "Aginte-panela",
           "temp": "Tenperatura", "memory": "Erabilitako memoria", "disk": "Leku librea", "wifi": "Wifi seinalea"},
}

K_UPDATE, K_RESTART, K_REBOOT, K_POWEROFF, K_SCREEN, K_SHOWS, K_TEMP, K_MEM, K_DISK, K_WIFI, K_THINK = range(1, 12)
HOUSE = Path.home() / ".config/emkay/house.json"
# systemctl --user from emkay's system service needs emkay's own manager
os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")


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


def mode():
    return subprocess.run(["/usr/local/bin/emkay-house", "mode"], capture_output=True, text=True).stdout.strip() or "self"


def can_self():
    return subprocess.run(["/usr/local/bin/emkay-house", "can-self"], check=False).returncode == 0


def places():
    """Where it can think: here only with the memory for it, with the house only once paired."""
    return [m for m in ("self", "house", "ha")
            if m == "ha" or m == "self" and can_self() or m == "house" and HOUSE.exists()]


def lang():
    code = read_json(Path.home() / ".config/mycroft/mycroft.conf").get("lang") or "en-us"
    return code.lower().split("-")[0]


def mac():
    """A MAC of its own: ESPHome tells devices apart by it, and LVA has the real one.
    Locally administered, from the machine's id, so it stays the same."""
    h = hashlib.sha256(("emkay-device:" + read("/etc/machine-id")).encode()).digest()
    return ":".join(f"{b:02x}" for b in bytes([(h[0] | 0x02) & 0xFE]) + h[1:6])


def my_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def ask(folder, what):
    try:
        (Path(folder) / what).touch()
    except OSError as e:
        print(f"could not ask for {what}: {e}", flush=True)


def backlight():
    found = sorted(glob.glob("/sys/class/backlight/*"))
    return found[0] if found else None


def assist(path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:8089{path}", method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=5).read() or b"{}")
    except (OSError, ValueError):
        return None


class Device(APIServer):
    """One connection from Home Assistant."""
    clients = set()

    def __init__(self, name, friendly):
        super().__init__(name)
        self.friendly = friendly
        self.w = WORDS.get(lang(), WORDS["en"])
        self.mode = mode()
        self.ha = self.mode == "ha"
        self.places = places()
        self.transport_ = None

    def connection_made(self, transport):
        super().connection_made(transport)
        self.transport_ = transport
        Device.clients.add(self)

    def connection_lost(self, exc):
        super().connection_lost(exc)
        Device.clients.discard(self)

    # ---- what it is
    def entities(self):
        w = self.w
        yield ListEntitiesUpdateResponse(object_id="emkay", key=K_UPDATE, name=w["update"], device_class="firmware",
                                         entity_category=EntityCategory.CONFIG)
        yield ListEntitiesButtonResponse(object_id="restart_emkay", key=K_RESTART, name=w["restart"],
                                         device_class="restart", entity_category=EntityCategory.CONFIG, icon="mdi:refresh")
        yield ListEntitiesButtonResponse(object_id="restart", key=K_REBOOT, name=w["reboot"], device_class="restart",
                                         entity_category=EntityCategory.CONFIG)
        yield ListEntitiesButtonResponse(object_id="poweroff", key=K_POWEROFF, name=w["poweroff"],
                                         entity_category=EntityCategory.CONFIG, icon="mdi:power")
        yield ListEntitiesSelectResponse(object_id="thinks", key=K_THINK, name=w["think"], icon="mdi:brain",
                                         options=[w[m] for m in self.places], entity_category=EntityCategory.CONFIG)
        if backlight():
            yield ListEntitiesLightResponse(object_id="screen", key=K_SCREEN, name=w["screen"], icon="mdi:monitor",
                                            supported_color_modes=[ColorMode.BRIGHTNESS])
        if self.ha:
            yield ListEntitiesSelectResponse(object_id="screen_shows", key=K_SHOWS, name=w["shows"],
                                             options=[w["face"], w["dashboard"]], icon="mdi:monitor-dashboard",
                                             entity_category=EntityCategory.CONFIG)
        sensor = dict(entity_category=EntityCategory.DIAGNOSTIC, state_class=1)
        yield ListEntitiesSensorResponse(object_id="temperature", key=K_TEMP, name=w["temp"], unit_of_measurement="°C",
                                         device_class="temperature", accuracy_decimals=0, **sensor)
        yield ListEntitiesSensorResponse(object_id="memory", key=K_MEM, name=w["memory"], unit_of_measurement="%",
                                         icon="mdi:memory", accuracy_decimals=0, **sensor)
        yield ListEntitiesSensorResponse(object_id="free_space", key=K_DISK, name=w["disk"], unit_of_measurement="GB",
                                         icon="mdi:harddisk", accuracy_decimals=1, **sensor)
        yield ListEntitiesSensorResponse(object_id="wifi_signal", key=K_WIFI, name=w["wifi"], unit_of_measurement="dBm",
                                         device_class="signal_strength", accuracy_decimals=0, **sensor)

    # ---- how it is
    def states(self):
        yield self.update_state()
        yield SelectStateResponse(key=K_THINK, state=self.w.get(self.mode, ""), missing_state=self.mode not in self.places)
        bl = backlight()
        if bl:
            top = int(read(f"{bl}/max_brightness", "255") or 255)
            now = int(read(f"{bl}/brightness", "0") or 0)
            yield LightStateResponse(key=K_SCREEN, state=now > 0, brightness=max(now, 1) / top,
                                     color_mode=ColorMode.BRIGHTNESS)
        if self.ha:
            st = assist("/status") or {}
            yield SelectStateResponse(key=K_SHOWS, state=self.w["dashboard" if st.get("screen") == "dashboard" else "face"])
        temp = read("/sys/class/thermal/thermal_zone0/temp")
        yield SensorStateResponse(key=K_TEMP, state=int(temp) / 1000 if temp.isdigit() else 0, missing_state=not temp.isdigit())
        mem = {}
        for line in read("/proc/meminfo").splitlines():
            k, _, v = line.partition(":")
            mem[k] = int(v.split()[0]) if v.split() else 0
        total = mem.get("MemTotal") or 1
        yield SensorStateResponse(key=K_MEM, state=100 * (total - mem.get("MemAvailable", 0)) / total)
        disk = shutil.disk_usage("/data" if Path("/data").is_dir() else "/")
        yield SensorStateResponse(key=K_DISK, state=disk.free / (1 << 30))
        rssi = None
        for line in read("/proc/net/wireless").splitlines()[2:]:
            parts = line.split()
            if len(parts) > 3:
                try:
                    rssi = float(parts[3].rstrip("."))
                except ValueError:
                    pass
        yield SensorStateResponse(key=K_WIFI, state=rssi or 0, missing_state=rssi is None)

    def update_state(self):
        rel = env("/etc/emkay-release")
        build = rel.get("EMKAY_BUILD", "")
        checked = read_json("/var/lib/emkay/update-check.json")
        st = read_json("/run/emkay-update/state.json")
        busy = st.get("step") in ("checking", "downloading", "writing", "restarting", "bootloader") \
            and time.time() - st.get("at", 0) < 3600
        new = checked.get("new") or build
        ab = Path("/etc/emkay-layout").exists()
        return UpdateStateResponse(
            key=K_UPDATE, current_version=build, latest_version=new if ab else build, title="Emkay",
            release_url=f"{REPO}/tag/{rel.get('EMKAY_BOOTABLE_VERSION', 'dev')}",
            release_summary=("Emkay's image, written to the other side of the card and tried once"
                             if ab else "This device can't update itself: write the new image"),
            in_progress=busy, has_progress=busy and st.get("progress") is not None,
            progress=float(st.get("progress") or 0))

    # ---- what Home Assistant asks
    def handle_message(self, msg):
        if isinstance(msg, DeviceInfoRequest):
            rel = env("/etc/emkay-release")
            yield DeviceInfoResponse(uses_password=False, name=self.name, friendly_name=self.friendly,
                                     mac_address=mac(), manufacturer="Emkay",
                                     model="Mycroft Mark II" if rel.get("EMKAY_KIND") == "mark2"
                                     else read("/proc/device-tree/model").strip("\x00") or "Emkay",
                                     project_name="Emkay.Emkay", project_version=rel.get("EMKAY_BUILD", ""),
                                     esphome_version="2025.9.0", api_encryption_supported=False)
        elif isinstance(msg, ListEntitiesRequest):
            yield from self.entities()
            yield ListEntitiesDoneResponse()
        elif isinstance(msg, (SubscribeStatesRequest, SubscribeHomeAssistantStatesRequest)):
            yield from self.states()
        elif isinstance(msg, ButtonCommandRequest):
            if msg.key == K_RESTART:
                subprocess.run(["systemctl", "--user", "--no-block", "restart", "ovos.service", "lva.service"], check=False)
                ask("/run/emkay-ask", "services")
            elif msg.key == K_REBOOT:
                ask("/run/emkay-ask", "reboot")
            elif msg.key == K_POWEROFF:
                ask("/run/emkay-ask", "poweroff")
        elif isinstance(msg, UpdateCommandRequest) and msg.key == K_UPDATE:
            ask("/run/emkay-update-ask", "apply" if msg.command == UpdateCommand.INSTALL else "check")
            yield self.update_state()
        elif isinstance(msg, LightCommandRequest) and msg.key == K_SCREEN:
            bl = backlight()
            if bl:
                top = int(read(f"{bl}/max_brightness", "255") or 255)
                level = msg.brightness if msg.has_brightness else 1.0
                value = max(1, round(top * max(0.05, min(1.0, level)))) if (not msg.has_state or msg.state) else 0
                try:
                    Path(f"{bl}/brightness").write_text(str(value))
                except OSError as e:
                    print(f"backlight: {e}", flush=True)
            yield from (s for s in self.states() if isinstance(s, LightStateResponse))
        elif isinstance(msg, SelectCommandRequest) and msg.key == K_THINK:
            m = next((m for m in self.places if self.w[m] == msg.state), None)
            if m and m != self.mode:
                # emkay-house switches the services; Home Assistant comes back to new entities (main)
                subprocess.Popen(["/usr/local/bin/emkay-house", m], start_new_session=True)
            yield SelectStateResponse(key=K_THINK, state=msg.state)
        elif isinstance(msg, SelectCommandRequest) and msg.key == K_SHOWS:
            assist("/screen", {"screen": "dashboard" if msg.state == self.w["dashboard"] else "face"})
            yield SelectStateResponse(key=K_SHOWS, state=msg.state)


async def main():
    name = (read("/var/lib/emkay/name") or socket.gethostname()) + "-emkay"
    friendly = "Emkay " + (read("/var/lib/emkay/name") or socket.gethostname())
    loop = asyncio.get_running_loop()
    server = await loop.create_server(lambda: Device(name, friendly), host="0.0.0.0", port=PORT)
    await start_discovery(True, PORT, mac().replace(":", ""), my_ip(), name=name)
    print(f"the Emkay device for Home Assistant: {name} on port {PORT}", flush=True)
    async with server:
        while True:
            await asyncio.sleep(EVERY)
            now, can = mode(), places()
            for client in list(Device.clients):
                if (client.mode, client.places) != (now, can) and client.transport_:
                    # thinking somewhere else changes what there is (Screen shows): Home Assistant
                    # connects again and asks for the entities anew
                    client.transport_.close()
                    continue
                try:
                    client.send_messages(list(client.states()))
                except Exception as e:  # noqa: BLE001 - the next round tries again
                    print(f"states: {e}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
