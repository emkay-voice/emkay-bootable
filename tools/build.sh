#!/usr/bin/env bash
# Build one of Emkay's images.
#
#   sudo tools/build.sh mark2|pi|pc [VERSION]   -> out/emkay-VERSION-KIND.img.xz
#
#   mark2  a Mycroft Mark II or Mark II devkit (the SJ201 board in the kernel)
#   pi     a Raspberry Pi 4 or 5 with the Pi's own screen and sound, a USB
#          microphone
#   pc     a PC, a mini PC or an old laptop (amd64, BIOS and UEFI) – Debian 13's
#          own cloud image (nocloud) with GRUB, built on an x86 machine (#6)
#
# Runs on a 64-bit Arm Linux machine (GitHub's ubuntu-24.04-arm runners), as
# root: it takes the newest Raspberry Pi OS Lite (64-bit), checks it against
# its published checksum, makes room in it, and runs chroot/setup.sh inside
# it – the same architecture, so no emulation. What goes in is pinned in
# pins.env.
#
# With TEST=1 the finished system is started in a container before it is
# packed (tools/test-boot.sh): the bus, the skills, the control panel and the
# screen's files must come up.
set -euo pipefail
KIND="${1:?mark2 or pi}"
VERSION="${2:-dev}"
case "$KIND" in mark2|pi|pc) ;; *) echo "mark2, pi or pc" >&2; exit 1 ;; esac
HERE="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$HERE/work"; OUT="$HERE/out"; MNT="$WORK/mnt"
# room for OpenVoiceOS, Emkay's skills and the models (the first boot grows
# the system into the whole card anyway)
GROW="${GROW:-6G}"
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
if [ "$KIND" = pc ]; then
	[ "$(uname -m)" = x86_64 ] || { echo "run on an x86-64 machine" >&2; exit 1; }
	ROOTP=1; BOOTDIR=boot/efi; BOOTP=15
else
	[ "$(uname -m)" = aarch64 ] || { echo "run on a 64-bit Arm machine" >&2; exit 1; }
	ROOTP=2; BOOTDIR=boot/firmware; BOOTP=1
fi
set -a; . "$HERE/pins.env"; set +a
EMKAY_REF="${EMKAY_REF_OVERRIDE:-$EMKAY_REF}"
# an update is a newer build of the same kind (emkay-update compares these)
sha="${GITHUB_SHA:-local}"; EMKAY_BUILD="$(date -u +%Y%m%d%H%M)-${sha:0:7}"
# the stick's layout (emkay-data, emkay-update): an MBR with this id; each
# side's root is ROOT_MIB, so a 32 GB stick holds two sides and your data
DISKID=454d4b59
ROOT_MIB="${ROOT_MIB:-12288}"
BOOT_MIB=512
mkdir -p "$WORK" "$OUT"
cd "$WORK"
step() { echo; echo "##### $*"; }

LOOP=""
cleanup() {
	set +e
	for m in dev/pts dev proc sys run boot/firmware boot/efi ""; do
		mountpoint -q "$MNT/$m" && umount -l "$MNT/$m"
	done
	for m in "$WORK/newroot" "$WORK/boota"; do mountpoint -q "$m" && umount -l "$m"; done
	[ -n "$LOOP" ] && losetup -d "$LOOP"
}
trap cleanup EXIT

if [ "$KIND" = pc ]; then
step "Debian 13 (the nocloud image, amd64)"
base=https://cloud.debian.org/images/cloud/trixie/latest
file=debian-13-nocloud-amd64.qcow2
[ -f "$file" ] || curl -fsSL -o "$file" "$base/$file"
curl -fsSL "$base/SHA512SUMS" | grep " $file\$" | sha512sum -c -
echo "RASPIOS=$base/$file" > raspios.env
img="emkay-$VERSION-$KIND.img"
qemu-img convert -O raw "$file" "$img"
else
step "Raspberry Pi OS Lite (64-bit)"
url=$(curl -fsSI https://downloads.raspberrypi.com/raspios_lite_arm64_latest | tr -d '\r' | sed -n 's/^location: //Ip' | tail -1)
[ -n "$url" ] || { echo "no Raspberry Pi OS address" >&2; exit 1; }
file=$(basename "$url")
[ -f "$file" ] || curl -fsSL -o "$file" "$url"
curl -fsSL "$url.sha256" | sha256sum -c -
echo "RASPIOS=$url" > raspios.env
img="emkay-$VERSION-$KIND.img"
xz -dc -T0 "$file" > "$img"
fi

step "Inputs"
B="$WORK/build"; rm -rf "$B"; mkdir -p "$B"
fetch() { # repo ref dir
	git init -q "$3"
	git -C "$3" fetch -q --depth 1 "$1" "$2"
	git -C "$3" checkout -q FETCH_HEAD
}
fetch "$EMKAY_REPO" "$EMKAY_REF" "$WORK/emkay.src"
python3 "$HERE/tools/requirements.py" "$WORK/emkay.src" "$B"
fetch "$SJ201_REPO" "$SJ201_REF" "$B/sj201"
fetch "$VF_REPO" "$VF_REF" "$WORK/vf.src"
cp "$WORK/vf.src/sj201-rev10-pwm-fan-overlay.dts" "$B/"
curl -fsSL -o "$B/xvf3510.bin" "$XVF_URL"
echo "$XVF_SHA256  $B/xvf3510.bin" | sha256sum -c -
curl -fsSL -o "$B/hey_emkay_v0.1.onnx" "$HEY_EMKAY_URL"
echo "$HEY_EMKAY_SHA256  $B/hey_emkay_v0.1.onnx" | sha256sum -c -
curl -fsSL -o "$B/hey_emkay_v0.1.tflite" "$HEY_EMKAY_TFLITE_URL"
echo "$HEY_EMKAY_TFLITE_SHA256  $B/hey_emkay_v0.1.tflite" | sha256sum -c -
curl -fsSL -o "$B/hey_emkay_v0.1.json" "$HEY_EMKAY_JSON_URL"
echo "$HEY_EMKAY_JSON_SHA256  $B/hey_emkay_v0.1.json" | sha256sum -c -
# Linux Voice Assistant, for Emkay with Home Assistant (Emkay Assist)
fetch "$LVA_REPO" "$LVA_REF" "$B/lva"
rm -rf "$B/lva/.git"
fetch "$GUI_TUI_REPO" "$GUI_TUI_REF" "$B/gui-tui"
rm -rf "$B/gui-tui/.git"
cp -a --no-preserve=ownership "$HERE/pkgs/emkay-house-pipeline" "$B/emkay-house-pipeline"
fetch "$GUI_WEB_REPO" "$GUI_WEB_REF" "$WORK/gui-web.src"
(cd "$WORK/gui-web.src" && npm ci --no-audit --no-fund && npm run build)
cp -a "$WORK/gui-web.src/dist" "$B/screen"
curl -fsSL -o "$WORK/gui-web-lib.tgz" "$GUI_WEB_LIB_URL"
echo "$GUI_WEB_LIB_SHA256  $WORK/gui-web-lib.tgz" | sha256sum -c -
mkdir -p "$B/screen/lib" && tar xzf "$WORK/gui-web-lib.tgz" -C "$B/screen/lib"
cp "$HERE/chroot/setup.sh" "$B/"
{ cat "$HERE/pins.env"; echo "EMKAY_REF=$EMKAY_REF"; cat raspios.env; } > "$B/pins.env"

step "Room in the image ($GROW more)"
truncate -s "+$GROW" "$img"
# a GPT (the PC image) keeps its backup header at the end: move it there first
[ "$KIND" != pc ] || sgdisk -e "$img"
parted -s "$img" resizepart $ROOTP 100%
LOOP=$(losetup -fP --show "$img")
e2fsck -fy "${LOOP}p$ROOTP" || true
resize2fs "${LOOP}p$ROOTP"

step "Into the image"
mkdir -p "$MNT"
mount "${LOOP}p$ROOTP" "$MNT"
mkdir -p "$MNT/$BOOTDIR"
mount "${LOOP}p$BOOTP" "$MNT/$BOOTDIR"
for m in proc sys dev dev/pts run; do mount --bind "/$m" "$MNT/$m"; done
if [ "$KIND" != pc ]; then
	echo "cmdline.txt: $(cat "$MNT/boot/firmware/cmdline.txt")"
	for f in user-data network-config meta-data; do
		echo "----- boot/firmware/$f"; cat "$MNT/boot/firmware/$f" 2>/dev/null || true
	done
fi
# the build machine's name server while in the image; the image's own back after
cp -a "$MNT/etc/resolv.conf" "$WORK/resolv.conf.image" 2>/dev/null || true
rm -f "$MNT/etc/resolv.conf"; cp /etc/resolv.conf "$MNT/etc/resolv.conf"
# no service starts while packages are installed
printf '#!/bin/sh\nexit 101\n' > "$MNT/usr/sbin/policy-rc.d"; chmod 755 "$MNT/usr/sbin/policy-rc.d"
# root owns what rootfs/ brings, not the build machine's user (setup.sh gives
# emkay its own home afterwards)
cp -a --no-preserve=ownership "$HERE/rootfs/." "$MNT/"
rm -rf "$MNT/tmp/emkay-build"; cp -a --no-preserve=ownership "$B" "$MNT/tmp/emkay-build"
chroot "$MNT" env EMKAY_BOOTABLE_VERSION="$VERSION" EMKAY_KIND="$KIND" EMKAY_BUILD="$EMKAY_BUILD" /bin/bash /tmp/emkay-build/setup.sh
rm -rf "$MNT/tmp/emkay-build" "$MNT/usr/sbin/policy-rc.d"
rm -f "$MNT/etc/resolv.conf"
if [ -e "$WORK/resolv.conf.image" ] || [ -L "$WORK/resolv.conf.image" ]; then
	cp -a "$WORK/resolv.conf.image" "$MNT/etc/resolv.conf"
fi
for m in dev/pts dev proc sys run; do umount -l "$MNT/$m"; done

if [ "${TEST:-0}" = 1 ]; then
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
# every file belongs to someone the image knows (not the build machine's user)
strays=$(chroot "$MNT" find / -xdev \( -nouser -o -nogroup \) -not -path "/proc/*" 2>/dev/null | head -5)
[ -z "$strays" ] || { echo "owned by no one in the image:"; echo "$strays"; bad=1; }
[ "$bad" = 0 ] || exit 1

if [ "$KIND" = pc ]; then
	# a PC: Debian's own disk, as it is – GRUB, the EFI partition and the
	# root that grows into the stick or disk at the first start. The A/B
	# sides and "copy me to the disk" come later (#6).
	step "The PC's disk"
	base="emkay-$VERSION-$KIND"
	used_k=$(df --output=used -k "$MNT" | tail -1)
	echo "the system takes $((used_k / 1024)) MB"
	umount "$MNT/boot/efi"; umount "$MNT"
	zerofree "${LOOP}p1" || true
	losetup -d "$LOOP"; LOOP=""
	truncate -s 0 "$WORK/$file"
	step "Pack it"
	xz -T0 -6 -f "$img"
	mv "$img.xz" "$OUT/$base.img.xz"
	cd "$OUT"
	sha256sum "$base.img.xz" > "$base.sha256"
	ls -l "$OUT"
	exit 0
fi

step "Side A of an A/B stick"
# p1 boot-a (also autoboot.txt), p2 boot-b, p3 root-a; the first start makes
# p5 root-b and p6 data in the rest of the stick (emkay-data)
printf 'DISKID=%s\nROOT_MIB=%s\n' "$DISKID" "$ROOT_MIB" > "$MNT/etc/emkay-layout"
cat > "$MNT/etc/fstab" <<EOF
proc                   /proc           proc  defaults          0 0
PARTUUID=$DISKID-01  /boot/firmware  vfat  defaults          0 2
PARTUUID=$DISKID-03  /               ext4  defaults,noatime  0 1
EOF
# root on p3; no "resize": the first start makes the other partitions instead
sed -i -E "s/root=PARTUUID=[0-9a-f]+-[0-9]+/root=PARTUUID=$DISKID-03/; s/ resize( |\$)/\1/" "$MNT/boot/firmware/cmdline.txt"
echo "cmdline.txt: $(cat "$MNT/boot/firmware/cmdline.txt")"
base="emkay-$VERSION-$KIND"
BOOTFILES="$WORK/bootfiles.$KIND"
cp -a "$MNT/boot/firmware" "$BOOTFILES"
tar -C "$BOOTFILES" --owner=0 --group=0 -cJf "$OUT/$base.boot.tar.xz" .
umount "$MNT/boot/firmware"

used_k=$(df --output=used -k "$MNT" | tail -1)
echo "the system takes $((used_k / 1024)) MB of a side's $ROOT_MIB MB"
[ $((used_k / 1024 * 100 / ROOT_MIB)) -lt 85 ] || { echo "the system is too big for a side: raise ROOT_MIB" >&2; exit 1; }
# the root as a filesystem of its own: what an update writes to a side
ROOTIMG="$WORK/$base.root.img"
truncate -s 0 "$ROOTIMG"
truncate -s "$((used_k * 6 / 5 + 524288))K" "$ROOTIMG"
mkfs.ext4 -q -F -L emkay-root -m 1 "$ROOTIMG"
mkdir -p "$WORK/newroot"; mount -o loop "$ROOTIMG" "$WORK/newroot"
tar -C "$MNT" --numeric-owner --xattrs --xattrs-include='*' --acls -cpf - . \
	| tar -C "$WORK/newroot" --numeric-owner --xattrs --xattrs-include='*' --acls -xpf -
umount "$WORK/newroot"
umount "$MNT"; losetup -d "$LOOP"; LOOP=""
# the downloaded and the grown Raspberry Pi OS are not needed any more: room
truncate -s 0 "$WORK/$img" "$WORK/$file"
e2fsck -fy "$ROOTIMG" >/dev/null || true
resize2fs -M "$ROOTIMG" >/dev/null
blocks=$(dumpe2fs -h "$ROOTIMG" 2>/dev/null | awk -F: '/^Block count/ { print $2 + 0 }')
bsize=$(dumpe2fs -h "$ROOTIMG" 2>/dev/null | awk -F: '/^Block size/ { print $2 + 0 }')
truncate -s $((blocks * bsize)) "$ROOTIMG"
df -h "$WORK" | tail -1

step "The stick"
STICK="$WORK/$base.img"
truncate -s 0 "$STICK"
truncate -s "$((4 + 2 * BOOT_MIB + ROOT_MIB))M" "$STICK"
sfdisk -q "$STICK" <<EOF
label: dos
label-id: 0x$DISKID
start=4MiB, size=${BOOT_MIB}MiB, type=c
size=${BOOT_MIB}MiB, type=c
size=${ROOT_MIB}MiB, type=83
EOF
LOOP=$(losetup -fP --show "$STICK")
mkfs.vfat -F 32 -n EMKAYBOOTA "${LOOP}p1" >/dev/null
mkfs.vfat -F 32 -n EMKAYBOOTB "${LOOP}p2" >/dev/null
dd if="$ROOTIMG" of="${LOOP}p3" bs=4M conv=sparse status=none
e2fsck -fy "${LOOP}p3" >/dev/null || true
resize2fs "${LOOP}p3" >/dev/null
mkdir -p "$WORK/boota"; mount "${LOOP}p1" "$WORK/boota"
cp -r "$BOOTFILES/." "$WORK/boota/"
# the Pi's own A/B: side A starts; a trial start ("reboot '0 tryboot'") goes
# to side B (emkay-update swaps these when a side has proved itself)
printf '[all]\ntryboot_a_b=1\nboot_partition=1\n[tryboot]\nboot_partition=2\n' > "$WORK/boota/autoboot.txt"
umount "$WORK/boota"
losetup -d "$LOOP"; LOOP=""
sfdisk -d "$STICK"

step "Pack it"
xz -T0 -6 -f "$ROOTIMG"
xz -T0 -6 -f "$STICK"
mv "$STICK.xz" "$ROOTIMG.xz" "$OUT/"
cd "$OUT"
python3 - "$base" "$VERSION" "$EMKAY_BUILD" "$KIND" "$blocks" "$bsize" <<'PY'
import hashlib, json, sys
base, version, build, kind, blocks, bsize = sys.argv[1:]
def sha(f):
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()
m = {"version": version, "build": build, "kind": kind,
     "root": {"file": f"{base}.root.img.xz", "sha256": sha(f"{base}.root.img.xz"), "bytes": int(blocks) * int(bsize)},
     "boot": {"file": f"{base}.boot.tar.xz", "sha256": sha(f"{base}.boot.tar.xz")}}
json.dump(m, open(f"{base}.update.json", "w"), indent=2)
print(json.dumps(m, indent=2))
PY
sha256sum "$base.img.xz" "$base.root.img.xz" "$base.boot.tar.xz" "$base.update.json" > "$base.sha256"
ls -l "$OUT"
