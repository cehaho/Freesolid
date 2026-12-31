// Corps partout : répéter des corps par esquisse, table, courbe ou
// remplissage, couper par une face, enregistrer chaque corps.

import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { FEATURES, availableSketches } from "../../app/features.js";
import {
  bodyOpEditGroups, bodyOpEditValues, bodyOpIcon, bodyOpProblem, splitParams,
} from "../../app/features/corps.js";
import { edgeSetPick, zoneTakes } from "../../app/panel.js";
import {
  saveBodiesPanel, saveBodiesParams, savedBodiesText,
} from "../../app/savebodies.js";

const tree = { bodies: [
  { name: "Body", label: "Plaque", active: false, has_solid: true },
  { name: "Body001", label: "Pion", active: true, has_solid: true },
  { name: "Body002", label: "Caché", has_solid: true, hidden: true },
] };

const rowsOf = (groups) => groups.flatMap((g) => g.rows);
const values = (groups) => Object.fromEntries(
  rowsOf(groups).filter((r) => r.key).map((r) => [r.key, r.value]));
const entryOf = (button) => FEATURES.find((e) => e.button === button);
const opened = (button) => {
  const entry = entryOf(button);
  return [entry, { ...values(entry.groups({ lastTree: tree })),
                   target: "bodies" }];
};
const otherFace = { kind: "otherface", face: 5, name: "Body",
                    label: "Plaque" };
const otherEdge = (...edges) => ({ kind: "otheredge", edges, name: "Body",
                                   label: "Plaque" });

describe("répéter des corps partout", () => {
  it("par table : le corps actif, une copie par ligne", () => {
    const [entry, v] = opened("btn-table-pattern");
    assert.deepEqual(entry.build(v), { op: "add_repeat_bodies",
      params: { by: "table", bodies: ["Body001"], offsets: [[20, 0, 0]] } });
    assert.equal(entry.build({ ...v, sources: null }), null);
    assert.equal(entry.invalid({ ...v, sources: null }),
                 "Choisissez au moins un corps à répéter");
    // Des fonctions : comme avant.
    assert.equal(entry.build({ ...v, target: "features" }).op,
                 "add_table_pattern");
  });

  it("par esquisse : l'esquisse choisie, les copies sautées", () => {
    const entry = entryOf("btn-sketch-pattern");
    const ctx = { lastTree: tree, selectedSketch: { name: "Sketch002" } };
    const v = { ...values(entry.groups(ctx)), target: "bodies",
                skipped: { items: [{ at: [2, 0] }] } };
    assert.deepEqual(entry.build(v, ctx).params,
      { by: "sketch", bodies: ["Body001"], skip: [[2, 0]],
        sketch: "Sketch002" });
  });

  it("sur l'arête d'un autre corps", () => {
    const [entry, v] = opened("btn-curve-pattern");
    const path = rowsOf(entry.groups({ lastTree: tree }))
      .find((r) => r.key === "path");
    assert.equal(zoneTakes(path, "otheredge", null, v), true);
    assert.equal(zoneTakes(path, "otheredge", null,
                           { target: "features" }), false);
    const on = { ...v, path: otherEdge(3, 4) };
    const { params } = entry.build(on);
    assert.deepEqual([params.by, params.edges, params.edge_body],
                     ["curve", [3, 4], "Body"]);
    assert.equal(entry.build({ ...on, target: "features" }), null);
  });

  it("sur la face d'un autre corps, l'arête du même", () => {
    const [entry, v] = opened("btn-fill-pattern");
    const on = { ...v, face: otherFace };
    const { params } = entry.build(on);
    assert.deepEqual([params.by, params.face, params.face_body],
                     ["fill", 5, "Body"]);
    assert.equal(entry.build({ ...on, target: "features" }), null);
    const along = { ...on, dirKind: "edge" };
    assert.equal(entry.build({ ...along, edge: otherEdge(2) }).params.edge, 2);
    const wrong = { ...along, edge: { kind: "edges", edges: [2] } };
    assert.equal(entry.build(wrong), null);
    assert.equal(entry.invalid(wrong).text,
                 "Cliquez une arête du même corps que la face");
  });

  it("d'un clic à l'autre, la zone garde les arêtes d'un seul corps", () => {
    let v = edgeSetPick({ kind: "edges", edges: [1] }, "otheredge",
                        otherEdge(3));
    v = edgeSetPick(v, "otheredge", otherEdge(4));
    assert.deepEqual(v.edges, [3, 4]);
    v = edgeSetPick(v, "otheredge", otherEdge(3));
    assert.deepEqual(v.edges, [4]);
    assert.equal(edgeSetPick(v, "otheredge", otherEdge(4)), null);
    assert.deepEqual(edgeSetPick(v, "edges", { edges: [9] }).edges, [9]);
  });

  it("l'esquisse qu'une répétition de corps suit n'est plus libre", () => {
    const sketch = (name, extra) => ({ name, type_key: "sketch", ...extra });
    assert.deepEqual(availableSketches({ features: [
      sketch("A"), sketch("B", { taken: true })] }).map((f) => f.name), ["A"]);
  });
});

describe("rééditer une répétition de corps", () => {
  const states = {
    sketch: { by: "sketch", sketch: "Sketch002", skip: [[2, 0]] },
    table: { by: "table", offsets: [[20, 0, 0], [40, 0, 0]], skip: [] },
    curve: { by: "curve", edges: [3], edge_body: "Body", edge_label: "Plaque",
             curve: null, count: 5, spacing: null, reversed: false,
             align: "follow", skip: [] },
    fill: { by: "fill", face: 5, face_body: "Body", face_label: "Plaque",
            spacing: 10, margin: 2, layout: "hex", axis: null, edge: 2,
            skip: [[1, 0]] },
  };
  const panel = (by, change = {}) => bodyOpEditValues("repeat", {
    ...values(bodyOpEditGroups("repeat", states[by])), ...change },
  states[by]);

  it("sans rien changer, rien ne part", () => {
    for (const by of Object.keys(states)) assert.deepEqual(panel(by), {}, by);
  });

  it("seul ce qui change part", () => {
    assert.deepEqual(panel("sketch", { skipped: null }), { skip: [] });
    assert.deepEqual(panel("table", { offsets: [[30, 0, 0]] }),
                     { offsets: [[30, 0, 0]] });
    assert.deepEqual(panel("curve", { count: 7 }), { count: 7 });
    assert.deepEqual(panel("curve", { path: { kind: "edges", edges: [3] } }),
                     { edges: [3] });
    assert.deepEqual(panel("fill", { spacing: 12 }), { spacing: 12 });
    // Une autre face, d'un autre corps : la direction part avec elle.
    assert.deepEqual(panel("fill", { face: { kind: "face", face: 5 },
                                     dirKind: "auto" }),
                     { face: 5, axis: null });
  });

  it("dit ce qui manque, et a l'icône de son genre", () => {
    assert.equal(panel("curve", { path: null }), null);
    assert.equal(bodyOpProblem("repeat", { path: null }, states.curve).tone,
                 "guide");
    assert.equal(bodyOpProblem("repeat", { offsets: [] }, states.table),
                 "Ajoutez au moins une copie");
    assert.equal(bodyOpIcon({ body_op: "repeat", op_state: states.fill }),
                 "fill_pattern");
    assert.equal(bodyOpIcon({ body_op: "split" }), "split_bodies");
  });
});

describe("couper par une face", () => {
  it("la face du corps actif, ou celle d'un autre", () => {
    const pick = (tool) => splitParams({ plane: "pick", tool });
    assert.deepEqual(pick({ kind: "face", face: 0 }), { face: 0 });
    assert.deepEqual(pick(otherFace), { face: 5, face_body: "Body" });
    assert.equal(pick(null), null);
  });

  it("se réédite avec sa face", () => {
    const state = { face: 5, face_body: "Body", face_label: "Plaque",
                    bodies: ["Body001"] };
    const v = values(bodyOpEditGroups("split", state));
    assert.deepEqual([v.plane, v.tool.kind], ["pick", "otherface"]);
    assert.deepEqual(bodyOpEditValues("split", v, state), {});
    assert.deepEqual(bodyOpEditValues("split",
      { ...v, tool: { kind: "face", face: 5 } }, state), { face: 5 });
  });
});

describe("enregistrer les corps", () => {
  it("part des corps qui se voient", () => {
    const spec = saveBodiesPanel(() => tree);
    const v = values(spec.groups);
    assert.deepEqual(saveBodiesParams(v),
                     { bodies: ["Body", "Body001"], assembly: true });
    assert.equal(spec.hint(v), null);
    assert.equal(spec.hint({ ...v, bodies: null }),
                 "Choisissez au moins un corps");
  });

  it("nomme les fichiers écrits, sous Windows aussi", () => {
    const tr = (text, args) => text.replace("{names}", args.names);
    assert.equal(savedBodiesText({ files: ["C:\\p\\a - Pion.FCStd"],
                                   assembly: "/p/a - Assemblage.FCStd" }, tr),
    "Écrits à côté de la pièce : a - Pion.FCStd, a - Assemblage.FCStd.");
  });
});
