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

test("le formulaire transmet 28 % et convertit 37,5 degres en angle servo", () => {
  const { el, run } = dashboard();
  const form = el("missionSettings");
  form.values = {
    brightness_black_min_percent: "100",
    trapdoor_open_angle: "37.5",
  };
  run(`
    globalThis.FormData=class {constructor(form){return Object.entries(form.values);}};
    const sentSettings=[];
    action=(name,body)=>sentSettings.push({name,body});
  `);
  const event = { preventDefault() {} };
  form.onsubmit(event);
  assert.match(el("settingsFeedback").textContent, /moins de 100 %/);
  assert.equal(run("sentSettings.length"), 0);
  form.values.brightness_black_min_percent = "28";
  form.onsubmit(event);
  assert.equal(run("sentSettings.length"), 1);
  assert.equal(run("sentSettings[0].name"), "mission_settings");
  assert.equal(run("sentSettings[0].body.settings.brightness_black_min_percent"), 28);
  assert.equal(run("sentSettings[0].body.settings.trapdoor_open_angle"), 127.5);
});

test("l’ouverture appliquée reste visible pendant la modification du formulaire", () => {
  const { el, run } = dashboard();
  const input = { name: "trapdoor_open_angle" };
  el("missionSettings").querySelectorAll = () => [input];
  run("connected=true; syncMissionSettings({trapdoor_open_angle:127.5});");
  assert.equal(input.value, 37.5);
  assert.match(el("missionAngleStatus").textContent, /37,5°/);

  input.value = 42.5;
  run("settingsDirty=true; syncMissionSettings({trapdoor_open_angle:127.5});");
  assert.equal(input.value, 42.5);
  assert.match(el("missionAngleStatus").textContent, /37,5°/);

  run("settingsDirty=false; syncMissionSettings({trapdoor_open_angle:132.5});");
  assert.equal(input.value, 42.5);
  assert.match(el("missionAngleStatus").textContent, /42,5°/);
  run("connected=false; syncMissionSettings(null);");
  assert.equal(el("missionAngleStatus").hidden, true);
});

test("le délai entre phases reste visible en PROD pendant la mission", () => {
  const { el, run } = dashboard();
  el("dataState").dataset = {};
  const snapshot = { connected: true, mode: "prod", active: true, emergency: false,
    measures_live: false, phase_wait_s: 1.24 };
  run(`updatePicoStatus(${JSON.stringify(snapshot)})`);
  assert.equal(el("phaseWait").hidden, false);
  assert.match(el("phaseWait").textContent, /1\.24 s/);
  assert.match(el("dataState").textContent, /en pause/);
  run(`updatePicoStatus(${JSON.stringify({ ...snapshot, phase_wait_s: 0 })})`);
  assert.equal(el("phaseWait").hidden, true);
  delete snapshot.phase_wait_s;
  run(`updatePicoStatus(${JSON.stringify(snapshot)})`);
  assert.equal(el("phaseWait").hidden, true);
});

test("les mesures fraîches et le journal utilisent le même pourcentage du LDR", async () => {
  const { el, run, exportText } = dashboard();
  const black = { type: "telemetry", distance_cm: 180, luminosite_pct: 40000 * 100 / 65535,
    phase: "idle", trappe_ouverte: false, mode: "dev" };
  const white = { ...black, luminosite_pct: 4000 * 100 / 65535 };
  run(`updateMeasurements(${JSON.stringify(black)},true)`);
  assert.equal(el("brightness").textContent, "61.04 %");
  run(`updateMeasurements(${JSON.stringify(black)},false)`);
  assert.equal(el("brightness").textContent, "—");
  assert.equal(el("phase").textContent, "idle");
  assert.equal(el("trapdoor").textContent, "Fermée");
  run(`updateMeasurements(${JSON.stringify(white)},true)`);
  assert.equal(el("brightness").textContent, "6.10 %");
  run("updateMeasurements({luminosite_pct:0},true)");
  assert.equal(el("brightness").textContent, "0.00 %");
  run("updateMeasurements({luminosite_pct:null},true)");
  assert.equal(el("brightness").textContent, "—");
  const snapshot = { boot: "test", uptime_ms: 20, oldest: 1,
    messages: [{ id: 1, ms: 10, data: white }, { id: 2, ms: 20, data: black }] };
  run(`updateJournal(${JSON.stringify(snapshot)})`);
  assert.match(el("journal").textContent, /Luminosité : 6\.10 %/);
  const exported = await exportText();
  assert.match(exported, /Luminosité : 61\.04 %/);
  assert.ok(exported.includes(`"luminosite_pct":${white.luminosite_pct}`));
});

test("les commandes suivent le résumé et la comparaison précède les paramètres", () => {
  const order = ['class="cards"', 'id="start"', 'id="triggerTitle"', 'id="missionSettingsTitle"'];
  for (let i = 1; i < order.length; i++) {
    assert.ok(page.indexOf(order[i - 1]) >= 0);
    assert.ok(page.indexOf(order[i]) > page.indexOf(order[i - 1]));
  }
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
