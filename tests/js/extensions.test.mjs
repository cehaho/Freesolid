// Page « Extensions » et calculs longs : les décisions, sans DOM.

import { describe, it } from "node:test";
import assert from "node:assert/strict";

import { extensionActions, extensionStatus } from "../../app/extensions.js";
import { jobDuration, jobStatus } from "../../app/jobs.js";
import { mayQuit } from "../../app/closing.js";
import { createPluginApi, loadClientPlugins } from "../../app/plugins.js";

const ext = (given) => ({
  id: "essai", label: "Essai", status: "active", pending: "", enabled: true,
  manual: false, next_version: "", ...given });
const labels = (given) => extensionActions(ext(given)).map(([label]) => label);

describe("une extension", () => {
  it("dit son état et ce qui attend", () => {
    assert.equal(extensionStatus(ext()), "Active");
    assert.equal(extensionStatus(ext({ pending: "remove" })),
      "Active — sera supprimée au redémarrage");
    assert.equal(extensionStatus(ext({ pending: "update", next_version: "2.0" })),
      "Active — la version 2.0 sera installée au redémarrage");
  });

  it("propose ce qui a un sens", () => {
    assert.deepEqual(labels(), ["Désactiver", "Supprimer"]);
    assert.deepEqual(labels({ enabled: false }), ["Activer", "Supprimer"]);
    assert.deepEqual(labels({ manual: true }), ["Désactiver"]);
    for (const pending of ["install", "update", "remove"]) {
      assert.deepEqual(extensionActions(ext({ pending })),
        [["Annuler", "remove_extension", { extension: "essai", remove: false }]]);
    }
  });
});

describe("un calcul long", () => {
  const job = { state: "running", phase: "Surfaces", done: 3, total: 12, seconds: 250 };

  it("dit sa phase, son compte et sa durée", () => {
    assert.equal(jobStatus(job), "Surfaces 3 / 12 — 4 min 10 s");
    assert.equal(jobStatus({ ...job, phase: "", total: 0 }), "En cours — 4 min 10 s");
    assert.equal(jobStatus({ ...job, state: "done" }), "Terminé en 4 min 10 s");
    assert.deepEqual([5, 65, 3900].map(jobDuration), ["5 s", "1 min 05 s", "1 h 05 min"]);
  });

  it("fermer demande d'abord, et ne l'arrête que si l'on ferme", async () => {
    let stopped = 0;
    const jobs = { running: () => 1, stopAll: async () => { stopped += 1; } };
    const call = async () => ({ open: true, modified: true });
    const answers = (...list) => async () => list.shift();
    assert.equal(await mayQuit({ call, jobs, ask: answers("cancel") }), false);
    assert.equal(await mayQuit({ call, jobs, ask: answers("discard", "cancel") }), false);
    assert.equal(stopped, 0);
    assert.equal(await mayQuit({ call, jobs, ask: answers("discard", "discard") }), true);
    assert.equal(stopped, 1);
  });

  it("prévient les plugins, même si l'un d'eux échoue", () => {
    const { api, dispatchJobs } = createPluginApi({ tree: () => null });
    const seen = [];
    api.jobs(() => { throw new Error("cassé"); });
    api.jobs((list) => seen.push(list));
    dispatchJobs([job]);
    assert.deepEqual(seen, [[job]]);
  });
});

it("un plugin dont le JavaScript échoue dit pourquoi", async () => {
  const errors = [];
  await loadClientPlugins(
    async () => ({ plugins: [{ nom: "a", entree: "/plugins/a/plugin.js" }] }), {},
    async () => { throw new Error("boum"); }, (nom, error) => errors.push([nom, error.message]));
  assert.deepEqual(errors, [["a", "boum"]]);
});
