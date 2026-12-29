// Occurrences à sauter d'une répétition : la zone du panneau, ce qui part
// au moteur, le point visé dans la vue.

import { describe, it } from "node:test";
import assert from "node:assert/strict";

import {
  FEATURES, patternEditGroups, patternEditValues, skippedRanks,
} from "../../app/features.js";
import { nearestPoint, occurrenceItem } from "../../app/occurrences.js";
import {
  bodyPicking, objectZone, pendingHint, zoneToggle,
} from "../../app/panel.js";

const entry = (id) => FEATURES.find((f) => f.button === id);
const zone = (...ranks) => ({ kind: "occurrence",
                              items: ranks.map((at) => occurrenceItem(at)) });

/** Les valeurs initiales des rangées, comme le panneau les lit. */
function initial(groups) {
  return Object.fromEntries(groups.flatMap((g) => g.rows)
    .filter((row) => row.key).map((row) => [row.key, row.value]));
}
const skipZone = (groups) => groups.find(
  (g) => g.rows.some((row) => row.key === "skipped"));

describe("occurrences à sauter", () => {
  it("se nomment à partir de l'original, le numéro 1", () => {
    assert.equal(occurrenceItem([2, 0]).label, "Occurrence 3");
    assert.equal(occurrenceItem([2, 0], true).label, "Occurrence (3, 1)");
    assert.equal(occurrenceItem([2, 1]).label, "Occurrence (3, 2)");
  });

  it("un second clic remet l'occurrence", () => {
    const row = skipZone(entry("btn-linpattern").groups({})).rows[0];
    const once = zoneToggle(row, [], occurrenceItem([1, 0]), {});
    assert.equal(once.length, 1);
    assert.deepEqual(zoneToggle(row, once, occurrenceItem([1, 0], true), {}),
                     []);
  });

  it("partent triées, et seulement s'il y en a", () => {
    for (const id of ["btn-linpattern", "btn-polpattern"]) {
      const feature = entry(id);
      const v = initial(feature.groups({}));
      assert.equal("skip" in feature.build(v, {}).params, false);
      const built = feature.build({ ...v, skipped: zone([10, 0], [2, 1],
                                                        [2, 0]) }, {});
      assert.deepEqual(built.params.skip, [[2, 0], [2, 1], [10, 0]]);
    }
  });

  it("sans FreeCAD 26.3 : pour des corps seulement", () => {
    const ctx = { lastTree: { can_skip: false } };
    const feature = entry("btn-linpattern");
    const group = skipZone(feature.groups(ctx));
    assert.equal(group.showIf({ target: "features" }), false);
    assert.equal(group.showIf({ target: "bodies" }), true);
    const v = { ...initial(feature.groups(ctx)), skipped: zone([1, 0]) };
    assert.equal("skip" in feature.build(v, ctx).params, false);
  });

  it("reviennent à la réédition, et seul un changement part", () => {
    const pattern = { features: ["Pocket"], axis: "X", edge: null,
                      reversed: false, mode: "extent", dir2: false,
                      skip: [[1, 0], [2, 0]] };
    const v = initial(patternEditGroups(pattern, "linear_pattern"));
    assert.deepEqual(skippedRanks(v), pattern.skip);
    assert.deepEqual(patternEditValues(v, pattern, "linear_pattern"), {});
    assert.deepEqual(patternEditValues({ ...v, skipped: zone([2, 0]) },
                                       pattern, "linear_pattern"),
                     { skip: [[2, 0]] });
    assert.deepEqual(patternEditValues({ ...v, skipped: null },
                                       pattern, "polar_pattern"),
                     { skip: [] });
  });

  it("la zone vide ne réclame rien et laisse viser les corps", () => {
    const groups = entry("btn-linpattern").groups({});
    const row = skipZone(groups).rows[0];
    assert.equal(objectZone(row), true);
    assert.equal(pendingHint("Valeurs invalides", [skipZone(groups)], {}),
                 "Valeurs invalides");
    const bodies = { type: "selection", key: "sources", accepts: ["body"] };
    assert.equal(bodyPicking([bodies, row], null), true);
  });

  it("le clic prend le point le plus proche, à portée", () => {
    const points = [{ x: 0, y: 0 }, null, { x: 14, y: 0 }];
    assert.equal(nearestPoint(points, 5, 0), 0);
    assert.equal(nearestPoint(points, 9, 0), 2);
    assert.equal(nearestPoint(points, 60, 0), -1);
  });
});
