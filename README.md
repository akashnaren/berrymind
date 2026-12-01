# BerryMind

BerryMind is a chat website and small API I run on three Raspberry Pis.

## Why I built it

I was curious whether AI can run on super cheap boards and stay useful. 

## The boards I had

I had three Raspberry Pis:
pi4	about 8 GB, pi3	about 1 GB, pi2	about 1 GB	

I put all three boards in one vertical 3D Printed Server Rack Enclosure and connected them over a private network with Tailscale.

## Running AI without a GPU

Most AI chat apps run on NVIDIA graphics cards and two kinds of NVIDIA software. The first is a **router**, NVIDIA PAIR, that connects several computers and sends each request to the one best able to handle it. The second is an **AI server**, NVIDIA Triton, that manages the line of waiting requests and keeps models loaded and ready. Both need an NVIDIA graphics card, and a Raspberry Pi has none. So I built my own simpler versions of those NVIDIA software stacks for Raspberry Pi.

## How a chat turn is answered

Each turn is classified once, from its own line, and takes exactly one route. Small talk (hello, thanks, how are you) gets a short direct model reply from a tiny prompt: no search, no history, no stored facts. Weather, quotes, capitals, news, and Wikipedia facts get a one-line answer from the source, without the model. Who-are-you has a fixed line. Everything else gets a grounded or general model answer. A turn only reads its own chat, and a cached lookup is reused only for the same query of the same kind. The model's reply never shows `Step N:` planning, and the page shows reasoning only when the model produced real reasoning tokens.

## Try it

Chat: [rpi-pi4.taild6c87d.ts.net](https://rpi-pi4.taild6c87d.ts.net/)

API: [rpi-pi4.taild6c87d.ts.net/docs](https://rpi-pi4.taild6c87d.ts.net/docs)

![3D-printed vertical rack with three Raspberry Pis](docs/rack/rack-hero.jpg)

![Front ports, USB Wi-Fi adapters, and antennas](docs/rack/rack-front.jpg)

![Top view of the rack enclosure](docs/rack/rack-top.jpg)
