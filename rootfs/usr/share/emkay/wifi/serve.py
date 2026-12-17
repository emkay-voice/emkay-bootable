"""The page of Emkay's setup Wi-Fi (emkay-wifi), on port 80 while it asks.

  /          for the phone: the Wi-Fis Emkay can see, and a password
  /screen    for Emkay's own screen: the QR code that joins the setup Wi-Fi
  /status    how far it is (/run/emkay-wifi.json), and Emkay's language
  /qr.svg    the QR code that joins it: WIFI:T:nopass;S:Emkay setup NNNN;;
  /qr.svg?open   the QR code that opens this page (http://10.42.0.1/), for a
             phone that joined but didn't show the sign-in page by itself
  /i18n.js   the texts, in Emkay's languages
  POST /wifi {"ssid", "password"}: the one to join

Every other address gives the phone's page, so a phone shows it by itself
as the setup Wi-Fi's sign-in page. Nothing from the outside world.
"""
import http.server
import io
import json
from pathlib import Path

HERE = Path(__file__).parent
STATUS = Path("/run/emkay-wifi.json")
CHOICE = Path("/run/emkay-wifi-choice")
import socket


def ssid():
    """The setup Wi-Fi's name (emkay-wifi writes it)."""
    try:
        return Path("/run/emkay-wifi.ssid").read_text().strip() or "Emkay setup"
    except OSError:
        return "Emkay setup"


def wifi_qr_text():
    name = ssid()
    for c in "\\;,:\"":
        name = name.replace(c, "\\" + c)
    return f"WIFI:T:nopass;S:{name};;"


def language():
    """Emkay's language: the user's mycroft.conf, then the system's."""
    for p in ("/home/emkay/.config/mycroft/mycroft.conf", "/etc/mycroft/mycroft.conf"):
        try:
            lang = json.loads(Path(p).read_text()).get("lang")
            if lang:
                return lang
        except (OSError, ValueError):
            pass
    return "en-US"


PAGE = "http://10.42.0.1/"
#: a phone has opened a page here (any address: the sign-in check counts)
phone_seen = False


def phone_joined():
    """A phone is on the setup Wi-Fi: it has asked for an address."""
    if phone_seen:
        return True
    try:
        leases = Path("/var/lib/NetworkManager/dnsmasq-wlan0.leases").read_text()
        if leases.strip():
            return True
    except OSError:
        pass
    import subprocess
    try:
        out = subprocess.run(["ip", "-4", "neigh", "show", "dev", "wlan0"],
                             capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return any(line.startswith("10.42.0.") and "FAILED" not in line for line in out.splitlines())


def qr_svg(text):
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathFillImage, border=2)
    out = io.BytesIO()
    img.save(out)
    return out.getvalue()


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        global phone_seen
        path, _, query = self.path.partition("?")
        if self.client_address[0].startswith("10.42.0."):
            phone_seen = True
        if path == "/status":
            try:
                status = json.loads(STATUS.read_text())
            except (OSError, ValueError):
                status = {"step": "wifi", "networks": []}
            status["lang"] = language()
            status["ssid"] = ssid()
            status["address"] = f"http://{socket.gethostname()}.local"
            status["phone"] = phone_joined()
            status["page"] = PAGE
            body, kind = json.dumps(status).encode(), "application/json"
        elif path == "/qr.svg":
            body, kind = qr_svg(PAGE if query == "open" else wifi_qr_text()), "image/svg+xml"
        elif path == "/i18n.js":
            body, kind = (HERE / "i18n.js").read_bytes(), "text/javascript; charset=utf-8"
        elif path == "/icon.svg":
            body, kind = (HERE / "icon.svg").read_bytes(), "image/svg+xml"
        elif path == "/screen":
            body, kind = (HERE / "screen.html").read_bytes(), "text/html; charset=utf-8"
        else:
            body, kind = (HERE / "index.html").read_bytes(), "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.split("?")[0] == "/wifi":
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                body = {}
            ssid, password = str(body.get("ssid") or ""), str(body.get("password") or "")
            if 0 < len(ssid.encode()) <= 32 and len(password) <= 63:
                CHOICE.touch(mode=0o600)
                CHOICE.write_text(json.dumps({"ssid": ssid, "password": password}))
                self.send_response(204)
                self.end_headers()
                return
        self.send_error(409)

    def log_message(self, *args):
        pass


http.server.ThreadingHTTPServer(("", 80), Page).serve_forever()
