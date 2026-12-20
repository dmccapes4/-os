#!/bin/bash
# lighttpd CGI: GET /control?cmd=...
set -euo pipefail

CTL=/usr/local/sbin/adelaine-ctl
cmd=""
qs="${QUERY_STRING:-}"
IFS='&' read -r -a pairs <<<"$qs"
for pair in "${pairs[@]:-}"; do
	key="${pair%%=*}"
	val="${pair#*=}"
	if [[ "$key" == "cmd" ]]; then
		cmd="$val"
	fi
done

printf 'Content-Type: text/plain; charset=utf-8\r\n'
printf 'Cache-Control: no-store\r\n'

if [[ -z "$cmd" ]]; then
	printf 'Status: 400 Bad Request\r\n\r\n'
	printf 'missing cmd\n'
	exit 0
fi

case "$cmd" in
	start|status|led-toggle|led-on|led-off|ble-off|ble-on|connect-home|connect-hotspot|disconnect|net-status|scan) ;;
	*)
		printf 'Status: 400 Bad Request\r\n\r\n'
		printf 'invalid cmd\n'
		exit 0
		;;
esac

if [[ ! -x "$CTL" ]]; then
	printf 'Status: 500 Internal Server Error\r\n\r\n'
	printf 'adelaine-ctl missing\n'
	exit 0
fi

out=""
ec=0
out=$(sudo -n "$CTL" "$cmd" 2>&1) || ec=$?
if [[ "$ec" -ne 0 ]]; then
	printf 'Status: 500 Internal Server Error\r\n\r\n'
	printf '%s\n' "${out:-ctl failed}"
	exit 0
fi

printf 'Status: 200 OK\r\n\r\n'
printf '%s\n' "$out"
