# BerryMind

BerryMind is a AI chat platform I run on three Raspberry Pis.

## Why I built it

I was curious whether AI can run on super cheap boards and stay useful. 

## The boards I had

I had three Raspberry Pis:
pi4	about 8 GB, pi3	about 1 GB, pi2	about 1 GB	

I put all three boards in one vertical 3D Printed Server Rack Enclosure and connected them over a private network with Tailscale.

## Running AI without a GPU

Most AI chat apps run on NVIDIA graphics cards and two kinds of NVIDIA software. The first is a **router**, NVIDIA PAIR, that connects several computers and sends each request to the one best able to handle it. The second is an **AI server**, NVIDIA Triton, that manages the line of waiting requests and keeps models loaded and ready. Both need an NVIDIA graphics card, and a Raspberry Pi has none. So I built my own simpler versions of those NVIDIA software stacks for Raspberry Pi.

## How a chat turn is answered

Almost every turn searches. A small classifier (`pair/turn/route.py`) only carves out the clearly closed local tasks: small talk, rewriting or translating text you pasted, arithmetic, and questions about the assistant. Everything else runs one retrieve-and-verify path: a web search runs beside any providers that are confident, the model drafts an answer in parallel, and the sources win when they disagree. When the sources are weak the model answers from memory and says so. A turn only reads its own chat, and a cached lookup is reused only for the same query and the same pinned sources. The model's reply never shows `Step N:` planning, and the page shows reasoning only when the model produced real reasoning tokens.

## Try it

Chat: [rpi-pi4.taild6c87d.ts.net](https://rpi-pi4.taild6c87d.ts.net/)

API: [rpi-pi4.taild6c87d.ts.net/docs](https://rpi-pi4.taild6c87d.ts.net/docs)

![3D-printed vertical rack with three Raspberry Pis](docs/rack/rack-hero.jpg)

![Front ports, USB Wi-Fi adapters, and antennas](docs/rack/rack-front.jpg)

![Top view of the rack enclosure](docs/rack/rack-top.jpg)
