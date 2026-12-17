#!/usr/bin/env bash
# Build one of Emkay's images.
#
#   sudo tools/build.sh KIND [VERSION]   -> out/emkay-VERSION-KIND.img.xz
#
#   mark2         a Mycroft Mark II or Mark II devkit (the SJ201 board in the
#                 kernel)
#   pi            a Raspberry Pi 4 or 5 with the Pi's own screen and sound, a
#                 USB microphone
#   mark2-assist  Emkay Assist: a Mark II as a Home Assistant voice satellite
#                 (Linux Voice Assistant, no OpenVoiceOS), with Emkay's face
#                 over the HA dashboard
#   pi-assist     the same on a Raspberry Pi
#
# Runs on a 64-bit Arm Linux machine (GitHub's ubuntu-24.04-arm runners), as
# root: it takes the newest Raspberry Pi OS Lite (64-bit), checks it against
# its published checksum, makes room in it, and runs chroot/setup.sh inside
# it – the same architecture, so no emulation. What goes in is pinned in
# pins.env.
#
# With TEST=1 the finished system is started in a container before it is
# packed (tools/test-boot.sh, for Assist tools/test-boot-assist.sh): the bus,
# the skills, the control panel and the screen's files must come up – or, for
# Assist, Linux Voice Assistant and its panel.
set -euo pipefail
KIND="${1:?mark2, pi, mark2-assist or pi-assist}"
VERSION="${2:-dev}"
case "$KIND" in mark2|pi|mark2-assist|pi-assist) ;; *) echo "mark2, pi, mark2-assist or pi-assist" >&2; exit 1 ;; esac
# the hardware (mark2, pi), and whether it is Emkay Assist
BASE="${KIND%-assist}"
ASSIST=no; [ "$BASE" = "$KIND" ] || ASSIST=yes
HERE="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$HERE/work"; OUT="$HERE/out"; MNT="$WORK/mnt"
# room for OpenVoiceOS, Emkay's skills and the models (the first boot grows
# the system into the whole card anyway)
GROW="${GROW:-6G}"
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
[ "$(uname -m)" = aarch64 ] || { echo "run on a 64-bit Arm machine" >&2; exit 1; }
set -a; . "$HERE/pins.env"; set +a
EMKAY_REF="${EMKAY_REF_OVERRIDE:-$EMKAY_REF}"
mkdir -p "$WORK" "$OUT"
cd "$WORK"
step() { echo; echo "##### $*"; }

LOOP=""
cleanup() {
	set +e
	for m in dev/pts dev proc sys run boot/firmware ""; do
		mountpoint -q "$MNT/$m" && umount -l "$MNT/$m"
	done
	[ -n "$LOOP" ] && losetup -d "$LOOP"
}
trap cleanup EXIT

step "Raspberry Pi OS Lite (64-bit)"
url=$(curl -fsSI https://downloads.raspberrypi.com/raspios_lite_arm64_latest | tr -d '\r' | sed -n 's/^location: //Ip' | tail -1)
[ -n "$url" ] || { echo "no Raspberry Pi OS address" >&2; exit 1; }
file=$(basename "$url")
[ -f "$file" ] || curl -fsSL -o "$file" "$url"
curl -fsSL "$url.sha256" | sha256sum -c -
echo "RASPIOS=$url" > raspios.env
img="emkay-$VERSION-$KIND.img"
xz -dc -T0 "$file" > "$img"

step "Inputs"
B="$WORK/build"; rm -rf "$B"; mkdir -p "$B"
fetch() { # repo ref dir
	git init -q "$3"
	git -C "$3" fetch -q --depth 1 "$1" "$2"
	git -C "$3" checkout -q FETCH_HEAD
}
if [ "$ASSIST" = no ]; then
	fetch "$EMKAY_REPO" "$EMKAY_REF" "$WORK/emkay.src"
	python3 "$HERE/tools/requirements.py" "$WORK/emkay.src" "$B"
else
	fetch "$LVA_REPO" "$LVA_REF" "$B/lva"
	rm -rf "$B/lva/.git"
fi
fetch "$SJ201_REPO" "$SJ201_REF" "$B/sj201"
fetch "$VF_REPO" "$VF_REF" "$WORK/vf.src"
cp "$WORK/vf.src/sj201-rev10-pwm-fan-overlay.dts" "$B/"
curl -fsSL -o "$B/xvf3510.bin" "$XVF_URL"
echo "$XVF_SHA256  $B/xvf3510.bin" | sha256sum -c -
curl -fsSL -o "$B/hey_emkay_v0.1.onnx" "$HEY_EMKAY_URL"
echo "$HEY_EMKAY_SHA256  $B/hey_emkay_v0.1.onnx" | sha256sum -c -
curl -fsSL -o "$WORK/gui-web-lib.tgz" "$GUI_WEB_LIB_URL"
echo "$GUI_WEB_LIB_SHA256  $WORK/gui-web-lib.tgz" | sha256sum -c -
if [ "$ASSIST" = no ]; then
	fetch "$GUI_WEB_REPO" "$GUI_WEB_REF" "$WORK/gui-web.src"
	(cd "$WORK/gui-web.src" && npm ci --no-audit --no-fund && npm run build)
	cp -a "$WORK/gui-web.src/dist" "$B/screen"
	mkdir -p "$B/screen/lib" && tar xzf "$WORK/gui-web-lib.tgz" -C "$B/screen/lib"
else
	# Assist draws only the face (faceOnly), from ovos-gui-web's library,
	# inside the Home Assistant page (the extension) and on its own pages
	mkdir -p "$B/face" && tar xzf "$WORK/gui-web-lib.tgz" -C "$B/face"
fi
cp "$HERE/chroot/setup.sh" "$B/"
{ cat "$HERE/pins.env"; echo "EMKAY_REF=$EMKAY_REF"; cat raspios.env; } > "$B/pins.env"

step "Room in the image ($GROW more)"
truncate -s "+$GROW" "$img"
parted -s "$img" resizepart 2 100%
LOOP=$(losetup -fP --show "$img")
e2fsck -fy "${LOOP}p2" || true
resize2fs "${LOOP}p2"

step "Into the image"
mkdir -p "$MNT"
mount "${LOOP}p2" "$MNT"
mount "${LOOP}p1" "$MNT/boot/firmware"
for m in proc sys dev dev/pts run; do mount --bind "/$m" "$MNT/$m"; done
echo "cmdline.txt: $(cat "$MNT/boot/firmware/cmdline.txt")"
for f in user-data network-config meta-data; do
	echo "----- boot/firmware/$f"; cat "$MNT/boot/firmware/$f" 2>/dev/null || true
done
# the build machine's name server while in the image; the image's own back after
cp -a "$MNT/etc/resolv.conf" "$WORK/resolv.conf.image" 2>/dev/null || true
rm -f "$MNT/etc/resolv.conf"; cp /etc/resolv.conf "$MNT/etc/resolv.conf"
# no service starts while packages are installed
printf '#!/bin/sh\nexit 101\n' > "$MNT/usr/sbin/policy-rc.d"; chmod 755 "$MNT/usr/sbin/policy-rc.d"
cp -a "$HERE/rootfs/." "$MNT/"
# Emkay Assist's own parts, over Emkay's (its panel, screen, welcome)
[ "$ASSIST" = no ] || cp -a "$HERE/rootfs-assist/." "$MNT/"
rm -rf "$MNT/tmp/emkay-build"; cp -a "$B" "$MNT/tmp/emkay-build"
chroot "$MNT" env EMKAY_BOOTABLE_VERSION="$VERSION" EMKAY_KIND="$KIND" /bin/bash /tmp/emkay-build/setup.sh
rm -rf "$MNT/tmp/emkay-build" "$MNT/usr/sbin/policy-rc.d"
rm -f "$MNT/etc/resolv.conf"
if [ -e "$WORK/resolv.conf.image" ] || [ -L "$WORK/resolv.conf.image" ]; then
	cp -a "$WORK/resolv.conf.image" "$MNT/etc/resolv.conf"
fi
for m in dev/pts dev proc sys run; do umount -l "$MNT/$m"; done

if [ "${TEST:-0}" = 1 ] && [ "$ASSIST" = yes ]; then
	step "Start it in a container"
	"$HERE/tools/test-boot-assist.sh" "$MNT"
elif [ "${TEST:-0}" = 1 ]; then
	step "Start it in a container"
	# Emkay's languages (as emkay's pages.yml): their intents are learnt in
	# the container and kept in the image
	BAKE_LANGS="${BAKE_LANGS:-en-us da-dk de-de fr-fr it-it es-es gl-es ca-es eu-es pt-pt pt-br nl-nl sv-se}" \
	REPORT_DIR="$HERE/reports/$KIND" ROUTING_LANGS="${ROUTING_LANGS:-en-us da-dk}" "$HERE/tools/test-boot.sh" "$MNT"
fi

step "Nothing of a first start in it"
# each device starts for the first time on its own: its own machine-id, ssh
# host keys and name
bad=0
mid=$(cat "$MNT/etc/machine-id" 2>/dev/null || true)
case "$mid" in ""|uninitialized) echo "machine-id: empty, as it should be" ;; *) echo "machine-id is set: $mid"; bad=1 ;; esac
for f in "$MNT"/etc/ssh/ssh_host_*_key "$MNT/var/lib/emkay/name" "$MNT/var/lib/emkay/board"; do
	[ -e "$f" ] && { echo "left from a start: ${f#$MNT}"; bad=1; }
done
[ "$(cat "$MNT/etc/hostname")" = emkay ] || { echo "hostname is not emkay: $(cat "$MNT/etc/hostname")"; bad=1; }
[ "$bad" = 0 ] || exit 1

step "Pack it"
umount "$MNT/boot/firmware"; umount "$MNT"
# unused space as zeros, so it packs small
zerofree "${LOOP}p2" || true
losetup -d "$LOOP"; LOOP=""
xz -T0 -6 -f "$img"
mv "$img.xz" "$OUT/"
(cd "$OUT" && sha256sum "$img.xz" > "$img.xz.sha256")
ls -l "$OUT/$img.xz"
