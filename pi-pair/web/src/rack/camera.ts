import { CENTER } from "./model.ts";
import type { Vec3 } from "./mesh.ts";

export type Pose = { yaw: number; pitch: number; dist: number };

const HOME: Pose = { yaw: -0.94, pitch: 0.22, dist: 0.5 };
const MIN_PITCH = 0.02;
const SPIN_RATE = 0.28;
const MAX_PITCH = 1.5;
const MIN_DIST = 0.2;
const MAX_DIST = 1.2;
const TURN_PER_PIXEL = 0.007;
const SETTLE_RATE = 14;
const EPSILON = { angle: 1e-4, dist: 1e-5 };

function perspective(tanHalfY: number, aspect: number, near: number, far: number): Float32Array {
  const f = 1 / tanHalfY;
  const nf = 1 / (near - far);
  const out = new Float32Array(16);
  out[0] = f / aspect;
  out[5] = f;
  out[10] = (far + near) * nf;
  out[11] = -1;
  out[14] = 2 * far * near * nf;
  return out;
}

function lookAt(eye: Vec3, target: Vec3): Float32Array {
  const zx = eye[0] - target[0];
  const zy = eye[1] - target[1];
  const zz = eye[2] - target[2];
  const zl = Math.hypot(zx, zy, zz) || 1;
  const z0 = zx / zl;
  const z1 = zy / zl;
  const z2 = zz / zl;
  const xl = Math.hypot(z2, z0) || 1;
  const x0 = z2 / xl;
  const x2 = -z0 / xl;
  const y0 = z1 * x2;
  const y1 = z2 * x0 - z0 * x2;
  const y2 = -z1 * x0;
  const out = new Float32Array(16);
  out[0] = x0;
  out[1] = y0;
  out[2] = z0;
  out[5] = y1;
  out[6] = z1;
  out[8] = x2;
  out[9] = y2;
  out[10] = z2;
  out[12] = -(x0 * eye[0] + x2 * eye[2]);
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

/** Orbit camera. Input moves the target pose and the shown pose eases toward it. */
export class Orbit {
  private readonly target: Pose = { ...HOME };
  private readonly shown: Pose = { ...HOME };
  private spinning = true;

  get distance(): number {
    return this.target.dist;
  }

  rotate(dx: number, dy: number): void {
    this.spinning = false;
    this.target.yaw -= dx * TURN_PER_PIXEL;
    this.target.pitch = Math.min(MAX_PITCH, Math.max(MIN_PITCH, this.target.pitch - dy * TURN_PER_PIXEL));
  }

  setDistance(dist: number): void {
    this.spinning = false;
    this.target.dist = Math.min(MAX_DIST, Math.max(MIN_DIST, dist));
  }

  zoomBy(factor: number): void {
    this.setDistance(this.target.dist * factor);
  }

  reset(): void {
    this.spinning = false;
    Object.assign(this.target, HOME);
    this.target.yaw = HOME.yaw + Math.round((this.shown.yaw - HOME.yaw) / (2 * Math.PI)) * 2 * Math.PI;
  }

  /** Advances the eased pose. Returns true while it is still moving. */
  step(seconds: number, snap: boolean): boolean {
    if (this.spinning && !snap) this.target.yaw += SPIN_RATE * seconds;
    const ease = snap ? 1 : 1 - Math.exp(-seconds * SETTLE_RATE);
    let moving = this.spinning && !snap;
    for (const key of ["yaw", "pitch", "dist"] as const) {
      const gap = this.target[key] - this.shown[key];
      const limit = key === "dist" ? EPSILON.dist : EPSILON.angle;
      if (Math.abs(gap) < limit) {
        this.shown[key] = this.target[key];
        continue;
      }
      this.shown[key] += gap * ease;
      moving = true;
    }
    return moving;
  }

  frame(aspect: number): { viewProj: Float32Array; eye: Vec3 } {
    const { yaw, pitch, dist } = this.shown;
    const cp = Math.cos(pitch);
    const eye: Vec3 = [
      CENTER[0] + dist * cp * Math.sin(yaw),
      CENTER[1] + dist * Math.sin(pitch),
      CENTER[2] + dist * cp * Math.cos(yaw),
    ];
    const tanHalfY = 0.38 * Math.max(1, 0.8 / aspect);
    return { viewProj: multiply(perspective(tanHalfY, aspect, 0.05, 20), lookAt(eye, CENTER)), eye };
  }
}
