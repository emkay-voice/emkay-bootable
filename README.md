<p align="center"><img src="https://raw.githubusercontent.com/emkay-voice/emkay/main/web/icon.svg" alt="Emkay" width="120"></p>

<h1 align="center">emkay-bootable</h1>

<p align="center"><b>A bootable Emkay – write it to an SD card or a USB stick, turn the device on, and it says hello.</b></p>

<p align="center">
  <a href="https://github.com/emkay-voice/emkay-bootable/releases"><img src="https://img.shields.io/github/v/release/emkay-voice/emkay-bootable?include_prereleases&label=release" alt="Release"></a>
  <a href="https://github.com/emkay-voice/emkay-bootable/actions/workflows/build.yml"><img src="https://github.com/emkay-voice/emkay-bootable/actions/workflows/build.yml/badge.svg" alt="build"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

> **Early alpha.** Built and started in a container on every change, but
> not yet tried on every device. Tell us how it goes.

[Emkay](https://emkay.ai) is OpenVoiceOS in a browser. **emkay-bootable** is
the same Emkay as an image you boot: the same skills and the same face,
running on a device of its own with a screen, a microphone and a speaker.

Nothing is installed after the first start. Everything is in the image:
OpenVoiceOS, Emkay's skills, the wake word, speech recognition and a voice.
Emkay hears and speaks on the device, and what you say stays there.

### The hardware

One script builds an image for each kind of device. The images are the same
Emkay; each only adds what its hardware needs.

| Image | For |
|---|---|
| `emkay-<version>-pi.img.xz` | a **Raspberry Pi 4 or 5** (2 GB or more; 4 GB is better) with a screen – HDMI or the official touch display – a **USB microphone**, and sound through HDMI, the headphone jack or a USB speaker (a ReSpeaker XVF3800 with its own speaker is being tried, [#14](https://github.com/emkay-voice/emkay-bootable/issues/14)) |
| `emkay-<version>-mark2.img.xz` | a **Mycroft Mark II** (SJ201 rev 10) or a **Mark II devkit** (SJ201 rev 6): its microphones, speaker, screen, buttons and light ring |

More devices can follow the same way.

**How much the device can do alone depends on its memory.** Every image
installs the whole Emkay, but thinking – every skill, the teachers, the games
– takes about 3 GB:

| Memory | The device thinks | You need |
|---|---|---|
| **3 GB or more** (a Pi 4 or 5 with 4 or 8 GB) | **here**, by itself – or with a house or Home Assistant, if you like | nothing more |
| **less than 3 GB** (a **Mark II** with 2 GB, a Pi with 1 or 2 GB) | **with the house** or **with Home Assistant** – the device is the ears, the voice, the face and the buttons | an [Emkay Home](https://github.com/emkay-voice/emkay-home) or a Home Assistant |

So **a Mark II always leans on an Emkay Home or a Home Assistant**: at its
first start its screen asks which ([Where Emkay thinks](#where-emkay-thinks)).
With the house, a small device also lets the house hear and speak for it.
That is why the house is worth having: one Emkay Home – on a Pi with 4–8 GB,
an old PC or a VM – thinks for every small Emkay in the home.

- **Build your own Emkay** – the Pi image is the one for that. On
  [emkay.ai/makers](https://emkay.ai/makers) and in
  [emkay-reference](https://github.com/emkay-voice/emkay-reference) are
  the parts that work together (a Pi 5, a ReSpeaker XVF3800 and the 5″ Touch
  Display 2), cases to print or build – [Emkay Capsule](https://github.com/emkay-voice/emkay-capsule)
  and [Emkay Brick](https://github.com/emkay-voice/emkay-brick), from LEGO®
  bricks – and what a maker who sells one is asked to say.
- **Have a Mycroft Mark II?** It gets a second life as an Emkay – Emkay's
  name comes from Mycroft's **M**ark 1 and Mar**k** II.

Get the images from the [releases](https://github.com/emkay-voice/emkay-bootable/releases),
with `SHA256SUMS.txt` to check them against.

The Emkay manual tells about it too, in
[Emkay on a device of its own](https://emkay.ai/manual/18-on-a-device.html).

## Already have Home Assistant?

You don't need another image. The same image is an **Emkay Assist** for
Home Assistant and an **Emkay** for an Emkay Home; you choose on the device,
and change your mind later without writing the card again.

- **Emkay Assist** – a Voice PE–style satellite for Home Assistant's Assist,
  with Emkay's face, speech bubbles and *Hey Emkay*. Nothing else to install.
  Or the same device as a **display**: its own screensaver, the house's buttons
  and the clock, with Home Assistant answering the rest.
- **Either way, a device in Home Assistant** – its update, where it thinks,
  its face, restart and its sensors, found by itself under ESPHome
  ([In Home Assistant](#in-home-assistant)).
- **Emkay with an [Emkay Home](https://github.com/emkay-voice/emkay-home)** –
  the whole of OpenVoiceOS: every skill, the teachers, the games, timers,
  music and the house's screens. And the house **connects to Home Assistant
  too**: what Assist knows ("turn off the light on the stairs") still goes to
  Home Assistant, every Emkay is a device in Home Assistant, and IKEA, Hue,
  Shelly and openHAB join the same home. Emkay Home runs as a **Home Assistant
  app** (add `https://github.com/emkay-voice/emkay-home` under *Settings →
  Apps → ⋮ → Repositories*), so the step from Assist to OpenVoiceOS is one
  app away.

Start with Assist if that is what you know, and try the house when you want
more – the device is the same.

## Put it on the device

1. Open [Raspberry Pi Imager](https://www.raspberrypi.com/software/), choose
   **Raspberry Pi 4** (or 5), then **Operating system → Use custom** and the
   image you downloaded, and where to write it (**32 GB or more** – room for an update beside the running Emkay, and for your data; 16 GB starts, but can't update):
   - **Raspberry Pi**: an SD card, or a USB stick or SSD.
   - **Mark II**: a **USB stick** – the Mark II starts from the USB port at
     the back.
2. When Imager asks about **OS customisation**, set your **Wi-Fi** and your
   **time zone**. Leave the hostname empty – Emkay names itself (below) – or
   give it a name of your own. Leave the user as **emkay**.
   You don't need SSH: a terminal is on the device's page (below). If you
   want it anyway, turn it on there with your public key.
3. **Raspberry Pi**: plug in the screen, the microphone and the speaker
   first, then the power.
   **Mark II**: put the stick in the USB port at the back and turn it on.

**No Wi-Fi set in Imager?** Then Emkay opens a Wi-Fi of its own, **Emkay
setup NNNN**, and its screen shows a QR code for it. Scan it with your phone's
camera: the phone joins, a page opens by itself, and you pick your Wi-Fi
and type its password there – on the phone, never on Emkay's screen. (No
screen? Join "Emkay setup NNNN" from the phone's Wi-Fi list.)

**Its name.** Each Emkay names itself at its first start: **emkay-NNNN**,
four digits from the device's own serial number – so two Emkays in one
house don't clash, and the same device gets the same name again when
it is written anew. The digits are in the setup Wi-Fi's name too. A name
set in Imager is kept as it is.

From the first second the screen shows Emkay's start screen – its eyes and
its name, as Emkay in a browser does – and the face comes when Emkay is
ready to answer. On a Mark II the light ring fills as it starts and turns
green at the same moment. The first start takes a few
minutes longer, while the system grows into the whole stick or card. A Mark
II devkit starts once more by itself the first time (it gets its own
board's drivers).

Say **"Hey Emkay"** – pronounced as the letters, *hey M K*. Or press the
button on top.

## Your language

One image speaks all of Emkay's languages. It starts in English; choose
another in the control panel (*language*) or in a ready-made setup (below).
What each language's skills understand is learnt while the image is built,
for all 13 of Emkay's languages, so a new language answers at once. The
speech is not: English's speech recognition and voice are in the image, and
another language's are downloaded the first time it is chosen (NVIDIA's
Parakeet for Danish, Emkay's voice for the language) – so that first
switch needs the internet once.

## Emkay's voice

Emkay speaks with OpenVoiceOS' [phoonnx](https://github.com/TigreGotico/phoonnx),
on the device, with the same voices as Emkay in a browser – one list, taken
from the Emkay the image is built from (`phoonnx_voices.py` in
[emkay](https://github.com/emkay-voice/emkay)):

- **Emkay** is Miro, OpenVoiceOS' own voice: the same man in every language he
  speaks (Danish, English, German, Spanish, French, Italian, Dutch,
  Portuguese, Catalan, Basque, Galician and Swedish). Danish Miro is slowed
  down a little; he talks fast.
- **Emkayla** is Dii, the same woman in English, German, Spanish, Italian,
  Dutch, Portuguese and Basque. Where she has no voice yet, Emkay speaks.
- **A free voice** in every language, and Norwegian's voice (talesyntese).

Choose on the device's page, under *Emkay's voice and ears*. The voice
follows the language by itself; a voice you name yourself in
`~/.config/mycroft/mycroft.conf` (`tts` → `ovos-tts-plugin-phoonnx` →
`voice`) is left alone.

**Licences.** Miro and Dii are **CC BY-NC-ND 4.0**, from TigreGotico: free
for private use and for schools and clubs that don't charge; whoever charges
for it or sells it asks TigreGotico first. The free voices are CC0 (Danish,
English, German, Spanish, Dutch, Portuguese, Swedish, Norwegian), except
French (CC BY-SA 4.0), Italian and Basque (CC BY 4.0), Catalan (Apache-2.0)
and Galician (MIT). The page shows the licence of the voice that speaks.
What turns text into sounds for most voices, espyak and scriptconv-copyleft,
is GPL-3.0, and text2spoken's data is CC BY-SA 4.0.

## A ready-made Emkay

For a class, a library or ten Emkays that should be the same: after
Imager has written the stick or card, its boot partition (the one a PC can
open) takes a setup – the same profiles as [emkay.ai/profiles](https://emkay.ai/profiles):

- **`emkay-setup.txt`** with one line: a profile's name, e.g. `school-mads-12`,
  or the https address of a setup file, or
- **`emkay-setup.json`**: the setup itself (as Emkay's *Share my setup* makes it).

At the first start, before Emkay starts, its language, settings and skills
are laid in, the skills it adds installed, the teachers given their learner,
and the settings locked if it says so. The file is then renamed
`emkay-setup.applied.json`, so it is laid in once.

## The device's page and the control panel

On a phone or computer on the same network, open **http://emkay-NNNN.local**
(its name, above). That is the device's page, built as Emkay and Emkay Home
build theirs: *Where Emkay thinks*, *The device* (its face, restart, how it
is), *Update*, *Emkay Assist* (when it is one) and *Emkay Dev*. Changing
something takes one unlock per visit: the device says four digits aloud, you
type them once. On the device's own screen no code is needed.

OpenVoiceOS' control panel – language, voice, skills, the Emkay store and
everything else, in Emkay's colours – is under **Emkay Dev**, and not open to
the network by itself: press **Open the control panel**, and it is open for
an hour, from that browser only.

Know OpenVoiceOS and want its panel as it is? *Emkay Dev* has **The whole
control panel**: OpenVoiceOS' own panel on the network at
**http://emkay-NNNN.local:8500**, the port of OVOS' guide and of Emkay Home.
It is off after a flash. Turning it on takes the code the device says and the
settings' code – the panel's own token, as in Emkay: the first time you
choose it (at least 8 characters), and from then on the panel asks for it,
also behind the device's page. It stays on until you turn it off there, also
after a restart, and never runs without the token. *Emkay Dev*'s terminal is
the one that turns itself off after an hour.

Don't know the digits, or the name isn't found (some Android phones and
Windows PCs don't know `.local` names)? Ask **"Hey Emkay, what's your IP
address?"** and open that address instead – or look it up in your router.

## Where Emkay thinks

Two choices, on the device's page and on the device in Home Assistant
([#10](https://github.com/emkay-voice/emkay-bootable/issues/10), [#22](https://github.com/emkay-voice/emkay-bootable/issues/22)):
**where Emkay thinks** – here, with the house or with Home Assistant – and,
when the house or Home Assistant thinks, **what the device is**:

- **Display** – it hears, answers and shows its face, and the screen lives by
  itself: the screensaver, the house's buttons, the clock, in a small
  ovos-core of its own. Everything else goes to the brain.
- **Speaker** – ears, mouth and face; everything else is the brain's. With Home
  Assistant that is *Emkay Assist*: Home Assistant hears and speaks with its own
  pipeline.

Until you choose, a device is a display with the house and a speaker with Home
Assistant. A Mark II can be either. How it works is in
[docs/hybrid.md](https://github.com/emkay-voice/emkay-bootable/blob/main/docs/hybrid.md).

**The face** is one setting for the device – Emkay, Visage, Mark 1, Buddy, Robot
and more (ovos-gui-web's faces) – in every mode, Emkay Assist too: on *The
device*, and *Face* on the device in Home Assistant.

The three brains:

| | the device | thinks |
|---|---|---|
| **Here** | everything | on the device – only with 3 GB or more (a Raspberry Pi 4 or 5 with 4 GB) |
| **With the house** | ears, voice, face, buttons, ring, and a few skills of its own | an [Emkay Home](https://github.com/emkay-voice/emkay-home): every other skill, the teachers, the games |
| **With Home Assistant** | ears, voice, face, buttons, ring | Home Assistant's Assist – *Emkay Assist*, Emkay's face over your dashboard ([#7](https://github.com/emkay-voice/emkay-bootable/issues/7)) |

A device offers what it can. One with less than 3 GB – a **Mark II** or a
**Pi with 1 or 2 GB** – offers the house and Home Assistant, and its screen asks at the first start – *where should Emkay
think?* – with big buttons and a QR code for your phone. A Pi with the memory
for it thinks here until you choose otherwise.

On a phone or computer, open **http://emkay-NNNN.local** (*Where Emkay
thinks*). A touch on the device's own screen counts as being in the room;
from the phone, every change is confirmed with four digits the device says
aloud, so only someone in the room can make it listen for someone else.

**With the house**

1. **Find the house** – the page looks for Emkay Homes on the network.
2. Give the Emkay a name in the house and press **Ask to join**.
3. Type the four digits the device says aloud.
4. On the house page, *An Emkay wants to join*: press **Let it in**.

The house's *Add an Emkay* link works too (*Have a link from the house
page?*). The device then runs a small ovos-core with only the skills that are
about itself and its room – Hygge, the Home buttons and the clock – and
`emkay-house` carries everything else you ask to the house's hivemind-core and
its answers back.
The wake word stays on the device. A device without the memory to think
itself (a Mark II, a small Pi) also hears and speaks in the house, when the house offers
speech: Emkay Home's speech recognition and voice at `/speech/`, reached
through a small proxy in `emkay-house` that carries the device's key and
checks the house's own certificate, so the sound never leaves the home and
the device keeps some 300 MB free. Its own voice (phoonnx) stays as the
fallback, so it says so if the house is away.

What a skill in the house shows comes to the screen of the Emkay that asked,
and a tap on it goes back to that skill. Music is the house's too: the device
searches it and plays it itself. This is new and still being tried out; how it
works, and what is left, is in
[docs/hybrid.md](https://github.com/emkay-voice/emkay-bootable/blob/main/docs/hybrid.md)
([#15](https://github.com/emkay-voice/emkay-bootable/issues/15)).

**With Home Assistant, as a display**

The device runs a small ovos-core with its own skills, and hears and speaks
itself; what they don't take goes to Home Assistant's Assist – the assistant
chosen there, an LLM too – through the device in Home Assistant
([ovos-assist-pipeline-plugin](https://github.com/emkay-voice/ovos-assist-pipeline-plugin)'s
brain stage). For that, **allow the device to perform Home Assistant actions**
in its ESPHome options in Home Assistant (*emkay-NNNN-emkay*).

**With Home Assistant, as a speaker: Emkay Assist**

No OpenVoiceOS runs then: Home Assistant's
[Linux Voice Assistant](https://github.com/OHF-Voice/linux-voice-assistant)
does, the ESPHome protocol a Voice PE speaks. Home Assistant finds it by
itself (*Settings → Devices*: add the discovered device), and in the ESPHome
entry's options **allow the device to perform Home Assistant actions** – until
then Home Assistant shows a repair and never sends its voice pipeline to the
device. The wake word (*Hey Emkay* to start with, Home Assistant's own to choose from), the pipeline and the volume are set there. A Mark II
that was in Home Assistant before (mark2-assist, a Voice PE image) has the same
MAC address, so Home Assistant gives it its old entity ids back; rename them in
the device's page if you like. The *Emkay Assist* page on
**http://emkay-NNNN.local** (the same device's page as in every mode) logs
the screen in to Home Assistant from your phone (Home Assistant's own login) and picks the dashboard, and what the screen
shows when nobody talks: **Emkay's face** (the default, as with the house – the
▦ corner or a swipe up shows the dashboard, and the face comes back when you
speak or after two minutes without a touch) or **the dashboard** (the face comes
over it when you speak, a timer rings or Home Assistant announces something).
Either way what you said and the answer show as speech bubbles, and a ringing
timer shows its name – a tap on the face stops it. A Mark II's buttons and
ring follow Assist.

**Music from Music Assistant.** Emkay Assist is also a speaker for
[Music Assistant](https://www.music-assistant.io/), with
[sendspin-cli](https://github.com/Sendspin/sendspin-cpp-cli), a small Sendspin
player (a few MB of memory). Music Assistant finds it by itself and puts it on the
player it already has for the device, *Emkay Assist emkay-NNNN*. Home Assistant pairs
it for you: the Emkay device in Home Assistant hands Music Assistant the player's
pairing token, so nothing is typed in. That needs Home Assistant 2026.11 or newer,
Music Assistant 2.11 or newer with Home Assistant added to it, and the Emkay device
added to Home Assistant with its encryption on (the default). The wake word is heard
over the music, the music goes down while Emkay listens and speaks and comes back
after (Linux Voice Assistant's Sendspin bridge), and the volume Music Assistant sets
is the player's own, so Emkay's voice keeps its level. The player keeps its identity
and pairing in `~/.local/state/sendspin-cli` across updates; remove that folder and
Music Assistant sees a new player. In a terminal: `sendspin-cli status --control-socket
/run/user/1000/sendspin/control.sock`.

In a terminal: `emkay-house mode`, `emkay-house find`, `emkay-house pair
LINK`, `emkay-house self | house | ha`, `emkay-house form speaker | display`,
`emkay-house forget`.

## In Home Assistant

Every Emkay is also a device in Home Assistant, in every mode – an ESPHome
device of its own ([ovos-PHAL-plugin-esphome](https://github.com/emkay-voice/ovos-PHAL-plugin-esphome),
port 6054), which Home Assistant finds by itself: *Settings → Devices &
services → Discovered → Add*. No integration to install.

The connection is **encrypted**, as with ESPHome's own devices. The key is made at
the first start and survives updates. Home Assistant asks for it when you add the
device: it is on the device's page under **Device → In Home Assistant**, behind the
code, with a button to copy it. There you can also make a new key, or turn the
encryption off on a network you trust. A device added before it had a key: Home
Assistant asks for the key after the update. Home Assistant only says it wants a
key, so the device says where it is: aloud, on its screen (OK takes the card away),
and, when Home Assistant is Emkay's brain and the device is logged in, as a
notification in Home Assistant. It does this once a day at most, and at once after
a new key. The key itself is only on the unlocked page. This is the Emkay device (port 6054);
Linux Voice Assistant's own device with Emkay Assist (port 6053) is not encrypted.
For a network you share with others, HiveMind's key and allow-list for each client
([hivemind-homeassistant](https://github.com/JarbasHiveMind/hivemind-homeassistant)) go further.

| | |
|---|---|
| **Firmware** | the update: the new version, **Install**, how far it is – also under *Settings → Updates* |
| **Brain**, **The device is**, **Face** | where it thinks, display or speaker, the face |
| **Restart**, **Restart the device**, **Turn off** | |
| **Screen**, **Screen shows** | its backlight; with Emkay Assist, the face or the dashboard |
| sensors | temperature, memory, free space, Wi-Fi, up for |

While an ovos-core runs on it (here, or a display) it also has its voice: what
it heard and said, its state, volume, microphone off, sleep, and *Say* and
*Ask* to type to it. With Emkay Assist, Linux Voice Assistant is a device of its
own beside it, for the voice.

A device is an Emkay, not a house – the house has its own image, [emkay-home-bootable](https://github.com/emkay-voice/emkay-home-bootable).

## Updates

An Emkay stick has two sides, A and B, and your data beside them:

| partition | |
|---|---|
| p1 | side A's boot (and `autoboot.txt`: which side starts) |
| p2 | side B's boot |
| p3 | side A's system |
| p5 | side B's system – made at the first start |
| p6 | your data: `/home/emkay` (settings, skills from the store, languages you downloaded) – made at the first start |

An update is the whole new image – the same one that was built and started
in a container before it was published – written to the side that is not
running. `sudo emkay-update check` tells whether there is one (dev images for
a dev image, releases for a release); `sudo emkay-update apply` downloads
it, checks its sha256, writes it to the other side, takes along what is yours
(the name, the password, Wi-Fi, SSH and its keys, the time zone), and starts
that side once, **on trial**, with the Raspberry Pi's own `tryboot`. If Emkay
comes up there, that side is the one from then on. If it doesn't – or doesn't
start at all, and the watchdog restarts it – the next start is the old side,
untouched. Skills you added – from the store, or from GitHub through Emkay
Dev – are installed again on the new side. `emkay-update status` shows which
side runs, and the last update.

Usually you don't need the terminal for it: the device looks for a new version
every day, and **Update** on the device's page – or **Firmware** in Home
Assistant – has the button.

The Pi's bootloader must be from 2023 or later for this; `emkay-update`
updates it first if it isn't.

## A terminal

The easy way: on the device's page, open **Emkay Dev**, say the code and
press **Open Emkay Terminal**. A terminal opens in your browser – the same
Emkay Terminal as in Emkay and on Emkay Home, as the user emkay, with
nothing to set up and no password, in every mode. Emkay Dev turns itself off
after an hour.

Emkay Dev also takes **a skill of your own**: the address of its git
repository (`https://github.com/you/ovos-skill-hello`) or its name on PyPI –
Emkay Blocks' and Emkay Code's skills too. It is installed into OpenVoiceOS,
listed there to remove, and installed again after an update.

**SSH, for those who want it.** The user is **emkay**, and its password is
**emkay** until the first login, which asks you to choose a new one. SSH is
off until you turn it on – in the control panel, or before the first start
from the computer that wrote the stick: Imager's *Enable SSH* (its public
key becomes emkay's), an empty file named `ssh` on the boot partition, as on
any Raspberry Pi OS, or a file named **`authorized_keys`** there with your
public key(s) – then you log in with the key, no password, also after
writing a new image (`emkay-ssh` turns SSH on and removes the file). Then:
`ssh emkay@emkay-NNNN.local`. A keyboard on the device works too
(Ctrl+Alt+F2).

Inside, it is **OpenVoiceOS the way ovos-installer and raspOVOS set it up** –
what you know from OVOS works here:

| | |
|---|---|
| `systemctl --user restart ovos` | start OVOS again (all of it) |
| `systemctl --user status ovos-core` | one service: `ovos-messagebus`, `ovos-core` (also `ovos-skills`, as on raspOVOS), `ovos-audio`, `ovos-media`, `ovos-listener`, `ovos-phal`, `ovos-gui-websocket` |
| `ologs` · `ovos-status` · `ovos-restart` | raspOVOS' shortcuts |
| `ovos-logs`, `ovos-listen`, `ovos-say-to`, `ovos-config`, `ovos-tui` | OVOS' own tools, on the PATH |

They run as emkay's user services under `ovos.service`; only the admin
PHAL (ssh, reboot, the clock) runs as root, `sudo systemctl status
ovos-phal-admin`. Emkay's own parts are system services: `emkay-screen`
(the face), `emkay-house-page` (the device's page), `emkay-panel` (OpenVoiceOS'
control panel), `emkay-esphome` (the device in Home Assistant), `emkay-wifi`, `emkay-name`,
`emkay-splash` and, on a Mark II, `emkay-board`.

And Emkay's own shell: type **`emkay`** – the same as in Emkay Terminal ([emkay-terminal](https://github.com/emkay-voice/terminal)):
`ologs`, `xray`, the skills, the bus.

And Emkay's face, right there in the terminal: type **`emkay-face`**
([ovos-gui-tui](https://github.com/emkay-voice/ovos-gui-tui)). It listens,
thinks and talks as on the screen, with what it says in a speech bubble and
skills' pages as text. Space to talk, type to say something, `s` for the
settings and the control panel's pages, `q` to quit.

## Without a screen

A Raspberry Pi with no screen connected doesn't start a browser for a screen
nobody sees: it saves the memory, and Emkay's face is on the network instead,
at **http://emkay-NNNN.local:8090** – open it on a phone or a PC. It is the
same face as on a screen, and only a face: it shows what Emkay shows and
says, a tap makes it listen, a skill's buttons work, and nothing else reaches
OpenVoiceOS from it. Settings stay in the control panel. Anyone on your
network can open the face and see what is said to Emkay and what it answers,
as anyone in the room could see its screen. Connect a screen and start again,
and the face is on the screen.

## What's inside

Raspberry Pi OS Lite (64-bit), with:

- **OpenVoiceOS with Emkay's skills** – Emkay's own package list
  ([emkay `requirements/`](https://github.com/emkay-voice/emkay/tree/main/requirements)),
  at the commit in [`pins.env`](pins.env), so the device has what Emkay in a
  browser has. What only a browser needs is left out
  ([`requirements/drop.txt`](requirements/drop.txt)); what a device needs is
  added ([`requirements/device.txt`](requirements/device.txt)): OVOS'
  listener, the microphones, speech recognition (OpenVoiceOS'
  onnx-asr), Emkay's voice (phoonnx), mpv for music, PHAL with the buttons and the
  ring.
- **Every language's intents, learnt** – padatious' cache for Emkay's 13
  languages, made while the image is started in a container
  ([`tools/test-boot.sh`](tools/test-boot.sh)); only English's speech models
  and Emkay's English voice.
- **Emkay's settings** as a distribution's, in
  [`/etc/mycroft/mycroft.conf`](rootfs/etc/mycroft/mycroft.conf): the wake
  word "hey M K", speech on the device, Emkay's intent pipeline (good
  manners, the teachers, common reading, Home Assistant's Assist), the
  control panel in Emkay's colours with the Emkay store. Your own choices go
  in `~/.config/mycroft/mycroft.conf` and win.
- **Mark II only** – the SJ201 board below, its screen (the firmware KMS
  driver and the backlight, as ovos-installer sets a Mark II) and its
  buttons. The Pi image keeps the Pi's own screen driver and sound.
- **The sound card, found by itself** – as raspOVOS does it, with its
  scripts: on a Pi, a sound HAT on the I2C bus is found and set up at the
  start (a ReSpeaker 2-mic or another WM8960 board, Adafruit's amplifier,
  the AIY Voice Bonnet – `ovos-i2csound`), and Emkay speaks through it, or
  else a USB speaker or another card, with the screen's HDMI and the Pi's jack
  last (`soundcard-autoconfigure`).
- **Emkay Assist** – Home Assistant's
  [Linux Voice Assistant](https://github.com/OHF-Voice/linux-voice-assistant), and
  [sendspin-cli](https://github.com/Sendspin/sendspin-cpp-cli) (Apache-2.0, its
  release tarball, checksum in [`pins.env`](pins.env)) as a speaker for Music
  Assistant.
- **Emkay's face** – [ovos-gui-web](https://github.com/emkay-voice/ovos-gui-web),
  built from source, full screen in Chromium under
  [cage](https://github.com/cage-kiosk/cage).
- **The SJ201 board in the kernel** (Mark II) –
  [leds-sj201-dkms](https://github.com/OpenVoiceOS/leds-sj201-dkms): the
  XVF3510 microphones (its firmware loaded by the kernel), the TAS5806
  amplifier, the buttons and mute switch, the light ring, and the rev 6 fan
  (the rev 10 fan uses VocalFusionDriver's `pwm-fan` overlay). DKMS builds
  the modules again for every new kernel, so an update does not take the
  microphones away. The ring shows the start, stage by stage, and then what
  Emkay does: listening, thinking, speaking, muted.

Files:

- [`tools/build.sh`](tools/build.sh) – fetches Raspberry Pi OS and checks
  its checksum, makes room, and runs [`chroot/setup.sh`](chroot/setup.sh)
  inside it on an Arm machine – no emulation.
- [`rootfs/`](rootfs) – what is copied into the image: the services, the
  settings, the screen's kiosk.
- [`tools/test-boot.sh`](tools/test-boot.sh) – starts the finished system in
  a container and checks that the bus, the skills, the control panel and the
  screen's files come up.
- [`pins.env`](pins.env) – every source, at a fixed commit and checksum.

Built and published only by [GitHub Actions](.github/workflows/build.yml).
To build one yourself, on a 64-bit Arm Linux machine:

```sh
sudo TEST=1 tools/build.sh mark2      # -> out/emkay-dev-mark2.img.xz
sudo TEST=1 tools/build.sh pi         # -> out/emkay-dev-pi.img.xz
```

### The XVF3510 firmware

The Mark II image carries one piece that isn't open source: the firmware of
the **XMOS VocalFusion XVF3510**, the voice processor on the SJ201 that does
the microphones' echo cancelling and noise suppression. Without it the Mark
II hears nothing.

- It is XMOS' own: **XVF3510-INT Release v4.2.0** (2021-01-08) from
  [xmos.com/xvf3510](https://www.xmos.com/xvf3510), © XMOS Ltd, all rights
  reserved.
- Mycroft AI shipped it with the Mark II, and OpenVoiceOS keeps it in
  [ovos-buildroot](https://github.com/OpenVoiceOS/ovos-buildroot/tree/c67d7f0b7f2a3eff5faab96d6adf7495e9b48b93/buildroot-external/package/vocalfusion),
  where ovos-installer fetches it for every Mark II. The image carries that
  same file, unchanged and checked against its sha256 ([`pins.env`](pins.env)),
  in `/lib/firmware/sj201/` with a [note](rootfs/usr/lib/firmware/sj201/README.md)
  saying where it comes from.
- It is not covered by this repo's Apache-2.0 licence, and it is only for the
  XVF3510 on an SJ201. If you are XMOS and want it out, open an issue.

The Raspberry Pi image doesn't have it.

### With thanks

The Mark II knowledge comes from OpenVoiceOS'
[ovos-installer](https://github.com/OpenVoiceOS/ovos-installer) (its Mark II
role, by goldyfruit) and its drivers – this image does not use the installer,
but it learned from it what a Mark II needs.

## Questions and ideas

Ask, share an idea or show what you made in [Emkay Help](https://github.com/orgs/emkay-voice/discussions/categories/emkay-help) in Emkay's discussions – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/emkay-bootable/issues).

## License

Apache-2.0. Raspberry Pi OS, OpenVoiceOS and the other parts come under their own licenses; the XVF3510 firmware is XMOS' (see above).
`ovos-i2csound` and `soundcard-autoconfigure` come from [raspOVOS](https://github.com/OpenVoiceOS/raspOVOS) (Apache-2.0), with the Mark 1 and the SJ201 left out.

Made by [emkay-voice](https://github.com/emkay-voice).
