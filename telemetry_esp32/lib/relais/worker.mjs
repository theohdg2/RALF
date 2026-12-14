import { DurableObject } from "cloudflare:workers";

import pageSource from "../../src/page.h";

const dashboard = pageSource.match(/R"HTML\(([\s\S]*)\)HTML";/)?.[1]?.replace("__TOKEN__", "");
if (!dashboard) throw new Error("Page R.A.L.F. introuvable");

const routes = new Map([
  ["/", "GET"],
  ["/data", "GET"],
  ["/mission.tsv", "GET"],
  ["/action", "POST"],
  ["/clear", "POST"],
]);

export default {
  fetch(request, env) {
    const url = new URL(request.url);
    const auth = request.headers.get("Authorization");
    if (url.pathname === "/device") {
      if (!env.DEVICE_TOKEN || auth !== `Bearer ${env.DEVICE_TOKEN}`) {
        return new Response("Accès refusé", { status: 401 });
      }
      if (request.method !== "GET" || request.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
        return new Response("WebSocket requis", { status: 426 });
      }
    } else {
      const method = routes.get(url.pathname);
      if (!method) return new Response("Page introuvable", { status: 404 });
      if (request.method !== method) return new Response("Méthode refusée", { status: 405 });
      if (!env.OPERATOR_PASSWORD) {
        return new Response("Accès opérateur à configurer", { status: 503 });
      }
      if (auth !== `Basic ${btoa("ralf:" + env.OPERATOR_PASSWORD)}`) {
        return new Response("Connexion opérateur requise", {
          status: 401,
          headers: { "WWW-Authenticate": 'Basic realm="RALF"', "Cache-Control": "no-store" },
        });
      }
      if (url.pathname === "/") {
        return new Response(dashboard, {
          headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
        });
      }
      if (method === "POST" && (request.headers.get("Origin") !== url.origin ||
          !request.headers.get("X-RALF-Token"))) {
        return new Response("Origine ou session invalide", { status: 403 });
      }
    }
    return env.RELAY.get(env.RELAY.idFromName("esp32")).fetch(request);
  },
};

export class Relay extends DurableObject {
  pending = new Map();

  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === "/device") {
      const { 0: client, 1: device } = new WebSocketPair();
      for (const previous of this.ctx.getWebSockets("device")) {
        this.failPending(previous);
        previous.close(4000, "Connexion remplacée");
      }
      this.ctx.acceptWebSocket(device, ["device"]);
      return new Response(null, { status: 101, webSocket: client });
    }

    const args = Object.fromEntries(url.searchParams);
    if (request.method === "POST") {
      const stream = request.body?.getReader();
      const bytes = new Uint8Array(4096);
      let offset = 0;
      if (stream) {
        for (;;) {
          const { value, done } = await stream.read();
          if (done) break;
          if (offset + value.length > bytes.length) {
            await stream.cancel();
            return new Response("Requête trop grande", { status: 413 });
          }
          bytes.set(value, offset);
          offset += value.length;
        }
      }
      Object.assign(args, Object.fromEntries(new URLSearchParams(new TextDecoder().decode(bytes.subarray(0, offset)))));
    }

    const device = this.ctx.getWebSockets("device").find(socket => socket.readyState === WebSocket.OPEN);
    if (!device || this.pending.size >= 4) {
      return new Response("ESP32 indisponible", { status: 503 });
    }

    const id = crypto.randomUUID();
    const message = JSON.stringify({
      id, path: url.pathname, args, token: request.headers.get("X-RALF-Token") || "",
      expires: Math.floor(Date.now() / 1000) + 5,
    });
    if (new TextEncoder().encode(message).length > 4096) {
      return new Response("Requête trop grande", { status: 413 });
    }

    return new Promise(resolve => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        resolve(new Response("L’ESP32 n’a pas confirmé la requête", { status: 504 }));
      }, 6000);
      this.pending.set(id, { device, resolve, timer, chunks: [], size: 0 });
      try {
        device.send(message);
      } catch {
        this.finish(id, new Response("ESP32 déconnecté", { status: 503 }));
      }
    });
  }

  finish(id, response) {
    const entry = this.pending.get(id);
    if (!entry) return;
    this.pending.delete(id);
    clearTimeout(entry.timer);
    entry.resolve(response);
  }

  failPending(device) {
    for (const [id, entry] of this.pending) {
      if (entry.device === device) {
        this.finish(id, new Response("ESP32 déconnecté", { status: 503 }));
      }
    }
  }

  webSocketClose(device) {
    this.failPending(device);
  }

  webSocketError(device) {
    this.failPending(device);
  }

  webSocketMessage(device, message) {
    if (typeof message !== "string" || message.length < 37) return;
    const id = message.slice(0, 36);
    const entry = this.pending.get(id);
    if (entry?.device !== device) return;
    const kind = message[36];
    const payload = message.slice(37);

    if (kind === "H" && !entry.metadata) {
      try {
        entry.metadata = JSON.parse(payload);
      } catch {
        this.finish(id, new Response("Réponse ESP32 invalide", { status: 502 }));
      }
    } else if (kind === "D" && entry.metadata) {
      entry.size += payload.length;
      if (entry.size > 1024 * 1024) {
        this.finish(id, new Response("Réponse ESP32 trop grande", { status: 502 }));
        return;
      }
      entry.chunks.push(payload);
    } else if (kind === "E" && entry.metadata) {
      try {
        const { type, disposition, status } = entry.metadata;
        const headers = { "Content-Type": type, "Cache-Control": "no-store" };
        if (disposition) headers["Content-Disposition"] = disposition;
        this.finish(id, new Response(entry.chunks.join(""), { status, headers }));
      } catch {
        this.finish(id, new Response("Réponse ESP32 invalide", { status: 502 }));
      }
    }
  }
}
