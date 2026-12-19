# Emkay on this machine, for whoever logs in (a keyboard, Ctrl+Alt+F2, or
# ssh): OpenVoiceOS' own tools on the PATH, and Emkay's welcome.

# ovos-logs, ovos-listen, ovos-say-to, ovos-speak, ovos-config, ovos-tui, …
if [ -d /home/emkay/.venvs/ovos/bin ]; then
	case ":$PATH:" in *":/home/emkay/.venvs/ovos/bin:"*) ;; *) PATH="$PATH:/home/emkay/.venvs/ovos/bin" ;; esac
	export PATH
fi

# the welcome, once per login, in a terminal – the same little face as Emkay
# Home's installer and emkay-terminal
if [ -t 1 ] && [ -z "${EMKAY_WELCOMED:-}" ] && case $- in *i*) true ;; *) false ;; esac; then
	export EMKAY_WELCOMED=1
	_a=$'\e[38;5;39m'; _d=$'\e[38;5;245m'; _b=$'\e[1m'; _o=$'\e[0m'
	_name=$(hostname)
	_ip=$(hostname -I 2>/dev/null | awk '{print $1}')
	_ver=$(sed -n 's/^EMKAY_BOOTABLE_VERSION=//p' /etc/emkay-release 2>/dev/null)
	printf '\n'
	printf '  %s╭─────────╮%s\n' "$_a" "$_o"
	printf '  %s│  ◉   ◉  │%s    %sE M K A Y%s   %s%s%s\n' "$_a" "$_o" "$_b" "$_o" "$_d" "$_name" "$_o"
	printf '  %s│   ╰─╯   │%s    %sOpenVoiceOS, with Emkay%s %s\n' "$_a" "$_o" "$_d" "$_o" "${_ver:+($_ver)}"
	printf '  %s╰─────────╯%s\n\n' "$_a" "$_o"
	printf '  %sControl panel%s  http://%s.local%s\n' "$_d" "$_o" "$_name" "${_ip:+  ·  http://$_ip}"
	_where=here; HOME=/home/emkay /usr/local/bin/emkay-house is house && _where="with the house"
	printf '  %sThinks%s         %s  ·  http://%s.local:8080  ·  emkay-house\n' "$_d" "$_o" "$_where" "$_name"
	printf '  %sEmkay%s          emkay %s(its terminal: ologs, xray, skills, the bus …)%s\n' "$_d" "$_o" "$_d" "$_o"
	printf '  %sFace%s           emkay-face %s(here, in this terminal)%s' "$_d" "$_o" "$_d" "$_o"
	/usr/local/bin/emkay-display || printf '  ·  http://%s.local:8090' "$_name"
	printf '\n'
	printf '  %sOpenVoiceOS%s    ovos-status · ovos-restart · ologs · ovos-tui\n\n' "$_d" "$_o"
	unset _a _d _b _o _name _ip _ver _where
fi
