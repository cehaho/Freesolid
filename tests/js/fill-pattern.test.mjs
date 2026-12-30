import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  FEATURES, curvePatternBuild, drivenSkipValues, fillPatternBuild,
  fillPatternGroups, fillPatternProblem, fillPatternValues,
  sketchPatternBuild, tablePatternBuild,
} from "../../app/features.js";
import { featureEditor } from "../../app/editkind.js";

const base = { face: { kind: "face", face: 5 }, layout: "hex",
               spacing: "10", margin: "2", dirKind: "auto" };
const skipped = { items: [{ at: [2, 0] }, { at: [-1, 3] }] };
const values = (groups) => Object.fromEntries(
  groups.flatMap((g) => g.rows).map((row) => [row.key, row.value]));

describe("répétition de remplissage", () => {
  it("envoie la face, la trame et la direction", () => {
    assert.deepEqual(fillPatternBuild(base), { op: "add_fill_pattern",
      params: { face: 5, layout: "hex", spacing: 10, margin: 2 } });
    assert.deepEqual(fillPatternBuild({ ...base, dirKind: "axis", axis: "Y",
      skipped, features: { items: [{ name: "Pocket" }] } }).params,
    { face: 5, layout: "hex", spacing: 10, margin: 2, axis: "Y",
      features: ["Pocket"], skip: [[-1, 3], [2, 0]] });
    assert.equal(fillPatternBuild({ ...base, dirKind: "edge",
      edge: { kind: "edges", edges: [7] } }).params.edge, 7);
  });

  it("attend une face, un pas et une direction", () => {
    assert.equal(fillPatternBuild({ ...base, face: null }), null);
    assert.equal(fillPatternProblem({ ...base, face: null }).tone, "guide");
    assert.equal(fillPatternBuild({ ...base, spacing: "0" }), null);
    assert.equal(fillPatternBuild({ ...base, margin: "-1" }), null);
    assert.equal(fillPatternBuild({ ...base, dirKind: "edge" }), null);
    assert.equal(fillPatternProblem({ ...base, dirKind: "edge" }).tone,
      "guide");
  });

  it("prend la face choisie avant la commande", () => {
    const entry = FEATURES.find((e) => e.button === "btn-fill-pattern");
    const groups = entry.groups({ selection: (accepts) =>
      (accepts.includes("face") ? { kind: "face", face: 3 } : null) });
    assert.equal(values(groups).face.face, 3);
    assert.equal(values(groups).dirKind, "auto");
  });

  const state = { face: 5, layout: "hex", spacing: 10, margin: 2,
                  axis: null, edge: null, skip: [[2, 0]],
                  features: ["Pocket"] };

  it("se réédite : seul ce qui change part", () => {
    assert.equal(featureEditor({ type_key: "boolean", fill_pattern: state }),
      "fill_pattern");
    const v = { ...base, ...values(fillPatternGroups(state)),
                skipped: { items: [{ at: [2, 0] }] } };
    assert.deepEqual(fillPatternValues(v, state), {});
    assert.deepEqual(fillPatternValues({ ...v, spacing: "12", skipped: null },
      state), { spacing: 12, skip: [] });
    assert.deepEqual(fillPatternValues({ ...v, dirKind: "axis", axis: "Y" },
      state), { axis: "Y" });
    // Revenir à la direction automatique.
    assert.deepEqual(fillPatternValues(v, { ...state, edge: 4 }),
      { axis: null });
  });

  it("montre la direction gardée, et une arête disparue à re-cliquer", () => {
    const axis = values(fillPatternGroups({ ...state, axis: "Y" }));
    assert.deepEqual([axis.dirKind, axis.axis], ["axis", "Y"]);
    const datum = values(fillPatternGroups(
      { ...state, axis: "datum:DatumLine", axis_label: "Axe1" }));
    assert.equal(datum.dirKind, "edge");
    assert.equal(datum.edge.name, "DatumLine");
    const lost = values(fillPatternGroups({ ...state, edge: -1 }));
    assert.equal(lost.dirKind, "edge");
    assert.equal(lost.edge ?? null, null);
  });
});

describe("occurrences à sauter par esquisse, table et courbe", () => {
  it("partent avec la répétition", () => {
    const one = { items: [{ at: [2, 0] }] };
    assert.deepEqual(sketchPatternBuild({ skipped: one }).params,
      { skip: [[2, 0]] });
    assert.deepEqual(tablePatternBuild({ offsets: [[1, 0, 0]],
      skipped: one }).params.skip, [[2, 0]]);
    assert.deepEqual(curvePatternBuild({ count: "4", mode: "even",
      path: { kind: "edges", edges: [3] }, skipped: one }).params.skip,
    [[2, 0]]);
  });

  it("ne partent à la réédition que changées", () => {
    const v = { skipped: { items: [{ at: [2, 0] }] } };
    assert.deepEqual(drivenSkipValues(v, { skip: [[2, 0]] }), {});
    assert.deepEqual(drivenSkipValues({}, { skip: [[2, 0]] }), { skip: [] });
    assert.deepEqual(drivenSkipValues(v, {}), { skip: [[2, 0]] });
  });
});
