import type { Vec3 } from "./mesh.ts";
import { FLOATS_PER_VERTEX } from "./mesh.ts";
import { CENTER, FOOTPRINT, buildRack } from "./model.ts";

type Gl = WebGLRenderingContext;

export type Scene = {
  draw(viewProj: Float32Array, eye: Vec3): void;
};

const PAGE_BACKGROUND = [0.039, 0.039, 0.039] as const;
const FLOOR_RADIUS = 1.5;
const BYTES = 4;

const PRECISION = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
`;

const RACK_VERT = `
attribute vec3 aPos;
attribute vec3 aNrm;
attribute vec4 aSurf;
uniform mat4 uViewProj;
varying vec3 vPos;
varying vec3 vNrm;
varying vec4 vSurf;
void main() {
  vPos = aPos;
  vNrm = aNrm;
  vSurf = aSurf;
  gl_Position = uViewProj * vec4(aPos, 1.0);
}
`;

const RACK_FRAG = `${PRECISION}
uniform vec3 uEye;
varying vec3 vPos;
varying vec3 vNrm;
varying vec4 vSurf;
void main() {
  vec3 n = normalize(vNrm);
  vec3 v = normalize(uEye - vPos);
  vec3 key = normalize(vec3(-0.45, 0.85, 0.55));
  vec3 fill = normalize(vec3(0.7, 0.25, 0.6));
  vec3 back = normalize(vec3(-0.35, 0.45, -0.85));
  vec3 light = mix(vec3(0.13, 0.13, 0.15), vec3(0.42, 0.46, 0.56), n.y * 0.5 + 0.5);
  light += vec3(1.0, 0.96, 0.9) * 0.62 * max(dot(n, key), 0.0);
  light += vec3(0.5, 0.6, 0.9) * 0.16 * max(dot(n, fill), 0.0);
  light += vec3(0.6, 0.66, 0.9) * 0.3 * max(dot(n, back), 0.0);
  light += vec3(0.85, 0.9, 1.0) * 0.22 * max(dot(n, v), 0.0);
  float grounded = mix(0.62, 1.0, smoothstep(0.0, 0.07, vPos.y));
  float gloss = vSurf.a;
  float rim = pow(1.0 - max(dot(n, v), 0.0), 3.0);
  vec3 color = vSurf.rgb * light * grounded;
  color += gloss * 0.55 * pow(max(dot(n, normalize(key + v)), 0.0), 40.0);
  color += rim * (0.05 + 0.1 * gloss) * vec3(0.55, 0.65, 1.0);
  gl_FragColor = vec4(color, 1.0);
}
`;

const FLOOR_VERT = `
attribute vec2 aXZ;
uniform mat4 uViewProj;
varying vec2 vXZ;
void main() {
  vXZ = aXZ;
  gl_Position = uViewProj * vec4(aXZ.x, 0.0, aXZ.y, 1.0);
}
`;

const FLOOR_FRAG = `${PRECISION}
uniform vec4 uTower;
uniform vec4 uWing;
uniform vec2 uCenter;
uniform vec3 uBackground;
varying vec2 vXZ;
float footprint(vec2 p, vec4 b) {
  vec2 extent = (b.zw - b.xy) * 0.5;
  vec2 d = abs(p - (b.xy + b.zw) * 0.5) - extent;
  return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}
float distanceToRack(vec2 p) {
  return min(footprint(p, uTower), footprint(p, uWing));
}
void main() {
  vec3 floorColor = mix(vec3(0.115, 0.12, 0.14), uBackground, smoothstep(0.12, 0.7, length(vXZ - uCenter)));
  float contact = exp(-max(distanceToRack(vXZ), 0.0) / 0.008);
  float occlusion = exp(-max(distanceToRack(vXZ - vec2(0.03, -0.035)), 0.0) / 0.035);
  float shade = clamp(1.0 - 0.55 * occlusion - 0.35 * contact, 0.0, 1.0);
  gl_FragColor = vec4(floorColor * shade, 1.0);
}
`;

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

function link(gl: Gl, vert: string, frag: string, attributes: readonly string[]): WebGLProgram {
  const program = gl.createProgram();
  if (!program) throw new Error("program");
  gl.attachShader(program, compile(gl, gl.VERTEX_SHADER, vert));
  gl.attachShader(program, compile(gl, gl.FRAGMENT_SHADER, frag));
  for (const [index, name] of attributes.entries()) gl.bindAttribLocation(program, index, name);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    throw new Error("program");
  }
  return program;
}

function upload(gl: Gl, target: number, data: ArrayBufferView): WebGLBuffer {
  const buffer = gl.createBuffer();
  gl.bindBuffer(target, buffer);
  gl.bufferData(target, data, gl.STATIC_DRAW);
  return buffer;
}

export function createScene(gl: Gl): Scene {
  const rackProgram = link(gl, RACK_VERT, RACK_FRAG, ["aPos", "aNrm", "aSurf"]);
  const floorProgram = link(gl, FLOOR_VERT, FLOOR_FRAG, ["aXZ"]);
  const rack = buildRack();
  const rackVertices = upload(gl, gl.ARRAY_BUFFER, rack.data);
  const rackIndices = upload(gl, gl.ELEMENT_ARRAY_BUFFER, rack.indices);
  const r = FLOOR_RADIUS;
  const floorVertices = upload(gl, gl.ARRAY_BUFFER, new Float32Array([-r, -r, r, -r, -r, r, r, r]));

  const rackViewProj = gl.getUniformLocation(rackProgram, "uViewProj");
  const rackEye = gl.getUniformLocation(rackProgram, "uEye");
  const floorViewProj = gl.getUniformLocation(floorProgram, "uViewProj");
  gl.useProgram(floorProgram);
  gl.uniform4fv(gl.getUniformLocation(floorProgram, "uTower"), FOOTPRINT.tower);
  gl.uniform4fv(gl.getUniformLocation(floorProgram, "uWing"), FOOTPRINT.wing);
  gl.uniform2f(gl.getUniformLocation(floorProgram, "uCenter"), CENTER[0], CENTER[2]);
  gl.uniform3fv(gl.getUniformLocation(floorProgram, "uBackground"), PAGE_BACKGROUND);
  gl.enable(gl.DEPTH_TEST);
  gl.clearColor(PAGE_BACKGROUND[0], PAGE_BACKGROUND[1], PAGE_BACKGROUND[2], 1);
  gl.enableVertexAttribArray(0);

  return {
    draw(viewProj, eye) {
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      gl.useProgram(floorProgram);
      gl.uniformMatrix4fv(floorViewProj, false, viewProj);
      gl.bindBuffer(gl.ARRAY_BUFFER, floorVertices);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.enableVertexAttribArray(1);
      gl.enableVertexAttribArray(2);

      gl.useProgram(rackProgram);
      gl.uniformMatrix4fv(rackViewProj, false, viewProj);
      gl.uniform3fv(rackEye, eye);
      gl.bindBuffer(gl.ARRAY_BUFFER, rackVertices);
      const stride = FLOATS_PER_VERTEX * BYTES;
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, stride, 0);
      gl.vertexAttribPointer(1, 3, gl.FLOAT, false, stride, 3 * BYTES);
      gl.vertexAttribPointer(2, 4, gl.FLOAT, false, stride, 6 * BYTES);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, rackIndices);
      gl.drawElements(gl.TRIANGLES, rack.indices.length, gl.UNSIGNED_SHORT, 0);
      gl.disableVertexAttribArray(1);
      gl.disableVertexAttribArray(2);
    },
  };
}
