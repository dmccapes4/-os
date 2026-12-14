#!/bin/bash
# lighttpd CGI for Adelaine media:
#   GET /media/latest
#   GET /media?img_id={n}
set -euo pipefail

IMG_DIR=/var/lib/adelaine/images
LATEST_ID_FILE=/var/lib/adelaine/latest_id
CAMERA_STATE_FILE=/var/lib/adelaine/camera_state

reply() {
	local status="$1" ctype="$2" body="$3"
	printf 'Status: %s\r\n' "$status"
	printf 'Content-Type: %s\r\n' "$ctype"
	printf 'Cache-Control: no-store\r\n'
	printf 'Content-Length: %s\r\n' "${#body}"
	printf '\r\n'
	printf '%s' "$body"
}

serve_file() {
	local path="$1" id="$2"
	if [[ ! -f "$path" ]]; then
		reply "404 Not Found" "text/plain" "image not found"
		return
	fi
	local size
	size=$(wc -c <"$path" | tr -d '[:space:]')
	printf 'Status: 200 OK\r\n'
	printf 'Content-Type: image/jpeg\r\n'
	printf 'Cache-Control: no-store\r\n'
	printf 'X-Adelaine-Img-Id: %s\r\n' "$id"
	if [[ "$(tr -d '[:space:]' <"$CAMERA_STATE_FILE" 2>/dev/null || true)" == "present" ]]; then
		printf 'X-Adelaine-Camera: present\r\n'
	else
		printf 'X-Adelaine-Camera: absent\r\n'
	fi
	printf 'Content-Length: %s\r\n' "$size"
	printf '\r\n'
	cat "$path"
}

# Prefer original request path (alias keeps REQUEST_URI).
uri="${REQUEST_URI:-${SCRIPT_NAME:-}}"
path_only="${uri%%\?*}"

if [[ "$path_only" == "/media/latest" ]]; then
	if [[ ! -f "$LATEST_ID_FILE" ]]; then
		reply "404 Not Found" "text/plain" "no images yet"
		exit 0
	fi
	id=$(tr -cd '0-9' <"$LATEST_ID_FILE")
	serve_file "$IMG_DIR/${id}.jpg" "$id"
	exit 0
fi

# /media?img_id=N
img_id=""
qs="${QUERY_STRING:-}"
IFS='&' read -r -a pairs <<<"$qs"
for pair in "${pairs[@]:-}"; do
	key="${pair%%=*}"
	val="${pair#*=}"
	if [[ "$key" == "img_id" ]]; then
		img_id="$val"
	fi
done

if [[ -z "$img_id" ]]; then
	reply "400 Bad Request" "text/plain" "missing img_id"
	exit 0
fi

if [[ ! "$img_id" =~ ^[1-9][0-9]*$ ]]; then
	reply "400 Bad Request" "text/plain" "invalid img_id"
	exit 0
fi

serve_file "$IMG_DIR/${img_id}.jpg" "$img_id"
