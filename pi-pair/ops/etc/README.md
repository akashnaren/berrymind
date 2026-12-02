# Pi apt auto-upgrades

Copies of the unattended-upgrades config already installed on pi2, pi3, and pi4 (Debian 13 trixie). The boards rest from 20:00 to 07:00 America/Los_Angeles. Paths under this directory match the on-Pi `/etc` paths. The nightly downtime units stay in `../downtime/`.

The package is `unattended-upgrades`. Install it with apt:

```bash
sudo apt-get install unattended-upgrades
```

`apt/apt.conf.d/20auto-upgrades` turns on the daily package-list update and the unattended upgrade. `apt/apt.conf.d/52berrymind-unattended` is the fleet override: Debian, Debian-Security, Raspbian, Raspberry Pi Foundation, and Tailscale origins, unused-kernel removal, and an automatic reboot at 03:30. The package default `50unattended-upgrades` is left alone.

`systemd/system/apt-daily.timer.d/berrymind-rest-window.conf` runs the download at 01:00 PT. `systemd/system/apt-daily-upgrade.timer.d/berrymind-rest-window.conf` runs the upgrade at 02:00 PT. Both clear the Debian `OnCalendar` and set `Persistent=false` so a missed night does not run during the day.
