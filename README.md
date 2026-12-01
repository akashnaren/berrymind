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

Almost every turn searches. A small classifier (`pair/turn/route.py`) only carves out the clearly closed local tasks: small talk, rewriting or translating text you pasted, arithmetic, and questions about the assistant. Everything else runs one retrieve-and-verify path: a web search runs beside any providers that are confident, the model drafts an answer in parallel, and the sources win when they disagree. When the sources are weak the model answers from memory and says so. A turn only reads its own chat, and a cached lookup is reused only for the same query and the same pinned sources. The model's reply never shows `Step N:` planning, and the page shows reasoning only when the model produced real reasoning tokens.

## Sources

Specific sources are providers in one registry (`pair/search/providers.py`): a name, `can_answer(query)` returning a confidence, and `fetch(query)` returning sources, each with its own timeout. A provider that fails, times out, or is not confident is skipped and the web search answers. `PI_PAIR_SOURCES_OFF=weather,news` disables providers, and a chat request may pin some with `"sources": ["weather"]`; unknown names are ignored. No provider needs an API key.

| Provider | Use | Rate limits (the service's own policy) |
| --- | --- | --- |
| `weather` | Current conditions and today's forecast from [Open-Meteo](https://open-meteo.com/) (forecast and geocoding APIs) | Free for non-commercial use, about 10,000 calls a day; results cached 10 minutes |
| `quote` | Stock, ETF and crypto prices from Yahoo Finance chart data, with Stooq as the fallback | No published limit; unofficial endpoints, so a failure falls back to search |
| `news` | Headlines from the Google News RSS feed | No published limit; unofficial feed |
| `wikipedia` | The lead of the page titled for the entity, from the Wikipedia REST API; also the page note and thumbnail for list rows | Wikimedia asks for a descriptive User-Agent and polite rates (well under 200 requests a second); we send one request pair per lookup |
| `currency` | Exchange rates from [Frankfurter](https://frankfurter.dev/) (European Central Bank reference rates, updated each working day) | No key; no hard limit published; answers cached an hour |
| `units` | Length, mass, volume, speed and temperature conversions, computed locally | None: no network |
| `time` | Local time in a named place, from Open-Meteo's geocoder timezone | Shares the Open-Meteo limit above |
| `places` | Coordinates and an OpenStreetMap link for a named place, from [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) | At most 1 request a second, a real User-Agent, no bulk use; the provider holds a lock and spaces calls 1.1 s apart |

General web search uses DuckDuckGo's lite HTML endpoint (unofficial, no published limit).

## List answers

When an answer lists real things, the page asks `/v1/images` after the turn is shown and renders each item as a row under the text: a fixed 56 px thumbnail, name, one-line note, and source link. The worker looks each name up through every provider that has a `lookup` (today `wikipedia`), and falls back to the `og:image` of the page the search cited. Lookups run in parallel under a 3.5 s budget, a miss leaves the row without a picture, and fewer than two pictures means no rows. Thumbnails are the sources' own URLs, loaded by the browser; the Pis proxy nothing. Details are in `pi-pair/docs/IMAGES.md`.

## Charts, several asks, and failures

A chart request with its own numbers (`chart snacks: chips 3, pretzels 5`, `40% a, 35% b as a pie chart`) is parsed locally from free text into the plot fence; no phrasing is special-cased. A chart request without numbers (`population of the 5 largest US cities as a bar chart`) searches for the subject, reads the best matching table out of the cited pages (`pair/search/tables.py`), and draws it with the source named. If the pages give fewer rows than asked, you get the table plus a note; if they give none, a note and no invented numbers.

A line with several separate asks (`pair/turn/clauses.py`) is answered one ask at a time and merged; an ask that refers back with a pronoun stays with the clause before it. Page text that gives the assistant orders is dropped before the model sees it, and two sites that state different figures are reported as a disagreement. A failed search gives a memory answer marked as lower confidence, a failed provider falls back to web search, an image that fails leaves the row without it, and a slow lookup returns what it has.

Pages are never pasted whole. Each fetched page is cut into sentences, every sentence is scored against the question with BM25 (`pair/search/passages.py`), and the best ones that fit the mode's note budget (`search_note_chars` for Flash, `pro_search_note_chars` for Pro) reach the model, near-duplicates once; the same page under two URLs, or the same text on two sites, is read once. When the history must shrink, the question and notes stay and the oldest turns go first. A fast provider that answers on its own (weather, quotes, units) returns before the web search starts, and finished lookups, chart results and image-row lookups are reused from one small TTL cache. Every internal response carries `pi_trace`: the path taken, providers called, results and passages kept, note characters and prompt tokens.

`scripts/qa/hardening_eval.py` runs the adversarial set (`hardening_cases.py`, plus the held-out `hardening_held.py`) against a live server with faults injected by `scripts/qa/faults.py`.

## Try it

Chat: [rpi-pi4.taild6c87d.ts.net](https://rpi-pi4.taild6c87d.ts.net/)

API: [rpi-pi4.taild6c87d.ts.net/docs](https://rpi-pi4.taild6c87d.ts.net/docs)

![3D-printed vertical rack with three Raspberry Pis](docs/rack/rack-hero.jpg)

![Front ports, USB Wi-Fi adapters, and antennas](docs/rack/rack-front.jpg)

![Top view of the rack enclosure](docs/rack/rack-top.jpg)
