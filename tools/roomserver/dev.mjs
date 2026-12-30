// The room server on this PC, without Cloudflare and without any package: worker.mjs in a small stand-in for what Cloudflare gives it
// (Durable Objects with storage and alarms, WebSockets that outlive a sleeping object).
//
//   node tools/roomserver/dev.mjs --port 8787 [--turn 127.0.0.1:3478 --turn-user NAME --turn-word WORD] [--dev] [--sleep]
//
// It listens on 127.0.0.1 only and never calls Cloudflare: the relay's passes are the name and word given here (or made-up ones).
// --dev: POST /dev steers a test: {"used_gb": 850} the month's figure; {"clock": 3600} moves the time on; {"figure": false} no figure from now
//   on; {"turn": false} the relay's key fails; {"drop": "all"|"<member>"} cuts connections; {"set": {"MAX_AGE_SECONDS": 60}} a limit.
//   The header X-Test-Address then stands for the player's address.
// --sleep: every object is forgotten after each event and made again from its storage, as when Cloudflare puts it to sleep.
import { createHash } from "node:crypto";
import http from "node:http";
import { pathToFileURL } from "node:url";

const arg = (name, other) => { const i = process.argv.indexOf("--" + name); return i < 0 ? other : process.argv[i + 1]; };
const has = name => process.argv.includes("--" + name);

// ---- WebSockets

class ServerSocket {
  constructor() { this.attachment = null; this.tags = []; this.owner = null; this.stream = null; this.open = true; this.waiting = []; this.auto = null; }
  serializeAttachment(v) { this.attachment = JSON.stringify(v); }
  deserializeAttachment() { return this.attachment === null ? null : JSON.parse(this.attachment); }
  send(text) {
    if (!this.open) throw new Error("closed");
    this._frame(1, Buffer.from(text));
  }
  close(code = 1000, why = "") {
    if (!this.open) return;
    this.open = false;
    const b = Buffer.alloc(2);
    b.writeUInt16BE(code);
    this._frame(8, Buffer.concat([b, Buffer.from(why)]));
    if (this.stream) this.stream.end(); else this.ending = true;
  }
  _frame(op, data) {
    const n = data.length;
    const head = n < 126 ? Buffer.from([0x80 | op, n]) : n < 65536 ? Buffer.from([0x80 | op, 126, n >> 8, n & 255])
      : (() => { const b = Buffer.alloc(10); b[0] = 0x80 | op; b[1] = 127; b.writeBigUInt64BE(BigInt(n), 2); return b; })();
    const all = Buffer.concat([head, data]);
    if (this.stream) this.stream.write(all); else this.waiting.push(all);
  }
  attach(stream) {
    this.stream = stream;
    stream.setNoDelay(true);
    for (const b of this.waiting) stream.write(b);
    this.waiting = [];
    if (this.ending) stream.end();
    let got = Buffer.alloc(0), parts = [];
    stream.on("data", more => {
      got = Buffer.concat([got, more]);
      for (;;) {
        if (got.length < 2) return;
        const op = got[0] & 15, last = got[0] & 128;
        let n = got[1] & 127, at = 2;
        if (n === 126) { if (got.length < 4) return; n = got.readUInt16BE(2); at = 4; }
        else if (n === 127) { if (got.length < 10) return; n = Number(got.readBigUInt64BE(2)); at = 10; }
        if (!(got[1] & 128) || n > 1 << 20) return stream.destroy();   // (a client has to mask; Cloudflare takes up to 1 MiB)
        if (got.length < at + 4 + n) return;
        const mask = got.subarray(at, at + 4), data = Buffer.from(got.subarray(at + 4, at + 4 + n));
        for (let i = 0; i < n; ++i) data[i] ^= mask[i & 3];
        got = got.subarray(at + 4 + n);
        if (op === 8) { this._gone(n >= 2 ? data.readUInt16BE(0) : 1005); return; }
        if (op === 9) { this._frame(10, data); continue; }
        if (op === 10) continue;
        parts.push(data);
        if (!last) continue;
        const text = Buffer.concat(parts).toString();
        parts = [];
        if (this.owner.autoResponse && text === this.owner.autoResponse.request) {
          this.auto = new Date(now());
          this._frame(1, Buffer.from(this.owner.autoResponse.response));
          continue;
        }
        this.owner.event(o => o.webSocketMessage(this, text));
      }
    });
    stream.on("error", () => {});
    stream.on("close", () => this._gone(1006));
  }
  _gone(code) {
    if (this.told) return;
    this.told = true;
    this.owner.event(async o => { await o.webSocketClose(this, code, "", code !== 1006); }, () => this.owner.sockets.delete(this));
  }
}

globalThis.WebSocketPair = class { constructor() { this[1] = new ServerSocket(); this[0] = this[1]; } };
globalThis.WebSocketRequestResponsePair = class { constructor(request, response) { this.request = request; this.response = response; } };
const PlainResponse = globalThis.Response;
globalThis.Response = class extends PlainResponse {
  constructor(body, init = {}) {
    super(body, init.status === 101 ? {} : init);
    if (init.status === 101) { this.webSocket = init.webSocket; Object.defineProperty(this, "status", { value: 101 }); }
  }
};

// ---- Durable Objects

let shift = 0;
const now = () => Date.now() + shift;
const copy = v => v === undefined ? undefined : structuredClone(v);

class Holder {
  constructor(Kind, env) {
    this.Kind = Kind; this.env = env; this.data = new Map(); this.sockets = new Set(); this.alarmAt = null; this.autoResponse = null; this.running = 0;
    const self = this;
    this.state = {
      storage: {
        async get(k) { return copy(self.data.get(k)); },
        async put(k, v) { self.data.set(k, copy(v)); },
        async delete(k) { for (const x of [].concat(k)) self.data.delete(x); },
        async deleteAll() { self.data.clear(); },
        async list({ prefix = "" } = {}) { return new Map([...self.data].filter(([k]) => k.startsWith(prefix))); },
        async getAlarm() { return self.alarmAt; },
        async setAlarm(t) { self.alarmAt = Number(t); },
        async deleteAlarm() { self.alarmAt = null; },
      },
      blockConcurrencyWhile(f) { self.ready = f(); return self.ready; },
      acceptWebSocket(ws, tags = []) { ws.owner = self; ws.tags = tags; self.sockets.add(ws); },
      getWebSockets(tag) { return [...self.sockets].filter(w => w.open && (tag === undefined || w.tags.includes(tag))); },
      setWebSocketAutoResponse(pair) { self.autoResponse = pair; },
      getWebSocketAutoResponseTimestamp(ws) { return ws.auto; },
    };
  }
  async object() {
    if (!this.made) { this.made = new this.Kind(this.state, this.env); }
    await this.ready;
    return this.made;
  }
  /** Events run side by side, as at Cloudflare: while one waits for another object or the relay, the next begins. */
  event(f, then) {
    ++this.running;
    const run = this.object().then(f);
    run.catch(e => { problems.push(String(e && e.stack || e)); }).then(() => { if (!--this.running && has("sleep")) this.made = null; if (then) then(); });
    return run;
  }
  fetch(url, init) { return this.event(o => o.fetch(new Request(url, init))); }
}
const problems = [], spaces = [];
class Space {
  constructor(Kind, env) { this.Kind = Kind; this.env = env; this.all = new Map(); spaces.push(this); }
  idFromName(name) { return name; }
  get(id) {
    if (!this.all.has(id)) this.all.set(id, new Holder(this.Kind, this.env));
    return this.all.get(id);
  }
}
setInterval(() => {
  for (const s of spaces) for (const h of s.all.values()) {
    if (h.alarmAt !== null && now() >= h.alarmAt) { h.alarmAt = null; h.event(o => o.alarm()).catch(() => {}); }
  }
}, 50).unref();

// ---- the server

export async function start(port, options = {}) {
  const worker = await import("./worker.mjs");
  const env = { now, TURN_KEY_ID: "local", TURN_KEY_SECRET: "local", ANALYTICS_TOKEN: "local", ACCOUNT_ID: "local", COUNT_WORD: "count-word", ...options.env };
  env.ROOM = new Space(worker.Room, env);
  env.GATE = new Space(worker.Gate, env);
  const test = { used: 0, rooms: {}, figure: true, turn: true, asked: [] };
  const turn = options.turn || "127.0.0.1:3478";

  async function answer(req, body) {
    const address = req.socket.remoteAddress, headers = { ...req.headers };
    delete headers["cf-connecting-ip"];
    headers["cf-connecting-ip"] = options.dev && headers["x-test-address"] || address;
    if (req.url === "/dev" && req.method === "POST" && options.dev) {
      const q = JSON.parse(body);
      if (q.used_gb !== undefined) test.used = q.used_gb;   // null: Cloudflare has no line for this month
      if (q.room_gb !== undefined) for (const h of env.ROOM.all.values()) if (h.data.get("room")) test.rooms[h.data.get("room").tag] = q.room_gb;
      if (q.room_gb_all !== undefined) test.rooms = q.room_gb_all ? Object.fromEntries(test.asked.slice(-2).map(x => [x.id, q.room_gb_all])) : {};   // the last room that got passes
      if (q.figure !== undefined) test.figure = q.figure;
      if (q.turn !== undefined) test.turn = q.turn;
      if (q.still !== undefined) test.still = q.still;   // the figure doesn't move by a byte
      if (q.behind !== undefined) test.behind = q.behind;
      if (q.before_gb !== undefined) test.before = q.before_gb;   // used in the last 31 days, but before this month   // the figure by key: this part of the one by hour
      if (q.clock) shift += q.clock * 1000;
      if (q.set) Object.assign(env, q.set);
      if (q.drop) for (const h of env.ROOM.all.values()) for (const w of [...h.sockets]) if (q.drop === "all" || w.tags.includes("m" + q.drop)) w.stream.destroy();
      if (q.used_gb !== undefined || q.room_gb !== undefined || q.clock || q.read) await worker.default.scheduled({}, env);
      return new PlainResponse(JSON.stringify({ ok: true, now: Date.now() + shift, problems, asked: test.asked, questions: test.questions ? test.questions.size : 0, stored: [...env.ROOM.all.values()].reduce((n, h) => n + h.data.size, 0),
        texts: q.dump ? spaces.flatMap(s => [...s.all.values()].map(h => JSON.stringify([...h.data]))) : undefined }));
    }
    // what stands for Cloudflare's own addresses
    if (req.url.startsWith("/turn/") && req.method === "POST") {
      const q = JSON.parse(body);
      await new Promise(ok => setTimeout(ok, 5 + Math.random() * 20));   // (the relay's answer takes its time)
      test.asked.push({ ttl: q.ttl, id: q.customIdentifier });
      if (!test.turn) return new PlainResponse("{}", { status: 500 });
      return new PlainResponse(JSON.stringify({ iceServers: [{ urls: ["stun:" + turn] }, { urls: [`turn:${turn}?transport=tcp`, `turn:${turn}?transport=udp`],
        username: options.turnUser || "user" + test.asked.length, credential: options.turnWord || "word" + test.asked.length }] }), { status: 201 });
    }
    if (req.url === "/usage" && req.method === "POST") {
      if (!test.figure) return new PlainResponse("{}", { status: 500 });
      test.questions = (test.questions || new Set()).add(body);
      return new PlainResponse(JSON.stringify({ data: { viewer: { accounts: [{ total: test.used === null ? [] : [{ sum: { egressBytes: test.used * 0.4e9 + (test.still ? 0 : test.tick = (test.tick || 0) + 1) } }, { sum: { egressBytes: test.used * 0.6e9 } }], days31: test.used === null && !test.before ? [] : [{ sum: { egressBytes: ((test.used || 0) * Math.max(1, test.behind || 1) + (test.before || 0)) * 1e9 + 1e6 } }], byKey: test.used === null ? [] : [{ sum: { egressBytes: test.used * (test.behind || 1) * 1e9 } }],
        rooms: Object.entries(test.rooms).map(([id, gb]) => ({ dimensions: { customIdentifier: id }, sum: { egressBytes: gb * 1e9 } })) }] } }, errors: null }));
    }
    return worker.default.fetch(new Request("http://127.0.0.1" + req.url, { method: req.method, headers, body: body && req.method === "POST" ? body : undefined }), env);
  }

  const server = http.createServer((req, res) => {
    const parts = [];
    req.on("data", d => parts.push(d));
    req.on("end", async () => {
      try {
        const r = await answer(req, Buffer.concat(parts).toString());
        res.writeHead(r.status, Object.fromEntries(r.headers));
        res.end(Buffer.from(await r.arrayBuffer()));
      } catch (e) {
        problems.push(String(e && e.stack || e));
        res.writeHead(500);
        res.end();
      }
    });
  });
  server.on("upgrade", async (req, stream) => {
    stream.on("error", () => {});
    const r = await answer(req, "");
    if (r.status !== 101) {
      stream.end(`HTTP/1.1 ${r.status} No\r\n${[...r.headers].map(([k, v]) => `${k}: ${v}\r\n`).join("")}Content-Length: 0\r\nConnection: close\r\n\r\n`);
      return;
    }
    const key = createHash("sha1").update(req.headers["sec-websocket-key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest("base64");
    stream.write(`HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ${key}\r\n\r\n`);
    r.webSocket.attach(stream);
  });
  await new Promise((ok, no) => { server.on("error", no); server.listen(port, "127.0.0.1", ok); });
  const at = `http://127.0.0.1:${server.address().port}`;
  env.TURN_API = at + "/turn";
  env.USAGE_API = at + "/usage";
  const figure = () => worker.default.scheduled({}, env).catch(() => {});
  await figure();
  setInterval(figure, 300000).unref();
  return { url: at, server, problems };
}

if (import.meta.url === pathToFileURL(process.argv[1] || "").href) {
  const s = await start(Number(arg("port", 8787)), { turn: arg("turn"), turnUser: arg("turn-user"), turnWord: arg("turn-word"), dev: has("dev") });
  console.log("room server: " + s.url);
}
