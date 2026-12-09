# Daytime status collector

This collector is not installed by `install.sh` and does not change the chat
service, Tailscale, or Funnel. Run it on pi4, the status Pi. pi2 and pi3 mirror its public snapshot (below).

It reads peer addresses from `peers.json` (or `PI_PAIR_PEERS`). It does not
contain hostnames or IP addresses. Once every five minutes from 7:00 AM to
8:00 PM Pacific it asks each peer for the health or model endpoint already
in that peer entry, measures CPU temperature and root-disk use on the
machine it is running on, and appends a capped log. It then writes
`public.json`, which is the only file the chat page reads.

The script exits immediately outside that window, including when the timer
fires while the board is still up past 8:00 PM. It does not run overnight,
so the rest start and end come from the gap in the log.

## What to install on pi4 (the status Pi)

1. This repo at the commit that contains `ops/status/`, with `peers.json`
   beside `pi-pair/` (the same file the chat service already uses).
2. The user systemd units below. Adjust `%h/berrymind` if the checkout lives
   somewhere else (on pi4 the live tree is `%h/pi-pair/pi-pair`; use the units in
   `ops/status/systemd/`). `PI_PAIR_NAME` must be the peer name of this board
   (`pi4`) so local temperature and disk attach to that row.
3. Enable the collect timer on pi4 only. Do not enable it on pi2 or pi3.

```sh
mkdir -p ~/.config/systemd/user
cp pi-pair/ops/status/berrymind-status-collect.service ~/.config/systemd/user/
cp pi-pair/ops/status/berrymind-status-collect.timer ~/.config/systemd/user/
chmod +x pi-pair/ops/status/collect.py
systemctl --user daemon-reload
systemctl --user enable --now berrymind-status-collect.timer
```

`PI_PAIR_STATUS_DIR` must be the same directory the chat process reads.
The page serves `public.json` from that directory at `GET /status.json`.
Opening the status pill does not probe the boards.

The log is `samples.jsonl` in that directory and is capped at 256 KiB.
Do not publish that file. A tailnet-only history view could read it later
for requests that are not Funnel or Cloudflare traffic. That view is not
part of this change.

## Mirror on pi2 and pi3

Every other Pi copies pi4's already-public `/status.json` with the mirror units
in `ops/status/systemd/`. `STATUS_SOURCE_URL` is required and the unit ships a
placeholder. The repo is public, so never commit the real address:

```sh
systemctl --user link "$PWD"/berrymind-status-mirror.service "$PWD"/berrymind-status-mirror.timer
systemctl --user edit berrymind-status-mirror.service
# [Service]
# Environment=STATUS_SOURCE_URL=http://<pi4-host>:18080/status.json
systemctl --user daemon-reload
systemctl --user enable --now berrymind-status-mirror.timer
```

Never enable both the collect timer and the mirror timer on the same board.
