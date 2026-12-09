import rackCss from "./view.css";
import { buildRack } from "./model.ts";

const HOME = { yaw: -0.58, pitch: 0.3, dist: 0.42 };
const TARGET = [0.012, 0.07, 0.04] as const;
const LIGHT = [0.28, 0.86, 0.42] as const;
const CLEAR: [number, number, number] = [0.89, 0.88, 0.85];

const VERT = `
attribute vec3 aPos;
attribute vec3 aNrm;
attribute vec3 aCol;
uniform mat4 uViewProj;
varying vec3 vNrm;
varying vec3 vCol;
varying vec3 vWorld;
void main() {
  vWorld = aPos;
  vNrm = aNrm;
  vCol = aCol;
  gl_Position = uViewProj * vec4(aPos, 1.0);
}
`;

const FRAG = `
precision mediump float;
varying vec3 vNrm;
varying vec3 vCol;
varying vec3 vWorld;
uniform vec3 uLight;
uniform vec3 uEye;
void main() {
  vec3 n = normalize(vNrm);
  vec3 l = normalize(uLight);
  float ndl = dot(n, l);
  float wrap = clamp(ndl * 0.45 + 0.55, 0.0, 1.0);
  float diff = clamp(ndl, 0.0, 1.0);
  vec3 viewDir = normalize(uEye - vWorld);
  float spec = pow(clamp(dot(n, normalize(l + viewDir)), 0.0, 1.0), 28.0);
  vec3 color = vCol * (vec3(0.20, 0.21, 0.23) + wrap * 0.64) + vCol * diff * 0.16 + vec3(spec * 0.07);
  gl_FragColor = vec4(color, 1.0);
}
`;

type Gl = WebGLRenderingContext;

type Pointer = { x: number; y: number };

type RackSession = {
  root: HTMLElement;
  canvas: HTMLCanvasElement;
  fallback: HTMLElement;
  closeBtn: HTMLButtonElement;
  gl: Gl | null;
  program: WebGLProgram | null;
  indexCount: number;
  yaw: number;
  pitch: number;
  dist: number;
  open: boolean;
  raf: number;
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

function compile(gl: Gl, type: number, source: string): WebGLShader {
  const shader = gl.createShader(type);
  if (!shader) throw new Error("shader");
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    throw new Error("shader");
  }
  return shader;
}

function linkProgram(gl: Gl): WebGLProgram {
  const program = gl.createProgram();
  if (!program) throw new Error("program");
  gl.attachShader(program, compile(gl, gl.VERTEX_SHADER, VERT));
  gl.attachShader(program, compile(gl, gl.FRAGMENT_SHADER, FRAG));
  gl.bindAttribLocation(program, 0, "aPos");
  gl.bindAttribLocation(program, 1, "aNrm");
  gl.bindAttribLocation(program, 2, "aCol");
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    throw new Error("program");
  }
  return program;
}

function uploadMesh(gl: Gl, program: WebGLProgram): number {
  const mesh = buildRack();
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, mesh.data, gl.STATIC_DRAW);
  const stride = 9 * 4;
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 3, gl.FLOAT, false, stride, 0);
  gl.enableVertexAttribArray(1);
  gl.vertexAttribPointer(1, 3, gl.FLOAT, false, stride, 12);
  gl.enableVertexAttribArray(2);
  gl.vertexAttribPointer(2, 3, gl.FLOAT, false, stride, 24);
  const indices = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indices);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.indices, gl.STATIC_DRAW);
  const light = gl.getUniformLocation(program, "uLight");
  gl.useProgram(program);
  gl.uniform3fv(light, LIGHT);
  return mesh.indices.length;
}

function mountGl(view: RackSession): void {
  const gl = view.canvas.getContext("webgl", {
    alpha: false,
    antialias: true,
    depth: true,
    stencil: false,
    powerPreference: "low-power",
  });
  if (!gl) {
    view.gl = null;
    view.fallback.hidden = false;
    return;
  }
  try {
    const program = linkProgram(gl);
    view.program = program;
    view.indexCount = uploadMesh(gl, program);
    view.gl = gl;
    view.fallback.hidden = true;
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(CLEAR[0], CLEAR[1], CLEAR[2], 1);
  } catch {
    view.gl = null;
    view.fallback.hidden = false;
  }
}

function perspective(fov: number, aspect: number, near: number, far: number): Float32Array {
  const f = 1 / Math.tan(fov / 2);
  const nf = 1 / (near - far);
  const out = new Float32Array(16);
  out[0] = f / aspect;
  out[5] = f;
  out[10] = (far + near) * nf;
  out[11] = -1;
  out[14] = 2 * far * near * nf;
  return out;
}

function lookAt(eye: readonly [number, number, number], target: readonly [number, number, number]): Float32Array {
  const zx = eye[0] - target[0];
  const zy = eye[1] - target[1];
  const zz = eye[2] - target[2];
  const zl = Math.hypot(zx, zy, zz) || 1;
  const z0 = zx / zl;
  const z1 = zy / zl;
  const z2 = zz / zl;
  const xx = z2;
  const xy = 0;
  const xz = -z0;
  const xl = Math.hypot(xx, xy, xz) || 1;
  const x0 = xx / xl;
  const x1 = xy / xl;
  const x2 = xz / xl;
  const y0 = z1 * x2 - z2 * x1;
  const y1 = z2 * x0 - z0 * x2;
  const y2 = z0 * x1 - z1 * x0;
  const out = new Float32Array(16);
  out[0] = x0;
  out[1] = y0;
  out[2] = z0;
  out[4] = x1;
  out[5] = y1;
  out[6] = z1;
  out[8] = x2;
  out[9] = y2;
  out[10] = z2;
  out[12] = -(x0 * eye[0] + x1 * eye[1] + x2 * eye[2]);
  out[13] = -(y0 * eye[0] + y1 * eye[1] + y2 * eye[2]);
  out[14] = -(z0 * eye[0] + z1 * eye[1] + z2 * eye[2]);
  out[15] = 1;
  return out;
}

function multiply(a: Float32Array, b: Float32Array): Float32Array {
  const out = new Float32Array(16);
  for (let col = 0; col < 4; col += 1) {
    for (let row = 0; row < 4; row += 1) {
      out[col * 4 + row] =
        (a[row] ?? 0) * (b[col * 4] ?? 0) +
        (a[4 + row] ?? 0) * (b[col * 4 + 1] ?? 0) +
        (a[8 + row] ?? 0) * (b[col * 4 + 2] ?? 0) +
        (a[12 + row] ?? 0) * (b[col * 4 + 3] ?? 0);
    }
  }
  return out;
}

function eyeOf(view: RackSession): [number, number, number] {
  const cp = Math.cos(view.pitch);
  return [
    TARGET[0] + view.dist * cp * Math.sin(view.yaw),
    TARGET[1] + view.dist * Math.sin(view.pitch),
    TARGET[2] + view.dist * cp * Math.cos(view.yaw),
  ];
}

function draw(view: RackSession): void {
  const gl = view.gl;
  const program = view.program;
  if (!view.open || !gl || !program || document.hidden) return;
  if (gl.isContextLost()) return;
  const width = view.canvas.clientWidth;
  const height = view.canvas.clientHeight;
  if (width < 2 || height < 2) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const pw = Math.floor(width * dpr);
  const ph = Math.floor(height * dpr);
  if (view.canvas.width !== pw || view.canvas.height !== ph) {
    view.canvas.width = pw;
    view.canvas.height = ph;
  }
  gl.viewport(0, 0, pw, ph);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  const eye = eyeOf(view);
  const aspect = width / height;
  const fovY = 2 * Math.atan(Math.tan(0.39) / Math.max(aspect, 0.2));
  const viewProj = multiply(perspective(fovY, aspect, 0.02, 20), lookAt(eye, TARGET));
  gl.useProgram(program);
  const uView = gl.getUniformLocation(program, "uViewProj");
  const uEye = gl.getUniformLocation(program, "uEye");
  gl.uniformMatrix4fv(uView, false, viewProj);
  gl.uniform3fv(uEye, eye);
  gl.drawElements(gl.TRIANGLES, view.indexCount, gl.UNSIGNED_SHORT, 0);
}

function requestDraw(view: RackSession): void {
  if (view.raf || !view.open || document.hidden) return;
  view.raf = requestAnimationFrame(() => {
    view.raf = 0;
    draw(view);
  });
}

function clampPitch(value: number): number {
  return Math.min(1.28, Math.max(-0.25, value));
}

function clampDist(value: number): number {
  return Math.min(1.7, Math.max(0.18, value));
}

function spanOf(points: Map<number, Pointer>): number | null {
  if (points.size < 2) return null;
  const pair = [...points.values()];
  const a = pair[0];
  const b = pair[1];
  if (!a || !b) return null;
  return Math.hypot(a.x - b.x, a.y - b.y);
}

function onPointerDown(view: RackSession, event: PointerEvent): void {
  view.canvas.setPointerCapture(event.pointerId);
  view.pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  const span = spanOf(view.pointers);
  if (view.pointers.size >= 2 && span) view.pinch = { span, dist: view.dist };
}

function onPointerMove(view: RackSession, event: PointerEvent): void {
  const prev = view.pointers.get(event.pointerId);
  if (!prev) return;
  view.pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  if (view.pointers.size >= 2 && view.pinch) {
    const span = spanOf(view.pointers);
    if (span && view.pinch.span > 0) view.dist = clampDist(view.pinch.dist * (view.pinch.span / span));
    requestDraw(view);
    return;
  }
  const dx = event.clientX - prev.x;
  const dy = event.clientY - prev.y;
  view.yaw -= dx * 0.007;
  view.pitch = clampPitch(view.pitch - dy * 0.007);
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
  view.dist = clampDist(view.dist * Math.exp(event.deltaY * line * 0.0011));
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
  if (!(button instanceof HTMLButtonElement)) return;
  button.setAttribute("aria-expanded", open ? "true" : "false");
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
    gl: null,
    program: null,
    indexCount: 0,
    yaw: HOME.yaw,
    pitch: HOME.pitch,
    dist: HOME.dist,
    open: false,
    raf: 0,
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
    view.gl = null;
    view.fallback.hidden = false;
  });
  canvas.addEventListener("webglcontextrestored", () => {
    mountGl(view);
    requestDraw(view);
  });
  reset.addEventListener("click", () => {
    view.yaw = HOME.yaw;
    view.pitch = HOME.pitch;
    view.dist = HOME.dist;
    requestDraw(view);
  });
  closeBtn.addEventListener("click", () => closeRack());
  const observer = new ResizeObserver(() => requestDraw(view));
  observer.observe(root);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) requestDraw(view);
  });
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
