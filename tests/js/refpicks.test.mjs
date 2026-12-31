import { describe, it } from "node:test";
import assert from "node:assert/strict";

import { linearSecondDirection, patternDirectionParams, patternEditGroups,
  patternEditValues, revolutionCreationParams, revolutionEditValues,
  revolutionGroups } from "../../app/features.js";
import { turnZone } from "../../app/panel.js";
import { nearestReference, pickOfAxis, referencePick } from "../../app/refpicks.js";

const axis = { kind: "refaxis", name: "DatumLine", label: "Axe 1" };
const opened = (groups) => Object.fromEntries(groups.flatMap((g) => g.rows)
  .map((r) => [r.key, r.value]));

describe("axes et points de référence choisis", () => {
  it("une ligne de l'arbre donne son choix", () => {
    assert.deepEqual(referencePick(
      { type_key: "datum_axis", name: "DatumLine", label: "Axe 1" }), axis);
    assert.equal(referencePick(
      { type_key: "datum_point", name: "P", label: "P1" }).kind, "refpoint");
    assert.equal(referencePick({ type_key: "pad", name: "Pad" }), null);
    assert.equal(referencePick(null), null);
    assert.deepEqual(pickOfAxis("datum:DatumLine", "Axe 1"), axis);
    assert.equal(pickOfAxis("X"), null);
  });

  it("vise l'axe sous le pointeur, le point avant l'axe qui y passe", () => {
    const line = { id: "axe", ends: [{ x: 0, y: 0 }, { x: 100, y: 0 }] };
    const point = { id: "point", ends: [{ x: 50, y: 0 }] };
    const at = (x, y) => nearestReference([line, point], { x, y })?.id ?? null;
    assert.equal(at(20, 4), "axe");
    assert.equal(at(20, 9), null);
    assert.equal(at(108, 0), null);
    assert.equal(at(53, 2), "point");
  });

  it("dirige une répétition, à la création comme à la réédition", () => {
    assert.deepEqual(patternDirectionParams({ dirKind: "edge", edge: axis }),
      { reversed: false, axis: "datum:DatumLine" });
    assert.deepEqual(linearSecondDirection(
      { axis2: "edge", edge2: axis, length2: 5, count2: 2 }),
    { axis2: "datum:DatumLine", length2: 5, count2: 2, reversed2: false });
    assert.deepEqual(linearSecondDirection(
      { axis2: "edge", edge2: { edges: [7] }, length2: 5, count2: 2 }),
    { edge2: 7, length2: 5, count2: 2, reversed2: false });
    assert.equal(linearSecondDirection(
      { axis2: "edge", edge2: null, length2: 5, count2: 2 }), null);
    const pattern = { axis: "datum:DatumLine", axis_label: "Axe 1", edge: null,
      reversed: false, mode: "spacing", dir2: true, axis2: "datum:B",
      axis2_label: "Axe 2", edge2: null, reversed2: false, length2: 5,
      count2: 2, skip: [] };
    const v = opened(patternEditGroups(pattern, "linear_pattern"));
    assert.deepEqual([v.dirKind, v.edge.label, v.axis2, v.edge2.label],
      ["edge", "Axe 1", "edge", "Axe 2"]);
    const values = (change) => patternEditValues({ ...v, ...change }, pattern,
      "linear_pattern");
    assert.deepEqual(values({}), {});
    assert.deepEqual(values({ dirKind: "axis", axis: "X" }), { axis: "X" });
    assert.deepEqual(values({ edge: { kind: "edges", edges: [3] } }),
      { edge: 3 });
    assert.deepEqual(values({ axis2: "Z" }), { axis2: "Z" });
    assert.deepEqual(values({ edge2: axis }), { axis2: "datum:DatumLine" });
    assert.equal(values({ edge2: null }), null);
  });

  it("sert d'axe à une révolution", () => {
    const sketch = { lines: [] };
    const v = { ...opened(revolutionGroups(sketch,
      { axis: "datum:DatumLine", axisLabel: "Axe 1" })) };
    assert.deepEqual([v.axis, v.axisEdge], ["edge", axis]);
    assert.equal(revolutionCreationParams({ ...v, cond: "one" },
      "add_revolution").params.axis, "datum:DatumLine");
    const spec = { angle: 360, axis: "datum:DatumLine" };
    assert.deepEqual(revolutionEditValues(v, spec, []), {});
    assert.deepEqual(revolutionEditValues({ ...v, axis: "vertical" }, spec, []),
      { axis: "vertical" });
  });

  it("un plan puis un point : chaque clic remplit la zone suivante", () => {
    const zones = [{ key: "plane", inTurn: true, accepts: ["face"] },
      { key: "through", inTurn: true, accepts: ["vertex"] }];
    const plane = { kind: "face", face: 1 };
    const next = (values, focus) => turnZone(zones, values, focus)?.key;
    assert.equal(next({}, undefined), "plane");
    assert.equal(next({ plane }, "plane"), "through");
    assert.equal(next({ plane, through: axis }, "plane"), "plane");
    assert.equal(next({}, "through"), "through");
    assert.equal(turnZone([{ key: "sel" }], {}, "sel"), null);
  });
});
