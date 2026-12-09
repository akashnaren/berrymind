#!/bin/sh
# Copy the status Pi's already-public, already-filtered /status.json into this board's data/status.
# The chat server re-filters it on every read. Keeps the old file if the source is unreachable.
# STATUS_SOURCE_URL (required): full URL of the source's /status.json.
# STATUS_DIR (optional): target directory, default <pi-pair>/data/status.
set -eu
: "${STATUS_SOURCE_URL:?STATUS_SOURCE_URL is required}"
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
d=${STATUS_DIR:-$here/../../data/status}
mkdir -p "$d"
d=$(CDPATH= cd -- "$d" && pwd)
curl -fsS -m 10 "$STATUS_SOURCE_URL" -o "$d/public.json.tmp"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert isinstance(d, dict) and isinstance(d.get("boards"), list)' "$d/public.json.tmp"
mv -f "$d/public.json.tmp" "$d/public.json"
