# Status units (reference copies)

User-level systemd units the Pis run for the public Status pill. `%h` is the
service user's home directory. Adjust the paths to where the repo is checked
out on each board.

| Unit | Runs on | What it does |
| --- | --- | --- |
| `berrymind-status-collect.timer` / `.service` | the status Pi (`pi4`) only | Samples peers and writes `public.json` every 5 minutes, 7:00 AM-8:00 PM Pacific. |
| `berrymind-status-mirror.timer` / `.service` | every other Pi | One minute after the collector, copies the status Pi's already-public `/status.json` into this board's `data/status/public.json`. |

Set `PI_PAIR_NAME` in the collect service to the peer name of the status Pi.
Replace the `STATUS_SOURCE_URL` placeholder in the mirror service
(`http://<pi4-host>:18080/status.json`) with the status Pi's address. Do not
commit the real hostname. `STATUS_DIR` optionally overrides where the mirror
writes (default: `data/status` next to `ops/`).

## Install

On the status Pi:

```sh
systemctl --user link "$PWD"/berrymind-status-collect.service "$PWD"/berrymind-status-collect.timer
systemctl --user daemon-reload
systemctl --user enable --now berrymind-status-collect.timer
```

On each other Pi:

```sh
systemctl --user link "$PWD"/berrymind-status-mirror.service "$PWD"/berrymind-status-mirror.timer
systemctl --user edit berrymind-status-mirror.service   # set STATUS_SOURCE_URL
systemctl --user daemon-reload
systemctl --user enable --now berrymind-status-mirror.timer
```

Never enable both timers on the same board. `link` needs absolute paths; run
it from this directory. Without lingering enabled, user timers stop at logout
(`loginctl enable-linger <user>`).
