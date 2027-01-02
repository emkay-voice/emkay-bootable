# Speaker and Display: what runs on the device when Emkay thinks elsewhere

*Plan, December 2026. Display with the house is built (phases 1 and 2, 22 Dec); the rest is a
plan. Issues: [#15](https://github.com/emkay-voice/emkay-bootable/issues/15), [#22](https://github.com/emkay-voice/emkay-bootable/issues/22).*

Every Emkay device has two choices:

1. **Where Emkay thinks** – **here** (everything on the device), **with the house** (Emkay Home)
   or **with Home Assistant**.
2. **The device is** – when Emkay thinks with the house or Home Assistant:
   - **Speaker** – it hears, answers and shows its face; everything else is the brain's.
   - **Display** – the same, and the screen lives by itself: the screensaver, the house's
     buttons, the clock, what belongs to this device and this room. A small ovos-core on the
     device runs those skills; everything else goes to the brain.

A Mycroft Mark II (2 GB) can be a speaker or a display with the house or Home Assistant, not
think here. A Raspberry Pi with 4 GB or more can do all of it. Until it is chosen, a device is a
**display with the house** and a **speaker with Home Assistant** (Emkay Assist) – as before, so an
update changes nothing by itself. In Home Assistant they are two selects side by side on the Emkay device
(*Where Emkay thinks*, *The device is*), as on the device's page.

(Display was called *the hybrid* until 24 Dec; the word is gone from what people see.)

| | Speaker | Display | Here |
|---|---|---|---|
| **The house** | a HiveMind satellite (`emkay-house`) | a small ovos-core; the rest to the house (`emkay-house-pipeline`) | the whole OpenVoiceOS; borrows the house's parts through peers |
| **Home Assistant** | Linux Voice Assistant – a real Assist satellite: Home Assistant hears, recognises and speaks with its own pipeline | a small ovos-core; Emkay hears and speaks, Home Assistant answers as the last stage ([ovos-assist-pipeline-plugin](https://github.com/emkay-voice/ovos-assist-pipeline-plugin)) | the whole OpenVoiceOS, in Home Assistant through [ovos-PHAL-plugin-esphome](https://github.com/emkay-voice/ovos-PHAL-plugin-esphome) |

**Display is the same device whoever answers** – only the last stage of its pipeline differs.
So the screensaver, the house's buttons and the face work the same with the house and with
Home Assistant. Wanting Home Assistant's own speech pipeline is choosing *Speaker*; wanting the
screen to live is choosing *Display* – no third choice of who listens.

**The face** is one setting for the device – one of ovos-gui-web's face packs – in every mode,
Speaker with Home Assistant too: on the device's page, and *Face* on the Emkay device in Home
Assistant.

**In Home Assistant always:** the Emkay device (ovos-PHAL-plugin-esphome) is there in every mode
– the update, where Emkay thinks, the device is, the face, the screen; and while an ovos-core runs
here (Display, Here) also its voice and Home Assistant's states and actions for OpenVoiceOS.

**Parts others can use, Emkay only the brand:**

- `ovos-PHAL-plugin-esphome` – any OpenVoiceOS in Home Assistant
- `ovos-assist-pipeline-plugin` – Home Assistant as a stage, and as the brain (its last stage)
- ovos-gui-web and its face packs, `ovos-skill-hygge`, `ovos-skill-home-panel`
- `emkay-house-pipeline` – to become a general HiveMind stage, so anyone can have a house as the brain
- emkay-bootable is the glue, and Emkay's look

# Display with the house

The rest of this page is how *Display* works with the house (built 22 Dec, as "the hybrid").
The device keeps a small ovos-core with a few skills of its own – the ones about this device and
this room – and everything you ask goes to the house. It is the device-side twin of what peers
does for Emkay in a browser: each device stays itself, and borrows what it can't do.

## What runs where

| On the device | In the house (Emkay Home) |
|---|---|
| Listener: wake word, VAD, speech to text | ovos-core with every other skill: teachers, games, recipes, knowledge, timers and alarms, music providers, stories |
| Audio transformers: autovolume, overheard manners | The home (ovos-PHAL-plugin-home and its brands), lent to the devices through peers |
| ovos-audio with phoonnx, ovos-media for what plays here | The house's assistant (persona), when it is turned on |
| PHAL: buttons, LED ring, volume, netpolicy, peers | The calendar, the lists, the house's music |
| ovos-gui and Emkay's screen (ovos-gui-web / the device brain, [emkay#384](https://github.com/emkay-voice/emkay/issues/384)) | |
| **ovos-core with the device skills** (below) | |

### Device skills

A skill is a device skill when it **shows something without being asked**, or is **about this
device or this room** – its screen, its room, its sensors. The first list:

- **ovos-skill-hygge** – the screensaver (fish, candles, snow)
- **ovos-skill-home-panel** – the house's buttons, starting with the room the device stands in
- **the clock** – the resting display (GUI-1 §6.9 has the backend draw it; until then the
  date-time skill's clock)
- **ovos-skill-photo-frame** – when it exists

Everything else lives in the house, once, and every Emkay uses it.

## How a sentence travels

```
 device                                                    house
 ──────                                                    ─────
 "Hey Emkay, show the house's buttons"
   → local pipeline: stop · device skills (high) ─┐
                                                   └─ match: home-panel answers here
 "Hey Emkay, teach me fractions"
   → local pipeline: stop · device skills (high) · the house ──HiveMind──► ovos-core: the maths teacher
                                                                           speak + gui.* + destination
   ◄────────────────────────────── answer, screen, sound ─────────────────┘
   phoonnx speaks, ovos-gui-web shows the teacher's picture
```

### Phase 1 – device skills without a voice of their own

The quickest step, built on what is there:

- ovos-core runs on the device with only the device skills and **no intent stages** – it never
  answers a sentence. The bridge (`emkay-house`) sends every sentence up, as now.
- The device skills only do what needs no sentence: hygge comes when it is quiet, home-panel when
  it is chosen as the screensaver or swiped to.
- **To check first:** that ovos-core with an empty pipeline stays silent on a sentence (no
  "I don't understand", no error sound). If it doesn't, the bridge has to keep the sentence from it.

**Built (22 Dec), and why it is a stage after all.** An empty pipeline is not silent: ovos-core
plays its error sound and says `ovos.intent.unmatched` when nothing matches. So the device's pipeline
is one stage, `emkay-house-pipeline` (`pkgs/emkay-house-pipeline`): it matches every sentence as
`emkay.house.ask`, and the bridge sends that sentence up over HiveMind and tells ovos-core the handler
is done – no sound, no "I don't understand". With the house, `emkay-house runs-core` lets ovos-core
start (`~/.config/emkay/hybrid` saying `off` gives the thin satellite), and the bridge writes the
pipeline and a blacklist of every installed skill but the device skills (hygge, home-panel, the
clock) in emkay's `mycroft.conf`, marked `emkay_hybrid`, and takes them away when Emkay thinks
somewhere else. On the Mark II: "hvad er klokken" answered by the house in 0.7 s; ovos-core with the
three device skills uses ~180 MB, and ~620 MB stays free with the house hearing and speaking.

### Phase 2 – the house as the last stage of the device's pipeline

**Built (22 Dec), as our own stage.** The device's pipeline is

```
ovos-stop-pipeline-plugin-high · emkay-house-pipeline-high · ovos-converse-pipeline-plugin ·
ovos-padatious-pipeline-plugin-high · ovos-adapt-pipeline-plugin-high · emkay-house-pipeline-low
```

- `emkay-house-pipeline` is a confidence matcher now. **-high** matches only while the house waits
  for an answer to its own question – it asks the bridge (`emkay.house.waiting`), which knows from
  the house's session (`response_mode`) and from a `speak` with `expect_response` – so an answer
  never lands in a device skill. **-low** takes everything the device skills didn't.
- The device skills answer their own sentences: "vis husets knapper" (home-panel) and "hvad er
  klokken" (the clock) on the device, everything else in the house.
- **Stop goes both ways:** the device's stop stage stops hygge and the device's own sound, and the
  bridge sends the same sentence up (`ovos.intent.matched` with a stop), so the house stops what it
  plays and says for this device.
- The bridge leaves a house skill's intent message (`<skill_id>:<intent>`) in the house, and passes
  on one name of a message the house sends under both – else the device's own date and time
  answered the house's "hvad er klokken" too.
- Why not JarbasHiveMind's plugin (below) after all: the connection is the bridge's already (the
  house's CA, the path, the speech in the house), and the answer to a house question needed the
  bridge's knowledge. The plugin stays the upstream idea.

The plan as it was:

The real hybrid. The device's pipeline is:

```
stop-high · device skills (padatious-high / adapt-high) · the house
```

- The house is a **pipeline stage**: JarbasHiveMind's
  [ovos-hivemind-pipeline-plugin](https://github.com/JarbasHiveMind/ovos-hivemind-pipeline-plugin)
  does exactly this ("forwards unmatched utterances to a smarter HiveMind hub"), as a catch-all at
  the end. Two ways to run it, and Jarbas (its author) is clear that there is no third:
  **restricted** (default) takes only speech from hivemind-core; **slave mode** shares the bus,
  and whatever hivemind-core sends is delivered, no questions asked. A hybrid wants the screens
  too, so it runs in **slave mode** – no whitelist of our own.
  Upstream: [JarbasHiveMind/ovos-hivemind-pipeline-plugin#35](https://github.com/JarbasHiveMind/ovos-hivemind-pipeline-plugin/pull/35)
  was cut down after his review to one thing: restricted mode also re-emits
  `ovos.utterance.speak`, the name the house speaks with.
- **Still open: answers.** When the house asks a question ("is it 3?"), the answer must go to the
  house, not to a device skill. The plugin has no notion of that – it answers or it doesn't, and
  it shouldn't pretend to have confidence levels. To be solved on the device's side, or raised
  with Jarbas as its own question; try first whether slave mode's shared session already does it.
- Still ours: the house's own CA and
  path (`wss://<house>/hivemind`) – that is the HiveMind client's identity, not the plugin's – so
  `emkay-house` keeps the connection until the client can be given them, or a thin subclass in
  `emkay-house` holds them while the plugin change waits.
- Then "show the house's buttons" is answered on the device, "teach me fractions" in the house,
  and "stop" stops both: the device's stop stage stops hygge, and the sentence still goes up so
  the house stops its skill.

## The screen: what the house shows reaches the device

GUI-1 already covers a screen on another machine (§5.2 "standalone remote display"): GUI Messages
are routed by `session_id`, templates are a closed `SYSTEM_*` set the screen draws itself, and
images travel as `data:` URIs (§3.5). Emkay's skills already fit – the teachers show
`SYSTEM_ImageFrame` with an SVG as a `data:` URI.

**The house already sends them.** HiveMind's agent plugin delivers to a satellite only what names
it in `destination` (HIVEMIND-AGENT-1 §3.2–3.3). ovos-bus-client's `GUIInterface` sends GUI
Messages as a `forward()` of the message being handled, with `context.skill_id`, since 2.11.30a1
(OpenVoiceOS/ovos-bus-client#397) – GUI-1 §4.1 and §5.1. The house runs 2.12.1a1, and a sentence
sent on its bus as if from a satellite (21 Dec) got `gui.clear.namespace`, `gui.value.set` and
`gui.page.show` back with the satellite as `destination` and its own session, like the speech.

- **Not covered by GUIInterface** – messages a skill sends itself: ovos-teacher-core's face
  expressions and `expect_answer`, and a repeating screen whose ticks come from the scheduler. They
  now answer the conversation too
  ([ovos-teacher-core#82](https://github.com/emkay-voice/ovos-teacher-core/pull/82)).
- **The house's skills must be there:** the teachers aren't installed in the house yet (they become
  defaults when mature, emkay#256), so a satellite can only show a teacher once the house has it.
- **Speech under its spec name:** the house sends `ovos.utterance.speak`, not `speak`; the device
  must hear both (the bridge's bus-names work).
- On the device the bridge already puts what comes down on the device's bus (as `"default"`), so
  the device's own ovos-gui and screen show it – the house's skills' namespaces and the device
  skills' share one stack there.
- Screens nobody asked for stay in the house – that is what the device skills are for. A timer
  that goes off is the exception to check: it reaches the device if the alerts skill keeps the
  conversation it was set in.

## Taps: what you touch reaches the house

**Built (22 Dec).** The bridge remembers the house skills that showed something on the screen (a
`gui.*` message from the house names its skill), and when ovos-gui here says a tap on one of them
(`<skill_id>.<event>`) it goes up as `gui.interaction` {namespace, event, data} with the device's
session. The house allows it and hands it to the skill as the legacy event, as a forward of the tap
(emkay-home `taps.py`, [emkay-voice/emkay-home#121](https://github.com/emkay-voice/emkay-home/pull/121)).
A device skill's tap stays here: the house never showed it.

The plan as it was:

A tap on a house skill's button must go up. Today the bridge's `UP` and the house's `ALLOWED`
(emkay-home `emkay_home/hive.py`) let only the listener's messages through.

- GUI-1 §7 has one Message for it: **`gui.interaction`**, with the session. One type to allow, not
  one per skill.
- The bridge sends a tap up when its namespace is a house skill, and leaves it on the device when it
  is a device skill ([#16](https://github.com/emkay-voice/emkay-bootable/issues/16)).
- The house allows `gui.interaction` and hands it to the skill as the legacy `<skill_id>.<event>`
  until ovos-gui and the skills speak GUI-1 ([emkay-voice/emkay-home#106](https://github.com/emkay-voice/emkay-home/issues/106)).
- Emkay can't read taps on every screen yet, so no skill may *need* them – this is for the ones
  that offer them.

## Home buttons

ovos-skill-home-panel is a device skill: it is a screensaver, and its first page is the room the
device stands in. On the device it gets the home from the house through peers (`ovos.home.*`), so
it works the same as on its own. Its pages are files (`gui/web/home_N.json`, `ovos-page/1`), which
is fine on the device. For screens on other machines it should also be able to send the page in
the data as `SYSTEM_page` ([emkay-voice/ovos-skill-home-panel#5](https://github.com/emkay-voice/ovos-skill-home-panel/issues/5)).

## Sound, music, stop, timers – to check

- [ ] `speak` from the house – works today (Mark II, 19 Dec).
- [x] Music (22 Dec): not the house's OCP – the device's own, as an Emkay that thinks for itself.
      `ovos-ocp-pipeline-plugin-high` is a stage of the device's pipeline before the house; its
      ovos-media-provider-peer searches the house's music (the music folder, radio, YouTube …) and
      the device's ovos-media plays it. For that the device also joins the house with peers
      (`/api/peers-code` for its HiveMind key, `borrow_from_house`), over WebRTC (aiortc), and
      trusts the house's certificates system-wide for mpv and peers (`emkay-house-ca`). The house's
      OCP asked the device for its player and timed out (emkay-voice/emkay-home#89) – gone this way.
- [ ] "Stop": the house's stop must reach the device's audio and media, and the device's stop stage
      must stop the device skills (phase 2).
- [ ] Timers and alarms: one set in the kitchen rings in the kitchen (if the alerts skill keeps the
      conversation); a household alarm rings everywhere.
- [ ] Two devices asking at once get their own answers and screens.
- [ ] The house away: the device skills keep going, and "I can't reach the house right now".

## Memory

A small ovos-core with three or four skills costs memory the thin satellite doesn't use. It is
measured with the rest in [#13](https://github.com/emkay-voice/emkay-bootable/issues/13) – one more reason the reference recommends 2 GB
(emkay-voice/emkay-reference).

## Where Emkay thinks

*With the house* would be the hybrid when the device has the memory for it, and the thin satellite
below that. **Decision:** whether the menu shows that difference at all, or simply does the best the
device can.

## Steps

1. Try it on the Mark II with the house: the date-time skill's screen first (it is in the house),
   then a teacher once the house has one, with ovos-teacher-core#82.
2. The pipeline plugin in slave mode; `ovos.utterance.speak` in restricted mode upstream ([ovos-hivemind-pipeline-plugin#35](https://github.com/JarbasHiveMind/ovos-hivemind-pipeline-plugin/pull/35)).
3. Phase 1: ovos-core with the device skills on the device, no intent stages ([#15](https://github.com/emkay-voice/emkay-bootable/issues/15)).
4. Taps up: `gui.interaction` in the bridge ([#16](https://github.com/emkay-voice/emkay-bootable/issues/16)) and the house ([emkay-home#106](https://github.com/emkay-voice/emkay-home/issues/106)).
5. Home buttons as a device skill with the home through peers; `SYSTEM_page` ([home-panel#5](https://github.com/emkay-voice/ovos-skill-home-panel/issues/5)).
6. Phase 2: the house as a pipeline stage ([#15](https://github.com/emkay-voice/emkay-bootable/issues/15)).
7. The checks above, on the Mark II and on the reference ([emkay-reference#3](https://github.com/emkay-voice/emkay-reference/issues/3)).
