import { afterEach, describe, it } from "node:test";
import assert from "node:assert/strict";

import {
  addCombineTools,
  combineBodies,
  combineConfirm,
  combineExtras,
  combineFinished,
  resetCombineTools,
} from "../../app/combine.js";
import {
  FEATURES, combineEditValues, combineToolRows,
} from "../../app/features.js";
import { featureEditor } from "../../app/editkind.js";

afterEach(() => {
  resetCombineTools();
});

const TREE = {
  bodies: [
    { name: "Body", label: "Pièce", active: true },
    { name: "Body001", label: "Outil", active: false },
  ],
  pieces: [{ name: "Piece", label: "Pièce rapportée" }],
};

describe("corps outils proposés", () => {
  it("les corps inactifs, sans outil de plugin", () => {
    assert.deepEqual(combineBodies(TREE), [["Body001", "Outil"]]);
    assert.deepEqual(combineBodies(null), []);
    assert.deepEqual(combineExtras(TREE), []);
  });

  it("les outils des plugins à part", () => {
    addCombineTools({
      options: (tree) => tree.pieces.map((p) => [p.name, p.label]),
    });
    assert.deepEqual(combineBodies(TREE), [["Body001", "Outil"]]);
    assert.deepEqual(combineExtras(TREE), [["Piece", "Pièce rapportée"]]);
  });

  it("un plugin cassé ou une entrée mal formée n'empêche rien", () => {
    addCombineTools({ options: () => { throw new Error("boum"); } });
    addCombineTools({ options: () => [["", "vide"], "texte", ["Seul"]] });
    addCombineTools({});
    assert.deepEqual(combineExtras(TREE), [["Seul", "Seul"]]);
  });
});

describe("Panneau Combiner", () => {
  const entry = FEATURES.find((f) => f.op === "add_boolean");
  const zone = (...names) => ({ kind: "body",
    items: names.map((name) => ({ kind: "body", name, label: name })) });
  const three = { bodies: [...TREE.bodies,
    { name: "Body002", label: "Autre", active: false }] };

  it("remplit la zone du seul autre corps, la laisse vide sinon", () => {
    const names = (tree, held) => combineToolRows(tree, held)[0].value.items
      .map((item) => item.name);
    assert.deepEqual(names(TREE), ["Body001"]);
    assert.deepEqual(names(three), []);
    assert.deepEqual(names(three, [{ name: "Body009", label: "Tenu" }]),
                     ["Body009"]);
  });

  it("refuse le corps actif, prend un corps tenu", () => {
    const [row] = combineToolRows(three, [{ name: "Body009", label: "Tenu" }]);
    assert.equal(row.allows({ name: "Body" }), false);
    assert.equal(row.allows({ name: "Body002" }), true);
    assert.equal(row.allows({ name: "Body009" }), true);
  });

  it("envoie tous les corps, null sans aucun", () => {
    assert.deepEqual(
      entry.build({ type: "fuse", tools: zone("Body001", "Body002") }),
      { op: "add_boolean",
        params: { tools: ["Body001", "Body002"], type: "fuse" } });
    assert.equal(entry.build({ type: "cut", tools: zone() }), null);
  });

  it("l'outil d'un plugin s'ajoute aux corps, ou est seul", () => {
    addCombineTools({ options: () => [["Piece", "Pièce"]] });
    assert.equal(combineToolRows(TREE)[1].value, "");
    assert.equal(combineToolRows({ bodies: [] })[1].value, "Piece");
    assert.deepEqual(entry.build({ type: "cut", tools: zone("Body001"),
                                   extra: "Piece" }).params.tools,
                     ["Body001", "Piece"]);
  });
});

describe("combineConfirm", () => {
  it("se tait sans plugin, rend la première question sinon", () => {
    assert.equal(combineConfirm(TREE, ["Body001"]), null);
    addCombineTools({ options: () => [], confirm: () => null });
    addCombineTools({ options: () => [], confirm: () => { throw new Error(); } });
    addCombineTools({
      options: () => [],
      confirm: (_tree, tool) => (tool === "Piece" ? "Long. Continuer ?" : null),
    });
    assert.equal(combineConfirm(TREE, ["Body001"]), null);
    assert.equal(combineConfirm(TREE, ["Piece"]), "Long. Continuer ?");
  });
});

describe("combineFinished", () => {
  it("prévient chaque plugin, avec l'arbre d'avant", () => {
    const seen = [];
    addCombineTools({
      options: () => [],
      finished: () => { throw new Error("boum"); },
    });
    addCombineTools({
      options: () => [],
      finished: (tree, tool, seconds) => seen.push([tree, tool, seconds]),
    });
    combineFinished(TREE, ["Piece", "Body001"], 2.5);
    assert.deepEqual(seen, [[TREE, "Piece", 2.5], [TREE, "Body001", 2.5]]);
  });
});

describe("Combiner réédité", () => {
  const spec = { type: "cut", tools: [{ name: "Body002", label: "Un" },
                                      { name: "Body003", label: "Deux" }] };
  const values = (type, ...names) => ({ type,
    tools: { items: names.map((name) => ({ name })) } });

  it("n'envoie que l'opération ou les corps qui changent", () => {
    assert.deepEqual(
      combineEditValues(values("cut", "Body003", "Body002"), spec), {});
    assert.deepEqual(
      combineEditValues(values("fuse", "Body002", "Body001"), spec),
      { type: "fuse", tools: ["Body002", "Body001"] });
    assert.deepEqual(combineEditValues(values("cut", "Body002"), spec),
                     { tools: ["Body002"] });
    assert.equal(combineEditValues(values("cut"), spec), null);
    // Un corps outil venu d'un module : l'opération seule.
    assert.deepEqual(combineEditValues({ type: "common" },
                                       { type: "cut", tools: null }),
                     { type: "common" });
  });

  it("se rouvre au double-clic", () => {
    assert.equal(featureEditor({ type_key: "boolean", combine: spec }),
                 "combine");
  });
});
