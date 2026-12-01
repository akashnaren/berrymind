/** Rows for an answer that listed things: thumbnail, name, note, source. See docs/IMAGES.md. */
export interface ListRow {
  name: string;
  note: string;
  url: string;
  source: string;
  image: string;
}

const MAX_ROWS = 8;

function clip(value: unknown, limit: number): string {
  return String(value ?? "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, limit);
}

function esc(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function https(value: unknown): string {
  let url: URL;
  try {
    url = new URL(String(value ?? ""));
  } catch {
    return "";
  }
  const host = url.hostname.toLowerCase();
  const named = host.includes(".") && !/^[\d.]+$/.test(host) && !host.endsWith(".local");
  return url.protocol === "https:" && !url.username && !url.password && named ? url.toString() : "";
}

export function rowsFrom(raw: unknown): ListRow[] {
  if (!Array.isArray(raw)) return [];
  const rows: ListRow[] = [];
  for (const item of raw) {
    const row = (item || {}) as Record<string, unknown>;
    const name = clip(row.name, 100);
    if (!name || rows.some((have) => have.name === name)) continue;
    rows.push({
      name,
      note: clip(row.note, 160),
      url: https(row.url),
      source: clip(row.source, 40),
      image: https(row.image),
    });
    if (rows.length >= MAX_ROWS) break;
  }
  return rows;
}

export function renderListHtml(raw: unknown): string {
  const rows = rowsFrom(raw);
  if (rows.length < 2) return "";
  const items = rows.map((row) => {
    const thumb = row.image
      ? `<img src="${esc(row.image)}" alt="" width="56" height="56" loading="lazy" decoding="async" referrerpolicy="no-referrer">`
      : "";
    const name = row.url
      ? `<a class="item-name" href="${esc(row.url)}" target="_blank" rel="noopener noreferrer">${esc(row.name)}</a>`
      : `<span class="item-name">${esc(row.name)}</span>`;
    const note = row.note ? `<span class="item-note">${esc(row.note)}</span>` : "";
    const source = row.source && row.url ? `<span class="item-source">${esc(row.source)}</span>` : "";
    return `<li class="item-row"><span class="item-thumb">${thumb}</span><span class="item-copy">${name}${note}${source}</span></li>`;
  });
  return `<ul class="item-list" aria-label="Items">${items.join("")}</ul>`;
}

export function revealList(parent: HTMLElement, raw: unknown): void {
  const html = renderListHtml(raw);
  if (!html || !parent.isConnected || parent.querySelector(".item-list")) return;
  const holder = document.createElement("div");
  holder.innerHTML = html;
  const list = holder.firstElementChild as HTMLElement;
  list.querySelectorAll(".item-thumb img").forEach((img) => {
    img.addEventListener("error", () => img.remove());
  });
  const body = Array.from(parent.children).find((child) => child.classList.contains("body"));
  if (body) body.insertAdjacentElement("afterend", list);
  else parent.appendChild(list);
}
