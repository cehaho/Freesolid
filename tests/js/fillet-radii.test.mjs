// Congé à plusieurs rayons : un rayon par élément choisi.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  FEATURES, filletEditRows, filletEditValues, filletRadii,
} from "../../app/features.js";
import { pickedElements } from "../../app/panel.js";

const sel = { kind: "edges", edges: [3, 7], faces: [2] };
const fillet = FEATURES.find((entry) => entry.button === "btn-fillet");

test("un élément par ligne : arêtes, puis faces", () => {
  assert.deepEqual(pickedElements(sel).map((i) => i.key), ["e3", "e7", "f2"]);
  assert.deepEqual(pickedElements({ kind: "face", face: 5 }),
    [{ key: "f5", kind: "face", id: 5 }]);
  assert.deepEqual(pickedElements(null), []);
});

test("les rayons vides prennent le rayon commun", () => {
  const v = { sel, radius: "3", multi: true,
              radii: { e3: "5", e7: " ", f2: "4,5", e99: "8" } };
  assert.deepEqual(filletRadii(v),
    [{ edge: 3, radius: 5 }, { face: 2, radius: 4.5 }]);
  assert.deepEqual(fillet.build(v).params, {
    edges: [3, 7], faces: [2], radius: 3,
    radii: [{ edge: 3, radius: 5 }, { face: 2, radius: 4.5 }] });
});

test("case décochée : un congé ordinaire", () => {
  const v = { sel, radius: "3", multi: false, radii: { e3: "5" } };
  assert.equal("radii" in fillet.build(v).params, false);
});

test("un rayon invalide bloque OK", () => {
  for (const bad of ["0", "-1", "abc", "2*L"]) {
    assert.equal(fillet.build({ sel, radius: "3", multi: true,
                                radii: { e3: bad } }), null);
  }
});

test("réédition : les rayons reviennent, seul le changement part", () => {
  const feature = { multi_fillet: { radius: 4,
                                    radii: [{ edge: 7, radius: 6 }] } };
  const rows = filletEditRows(feature);
  const v = Object.fromEntries(rows.map((row) => [row.key, row.value]));
  assert.equal(v.multi, true);
  assert.deepEqual(v.radii, { e7: "6" });
  v.sel = sel;
  assert.deepEqual(filletEditValues(v, feature), {});
  assert.deepEqual(filletEditValues({ ...v, radii: { e7: "6", e3: "2" } },
    feature), { radii: [{ edge: 3, radius: 2 }, { edge: 7, radius: 6 }] });
  assert.deepEqual(filletEditValues({ ...v, multi: false }, feature),
    { radii: [] });
  assert.equal(filletEditValues({ ...v, radii: { e7: "x" } }, feature), null);
  // Sans la pièce à son rang, les rayons par élément restent.
  assert.deepEqual(filletEditValues({ ...v, sel: undefined, radius: "5" },
    feature), { radius: 5 });
});

test("rayon variable : un rayon de fin par arête", () => {
  const v = { sel, radius: "3", multi: true,
              radii: { e3: "2", "e3-end": "6,5", "e7-end": "4" } };
  assert.deepEqual(filletRadii(v),
    [{ edge: 3, radius: 2, radius2: 6.5 }, { edge: 7, radius: 3, radius2: 4 }]);
  assert.deepEqual(filletRadii({ ...v, radii: { e3: "2", "e3-end": "2" } }),
    [{ edge: 3, radius: 2 }]);
  assert.equal(filletRadii({ ...v, radii: { "e3-end": "0" } }), null);
  assert.equal(filletRadii({ ...v, radius: "2*L" }), null);
});

test("réédition d'un rayon variable", () => {
  const feature = { multi_fillet: { radius: 4,
    radii: [{ edge: 7, radius: 2, radius2: 6 }] } };
  const v = Object.fromEntries(filletEditRows(feature).map(
    (row) => [row.key, row.value]));
  assert.deepEqual(v.radii, { e7: "2", "e7-end": "6" });
  v.sel = sel;
  assert.deepEqual(filletEditValues(v, feature), {});
  assert.deepEqual(filletEditValues({ ...v, radii: { e7: "2", "e7-end": "5" } },
    feature), { radii: [{ edge: 7, radius: 2, radius2: 5 }] });
  assert.deepEqual(filletEditValues({ ...v, radii: { e7: "2" } }, feature),
    { radii: [{ edge: 7, radius: 2 }] });
});
