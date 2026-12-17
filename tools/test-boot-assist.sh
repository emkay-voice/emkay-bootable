#!/usr/bin/env bash
# Start a built Emkay Assist (mark2-assist, pi-assist) in a container
# (systemd-nspawn) and check, from outside, that it comes up:
#   - Linux Voice Assistant answers: ESPHome (6053) and its peripheral API
#     (6055, with a hello)
#   - Emkay Assist's page answers (80): /status, /screen, and /session only
#     from the device itself
#   - ssh is off, emkay's own services (user@1000) run, the name is set
#   - no OpenVoiceOS in it, and the extension and the face are in place
# The hardware services (screen, board, Wi-Fi, start screen) do not start in
# a container (ConditionVirtualization). There is no microphone either: a
# null source stands in for one, so LVA can open its input.
#
# As tools/test-boot.sh, the system starts on an overlay that is thrown away.
#
#   sudo tools/test-boot-assist.sh ROOT_DIR [SECONDS]
set -uo pipefail
LOWER="${1:?the root directory of the system}"
WAIT="${2:-300}"
NAME=emkay-assist-test
log() { echo "[test] $*"; }

SCRATCH=$(mktemp -d /var/tmp/emkay-test.XXXXXX)
mkdir -p "$SCRATCH/upper" "$SCRATCH/work" "$SCRATCH/root"
mount -t overlay overlay -o "lowerdir=$LOWER,upperdir=$SCRATCH/upper,workdir=$SCRATCH/work" "$SCRATCH/root"
ROOT="$SCRATCH/root"
trap 'umount -l "$ROOT" 2>/dev/null; rm -rf "$SCRATCH"' EXIT

# a microphone for the container: PipeWire's null source (in the overlay only)
mkdir -p "$ROOT/home/emkay/.config/pipewire/pipewire.conf.d"
cat > "$ROOT/home/emkay/.config/pipewire/pipewire.conf.d/90-test-mic.conf" <<'EOF'
context.objects = [
  { factory = adapter args = { factory.name = support.null-audio-sink node.name = "test-mic"
      media.class = Audio/Source/Virtual audio.position = [ MONO ] } }
  { factory = adapter args = { factory.name = support.null-audio-sink node.name = "test-speaker"
      media.class = Audio/Sink audio.position = [ FL FR ] } }
]
EOF
chown -R 1000:1000 "$ROOT/home/emkay/.config/pipewire"

MASK=(boot-firmware.mount rpi-resize.service rpi-resize-swap-file.service
	cloud-init-local.service cloud-init-main.service cloud-init-network.service
	cloud-config.service cloud-final.service cloud-init.service
	systemd-remount-fs.service NetworkManager-wait-online.service)
args=()
for u in "${MASK[@]}"; do args+=("systemd.mask=$u"); done

log "starting"
systemd-nspawn -q -D "$ROOT" --machine="$NAME" --boot --register=yes \
	--resolv-conf=replace-host -- "${args[@]}" > /tmp/emkay-assist-test-console.log 2>&1 &
NSPAWN=$!
in_it() { systemd-run -q -M "$NAME" --wait --pipe -- "$@"; }
as_emkay() { in_it runuser -u emkay -- env XDG_RUNTIME_DIR=/run/user/1000 \
	DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "$@"; }
# listening, on any address (LVA binds its ESPHome port to the network's,
# not to 127.0.0.1); the container shares the host's network
port() { [ -n "$(ss -Hltn "sport = :$1" 2>/dev/null)" ]; }

ok=1
end=$((SECONDS + WAIT))
for p in 80 6053 6055; do
	until port "$p"; do
		if [ $SECONDS -ge $end ] || ! kill -0 $NSPAWN 2>/dev/null; then
			log "port $p did not open"; ok=0; break
		fi
		sleep 3
	done
	port "$p" && log "port $p answers"
done

# LVA's peripheral API says hello (version 2), as the face and the board see it
hello=$(in_it runuser -u emkay -- /home/emkay/lva/.venv/bin/python -c '
import asyncio, json, websockets
async def main():
    async with websockets.connect("ws://127.0.0.1:6055/v2") as ws:
        for _ in range(10):
            m = json.loads(await asyncio.wait_for(ws.recv(), 5))
            print(m.get("event"), json.dumps(m.get("data")))
asyncio.run(main())' 2>&1 | tr -d '\r')
echo "$hello" | sed 's/^/[test]   /'
echo "$hello" | grep -q '^hello ' && log "peripheral API: hello" || { log "peripheral API: no hello"; ok=0; }
echo "$hello" | grep -q '^state ' && log "peripheral API: a state" || { log "peripheral API: no state"; ok=0; }

# the page
s=$(curl -fsS http://127.0.0.1/status)
log "status: $s"
echo "$s" | python3 -c 'import json, sys; d = json.load(sys.stdin); assert d["name"] and "logged_in" in d' || ok=0
curl -fsS http://127.0.0.1/screen | grep -q 'Connect me to Home Assistant' && log "screen page: ok" || { log "screen page missing"; ok=0; }
curl -fsS http://127.0.0.1/face/ovos-gui-web.js | grep -q faceOnly && log "face library: ok" || { log "face library missing"; ok=0; }
curl -fsS "http://127.0.0.1/qr.svg?text=http://emkay.local/" | grep -q '<svg' && log "QR code: ok" || { log "QR code: none"; ok=0; }
# the login only for the device itself: not from the network
ip=$(hostname -I | awk '{print $1}')
code=$(curl -s -o /dev/null -w '%{http_code}' "http://$ip/session")
log "session from the network ($ip): HTTP $code"
[ "$code" = 403 ] || ok=0
# a login begins on Home Assistant's own page, with the device as its client
a=$(curl -fsS -H 'Host: emkay-0000.local' -H 'Content-Type: application/json' \
	-d '{"url": "homeassistant.local"}' http://127.0.0.1/ha)
echo "$a" | grep -q 'homeassistant.local:8123/auth/authorize?response_type=code&client_id=http%3A%2F%2Femkay-0000.local%2F' \
	&& log "login: Home Assistant's own page" || { log "login: wrong address: $a"; ok=0; }

log "what failed:"
in_it systemctl --failed --no-legend --plain || true
for u in ssh.service ssh.socket; do
	state=$(in_it systemctl is-enabled "$u" 2>/dev/null | tr -d '\r')
	log "$u: $state"
	[ "$state" = enabled ] && ok=0
done
state=$(in_it systemctl is-active emkay-name.service 2>/dev/null | tr -d '\r')
log "emkay-name: $state ($(in_it cat /var/lib/emkay/name 2>/dev/null | tr -d '\r'))"
case "$state" in active|inactive) ;; *) ok=0 ;; esac
for u in user@1000.service emkay-panel.service emkay-assist-ssh.path; do
	state=$(in_it systemctl is-active "$u" 2>/dev/null | tr -d '\r')
	log "$u: $state"
	[ "$state" = active ] || ok=0
done
state=$(as_emkay systemctl --user is-active lva.service 2>/dev/null | tr -d '\r')
log "lva (systemctl --user): $state"
[ "$state" = active ] || ok=0
# Emkay Assist has no OpenVoiceOS
for f in /home/emkay/.venvs/ovos /etc/mycroft /home/emkay/.config/systemd/user/ovos.service; do
	in_it test -e "$f" && { log "OpenVoiceOS left in it: $f"; ok=0; }
done
for f in /usr/share/emkay/assist/extension/manifest.json /usr/share/emkay/assist/extension/face/ovos-gui-web.js \
	/etc/chromium/policies/managed/emkay-assist.json; do
	in_it test -s "$f" || { log "missing: $f"; ok=0; }
done
echo "----- lva"
in_it journalctl -b _SYSTEMD_USER_UNIT=lva.service --no-pager -n 40 -o cat || true
echo "----- emkay-panel"
in_it journalctl -b -u emkay-panel --no-pager -n 20 -o cat || true
in_it bash -c 'echo "memory: emkay $(ps -u emkay -o rss= | awk "{ s+=\$1 } END { printf \"%.0f\", s/1024 }") MB, container $(free -m | awk "/^Mem/ { print \$3 }") MB used"' | sed 's/^/[test] /'

machinectl poweroff "$NAME" 2>/dev/null || kill $NSPAWN
for _ in $(seq 60); do kill -0 $NSPAWN 2>/dev/null || break; sleep 1; done
kill -9 $NSPAWN 2>/dev/null || true
if [ "$ok" = 1 ]; then log "Emkay Assist came up"; exit 0; fi
log "Emkay Assist did not come up"; tail -50 /tmp/emkay-assist-test-console.log
exit 1
