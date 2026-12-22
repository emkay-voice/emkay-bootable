"""Emkay Assist's own page, on port 80: http://emkay-NNNN.local.

There is no OpenVoiceOS on Emkay Assist, so no control panel; this small page
does what Emkay Assist needs, from a phone on the same network:

  /                 the phone's page: Home Assistant, ssh, the dashboard
  /status           how things are (JSON)
  POST /ha          {"url"}: Home Assistant's address -> {"authorize": url}
  /auth/callback    Home Assistant's login comes back here (?code, ?state)
  POST /logout      forget the login
  POST /dashboard   {"path"}: which dashboard the screen shows, e.g. /lovelace/0
  POST /screen      {"screen": "face" | "dashboard"}: what the screen shows when
                    nobody talks (the face, or the dashboard with the face over it)
  POST /ssh         {"on": bool}: ssh on or off (emkay-assist-ssh does it)
  /screen           for the device's own screen: Home Assistant once logged
                    in, until then the face and a QR code for this page
  /qr.svg?text=     a QR code
  /face/...         ovos-gui-web's library (the face)
  /session          only from the device itself: the login, for the screen's
                    extension to put in Home Assistant's page

The login is Home Assistant's own (OAuth, as its apps log in): the phone
logs in on Home Assistant's page, which sends it back to /auth/callback with
a code; the device takes the code to Home Assistant for a refresh token. Its
client_id is this page's own address, http://emkay-NNNN.local/ (or the
address the phone used), so Home Assistant lists it under the user's
refresh tokens, where it can be taken back.
"""
import http.server
import io
import json
import os
import secrets
import socket
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
CONF = Path.home() / ".config" / "emkay-assist"
HA = CONF / "ha.json"              # {"url", "dashboard", "screen", "tokens": {...}}
SSH_WANTED = Path("/run/emkay-assist/ssh")
PENDING = {}                       # state -> {"url", "client_id", "redirect", "t"}
LOCK = threading.Lock()


def name():
    try:
        return Path("/var/lib/emkay/name").read_text().strip()
    except OSError:
        return socket.gethostname()


def load():
    try:
        return json.loads(HA.read_text())
    except (OSError, ValueError):
        return {}


def save(data):
    CONF.mkdir(parents=True, exist_ok=True)
    tmp = HA.with_suffix(".tmp")
    # only emkay reads it: the screen's browser (emkay) needs the token
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, HA)


def clean_url(url):
    """http(s)://host[:port], no path: Home Assistant's origin."""
    url = (url or "").strip()
    if not url:
        return ""
    if "://" not in url:
        url = "http://" + url
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("not an address")
    port = u.port or (8123 if u.scheme == "http" and ":" not in u.netloc else None)
    host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
    return f"{u.scheme}://{host}" + (f":{port}" if port else "")


def discover(seconds=2.5):
    """Home Assistants on the network (mDNS, _home-assistant._tcp)."""
    found = []
    try:
        from zeroconf import ServiceBrowser, Zeroconf
    except ImportError:
        return found
    zc = Zeroconf()

    class Listener:
        def add_service(self, zc, type_, name_):
            info = zc.get_service_info(type_, name_, timeout=1500)
            if not info:
                return
            props = {k.decode(): (v or b"").decode() for k, v in info.properties.items()}
            url = props.get("internal_url") or props.get("base_url")
            if not url:
                addrs = info.parsed_addresses()
                if addrs:
                    url = f"http://{addrs[0]}:{info.port}"
            if url and url not in found:
                found.append(url.rstrip("/"))

        def update_service(self, *a):
            pass

        def remove_service(self, *a):
            pass

    ServiceBrowser(zc, "_home-assistant._tcp.local.", Listener())
    time.sleep(seconds)
    zc.close()
    return found


DISCOVERED = {"t": 0, "urls": []}


def discovered():
    if time.time() - DISCOVERED["t"] > 60:
        DISCOVERED["urls"] = discover()
        DISCOVERED["t"] = time.time()
    return DISCOVERED["urls"]


def ssh_on():
    return os.path.exists("/etc/systemd/system/multi-user.target.wants/ssh.service") or \
        os.path.exists("/etc/systemd/system/sockets.target.wants/ssh.socket")


def status():
    d = load()
    t = d.get("tokens") or {}
    return {
        "name": name(),
        "version": release().get("EMKAY_BOOTABLE_VERSION", "dev"),
        "kind": release().get("EMKAY_KIND", ""),
        "ha": d.get("url", ""),
        "logged_in": bool(t.get("refresh_token")),
        "dashboard": d.get("dashboard", ""),
        "screen": d.get("screen", "face"),
        # looked for only while there is no login (it takes a moment)
        "discovered": [] if t.get("refresh_token") else discovered(),
        "ssh": ssh_on(),
        "ips": ips(),
    }


def ips():
    """The device's own IPv4 addresses (for a phone that doesn't know .local)."""
    import subprocess
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"],
                             capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.split()[3].split("/")[0] for line in out.splitlines() if len(line.split()) > 3]


def release():
    out = {}
    try:
        for line in Path("/etc/emkay-release").read_text().splitlines():
            if "=" in line:
                k, _, v = line.partition("=")
                out[k] = v
    except OSError:
        pass
    return out


def qr_svg(text):
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue()


def exchange(pending, code):
    """The login's code for Home Assistant's tokens."""
    body = urllib.parse.urlencode({
        "grant_type": "authorization_code", "code": code, "client_id": pending["client_id"],
    }).encode()
    req = urllib.request.Request(pending["url"] + "/auth/token", data=body,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15) as r:
        tok = json.load(r)
    if not tok.get("refresh_token"):
        raise ValueError("no refresh token")
    # as Home Assistant's own page keeps them (hassTokens), so its page
    # takes them as its own login
    return {
        "hassUrl": pending["url"],
        "clientId": pending["client_id"],
        "access_token": tok["access_token"],
        "token_type": tok.get("token_type", "Bearer"),
        "expires_in": tok.get("expires_in", 1800),
        "refresh_token": tok["refresh_token"],
        "expires": int(time.time() * 1000) + int(tok.get("expires_in", 1800)) * 1000,
    }


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "EmkayAssist"

    def log_message(self, fmt, *args):
        pass

    def local(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def file(self, path, ctype=None):
        types = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
                 ".svg": "image/svg+xml", ".json": "application/json", ".png": "image/png"}
        try:
            data = path.read_bytes()
        except OSError:
            return self.send(404, {"error": "not here"})
        self.send(200, data, ctype or types.get(path.suffix, "application/octet-stream"))

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return {}

    def own_origin(self):
        """This page as the phone reached it: the login's client_id."""
        host = (self.headers.get("Host") or name() + ".local").strip()
        return f"http://{host}/"

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(u.query)
        path = u.path
        if path in ("/", "/index.html"):
            return self.file(HERE / "panel" / "index.html")
        if path == "/screen":
            return self.file(HERE / "panel" / "screen.html")
        if path.startswith("/panel/"):
            return self.file(HERE / "panel" / Path(path).name)
        if path == "/assist-face.js":
            # the extension's face, for the screen page too
            return self.file(HERE / "extension" / "face.js")
        if path.startswith("/face/"):
            rel = Path(path[len("/face/"):])
            if ".." in rel.parts:
                return self.send(404, {})
            return self.file(HERE / "face" / rel)
        if path == "/status":
            return self.send(200, status())
        if path == "/icon.svg":
            return self.file(Path("/usr/share/emkay/logo.svg"))
        if path == "/qr.svg":
            return self.send(200, qr_svg((q.get("text") or [""])[0]), "image/svg+xml")
        if path == "/session":
            # the token, only for the device's own screen
            if not self.local():
                return self.send(403, {"error": "only on the device"})
            d = load()
            return self.send(200, {"url": d.get("url", ""), "dashboard": d.get("dashboard", ""),
                                   "screen": d.get("screen", "face"),
                                   "tokens": d.get("tokens")})
        if path == "/auth/callback":
            return self.callback(q)
        return self.file(HERE / "panel" / "index.html")

    def callback(self, q):
        state = (q.get("state") or [""])[0]
        code = (q.get("code") or [""])[0]
        with LOCK:
            pending = PENDING.pop(state, None)
        if not pending or not code:
            return self.send(302, b"", "text/plain", {"Location": "/?login=failed"})
        try:
            tokens = exchange(pending, code)
        except Exception as e:  # noqa: BLE001
            print("login failed:", e, flush=True)
            return self.send(302, b"", "text/plain", {"Location": "/?login=failed"})
        d = load()
        d.update({"url": pending["url"], "tokens": tokens})
        save(d)
        print(f"logged in to {pending['url']} as {pending['client_id']}", flush=True)
        return self.send(302, b"", "text/plain", {"Location": "/?login=ok"})

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        b = self.body()
        if path == "/ha":
            try:
                url = clean_url(b.get("url"))
            except ValueError:
                return self.send(400, {"error": "address"})
            client_id = self.own_origin()
            redirect = client_id + "auth/callback"
            state = secrets.token_urlsafe(16)
            with LOCK:
                now = time.time()
                for k in [k for k, v in PENDING.items() if now - v["t"] > 900]:
                    PENDING.pop(k)
                PENDING[state] = {"url": url, "client_id": client_id, "t": now}
            d = load()
            if d.get("url") != url:
                d = {"url": url, "dashboard": d.get("dashboard", ""), "screen": d.get("screen", "face")}
                save(d)
            auth = url + "/auth/authorize?" + urllib.parse.urlencode({
                "response_type": "code", "client_id": client_id,
                "redirect_uri": redirect, "state": state})
            return self.send(200, {"authorize": auth})
        if path == "/logout":
            d = load()
            d.pop("tokens", None)
            save(d)
            return self.send(200, {"ok": True})
        if path == "/dashboard":
            p = (b.get("path") or "").strip()
            if p and not p.startswith("/"):
                p = "/" + p
            d = load()
            d["dashboard"] = p
            save(d)
            return self.send(200, {"ok": True})
        if path == "/screen":
            if b.get("screen") not in ("face", "dashboard"):
                return self.send(400, {"error": "face or dashboard"})
            d = load()
            d["screen"] = b["screen"]
            save(d)
            return self.send(200, {"ok": True})
        if path == "/ssh":
            try:
                SSH_WANTED.write_text("on\n" if b.get("on") else "off\n")
            except OSError as e:
                return self.send(500, {"error": str(e)})
            return self.send(200, {"ok": True})
        return self.send(404, {"error": "not here"})


class Server(http.server.ThreadingHTTPServer):
    address_family = socket.AF_INET6
    daemon_threads = True

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "80"))
    print(f"Emkay Assist's page on port {port}", flush=True)
    Server(("::", port), Handler).serve_forever()
