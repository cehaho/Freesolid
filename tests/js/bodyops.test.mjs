// Corps entiers : panneaux de déplacer/copier, échelle, fractionner et
// pièce insérée (app/features/corps.js), création et réédition.

import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { featureEditor } from "../../app/editkind.js";
import { FEATURES } from "../../app/features.js";
import {
  bodyOpBodiesValues, bodyOpEditGroups, bodyOpEditValues, bodyOpEditZone,
  moveParams, scaleParams, splitParams,
} from "../../app/features/corps.js";
import { insertPartEntry } from "../../app/insertpart.js";

const tree = { bodies: [
  { name: "Body", label: "Extrusion1", active: true, has_solid: true },
  { name: "Body001", label: "Extrusion2", active: false, has_solid: true },
  { name: "Body002", label: "Corps", active: false, has_solid: false },
] };

const values = (groups) => Object.fromEntries(
  groups.flatMap((g) => g.rows).filter((r) => r.key)
    .map((r) => [r.key, r.value]));

const entryOf = (op) => FEATURES.find((e) => e.op === op);

describe("corps entiers : création", () => {
  it("la zone part du corps actif et refuse un corps vide", () => {
    const entry = entryOf("add_move_bodies");
    const groups = entry.groups({ lastTree: tree });
    // Sur une pièce vide, le panneau s'ouvre et dit de choisir un corps.
    assert.equal(entry.invalid(values(entry.groups({ lastTree: null }))),
                 "Choisissez au moins un corps");
    const [zone] = groups[0].rows;
    assert.deepEqual(zone.value.items.map((i) => i.name), ["Body"]);
    assert.equal(zone.allows({ name: "Body001" }), true);
    assert.equal(zone.allows({ name: "Body002" }), false);
    // Rien ne bouge encore : pas d'aperçu, et le panneau dit quoi faire.
    const v = values(groups);
    assert.equal(entry.build(v), null);
    assert.equal(entry.invalid(v), "Indiquez un déplacement");
    assert.deepEqual(entry.build({ ...v, dx: 5 }), {
      op: "add_move_bodies",
      params: { bodies: ["Body"], mode: "translate", dx: 5, dy: 0, dz: 0,
                copies: 0 } });
  });

  it("tourner autour d'un axe ou d'une arête, avec des copies", () => {
    const v = { mode: "rotate", angle: 90, dirKind: "axis", axis: "X",
                about: "origin", copy: true, copies: 3 };
    assert.deepEqual(moveParams(v), { mode: "rotate", angle: 90, axis: "X",
                                      about: "origin", copies: 3 });
    assert.equal(moveParams({ ...v, dirKind: "edge" }), null);
    assert.deepEqual(
      moveParams({ ...v, dirKind: "edge", edge: { edges: [4] } }),
      { mode: "rotate", angle: 90, edge: 4, copies: 3 });
    // L'arête d'un autre corps part avec son nom.
    assert.deepEqual(moveParams({ ...v, dirKind: "edge",
      edge: { kind: "otheredge", edges: [4], name: "Body001" } }),
    { mode: "rotate", angle: 90, edge: 4, edge_body: "Body001", copies: 3 });
    assert.equal(moveParams({ ...v, copies: 1.5 }), null);
    assert.equal(moveParams({ ...v, angle: 0 }), null);
  });

  it("échelle d'un facteur ou par axe", () => {
    assert.deepEqual(scaleParams({ uniform: true, factor: 2 }),
                     { factor: 2, about: "centroid" });
    assert.equal(scaleParams({ uniform: true, factor: 1 }), null);
    assert.deepEqual(
      scaleParams({ uniform: false, fx: 1, fy: 1, fz: 3, about: "origin" }),
      { fx: 1, fy: 1, fz: 3, about: "origin" });
    assert.equal(scaleParams({ uniform: false, fx: 1, fy: 0, fz: 3 }), null);
  });

  it("fractionner : un plan d'origine, un plan de référence, une surface",
    () => {
      assert.deepEqual(splitParams({ plane: "XZ" }), { plane: "XZ" });
      assert.equal(splitParams({ plane: "pick", tool: null }), null);
      assert.deepEqual(splitParams(
        { plane: "pick", tool: { kind: "surface", name: "Surface" } }),
      { surface: "Surface" });
      // Un plan choisi avant la commande est déjà l'outil.
      const datum = { kind: "datum", name: "DatumPlane", label: "Plan1" };
      const v = values(entryOf("add_split_bodies").groups(
        { lastTree: tree, selection: () => datum }));
      assert.deepEqual(splitParams(v), { datum: "DatumPlane" });
    });

  it("insérer une pièce : le fichier choisi, et sa position", () => {
    const entry = insertPartEntry("/tmp/goupille.FCStd");
    const v = values(entry.groups({}));
    assert.deepEqual(entry.build({ ...v, z: 5 }), { op: "add_part",
      params: { path: "/tmp/goupille.FCStd", x: 0, y: 0, z: 5 } });
  });
});

describe("corps entiers : réédition", () => {
  const states = {
    move: { mode: "rotate", dx: 0, dy: 0, dz: 0, angle: 30, axis: "Z",
            edge: 7, about: "centroid", copies: 2, bodies: ["Body"] },
    scale: { factor: 1, fx: 1, fy: 2, fz: 3, about: "origin",
             bodies: ["Body"] },
    split: { plane: null, datum: null, surface: "Surface",
             tool_label: "Surface1", bodies: ["Body"] },
    insert: { x: 1, y: 2, z: 3, file: "goupille.FCStd", bodies: [] },
  };

  it("la ligne de l'arbre se rouvre", () => {
    assert.equal(featureEditor({ type_key: "body_op", body_op: "move",
                                 has_params: false }), "body_op");
  });

  it("rouvert sans rien toucher : rien ne part", () => {
    for (const [kind, state] of Object.entries(states)) {
      const v = values(bodyOpEditGroups(kind, state));
      assert.deepEqual(bodyOpEditValues(kind, v, state), {}, kind);
    }
  });

  it("l'arête d'un autre corps se rouvre, et le même numéro ailleurs "
    + "est une autre arête", () => {
    const state = { ...states.move, edge_body: "Body001",
                    edge_label: "Socle" };
    const v = values(bodyOpEditGroups("move", state));
    assert.deepEqual(v.edge, { kind: "otheredge", edges: [7],
                               name: "Body001", label: "Socle" });
    assert.deepEqual(bodyOpEditValues("move", v, state), {});
    const own = { mode: "rotate", angle: 30, edge: 7, copies: 2 };
    assert.deepEqual(bodyOpEditValues("move",
      { ...v, edge: { kind: "edges", edges: [7] } }, state), own);
    assert.deepEqual(bodyOpEditValues("move", v, states.move),
      { ...own, edge_body: "Body001" });
  });

  it("un réglage remplacé part avec ses voisins", () => {
    const edit = (kind, change) => bodyOpEditValues(kind, {
      ...values(bodyOpEditGroups(kind, states[kind])), ...change },
    states[kind]);
    assert.deepEqual(edit("move", { dirKind: "axis" }),
      { mode: "rotate", angle: 30, axis: "Z", about: "centroid", copies: 2 });
    assert.equal(edit("move", { copy: false }).copies, 0);
    assert.deepEqual(edit("scale", { uniform: true, factor: 3 }),
                     { factor: 3, about: "origin" });
    assert.deepEqual(edit("split", { plane: "XY" }), { plane: "XY" });
    assert.deepEqual(edit("insert", { reload: true }), { reload: true });
    assert.deepEqual(edit("insert", { x: 9 }), { x: 9, y: 2, z: 3 });
  });

  it("la zone garde ses corps, vide elle bloque", () => {
    const row = bodyOpEditZone(() => tree, states.move);
    assert.deepEqual(row.value.items,
                     [{ kind: "body", name: "Body", label: "Extrusion1" }]);
    const pick = (...names) => ({ bodies: { items: names.map(
      (name) => ({ name })) } });
    assert.deepEqual(bodyOpBodiesValues(pick("Body"), states.move), {});
    assert.deepEqual(bodyOpBodiesValues(pick("Body", "Body001"), states.move),
                     { bodies: ["Body", "Body001"] });
    assert.equal(bodyOpBodiesValues(pick(), states.move), null);
  });
});
