// Le nom d'une ligne du tableau des configurations.

import { afterEach, describe, it } from "node:test";
import assert from "node:assert/strict";

import { setLang } from "../../app/i18n.js";
import { configRowLabel } from "../../app/tree.js";

afterEach(() => setLang("fr"));

const row = (name) => ({
  label: "Esquisse", param: "_cote2", type_key: "sketch",
  dim: { kind: "diameter", name, rank: 2 },
});

describe("tableau des configurations", () => {
  it("nomme une cote d'esquisse par son nom, ou par son rang", () => {
    assert.equal(configRowLabel(row("largeur")), "Esquisse · largeur · Diamètre");
    assert.equal(configRowLabel(row("")), "Esquisse · Cote 2 · Diamètre");
    setLang("en");
    assert.equal(configRowLabel(row("")), "Esquisse · Dimension 2 · Diameter");
  });

  it("garde les autres lignes", () => {
    assert.equal(configRowLabel(
      { label: "Bossage", param: "length", type_key: "pad" }),
    "Bossage · Profondeur");
    assert.equal(configRowLabel({ label: "L", param: null }), "L");
  });
});
