// Arête d'un autre corps : direction d'une répétition de corps.

import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { FEATURES, patternEditGroups, patternEditValues } from "../../app/features.js";
import { edgeAtRank, edgeParams, edgePick } from "../../app/features/commun.js";
import { zoneTakes } from "../../app/panel.js";

const other = { kind: "otheredge", name: "Body001", label: "Socle", edges: [4] };
const linear = FEATURES.find((f) => f.button === "btn-linpattern");
const edgeRow = (groups) => groups.flatMap((g) => g.rows)
  .find((row) => row.key === "edge");

describe("arête d'un autre corps", () => {
  it("va de la zone au moteur et revient", () => {
    assert.deepEqual(edgeParams(other), { edge: 4, edge_body: "Body001" });
    assert.deepEqual(edgeParams({ kind: "edges", edges: [4] }), { edge: 4 });
    assert.equal(edgeParams(null), null);
    assert.deepEqual(edgePick({ edge: 4, edge_body: "Body001",
                                edge_label: "Socle" }), other);
    assert.deepEqual(edgePick({ edge: 0, edge_body: null }),
                     { kind: "edges", edges: [0] });
    assert.equal(edgePick({ edge: null }), null);
  });

  it("prend le nom du corps dans l'arbre au rang", () => {
    const tree = { bodies: [{ name: "Body001", label: "Extrusion1" }] };
    const state = { edge: 4, edge_body: "Body001", edge_label: "Congé3" };
    assert.equal(edgeAtRank(state, tree).edge_label, "Extrusion1");
    assert.equal(edgeAtRank(state, { bodies: [] }).edge_label, "Congé3");
  });

  it("n'entre que si on répète des corps", () => {
    const row = edgeRow(linear.groups({ lastTree: { bodies: [] } }));
    assert.equal(zoneTakes(row, "otheredge", other, { target: "bodies" }), true);
    assert.equal(zoneTakes(row, "otheredge", other, { target: "features" }), false);
    assert.equal(zoneTakes(row, "edges", null, { target: "features" }), true);
    const edit = (bodies) => edgeRow(patternEditGroups(
      { axis: "X" }, "linear_pattern", [], { bodies }));
    assert.equal(zoneTakes(edit(true), "otheredge", other, {}), true);
    assert.equal(zoneTakes(edit(false), "otheredge", other, {}), false);
  });

  it("le même numéro sur un autre corps est un changement", () => {
    const pattern = { axis: null, edge: 4, edge_body: "Body001", skip: [] };
    const values = (edge) => patternEditValues(
      { dirKind: "edge", edge, reversed: false }, pattern, "polar_pattern");
    assert.deepEqual(values(other), {});
    assert.deepEqual(values({ kind: "edges", edges: [4] }), { edge: 4 });
    assert.deepEqual(values({ ...other, name: "Body002" }),
                     { edge: 4, edge_body: "Body002" });
  });
});
