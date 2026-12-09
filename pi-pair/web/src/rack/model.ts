import { Mesh, frameFromYawPitch, place, type Surface, type Vec3 } from "./mesh.ts";

const SLATE: Surface = [0.3, 0.35, 0.44, 0.05];
const SLATE_DARK: Surface = [0.19, 0.22, 0.28, 0.08];
const SEAM: Surface = [0.055, 0.062, 0.08, 0];
const HOLE: Surface = [0.02, 0.02, 0.025, 0];
const METAL: Surface = [0.74, 0.76, 0.79, 0.7];
const PLASTIC: Surface = [0.04, 0.042, 0.048, 0.8];
const WIRE_RED: Surface = [0.72, 0.1, 0.1, 0.3];
const WIRE_WHITE: Surface = [0.86, 0.86, 0.86, 0.3];
const INTERIOR: Surface = [0.14, 0.155, 0.19, 0.02];
const BOARD: Surface = [0.05, 0.28, 0.16, 0.35];

const TOWER = { w: 0.094, d: 0.13, h: 0.197 } as const;
const WING = { w: 0.057, d: 0.085, h: 0.183 } as const;
const TRAY_LIFT = 0.003;
const SKIN = 0.0003;

/** Ground footprints as [minX, minZ, maxX, maxZ], used for the soft ground contact. */
export const FOOTPRINT = {
  tower: [0, 0, TOWER.w, TOWER.d],
  wing: [-WING.w, 0, 0, WING.d],
} as const;

/** The camera orbits the middle of the chassis. */
export const CENTER: Vec3 = [0.018, 0.092, 0.06];

type Face = { origin: Vec3; u: Vec3; v: Vec3; normal: Vec3 };

const WING_SIDE: Face = { origin: [-WING.w, 0, 0], u: [0, 0, 1], v: [0, 1, 0], normal: [-1, 0, 0] };
const WING_FRONT: Face = { origin: [-WING.w, 0, WING.d], u: [1, 0, 0], v: [0, 1, 0], normal: [0, 0, 1] };
const TOWER_SIDE: Face = { origin: [0, 0, 0], u: [0, 0, 1], v: [0, 1, 0], normal: [-1, 0, 0] };
const CABLE_SIDE: Face = { origin: [TOWER.w, 0, 0], u: [0, 0, 1], v: [0, 1, 0], normal: [1, 0, 0] };
const WING_BACK: Face = { origin: [-WING.w, 0, 0], u: [1, 0, 0], v: [0, 1, 0], normal: [0, 0, -1] };
const TOWER_TOP: Face = { origin: [0, TOWER.h, 0], u: [1, 0, 0], v: [0, 0, 1], normal: [0, 1, 0] };
const WING_TOP: Face = { origin: [-WING.w, WING.h, 0], u: [1, 0, 0], v: [0, 0, 1], normal: [0, 1, 0] };

/** The bays open at the back through a wall this thick, so the sleds read as slid in. */
const BACK_WALL = 0.016;
const BACK_MARGIN = 0.008;
const PLINTH = 0.004;

const VENT_BANDS = [
  [0.65, 0.85],
  [0.34, 0.52],
  [0.05, 0.24],
] as const;

type Tray = { top: number; bottom: number; inset: number; portRow: number; covered: boolean };

const TRAYS: readonly Tray[] = [
  { top: 0.06, bottom: 0.39, inset: 0.11, portRow: 0.7, covered: false },
  { top: 0.4, bottom: 0.69, inset: 0.14, portRow: 0.7, covered: false },
  { top: 0.7, bottom: 0.965, inset: 0.17, portRow: 0.8, covered: true },
];

const WIFI_ADAPTER = { yaw: 0.12, pitch: -0.04, antenna: { yaw: 0.35, pitch: 0.5, length: 0.095 } } as const;
const TUBE_SIDES = 16;

function slot(mesh: Mesh, face: Face, u0: number, u1: number, v0: number, v1: number): void {
  const at = (u: number, v: number): Vec3 => [
    face.origin[0] + face.u[0] * u + face.v[0] * v + face.normal[0] * SKIN,
    face.origin[1] + face.u[1] * u + face.v[1] * v + face.normal[1] * SKIN,
    face.origin[2] + face.u[2] * u + face.v[2] * v + face.normal[2] * SKIN,
  ];
  mesh.quad([at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)], face.normal, SEAM);
}

function seamFrame(mesh: Mesh, face: Face, width: number, height: number, inset: number): void {
  const line = 0.0016;
  slot(mesh, face, inset, width - inset, inset, inset + line);
  slot(mesh, face, inset, width - inset, height - inset - line, height - inset);
  slot(mesh, face, inset, inset + line, inset, height - inset);
  slot(mesh, face, width - inset - line, width - inset, inset, height - inset);
}

function frontRect(mesh: Mesh, x0: number, y0: number, x1: number, y1: number, z: number, surface: Surface): void {
  mesh.quad([[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]], [0, 0, 1], surface);
}

function addVents(mesh: Mesh): void {
  for (const z of [0.018, 0.047]) {
    for (let row = 0; row < 30; row += 1) {
      const y = 0.014 + row * 0.0053;
      slot(mesh, WING_SIDE, z - 0.0042, z + 0.0042, y, y + 0.0022);
    }
  }
  for (const [low, high] of VENT_BANDS) {
    const pitch = ((high - low) * TOWER.h) / 7;
    for (let row = 0; row < 7; row += 1) {
      const y = low * TOWER.h + row * pitch;
      slot(mesh, WING_FRONT, 0.008, WING.w - 0.004, y, y + pitch * 0.5);
      slot(mesh, TOWER_SIDE, WING.d + 0.004, TOWER.d - 0.012, y, y + pitch * 0.5);
    }
  }
}

function bayRange(tray: Tray): { low: number; high: number } {
  return { low: TOWER.h * (1 - tray.bottom) + 0.003, high: TOWER.h * (1 - tray.top) - 0.003 };
}

function addBay(mesh: Mesh, low: number, high: number): void {
  const x0 = BACK_MARGIN;
  const x1 = TOWER.w - BACK_MARGIN;
  const z = BACK_WALL;
  mesh.quad([[x0, low, z - SKIN], [x1, low, z - SKIN], [x1, high, z - SKIN], [x0, high, z - SKIN]], [0, 0, -1], INTERIOR);
  mesh.quad([[x0, low + SKIN, 0], [x1, low + SKIN, 0], [x1, low + SKIN, z], [x0, low + SKIN, z]], [0, 1, 0], INTERIOR);
  mesh.quad([[x0, high - SKIN, 0], [x1, high - SKIN, 0], [x1, high - SKIN, z], [x0, high - SKIN, z]], [0, -1, 0], INTERIOR);
  mesh.quad([[x0 + SKIN, low, 0], [x0 + SKIN, high, 0], [x0 + SKIN, high, z], [x0 + SKIN, low, z]], [1, 0, 0], INTERIOR);
  mesh.quad([[x1 - SKIN, low, 0], [x1 - SKIN, high, 0], [x1 - SKIN, high, z], [x1 - SKIN, low, z]], [-1, 0, 0], INTERIOR);
  for (let index = 0; index < 6; index += 1) {
    const x = x0 + 0.006 + index * 0.0118;
    const y = low + 2 * SKIN;
    mesh.quad([[x, y, 0.003], [x + 0.0045, y, 0.003], [x + 0.0045, y, z - 0.003], [x, y, z - 0.003]], [0, 1, 0], HOLE);
  }
  const board = low + 0.006;
  mesh.box(0.015, board, 0.003, 0.071, board + 0.0016, z, BOARD);
  mesh.box(0.02, board + 0.0016, 0.004, 0.066, board + 0.0116, 0.0075, PLASTIC);
}

function addBack(mesh: Mesh): void {
  const x0 = BACK_MARGIN;
  const x1 = TOWER.w - BACK_MARGIN;
  mesh.box(0, 0, 0, x0, TOWER.h, BACK_WALL, SLATE);
  mesh.box(x1, 0, 0, TOWER.w, TOWER.h, BACK_WALL, SLATE);
  let floor = 0;
  for (const tray of [...TRAYS].reverse()) {
    const { low, high } = bayRange(tray);
    mesh.box(x0, floor, 0, x1, low, BACK_WALL, SLATE);
    addBay(mesh, low, high);
    floor = high;
  }
  mesh.box(x0, floor, 0, x1, TOWER.h, BACK_WALL, SLATE);
}

function addCableSide(mesh: Mesh): void {
  for (const [low, high] of VENT_BANDS) {
    const pitch = ((high - low) * TOWER.h) / 7;
    for (let row = 0; row < 7; row += 1) {
      const y = low * TOWER.h + row * pitch;
      slot(mesh, CABLE_SIDE, 0.02, 0.078, y, y + pitch * 0.5);
    }
  }
  slot(mesh, CABLE_SIDE, 0.098, 0.116, 0.006, TOWER.h - 0.006);
  for (const tray of TRAYS) {
    const { low, high } = bayRange(tray);
    const y = (low + high) / 2;
    mesh.box(TOWER.w, y - 0.0025, 0.096, TOWER.w + 0.002, y + 0.0025, 0.118, SLATE);
  }
}

function addWingBack(mesh: Mesh): void {
  seamFrame(mesh, WING_BACK, WING.w, WING.h, 0.006);
  for (const u of [0.019, 0.038]) {
    for (let row = 0; row < 14; row += 1) {
      const y = 0.02 + row * 0.0105;
      slot(mesh, WING_BACK, u - 0.006, u + 0.006, y, y + 0.0035);
    }
  }
}

function addPlinth(mesh: Mesh): void {
  mesh.box(0, 0, -0.0012, TOWER.w + 0.0012, PLINTH, TOWER.d + 0.0012, SLATE_DARK);
  mesh.box(-WING.w - 0.0012, 0, -0.0012, 0, PLINTH, WING.d + 0.0012, SLATE_DARK);
}

function addPort(mesh: Mesh, cx: number, cy: number, width: number, height: number, rows: number): void {
  const z = TOWER.d + TRAY_LIFT;
  mesh.box(cx - width / 2, cy - height / 2, z, cx + width / 2, cy + height / 2, z + 0.002, METAL);
  const inset = 0.0016;
  const rowHeight = (height - inset * (rows + 1)) / rows;
  for (let row = 0; row < rows; row += 1) {
    const top = cy + height / 2 - inset - row * (rowHeight + inset);
    frontRect(mesh, cx - width / 2 + inset, top - rowHeight, cx + width / 2 - inset, top, z + 0.002 + SKIN, HOLE);
  }
}

function addWifiAdapter(mesh: Mesh, origin: Vec3): void {
  const spec = WIFI_ADAPTER;
  const frame = frameFromYawPitch(origin, spec.yaw, spec.pitch);
  const plug = 0.012;
  const body = 0.034;
  mesh.orientedBox(frame, [0, 0, plug / 2], [0.012, 0.0045, plug], METAL);
  mesh.orientedBox(frame, [0, 0, plug + body / 2], [0.018, 0.008, body], PLASTIC);
  const joint = place(frame, [0, 0, plug + body]);
  const hinge = place(frame, [0, 0, plug + body + 0.006]);
  mesh.tube(joint, hinge, 0.0042, PLASTIC, TUBE_SIDES, false, true);
  const antennaFrame = frameFromYawPitch(hinge, spec.antenna.yaw, spec.antenna.pitch);
  mesh.tube(hinge, place(antennaFrame, [0, 0, spec.antenna.length]), 0.0036, PLASTIC, TUBE_SIDES, true, true);
}

function addTrays(mesh: Mesh): void {
  const face = TOWER.d;
  const front = face + TRAY_LIFT;
  for (const tray of TRAYS) {
    const x0 = TOWER.w * tray.inset;
    const x1 = TOWER.w * 0.97;
    const top = TOWER.h * (1 - tray.top);
    const bottom = TOWER.h * (1 - tray.bottom);
    const width = x1 - x0;
    const height = top - bottom;
    frontRect(mesh, x0 - 0.0016, bottom - 0.0016, x1 + 0.0016, top + 0.0016, face + SKIN, SEAM);
    mesh.box(x0, bottom, face, x1, top, front, SLATE);

    const portY = top - height * tray.portRow;
    const portX = (fraction: number): number => x0 + width * fraction;
    addPort(mesh, portX(0.245), portY, 0.016, 0.0135, 1);
    addPort(mesh, portX(0.573), portY, 0.0135, 0.0155, 2);
    addPort(mesh, portX(0.844), portY, 0.0135, 0.0155, 2);

    const row = tray.covered ? -0.0039 : 0.0039;
    addWifiAdapter(mesh, [portX(0.844), portY + row, front + 0.002]);

    if (tray.covered) {
      mesh.box(x0 - 0.002, top - height * 0.58, front, x1 + 0.002, top + 0.001, front + 0.006, SLATE_DARK);
    }

    const flapY = top - height * 0.19 - 0.0022;
    const flapStart = x0 + width * 0.2;
    const flapEnd = x0 + width * 0.96;
    const flapDepth = tray.covered ? 0.011 : 0.008;
    mesh.box(flapStart, flapY, front + flapDepth - 0.0045, flapEnd, flapY + 0.0045, front + flapDepth, SLATE);
    mesh.box(flapStart, flapY, front, flapStart + 0.004, flapY + 0.0045, front + flapDepth, SLATE);
    mesh.box(flapEnd - 0.004, flapY, front, flapEnd, flapY + 0.0045, front + flapDepth, SLATE);
  }
}

/** Corner-cutting passes round the bends of a lead while keeping both ends fixed. */
function smooth(points: readonly Vec3[], passes: number): Vec3[] {
  let line = [...points];
  for (let pass = 0; pass < passes; pass += 1) {
    const next: Vec3[] = line.slice(0, 1);
    for (let i = 0; i < line.length - 1; i += 1) {
      const a = line[i];
      const b = line[i + 1];
      if (!a || !b) continue;
      next.push(
        [a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25, a[2] * 0.75 + b[2] * 0.25],
        [a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75, a[2] * 0.25 + b[2] * 0.75],
      );
    }
    next.push(...line.slice(-1));
    line = next;
  }
  return line;
}

function addWires(mesh: Mesh): void {
  const route = (offset: number): Vec3[] => [
    [-0.05 + offset, 0.06, 0.003],
    [-0.05 + offset, 0.058, -0.012],
    [-0.052 + offset, 0.03, -0.02],
    [-0.05 + offset, 0.0016, -0.03],
    [-0.06 + offset, 0.0016, -0.07],
  ];
  mesh.polyline(smooth(route(0), 3), 0.0015, WIRE_RED, 10);
  mesh.polyline(smooth(route(0.0042), 3), 0.0015, WIRE_WHITE, 10);
}

export function buildRack(): { data: Float32Array; indices: Uint16Array } {
  const mesh = new Mesh();
  mesh.box(0, 0, BACK_WALL, TOWER.w, TOWER.h, TOWER.d, SLATE);
  mesh.box(-WING.w, 0, 0, 0, WING.h, WING.d, SLATE);
  addBack(mesh);
  addVents(mesh);
  addCableSide(mesh);
  addWingBack(mesh);
  seamFrame(mesh, TOWER_TOP, TOWER.w, TOWER.d, 0.005);
  seamFrame(mesh, WING_TOP, WING.w, WING.d, 0.005);
  addPlinth(mesh);
  addTrays(mesh);
  addWires(mesh);
  return mesh.pack();
}
