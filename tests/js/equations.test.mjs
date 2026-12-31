// Équations dans les panneaux de réédition : chaque rangée montre celle que
// le moteur garde, et une équation tapée part à sa place.

import { describe, it } from "node:test";
import assert from "node:assert/strict";

import { isEquation, negated, withEquations } from "../../app/equations.js";
import {
  filletEditRows, filletEditValues, patternEditGroups, patternEditValues,
  shellEditGroups, shellEditValues, tableOffsetsGroup, tableOffsetsValues,
  textEditValues, textRows, vertexChamferEditValues, vertexChamferRows,
} from "../../app/features.js";
import {
  bodyOpEditGroups, bodyOpEditValues,
} from "../../app/features/corps.js";
import {
  moveFaceEditValues, moveFaceGroups,
} from "../../app/features/faces.js";
import { extrudeEditValues, extrudeGroups } from
  "../../app/features/volumes.js";

const L = "2*Variables.L";

/** Un panneau rouvert : ses valeurs, ses rangées, ce qu'il envoie. */
function reopened(params, groups, values) {
  const panel = withEquations(params, groups, values);
  const rows = groups.flatMap((group) => group.rows);
  const v = Object.fromEntries(rows.filter((row) => row.key)
    .map((row) => [row.key, structuredClone(row.value ?? null)]));
  return { ...panel, v };
}

describe("écrire une équation", () => {
  it("la distingue d'un nombre", () => {
    for (const text of ["6", "6,5", " -2 ", "", null, 6]) {
      assert.equal(isEquation(text), false);
    }
    assert.equal(isEquation(L), true);
  });

  it("change son signe, aller et retour", () => {
    assert.equal(negated(L), `-(${L})`);
    assert.equal(negated(negated(L)), L);
    assert.equal(negated("-(a)+(b)"), "-(-(a)+(b))");
  });
});

describe("chanfrein de sommet", () => {
  const spec = { distances: [2, 6, 3] };
  const open = (params = []) => reopened(params,
    [{ rows: vertexChamferRows(spec) }],
    (v) => vertexChamferEditValues(v, spec));

  it("sans équation, rien ne change", () => {
    const { v, build } = open();
    assert.deepEqual(build(v), {});
    assert.deepEqual(build({ ...v, d1: "2,5" }), { distances: [2.5, 6, 3] });
  });

  it("une équation tapée part à sa place", () => {
    const { v, build, plain } = open();
    v.d2 = L;
    assert.deepEqual(build(v), { distances: [2, L, 3] });
    assert.equal(plain(v).d2, 6);
  });

  it("celle du moteur revient, reste, et se retire", () => {
    const { v, build } = open([{ key: "distances.1", value: 6, expr: L }]);
    assert.deepEqual([v.d1, v.d2, v.d3], [2, L, 3]);
    assert.deepEqual(build(v), {});
    // Une autre distance change : l'équation reste dans la liste.
    assert.deepEqual(build({ ...v, d3: 4 }), { distances: [2, L, 4] });
    // Le même nombre à sa place : l'équation s'en va.
    assert.deepEqual(build({ ...v, d2: "6" }), { distances: [2, 6, 3] });
  });

  it("une rangée qui ne sert pas n'envoie rien", () => {
    const { v, build } = open();
    assert.deepEqual(build({ ...v, vkind: "egale", d2: L }),
                     { distances: [2] });
  });

  it("une saisie fausse reste refusée", () => {
    const { v, build } = open();
    assert.equal(build({ ...v, d1: 0, d2: L }), null);
  });
});

describe("congé et coque à plusieurs valeurs", () => {
  const sel = { kind: "edges", edges: [3, 7], faces: [] };
  const feature = { multi_fillet: { radius: 2,
    radii: [{ edge: 3, radius: 5, radius2: 8 }] } };
  const open = (params) => reopened(params,
    [{ rows: [...filletEditRows(feature),
              { type: "selection", key: "sel", value: sel }] }],
    (v) => filletEditValues(v, feature));

  it("un rayon d'arête et le rayon commun", () => {
    const { v, build } = open([
      { key: "radius", value: 2, expr: "Variables.R" },
      { key: "radii.e3.radius2", value: 8, expr: L }]);
    assert.equal(v.radius, "Variables.R");
    assert.deepEqual(v.radii, { e3: "5", "e3-end": L });
    assert.deepEqual(build(v), {});
    assert.deepEqual(build({ ...v, radii: { ...v.radii, e7: "Variables.R" } }),
      { radii: [{ edge: 3, radius: 5, radius2: L },
                { edge: 7, radius: "Variables.R" }] });
    assert.deepEqual(build({ ...v, radius: "2" }), { radius: 2 });
  });

  it("l'épaisseur d'une face", () => {
    const shell = { shell: { thickness: 2, outward: false,
      thicknesses: [{ face: 4, thickness: 3 }] } };
    const { v, build } = reopened(
      [{ key: "thicknesses.f4.thickness", value: 3, expr: L }],
      [...shellEditGroups(shell), { rows: [{ type: "selection",
        key: "faces", value: { items: [{ kind: "face", face: 1 }] } }] }],
      (values) => shellEditValues(values, shell));
    assert.equal(Object.values(v.thicks)[0], L);
    assert.deepEqual(build(v), {});
  });
});

describe("volumes", () => {
  it("texte : taille et position", () => {
    const text = { text: "AB", size: 6, depth: 1, x: 0, y: 2, face: 5,
                   emboss: false };
    const { v, build } = reopened([{ key: "size", value: 6, expr: L }],
      [{ rows: textRows(text) }], (values) => textEditValues(values, text));
    assert.equal(v.size, L);
    assert.deepEqual(build(v), {});
    assert.deepEqual(build({ ...v, x: "Variables.X" }), { x: "Variables.X" });
  });

  it("une distance affichée sans son signe", () => {
    const state = { mode: "offset", distance: -6, faces: [2],
                    tangent: false };
    const zone = { kind: "face", items: [{ kind: "face", face: 2 }] };
    const { v, build } = reopened([{ key: "distance", value: -6, expr: L }],
      moveFaceGroups(state),
      (values) => moveFaceEditValues({ ...values, faces: zone }, state));
    assert.ok([L, `-(${L})`].includes(v.distance));
    assert.deepEqual(build(v), {});
  });

  it("échelle et déplacement de corps", () => {
    const scale = { factor: 2, about: "centroid" };
    const one = reopened([], bodyOpEditGroups("scale", scale),
      (v) => bodyOpEditValues("scale", v, scale));
    assert.deepEqual(one.build({ ...one.v, factor: L }),
                     { factor: L, about: "centroid" });
    const move = { mode: "translate", dx: 5, dy: 0, dz: 0, copies: 2 };
    const two = reopened([{ key: "dx", value: 5, expr: L }],
      bodyOpEditGroups("move", move),
      (v) => bodyOpEditValues("move", v, move));
    assert.equal(two.v.dx, L);
    assert.deepEqual(two.build(two.v), {});
    assert.deepEqual(two.build({ ...two.v, copies: "Variables.N" }),
      { mode: "translate", dx: L, dy: 0, dz: 0, copies: "Variables.N" });
  });

  it("dépouille vers l'extérieur : l'équation change de signe", () => {
    const feature = { type_key: "pad", params: [
      { key: "length", value: 10 }, { key: "taper", value: -5, expr: L }],
    extrude: { cond: "borgne", midplane: false, reversed: false, taper: -5,
               taper2: 0, offset: 0, start: "esquisse" } };
    const { v, build } = reopened(feature.params,
      extrudeGroups("pad", { ...feature.extrude, length: 10,
                             taper: 5, taperOut: true }),
      (values) => extrudeEditValues(values, feature));
    assert.equal(v.taper, negated(L));
    assert.deepEqual(build(v), {});
    assert.deepEqual(build({ ...v, taper: "Variables.A" }),
                     { taper: "-(Variables.A)" });
  });
});

describe("répétitions", () => {
  it("table : une coordonnée", () => {
    const before = [[20, 0, 0], [40, 0, 0]];
    const { v, build } = reopened([{ key: "offsets.0.0", value: 20, expr: L }],
      [tableOffsetsGroup(before)], (values) =>
        tableOffsetsValues(values, before));
    assert.deepEqual(v.offsets, [[L, 0, 0], [40, 0, 0]]);
    assert.deepEqual(build(v), {});
    v.offsets[1][1] = "Variables.Y";
    assert.deepEqual(build(v),
      { offsets: [[L, 0, 0], [40, "Variables.Y", 0]] });
  });

  it("deuxième direction : la distance et le nombre", () => {
    const pattern = { axis: "X", mode: "extent", reversed: false, dir2: true,
                      axis2: "Y", reversed2: false, length2: 20, count2: 3 };
    const { v, build } = reopened([{ key: "count2", value: 3, expr: L }],
      patternEditGroups(pattern, "linear_pattern"),
      (values) => patternEditValues(values, pattern, "linear_pattern"));
    assert.equal(v.count2, L);
    assert.deepEqual(build(v), {});
    assert.deepEqual(build({ ...v, length2: "Variables.D" }),
                     { length2: "Variables.D" });
  });
});
