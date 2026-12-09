export type Rgb = readonly [number, number, number];
export type Vec3 = readonly [number, number, number];

export type Frame = {
  origin: Vec3;
  x: Vec3;
  y: Vec3;
  z: Vec3;
};

export function cross(a: Vec3, b: Vec3): Vec3 {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}

export function normalize(v: Vec3): Vec3 {
  const len = Math.hypot(v[0], v[1], v[2]) || 1;
  return [v[0] / len, v[1] / len, v[2] / len];
}

export function frameFromYawPitch(origin: Vec3, yaw: number, pitch: number): Frame {
  const cp = Math.cos(pitch);
  const sp = Math.sin(pitch);
  const cy = Math.cos(yaw);
  const sy = Math.sin(yaw);
  const z = normalize([sy * cp, sp, cy * cp]);
  const x = normalize([cy, 0, -sy]);
  const y = normalize(cross(z, x));
  return { origin, x, y, z };
}

export function place(frame: Frame, local: Vec3): Vec3 {
  return [
    frame.origin[0] + local[0] * frame.x[0] + local[1] * frame.y[0] + local[2] * frame.z[0],
    frame.origin[1] + local[0] * frame.x[1] + local[1] * frame.y[1] + local[2] * frame.z[1],
    frame.origin[2] + local[0] * frame.x[2] + local[1] * frame.y[2] + local[2] * frame.z[2],
  ];
}

const WORLD: Frame = {
  origin: [0, 0, 0],
  x: [1, 0, 0],
  y: [0, 1, 0],
  z: [0, 0, 1],
};

export class Mesh {
  private readonly pos: number[] = [];
  private readonly nrm: number[] = [];
  private readonly col: number[] = [];
  private readonly idx: number[] = [];

  box(x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, color: Rgb): void {
    this.orientedBox(
      WORLD,
      [(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2],
      [Math.abs(x1 - x0), Math.abs(y1 - y0), Math.abs(z1 - z0)],
      color,
    );
  }

  orientedBox(frame: Frame, center: Vec3, size: Vec3, color: Rgb): void {
    const hx = size[0] / 2;
    const hy = size[1] / 2;
    const hz = size[2] / 2;
    const faces: ReadonlyArray<{ n: Vec3; corners: readonly Vec3[] }> = [
      { n: [0, 0, 1], corners: [[-hx, -hy, hz], [hx, -hy, hz], [hx, hy, hz], [-hx, hy, hz]] },
      { n: [0, 0, -1], corners: [[hx, -hy, -hz], [-hx, -hy, -hz], [-hx, hy, -hz], [hx, hy, -hz]] },
      { n: [1, 0, 0], corners: [[hx, -hy, hz], [hx, -hy, -hz], [hx, hy, -hz], [hx, hy, hz]] },
      { n: [-1, 0, 0], corners: [[-hx, -hy, -hz], [-hx, -hy, hz], [-hx, hy, hz], [-hx, hy, -hz]] },
      { n: [0, 1, 0], corners: [[-hx, hy, hz], [hx, hy, hz], [hx, hy, -hz], [-hx, hy, -hz]] },
      { n: [0, -1, 0], corners: [[-hx, -hy, -hz], [hx, -hy, -hz], [hx, -hy, hz], [-hx, -hy, hz]] },
    ];
    for (const face of faces) {
      const normal = normalize([
        face.n[0] * frame.x[0] + face.n[1] * frame.y[0] + face.n[2] * frame.z[0],
        face.n[0] * frame.x[1] + face.n[1] * frame.y[1] + face.n[2] * frame.z[1],
        face.n[0] * frame.x[2] + face.n[1] * frame.y[2] + face.n[2] * frame.z[2],
      ]);
      const base = this.pos.length / 3;
      for (const corner of face.corners) {
        const world = place(frame, [
          center[0] + corner[0],
          center[1] + corner[1],
          center[2] + corner[2],
        ]);
        this.pos.push(world[0], world[1], world[2]);
        this.nrm.push(normal[0], normal[1], normal[2]);
        this.col.push(color[0], color[1], color[2]);
      }
      this.idx.push(base, base + 1, base + 2, base, base + 2, base + 3);
    }
  }

  tube(a: Vec3, b: Vec3, radius: number, color: Rgb, sides: number, capStart: boolean, capEnd: boolean): void {
    const axis: Vec3 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    const len = Math.hypot(axis[0], axis[1], axis[2]);
    if (len < 1e-6) return;
    const dir = normalize(axis);
    const hint: Vec3 = Math.abs(dir[1]) < 0.85 ? [0, 1, 0] : [1, 0, 0];
    const side = normalize(cross(hint, dir));
    const lift = normalize(cross(dir, side));
    const rim = (center: Vec3): number => {
      const base = this.pos.length / 3;
      for (let i = 0; i < sides; i += 1) {
        const t = (i / sides) * Math.PI * 2;
        const c = Math.cos(t);
        const s = Math.sin(t);
        const n = normalize([side[0] * c + lift[0] * s, side[1] * c + lift[1] * s, side[2] * c + lift[2] * s]);
        this.pos.push(center[0] + n[0] * radius, center[1] + n[1] * radius, center[2] + n[2] * radius);
        this.nrm.push(n[0], n[1], n[2]);
        this.col.push(color[0], color[1], color[2]);
      }
      return base;
    };
    const i0 = rim(a);
    const i1 = rim(b);
    for (let i = 0; i < sides; i += 1) {
      const n = (i + 1) % sides;
      this.idx.push(i0 + i, i0 + n, i1 + n, i0 + i, i1 + n, i1 + i);
    }
    if (capStart) this.cap(a, side, lift, [-dir[0], -dir[1], -dir[2]], radius, color, sides);
    if (capEnd) this.cap(b, side, lift, dir, radius, color, sides);
  }

  polyline(points: readonly Vec3[], radius: number, color: Rgb, sides = 8): void {
    for (let i = 0; i < points.length - 1; i += 1) {
      const a = points[i];
      const b = points[i + 1];
      if (!a || !b) continue;
      this.tube(a, b, radius, color, sides, i === 0, i === points.length - 2);
    }
  }

  pack(): { data: Float32Array; indices: Uint16Array } {
    if (this.pos.length / 3 > 65535) throw new Error("rack mesh is too large");
    const data = new Float32Array(this.pos.length * 3);
    const count = this.pos.length / 3;
    for (let i = 0; i < count; i += 1) {
      const at = i * 9;
      data[at] = this.pos[i * 3] ?? 0;
      data[at + 1] = this.pos[i * 3 + 1] ?? 0;
      data[at + 2] = this.pos[i * 3 + 2] ?? 0;
      data[at + 3] = this.nrm[i * 3] ?? 0;
      data[at + 4] = this.nrm[i * 3 + 1] ?? 0;
      data[at + 5] = this.nrm[i * 3 + 2] ?? 0;
      data[at + 6] = this.col[i * 3] ?? 0;
      data[at + 7] = this.col[i * 3 + 1] ?? 0;
      data[at + 8] = this.col[i * 3 + 2] ?? 0;
    }
    return { data, indices: Uint16Array.from(this.idx) };
  }

  private cap(center: Vec3, side: Vec3, lift: Vec3, normal: Vec3, radius: number, color: Rgb, sides: number): void {
    const base = this.pos.length / 3;
    this.pos.push(center[0], center[1], center[2]);
    this.nrm.push(normal[0], normal[1], normal[2]);
    this.col.push(color[0], color[1], color[2]);
    for (let i = 0; i < sides; i += 1) {
      const t = (i / sides) * Math.PI * 2;
      const c = Math.cos(t);
      const s = Math.sin(t);
      this.pos.push(
        center[0] + (side[0] * c + lift[0] * s) * radius,
        center[1] + (side[1] * c + lift[1] * s) * radius,
        center[2] + (side[2] * c + lift[2] * s) * radius,
      );
      this.nrm.push(normal[0], normal[1], normal[2]);
      this.col.push(color[0], color[1], color[2]);
    }
    for (let i = 0; i < sides; i += 1) {
      this.idx.push(base, base + 1 + i, base + 1 + ((i + 1) % sides));
    }
  }
}
