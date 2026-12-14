import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";

const hooks = registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === "cloudflare:workers") {
      return nextResolve("data:text/javascript,export class DurableObject { constructor(ctx) { this.ctx = ctx; } }", context);
    }
    if (specifier === "../../src/page.h") {
      return nextResolve('data:text/javascript,export default \'R"HTML(dashboard)HTML";\'', context);
    }
    return nextResolve(specifier, context);
  },
});
const { Relay } = await import("./worker.mjs");
hooks.deregister();

for (const event of ["webSocketClose", "webSocketError"]) {
  test(`${event} libère les requêtes de la connexion concernée`, async () => {
    const makeDevice = () => ({
      readyState: WebSocket.OPEN,
      send(message) {
        this.lastRequest = JSON.parse(message);
      },
    });
    const oldDevice = makeDevice();
    const replacement = makeDevice();
    let active = oldDevice;
    const relay = new Relay({ getWebSockets: () => [active] });
    const request = new Request("https://example.test/data");
    const interrupted = relay.fetch(request);
    active = replacement;
    const current = relay.fetch(request);

    relay[event](oldDevice);
    assert.equal((await interrupted).status, 503);
    assert.equal(relay.pending.size, 1);
    const { id } = replacement.lastRequest;
    relay.webSocketMessage(replacement, id + 'H{"type":"application/json","status":200}');
    relay.webSocketMessage(replacement, id + "D{}");
    relay.webSocketMessage(replacement, id + "E");
    assert.equal((await current).status, 200);
    assert.equal(relay.pending.size, 0);
  });
}
