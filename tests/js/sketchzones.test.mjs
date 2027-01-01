// Zones d'une esquisse : la case du panneau et ce qu'elle envoie.
import { describe, it } from "node:test";
import assert from "node:assert/strict";

import { creationEquations } from "../../app/equations.js";
import { FEATURES } from "../../app/features.js";
import {
  changedZones, zoneItem, zoneGroup, zoneProblem, zonesOf,
} from "../../app/sketchzones.js";

const picked = (...indexes) => ({ zones: { items: indexes.map(zoneItem) } });

describe("zones d'une esquisse", () => {
  it("les numéros choisis, dans l'ordre", () => {
    assert.deepEqual(zonesOf(picked(3, 1)), [1, 3]);
    assert.deepEqual(zonesOf({}), []);
    assert.deepEqual(zoneGroup("Sketch", [2]).rows[0].value.items.map((i) => i.name),
      ["zone:2"]);
  });

  it("une réédition n'envoie que ce qui change", () => {
    assert.equal(changedZones(picked(1, 3), [3, 1]), null);
    assert.deepEqual(changedZones(picked(1), [3, 1]), [1]);
    assert.deepEqual(changedZones(picked(), [1]), []);
    assert.equal(changedZones(picked(), null), null);
  });

  it("des traits qui se croisent demandent une zone, sauf paroi mince", () => {
    assert.equal(zoneProblem(picked(), true).tone, "guide");
    assert.equal(zoneProblem(picked(0), true), null);
    assert.equal(zoneProblem({ ...picked(), thin: true }, true), null);
    assert.equal(zoneProblem(picked(), false), null);
    assert.equal(typeof zoneProblem({ ...picked(0), thin: true }, true),
      "string");
  });

  it("l'extrusion envoie les zones à la place des contours", () => {
    const pad = FEATURES.find((entry) => entry.button === "btn-pad");
    const ctx = { selection: () => null, selectedSketch: { name: "S" },
      lastTree: { bodies: [], features: [{ name: "S", label: "S",
        type_key: "sketch", open: [1],
        contours: [[40, 30, 0], [50, 0, 0]] }] } };
    const values = {};
    for (const group of pad.groups(ctx)) {
      for (const row of group.rows) if (row.key) values[row.key] = row.value;
    }
    assert.equal(pad.build(values, ctx), null);
    // Le contour fermé, seul coché, suffit.
    assert.deepEqual(pad.build({ ...values, contour1: false }, ctx)
      .params.contours, [0]);
    const built = pad.build({ ...values, ...picked(2) }, ctx);
    assert.deepEqual(built.params.zones, [2]);
    assert.equal("contours" in built.params, false);
    // Une équation dans la hauteur n'y change rien.
    const { build } = creationEquations(pad.groups(ctx),
      (v) => pad.build(v, ctx));
    const driven = build({ ...values, ...picked(2), length: "2*Variables.L" });
    assert.deepEqual(driven.params.zones, [2]);
    assert.deepEqual(driven.params.length, { expr: "2*Variables.L" });
  });
});
