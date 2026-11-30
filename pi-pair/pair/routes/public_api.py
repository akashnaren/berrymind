"""Keyed HTTP API for apps: chat, health, OpenAPI, and the docs page."""

from __future__ import annotations

import hmac
import json
import os

from pair.routes.base import safe_write
from pair.routes.status import health_document, public_health

# Public name of the only generative checkpoint on pi4. Low, medium, and high
# change the decode budget. They do not select another model.
FLASH_MODE = "flash"
FLASH_CHECKPOINT = "qwen3:0.6b"
API_KEY_ENV = "PI_GPT_API_KEY"

# Levels match the page. They do not select another checkpoint.
MODE_THINK = {
    "flash": "medium",
    "low": "low",
    "medium": "medium",
    "high": "high",
}


def configured_key() -> str:
    return os.environ.get(API_KEY_ENV, "").strip()


def flash_checkpoint() -> str:
    """Tag Ollama actually runs. Flash is that checkpoint's public name."""
    from pair.core import runtime

    name = (runtime.MODEL or "").strip()
    return name or FLASH_CHECKPOINT


def presented_key(headers) -> str:
    """Bearer wins when Authorization is set. Otherwise X-API-Key."""
    authorization = (headers.get("Authorization") or "").strip()
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer":
            return token.strip()
        return ""
    return (headers.get("X-API-Key") or "").strip()


def authorize(headers) -> tuple[int, str] | None:
    """None when the caller presented the configured key."""
    expected = configured_key()
    if not expected:
        return 503, f"{API_KEY_ENV} is not set"
    presented = presented_key(headers)
    if not presented or not hmac.compare_digest(presented, expected):
        return 401, "missing or invalid API key"
    return None


def apply_mode(data: dict) -> str:
    """Select Flash when mode is omitted, and always pin the Flash checkpoint.

    An explicit think value still chooses the decode budget. Otherwise the
    mode's budget is used. Flash uses the medium budget.
    """
    raw = data.get("mode", None)
    if raw is None:
        name = FLASH_MODE
    elif not isinstance(raw, str):
        raise ValueError("mode must be a string")
    else:
        name = raw.strip().lower() or FLASH_MODE
    if name not in MODE_THINK:
        allowed = "flash, low, medium, or high"
        raise ValueError(f"unknown mode {name!r}. Use {allowed}.")
    data["model"] = flash_checkpoint()
    if not str(data.get("think") or "").strip():
        data["think"] = MODE_THINK[name]
    data.pop("mode", None)
    return name


def stamp(payload: dict, mode: str) -> dict:
    """Name the public model on a completion body. No-op for the LAN page."""
    if not mode or not isinstance(payload, dict):
        return payload
    payload["mode"] = mode
    payload["model"] = FLASH_MODE
    payload["checkpoint"] = flash_checkpoint()
    return payload


def openapi_document() -> dict:
    checkpoint = flash_checkpoint()
    description = (
        "HTTP API so other apps can call BerryMind. "
        f"Set {API_KEY_ENV} in the router environment. "
        "Send that value as `Authorization: Bearer <key>` or as the "
        "`X-API-Key` header. Do not put the key in the query string. "
        f"If {API_KEY_ENV} is unset, chat and health return 503. "
        "A missing or wrong key returns 401. "
        "POST /api/chat uses the same inference cap as the page. "
        "When every slot is in use the request waits in a queue of 8 for up to "
        "15 minutes. The page shows Waiting for a free slot. A full queue or a "
        "wait that runs out returns 503 with a short message and does not name "
        "the board. A map hit does not take a slot. "
        "`GET /openapi.json` and `GET /docs` do not require the key. "
        "If `mode` is omitted, the model is Flash. "
        f"Flash is the fleet checkpoint `{checkpoint}` on pi4 "
        f"(the default tag is `{FLASH_CHECKPOINT}` unless MESH_MODEL is set). "
        "`low`, `medium`, and `high` keep that same checkpoint. Flash and Pro "
        "both send Ollama `think` false, with top_p 0.8 and top_k 20. "
        "Flash uses temperature 0.3 and presence_penalty 0. Pro uses "
        "temperature 0.5, presence_penalty 0 at Low, and 0.5 at Medium and High. "
        "Low allows 96 answer tokens, "
        "Medium allows 256, and High allows 512. The system prompt asks for a "
        "shorter, moderate, or fuller answer. "
        "On the LAN page, High stays on Flash unless Pro was chosen. "
        "A leaked `<think>` block is removed from the answer. "
        "Omitted mode uses Medium. "
        "The LAN page (`/`, `/health`, `/v1/chat/completions`) does not use this key."
    )
    error = {
        "type": "object",
        "properties": {"error": {"type": "string"}},
        "required": ["error"],
    }
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "BerryMind API",
            "version": "1.0.0",
            "description": description,
        },
        "servers": [{"url": "/"}],
        "tags": [
            {"name": "chat", "description": "One completion."},
            {"name": "health", "description": "Router and peer snapshot."},
            {"name": "meta", "description": "This document and the Swagger UI."},
        ],
        "paths": {
            "/api/chat": {
                "post": {
                    "operationId": "postChat",
                    "tags": ["chat"],
                    "summary": "Chat with BerryMind",
                    "description": (
                        "One user turn, or a short session in `messages`. "
                        "Omitting `mode` selects the Flash model. "
                        "Every reply is generated on pi4. Stored sentences are not served."
                    ),
                    "security": [{"bearerAuth": []}, {"apiKeyAuth": []}],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ChatRequest"},
                                "example": {
                                    "messages": [{"role": "user", "content": "status"}]
                                },
                            }
                        },
                    },
                    "responses": {
                        "200": {
                            "description": "Assistant message.",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "$ref": "#/components/schemas/ChatResponse"
                                    }
                                }
                            },
                        },
                        "400": {
                            "description": "The body or mode was rejected.",
                            "content": {"application/json": {"schema": error}},
                        },
                        "401": {
                            "description": "Missing or invalid API key.",
                            "content": {"application/json": {"schema": error}},
                        },
                        "413": {
                            "description": "The JSON body is larger than 1 MB.",
                            "content": {"application/json": {"schema": error}},
                        },
                        "502": {
                            "description": "pi4 did not answer, or the pin was refused.",
                            "content": {"application/json": {"schema": error}},
                        },
                        "503": {
                            "description": (
                                f"{API_KEY_ENV} is not set, or the inference queue is full. "
                                "A full cap waits in a queue of 8, and the page shows "
                                "Waiting for a free slot. A full queue or a wait that runs "
                                "out returns 503 with a short message, the same as "
                                "POST /v1/chat/completions. A map hit does not take a slot."
                            ),
                            "content": {"application/json": {"schema": error}},
                        },
                    },
                }
            },
            "/api/health": {
                "get": {
                    "operationId": "getHealth",
                    "tags": ["health"],
                    "summary": "Health of the router and peers",
                    "description": (
                        "Same snapshot as `GET /health`, plus the public model name. "
                        "Requires the API key."
                    ),
                    "security": [{"bearerAuth": []}, {"apiKeyAuth": []}],
                    "responses": {
                        "200": {
                            "description": "Router is answering.",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/Health"}
                                }
                            },
                        },
                        "401": {
                            "description": "Missing or invalid API key.",
                            "content": {"application/json": {"schema": error}},
                        },
                        "503": {
                            "description": f"{API_KEY_ENV} is not set.",
                            "content": {"application/json": {"schema": error}},
                        },
                    },
                }
            },
            "/openapi.json": {
                "get": {
                    "operationId": "getOpenAPI",
                    "tags": ["meta"],
                    "summary": "OpenAPI document",
                    "security": [],
                    "responses": {
                        "200": {
                            "description": "This document.",
                            "content": {
                                "application/json": {"schema": {"type": "object"}}
                            },
                        }
                    },
                }
            },
            "/docs": {
                "get": {
                    "operationId": "getDocs",
                    "tags": ["meta"],
                    "summary": "Swagger UI",
                    "description": "Swagger UI for this document. No API key.",
                    "security": [],
                    "responses": {
                        "200": {
                            "description": "HTML page.",
                            "content": {"text/html": {"schema": {"type": "string"}}},
                        }
                    },
                }
            },
        },
        "components": {
            "securitySchemes": {
                "bearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "description": (
                        f"The value of the {API_KEY_ENV} environment variable. "
                        "Header: Authorization: Bearer <key>."
                    ),
                },
                "apiKeyAuth": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-API-Key",
                    "description": (
                        f"The same {API_KEY_ENV} value, in the X-API-Key header."
                    ),
                },
            },
            "schemas": {
                "ChatMessage": {
                    "type": "object",
                    "required": ["role", "content"],
                    "properties": {
                        "role": {
                            "type": "string",
                            "enum": ["system", "user", "assistant"],
                        },
                        "content": {"type": "string"},
                    },
                },
                "ChatRequest": {
                    "type": "object",
                    "required": ["messages"],
                    "properties": {
                        "messages": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/ChatMessage"},
                        },
                        "mode": {
                            "type": "string",
                            "enum": ["flash", "low", "medium", "high"],
                            "default": "flash",
                            "description": (
                                "Omit this field to use the Flash model "
                                f"(`{checkpoint}`) at the medium decode budget. "
                                "low, medium, and high keep the Flash checkpoint."
                            ),
                        },
                        "stream": {
                            "type": "boolean",
                            "default": False,
                            "description": "When true, the reply is server-sent events.",
                        },
                        "web_search": {
                            "type": "boolean",
                            "default": True,
                            "description": (
                                "Search before answering. Omit this field, or "
                                "send true, to search. false searches only if "
                                "the message asks to search or asks for the "
                                "news (latest news, news about, news on, "
                                "latest on, in the news, what's the latest). "
                                "A bare news, latest, current, or today does "
                                "not. Any other JSON type is rejected."
                            ),
                        },
                        "think": {
                            "type": "string",
                            "enum": ["low", "medium", "high"],
                            "description": (
                                "Optional thinking level. When set, it replaces "
                                "the level implied by mode. It does not change "
                                "the Flash checkpoint. Reasoning comes back on "
                                "reasoning_content, not in content."
                            ),
                        },
                        "model": {
                            "type": "string",
                            "description": (
                                "Ignored. Omitted mode selects Flash, and every "
                                "listed mode stays on the Flash checkpoint."
                            ),
                        },
                    },
                },
                "ChatResponse": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "object": {"type": "string"},
                        "model": {
                            "type": "string",
                            "description": "Public model name. Flash is `flash`.",
                            "example": "flash",
                        },
                        "mode": {
                            "type": "string",
                            "example": "flash",
                        },
                        "checkpoint": {
                            "type": "string",
                            "description": "Ollama tag used for a miss.",
                            "example": checkpoint,
                        },
                        "choices": {"type": "array", "items": {"type": "object"}},
                        "pi_model": {"type": "string"},
                        "pi_peer": {"type": "string"},
                        "pi_chip": {"type": "string"},
                        "pi_think": {"type": "string"},
                    },
                },
                "Health": {
                    "type": "object",
                    "properties": {
                        "ok": {"type": "boolean"},
                        "model": {
                            "type": "string",
                            "description": "Fleet checkpoint tag.",
                        },
                        "pro_model": {
                            "type": "string",
                            "description": "Pro tag. Both tags stay resident.",
                            "example": "qwen3:1.7b",
                        },
                        "public_model": {
                            "type": "string",
                            "example": "flash",
                        },
                        "default_mode": {
                            "type": "string",
                            "example": "flash",
                        },
                        "checkpoint": {"type": "string"},
                        "peers_up": {"type": "integer"},
                        "peers": {"type": "array", "items": {"type": "object"}},
                        "slots": {"type": "integer"},
                        "in_flight": {"type": "integer"},
                        "cache_ttl": {"type": "number"},
                        "uptime_s": {"type": "integer"},
                        "services": {"type": "object"},
                    },
                },
            },
        },
    }


def openapi_bytes() -> bytes:
    return json.dumps(openapi_document(), indent=2).encode("utf-8")


def swagger_html() -> bytes:
    """Dark reference page for /docs. openapi.json is the machine contract."""
    page = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>BerryMind API docs</title>
  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%230a0a0a'/%3E%3Ccircle cx='11.5' cy='13' r='3.15' fill='%23d67aa8'/%3E%3Ccircle cx='20.5' cy='13' r='3.15' fill='%23d67aa8'/%3E%3Ccircle cx='11' cy='20.2' r='3.15' fill='%23c45b90'/%3E%3Ccircle cx='20.8' cy='20.2' r='3.15' fill='%23c45b90'/%3E%3Ccircle cx='16' cy='16.7' r='3.25' fill='%23e7b3cc'/%3E%3C/svg%3E">
  <style>
    :root {
      --bg: #0a0a0a;
      --elev: #18181b;
      --hover: #27272a;
      --ink: #f4f4f5;
      --muted: #a1a1aa;
      --line: #3f3f46;
      --accent: #d67aa8;
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: system-ui, "Segoe UI", sans-serif;
      font-size: 16px;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    .shell { display: flex; min-height: 100vh; }
    nav {
      position: sticky;
      top: 0;
      align-self: flex-start;
      width: 16.5rem;
      height: 100vh;
      padding: 2rem 1.25rem;
      border-right: 1px solid var(--line);
      background: var(--bg);
      overflow: auto;
    }
    .brand { margin: 0 0 1.75rem; font-weight: 600; letter-spacing: -0.02em; }
    nav a.item {
      display: flex;
      align-items: center;
      gap: 0.5rem;
      margin: 0 0 0.35rem;
      padding: 0.45rem 0.55rem;
      border-radius: 0.55rem;
      color: var(--ink);
      font-size: 0.84rem;
    }
    nav a.item:hover { background: var(--hover); text-decoration: none; }
    nav a.spec {
      display: inline-block;
      margin-top: 1.5rem;
      color: var(--muted);
      font-size: 0.84rem;
    }
    .badge {
      flex: none;
      min-width: 3.1rem;
      padding: 0.05rem 0.35rem;
      border-radius: 0.35rem;
      font-size: 0.68rem;
      font-weight: 650;
      letter-spacing: 0.04em;
      text-align: center;
    }
    .post { color: #1a0d13; background: var(--accent); }
    .get { color: var(--accent); background: transparent; border: 1px solid var(--accent); }
    main { flex: 1; padding: 3.5rem 4.5rem 6rem; max-width: 52rem; }
    h1 { margin: 0 0 0.75rem; font-size: 1.85rem; font-weight: 600; letter-spacing: -0.03em; }
    .lede { margin: 0 0 2rem; max-width: 38rem; color: var(--muted); }
    .facts { margin: 0 0 3.5rem; }
    .facts div { margin: 0 0 1rem; }
    .facts dt { margin: 0 0 0.2rem; color: var(--muted); font-size: 0.78rem; letter-spacing: 0.06em; text-transform: uppercase; }
    .facts dd { margin: 0; }
    .card { margin: 0 0 4.5rem; scroll-margin-top: 2rem; }
    .path { display: flex; align-items: center; gap: 0.7rem; margin: 0 0 0.6rem; }
    h2 { margin: 0; font-size: 1.15rem; font-weight: 600; letter-spacing: -0.02em; }
    .one { margin: 0 0 1.5rem; color: var(--muted); }
    h3 { margin: 0 0 0.7rem; font-size: 0.78rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }
    table { width: 100%; margin: 0 0 1.75rem; border-collapse: collapse; font-size: 0.92rem; }
    th, td { padding: 0.55rem 0.7rem; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }
    th { color: var(--muted); font-size: 0.75rem; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; }
    td.req { color: var(--muted); }
    .ex { background: var(--elev); border: 1px solid var(--line); border-radius: 0.9rem; overflow: hidden; }
    .ex-bar { display: flex; align-items: center; justify-content: space-between; padding: 0.45rem 0.45rem 0.45rem 0.9rem; border-bottom: 1px solid var(--line); }
    .ex-bar span { color: var(--muted); font-size: 0.75rem; letter-spacing: 0.06em; text-transform: uppercase; }
    button.copy {
      padding: 0.28rem 0.7rem;
      border: 1px solid var(--line);
      border-radius: 0.5rem;
      background: var(--bg);
      color: var(--ink);
      font: inherit;
      font-size: 0.8rem;
      cursor: pointer;
    }
    button.copy:hover { border-color: var(--accent); color: var(--accent); }
    pre { margin: 0; padding: 1rem 1.05rem 1.15rem; overflow: auto; font-size: 0.84rem; line-height: 1.55; color: var(--ink); }
    @media (max-width: 800px) {
      .shell { display: block; }
      nav { position: sticky; top: 0; width: auto; height: auto; display: flex; gap: 0.35rem; align-items: center; padding: 0.75rem; border-right: 0; border-bottom: 1px solid var(--line); z-index: 2; }
      .brand, nav a.spec { display: none; }
      nav a.item { margin: 0; white-space: nowrap; }
      main { padding: 2rem 1.15rem 4rem; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <nav aria-label="Endpoints">
      <p class="brand">BerryMind</p>
      <a class="item" href="#chat-completions"><span class="badge post">POST</span>/v1/chat/completions</a>
      <a class="item" href="#api-chat"><span class="badge post">POST</span>/api/chat</a>
      <a class="item" href="#health"><span class="badge get">GET</span>/health</a>
      <a class="item" href="#docs"><span class="badge get">GET</span>/docs</a>
      <a class="spec" href="/openapi.json">openapi.json</a>
    </nav>
    <main>
      <h1>BerryMind API docs</h1>
      <p class="lede">BerryMind is a small chat API running on this Raspberry Pi.</p>
      <dl class="facts">
        <div>
          <dt>Base URL</dt>
          <dd><code id="base">https://rpi-pi4.taild6c87d.ts.net</code></dd>
        </div>
        <div>
          <dt>Auth</dt>
          <dd>Send the key in the <code>Authorization</code> header or the <code>X-API-Key</code> header. The value is <code>__KEY__</code>. <code>POST /api/chat</code> requires it. The page, <code>/health</code>, and <code>/docs</code> do not.</dd>
        </div>
      </dl>

      <section class="card" id="chat-completions">
        <div class="path"><span class="badge post">POST</span><h2>/v1/chat/completions</h2></div>
        <p class="one">One chat completion. No API key.</p>
        <h3>Parameters</h3>
        <table>
          <thead><tr><th>Name</th><th>Type</th><th>Required</th><th>Note</th></tr></thead>
          <tbody>
            <tr><td><code>messages</code></td><td>array</td><td class="req">yes</td><td>Chat turns. Each item has role and content.</td></tr>
            <tr><td><code>stream</code></td><td>boolean</td><td class="req">no</td><td>true returns server-sent events.</td></tr>
            <tr><td><code>model</code></td><td>string</td><td class="req">no</td><td>Flash or Pro. Omitted is Flash.</td></tr>
            <tr><td><code>mode</code></td><td>string</td><td class="req">no</td><td>flash, pro, or auto.</td></tr>
          </tbody>
        </table>
        <h3>Example</h3>
        <div class="ex">
          <div class="ex-bar"><span>Request and response</span><button class="copy" type="button">Copy</button></div>
          <pre>POST /v1/chat/completions
Content-Type: application/json

{"messages":[{"role":"user","content":"Hello"}]}

{"id":"pi-pair","object":"chat.completion","choices":[{"index":0,"message":{"role":"assistant","content":"Hello."},"finish_reason":"stop"}]}</pre>
        </div>
      </section>

      <section class="card" id="api-chat">
        <div class="path"><span class="badge post">POST</span><h2>/api/chat</h2></div>
        <p class="one">One chat turn for another app. Requires the API key.</p>
        <h3>Parameters</h3>
        <table>
          <thead><tr><th>Name</th><th>Type</th><th>Required</th><th>Note</th></tr></thead>
          <tbody>
            <tr><td><code>messages</code></td><td>array</td><td class="req">yes</td><td>Chat turns. Each item has role and content.</td></tr>
            <tr><td><code>mode</code></td><td>string</td><td class="req">no</td><td>flash, low, medium, or high. If mode is omitted, the model is Flash.</td></tr>
            <tr><td><code>stream</code></td><td>boolean</td><td class="req">no</td><td>true returns server-sent events.</td></tr>
          </tbody>
        </table>
        <h3>Example</h3>
        <div class="ex">
          <div class="ex-bar"><span>Request and response</span><button class="copy" type="button">Copy</button></div>
          <pre>POST /api/chat
X-API-Key
Content-Type: application/json

{"messages":[{"role":"user","content":"Hello"}]}

{"model":"flash","choices":[{"index":0,"message":{"role":"assistant","content":"Hello."}}]}</pre>
        </div>
      </section>

      <section class="card" id="health">
        <div class="path"><span class="badge get">GET</span><h2>/health</h2></div>
        <p class="one">Router is answering. No API key.</p>
        <h3>Parameters</h3>
        <table>
          <thead><tr><th>Name</th><th>Type</th><th>Required</th><th>Note</th></tr></thead>
          <tbody>
            <tr><td>—</td><td>—</td><td class="req">—</td><td>No parameters.</td></tr>
          </tbody>
        </table>
        <h3>Example</h3>
        <div class="ex">
          <div class="ex-bar"><span>Request and response</span><button class="copy" type="button">Copy</button></div>
          <pre>GET /health

{"ok":true}</pre>
        </div>
      </section>

      <section class="card" id="docs">
        <div class="path"><span class="badge get">GET</span><h2>/docs</h2></div>
        <p class="one">This page. No API key. <a href="/openapi.json">/openapi.json</a> is the same contract for machines.</p>
        <h3>Parameters</h3>
        <table>
          <thead><tr><th>Name</th><th>Type</th><th>Required</th><th>Note</th></tr></thead>
          <tbody>
            <tr><td>—</td><td>—</td><td class="req">—</td><td>No parameters.</td></tr>
          </tbody>
        </table>
        <h3>Example</h3>
        <div class="ex">
          <div class="ex-bar"><span>Request and response</span><button class="copy" type="button">Copy</button></div>
          <pre>GET /docs

200
text/html</pre>
        </div>
      </section>
    </main>
  </div>
  <script>
    var base = document.getElementById("base");
    if (base && location.protocol.indexOf("http") === 0) base.textContent = location.origin;
    document.querySelectorAll("button.copy").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var pre = btn.parentElement.nextElementSibling;
        var text = pre ? pre.textContent : "";
        var done = function () {
          btn.textContent = "Copied";
          setTimeout(function () { btn.textContent = "Copy"; }, 1200);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(done, function () { fallback(text, done); });
        } else {
          fallback(text, done);
        }
      });
    });
    function fallback(text, done) {
      var area = document.createElement("textarea");
      area.value = text;
      document.body.appendChild(area);
      area.select();
      document.execCommand("copy");
      area.remove();
      done();
    }
  </script>
</body>
</html>
"""
    return page.replace("__KEY__", API_KEY_ENV).encode("utf-8")


class PublicApiRoutes:
    def _api_chat(self) -> None:
        rejected = authorize(self.headers)
        if rejected is not None:
            self._reject_api(*rejected)
            return
        data = self._read_json()
        if data is None or not self._validate_chat(data):
            return
        try:
            self.public_mode = apply_mode(data)
        except ValueError as error:
            self._error(str(error), status=400)
            return
        self._serve_chat(data, json.dumps(data).encode())

    def _api_health(self) -> None:
        rejected = authorize(self.headers)
        if rejected is not None:
            self._reject_api(*rejected)
            return
        body_obj = health_document()
        if self._public():
            body_obj = public_health(body_obj)
        body_obj["public_model"] = FLASH_MODE
        body_obj["default_mode"] = FLASH_MODE
        body_obj["checkpoint"] = flash_checkpoint()
        body = json.dumps(body_obj).encode()
        self.send_response(200)
        self._cors()
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        safe_write(self, body)

    def _openapi(self) -> None:
        body = openapi_bytes()
        self.send_response(200)
        self._cors()
        self.send_header("content-type", "application/json")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        safe_write(self, body)

    def _docs(self) -> None:
        body = swagger_html()
        self.send_response(200)
        self._cors()
        self.send_header("content-type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        safe_write(self, body)

    def _reject_api(self, status: int, message: str) -> None:
        body = json.dumps({"error": message}).encode()
        self.send_response(status)
        self._cors()
        if status == 401:
            self.send_header("WWW-Authenticate", 'Bearer realm="berrymind"')
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        safe_write(self, body)
