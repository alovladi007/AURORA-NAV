import { test } from "node:test";
import assert from "node:assert/strict";
import { run, example } from "./run.mjs";

test("Surface drifter tracking reference and validation", () => {
  const r = run(example);
  assert.ok(r.filtered < r.raw / 2);
  assert.deepEqual(r, run(example));
  assert.ok(run({ ...example, drop: 0 }).observations > r.observations);
  assert.ok(r.rows.every((v) => v[13] >= 0));
  assert.throws(() => run({ ...example, fixEvery: 0 }));
});
