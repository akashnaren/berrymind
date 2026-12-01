# Image cards

After a turn finishes, the page may ask `POST /v1/images` with the question, the answer, and the search sources. pi4 forwards that call to pi2 (pi3 only if pi2 is down). The reply field is `pi_images`. A missing field, an empty list, or a failed lookup leaves the text answer as it was. Nothing is added to the chat stream, the prompt, or memory.

Cards are chosen from structure, not from a list of subjects:

1. English Wikipedia links already present in the turn's sources. The link is parsed for a title and is never fetched.
2. List-item heads and bold spans in the answer, after fenced blocks are ignored.
3. One Wikipedia search of the question, only when the first two find nothing.

A card is kept only when the summary is a standard article, the lead photo is a JPEG or WebP on `upload.wikimedia.org` (PNG only when `PI_PAIR_IMAGE_PNG=1`), and the normalized title matches the candidate. There is no subject-word list and no query rewrite. At most four cards are returned.

No embedding model is loaded for this feature.

## `pi_images`

The array is the JSON body of `POST /v1/images`. It is not copied onto chat chunks. The browser loads the image bytes from Wikimedia. The Pis do not proxy them.

| Field | Required | Meaning |
| --- | --- | --- |
| `url` | yes | Image URL on `upload.wikimedia.org` or `thumb.wikimedia.org`. Path ends in `.jpg`, `.jpeg`, or `.webp` (`.png` only behind the knob) and must not contain `.svg`. `http` or `https`, port 80 or 443 only. |
| `alt` | yes | Accessible name. |
| `title` | yes | Card heading. |
| `caption` | no | Short line under the heading. |
| `source` | no | `https` page on `wikipedia.org` that the card links to. |
| `width` | no | Positive pixel width from the source metadata, at most 8000. |
| `height` | no | Positive pixel height from the source metadata, at most 8000. |

Anything else is dropped: private addresses, carrier-grade NAT, `localhost`, other hosts, `javascript:` and `data:` URLs, SVG files, and a card with no title. The page removes a card if the image request fails. When the last card fails, the strip goes away and the text reply stays.

Outbound fetches from pi2 go only to `https://en.wikipedia.org/w/api.php` and `https://en.wikipedia.org/api/rest_v1/page/summary/`, URLs the node builds itself. Redirects are not followed automatically. The body cap is 200 KB.

`/v1/images` rejects a body over 8 KB with 413, and a question, answer, or source list over its cap with 400. Extra calls from one client return an empty list. The route does not take the decode slot.

If a `Content-Security-Policy` is added later, `img-src` must allow `https://upload.wikimedia.org` and `https://thumb.wikimedia.org`.

```json
{
  "pi_images": [
    {
      "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a8/Tour_Eiffel_Wikimedia_Commons.jpg/320px-Tour_Eiffel_Wikimedia_Commons.jpg",
      "alt": "Eiffel Tower. Wrought-iron lattice tower in Paris",
      "title": "Eiffel Tower",
      "caption": "Wrought-iron lattice tower in Paris",
      "source": "https://en.wikipedia.org/wiki/Eiffel_Tower",
      "width": 320,
      "height": 480
    }
  ]
}
```

## `pi_list`

When the answer lists two or more things, `/v1/images` also returns `pi_list` and `pi_images` is empty, so the photo strip and the rows never show together. Each row is `{name, note, url, source, image}`; every field but `name` may be empty.

The worker (`pair/search/cards.py`) takes the names from the answer's bullet lines or a colon list, asks each provider that has a `lookup` (the registry decides, today `wikipedia`) for the page, the note and a thumbnail, and for a row with no picture reads `og:image` from the page the search cited for that name. Work is parallel and bounded by one 3.5 s deadline. If fewer than two rows have a picture the list is dropped and the text stands alone. At most eight rows.

Links and images must be `https` URLs on a named public host; anything else is blanked on pi4 before it is sent. The page draws a 56 by 56 box for every row, so a late or failed image never moves the layout; a failed image leaves the empty box. Thumbnails are the sources' own URLs and the Pis do not proxy them. If a `Content-Security-Policy` is added later, `img-src` must allow `https:`.

```json
{"pi_list": [{"name": "Mount Everest", "note": "Earth's highest mountain", "url": "https://en.wikipedia.org/wiki/Mount_Everest", "source": "Wikipedia", "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e7/Everest_North_Face_toward_Base_Camp_Tibet_Luca_Galuzzi_2006.jpg/330px-Everest_North_Face_toward_Base_Camp_Tibet_Luca_Galuzzi_2006.jpg"}]}
```
