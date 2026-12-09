# Daytime status collector

This collector is not installed by `install.sh` and does not change the chat
service, Tailscale, or Funnel. Run it later on pi2, the lightest board.

It reads peer addresses from `peers.json` (or `PI_PAIR_PEERS`). It does not
contain hostnames or IP addresses. Once every five minutes from 7:00 AM to
8:00 PM Pacific it asks each peer for the health or model endpoint already
in that peer entry, measures CPU temperature and root-disk use on the
machine it is running on, and appends a capped log. It then writes
`public.json`, which is the only file the chat page reads.

The script exits immediately outside that window, including when the timer
fires while the board is still up past 8:00 PM. It does not run overnight,
so the rest start and end come from the gap in the log.

## What to install on pi2

1. This repo at the commit that contains `ops/status/`, with `peers.json`
   beside `pi-pair/` (the same file the chat service already uses).
2. The user systemd units below. Adjust `%h/berrymind` if the checkout lives
   somewhere else. `PI_PAIR_NAME` must be the peer name of this board (`pi2`)
   so local temperature and disk attach to that row.
3. Enable the timer. Do not enable it on pi3 or pi4.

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
