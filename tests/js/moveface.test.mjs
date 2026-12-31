// Déplacer une face (app/features/faces.js) : création et réédition.

import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { featureEditor } from "../../app/editkind.js";
import { FEATURES } from "../../app/features.js";
import {
  moveFaceEditValues, moveFaceGroups, moveFaceParams, moveFaceProblem,
  moveFaceZone,
} from "../../app/features/faces.js";

const zone = (...faces) => ({ kind: "face",
  items: faces.map((face) => ({ kind: "face", face })) });
const entry = FEATURES.find((f) => f.button === "btn-move-face");

/** Les valeurs du panneau, telles qu'il s'ouvre. */
const opened = (state) => Object.fromEntries(moveFaceGroups(state)
  .flatMap((group) => group.rows).filter((row) => row.key)
  .map((row) => [row.key, row.value]));

describe("Déplacer une face", () => {
  it("décale les faces choisies, une distance négative comprise", () => {
    assert.deepEqual(entry.build({ faces: zone(3, 5), mode: "offset",
                                   distance: "-2,5" }),
      { op: "add_move_face", params: { faces: [3, 5], mode: "offset",
                                       distance: -2.5, tangent: false } });
  });

  it("glisse, tourne autour d'un axe ou d'une arête", () => {
    assert.deepEqual(moveFaceParams({ mode: "translate", dx: "", dy: 4, dz: 0,
                                      tangent: true }),
      { mode: "translate", dx: 0, dy: 4, dz: 0, tangent: true });
    assert.deepEqual(moveFaceParams({ mode: "rotate", angle: 5, axis: "X" }),
      { mode: "rotate", angle: 5, axis: "X", tangent: false });
    assert.deepEqual(moveFaceParams({ mode: "rotate", angle: 5, axis: "X",
      dirKind: "edge", edge: { kind: "edges", edges: [7] } }),
    { mode: "rotate", angle: 5, edge: 7, tangent: false });
  });

  it("dit ce qui manque et bloque OK", () => {
    assert.equal(entry.build({ faces: zone(), mode: "offset", distance: 1 }),
      null);
    assert.equal(entry.invalid({ faces: zone(), mode: "offset" }).tone,
      "guide");
    const cases = [
      [{ mode: "offset", distance: 0 }, "Indiquez une distance"],
      [{ mode: "translate" }, "Indiquez un déplacement"],
      [{ mode: "rotate", angle: 0 }, "Indiquez un angle"],
      [{ mode: "rotate", angle: 5, dirKind: "edge" },
        "Cliquez une arête droite ou circulaire"],
    ];
    for (const [v, text] of cases) {
      assert.equal(moveFaceParams(v), null);
      assert.equal(moveFaceProblem(v), text);
    }
  });

  it("se rouvre sur ses réglages ; rien ne part s'ils n'ont pas changé", () => {
    for (const state of [
      { faces: [2], mode: "offset", distance: -3, tangent: true },
      { faces: [2], mode: "translate", dx: 1, dy: 0, dz: 0, tangent: false },
      { faces: [2], mode: "rotate", angle: 8, axis: "Y", tangent: false },
      { faces: [2], mode: "rotate", angle: 8, edge: 4, tangent: false },
    ]) {
      assert.deepEqual(moveFaceEditValues(opened(state), state), {});
      assert.equal(featureEditor({ type_key: "boolean", move_face: state }),
        "move_face");
    }
  });

  it("renvoie le réglage changé et les faces re-choisies", () => {
    const state = { faces: [2], mode: "rotate", angle: 8, edge: 4,
                    tangent: false };
    assert.deepEqual(
      moveFaceEditValues({ ...opened(state), dirKind: "axis" }, state),
      { mode: "rotate", angle: 8, axis: "Z", tangent: false });
    const { changed } = moveFaceZone(state);
    assert.deepEqual(changed({ faces: zone(2) }), {});
    assert.deepEqual(changed({ faces: zone(2, 6) }), { faces: [2, 6] });
    assert.equal(changed({ faces: zone() }), null);
  });
});
