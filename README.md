# BerryMind

A self-hosted AI chat service that runs on three Raspberry Pi boards, with no GPU.

## Overview

BerryMind tests whether small language models can stay useful on inexpensive hardware. Three Raspberry Pi boards sit in one 3D-printed vertical rack and talk over a private [Tailscale](https://tailscale.com/) network. A lightweight router sends each request to the board best suited to handle it.

Large AI chat stacks usually depend on NVIDIA GPUs and NVIDIA serving software for request routing and model hosting. Raspberry Pi boards have no such GPU, so BerryMind provides a simpler router and model server for this hardware.

## Hardware

| Board | Memory |
| --- | --- |
| Raspberry Pi 4 | About 8 GB |
| Raspberry Pi 3 | About 1 GB |
| Raspberry Pi 2 | About 1 GB |

## Demo

| Service | Link |
| --- | --- |
| Chat | [rpi-pi4.taild6c87d.ts.net](https://rpi-pi4.taild6c87d.ts.net/) |
| API docs | [rpi-pi4.taild6c87d.ts.net/docs](https://rpi-pi4.taild6c87d.ts.net/docs) |

![3D-printed vertical rack with three Raspberry Pi boards](docs/rack/rack-hero.jpg)

## Documentation

Setup and design notes are in [`pi-pair/docs`](pi-pair/docs):

| Topic | File |
| --- | --- |
| Architecture | [`ARCHITECTURE.md`](pi-pair/docs/ARCHITECTURE.md) |
| API | [`API.md`](pi-pair/docs/API.md) |
| Deployment | [`DEPLOY.md`](pi-pair/docs/DEPLOY.md) |
| Operations | [`OPERATIONS.md`](pi-pair/docs/OPERATIONS.md) |
| Datasets | [`DATASETS.md`](pi-pair/docs/DATASETS.md) |
| Training | [`TRAIN.md`](pi-pair/docs/TRAIN.md) |

## Development

```bash
make check
```

This runs linting, the Python and web tests, and the web build check.
