// Ouvrir la pièce d'un composant : bouton de retour, questions, messages.

import { describe, it } from "node:test";
import assert from "node:assert/strict";

import {
  discardQuestion, returnChoice, returnLabel, returnProblems,
} from "../../app/opencomponent.js";

/** Un confirm() qui répond dans l'ordre et compte les questions. */
function answers(...replies) {
  const ask = () => { ask.count += 1; return replies.shift(); };
  ask.count = 0;
  return ask;
}

describe("retour à l'assemblage", () => {
  it("le bouton ne paraît que dans une pièce ouverte depuis un assemblage", () => {
    assert.equal(returnLabel({ file: "socle" }), "");
    assert.equal(returnLabel(null), "");
    assert.equal(returnLabel({ parent_assembly: { file: null } }),
      "Revenir à l'assemblage");
    assert.equal(returnLabel({ parent_assembly: { file: "ensemble" } }),
      "Revenir à l'assemblage « ensemble »");
  });

  it("une pièce modifiée se garde, s'abandonne ou reste ouverte", () => {
    const none = answers();
    assert.equal(returnChoice({ modified: false }, none), "keep");
    assert.equal(none.count, 0);
    assert.equal(returnChoice({ modified: true }, answers(true)), "save");
    assert.equal(returnChoice({ modified: true }, answers(false, true)), "discard");
    assert.equal(returnChoice({ modified: true }, answers(false, false)), null);
  });

  it("dit ce qui ne va plus", () => {
    assert.equal(returnProblems({ missing: [], broken: [], problem: null }), "");
    assert.match(returnProblems({ missing: ["a.FCStd", "a.FCStd"] }), /: a\.FCStd\.$/);
    assert.match(returnProblems({ broken: ["Tangente — a / b"], problem: "x" }),
      /Tangente — a \/ b\.$/);
    assert.equal(returnProblems({ problem: "le solveur" }), "le solveur");
  });
});

describe("abandonner le document en cours", () => {
  it("l'assemblage qui attend compte aussi", () => {
    assert.equal(discardQuestion({ open: false, modified: true }), null);
    assert.equal(discardQuestion({ open: true, modified: false }), null);
    assert.match(discardQuestion({ open: true, modified: true }), /document en cours/);
    assert.match(discardQuestion(
      { open: true, modified: false, assembly_modified: true }), /L'assemblage/);
  });
});
