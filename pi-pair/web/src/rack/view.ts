import { Orbit } from "./camera.ts";
import { type Scene, createScene } from "./scene.ts";
import rackCss from "./view.css";

const WHEEL_ZOOM = 0.0011;
const MAX_FRAME_SECONDS = 0.05;
const MAX_PIXEL_RATIO = 2;

type Pointer = { x: number; y: number };

type RackSession = {
  root: HTMLElement;
  canvas: HTMLCanvasElement;
  fallback: HTMLElement;
  closeBtn: HTMLButtonElement;
  scene: Scene | null;
  orbit: Orbit;
  open: boolean;
  raf: number;
  lastFrame: number;
  pointers: Map<number, Pointer>;
  pinch: { span: number; dist: number } | null;
};

let session: RackSession | null = null;
let returnFocus: HTMLElement | null = null;

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className?: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function ensureStyle(): void {
  if (document.getElementById("rackStyle")) return;
  const style = document.createElement("style");
  style.id = "rackStyle";
  style.textContent = rackCss;
  document.head.appendChild(style);
}

function mountGl(view: RackSession): void {
  const gl = view.canvas.getContext("webgl", {
    alpha: false,
    antialias: true,
    depth: true,
    stencil: false,
    powerPreference: "low-power",
  });
  try {
    view.scene = gl ? createScene(gl) : null;
  } catch {
    view.scene = null;
  }
  view.fallback.hidden = view.scene !== null;
}

function paint(view: RackSession): void {
  const gl = view.canvas.getContext("webgl");
  const scene = view.scene;
  if (!gl || !scene || gl.isContextLost()) return;
  const width = view.canvas.clientWidth;
  const height = view.canvas.clientHeight;
  if (width < 2 || height < 2) return;
  const ratio = Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO);
  const pixelWidth = Math.floor(width * ratio);
  const pixelHeight = Math.floor(height * ratio);
  if (view.canvas.width !== pixelWidth || view.canvas.height !== pixelHeight) {
    view.canvas.width = pixelWidth;
    view.canvas.height = pixelHeight;
  }
  gl.viewport(0, 0, pixelWidth, pixelHeight);
  const { viewProj, eye } = view.orbit.frame(width / height);
  scene.draw(viewProj, eye);
}

function frame(view: RackSession, now: number): void {
  view.raf = 0;
  if (!view.open || document.hidden) return;
  const seconds = Math.min((now - view.lastFrame) / 1000, MAX_FRAME_SECONDS);
  view.lastFrame = now;
  const snap = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const moving = view.orbit.step(seconds, snap);
  paint(view);
  if (moving) view.raf = requestAnimationFrame((next) => frame(view, next));
}

function requestDraw(view: RackSession): void {
  if (view.raf || !view.open || document.hidden) return;
  view.lastFrame = performance.now();
  view.raf = requestAnimationFrame((now) => frame(view, now));
}

function spanOf(points: Map<number, Pointer>): number | null {
  const [a, b] = [...points.values()];
  if (!a || !b) return null;
  return Math.hypot(a.x - b.x, a.y - b.y);
}

function onPointerDown(view: RackSession, event: PointerEvent): void {
  view.canvas.setPointerCapture(event.pointerId);
  view.pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  const span = spanOf(view.pointers);
  if (span) view.pinch = { span, dist: view.orbit.distance };
}

function onPointerMove(view: RackSession, event: PointerEvent): void {
  const prev = view.pointers.get(event.pointerId);
  if (!prev) return;
  view.pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  const span = spanOf(view.pointers);
  if (view.pinch && span) {
    view.orbit.setDistance(view.pinch.dist * (view.pinch.span / span));
  } else {
    view.orbit.rotate(event.clientX - prev.x, event.clientY - prev.y);
  }
  requestDraw(view);
}

function onPointerUp(view: RackSession, event: PointerEvent): void {
  view.pointers.delete(event.pointerId);
  if (view.pointers.size < 2) view.pinch = null;
  if (view.canvas.hasPointerCapture(event.pointerId)) view.canvas.releasePointerCapture(event.pointerId);
}

function onWheel(view: RackSession, event: WheelEvent): void {
  event.preventDefault();
  const line = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? window.innerHeight : 1;
  view.orbit.zoomBy(Math.exp(event.deltaY * line * WHEEL_ZOOM));
  requestDraw(view);
}

function onEscape(event: KeyboardEvent): void {
  if (event.key !== "Escape" || !session?.open) return;
  event.preventDefault();
  event.stopPropagation();
  closeRack();
}

function setBackgroundInert(inert: boolean): void {
  const app = document.querySelector(".app");
  if (app instanceof HTMLElement) app.inert = inert;
}

function markButton(open: boolean): void {
  const button = document.getElementById("rackLink");
  if (button) button.setAttribute("aria-expanded", open ? "true" : "false");
}

function createSession(): RackSession {
  ensureStyle();
  const root = el("div", "rack-view");
  root.id = "rackView";
  root.hidden = true;
  root.setAttribute("role", "dialog");
  root.setAttribute("aria-modal", "true");
  root.setAttribute("aria-label", "Raspberry Pi rack");
  const canvas = el("canvas");
  canvas.width = 2;
  canvas.height = 2;
  const fallback = el("p", "rack-fallback", "WebGL is unavailable in this browser, so the rack cannot be shown.");
  fallback.hidden = true;
  const bar = el("div", "rack-bar");
  const title = el("p", "rack-title", "Raspberry Pi rack");
  const actions = el("div", "rack-actions");
  const reset = el("button", "rack-btn", "Reset view");
  reset.type = "button";
  const closeBtn = el("button", "rack-btn rack-close", "×");
  closeBtn.type = "button";
  closeBtn.setAttribute("aria-label", "Close rack");
  actions.append(reset, closeBtn);
  bar.append(title, actions);
  const hint = el("p", "rack-hint", "Drag to orbit · scroll or pinch to zoom");
  root.append(canvas, fallback, bar, hint);
  document.body.append(root);
  const view: RackSession = {
    root,
    canvas,
    fallback,
    closeBtn,
    scene: null,
    orbit: new Orbit(),
    open: false,
    raf: 0,
    lastFrame: 0,
    pointers: new Map(),
    pinch: null,
  };
  canvas.addEventListener("pointerdown", (event) => onPointerDown(view, event));
  canvas.addEventListener("pointermove", (event) => onPointerMove(view, event));
  canvas.addEventListener("pointerup", (event) => onPointerUp(view, event));
  canvas.addEventListener("pointercancel", (event) => onPointerUp(view, event));
  canvas.addEventListener("wheel", (event) => onWheel(view, event), { passive: false });
  canvas.addEventListener("webglcontextlost", (event) => {
    event.preventDefault();
    view.scene = null;
    view.fallback.hidden = false;
  });
  canvas.addEventListener("webglcontextrestored", () => {
    mountGl(view);
    requestDraw(view);
  });
  reset.addEventListener("click", () => {
    view.orbit.reset();
    requestDraw(view);
  });
  closeBtn.addEventListener("click", () => closeRack());
  new ResizeObserver(() => requestDraw(view)).observe(root);
  document.addEventListener("visibilitychange", () => requestDraw(view));
  mountGl(view);
  return view;
}

function openRack(): void {
  const view = session ?? createSession();
  session = view;
  if (view.open) return;
  returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  view.open = true;
  view.root.hidden = false;
  setBackgroundInert(true);
  markButton(true);
  document.addEventListener("keydown", onEscape, true);
  view.closeBtn.focus();
  requestDraw(view);
}

function closeRack(): void {
  const view = session;
  if (!view?.open) return;
  view.open = false;
  if (view.raf) cancelAnimationFrame(view.raf);
  view.raf = 0;
  view.pointers.clear();
  view.pinch = null;
  view.root.hidden = true;
  document.removeEventListener("keydown", onEscape, true);
  setBackgroundInert(false);
  markButton(false);
  const back = returnFocus ?? document.getElementById("rackLink");
  returnFocus = null;
  if (back instanceof HTMLElement) back.focus();
}

export function toggleRack(): void {
  if (session?.open) closeRack();
  else openRack();
}
