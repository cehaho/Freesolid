import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  FEATURES, curvePatternBuild, curvePatternPicks, curvePatternProblem,
  curvePatternValues, patternCurvePick,
} from "../../app/features.js";
import { featureEditor } from "../../app/editkind.js";

const edges = { kind: "edges", edges: [3, 5] };
const base = { path: edges, count: "4", mode: "even", spacing: "20",
               reversed: false, align: "follow" };

describe("répétition le long d'une courbe", () => {
  it("envoie des arêtes, une esquisse ou une courbe 3D", () => {
    assert.deepEqual(curvePatternBuild(base), {
      op: "add_curve_pattern",
      params: { edges: [3, 5], count: 4, reversed: false, align: "follow" } });
    const sketch = { kind: "sketch", name: "Sketch002", label: "Esquisse3" };
    assert.deepEqual(curvePatternBuild({ ...base, path: sketch,
      mode: "spacing", spacing: "12,5",
      features: { items: [{ kind: "feature", name: "Pocket" }] } }).params,
    { curve: "Sketch002", count: 4, spacing: 12.5, reversed: false,
      align: "follow", features: ["Pocket"] });
  });

  it("attend une courbe, deux occurrences et un pas", () => {
    assert.equal(curvePatternBuild({ ...base, path: null }), null);
    assert.equal(curvePatternProblem({ ...base, path: null }).tone, "guide");
    assert.equal(curvePatternBuild({ ...base, count: "1" }), null);
    assert.equal(curvePatternBuild({ ...base, mode: "spacing",
                                     spacing: "0" }), null);
  });

  it("prend l'esquisse choisie avant la commande", () => {
    const entry = FEATURES.find((e) => e.button === "btn-curve-pattern");
    const groups = entry.groups({ selection: () => null,
      selectedSketch: { name: "Sketch002", label: "Esquisse3" } });
    const row = groups.flatMap((g) => g.rows).find((r) => r.key === "path");
    assert.equal(row.value.name, "Sketch002");
  });

  const state = { count: 4, spacing: null, reversed: false, align: "follow",
                  features: ["Pocket"], edges: [3, 5] };
  const features = { items: [{ kind: "feature", name: "Pocket" }] };

  it("se réédite : seul ce qui change part", () => {
    const v = { ...base, features, path: patternCurvePick(state) };
    assert.equal(featureEditor({ type_key: "boolean", curve_pattern: state }),
      "curve_pattern");
    assert.deepEqual(curvePatternPicks(v, state), {});
    assert.deepEqual(curvePatternValues(v, state), {});
    assert.deepEqual(curvePatternValues(
      { ...v, mode: "spacing", spacing: "15" }, state), { spacing: 15 });
    assert.deepEqual(curvePatternValues(v, { ...state, spacing: 15 }),
      { spacing: null });
    assert.deepEqual(curvePatternPicks(
      { ...v, path: { kind: "surface", name: "Curve" } }, state),
    { curve: "Curve" });
    assert.equal(curvePatternPicks({ ...v, path: null }, state), null);
  });

  it("ne remontre pas une arête disparue", () => {
    assert.deepEqual(patternCurvePick({ ...state, edges: [3, -1] }).edges,
      [3]);
  });
});
