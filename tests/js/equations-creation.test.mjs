// Équations tapées à la création : toute rangée de nombre d'un panneau de
// FEATURES en prend une, qui part à sa place dans la requête.

import { describe, it } from "node:test";
import assert from "node:assert/strict";

import { creationEquations } from "../../app/equations.js";
import { FEATURES, holeGroups, holeParams } from "../../app/features.js";
import { insertPartEntry } from "../../app/insertpart.js";
import { stepped } from "../../app/panel.js";
import { datumPlaneBuild, datumPlaneGroups } from "../../app/refgeom.js";

const L = "2*Variables.L";

const rowsOf = (groups) => groups.flatMap((group) => group.rows ?? []);

/** Une zone remplie d'un choix qui convient à tout genre. */
function picked(row) {
  const kind = (row.accepts ?? ["face"])[0];
  // Des zones d'esquisse excluent la paroi mince : vide, le profil entier.
  if (kind === "zone") return { kind, items: [] };
  if (row.edgeSet || kind === "edges") {
    return { kind: "edges", edges: [3, 4], faces: [] };
  }
  const item = { kind, face: 1, edge: 3, label: "x", surface: "Surf",
                 name: kind === "sketch" ? "Sketch" : "B2",
                 x: 1, y: 2, z: 3, at: [1, 2, 3], normal: [0, 0, 1] };
  return row.multiple ? { kind, items: [item] } : item;
}

function filled(rows) {
  return Object.fromEntries(rows.filter((row) => row.key).map((row) =>
    [row.key, row.type === "selection" ? picked(row)
      : row.type === "text" ? row.value || "Ab"
        : row.type === "points" && !row.value?.length ? [[1, 2, 3, 4]]
          : row.value ?? null]));
}

/** Les choix des listes et des cases, par un puis par deux. */
function choices(rows) {
  const one = rows.flatMap((row) => (row.type === "check"
    ? [true, false].map((on) => [row.key, on])
    : row.type === "select" ? row.options.map(([value]) => [row.key, value])
      : []));
  return [[], ...one.map((a) => [a]),
    ...one.flatMap((a, i) => one.slice(i + 1).map((b) => [a, b]))];
}

describe("toute rangée de nombre prend une équation à la création", () => {
  const sketch = { name: "Sketch", label: "S", type_key: "sketch",
                   free: true, profile: { count: 1 } };
  const ctx = {
    lastTree: { features: [sketch], sketches: [sketch],
                surfaces: [{ name: "Surf", label: "s" }],
                bodies: [{ name: "Body", label: "b" },
                         { name: "B2", label: "c" }] },
    engineInfo: {}, selection: () => null, selectedSketch: "Sketch",
    lastFaceHit: null,
  };
  // Deux angles d'au plus 360° ; un profil autre que la trajectoire.
  const given = { angle2: { angle: 90 },
                  twist: { profile: { kind: "sketch", name: "Profil" } } };
  for (const entry of [...FEATURES, insertPartEntry("/p.FCStd")]) {
    const keys = rowsOf(entry.groups(ctx))
      .filter((row) => row.type === "number").map((row) => row.key);
    for (const key of new Set(keys)) {
      it(`${entry.op} : ${key}`, () => {
        const groups = entry.groups(ctx);
        const rows = rowsOf(groups);
        const { build } = creationEquations(
          groups, (v) => entry.build(v, ctx));
        const shown = (v) => groups.some((group) =>
          (!group.showIf || group.showIf(v)) && (group.rows ?? []).some(
            (row) => row.key === key && (!row.showIf || row.showIf(v))));
        let sent = 0;
        for (const choice of choices(rows)) {
          const v = { ...filled(rows), ...given[key],
                      ...Object.fromEntries(choice), [key]: L };
          const built = build(v);
          if (!built || !shown(v)) continue;
          const text = JSON.stringify(built.params);
          assert.match(text, /\{"expr":"(-\()?2\*Variables\.L\)?"\}/,
                       `${JSON.stringify(choice)} ${text}`);
          sent += 1;
        }
        assert.ok(sent > 0);
      });
    }
  }
});

describe("la saisie d'une création", () => {
  const plane = (source) => {
    const groups = datumPlaneGroups({});
    const v = { ...Object.fromEntries(rowsOf(groups).filter((row) => row.key)
      .map((row) => [row.key, row.value ?? null])), base: "XY" };
    return { v, ...creationEquations(groups, datumPlaneBuild, source) };
  };

  it("sans équation, rien ne change ; une virgule reste un nombre", () => {
    const { v, build } = plane();
    assert.deepEqual(build({ ...v, offset: "6,5" }),
                     datumPlaneBuild({ ...v, offset: 6.5 }));
  });

  it("une équation est une case vide pour la flèche de la vue", () => {
    const { v, build, typed } = plane();
    assert.deepEqual(build({ ...v, offset: L }).params.offset, { expr: L });
    assert.equal(typed({ ...v, offset: L }).offset, "");
    assert.equal(typed({ ...v, offset: "7" }).offset, "7");
  });

  it("le panneau vérifie la valeur de l'équation", async () => {
    // Un trou de 20 : un lamage de 2*L (30) va, celui par défaut non.
    const groups = holeGroups();
    let read;
    const changed = new Promise((done) => { read = done; });
    const asked = [];
    const { build } = creationEquations(groups, (v) => {
      const params = holeParams(v);
      return params && { op: "add_hole", params };
    }, { changed: () => read(),
         evaluate: async (text) => { asked.push(text); return 30; } });
    const rows = rowsOf(groups);
    const v = { ...filled(rows), cut: "lamage", diameter: "20",
                cutDiameter: L };
    build(v);
    build(v);
    await changed;
    assert.deepEqual(asked, [L]);
    assert.deepEqual(build(v)?.params.cut_diameter, { expr: L });
  });
});

describe("flèches du clavier dans une rangée", () => {
  it("un pas de plus ou de moins, pas sous le minimum", () => {
    assert.equal(stepped("5", "ArrowUp", {}), "6");
    assert.equal(stepped("0,1", "ArrowUp", { step: 0.2 }), "0.3");
    assert.equal(stepped("2", "ArrowDown", { min: 2, step: 1 }), null);
    assert.equal(stepped(L, "ArrowUp", {}), null);
    assert.equal(stepped("5", "a", {}), null);
  });
});
