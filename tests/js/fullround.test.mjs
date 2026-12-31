// Congé plein (app/features/faces.js) : création et réédition.

import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { featureEditor } from "../../app/editkind.js";
import { FEATURES } from "../../app/features.js";
import { fullRoundGroups, fullRoundZone } from "../../app/features/faces.js";

const face = (number) => ({ kind: "face", face: number });
const entry = FEATURES.find((f) => f.button === "btn-full-round");

describe("Congé plein", () => {
  it("demande un flanc, la face centrale, l'autre flanc", () => {
    assert.deepEqual(
      entry.build({ side1: face(4), center: face(0), side2: face(2) }),
      { op: "add_full_round",
        params: { side1: [4], center: [0], side2: [2] } });
    assert.equal(entry.build({ side1: face(4), center: face(0) }), null);
    assert.match(entry.invalid({ side1: face(4) }).text, /puis l'autre flanc/);
  });

  it("refuse deux fois la même face", () => {
    const v = { side1: face(4), center: face(0), side2: face(4) };
    assert.equal(entry.build(v), null);
    assert.match(entry.invalid(v).text, /trois faces différentes/);
  });

  it("part de la face déjà cliquée", () => {
    const groups = entry.groups({ selection: () => face(0) });
    assert.deepEqual(groups.map((group) => group.rows[0].value),
      [face(0), null, null]);
  });

  it("se réédite : rien ne part sans changement", () => {
    const state = { side1: [4], center: [0], side2: [2] };
    assert.equal(featureEditor({ type_key: "boolean", full_round: state }),
      "full_round");
    const zone = fullRoundZone(state);
    const v = Object.fromEntries(
      fullRoundGroups(state).flatMap((group) => group.rows)
        .map((row) => [row.key, row.value]));
    assert.deepEqual(zone.changed(v), {});
    assert.deepEqual(zone.changed({ ...v, center: face(1) }),
      { side1: [4], center: [1], side2: [2] });
    assert.equal(zone.changed({ ...v, side2: null }), null);
  });
});
