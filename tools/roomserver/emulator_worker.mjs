// worker.mjs for test_emulator.mjs: the same classes in Cloudflare's own runtime, plus POST /dev as in dev.mjs. Never put online.
import worker, { Room, Gate } from "./worker.mjs";

let shift = 0;
const moved = [];   // [real time, the shift from then on]
const set = {}, numbers = new Set(), now = () => Date.now() + shift;
const own = env => new Proxy(env, { get: (e, k) => k === "now" ? now : k in set ? set[k] : e[k] });

export class TestRoom extends Room {
  constructor(state, env) { super(state, own(env)); this.raw = state; }
  /** The runtime notes a ping by the real clock; here it counts by the test's, as that stood then. */
  heard(ws) {
    const ping = this.raw.getWebSocketAutoResponseTimestamp(ws), a = ws.deserializeAttachment() || {};
    const by = ping ? moved.filter(m => m[0] <= ping.getTime()).reduce((_, m) => m[1], 0) : 0;
    return Math.max(a.t || 0, ping ? Math.floor((ping.getTime() + by) / 1000) : 0);
  }
  async fetch(request) {
    if (new URL(request.url).pathname !== "/dev") {
      const n = request.headers.get("X-Number");
      if (n) numbers.add(n);
      return super.fetch(request);
    }
    const q = await request.json();
    if (q.clock) await this.alarm();
    if (q.drop) for (const ws of this.sockets(q.drop === "all" ? undefined : Number(q.drop))) ws.close(1011, "dropped");
    const all = [...await this.raw.storage.list()];
    return new Response(JSON.stringify({ tag: this.room && this.room.tag, stored: all.length, text: JSON.stringify(all) }));
  }
}
export class TestGate extends Gate {
  constructor(state, env) { super(state, own(env)); this.raw = state; }
  async fetch(request) {
    if (new URL(request.url).pathname !== "/dev") return super.fetch(request);
    return new Response(JSON.stringify([...await this.raw.storage.list()]));
  }
}
export default {
  async fetch(request, env) {
    const e = own(env);
    if (new URL(request.url).pathname !== "/dev") {
      const headers = new Headers(request.headers);
      headers.set("CF-Connecting-IP", headers.get("X-Test-Address") || "127.0.0.1");
      return worker.fetch(new Request(request, { headers }), e);
    }
    const q = await request.json();
    if (q.clock) moved.push([Date.now(), shift += q.clock * 1000]);
    if (q.set) Object.assign(set, q.set);
    const rooms = [];
    for (const n of numbers) rooms.push(await (await env.ROOM.get(env.ROOM.idFromName(n)).fetch("https://room/dev", { method: "POST", body: JSON.stringify(q) })).json());
    const steer = await fetch("https://steer.test/", { method: "POST", body: JSON.stringify({ ...q, tags: rooms.map(r => r.tag).filter(Boolean) }) });
    if (q.used_gb !== undefined || q.room_gb !== undefined || q.clock) await worker.scheduled({}, e);
    const texts = q.dump ? [...rooms.map(r => r.text), await (await env.GATE.get(env.GATE.idFromName("gate")).fetch("https://gate/dev")).text()] : undefined;
    return new Response(JSON.stringify({ ok: true, ...await steer.json(), stored: rooms.reduce((n, r) => n + r.stored, 0), texts }));
  },
};
