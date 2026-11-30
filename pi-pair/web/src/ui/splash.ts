/** First-load mark. Once per tab, and again when the document is reloaded. */

import { SPLASH_KEY } from "../core/storage-keys.ts";

export { SPLASH_KEY };
export const SPLASH_HOLD_MS = 840;

export function shouldPlaySplash(seen: string | null, navType: string): boolean {
  if (navType === "reload") return true;
  return seen !== "1";
}

export function navigationType(): string {
  try {
    const entries = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
    const kind = entries && entries[0] ? entries[0].type : "";
    return kind || "navigate";
  } catch {
    return "navigate";
  }
}

function svgEl<T extends SVGElement>(doc: Document, name: string, attrs: Record<string, string>): T {
  const node = doc.createElementNS("http://www.w3.org/2000/svg", name) as T;
  Object.entries(attrs).forEach(([key, value]) => {
    node.setAttribute(key, value);
  });
  return node;
}

/**
 * Berry cluster. Same geometry as favicon.svg, drawn at the splash size.
 */
export function appendBrandMark(doc: Document, host: HTMLElement): void {
  const svg = svgEl<SVGSVGElement>(doc, "svg", {
    viewBox: "0 0 32 32",
    "aria-hidden": "true",
  });
  svg.appendChild(svgEl(doc, "rect", { width: "32", height: "32", rx: "8", fill: "#0a0a0a" }));
  const dots: Array<[string, string, string, string]> = [
    ["11.5", "13", "3.15", "#d67aa8"],
    ["20.5", "13", "3.15", "#d67aa8"],
    ["11", "20.2", "3.15", "#c45b90"],
    ["20.8", "20.2", "3.15", "#c45b90"],
    ["16", "16.7", "3.25", "#e7b3cc"],
  ];
  for (const [cx, cy, r, fill] of dots) {
    svg.appendChild(svgEl(doc, "circle", { cx, cy, r, fill }));
  }
  host.replaceChildren(svg);
}
