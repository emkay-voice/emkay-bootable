"""When Emkay's face sleeps (closed eyes, Zzz), dim the screen with it.

The face (ovos-gui-web) falls asleep on its own night schedule – between
sleep_from and sleep_to, 22:00 to 06:00 by default – and ten minutes without
a touch, or on the bus's sleep message. Both happen inside the browser page
and are not visible from outside, so this watches what the page watches:

  ha mode (Assist)   Linux Voice Assistant's peripheral API
                     (ws://127.0.0.1:6055/v2): it pushes the state as it
                     changes, and a full snapshot on connect. Anything but
                     idle counts as activity.
  self, house        the core bus (ws://127.0.0.1:8181/core), the messages
                     the face itself follows (face_web.py): the sleep message
                     puts it to sleep, the wake word and speech wake it.

When the face would be asleep the backlight goes to DIM_PERCENT (the Mark
II's is rpi_backlight, as setup.sh sets); on wake it goes back to full. No
backlight (a Pi with an HDMI monitor) means nothing to dim, and this only
watches. EMKAY_DIM_PERCENT, EMKAY_DIM_IDLE_S and EMKAY_DIM_WINDOW override
the defaults (for testing, or a different taste).
"""
import asyncio
import json
import os
import time
from datetime import datetime
from pathlib import Path

import websockets

LVA = "ws://127.0.0.1:6055/v2"
CORE = "ws://127.0.0.1:8181/core"
BL = Path("/sys/class/backlight/rpi_backlight")

DIM_PERCENT = int(os.environ.get("EMKAY_DIM_PERCENT", 10))
IDLE_S = float(os.environ.get("EMKAY_DIM_IDLE_S", 600))   # the face's own ten minutes
WINDOW = os.environ.get("EMKAY_DIM_WINDOW", "22:00-06:00").split("-")

SLEEP_MSGS = {"recognizer_loop:sleep", "ovos.listener.sleep"}
AWAKE_MSGS = {"recognizer_loop:wakeword", "mycroft.awoken", "ovos.listener.awoken",
              "recognizer_loop:record_begin", "ovos.listener.record.begin",
              "recognizer_loop:utterance", "ovos.utterance.recognized",
              "recognizer_loop:audio_output_start", "ovos.audio.output.started",
              "mycroft.mic.listen"}


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


FROM, TO = _minutes(WINDOW[0]), _minutes(WINDOW[1])


def in_window() -> bool:
    """The face's sleep_from–sleep_to, wrapping midnight (22:00–06:00)."""
    now = datetime.now()
    i = now.hour * 60 + now.minute
    return FROM <= i < TO if FROM <= TO else i >= FROM or i < TO


class Backlight:
    def __init__(self):
        self.path = BL / "brightness"
        self.ok = self.path.exists()
        self.full = self.dim = 0
        if self.ok:
            try:
                self.full = int((BL / "max_brightness").read_text())
            except OSError:
                self.full = 255
            self.dim = max(1, self.full * DIM_PERCENT // 100)
            print(f"backlight: {self.dim}/{self.full} asleep, {self.full} awake", flush=True)
        else:
            print("no backlight here (no Mark II screen): nothing to dim", flush=True)

    def set(self, dark: bool):
        if not self.ok:
            return
        value = self.dim if dark else self.full
        try:
            self.path.write_text(str(value))
            print(f"screen {'dimmed' if dark else 'back to full'}: {value}", flush=True)
        except OSError as e:
            print(f"backlight: {e}", flush=True)


class State:
    def __init__(self):
        self.light = Backlight()
        self.dark = False            # what we have the screen doing
        self.sleeping = False        # an explicit sleep message (the bus)
        self.last_activity = time.time()

    def touch(self):
        self.last_activity = time.time()


async def lva(state: State):
    """Assist mode: LVA's state, pushed as it changes."""
    wait = 1
    while True:
        try:
            async with websockets.connect(LVA, open_timeout=5) as ws:
                wait = 1
                async for raw in ws:
                    try:
                        m = json.loads(raw)
                    except ValueError:
                        continue
                    if m.get("event") == "state":
                        s = (m.get("data") or {}).get("state", "idle")
                        if s != "idle":
                            state.sleeping = False
                            state.touch()
        except (OSError, websockets.WebSocketException) as e:
            print(f"LVA: {e}; again in {wait} s", flush=True)
        await asyncio.sleep(wait)
        wait = min(wait * 2, 30)


async def core(state: State):
    """The house: the bus messages the face itself follows."""
    wait, spoken = 1, False
    while True:
        try:
            async with websockets.connect(CORE, open_timeout=5) as ws:
                wait, spoken = 1, False
                async for raw in ws:
                    try:
                        m = json.loads(raw)
                    except ValueError:
                        continue
                    k = str(m.get("type") or "")
                    if k in SLEEP_MSGS:
                        state.sleeping = True
                    elif k in AWAKE_MSGS:
                        state.sleeping = False
                        state.touch()
        except (OSError, websockets.WebSocketException):
            # no core bus (Assist mode has none): quiet, try again slowly
            if not spoken:
                print("no core bus; the house's sleep messages are not available", flush=True)
                spoken = True
        await asyncio.sleep(wait)
        wait = min(wait * 2, 300)


async def decide(state: State):
    while True:
        idle = time.time() - state.last_activity
        dark = in_window() and (state.sleeping or idle >= IDLE_S)
        if dark != state.dark:
            state.dark = dark
            state.light.set(dark)
        await asyncio.sleep(1)


async def main():
    state = State()
    await asyncio.gather(lva(state), core(state), decide(state))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass