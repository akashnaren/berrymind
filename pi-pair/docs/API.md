# BerryMind API

BerryMind is a small chat API running on this Raspberry Pi.

Base URL: `https://rpi-pi4.taild6c87d.ts.net`

Auth: `Authorization: Bearer` or `X-API-Key`. The value is `PI_GPT_API_KEY`. `POST /api/chat` requires it. The page, `/health`, and `/docs` do not.

Machine-readable contract: [`/openapi.json`](/openapi.json).

## POST /v1/chat/completions

One chat completion. No API key.

| Name | Type | Required | Note |
| --- | --- | --- | --- |
| messages | array | yes | Chat turns. Each item has role and content. |
| stream | boolean | no | true returns server-sent events. |
| model | string | no | Flash or Pro. Omitted is Flash. |
| mode | string | no | flash, pro, or auto. |

```http
POST /v1/chat/completions
Content-Type: application/json

{"messages":[{"role":"user","content":"Hello"}]}
```

```json
{"id":"pi-pair","object":"chat.completion","choices":[{"index":0,"message":{"role":"assistant","content":"Hello."},"finish_reason":"stop"}]}
```

## POST /api/chat

One chat turn for another app. Requires the API key.

| Name | Type | Required | Note |
| --- | --- | --- | --- |
| messages | array | yes | Chat turns. Each item has role and content. |
| mode | string | no | flash, low, medium, or high. If `mode` is omitted, the model is Flash. |
| stream | boolean | no | true returns server-sent events. |

```http
POST /api/chat
X-API-Key
Content-Type: application/json

{"messages":[{"role":"user","content":"Hello"}]}
```

```json
{"model":"flash","choices":[{"index":0,"message":{"role":"assistant","content":"Hello."}}]}
```

## GET /health

Router is answering. No API key. No parameters.

```http
GET /health
```

```json
{"ok":true}
```

## GET /docs

This page. No API key. No parameters.

```http
GET /docs
```

```http
200
text/html
```
