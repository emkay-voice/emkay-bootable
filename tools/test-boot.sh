#!/usr/bin/env bash
# Start the built system in a container (systemd-nspawn) and check, from
# outside, that Emkay comes up:
#   - the message bus answers (8181)
#   - ovos-core says its skills are loaded (mycroft.skills.is_ready)
#   - the control panel answers (80)
#   - the screen's files are served (8099)
#   - the device's page answers (port 80), and Emkay thinks here
#   - with Home Assistant (emkay-house ha): Linux Voice Assistant (6053, 6055)
#     and Emkay Assist's page come up and OpenVoiceOS stands aside – and back
#   - the device in Home Assistant (6054) is encrypted, and tells where its key
#     is when it is turned away without it
# The hardware services (listener, screen, board, start screen) do not start
# in a container: there is no microphone and no screen
# (ConditionVirtualization). OVOS runs as emkay's user services, so the
# checks ask emkay's service manager (systemctl --user, as emkay).
#
#
# The system starts on an overlay: what its first start writes (machine-id,
# ssh host keys, its name, logs) goes to a scratch layer that is thrown away,
# so the image still starts for the first time on each device.
#
#   sudo tools/test-boot.sh ROOT_DIR [SECONDS]
set -uo pipefail
LOWER="${1:?the root directory of the system}"
WAIT="${2:-900}"
NAME=emkay-test
log() { echo "[test] $*"; }

SCRATCH=$(mktemp -d /var/tmp/emkay-test.XXXXXX)
mkdir -p "$SCRATCH/upper" "$SCRATCH/work" "$SCRATCH/root"
mount -t overlay overlay -o "lowerdir=$LOWER,upperdir=$SCRATCH/upper,workdir=$SCRATCH/work" "$SCRATCH/root"
ROOT="$SCRATCH/root"
done_overlay() {
	umount -l "$ROOT" 2>/dev/null
	rm -rf "$SCRATCH"
}
trap done_overlay EXIT

# a microphone and a speaker for the container, for Linux Voice Assistant
# (Emkay with Home Assistant): PipeWire's null nodes, in the overlay only
mkdir -p "$ROOT/home/emkay/.config/pipewire/pipewire.conf.d"
cat > "$ROOT/home/emkay/.config/pipewire/pipewire.conf.d/90-test-mic.conf" <<'MIC'
context.objects = [
  { factory = adapter args = { factory.name = support.null-audio-sink node.name = "test-mic"
      media.class = Audio/Source/Virtual audio.position = [ MONO ] } }
  { factory = adapter args = { factory.name = support.null-audio-sink node.name = "test-speaker"
      media.class = Audio/Sink audio.position = [ FL FR ] } }
]
MIC
chown -R 1000:1000 "$ROOT/home/emkay/.config/pipewire"

# what a container has no use for, or cannot do: the boot partition (no
# disk), growing the file system, cloud-init's first boot
MASK=(boot-firmware.mount rpi-resize.service rpi-resize-swap-file.service
	cloud-init-local.service cloud-init-main.service cloud-init-network.service
	cloud-config.service cloud-final.service cloud-init.service
	systemd-remount-fs.service NetworkManager-wait-online.service)
args=()
for u in "${MASK[@]}"; do args+=("systemd.mask=$u"); done

log "starting"
systemd-nspawn -q -D "$ROOT" --machine="$NAME" --boot --register=yes \
	--resolv-conf=replace-host -- "${args[@]}" > /tmp/emkay-test-console.log 2>&1 &
NSPAWN=$!

in_it() { systemd-run -q -M "$NAME" --wait --pipe -- "$@"; }
# emkay's own service manager (OVOS' user services), asked as emkay
as_emkay() { in_it runuser -u emkay -- env XDG_RUNTIME_DIR=/run/user/1000 \
	DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "$@"; }
port() { (echo > "/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

ok=1
end=$((SECONDS + WAIT))
for p in 8181 8099 80; do
	until port "$p"; do
		if [ $SECONDS -ge $end ] || ! kill -0 $NSPAWN 2>/dev/null; then
			log "port $p did not open"; ok=0; break
		fi
		sleep 5
	done
	[ "$ok" = 1 ] && log "port $p answers"
done

if [ "$ok" = 1 ]; then
	left=$((end - SECONDS)); [ $left -lt 60 ] && left=60
	if in_it /usr/local/bin/emkay-wait-ready "$left" | grep -q "Emkay is ready"; then
		log "skills loaded"
	else
		log "skills did not say they were ready"; ok=0
	fi
	code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/)
	log "control panel: HTTP $code"
	case "$code" in 2*|3*|401) ;; *) ok=0 ;; esac
	curl -fsS http://127.0.0.1:8099/ | grep -qi '<html' && log "screen files: ok" || { log "screen files missing"; ok=0; }
	# no screen in a container: the face is on the network (emkay-face-web), and in a terminal (emkay-face)
	for _ in $(seq 30); do port 8090 && break; sleep 2; done
	code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8090/)
	if [ "$code" = 302 ] && curl -fsS http://127.0.0.1:8090/index.html | grep -qi '<html'; then
		log "the face on the network (8090): ok"
	else
		log "the face on the network (8090): HTTP $code"; ok=0
		in_it systemctl status emkay-face-web.service --no-pager -l 2>&1 | head -20 || true
		in_it journalctl -b -u emkay-face-web.service --no-pager -n 30 -o cat || true
	fi
	in_it /home/emkay/.venvs/ovos/bin/ovos-gui-tui --version | grep -q ovos-gui-tui && log "emkay-face (ovos-gui-tui): ok" || { log "ovos-gui-tui missing"; ok=0; }
	# where Emkay thinks (emkay-house, #10): here, with ovos-core, until it is paired
	for _ in $(seq 12); do where=$(curl -fsS http://127.0.0.1/think/api/status 2>/dev/null) && break; sleep 5; done
	case "$where" in
		*'"mode": "self"'*) log "where Emkay thinks: here (the device's page)" ;;
		*) log "the page for where Emkay thinks did not answer as it should: ${where:-nothing}"; ok=0 ;;
	esac
	# the same as a described page, for ovos-gui-web's settings shell (#18)
	page=$(curl -fsS "http://127.0.0.1/panel/api/cp/emkay-where/page?lang=da" 2>/dev/null || true)
	asked=$(curl -fsS -X POST -H 'Content-Type: application/json' -d '{"ref":"b0"}' http://127.0.0.1/panel/api/cp/emkay-where/query 2>/dev/null || true)
	shell=$(curl -fsS -o /dev/null -w '%{http_code}' http://127.0.0.1/gui-web/ovos-gui-web.js 2>/dev/null || true)
	case "$page|$asked|$shell" in
		*'"id": "emkay-where"'*'"mode": "self"'*'|200') log "where Emkay thinks as a described page: ok" ;;
		*) log "the described page did not answer: page ${page:0:80} / query ${asked:0:80} / shell $shell"; ok=0 ;;
	esac
	# the control panel behind the page, on the device only (127.0.0.1:8088)
	front=$(curl -fsS -o /dev/null -w '%{http_code}' http://127.0.0.1/shell.js 2>/dev/null || true)
	cp=$(curl -fsS -o /dev/null -w '%{http_code}' http://127.0.0.1:8088/ 2>/dev/null || true)
	open=$(in_it ss -ltnH 'sport = :8088 or sport = :8500' 2>/dev/null | awk '{print $4}' | grep -v '^127.0.0.1:' || true)
	case "$front|$cp|$open" in
		200\|200\|) log "the page on port 80, the control panel on the device only: ok" ;;
		*) log "port 80 / the control panel: page $front, panel $cp, open to the network: ${open:-no}"; ok=0 ;;
	esac
fi

# the Emkay device in Home Assistant (6054): encrypted with the key the device's page shows – which
# only an unlocked page does (here: 127.0.0.1) – and not without it (#25)
if [ "$ok" = 1 ]; then
	for _ in $(seq 40); do port 6054 && break; sleep 3; done
	if in_it runuser -u emkay -- /home/emkay/.venvs/esphome/bin/python - <<'KEY'
import asyncio, json, urllib.request
from aioesphomeapi import APIClient
from aioesphomeapi.core import RequiresEncryptionAPIError
PANEL = "http://127.0.0.1/panel/api/cp/emkay-device/"
page = json.load(urllib.request.urlopen(PANEL + "page?lang=en"))["page"]
ref = next(b["ref"] for b in page["blocks"] if b.get("query") == "ovos.emkay_device.device.ha")
ask = urllib.request.Request(PANEL + "query", json.dumps({"ref": ref}).encode(), {"Content-Type": "application/json"})
key = json.load(urllib.request.urlopen(ask))["key"]


async def info(psk):
    c = APIClient("127.0.0.1", 6054, None, noise_psk=psk)
    await c.connect(login=True)
    try:
        return await c.device_info()
    finally:
        await c.disconnect()

assert asyncio.run(info(key)).manufacturer == "Emkay"
try:
    asyncio.run(info(None))
except RequiresEncryptionAPIError:
    pass
else:
    raise SystemExit("it answered without the key")
KEY
	then log "the device in Home Assistant: encrypted, with the page's key"
	else
		log "the device in Home Assistant is not encrypted as it should be"; ok=0
		in_it journalctl -b -u emkay-esphome --no-pager -n 30 -o cat || true
	fi
fi

# turned away without the key – as Home Assistant that had the device before the key, on a device
# updated from an image without one (which starts as this one does: no key, no ha-encryption) –
# the device tells where the key is: said (not checked here: no speaker), the card on the screen
# (/run/emkay-screen.url; the screen itself doesn't start in a container), and OK takes it away (#25)
if [ "$ok" = 1 ]; then
	told=; card=
	for _ in $(seq 20); do
		told=$(in_it cat /home/emkay/.config/emkay/ha-key-told.json 2>/dev/null | tr -d '\r')
		card=$(in_it cat /run/emkay-screen.url 2>/dev/null | tr -d '\r')
		case "$told|$card" in *'"no key"'*'|http://127.0.0.1/ha-key') break ;; esac
		sleep 2
	done
	page=$(curl -fsS http://127.0.0.1/think/api/ha-key 2>/dev/null || true)
	curl -fsS -o /dev/null -X POST -H 'Content-Type: application/json' -d '{}' \
		http://127.0.0.1/think/api/ha-key/done 2>/dev/null || true
	gone=
	for _ in $(seq 10); do
		in_it test -e /run/emkay-screen.url || { gone=1; break; }
		sleep 1
	done
	key=$(in_it cat /home/emkay/.config/emkay/ha-key 2>/dev/null | tr -d '\r')
	case "$told|$card|$page|$gone" in
		*'"no key"'*'|http://127.0.0.1/ha-key|'*'Home Assistant'*'|1')
			if [ -z "$key" ]; then
				log "no key on the device"; ok=0
			elif case "$told$page" in *"$key"*) true ;; *) false ;; esac; then
				log "the key itself was in what the device told"; ok=0
			else
				log "turned away without the key: the device tells where it is, on the screen until OK"
			fi ;;
		*)
			log "turned away without the key: told ${told:-no}, screen ${card:-nothing}, page ${page:-no}, OK took it away: ${gone:-no}"
			ok=0
			in_it journalctl -b -u emkay-esphome -u emkay-ask-screen --no-pager -n 30 -o cat || true ;;
	esac
fi

log "what failed:"
in_it systemctl --failed --no-legend --plain || true
# ssh is off until it is turned on (emkay / emkay must not be open on the
# network); emkay's own services (PipeWire) run before anyone logs in
for u in ssh.service ssh.socket; do
	state=$(in_it systemctl is-enabled "$u" 2>/dev/null | tr -d '\r')
	log "$u: $state"
	[ "$state" = enabled ] && ok=0
done
# its own name on the network (in a container: the container's, emkay-test)
state=$(in_it systemctl is-active emkay-name.service 2>/dev/null | tr -d '\r')
log "emkay-name: $state ($(in_it cat /var/lib/emkay/name 2>/dev/null | tr -d '\r'))"
case "$state" in active|inactive) ;; *) ok=0 ;; esac
state=$(in_it systemctl is-active user@1000.service 2>/dev/null | tr -d '\r')
log "emkay's own services (user@1000): $state"
[ "$state" = active ] || ok=0
for u in ssh userconfig user@1000 emkay-name; do
	echo "----- $u"
	in_it journalctl -b -u "$u" --no-pager -n 25 -o cat || true
done
# OpenVoiceOS: emkay's user services under ovos.service, as ovos-installer
# and raspOVOS run them
log "OpenVoiceOS' services (systemctl --user, as emkay):"
as_emkay systemctl --user list-units --all --plain --no-legend 'ovos*' || true
for u in ovos ovos-messagebus ovos-core ovos-phal ovos-audio ovos-media ovos-gui-websocket; do
	state=$(as_emkay systemctl --user is-active "$u.service" 2>/dev/null | tr -d '\r')
	[ "$state" = active ] || { log "$u: $state"; ok=0; }
done
# raspOVOS' name for the skills works too
as_emkay systemctl --user is-active ovos-skills.service >/dev/null 2>&1 || { log "ovos-skills.service is not an alias of ovos-core"; ok=0; }
for u in ovos-core ovos-messagebus ovos-audio ovos-media ovos-phal ovos-gui-websocket; do
	echo "----- $u"
	in_it journalctl -b _SYSTEMD_USER_UNIT=$u.service --no-pager -n 40 -o cat || true
done
for u in emkay-panel ovos-phal-admin; do
	echo "----- $u"
	in_it journalctl -b -u "$u" --no-pager -n 30 -o cat || true
done
# Emkay's terminal answers, as emkay
in_it runuser -l emkay -c '/usr/local/bin/emkay -c "echo emkay-terminal answers"' | grep -q "emkay-terminal answers" \
	&& log "emkay-terminal: ok" || { log "emkay-terminal did not answer"; ok=0; }
# Do the skills' sentences reach the right skill, on this image? Their golden
# utterances (test/end2end/golden_utterances_<lang>.jsonl) through the real
# ovos-core, judged by ovos-routing-judge: ovos-tui-client's own test run
# (ovos-tui --run all), as on any OVOS device. It says, it doesn't stop the
# build (yet): two skills that want the same sentence are a finding, the
# same as Emkay's nightly routing report (emkay#212).
memory() {
	in_it bash -c '
		echo "| MB | process |"; echo "|---:|---|"
		ps -u emkay -o rss=,args= --sort=-rss | head -15 | awk "{ mb=\$1/1024; \$1=\"\"; printf \"| %.0f | %s |\\n\", mb, substr(\$0, 2, 90) }"
		ps -u emkay -o rss= | awk "{ s+=\$1 } END { printf \"\\nAll of emkay'"'"'s processes: **%.0f MB**\\n\", s/1024 }"
		ps -o rss= -p "$(pgrep -d, -f ovos_PHAL_admin)" 2>/dev/null | awk "{ s+=\$1 } END { printf \"The admin PHAL (root): %.0f MB\\n\", s/1024 }"
		free -m | awk "/^Mem/ { printf \"The whole container: %s MB used\\n\", \$3 }"
	' 2>/dev/null
}
# Emkay just started, before any sentence
if [ -n "${REPORT_DIR:-}" ]; then
	mkdir -p "$REPORT_DIR"
	{ echo "## Just started"; echo; memory; } > "$REPORT_DIR/memory.md"
fi

# Emkay's voice (phoonnx, #41): a sentence through OpenVoiceOS' own voice (ovos-audio), and
# how long and how much memory it takes. English's voice is in the image, so it is made with
# the network shut out (HF_HUB_OFFLINE); Danish's is fetched, as it is when Danish is chosen.
# On GitHub's Arm runner, which is faster than a Mark II or a Pi 4: the times are not theirs.
if [ "$ok" = 1 ]; then
	audio_mb() { in_it bash -c 'ps -o rss= -p "$(pgrep -d, -u emkay -f ovos-audio)" 2>/dev/null' | awk '{ s+=$1 } END { printf "%.0f", s/1024 }'; }
	before=$(audio_mb)
	spoke=$(in_it runuser -u emkay -- /home/emkay/.venvs/ovos/bin/python - <<'SPEAK' 2>&1 | tr -d '\r' | tail -1
import threading, time
from ovos_bus_client import Message, MessageBusClient
bus = MessageBusClient()
bus.run_in_thread()
bus.connected_event.wait(30)
started, ended = threading.Event(), threading.Event()
bus.on("recognizer_loop:audio_output_start", lambda _m: started.set())
bus.on("recognizer_loop:audio_output_end", lambda _m: ended.set())

# the answer has the question's own name, with "speaking" in it (ovos-audio handle_speak_status)
silent = threading.Event()
bus.on("mycroft.audio.is_speaking", lambda m: "speaking" in m.data and not m.data["speaking"] and silent.set())

def quiet(seconds=120):
    # ovos-audio says "start" once for a queue, not per sentence: wait for it to be quiet
    # (the device may be saying something of its own, as where Home Assistant's key is)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        silent.clear()
        bus.emit(Message("mycroft.audio.is_speaking"))
        if silent.wait(3):
            return
        time.sleep(1)

quiet()
t = time.monotonic()
bus.emit(Message("speak", {"utterance": "Hello, I am Emkay.", "lang": "en-US"}))
if started.wait(180):
    first = time.monotonic() - t
    ended.wait(60)
    quiet()
    t = time.monotonic()
    started.clear()
    bus.emit(Message("speak", {"utterance": "And I can say it again.", "lang": "en-US"}))
    again = time.monotonic() - t if started.wait(60) else None
    print(f"spoke {first:.1f} {again if again is None else round(again, 1)}")
else:
    print("silent")
SPEAK
)
	after=$(audio_mb)
	case "$spoke" in
		spoke*) set -- $spoke
			log "the voice through ovos-audio: first sentence after ${2} s, the next after ${3} s; ovos-audio ${before} -> ${after} MB" ;;
		*) log "the voice through ovos-audio did not speak: $spoke"; ok=0
			in_it journalctl -b _SYSTEMD_USER_UNIT=ovos-audio.service --no-pager -n 40 -o cat || true ;;
	esac
	# each voice in a process of its own, as ovos-audio opens one: its own time and memory
	one_voice() { # lang who offline
		in_it runuser -u emkay -- env HOME=/home/emkay HF_HUB_OFFLINE="$3" /home/emkay/.venvs/ovos/bin/python - "$1" "$2" "$3" <<'VOICE' 2>/dev/null | tr -d '\r' | tail -1
import resource, sys, time, wave
sys.path.insert(0, "/usr/local/lib/emkay")
import voice
lang, who, offline = sys.argv[1], sys.argv[2], sys.argv[3] == "1"

def rss():
    with open("/proc/self/status") as f:
        return next(int(l.split()[1]) for l in f if l.startswith("VmRSS")) / 1024

sentence = {"en-US": "The weather tomorrow is sunny, with a light wind from the west.",
            "da-DK": "Vejret i morgen bliver solrigt, med en let vind fra vest."}[lang]
settings = voice.settings(lang, who)
name = f"{voice.NAMES[who]}, {lang} ({settings['voice'].split('/')[-1]})"
try:
    from ovos_plugin_manager.tts import OVOSTTSFactory
    base = rss()
    t = time.monotonic()
    tts = OVOSTTSFactory.create({"module": voice.PHOONNX, "lang": lang, voice.PHOONNX: settings})
    made = time.monotonic() - t
    t = time.monotonic()
    tts.get_tts(sentence, "/tmp/voice-1.wav", lang=lang)
    first = time.monotonic() - t
    t = time.monotonic()
    tts.get_tts(sentence + " " + sentence, "/tmp/voice-2.wav", lang=lang)
    took = time.monotonic() - t
    with wave.open("/tmp/voice-2.wav") as w:
        speed = w.getnframes() / w.getframerate() / took
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    where = "in the image" if offline else "fetched"
    print(f"| {name} | {where} | {made:.1f} s | {first:.1f} s | {took:.1f} s | {speed:.1f}× | "
          f"{rss() - base:.0f} MB | {peak:.0f} MB |")
except Exception as e:  # noqa: BLE001 - in the table
    print(f"| {name} | failed: {type(e).__name__}: {str(e)[:80]} | | | | | | |")
VOICE
	}
	measured=$(
		echo "| Voice | Model | Plugin made | First sentence | Next (twice as long) | Speed | Memory for the voice | Whole process, highest |"
		echo "|---|---|---:|---:|---:|---:|---:|---:|"
		one_voice en-US emkay 1
		one_voice da-DK emkay 0
		one_voice en-US emkayla 0
		echo
		echo "Each voice in a process of its own. The first sentence includes opening the model; a fetched model is fetched there too."
		echo "Speed: seconds of speech made per second. Memory for the voice: what the process grew by from just before the plugin was made."
	)
	echo "$measured"
	if [ -n "${REPORT_DIR:-}" ]; then
		{ echo; echo "## The voice (phoonnx)"; echo
		  echo "Through ovos-audio: ${spoke:-nothing} (seconds to the first and the next sentence); ovos-audio ${before} MB before, ${after} MB after."
		  echo; echo "$measured"; echo
		  echo "Measured on GitHub's Arm runner, not on a Mark II or a Pi 4."
		} >> "$REPORT_DIR/memory.md"
	fi
	echo "$measured" | grep -q "in the image | [0-9]" || { log "English's voice is not in the image, or did not speak"; ok=0; }
fi

# Emkay's language for OVOS here (emkay's own mycroft.conf, in the overlay
# only), then a freshly started ovos-core in it
CONF=/home/emkay/.config/mycroft/mycroft.conf
set_lang() {
	in_it runuser -u emkay -- python3 -c "
import json, os, sys
p = '$CONF'
os.makedirs(os.path.dirname(p), exist_ok=True)
try: c = json.load(open(p))
except Exception: c = {}
c['lang'] = sys.argv[1]
json.dump(c, open(p, 'w'), indent=2)" "$1"
	as_emkay systemctl --user restart ovos-core >/dev/null 2>&1
	sleep 5
	in_it /usr/local/bin/emkay-wait-ready 900 >/dev/null 2>&1
}
# padatious has finished when its cache stops growing
CACHE=/home/emkay/.local/share/mycroft
cache_files() { in_it bash -c "find $CACHE -path '*intent_cache*' -type f 2>/dev/null | wc -l" | tr -d '\r'; }
wait_trained() {
	local last=-1 same=0 n
	for _ in $(seq 120); do
		n=$(cache_files)
		if [ "$n" = "$last" ] && [ "$n" -gt 0 ]; then same=$((same + 1)); else same=0; fi
		[ $same -ge 3 ] && return 0
		last=$n; sleep 15
	done
	return 1
}

# Every language's sentences learnt now, not on the device: padatious trains
# a small net per intent, minutes on a Pi at every first start and at every
# change of language. Its cache (plain files, keyed by each intent's lines)
# is copied from the overlay into the image itself, so a Mark II answers at
# once in any of Emkay's languages. Speech models are not in it: those come
# when a language is chosen (only English's are in the image).
if [ "$ok" = 1 ] && [ -n "${BAKE_LANGS:-}" ]; then
	for lang in $BAKE_LANGS; do
		t=$SECONDS
		set_lang "$lang"
		if wait_trained; then
			log "intents learnt: $lang ($((SECONDS - t)) s, $(cache_files) files so far)"
		else
			log "intents: $lang did not finish learning"
		fi
	done
	set_lang en-us
	if [ -d "$SCRATCH/upper$CACHE" ]; then
		mkdir -p "$LOWER$CACHE"
		cp -a "$SCRATCH/upper$CACHE/." "$LOWER$CACHE/"
		find "$LOWER$CACHE" -mindepth 1 -maxdepth 1 ! -name 'intent_cache*' -exec rm -rf {} +
		chown -R 1000:1000 "$LOWER/home/emkay/.local"
		log "intents in the image: $(find "$LOWER$CACHE" -type f | wc -l) files, $(du -sh "$LOWER$CACHE" | cut -f1)"
	else
		log "intents: nothing learnt to keep"
	fi
fi
if [ "$ok" = 1 ] && [ -n "${REPORT_DIR:-}" ] && [ "${ROUTING_LANGS:-}" != none ]; then
	for lang in ${ROUTING_LANGS:-en-us}; do
		# Each language as Emkay's language, on a freshly started ovos-core, in pieces of 20
		# minutes: a skill that hangs costs one piece, not the run - the
		# skills start again and the run goes on where it was (--resume).
		resume=""
		for piece in 1 2; do
			set_lang "$lang"
			log "routing ($lang, piece $piece): ovos-tui --run all $resume"
			in_it runuser -l emkay -c "timeout 1200 ovos-tui --run all --lang $lang --output /tmp/routing-$lang --report - $resume" \
				> "$REPORT_DIR/routing-$lang.report.json" 2>> "$REPORT_DIR/routing-$lang.log"
			rc=$?
			[ "$rc" = 124 ] || break
			resume="--resume"
		done
		in_it bash -c "cat /tmp/routing-$lang/*.md" > "$REPORT_DIR/routing-$lang.md" 2>/dev/null
		log "routing ($lang): exit $rc – $(tail -n 3 "$REPORT_DIR/routing-$lang.log" | tr -d '\r' | tr '\n' ' ')"
	done
fi

# How much memory Emkay takes (a Mark II has 2 GB): each OVOS service and
# Emkay's own, just after the start (above) and after the routing run's
# sentences. No screen in a container: Chromium's share is not in it.
if [ -n "${REPORT_DIR:-}" ]; then
	{ echo; echo "## After the routing run"; echo; memory; echo
	  echo "Not in it: the listener (no microphone in a container) with its wake word, VAD and speech recognition model, and the screen (Chromium)."
	} >> "$REPORT_DIR/memory.md"
	log "memory: $(grep -o 'All of.*' "$REPORT_DIR/memory.md" | tr '\n' ' ')"
fi

log "skills loaded: $(in_it bash -c 'journalctl -b _SYSTEMD_USER_UNIT=ovos-core.service -o cat --no-pager | grep -c "loaded successfully"' | tr -d '\r')"

# Emkay with Home Assistant (#7, #10): the same image, Linux Voice Assistant
# instead of OpenVoiceOS – switched to and back again, as the page does
listening() { [ -n "$(ss -Hltn "sport = :$1" 2>/dev/null)" ]; }
if [ "$ok" = 1 ]; then
	log "with Home Assistant (emkay-house ha):"
	as_emkay /usr/local/bin/emkay-house ha > /dev/null 2>&1
	for p in 6053 6055; do
		for _ in $(seq 60); do listening "$p" && break; sleep 3; done
		listening "$p" && log "port $p answers" || { log "port $p did not open"; ok=0; }
	done
	for _ in $(seq 40); do curl -fsS http://127.0.0.1/status 2>/dev/null | grep -q logged_in && break; sleep 3; done
	curl -fsS http://127.0.0.1/status 2>/dev/null | grep -q logged_in \
		&& log "Emkay Assist's page: ok" || { log "Emkay Assist's page did not answer"; ok=0; }
	state=$(as_emkay systemctl --user is-active ovos-core.service 2>/dev/null | tr -d '\r')
	[ "$state" != active ] && log "OpenVoiceOS stands aside (ovos-core: $state)" || { log "ovos-core still runs"; ok=0; }
	state=$(as_emkay systemctl --user is-active lva.service 2>/dev/null | tr -d '\r')
	log "lva: $state"
	echo "----- lva"
	in_it journalctl -b _SYSTEMD_USER_UNIT=lva.service --no-pager -n 25 -o cat || true
	echo "----- emkay-assist-panel"
	in_it journalctl -b -u emkay-assist-panel --no-pager -n 15 -o cat || true
	log "back to here (emkay-house self):"
	as_emkay /usr/local/bin/emkay-house self > /dev/null 2>&1
	sleep 5
	in_it /usr/local/bin/emkay-wait-ready 600 | grep -q "Emkay is ready" \
		&& log "skills loaded again" || { log "skills did not come back"; ok=0; }
	for _ in $(seq 40); do curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/ | grep -q 200 && break; sleep 3; done
	code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/)
	log "control panel again: HTTP $code"
	[ "$code" = 200 ] || ok=0
	state=$(as_emkay systemctl --user is-active lva.service 2>/dev/null | tr -d '\r')
	[ "$state" != active ] && log "Linux Voice Assistant stands aside ($state)" || { log "lva still runs"; ok=0; }
fi

# the container stops here, after the switch to Home Assistant and back
machinectl poweroff "$NAME" 2>/dev/null || kill $NSPAWN
for _ in $(seq 60); do kill -0 $NSPAWN 2>/dev/null || break; sleep 1; done
kill -9 $NSPAWN 2>/dev/null || true
if [ "$ok" = 1 ]; then log "Emkay came up"; exit 0; fi
log "Emkay did not come up"; tail -50 /tmp/emkay-test-console.log
exit 1
