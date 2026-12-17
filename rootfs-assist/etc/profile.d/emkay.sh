# Emkay Assist on this machine, for whoever logs in (a keyboard, Ctrl+Alt+F2,
# or ssh): its welcome.
if [ -t 1 ] && [ -z "${EMKAY_WELCOMED:-}" ] && case $- in *i*) true ;; *) false ;; esac; then
	export EMKAY_WELCOMED=1
	_a=$'\e[38;5;39m'; _d=$'\e[38;5;245m'; _b=$'\e[1m'; _o=$'\e[0m'
	_name=$(hostname)
	_ip=$(hostname -I 2>/dev/null | awk '{print $1}')
	_ver=$(sed -n 's/^EMKAY_BOOTABLE_VERSION=//p' /etc/emkay-release 2>/dev/null)
	printf '\n'
	printf '  %s╭─────────╮%s\n' "$_a" "$_o"
	printf '  %s│  ◉   ◉  │%s    %sE M K A Y   A S S I S T%s   %s%s%s\n' "$_a" "$_o" "$_b" "$_o" "$_d" "$_name" "$_o"
	printf '  %s│   ╰─╯   │%s    %sa Home Assistant voice satellite%s %s\n' "$_a" "$_o" "$_d" "$_o" "${_ver:+($_ver)}"
	printf '  %s╰─────────╯%s\n\n' "$_a" "$_o"
	printf '  %sIts page%s   http://%s.local%s\n' "$_d" "$_o" "$_name" "${_ip:+  ·  http://$_ip}"
	printf '  %sLVA%s        systemctl --user status lva · journalctl --user -u lva -f\n\n' "$_d" "$_o"
	unset _a _d _b _o _name _ip _ver
fi
