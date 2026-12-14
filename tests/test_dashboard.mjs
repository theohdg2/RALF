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

test("les commandes suivent le résumé et précèdent les déclenchements", () => {
  const order = ['class="cards"', 'id="start"', 'id="triggerTitle"', 'id="missionSettingsTitle"'];
  for (let i = 1; i < order.length; i++) {
    assert.ok(page.indexOf(order[i - 1]) >= 0);
    assert.ok(page.indexOf(order[i]) > page.indexOf(order[i - 1]));
  }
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
