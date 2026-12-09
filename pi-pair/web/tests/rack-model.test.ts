import assert from "node:assert/strict";
import { test } from "node:test";
import { FLOATS_PER_VERTEX } from "../src/rack/mesh.ts";
import { buildRack } from "../src/rack/model.ts";

test("rack mesh is finite, indexed within bounds and fits 16-bit indices", () => {
  const rack = buildRack();
  const vertices = rack.data.length / FLOATS_PER_VERTEX;
  assert.ok(Number.isInteger(vertices) && vertices > 0 && vertices <= 65535);
  assert.ok(rack.data.every(Number.isFinite));
  assert.equal(rack.indices.length % 3, 0);
  assert.ok(rack.indices.every((index) => index < vertices));
});
