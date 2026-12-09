import fs from "node:fs";

const page = fs.readFileSync(new URL("../src/ui/status.ts", import.meta.url), "utf8");
const rack = fs.readFileSync(new URL("../src/rack/view.ts", import.meta.url), "utf8");
const html = fs.readFileSync(new URL("../public/index.html", import.meta.url), "utf8");
for (const label of ["Raspberry Pi 2 Board", "Raspberry Pi 3 Board", "Raspberry Pi 4 Board"]) {
  if (!page.includes(label)) throw new Error("Missing board label " + label);
}
if (/Latest rest|No rest has been recorded/.test(page)) throw new Error("Rest section is back");
if (rack.includes("Raspberry Pi rack") || !rack.includes("Raspberry Pi Rack")) {
  throw new Error("Rack title casing is wrong");
}
if (!html.includes('<script src="/static/status.js"></script>')) throw new Error("status.js is not loaded");
