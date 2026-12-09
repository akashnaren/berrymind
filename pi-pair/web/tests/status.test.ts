import fs from "node:fs";

const html = fs.readFileSync(new URL("../public/index.html", import.meta.url), "utf8");
const css = fs.readFileSync(new URL("../src/styles/main.css", import.meta.url), "utf8");
const page = fs.readFileSync(new URL("../src/ui/status.ts", import.meta.url), "utf8");
const api = html.indexOf('id="apiDocsLink"');
const status = html.indexOf('id="statusLink"');
if (api < 0 || status < api) throw new Error("Status pill is not after the API pill");
const button = html.slice(html.lastIndexOf("<button", status), html.indexOf("</button>", status));
if (!button.includes('class="composer-pill"') || !button.includes('type="button"') || !button.includes(">")) {
  throw new Error("Status is not a composer pill button");
}
if (!button.includes("Status")) throw new Error("Status pill has no label");
if (!html.includes('id="statusLayer"') || !html.includes('aria-modal="true"') || !html.includes('id="statusClose"')) {
  throw new Error("Status view is missing a dialog");
}
const nav = html.slice(html.indexOf('<nav aria-label="BerryMind links">'), html.indexOf("</nav>", api));
if ((nav.match(/<a /g) || []).length !== 2) throw new Error("Status pill replaced a link");
if (!css.includes(".status-layer:not([hidden])") || !css.includes(".composer-pill")) {
  throw new Error("Status view has no styles");
}
if (!page.includes('fetch("/status.json"') || page.includes("setInterval")) {
  throw new Error("Status view does not fetch the snapshot once");
}
if (/10\.0\.0\.|tailscale|11434|hostname/i.test(page)) {
  throw new Error("Status view mentions a private address");
}
