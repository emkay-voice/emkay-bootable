#!/bin/bash
# Makes Raspberry Pi OS Lite into Emkay. Runs inside the image (chroot), as
# root, from tools/build.sh, with EMKAY_KIND set:
#
#   mark2  a Mycroft Mark II or Mark II devkit: the SJ201 board in the kernel,
#          its screen (firmware KMS and the backlight), buttons and ring
#   pi     a Raspberry Pi 4 or 5 with what a Pi usually has: the Pi's own
#          screen driver (HDMI, the official touch displays), sound through
#          HDMI, the headphone jack or USB, a USB microphone
#
# and the build's inputs in /tmp/emkay-build:
#
#   main.txt nodeps.txt   the device's package lists (tools/requirements.py)
#   sj201/                OpenVoiceOS/leds-sj201-dkms
#   sj201-rev10-pwm-fan-overlay.dts   the rev 10 fan (VocalFusionDriver)
#   xvf3510.bin           the XVF3510 firmware
#   hey_emkay_v0.1.onnx   Emkay's wake word
#   hey_emkay_v0.1.tflite .json   the same for LVA's openWakeWord (Emkay Assist)
#   sendspin-cli/         the Sendspin player for Emkay Assist (its release tarball)
#   screen/               ovos-gui-web, built
#   phoonnx_voices.py     Emkay's voices (emkay py/emkay_mobile), beside voice.py
#   pages/emkay-voice/    Emkay's voice page (emkay py/emkay_voice)
#   pins.env              what all of it was taken from
#
# Nothing here starts a service: the image is not running.
set -euo pipefail
B=/tmp/emkay-build
USER_NAME=emkay
HOME_DIR=/home/$USER_NAME
VENV=$HOME_DIR/.venvs/ovos
CFG=/boot/firmware/config.txt
KIND="${EMKAY_KIND:?mark2 or pi}"
export DEBIAN_FRONTEND=noninteractive
step() { echo; echo "=== $*"; }

step "Packages"
apt-get update -q
# python and what packages are built with; the sound (PipeWire, ALSA, sox
# for OVOS' sounds, mpv for ovos-media); the screen (cage, Chromium, a font
# with emoji); the SJ201 driver (DKMS, the headers of every kernel apt
# installs, the device tree compiler) and i2c-tools to tell the boards apart
apt-get install -y -q --no-install-recommends \
	python3 python3-venv python3-dev build-essential pkg-config swig git curl ca-certificates \
	libffi-dev libssl-dev libasound2-dev portaudio19-dev libportaudio2 \
	alsa-utils sox libsox-fmt-all mpv ffmpeg espeak-ng \
	pipewire pipewire-alsa pipewire-pulse wireplumber \
	cage chromium fonts-noto-color-emoji fonts-dejavu-core \
	i2c-tools avahi-daemon python3-qrcode fbi dnsmasq-base \
	fdisk dosfstools xz-utils rpi-eeprom
# Emkay Assist (Emkay thinking with Home Assistant): Linux Voice Assistant
# plays through mpv (libmpv); the board's buttons and Assist's page speak to
# it and to Home Assistant over WebSockets, and find Home Assistant (mDNS)
apt-get install -y -q --no-install-recommends libmpv2 libmpv-dev \
	python3-websockets python3-evdev python3-zeroconf
# ... and its Sendspin player (sendspin-cli) finds Music Assistant and is found
# by it through Avahi's DNS-SD library; the rest it needs is above (ALSA,
# PortAudio, PipeWire, PulseAudio's client)
apt-get install -y -q --no-install-recommends libavahi-compat-libdnssd1 libpulse0
if [ "$KIND" = mark2 ]; then
	apt-get install -y -q --no-install-recommends dkms device-tree-compiler linux-headers-rpi-v8
fi

step "The user emkay"
# Raspberry Pi OS makes its first user on the first boot (or Raspberry Pi
# Imager does); this image has its own, emkay, so none is asked for
for u in pi rpi-first-boot-wizard; do
	id "$u" >/dev/null 2>&1 && userdel -r "$u" 2>/dev/null || true
done
systemctl disable userconfig.service 2>/dev/null || true
# Raspberry Pi OS's "make your first user" dialog: emkay is that user
systemctl mask userconfig.service
# ...and its ssh banner ("SSH may not work until a valid user has been set
# up"): emkay is that user
rm -f /etc/ssh/sshd_config.d/rename_user.conf
rm -f /etc/systemd/system/getty@tty1.service.d/autologin.conf
if ! id "$USER_NAME" >/dev/null 2>&1; then
	useradd -m -u 1000 -s /bin/bash -c "Emkay" "$USER_NAME"
fi
for g in audio video render input gpio i2c spi netdev plugdev dialout sudo adm systemd-journal; do
	getent group "$g" >/dev/null && usermod -aG "$g" "$USER_NAME"
done
# emkay / emkay to begin with; the first login (on the screen's console or
# over ssh) asks for a new password
echo "$USER_NAME:emkay" | chpasswd
chage -d 0 "$USER_NAME"
# emkay's own services (PipeWire) run from the start, without a login
mkdir -p /var/lib/systemd/linger
touch /var/lib/systemd/linger/$USER_NAME
# ... also while the password is expired: the user manager's PAM account
# check would refuse emkay until the first login has changed it, and Emkay
# would have no sound
# (trixie keeps the file in /usr/lib/pam.d; a copy in /etc takes its place)
[ -f /etc/pam.d/systemd-user ] || cp /usr/lib/pam.d/systemd-user /etc/pam.d/systemd-user
grep -q 'pam_succeed_if.so user = emkay' /etc/pam.d/systemd-user ||
	sed -i '1i # Emkay: emkay'"'"'s user manager (PipeWire) also before the first login changes the password\naccount sufficient pam_succeed_if.so user = emkay quiet' /etc/pam.d/systemd-user
head -3 /etc/pam.d/systemd-user

step "OpenVoiceOS' services, the OVOS way"
# as ovos-installer and raspOVOS run them: emkay's user services under
# ovos.service (systemctl --user restart ovos), started without a login
UNITS=$HOME_DIR/.config/systemd/user
install -d -o $USER_NAME -g $USER_NAME $HOME_DIR/.config $UNITS $UNITS/default.target.wants $UNITS/ovos.service.wants
install -o $USER_NAME -g $USER_NAME -m 644 /usr/share/emkay/user-units/*.service /usr/share/emkay/user-units/*.path $UNITS/
# every ovos-* stands aside when Emkay thinks with Home Assistant, and Linux
# Voice Assistant runs then (emkay-house is assist)
install -d -o $USER_NAME -g $USER_NAME $UNITS/ovos-.service.d
install -o $USER_NAME -g $USER_NAME -m 644 /usr/share/emkay/user-units/ovos-.service.d/*.conf $UNITS/ovos-.service.d/
install -d -o $USER_NAME -g $USER_NAME $UNITS/ovos-messagebus.service.d
install -o $USER_NAME -g $USER_NAME -m 644 /usr/share/emkay/user-units/ovos-messagebus.service.d/*.conf $UNITS/ovos-messagebus.service.d/
ln -sf ../lva.service $UNITS/default.target.wants/lva.service
ln -sf ../ovos.service $UNITS/default.target.wants/ovos.service
# the voice follows the language (voice.py), at the start and when it changes
ln -sf ../emkay-voice.path $UNITS/default.target.wants/emkay-voice.path
# emkay-house runs instead of ovos-core when Emkay thinks with an Emkay Home
for u in ovos-messagebus ovos-phal ovos-audio ovos-media ovos-core ovos-listener ovos-gui-websocket emkay-house emkay-voice; do
	ln -sf ../$u.service $UNITS/ovos.service.wants/$u.service
done
# raspOVOS' name for the skills
ln -sf ovos-core.service $UNITS/ovos-skills.service
chown -h $USER_NAME: $UNITS/default.target.wants/* $UNITS/ovos.service.wants/* $UNITS/ovos-skills.service
# raspOVOS' shortcuts (ologs, ovos-status, ovos-restart); Debian's .bashrc
# reads .bash_aliases
install -o $USER_NAME -g $USER_NAME -m 644 /usr/share/emkay/home/bash_aliases $HOME_DIR/.bash_aliases
# Emkay's welcome (/etc/profile.d/emkay.sh) instead of Debian's
: > /etc/motd
chmod -x /etc/update-motd.d/10-uname 2>/dev/null || true

step "The name and ssh"
# "emkay" only until the first start: then emkay-NNNN, the device's own
# (emkay-name), unless Imager gave it a name
echo emkay > /etc/hostname
sed -i 's/^127\.0\.1\.1.*/127.0.1.1\temkay/' /etc/hosts
grep -q '^127\.0\.1\.1' /etc/hosts || echo -e "127.0.1.1\temkay" >> /etc/hosts
# ssh is off until it is turned on: in the control panel, or by Raspberry
# Pi Imager (OS customisation → Services)
systemctl disable ssh.service ssh.socket || true
find /etc/systemd/system -type l \( -name ssh.service -o -name ssh.socket -o -name sshd.service \) -print -delete
for u in ssh.service ssh.socket; do
	state=$(systemctl is-enabled "$u" 2>&1 || true)
	echo "$u: $state"
	[ "$state" != enabled ] || { echo "ssh is still on" >&2; exit 1; }
done

if [ "$KIND" = mark2 ]; then
step "The SJ201 board, in the kernel (leds-sj201-dkms)"
install -D -m 644 $B/xvf3510.bin /lib/firmware/sj201/app_xvf3510_int_spi_boot_v4_2_0.bin
# (its README, saying where it comes from, came with rootfs/)
VER=$(sed -n 's/^PACKAGE_VERSION="\(.*\)"$/\1/p' $B/sj201/driver/dkms.conf)
rm -rf /usr/src/leds-sj201-$VER
install -d /usr/src/leds-sj201-$VER
install -m 644 $B/sj201/driver/{leds-sj201.c,snd-soc-sj201.c,Kbuild,dkms.conf} /usr/src/leds-sj201-$VER/
dkms add leds-sj201/$VER
# every Raspberry Pi 4 kernel in the image (the running one is the build
# machine's); DKMS builds it again for each kernel apt installs later
built=0
for k in /lib/modules/*; do
	kver=$(basename "$k")
	case "$kver" in *-v8*|*-rpi-v8*) ;; *) continue ;; esac
	[ -d "$k/build" ] || { echo "no headers for $kver"; continue; }
	dkms install leds-sj201/$VER -k "$kver"
	built=$((built + 1))
done
[ "$built" -gt 0 ] || { echo "no Raspberry Pi 4 kernel to build the SJ201 modules for" >&2; exit 1; }
cd $B/sj201/driver
for o in sj201-leds sj201-rev10 sj201-rev6; do
	src=$o-overlay.dts
	dtc -@ -I dts -O dtb -W no-unit_address_vs_reg -W no-reg_format -W no-avoid_default_addr_size \
		-o /boot/firmware/overlays/$o.dtbo "$src"
done
dtc -@ -I dts -O dtb -W no-unit_address_vs_reg -o /boot/firmware/overlays/sj201-rev10-pwm-fan.dtbo \
	$B/sj201-rev10-pwm-fan-overlay.dts
install -m 644 99-sj201-leds.rules /etc/udev/rules.d/99-sj201-leds.rules
install -m 644 $B/sj201/systemd/sj201-stage@.service $B/sj201/systemd/sj201-stage-ready.service /etc/systemd/system/
for target in local-fs sysinit basic network-online multi-user; do
	mkdir -p /etc/systemd/system/$target.target.wants
	ln -sf ../sj201-stage@.service /etc/systemd/system/$target.target.wants/sj201-stage@$target.service
done
systemctl enable sj201-stage-ready.service
cd /

step "config.txt"
# the Pi's own analog audio shares the PWM the ring is driven with; the
# Mark II plays through the SJ201
sed -i 's/^dtparam=audio=on$/dtparam=audio=off/' "$CFG"
# the Mark II's screen and its touch, as ovos-installer sets them on a Pi 4
# with an SJ201: the firmware KMS driver, and the backlight
sed -i 's/^dtoverlay=vc4-kms-v3d.*$/dtoverlay=vc4-fkms-v3d/' "$CFG"
cat >> "$CFG" <<'EOF'

[all]
# Emkay on a Mark II (emkay-voice/emkay-bootable). A Mark II devkit
# (SJ201 rev 6) gets dtoverlay=sj201-rev6 instead of the three sj201 lines
# at its first boot (emkay-board).
dtparam=i2c_arm=on
dtparam=spi=on
dtparam=audio=off
dtoverlay=rpi-backlight
dtoverlay=sj201-leds
dtoverlay=sj201-rev10
# the fan: quieter than VocalFusionDriver's defaults (on from 40 °C); still
# well below where a Pi 4 slows down (80 °C)
dtoverlay=sj201-rev10-pwm-fan,poe_fan_temp0=50000,poe_fan_temp1=60000,poe_fan_temp2=67000,poe_fan_temp3=75000
EOF
grep -q '^dtoverlay=vc4-fkms-v3d' "$CFG" || echo 'dtoverlay=vc4-fkms-v3d' >> "$CFG"

else
step "config.txt"
cat >> "$CFG" <<'EOF2'

[all]
# Emkay on a Raspberry Pi (emkay-voice/emkay-bootable)
dtparam=i2c_arm=on
dtparam=spi=on
EOF2
# no Mark II here: its board check, its buttons and its sound card profile go
rm -rf /lib/firmware/sj201
rm -f /etc/systemd/system/emkay-board.service /usr/local/sbin/emkay-board \
	/etc/systemd/system/emkay-assist-board.service /usr/local/sbin/emkay-assist-board \
	/etc/wireplumber/wireplumber.conf.d/90-sj201-profile.conf
rm -rf /etc/systemd/system/sj201-stage-ready.service.d
python3 - <<'EOF2'
import json
p = "/etc/mycroft/mycroft.conf"
c = json.load(open(p))
c["PHAL"].pop("ovos-PHAL-plugin-hotkeys", None)
c["PHAL"]["ovos-phal-plugin-sj201-leds"] = {"enabled": False}
json.dump(c, open(p, "w"), indent=2, ensure_ascii=False)
EOF2
fi
echo i2c-dev > /etc/modules-load.d/emkay-i2c.conf

step "Emkay's wake word and screen"
install -D -m 644 $B/hey_emkay_v0.1.onnx /usr/share/emkay/wakewords/hey_emkay_v0.1.onnx
# Emkay's voices and voice page, from the Emkay this image is built from (#41)
install -D -m 644 $B/phoonnx_voices.py /usr/local/lib/emkay/phoonnx_voices.py
rm -rf /usr/share/emkay/pages/emkay-voice
cp -a $B/pages/emkay-voice /usr/share/emkay/pages/emkay-voice
rm -rf /usr/share/emkay/screen
cp -a $B/screen /usr/share/emkay/screen
sed "s|__EMKAY_RELEASE__|Emkay for the $( [ "$KIND" = mark2 ] && echo Mark II || echo Raspberry Pi ) · ${EMKAY_BOOTABLE_VERSION:-dev}|" \
	/usr/share/emkay/start/starting.html > /usr/share/emkay/screen/starting.html
# Emkay Assist's screen is ovos-gui-web's own (mount: the face, speech bubbles),
# from its library: inside Home Assistant's page (the extension loads only its own files, so it
# has its own copy) and on Assist's own pages
A=/usr/share/emkay/assist
rm -rf $A/face $A/extension/face
cp -a $B/screen/lib $A/face
cp -a $B/screen/lib $A/extension/face
chmod -R a+rX /usr/share/emkay

step "Linux Voice Assistant, for Emkay with Home Assistant"
# in emkay's home, as LVA's own setup makes it: its sounds and wake words
# beside it, the wake words Home Assistant sends kept there too. It runs only
# when Emkay thinks with Home Assistant (lva.service, emkay-house is assist).
LVA=$HOME_DIR/lva
rm -rf $LVA
cp -a $B/lva $LVA
# Hey Emkay as one of LVA's own wake words (the image's: internal), the one it
# starts with (lva.service --wake-model); Okay Nabu and the rest stay in HA's list
install -m 644 -t $LVA/wakewords/internal/openwakeword $B/hey_emkay_v0.1.tflite $B/hey_emkay_v0.1.json
mkdir -p $HOME_DIR/.config/emkay-assist
chown -R $USER_NAME: $LVA $HOME_DIR/.config
runuser -u $USER_NAME -- bash -euo pipefail <<LVAEOF
cd $LVA
python3 script/setup
# (LVA itself opens the sound server as it is imported: there is none here)
.venv/bin/python -c "import aioesphomeapi, pymicro_wakeword, pyopen_wakeword, mpv, websockets"
.venv/bin/pip freeze > $HOME_DIR/.config/emkay-assist/lva-packages.txt
.venv/bin/python -m compileall -q linux_voice_assistant > /dev/null
LVAEOF
echo "LVA: $(grep -c . $HOME_DIR/.config/emkay-assist/lva-packages.txt) packages"

step "sendspin-cli: Emkay Assist as a speaker for Music Assistant"
# the program and its papers only: its own system and user units are not used,
# emkay's sendspin.service runs it (only with Emkay Assist, beside lva.service)
install -m 755 $B/sendspin-cli/usr/local/bin/sendspin-cli /usr/local/bin/sendspin-cli
install -d /usr/local/share/doc/sendspin-cli
install -m 644 -t /usr/local/share/doc/sendspin-cli $B/sendspin-cli/usr/local/share/doc/sendspin-cli/* $B/sendspin-cli/BUILD-INFO.txt
# every library it needs is there
if ldd /usr/local/bin/sendspin-cli | grep 'not found'; then exit 1; fi
/usr/local/bin/sendspin-cli --version

step "OpenVoiceOS with Emkay's skills"
cp $B/main.txt $B/nodeps.txt /tmp/
cp -a $B/gui-tui /tmp/gui-tui
cp -a $B/emkay-house-pipeline /tmp/emkay-house-pipeline
chown -R $USER_NAME: /tmp/main.txt /tmp/nodeps.txt /tmp/gui-tui /tmp/emkay-house-pipeline
mkdir -p $HOME_DIR/.config/mycroft $HOME_DIR/.venvs $HOME_DIR/Music
chown -R $USER_NAME: $HOME_DIR
runuser -u $USER_NAME -- bash -euo pipefail <<EOF
cd $HOME_DIR
python3 -m venv $VENV
$VENV/bin/pip install -q -U pip wheel
# pip --pre: OVOS' alpha channel, the same way Emkay's own packages are built
# (pip resolves them as Emkay's build does; another resolver can settle on
# different, much older versions)
$VENV/bin/pip install --pre --progress-bar off -r /tmp/main.txt
$VENV/bin/pip install --pre --progress-bar off --no-deps -r /tmp/nodeps.txt
# Emkay's face in a terminal (emkay-face): only websockets, which is there
$VENV/bin/pip install --progress-bar off --no-deps /tmp/gui-tui
# the house as the last stage of a hybrid's pipeline (docs/hybrid.md)
$VENV/bin/pip install --progress-bar off --no-deps /tmp/emkay-house-pipeline
$VENV/bin/python -c "import websockets, ovos_gui_tui.legacy"
$VENV/bin/pip freeze > $HOME_DIR/.venvs/ovos-packages.txt
EOF
echo "$(grep -c . $HOME_DIR/.venvs/ovos-packages.txt) packages installed"
# what the image has: an update installs again only what was added since
# (skills from the store), see emkay-update
mkdir -p /usr/share/emkay && cp $HOME_DIR/.venvs/ovos-packages.txt /usr/share/emkay/freeze.txt

step "The Emkay device in Home Assistant (ESPHome)"
# ovos-PHAL-plugin-esphome (0.1.0a12: the Sendspin pairing token) in a venv of its own: its ESPHome and crypto packages
# stay out of OpenVoiceOS' and Linux Voice Assistant's (emkay-esphome)
runuser -u $USER_NAME -- bash -euo pipefail <<ESPEOF
cd $HOME_DIR
python3 -m venv .venvs/esphome
.venvs/esphome/bin/pip install -q --progress-bar off "ovos-PHAL-plugin-esphome==0.1.0a13"
.venvs/esphome/bin/python -c "import ovos_phal_plugin_esphome, aioesphomeapi, ovos_bus_client"
ESPEOF

step "Models, so Emkay hears and speaks from the first start"
# each is tried; one that cannot be fetched now is fetched by Emkay later
runuser -u $USER_NAME -- env HOME=$HOME_DIR $VENV/bin/python - <<'EOF' || true
import traceback

def tryit(what, fn):
    try:
        fn()
        print(f"  {what}: ok")
    except Exception:  # noqa: BLE001
        print(f"  {what}: not now")
        traceback.print_exc(limit=2)

def oww():
    from openwakeword.utils import download_models
    download_models(["hey_mycroft"])   # the shared front end comes with it

def stt(lang):
    # the plugin loads a language's model when it first hears it; load
    # English's now; another language's when it is chosen
    from ovos_config import Configuration
    from ovos_plugin_manager.stt import OVOSSTTFactory
    from ovos_stt_plugin_onnxasr.defaults import resolve_model
    s = OVOSSTTFactory.create(dict(Configuration()["stt"]))
    model_id = resolve_model(lang, s.lang2model, s.default_model_id,
                             configured_model=s.configured_model_id,
                             registry=s._lang_registry)
    print(f"  {lang}: {model_id}")
    s._load_with_fallback(model_id, lang)

def tts(lang, who="emkay"):
    # phoonnx fetches a voice at its first sentence: Emkay's English voice now
    # (voice.py's choice, from Emkay's list); another language's when it is chosen
    import sys
    sys.path.insert(0, "/usr/local/lib/emkay")
    import voice
    from ovos_plugin_manager.tts import OVOSTTSFactory
    settings = voice.settings(lang, who)
    print(f"  {lang}: {settings['voice']}")
    t = OVOSTTSFactory.create({"module": voice.PHOONNX, "lang": lang, voice.PHOONNX: settings})
    t.get_tts("Hello", "/tmp/emkay-hello.wav")

def m2v():
    # the intent model ovos-m2v-pipeline loads at its first sentence
    # (OpenVoiceOS/ovos-m2v-intents-multilingual, int8, every language)
    from ovos_utils.fakebus import FakeBus
    from ovos_m2v_pipeline import Model2VecIntentPipeline
    Model2VecIntentPipeline(bus=FakeBus())._load_model_now()

tryit("openWakeWord", oww)
tryit("intent model (m2v)", m2v)
tryit("speech recognition, English", lambda: stt("en-US"))
tryit("voice, English (Emkay)", lambda: tts("en-US"))
EOF

step "Services"
if [ "$KIND" = mark2 ]; then systemctl enable emkay-board.service emkay-assist-board.service; fi
# a sound HAT found on the Pi's I2C (started by udev), and which card Emkay
# speaks through (raspOVOS' ovos-i2csound and soundcard-autoconfigure); the
# Mark II knows its own (emkay-board, the SJ201 profile)
if [ "$KIND" = mark2 ]; then
	rm -f /usr/libexec/ovos-i2csound /usr/libexec/soundcard-autoconfigure /usr/lib/udev/rules.d/99-i2c.rules \
		/etc/systemd/system/i2csound.service /etc/systemd/system/autoconfigure_soundcard.service
else
	[ "$KIND" = pi ] || rm -f /usr/libexec/ovos-i2csound /usr/lib/udev/rules.d/99-i2c.rules /etc/systemd/system/i2csound.service
	systemctl enable autoconfigure_soundcard.service
fi
# OVOS itself is emkay's user services (above); these are the system's: the
# admin PHAL, and Emkay's own parts
systemctl enable ovos-phal-admin.service \
	emkay-panel.service emkay-screen-files.service emkay-screen.service \
	emkay-wifi.service emkay-name.service emkay-splash.service emkay-setup.service emkay-ssh.service emkay-memory.service \
	emkay-house-page.service emkay-face-web.service \
	emkay-assist-panel.service emkay-assist-ha.service emkay-assist-ssh.path emkay-mode.path \
	emkay-ask-reboot.path emkay-ask-poweroff.path emkay-ask-services.path emkay-ask-screen.path emkay-esphome.service emkay-ha-key.path emkay-face-chosen.path \
	emkay-panel-full.service emkay-panel-full.path \
	emkay-timezone.service emkay-timezone.path emkay-house-ca.service emkay-house-ca.path \
	emkay-extras.service
# the data partition and the A/B updates (emkay-data, emkay-update)
systemctl enable emkay-data.service emkay-update-confirm.service \
	emkay-update-check.timer emkay-update-check.path emkay-update-apply.path emkay-update-resume.service

step "A quiet start"
# Emkay's start screen (emkay-splash) instead of Linux's text: the kernel's
# messages go to the third console, no logo, no cursor
CMDLINE=/boot/firmware/cmdline.txt
sed -i 's/console=tty1/console=tty3/' "$CMDLINE"
for opt in quiet loglevel=3 logo.nologo vt.global_cursor_default=0 consoleblank=0; do
	grep -qw "$opt" "$CMDLINE" || sed -i "1s/\$/ $opt/" "$CMDLINE"
done
cat "$CMDLINE"
# the screen's console is tty1; logging in is on tty2 (Ctrl+Alt+F2)
systemctl enable getty@tty2.service 2>/dev/null || true

step "What this image is"
{
	echo "EMKAY_BOOTABLE_VERSION=${EMKAY_BOOTABLE_VERSION:-dev}"
	echo "EMKAY_KIND=$KIND"
	echo "EMKAY_BUILD=${EMKAY_BUILD:-local}"
	echo "BUILT=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
	grep -E '^[A-Z_]+=' $B/pins.env
} > /etc/emkay-release

step "Tidy"
apt-get clean
rm -rf /var/lib/apt/lists/* /tmp/main.txt /tmp/nodeps.txt /tmp/emkay-hello.wav
rm -rf $HOME_DIR/.cache/pip /root/.cache
echo "done"
