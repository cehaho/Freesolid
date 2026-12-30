// Coque à plusieurs épaisseurs : une épaisseur par face choisie.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  FEATURES, shellEditGroups, shellEditValues, shellFacesPick, shellThicknesses,
} from "../../app/features.js";
import { pickedElements } from "../../app/panel.js";

const shell = FEATURES.find((entry) => entry.button === "btn-shell");
const zone = shellFacesPick;

test("une ligne par face de la zone", () => {
  assert.deepEqual(pickedElements(zone([4, 2])), [
    { key: "f4", kind: "face", id: 4 }, { key: "f2", kind: "face", id: 2 }]);
  assert.deepEqual(pickedElements({ items: [] }), []);
});

test("création : vide, la face prend l'épaisseur commune", () => {
  const v = { faces: zone([5]), thickness: "2", outward: false,
              thick: zone([4, 2, 1]), thicks: { f4: "6,5", f2: " ", f9: "3" } };
  assert.deepEqual(shell.build(v).params, {
    faces: [5], thickness: 2, outward: false,
    thicknesses: [{ face: 4, thickness: 6.5 }] });
  assert.equal("thicknesses" in shell.build({ ...v, thicks: {} }).params,
    false);
  for (const bad of ["0", "-1", "abc", "2*L"]) {
    assert.equal(shell.build({ ...v, thicks: { f4: bad } }), null);
  }
});

test("une face ouverte n'a pas d'épaisseur", () => {
  assert.deepEqual(shellThicknesses({ faces: zone([4]), thick: zone([4, 1]),
    thicks: { f4: "6", f1: "3" } }), [{ face: 1, thickness: 3 }]);
});

test("réédition : seul le changement part", () => {
  const feature = { shell: { outward: false, thickness: 2, faces: [5],
    thicknesses: [{ face: 4, thickness: 6 }] } };
  const v = Object.fromEntries(shellEditGroups(feature)
    .flatMap((group) => group.rows).map((row) => [row.key, row.value]));
  assert.equal(v.thickness, 2);
  assert.deepEqual(v.thicks, { f4: "6" });
  v.faces = zone([5]);
  assert.deepEqual(shellEditValues(v, feature), {});
  assert.deepEqual(shellEditValues({ ...v, thicks: { f4: "5" } }, feature),
    { thicknesses: [{ face: 4, thickness: 5 }] });
  assert.deepEqual(shellEditValues({ ...v, thick: { items: [] } }, feature),
    { thicknesses: [] });
  assert.equal(shellEditValues({ ...v, thicks: { f4: "x" } }, feature), null);
  // Sans la pièce à son rang, les épaisseurs par face restent.
  assert.deepEqual(shellEditValues({ ...v, faces: undefined, thickness: "3" },
    feature), { thickness: 3 });
});
