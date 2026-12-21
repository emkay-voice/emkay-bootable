"""Emkay's face on the network, for a device with no screen: http://<name>.local:8090

The same face as on a screen (ovos-gui-web, /usr/share/emkay/screen), opened from a phone
or a PC. The face reaches OpenVoiceOS the legacy way, as on the screen – the core bus and
ovos-gui's socket – but those listen only on the device itself (127.0.0.1), and the core
bus is the whole of OpenVoiceOS: whoever is on it can make the device do anything. So
this server stands between them and lets through only what a face needs:

    /core  down: ovos-gui's port answer, and what the face follows (listening, speaking
                 with its visemes, what was heard and said, expressions)
           up:   "a face is here" (mycroft.gui.connected) and "listen" (a tap on the face)
    /gui   down: ovos-gui's pages and their data
           up:   "a face is here", and a skill page's buttons (mycroft.events.triggered)

Nothing else goes up: no utterances, no settings, no skills. Changes are the control
panel's and the think page's (with the spoken code), not the face's. As emkay, on
Debian's python3-websockets (emkay-face-web.service, only when no screen is connected).
"""
import asyncio
import json
import mimetypes
import sys
from http import HTTPStatus
from pathlib import Path

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.http11 import Response

import faceurl

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8090
SCREEN = Path("/usr/share/emkay/screen")
CORE, GUI = "ws://127.0.0.1:8181/core", "ws://127.0.0.1:{port}/gui"

#: what the face follows on the core bus (ovos-gui-web src/status.ts, ovos-gui-tui status.py)
FOLLOWS = {
    "recognizer_loop:wakeword", "recognizer_loop:record_begin", "recognizer_loop:record_end",
    "recognizer_loop:speech.recognition.unknown", "recognizer_loop:utterance", "recognizer_loop:sleep",
    "recognizer_loop:audio_output_start", "recognizer_loop:audio_output_end", "mycroft.awoken",
    "mycroft.skill.handler.start", "mycroft.skill.handler.complete", "mycroft.skill.handler.error",
    "complete_intent_failure", "speak", "enclosure.mouth.viseme_list", "mycroft.stop", "mycroft.audio.speech.stop",
    "visage.face.expression",
}
FOLLOWS_PREFIX = ("ovos.listener.", "ovos.audio.output.", "ovos.intent.", "ovos.utterance.", "ovos.stt.failed",
                  "ovos.face.", "ovos.stop", "gui.ambient.")
CORE_UP = {"mycroft.gui.connected", "mycroft.mic.listen"}
GUI_UP = {"mycroft.gui.connected", "mycroft.events.triggered"}


def follows(kind: str) -> bool:
    return kind in FOLLOWS or kind.startswith(FOLLOWS_PREFIX)


def page(connection, request):
    """Everything that isn't /core or /gui: the face's files."""
    path = request.path.split("?")[0]
    if path in ("/core", "/gui"):
        return None
    if path == "/":
        # the face, reaching OpenVoiceOS through this server, the way the screen does
        host = request.headers.get("Host") or f"127.0.0.1:{PORT}"
        where = f"ws://{host}/core"
        return Response(302, "Found", Headers([("Location", f"/index.html?legacy={where}&{faceurl.params()}")]), b"")
    target = (SCREEN / path.lstrip("/")).resolve()
    if not str(target).startswith(str(SCREEN)) or not target.is_file():
        return connection.respond(HTTPStatus.NOT_FOUND, "not here\n")
    kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    body = target.read_bytes()
    return Response(200, "OK", Headers([("Content-Type", kind), ("Content-Length", str(len(body))),
                                        ("Cache-Control", "no-cache")]), body)


async def pipe(src, dst, allow, rewrite=None):
    async for text in src:
        try:
            m = json.loads(text)
        except ValueError:
            continue
        if not isinstance(m, dict) or not allow(str(m.get("type") or "")):
            continue
        if rewrite:
            m = rewrite(m)
        await dst.send(json.dumps(m))


async def handle(ws):
    path = ws.request.path.split("?")[0]
    if path == "/core":
        def answer(m):
            # ovos-gui's socket, as the face will reach it: here, at /gui
            if m.get("type") == "mycroft.gui.port":
                m = dict(m, data=dict(m.get("data") or {}, port=PORT))
            return m
        up_allow = lambda k: k in CORE_UP
        down_allow = lambda k: k == "mycroft.gui.port" or follows(k)
        upstream = CORE
    else:
        answer = None
        up_allow = lambda k: k in GUI_UP
        down_allow = lambda k: True
        upstream = GUI.format(port=gui_port())
    async with connect(upstream, max_size=None) as up:
        tasks = [asyncio.create_task(pipe(ws, up, up_allow)),
                 asyncio.create_task(pipe(up, ws, down_allow, answer))]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in tasks:
            t.cancel()


def gui_port() -> int:
    """ovos-gui's own socket (gui.port in mycroft.conf, 18181 by default)."""
    for f in (Path("/home/emkay/.config/mycroft/mycroft.conf"), Path("/etc/mycroft/mycroft.conf")):
        try:
            port = json.loads(f.read_text()).get("gui", {}).get("port")
            if port:
                return int(port)
        except (OSError, ValueError):
            pass
    return 18181


async def main():
    async with serve(handle, "0.0.0.0", PORT, process_request=page, max_size=2 ** 20):
        await asyncio.get_running_loop().create_future()


if __name__ == "__main__":
    asyncio.run(main())
