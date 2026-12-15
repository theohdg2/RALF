import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const page = readFileSync(new URL("../telemetry_esp32/src/page.h", import.meta.url), "utf8");
const script = page.match(/<script>([\s\S]*?)<\/script>/)[1].replace(/\brefresh\(\);\s*$/, "");

class Element {
  constructor() {
    this.children = [];
    this.scrollTop = 0;
  }

  get firstElementChild() {
    return this.children[0];
  }

  get scrollHeight() {
    return this.children.length * 10;
  }

  get offsetTop() {
    return this.parent.children.indexOf(this) * 10;
  }

  get textContent() {
    return this.children.length ? this.children.map(child => child.textContent).join("") : this.text;
  }

  set textContent(value) {
    this.replaceChildren();
    this.text = value;
  }

  append(...elements) {
    for (const element of elements) {
      if (Array.isArray(element)) {
        this.append(...element);
      } else {
        element.parent = this;
        this.children.push(element);
      }
    }
  }

  replaceChildren() {
    this.children = [];
    this.text = "";
    this.scrollTop = 0;
  }

  remove() {
    this.parent.children.splice(this.parent.children.indexOf(this), 1);
  }
}

function dashboard() {
  const elements = new Map();
  const el = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  el("follow").checked = true;
  el("journalLimit").value = "200";
  let exported;
  const context = vm.createContext({
    document: {
      getElementById: el,
      createElement: tag => tag === "a" ? { click() {}, remove() {} } : new Element(),
      createTextNode: textContent => ({ textContent }),
      createDocumentFragment: () => Object.assign([], { append(row) { this.push(row); } }),
      body: { append() {} },
    },
    Blob,
    URLSearchParams,
    URL: { createObjectURL(blob) { exported = blob; }, revokeObjectURL() {} },
    setTimeout() {},
  });
  vm.runInContext(script, context);
  const run = code => vm.runInContext(code, context);
  return {
    el,
    run,
    async exportText() {
      el("export").onclick();
      return exported.text();
    },
    receive(first, end, boot = "esp32", oldest = first) {
      for (let from = first; from <= end; from += 30) {
        const messages = [];
        for (let id = from; id <= Math.min(end, from + 29); id++) {
          messages.push({ id, ms: id, data: { id } });
        }
        const snapshot = { boot, uptime_ms: end, oldest, messages };
        run(`updateJournal(${JSON.stringify(snapshot)});`);
      }
    },
  };
}

test("les champs optiques suivent le mode choisi", () => {
  const { el, run } = dashboard();
  for (const [mode, hidden] of [
    ["white_only", [false, true, true, true]],
    ["black_white", [true, false, false, true]],
    ["white_black", [true, false, false, true]],
    ["contrast", [true, false, true, false]],
  ]) {
    el("tapeOrder").value = mode;
    run("updateOpticalFields()");
    assert.deepEqual(
      ["whiteThresholdLabel", "relativeRiseLabel", "relativeDropLabel", "stopContrastLabel"]
        .map(id => el(id).hidden),
      hidden,
    );
  }
});

test("les commandes suivent le résumé et la comparaison précède les paramètres", () => {
  const order = ['class="cards"', 'id="start"', 'id="triggerTitle"', 'id="comparisonTitle"', 'id="missionSettingsTitle"'];
  for (let i = 1; i < order.length; i++) {
    assert.ok(page.indexOf(order[i - 1]) >= 0);
    assert.ok(page.indexOf(order[i]) > page.indexOf(order[i - 1]));
  }
  assert.ok(page.indexOf('id="comparisonDriver"') < page.indexOf('id="comparisonSensor"'));
  assert.ok(page.indexOf('id="comparisonSensor"') < page.indexOf('id="startComparison"'));
});

test("le capteur pilote est envoyé seulement par le bouton de comparaison", () => {
  const { el, run } = dashboard();
  run("connected=true; actualMode='prod'; let starts=[]; post=async (_url,body)=>{starts.push(body.get('comparison')); return {id:'start'};};");
  el("comparisonDriver").value = "light";
  run("buttons();");
  assert.ok(el("startComparison").disabled);
  el("startComparison").onclick();
  assert.equal(run("starts.length"), 0);

  run("comparisonAvailable=true; buttons();");
  el("comparisonDriver").onchange();
  assert.equal(el("comparisonSensor").textContent, "Ultrasons");
  el("startComparison").onclick();
  el("start").onclick();
  assert.equal(run("JSON.stringify(starts)"), '["light",null]');
});

test("le curseur moteur envoie une impulsion seulement après validation et accepte zéro", async () => {
  const { el, run } = dashboard();
  run("connected=true; actualMode='prod'; let powers=[]; post=async (_url,body)=>{powers.push(body.get('power')); return {id:'test'};};");
  const slider = el("motorPower");
  slider.value = "60";
  run("buttons();");
  assert.ok(slider.disabled);
  slider.onchange();
  assert.equal(run("powers.length"), 0);

  run("motorTestAvailable=true; buttons();");
  slider.oninput();
  assert.equal(el("motorPowerValue").textContent, "60 %");
  assert.equal(run("powers.length"), 0);
  slider.onchange();
  slider.value = "0";
  slider.onchange();
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(run("JSON.stringify(powers)"), '["60","0"]');
});

test("le récapitulatif distingue un retard, une avance et une détection manquante", () => {
  const { el, run } = dashboard();
  run("updateComparison({comparison_available:true,comparison_driver:'light',comparison_observed:28.5});");
  assert.equal(el("comparisonSensor").textContent, "Ultrasons");
  assert.equal(el("comparisonValue").textContent, "28.50 cm");
  assert.ok(el("comparisonResult").hidden);

  const markers = [
    { marker: 1, action_ms: 420, observed_ms: 720, dual_ms: null, dual_at_action: false },
    { marker: 2, action_ms: 820, observed_ms: 810, dual_ms: 820, dual_at_action: true },
    { marker: 3, action_ms: 1200, observed_ms: null, dual_ms: null, dual_at_action: false,
      dual_fallback_ms: 1215 },
  ];
  run(`updateComparison(${JSON.stringify({ comparison_available: true, last_comparison: { driver: "light", markers } })});`);
  assert.equal(el("comparisonResult").hidden, false);
  const rows = el("comparisonRows").children.map(row => row.children.map(cell => cell.textContent));
  assert.deepEqual(rows, [
    ["Ouverture", "420 ms", "720 ms", "+300 ms · observé plus tard", "Non à l’action"],
    ["Fermeture", "820 ms", "810 ms", "-10 ms · quasi simultané", "Oui à l’action · première à 820 ms"],
    ["Arrêt", "1200 ms", "Non détectée", "—", "Non à l’action · secours ultrasons à 1215 ms"],
  ]);
  assert.equal(run("comparisonDelta(250)"), "+250 ms · quasi simultané");
  assert.equal(run("comparisonDelta(-250)"), "-250 ms · quasi simultané");
  assert.equal(run("comparisonDelta(-251)"), "-251 ms · observé plus tôt");
  markers[2].dual_at_action = null;
  run(`updateComparison(${JSON.stringify({ comparison_available: true, last_comparison: { driver: "light", markers } })});`);
  assert.match(el("comparisonRows").children[2].children[4].textContent, /^Indéterminé à l’action/);
});

test("les téléchargements de mission suivent l’ordre fourni par l’ESP32", () => {
  const { el, run } = dashboard();
  const files = [
    "RALF-sans-date-0000000006.tsv",
    "RALF-2026-12-14T09-00-00.000Z-0000000005.tsv",
    "RALF-2026-12-14T11-00-00.000Z-0000000004.tsv",
  ];
  run(`updateMissionArchive(${JSON.stringify({ available: false, error: "", files })});`);
  const links = el("missionArchiveFiles").children.map(row => row.children[0]);
  assert.deepEqual(links.map(link => link.download), files);
  assert.deepEqual(links.map(link => link.href),
    files.map(file => "/mission.tsv?file=" + encodeURIComponent(file)));
  run(`robotActive=true; updateMissionArchive(${JSON.stringify({available:false, files})});`);
  assert.ok(el("missionArchiveFiles").children.every(row => !row.children[0].href));
});

test("chaque bouton demande son profil de configuration", async () => {
  const { el, run } = dashboard();
  run("let profiles=[]; post=async (_url,body)=>{profiles.push(body.get('profile')); return {id:'export'};};");
  // Le navigateur fournit URLSearchParams au script embarqué.
  await el("exportTelemetry").onclick();
  await el("exportClassic").onclick();
  assert.equal(run("profiles.join(',')"), "telemetry,classic");
});

test("le journal conserve les messages reçus et exporte les lignes visibles", async () => {
  assert.match(page, /<option value="200" selected>/);
  const { el, receive, exportText, run } = dashboard();
  receive(1, 600);
  assert.equal(el("journal").children.length, 200);
  for (const [value, expected] of [["50", 50], ["100", 100], ["500", 500], ["all", 600]]) {
    el("journalLimit").value = value;
    el("journalLimit").onchange();
    assert.equal(el("journal").children.length, expected);
    assert.ok(el("count").textContent.startsWith(`${expected} `));
  }
  el("journalLimit").value = "50";
  el("journalLimit").onchange();
  const exported = await exportText();
  assert.match(exported, /JSON : \{"id":551\}/);
  assert.match(exported, /JSON : \{"id":600\}/);
  assert.doesNotMatch(exported, /JSON : \{"id":550\}/);
  receive(800, 801);
  assert.match(el("count").textContent, /remplacés sur l’ESP32/);
  receive(1, 2, "esp32-redémarré");
  assert.equal(el("journal").children.length, 2);
  assert.equal(el("count").textContent, "2 message(s) affiché(s).");
  run("resetJournal(); render();");
  assert.equal(el("journal").children.length, 0);
  assert.ok(el("export").disabled);
});

test("le suivi rejoint la fin immédiatement et garde la position quand il est désactivé", () => {
  const { el, receive } = dashboard();
  const box = el("journal");
  receive(1, 200);
  assert.equal(box.scrollTop, box.scrollHeight);
  const existingRow = box.children[20];
  el("follow").checked = false;
  el("follow").onchange();
  box.scrollTop = 200;
  receive(201, 201);
  assert.equal(box.children[19], existingRow);
  assert.equal(box.scrollTop, 190);
  el("follow").checked = true;
  el("follow").onchange();
  assert.equal(box.scrollTop, box.scrollHeight);
  receive(202, 202);
  assert.equal(box.scrollTop, box.scrollHeight);
});
