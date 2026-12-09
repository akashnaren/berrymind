import { Mesh, frameFromYawPitch, place, type Frame, type Rgb, type Vec3 } from "./mesh.ts";

const CHASSIS: Rgb = [0.42, 0.47, 0.53];
const CAVITY: Rgb = [0.16, 0.18, 0.2];
const SLOT: Rgb = [0.12, 0.14, 0.16];
const PCB: Rgb = [0.1, 0.36, 0.18];
const METAL: Rgb = [0.74, 0.76, 0.78];
const DONGLE: Rgb = [0.06, 0.06, 0.065];
const ANTENNA: Rgb = [0.08, 0.08, 0.085];
const LED: Rgb = [0.2, 0.85, 0.32];
const CABLE: Rgb = [0.05, 0.05, 0.055];
const RED: Rgb = [0.62, 0.12, 0.11];
const COOLER: Rgb = [0.1, 0.11, 0.12];
const DESK: Rgb = [0.91, 0.89, 0.85];
const WALL: Rgb = [0.89, 0.88, 0.85];
const MONITOR: Rgb = [0.33, 0.35, 0.38];

const X0 = 0;
const X1 = 0.094;
const Y0 = 0.002;
const Y1 = 0.138;
const Z0 = 0;
const Z1 = 0.08;

type BayKind = "low" | "mid" | "top";

type DonglePose = {
  yaw: number;
  pitch: number;
  length: number;
  antenna: number;
  antennaYaw: number;
  antennaPitch: number;
  led: boolean;
};

function pose(kind: BayKind): DonglePose {
  switch (kind) {
    case "top":
      return { yaw: 0.28, pitch: 0.16, length: 0.034, antenna: 0.04, antennaYaw: 0.45, antennaPitch: 0.4, led: true };
    case "mid":
      return { yaw: 0.48, pitch: -0.04, length: 0.032, antenna: 0.062, antennaYaw: 0.62, antennaPitch: 0.12, led: false };
    case "low":
      return { yaw: 0.78, pitch: -0.22, length: 0.03, antenna: 0.07, antennaYaw: 0.95, antennaPitch: -0.04, led: false };
    default: {
      const neverKind: never = kind;
      return neverKind;
    }
  }
}

function ethernet(mesh: Mesh, x: number, y: number, z: number): void {
  mesh.box(x, y - 0.0065, z, x + 0.015, y + 0.0065, z + 0.011, METAL);
  mesh.box(x + 0.0022, y - 0.0042, z + 0.007, x + 0.0128, y + 0.0042, z + 0.0135, CAVITY);
}

function usb(mesh: Mesh, x: number, y: number, z: number): void {
  mesh.box(x, y - 0.0048, z, x + 0.013, y + 0.0048, z + 0.009, METAL);
  mesh.box(x + 0.0016, y - 0.003, z + 0.005, x + 0.0114, y + 0.003, z + 0.011, CAVITY);
}

function antenna(mesh: Mesh, origin: Vec3, yaw: number, pitch: number, length: number): void {
  const frame = frameFromYawPitch(origin, yaw, pitch);
  const tip = place(frame, [0, 0, length]);
  mesh.polyline([origin, tip], 0.0017, ANTENNA, 6);
}

function addDongle(mesh: Mesh, port: Vec3, kind: BayKind): void {
  const spec = pose(kind);
  const frame: Frame = frameFromYawPitch(port, spec.yaw, spec.pitch);
  mesh.orientedBox(frame, [0, 0, spec.length / 2], [0.013, 0.0055, spec.length], DONGLE);
  if (spec.led) mesh.orientedBox(frame, [0.004, 0.0022, spec.length * 0.62], [0.0022, 0.0022, 0.0022], LED);
  const tip = place(frame, [0, 0.002, spec.length * 0.92]);
  antenna(mesh, tip, spec.antennaYaw, spec.antennaPitch, spec.antenna);
}

function addBay(mesh: Mesh, y0: number, y1: number, kind: BayKind): void {
  const recess = Z1 - 0.03;
  mesh.box(X0 + 0.006, y0 + 0.001, recess, X1 - 0.006, y1 - 0.001, Z1 - 0.017, CAVITY);
  mesh.box(X0 + 0.014, y0 + 0.01, recess - 0.002, X1 - 0.02, y1 - 0.012, recess, PCB);
  const mid = (y0 + y1) / 2 - 0.001;
  const portZ = Z1 - 0.017;
  ethernet(mesh, 0.016, mid, portZ);
  usb(mesh, 0.036, mid, portZ);
  usb(mesh, 0.054, mid, portZ);
  mesh.box(0.038, y1 - 0.001, Z1 - 0.005, 0.056, y1 + 0.003, Z1 + 0.005, CHASSIS);
  addDongle(mesh, [0.06, mid, Z1 - 0.008], kind);
}

function addShell(mesh: Mesh): void {
  mesh.box(X0, Y0, Z0, X1, Y1, Z0 + 0.005, CHASSIS);
  mesh.box(X0, Y0, Z0, X0 + 0.005, Y1, Z1, CHASSIS);
  mesh.box(X1 - 0.005, Y0, Z0, X1, Y1, Z1, CHASSIS);
  mesh.box(X0, Y0, Z0, X1, Y0 + 0.005, Z1, CHASSIS);
  const bays: readonly (readonly [number, number, BayKind])[] = [
    [0.012, 0.046, "low"],
    [0.054, 0.088, "mid"],
    [0.096, 0.13, "top"],
  ];
  mesh.box(X0, Y0, Z1 - 0.005, X1, bays[0]?.[0] ?? Y0, Z1, CHASSIS);
  mesh.box(X0, bays[0]?.[1] ?? Y0, Z1 - 0.005, X1, bays[1]?.[0] ?? Y0, Z1, CHASSIS);
  mesh.box(X0, bays[1]?.[1] ?? Y0, Z1 - 0.005, X1, bays[2]?.[0] ?? Y0, Z1, CHASSIS);
  mesh.box(X0, bays[2]?.[1] ?? Y0, Z1 - 0.005, X1, Y1, Z1, CHASSIS);
  for (const bay of bays) {
    const y0 = bay[0];
    const y1 = bay[1];
    const kind = bay[2];
    addBay(mesh, y0, y1, kind);
  }
}

function addWing(mesh: Mesh): void {
  const x0 = -0.032;
  const x1 = -0.004;
  const y0 = 0.008;
  const y1 = 0.128;
  const z0 = 0.006;
  const z1 = 0.074;
  mesh.box(x0 + 0.006, y0, z0, x1, y1, z1, SLOT);
  mesh.box(x1 - 0.004, y0, z0, x1, y1, z1, CHASSIS);
  mesh.box(x0, y0, z0, x0 + 0.004, y1, z0 + 0.007, CHASSIS);
  mesh.box(x0, y0, z1 - 0.007, x0 + 0.004, y1, z1, CHASSIS);
  mesh.box(x0, y0, z0, x1, y0 + 0.005, z1, CHASSIS);
  mesh.box(x0, y1 - 0.005, z0, x1, y1, z1, CHASSIS);
  const bands = [
    { y: 0.09, rows: 5 },
    { y: 0.052, rows: 5 },
    { y: 0.018, rows: 4 },
  ];
  for (const band of bands) {
    for (let row = 0; row < band.rows; row += 1) {
      const y = band.y + row * 0.0048;
      mesh.box(x0, y, z0 + 0.012, x0 + 0.004, y + 0.0023, z1 - 0.012, CHASSIS);
    }
  }
}

function addLid(mesh: Mesh): void {
  mesh.box(X0, Y1 - 0.004, 0.024, X1, Y1 + 0.006, Z1, CHASSIS);
  mesh.box(X0 + 0.01, Y1 - 0.006, 0.004, X1 - 0.012, Y1 - 0.001, 0.026, PCB);
  for (let fin = 0; fin < 6; fin += 1) {
    const z = 0.006 + fin * 0.003;
    mesh.box(X0 + 0.026, Y1 - 0.001, z, X1 - 0.03, Y1 + 0.014, z + 0.0015, COOLER);
  }
}

function addLeads(mesh: Mesh): void {
  mesh.polyline(
    [
      [X1 - 0.002, 0.104, 0.012],
      [X1 + 0.03, 0.09, 0.004],
      [X1 + 0.07, 0.04, 0.02],
      [X1 + 0.1, 0.008, 0.05],
    ],
    0.0024,
    CABLE,
    6,
  );
  mesh.polyline(
    [
      [X1 - 0.002, 0.072, 0.018],
      [X1 + 0.028, 0.05, 0.008],
      [X1 + 0.06, 0.012, 0.03],
    ],
    0.002,
    CABLE,
    6,
  );
  mesh.polyline(
    [
      [-0.02, 0.05, 0.006],
      [-0.048, 0.02, -0.004],
      [-0.07, 0.004, 0.012],
    ],
    0.0016,
    RED,
    5,
  );
}

function addRoom(mesh: Mesh): void {
  mesh.box(-0.46, -0.02, -0.12, 0.7, 0, 0.55, DESK);
  mesh.box(-0.55, 0.001, -0.16, 0.9, 0.78, -0.05, WALL);
  mesh.box(0.42, 0, -0.04, 0.58, 0.34, 0.02, MONITOR);
}

export function buildRack(): { data: Float32Array; indices: Uint16Array } {
  const mesh = new Mesh();
  addRoom(mesh);
  addShell(mesh);
  addWing(mesh);
  addLid(mesh);
  addLeads(mesh);
  return mesh.pack();
}
