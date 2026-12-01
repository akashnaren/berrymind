import { renderListHtml, rowsFrom } from "../src/render/list.ts";

const rows = [
  {
    name: "Inception <b>",
    note: 'A "thief" & dreams',
    url: "https://en.wikipedia.org/wiki/Inception",
    source: "Wikipedia",
    image: "https://upload.wikimedia.org/wikipedia/en/2/2e/Inception.jpg",
  },
  { name: "Alien", note: "", url: "", source: "", image: "http://127.0.0.1/a.jpg" },
  { name: "Alien", note: "duplicate", url: "javascript:alert(1)", source: "", image: "" },
  { name: "", note: "nameless", url: "", source: "", image: "" },
];

const html = renderListHtml(rows);
const count = (html.match(/class="item-row"/g) || []).length;
if (count !== 2) throw new Error("expected two rows, got " + count);
if (!html.includes('width="56" height="56" loading="lazy"')) throw new Error("fixed lazy image");
if (!html.includes("Inception &lt;b&gt;") || !html.includes("&quot;thief&quot; &amp; dreams")) {
  throw new Error("text was not escaped: " + html);
}
if (html.includes("127.0.0.1") || html.includes("javascript:")) throw new Error("unsafe leaked");
if ((html.match(/<img /g) || []).length !== 1) throw new Error("a row without an image has none");
if (!html.includes('rel="noopener noreferrer"')) throw new Error("link policy missing");

if (renderListHtml([rows[0]]) !== "") throw new Error("one row is not a list");
if (renderListHtml(null) !== "") throw new Error("null should render nothing");
if (rowsFrom(Array.from({ length: 12 }, (_v, i) => ({ name: "n" + i }))).length !== 8) {
  throw new Error("row cap is 8");
}

console.log("ok");
