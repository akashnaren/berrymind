# BerryMind

A self-hosted AI chat service that runs on three Raspberry Pi boards, with no GPU.

## How it works

The boards sit in one 3D-printed vertical rack and talk over a private [Tailscale](https://tailscale.com/) network. A lightweight Python router, which listens on port 18080, sends each request to the board best suited to handle it. Chat models run only on the Raspberry Pi 4. Search, health checks, and the dataset work are handled by the other two boards.

| Board | Memory | Role |
| --- | --- | --- |
| Raspberry Pi 4 | About 8 GB | Generates replies with a small model served by Ollama |
| Raspberry Pi 3 | About 1 GB | Keeps the dataset, canned answers, and the train job |
| Raspberry Pi 2 | About 1 GB | Web search and health checks |

Common lines are answered from a canned map without running the model. New lines go to the Raspberry Pi 4.

## Demo

| Service | Link |
| --- | --- |
| Chat | [rpi-pi4.taild6c87d.ts.net](https://rpi-pi4.taild6c87d.ts.net/) |
| API docs | [rpi-pi4.taild6c87d.ts.net/docs](https://rpi-pi4.taild6c87d.ts.net/docs) |

![3D-printed vertical rack with three Raspberry Pi boards](docs/rack/rack-hero.jpg)

## Repository layout

| Path | Contents |
| --- | --- |
| [`pi-pair/pair`](pi-pair/pair) | Router and server code |
| [`pi-pair/web`](pi-pair/web) | Chat web app source |
| [`pi-pair/configs`](pi-pair/configs) | Runtime and training configs |
| [`pi-pair/data`](pi-pair/data) | Seed datasets, canned map, and benchmarks |
| [`pi-pair/ops`](pi-pair/ops) | Downtime and system service files |
| [`pi-pair/docs`](pi-pair/docs) | [Architecture](pi-pair/docs/ARCHITECTURE.md), [API](pi-pair/docs/API.md), [deployment](pi-pair/docs/DEPLOY.md), [operations](pi-pair/docs/OPERATIONS.md), [datasets](pi-pair/docs/DATASETS.md), and [training](pi-pair/docs/TRAIN.md) |
| [`docs/rack`](docs/rack) | Photos of the rack |

Run `make check` to lint, test, and build-check the project.
