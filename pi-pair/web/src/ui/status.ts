import { el } from "../core/dom";

type RestSource = "recorded" | "schedule";

const CLOCKS = {
  "20:00": "8:00 PM",
  "07:00": "7:00 AM",
} as const;

let lastFocus: HTMLElement | null = null;
let request = 0;

export function isStatusOpen(): boolean {
  return document.getElementById("statusLayer")?.classList.contains("open") === true;
}

export function toggleStatus(): void {
  if (isStatusOpen()) closeStatus();
  else openStatus();
}

export function openStatus(): void {
  const layer = document.getElementById("statusLayer");
  const button = document.getElementById("statusLink");
  if (!layer || !button) return;
  lastFocus = document.activeElement instanceof HTMLElement ? document.activeElement : button;
  layer.hidden = false;
  layer.classList.add("open");
  layer.setAttribute("aria-hidden", "false");
  button.setAttribute("aria-expanded", "true");
  document.getElementById("statusClose")?.focus();
  void loadStatus();
}

export function closeStatus(): void {
  const layer = document.getElementById("statusLayer");
  const button = document.getElementById("statusLink");
  if (!layer) return;
  layer.classList.remove("open");
  layer.hidden = true;
  layer.setAttribute("aria-hidden", "true");
  button?.setAttribute("aria-expanded", "false");
  const back = lastFocus && document.contains(lastFocus) ? lastFocus : button;
  back?.focus();
}

function loadStatus(): Promise<void> {
  const mine = ++request;
  const body = document.getElementById("statusBody");
  if (!body) return Promise.resolve();
  body.replaceChildren(el("p", "status-note", "Checking status…"));
  return fetch("/status.json", { method: "GET", cache: "no-store" })
    .then((response) => {
      if (!response.ok) throw new Error("status");
      return response.json() as Promise<unknown>;
    })
    .then((payload) => {
      if (mine !== request || !isStatusOpen()) return;
      paintStatus(body, payload);
    })
    .catch(() => {
      if (mine !== request || !isStatusOpen()) return;
      body.replaceChildren(el("p", "status-note", "Status is not available right now."));
    });
}

function paintStatus(body: HTMLElement, payload: unknown): void {
  if (!payload || typeof payload !== "object") {
    body.replaceChildren(el("p", "status-note", "Status is not available right now."));
    return;
  }
  const data = payload as Record<string, unknown>;
  const blocks: HTMLElement[] = [scheduleBlock(data), restBlock(data)];
  const boards = Array.isArray(data.boards) ? data.boards : [];
  const list = document.createElement("ul");
  list.className = "status-boards";
  boards.forEach((item) => {
    const row = boardRow(item);
    if (row) list.append(row);
  });
  if (list.childElementCount) blocks.push(list);
  else blocks.push(el("p", "status-note", "No board report yet."));
  const updated = typeof data.updated_at === "string" ? data.updated_at : null;
  if (updated) blocks.push(el("p", "status-foot", "Last update " + formatWhen(updated)));
  body.replaceChildren(...blocks);
}

function scheduleBlock(data: Record<string, unknown>): HTMLElement {
  const schedule = data.schedule;
  const from = clockLabel(field(schedule, "from"));
  const to = clockLabel(field(schedule, "to"));
  const box = el("div", "status-schedule");
  box.append(el("span", "status-k", "Scheduled rest"));
  box.append(el("p", "status-v", from && to ? from + " – " + to + " PT" : "8:00 PM – 7:00 AM PT"));
  return box;
}

function restBlock(data: Record<string, unknown>): HTMLElement {
  const rest = data.rest;
  const source = restSource(field(rest, "source"));
  const start = typeof field(rest, "start") === "string" ? String(field(rest, "start")) : "";
  const endValue = field(rest, "end");
  const end = typeof endValue === "string" ? endValue : "";
  const box = el("div", "status-rest-copy");
  box.append(el("span", "status-k", heading(source)));
  box.append(el("p", "status-v", restCopy(source, start, end)));
  return box;
}

function heading(source: RestSource): string {
  switch (source) {
    case "recorded":
      return "Latest rest";
    case "schedule":
      return "Latest rest";
    default: {
      const neverSource: never = source;
      return neverSource;
    }
  }
}

function restCopy(source: RestSource, start: string, end: string): string {
  switch (source) {
    case "schedule":
      return "No rest has been recorded yet.";
    case "recorded":
      if (!start) return "No rest has been recorded yet.";
      if (!end) return "Started " + formatWhen(start) + ". Wake time is not recorded yet.";
      return "Started " + formatWhen(start) + ". Ended " + formatWhen(end) + ".";
    default: {
      const neverSource: never = source;
      return neverSource;
    }
  }
}

function boardRow(item: unknown): HTMLLIElement | null {
  if (!item || typeof item !== "object") return null;
  const board = item as Record<string, unknown>;
  if (typeof board.name !== "string" || !board.name) return null;
  const row = document.createElement("li");
  row.className = "status-board";
  const title = document.createElement("h3");
  title.textContent = board.name;
  const state = el("p", "status-line");
  const boardState = el("span", "status-state " + stateClass(board.up), flag(board.up, "Up", "Down"));
  const services = el("span", "status-state " + stateClass(board.services_ok), "Services " + flag(board.services_ok, "up", "down"));
  state.append(boardState, document.createTextNode(" · "), services);
  const facts = el("p", "status-facts", formatTemp(board.temp_c) + " · " + formatDisk(board.disk_pct));
  row.append(title, state, facts);
  const updated = typeof board.updated_at === "string" ? board.updated_at : "";
  if (updated) row.append(el("p", "status-when", "Updated " + formatWhen(updated)));
  return row;
}

function stateClass(value: unknown): string {
  if (value === true) return "up";
  if (value === false) return "down";
  return "unknown";
}

function flag(value: unknown, yes: string, no: string): string {
  if (value === true) return yes;
  if (value === false) return no;
  return "Unknown";
}

function formatTemp(value: unknown): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "Temperature unavailable";
  return value.toFixed(1) + "°C";
}

function formatDisk(value: unknown): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "Disk unavailable";
  return "Disk " + Math.round(value) + "%";
}

function formatWhen(iso: string | null): string {
  if (!iso) return "not recorded";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "not recorded";
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "America/Los_Angeles",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(date);
}

function clockLabel(value: unknown): string {
  if (value === "20:00" || value === "07:00") return CLOCKS[value];
  return "";
}

function restSource(value: unknown): RestSource {
  if (value === "recorded" || value === "schedule") return value;
  return "schedule";
}

function field(value: unknown, key: string): unknown {
  if (!value || typeof value !== "object") return undefined;
  return (value as Record<string, unknown>)[key];
}

const statusLayer = document.getElementById("statusLayer");
if (statusLayer) {
  statusLayer.addEventListener("keydown", (event) => {
    if (event.key !== "Tab") return;
    const items = focusable(statusLayer);
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    if (event.shiftKey && (active === first || !statusLayer.contains(active))) {
      event.preventDefault();
      last.focus();
      return;
    }
    if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  });
}

function focusable(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>("button, [href], input, select, textarea")).filter(
    (node) => !node.hasAttribute("disabled") && node.tabIndex !== -1,
  );
}
