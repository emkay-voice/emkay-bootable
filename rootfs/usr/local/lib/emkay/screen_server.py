"""The screen's own server, on 127.0.0.1:8099 – for the device's browser only.

    /                     the screen's files: ovos-gui-web (the face) and
                          the start screen (/usr/share/emkay/screen)
    /emkay/               Emkay itself, with the device brain (emkay#384),
                          when the image has it (/usr/share/emkay/web)
    /emkay-device.json    what this device is and where it can think
    /think/…              where Emkay thinks: the device's page's /think/api/
                          (emkay-house page, port 80), on this origin
    /gui/<skill>/web/<page>.json   a skill's own page for the face (ovos-gui-web's &pages=):
                          OVOS' GUI cache, the web pages only
    /panel/…              OpenVoiceOS' control panel (127.0.0.1:8088), on this origin,
                          so Emkay's page and the panel share it and Emkay
                          never needs the panel's port

Emkay's page asks /emkay-device.json and shows, under "Hvor skal Emkay
tænke?", only the brains the device offers; the choice goes to /think/api/do
(no spoken code: the request comes from the device itself). As
emkay, on Python's standard library (emkay-screen-files.service).
"""
import http.client
import http.server
import json
import socket
import subprocess
import urllib.parse
from pathlib import Path

import faceurl

SCREEN = Path("/usr/share/emkay/screen")
WEB = Path("/usr/share/emkay/web")
#: OVOS' GUI cache: every skill's gui/ folder, copied there by ovos-gui
GUI_CACHE = Path.home() / ".cache/ovos_gui"
#: prefix -> (port, the path there in its place)
PROXIES = {"/think/": (80, "/think/"), "/panel/": (8088, "/")}
#: emkay-house's ways to think, by the name of Emkay's brain for each
BRAINS = {"self": "device", "house": "hivemind", "ha": "homeassistant"}
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te",
       "trailers", "transfer-encoding", "upgrade", "host", "content-length"}


def device():
    mode = subprocess.run(["/usr/local/bin/emkay-house", "mode"], capture_output=True,
                          text=True).stdout.strip() or "self"
    can_self = subprocess.run(["/usr/local/bin/emkay-house", "can-self"]).returncode == 0
    offered = (["self"] if can_self else []) + ["house", "ha"]
    try:
        kind = dict(l.split("=", 1) for l in Path("/etc/emkay-release").read_text().splitlines()
                    if "=" in l).get("EMKAY_KIND")
    except OSError:
        kind = None
    try:
        model = "Mycroft Mark II" if kind == "mark2" else \
            Path("/proc/device-tree/model").read_text().strip("\0").strip()
    except OSError:
        model = "Emkay"
    return {"device": model, "name": socket.gethostname(),
            "brains": [BRAINS[m] for m in offered],
            "brain": BRAINS.get(mode),          # None: not chosen yet (the start guide)
            "think": "/think/", "panel": "/panel/"}


class Screen(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(SCREEN), **kw)

    def log_message(self, fmt, *args):
        pass

    def translate_path(self, path):
        p = urllib.parse.urlsplit(path).path
        if p.startswith("/gui/"):
            # only a skill's web pages (<skill>/web/<page>.json), nothing else of the cache
            target = (GUI_CACHE / p[len("/gui/"):]).resolve()
            ok = (str(target).startswith(str(GUI_CACHE) + "/") and target.suffix == ".json"
                  and target.parent.name == "web")
            return str(target) if ok else str(GUI_CACHE / "-")
        if p == "/emkay" or p.startswith("/emkay/"):
            rest = p[len("/emkay"):].lstrip("/")
            target = (WEB / rest).resolve()
            return str(target) if str(target).startswith(str(WEB)) else str(WEB / "index.html")
        return super().translate_path(path)

    def _proxy(self):
        for prefix, (port, there) in PROXIES.items():
            if self.path.startswith(prefix):
                break
        else:
            return False
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            conn.request(self.command, there + self.path[len(prefix):], body=body, headers=headers)
            r = conn.getresponse()
            data = r.read()
        except OSError as e:
            self.send_error(502, f"nothing answers on port {port}: {e}")
            return True
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        return True

    def do_GET(self):
        if self.path.split("?")[0] == "/face":
            # the face, told where this device hears, thinks and speaks (faceurl.py)
            self.send_response(302)
            self.send_header("Location", "/?legacy=ws://127.0.0.1:8181/core&" + faceurl.params())
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.split("?")[0] == "/emkay-device.json":
            data = json.dumps(device()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if not self._proxy():
            super().do_GET()

    def do_POST(self):
        if not self._proxy():
            self.send_error(404)

    do_PUT = do_DELETE = do_PATCH = do_POST


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", 8099), Screen).serve_forever()
