// OpenHoD's room server: a Cloudflare Worker that makes room codes, hands out the relay's passes and passes on the messages by which two
// games find each other (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md, sections 4 and 5; the brake: our own notes 4.3).
//
// Two kinds of Durable Object: Room, one for each room (it sleeps while nobody writes, with its WebSockets open), and Gate, one in all:
// tries per address, passes, and how much of the month's free relay amount is used. Nothing here logs a request, a code or a message.
// The last 6 characters of a code never come here. dev.mjs runs the same file on a PC, without Cloudflare.
//
// MOVE = "https://...": the server lives there from now on: whoever opens or joins a room is sent there, rooms that stand here go on.
// OFF = "1" turns everything off: no new rooms, no new passes, and what runs ends within the hour (online.py off).
// Secrets (never in a file of this project): TURN_KEY_ID, TURN_KEY_SECRET: the relay's key; ACCOUNT_ID, ANALYTICS_TOKEN: reads the usage;
// COUNT_WORD: opens /v1/count, the day's sums for us (no address, no name, no room).

const DEFAULTS = {
  MAX_PLAYERS: 6, MAX_KEPT: 32, MAX_KNOCKS: 4, KNOCK_SECONDS: 30, AWAY_SECONDS: 600, SILENT_SECONDS: 90, CHECK_SECONDS: 300, MAX_AGE_SECONDS: 86400,
  OPENS_AN_HOUR: 10, OPENS_A_DAY: 30, KNOCKS_IN_10_MINUTES: 30, MISSES_IN_10_MINUTES: 10, PASSES_AN_HOUR: 72, PASSES_A_MINUTE: 8, ROOMS_A_DAY: 500, ROOMS_OPEN: 100, HOME_ROOMS_OPEN: 3, LONELY_SECONDS: 21600, ALL_PASSES_A_DAY: 4000,
  WIDE: 4,   // an IPv6 /48 may have as much as this many homes
  ALL_PASSES_AN_HOUR: 600,   // of the whole server, whoever asks; the first half of it for everybody, the other for those who play already
  MESSAGES_AT_ONCE: 200, MESSAGES_A_SECOND: 20, MAX_MESSAGE: 12000, KNOCKER_MESSAGES: 8, HOST_DROPPED: 300,
  PASS_SECONDS: 900, RENEW_SECONDS: 420, RENEW_EARLIEST_SECONDS: 360,   // short: a pass can't be called back
  STOP_ROOMS_GB: 700, STOP_PASSES_GB: 800, FREE_GB: 1000, DAY_GB: 33, DAY_GB_SAVED: 60, DAY_GB_TO_END: 12,   // a thirtieth of the free amount, what earlier days left over, and what games that run may add
  HOME_GB: 10,   // one home's share of a day, over all its rooms (a player of six, 8 hours: about 1.5)
  STREAM_GB_AN_HOUR: 0.1,   // one player to one other, at most (200 enemies all the time); a room may have this for each such pair, and 1 GB
  FIGURE_STILL_SECONDS: 420, FIGURE_STILL_COVERED_SECONDS: 2700, FIGURE_OLD_SECONDS: 1200, FIGURE_TOO_OLD_SECONDS: 1800,   // no new rooms; no passes at all
  WARN_GB_AN_HOUR: 20, WARN_GB_A_DAY: 50,   // the count for us then says so (online.py count)
  STREAM_BYTES_A_SECOND: 10700,   // one player to one other, with wrapping: the plan's section 2
};
const LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const ROOM_NUMBER = /^[0-9A-HJKMNP-TV-Z]{6}$/;
const HOST = 1;

const clock = env => env.now ? env.now() : Date.now();
const limit = (env, name) => env[name] !== undefined ? Number(env[name]) : DEFAULTS[name];
const hex = bytes => [...bytes].map(b => b.toString(16).padStart(2, "0")).join("");
const random = n => crypto.getRandomValues(new Uint8Array(n));
const hash = async text => hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text))));

function refusal(status, word, more = {}) {
  const headers = { "X-HoD-Error": word, "Cache-Control": "no-store" };
  if (more.retry) headers["Retry-After"] = String(more.retry);
  if (more.until) headers["X-HoD-Until"] = String(more.until);
  if (more.move) headers["X-HoD-Move"] = more.move;
  if (more.protocol) headers["X-HoD-Host-Protocol"] = String(more.protocol);
  return new Response(null, { status, headers });
}
const STATUS = { slow_down: 429, limit: 503, down: 503, no_room: 404, door_closed: 409, full: 409, other_version: 409, too_old: 410, moved: 421 };
const refuse = (word, more) => refusal(STATUS[word] || 400, word, more);

/** The part of an address that stands for one home: IPv4 whole, IPv6 its first 64 bits. */
export function network(address) {
  if (!address.includes(":")) return address;
  if (address.includes(".")) return address.slice(address.lastIndexOf(":") + 1);   // ::ffff:1.2.3.4
  const [head, tail] = address.split("::");
  const a = head ? head.split(":") : [], b = tail ? tail.split(":") : [];
  const all = address.includes("::") ? [...a, ...Array(Math.max(0, 8 - a.length - b.length)).fill("0"), ...b] : a;
  return all.slice(0, 4).map(x => parseInt(x || "0", 16).toString(16)).join(":");
}
/** What one customer of a provider may hold: an IPv6 /48; "" for IPv4. */
export const wide = net => net.includes(":") ? net.split(":").slice(0, 3).join(":") + ":/48" : "";

/** The server's new address, or "": https and a name, nothing else. */
const moved = env => /^https:\/\/[a-z0-9.-]{4,200}$/.test(env.MOVE || "") ? env.MOVE : "";

const gate = env => env.GATE.get(env.GATE.idFromName("gate"));
async function askGate(env, what) {
  const r = await gate(env).fetch("https://gate/ask", { method: "POST", body: JSON.stringify(what) });
  return r.json();
}

export default {
  async fetch(request, env) {
    try {
      return await route(request, env);
    } catch {
      return refuse("down");   // (nothing of it is written down: it could hold a code)
    }
  },
  async scheduled(_event, env) {
    await gate(env).fetch("https://gate/figure", { method: "POST" });
  },
};

async function route(request, env) {
  const path = new URL(request.url).pathname.split("/").filter(Boolean);
  if (path[0] !== "v1") return refusal(404, /^v\d+$/.test(path[0] || "") ? "too_old" : "no_room");
  const net = network(request.headers.get("CF-Connecting-IP") || "none");
  // (Cloudflare's own counter for each of its places, rough and free: a flood ends here, before it uses up the day's requests to the objects)
  if (env.BURST && !(await env.BURST.limit({ key: net })).success) return refuse("slow_down", { retry: 60 });
  if (path[1] === "count" && path.length === 2 && request.method === "GET") {
    if (!env.COUNT_WORD || await hash(request.headers.get("X-HoD-Count") || "") !== await hash(env.COUNT_WORD)) return refuse("no_room");
    return new Response(JSON.stringify(await askGate(env, { kind: "count" })), { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
  }
  if (path[1] === "status" && path.length === 2 && request.method === "GET") {
    const s = await askGate(env, { kind: "status" });
    if (moved(env)) s.move = moved(env);
    return new Response(JSON.stringify(s), { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
  }
  const kind = path[1], number = path[2];
  if (!["open", "join", "resume"].includes(kind) || path.length !== (kind === "open" ? 2 : 3)) return refuse("no_room");
  if ((request.headers.get("Upgrade") || "").toLowerCase() !== "websocket") return refusal(426, "down");
  if (kind !== "open" && !ROOM_NUMBER.test(number)) return refuse("no_room");
  const protocol = request.headers.get("X-HoD-Protocol") || "";
  if (!/^\d{1,5}$/.test(protocol)) return refuse("too_old");

  if (kind === "open" && moved(env)) return refuse("moved", { move: moved(env) });
  const answer = await askGate(env, { kind, net });
  if (!answer.ok) return refuse(answer.why, answer);
  const headers = { Upgrade: "websocket", "X-Protocol": protocol, "X-Who": answer.who };
  if (kind === "open") {
    headers["X-Tag"] = answer.tag;
    for (let i = 0; i < 5; ++i) {
      const n = [...random(6)].map(b => LETTERS[b & 31]).join("");
      const r = await env.ROOM.get(env.ROOM.idFromName(n)).fetch("https://room/open", { headers: { ...headers, "X-Number": n } });
      if (r.status === 409) continue;
      if (r.status !== 101) await askGate(env, { kind: "closed", tag: answer.tag });
      return r;
    }
    await askGate(env, { kind: "closed", tag: answer.tag });
    return refuse("down");
  }
  if (kind === "resume") headers["X-Resume"] = request.headers.get("X-HoD-Resume") || "";
  const r = await env.ROOM.get(env.ROOM.idFromName(number)).fetch("https://room/" + kind, { headers });
  if (r.status === 404 && kind === "join" && moved(env)) return refuse("moved", { move: moved(env) });
  if (r.status === 404) await askGate(env, { kind: "miss", net });
  return r;
}

// ---- one room

export class Room {
  constructor(state, env) {
    this.state = state;
    this.env = env;
    this.admitting = null;
    this.sent = new Map();   // member: [messages left, when counted]; forgotten when the room sleeps, and then they are all left again
    state.blockConcurrencyWhile(async () => { this.room = await state.storage.get("room") || null; });
    state.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }

  limit(name) { return limit(this.env, name); }
  now() { return Math.floor(clock(this.env) / 1000); }
  save() { return this.state.storage.put("room", this.room); }
  sockets(n) { return n === undefined ? this.state.getWebSockets() : this.state.getWebSockets("m" + n); }
  inside() { return Object.keys(this.room.members).map(Number).filter(n => this.room.members[n].inside); }

  send(n, message) {
    for (const ws of this.sockets(n)) {
      try { ws.send(JSON.stringify(message)); } catch { /* closing */ }
    }
  }
  toInside(message, but) {
    for (const n of this.inside()) if (n !== but) this.send(n, message);
  }
  hangUp(ws, word) {
    try { ws.serializeAttachment({ n: 0 }); ws.send(JSON.stringify({ t: "closed", why: word })); } catch { /* closing */ }
    try { ws.close(1000, word); } catch { /* closed */ }
  }

  async fetch(request) {
    const kind = new URL(request.url).pathname.slice(1), h = request.headers, t = this.now();
    if (this.room) await this.look(t);
    if (kind === "open") {
      if (this.room) return refusal(409, "down");
      this.room = { number: h.get("X-Number"), tag: h.get("X-Tag"), protocol: Number(h.get("X-Protocol")), since: t, next: HOST + 1, members: {} };
      return this.take(HOST, h.get("X-Who"), t, true);
    }
    if (!this.room) return refuse("no_room");
    if (kind === "resume") {
      const word = await hash(h.get("X-Resume"));
      const n = Number(Object.keys(this.room.members).find(n => this.room.members[n].resume === word));
      if (!n) return refuse("no_room");
      const m = this.room.members[n];
      if (this.noPlaceFor(n)) return refuse("full");
      // (a pass sent shortly before the line broke, or while it was, may never have arrived: one more may be asked for at once.
      // A player notices a dead line after up to 50 seconds, the server later still: what counts is when it last heard them)
      const heard = Math.max(m.heard || 0, ...this.sockets(n).map(ws => this.heard(ws)));
      for (const ws of this.sockets(n)) this.hangUp(ws, "replaced");
      if (m.inside && m.pass > (heard || t) - 90 && t - (m.again || 0) >= this.limit("RENEW_EARLIEST_SECONDS")) {
        m.pass = t - this.limit("RENEW_EARLIEST_SECONDS");
        m.again = t;
      }
      m.away = 0;
      m.who = h.get("X-Who");
      const [mine, response] = this.accept(n, t);
      await this.save();
      mine.send(JSON.stringify({ t: "resumed", member: n, admitted: m.inside, members: this.inside().filter(k => k !== n) }));
      if (n === HOST)
        for (const k of Object.keys(this.room.members).map(Number)) if (!this.room.members[k].inside) this.send(HOST, { t: "knock", member: k });
      return response;
    }
    if (Number(h.get("X-Protocol")) !== this.room.protocol) return refuse("other_version", { protocol: this.room.protocol });
    if (this.room.members[HOST].away) return refuse("door_closed", { retry: 60 });
    if (this.present() >= this.limit("MAX_PLAYERS") || Object.keys(this.room.members).length >= this.limit("MAX_KEPT")) return refuse("full");   // (kept: with those away)
    if (Object.values(this.room.members).filter(m => !m.inside).length >= this.limit("MAX_KNOCKS")) return refuse("door_closed", { retry: this.limit("KNOCK_SECONDS") });
    const n = this.room.next++;
    const response = await this.take(n, h.get("X-Who"), t, false);
    this.send(HOST, { t: "knock", member: n });
    return response;
  }

  present() { return this.inside().filter(n => !this.room.members[n].away).length; }

  /** A guest who was away, and whose place somebody else has by now. */
  noPlaceFor(n) {
    const m = this.room.members[n];
    return n !== HOST && m.inside && !!m.away && this.present() >= this.limit("MAX_PLAYERS");
  }

  /** A new member with its connection. */
  async take(n, who, t, inside) {
    const resume = hex(random(16));
    this.room.members[n] = { inside, who, resume: await hash(resume), since: t, away: 0, pass: 0 };
    const [mine, response] = this.accept(n, t);
    await this.save();
    await this.wake(t);
    mine.send(JSON.stringify(inside ? { t: "opened", room: this.room.number, member: n, resume, max: this.limit("MAX_PLAYERS") } : { t: "waiting", member: n, resume }));
    return response;
  }

  accept(n, t) {
    const pair = new WebSocketPair();
    this.state.acceptWebSocket(pair[1], ["m" + n]);
    pair[1].serializeAttachment({ n, t });
    return [pair[1], new Response(null, { status: 101, webSocket: pair[0] })];
  }

  /** Who is silent, away for too long or never let in; the next look's time. */
  async look(t) {
    const r = this.room;
    let changed = false;
    for (const n of Object.keys(r.members).map(Number)) {
      const m = r.members[n];
      if (!m.inside) {
        if (t - m.since >= this.limit("KNOCK_SECONDS")) { this.out(n, "door_closed"); changed = true; }
        continue;
      }
      const heard = this.sockets(n).some(ws => this.heard(ws) > t - this.limit("SILENT_SECONDS"));
      if (heard && this.noPlaceFor(n)) { this.out(n, "full"); changed = true; continue; }
      if (heard === !!m.away) { m.away = heard ? 0 : t; changed = true; }   // (silent for a while, and then heard again on the same connection)
      if (m.away && t - m.away >= this.limit("AWAY_SECONDS")) {
        if (n === HOST) return this.end("room_over");
        this.out(n, "room_over");
        changed = true;
      }
    }
    if (t - r.since >= this.limit("MAX_AGE_SECONDS") || (!r.company && t - r.since >= this.limit("LONELY_SECONDS"))) return this.end("room_over");
    if (changed) await this.save();
  }
  /** When a connection last said something, in seconds. */
  heard(ws) {
    const ping = this.state.getWebSocketAutoResponseTimestamp(ws), a = ws.deserializeAttachment() || {};
    return Math.max(a.t || 0, ping ? Math.floor(ping.getTime() / 1000) : 0);
  }
  async wake(t) {
    if (!this.room) return;
    let next = t + this.limit("CHECK_SECONDS");
    for (const m of Object.values(this.room.members)) {
      if (!m.inside) next = Math.min(next, m.since + this.limit("KNOCK_SECONDS"));
      else if (m.away) next = Math.min(next, m.away + this.limit("AWAY_SECONDS"));
    }
    next = Math.max(next, t + 1) * 1000;
    const set = await this.state.storage.getAlarm();
    if (set === null || set > next || set <= t * 1000) await this.state.storage.setAlarm(next);
  }
  async alarm() {
    if (!this.room) return;
    const t = this.now();
    await this.look(t);
    await this.wake(t);
  }

  /** Puts a member out. (The caller saves.) */
  out(n, word) {
    const m = this.room.members[n];
    delete this.room.members[n];
    this.sent.delete(n);
    for (const ws of this.sockets(n)) this.hangUp(ws, word);
    if (m.inside) this.toInside({ t: "gone", member: n });
    else this.send(HOST, { t: "gone", member: n });
  }
  async end(word) {
    const tag = this.room && this.room.tag;
    this.room = null;
    for (const ws of this.sockets()) this.hangUp(ws, word);
    await this.state.storage.deleteAlarm();
    await this.state.storage.deleteAll();
    if (tag) await askGate(this.env, { kind: "closed", tag }).catch(() => {});   // (missed: it counts as open for a day)
  }

  /** False when this member writes too much. */
  mayWrite(n) {
    const t = clock(this.env) / 1000, inside = this.room.members[n].inside;
    // (who only knocks has two things to say, and gets no more with time; a new guest starts afresh)
    const most = this.limit(inside ? "MESSAGES_AT_ONCE" : "KNOCKER_MESSAGES"), more = inside ? this.limit("MESSAGES_A_SECOND") : 0;
    const [left, at] = this.sent.get(n) || [most, t];
    const now = Math.min(most, left + (t - at) * more) - 1;
    this.sent.set(n, [now, t]);
    return now >= 0;
  }

  async webSocketMessage(ws, text) {
    const a = ws.deserializeAttachment() || {}, n = a.n, t = this.now();
    if (!this.room || !n || !this.room.members[n]) return;
    if (!this.mayWrite(n)) {
      if (n === HOST) {   // (what is too much is dropped: others can make a host write, and nobody but the host ends a room)
        this.dropped = (this.dropped || 0) + 1;
        if (this.dropped >= this.limit("HOST_DROPPED")) {   // (each message counts for the day: the line is cut, the host comes back by resume)
          this.dropped = 0;
          try { ws.close(1008, "slow_down"); } catch { /* closed */ }
        }
        return;
      }
      this.out(n, "slow_down");
      return this.save();
    }
    if (t - a.t > 30) ws.serializeAttachment({ n, t });
    let q;
    if (typeof text !== "string" || text.length > this.limit("MAX_MESSAGE") + 1000) return;
    try { q = JSON.parse(text); } catch { return; }
    if (!q || typeof q !== "object") return;
    if (this.noPlaceFor(n)) {
      this.out(n, "full");
      return this.save();
    }
    if (this.room.members[n].away) { this.room.members[n].away = 0; await this.save(); }
    if (!this.room || !this.room.members[n]) return;
    const me = this.room.members[n], error = (why, more = {}) => this.send(n, { t: "error", why, until: more.until || 0, retry: more.retry || 0 });
    const other = Number.isInteger(q.member) ? this.room.members[q.member] : undefined;
    switch (q.t) {
      case "msg": {
        const to = Number.isInteger(q.to) ? this.room.members[q.to] : undefined;
        if (typeof q.d !== "string" || q.d.length > this.limit("MAX_MESSAGE") || !/^[A-Za-z0-9+/]*={0,2}$/.test(q.d) || !to || q.to === n) return;
        if (me.inside && to.inside || q.to === HOST || n === HOST) this.send(q.to, { t: "msg", from: n, d: q.d });
        return;
      }
      case "bye":
        if (n === HOST) return this.end("room_over");
        this.out(n, "bye");
        return this.save();
      case "refuse":
        if (n !== HOST || !other || other.inside || !["wrong_key", "door_closed", "full"].includes(q.why)) return;
        this.out(q.member, q.why);
        return this.save();
      case "remove":
        if (n !== HOST || !other || q.member === HOST || !["refused", "replaced", "room_over"].includes(q.why)) return;
        this.out(q.member, q.why);
        return this.save();
      case "admit":
        if (n !== HOST) return;
        // (one after the other: each has to see who came in before it, and the host's pass comes before the first guest)
        this.admitting = (this.admitting || Promise.resolve()).then(() => this.admit(q.member)).catch(() => {});
        return this.admitting;
      case "renew": {
        if (!me.inside) return;
        if (this.inside().length < 2) return error("slow_down", { retry: 60 });   // (alone there is no link; the next `admit` gives the host a new pass)
        const left = me.pass + this.limit("RENEW_EARLIEST_SECONDS") - t;
        if (left > 0) return error("slow_down", { retry: left });
        const pass = await this.pass(n, t, true);
        if (!this.room || !this.room.members[n]) return;
        if (pass.why) {
          me.pass = t - this.limit("RENEW_EARLIEST_SECONDS") + 45;   // (asked again every 60 seconds)
          error(pass.why, pass);
        } else {
          this.send(n, { t: "pass", pass });
        }
        return this.save();
      }
    }
  }

  async admit(n) {
    const t = this.now(), error = no => this.send(HOST, { t: "error", why: no.why, until: no.until || 0, retry: no.retry || 0 });
    const here = () => this.room && this.room.members[n] && !this.room.members[n].inside;   // (may have left at every wait)
    if (!Number.isInteger(n) || !here()) return;
    let no = this.present() >= this.limit("MAX_PLAYERS") ? { why: "full" } : null;
    if (!no && t - this.room.members[HOST].pass >= this.limit("RENEW_EARLIEST_SECONDS")) {
      const mine = await this.pass(HOST, t);
      if (mine.why) no = mine; else this.send(HOST, { t: "pass", pass: mine });
    }
    const theirs = no || !here() ? null : await this.pass(n, t);
    if (theirs && theirs.why) no = theirs;
    if (!here()) return this.room && this.save();
    if (!no && this.present() >= this.limit("MAX_PLAYERS")) no = { why: "full" };   // (somebody came back meanwhile)
    if (no) {
      if (no.why !== "full") error(no);
      this.out(n, no.why);
      return this.save();
    }
    this.room.members[n].inside = true;
    this.room.company = true;   // (a room that nobody ever joined ends sooner)
    this.sent.delete(n);
    await this.save();
    if (!this.room) return;
    this.send(n, { t: "admitted", pass: theirs, members: this.inside().filter(k => k !== n) });
    this.toInside({ t: "joined", member: n }, n);
  }

  /** A pass for a member, or {why, until}. */
  async pass(n, t, again = false) {
    const m = this.room.members[n], before = m.pass;
    m.pass = t;   // (before anything waits: two requests at once are one)
    let answer;
    try {
      answer = await askGate(this.env, { kind: "pass", who: m.who, tag: this.room.tag, age: t - this.room.since, first: !m.had, again, players: Math.max(2, this.present()) });
      if (answer.ok) {
        const pass = await makePass(this.env, this.room ? this.room.tag : "over");
        m.had = true;
        return pass;
      }
    } catch {
      answer = { why: "down" };
    }
    m.pass = before;
    return { why: answer.why, until: answer.until, retry: answer.retry };
  }

  async webSocketClose(ws, code) {
    try { ws.close(code === 1005 || code === 1006 ? 1000 : code); } catch { /* closed */ }
    const n = (ws.deserializeAttachment() || {}).n;
    if (!n || !this.room || !this.room.members[n] || this.sockets(n).some(o => o !== ws && (o.deserializeAttachment() || {}).n === n)) return;
    const t = this.now();
    this.room.members[n].heard = this.heard(ws);
    if (this.room.members[n].inside) this.room.members[n].away = this.room.members[n].away || t;
    else this.out(n, "bye");
    await this.save();
    await this.wake(t);
  }
  webSocketError(ws) { return this.webSocketClose(ws, 1011); }
}

async function makePass(env, tag) {
  const base = env.TURN_API || "https://rtc.live.cloudflare.com";
  const r = await fetch(`${base}/v1/turn/keys/${env.TURN_KEY_ID}/credentials/generate-ice-servers`, {
    method: "POST", signal: AbortSignal.timeout(10000), headers: { Authorization: "Bearer " + env.TURN_KEY_SECRET, "Content-Type": "application/json" },
    body: JSON.stringify({ ttl: limit(env, "PASS_SECONDS"), customIdentifier: tag }),
  });
  if (!r.ok) throw new Error("relay");
  for (const s of (await r.json()).iceServers) {
    // (the library reads "turn:name:port" and speaks UDP only; one address is enough, each further one would need its own name and word)
    const url = s.username && s.credential && [].concat(s.urls).find(u => /^turn:[^?]+:\d+\?transport=udp$/.test(u));
    if (url) return { urls: [url.split("?")[0]], user: s.username, cred: s.credential, ttl: limit(env, "PASS_SECONDS"), renew: limit(env, "RENEW_SECONDS") };
  }
  throw new Error("relay");
}

// ---- the one gate

export class Gate {
  constructor(state, env) {
    this.state = state;
    this.env = env;
    this.refused = {};   // since the last figure; written down with it
    state.blockConcurrencyWhile(async () => {
      this.day = await state.storage.get("day") || { day: 0, salt: "", rooms: 0 };
      this.use = await state.storage.get("use") || { at: 0, month: 0, gb: 0, rooms: {}, given: {} };
    });
  }

  limit(name) { return limit(this.env, name); }

  async fetch(request) {
    const what = new URL(request.url).pathname === "/figure" ? { kind: "figure" } : await request.json();
    const a = await this.answer(what);
    if (a.ok === false && what.kind !== "figure") {
      const word = `${what.kind} ${a.why}`;
      this.refused[word] = (this.refused[word] || 0) + 1;
    }
    return new Response(JSON.stringify(a));
  }

  /** What one day came to, for us. */
  sums(day) {
    return { date: new Date(day.day * 86400000).toISOString().slice(0, 10), rooms: day.rooms || 0, passes: day.passes || 0, gb: Math.round((day.gb || 0) * 1000) / 1000,
      refused: day.refused || {}, warnings: day.warnings || [] };
  }
  warn(word) {
    if (!(this.day.warnings || []).includes(word)) this.day.warnings = [...(this.day.warnings || []), word];
  }

  async answer(q) {
    const now = clock(this.env), t = Math.floor(now / 1000);
    const day = Math.floor(t / 86400);
    if (this.day.day !== day) {
      if (this.day.day) await this.state.storage.put("days", [...(await this.state.storage.get("days") || []), this.sums(this.day)].slice(-31));
      const open = Object.fromEntries(Object.entries(this.day.open || {}).filter(([, o]) => o.t > t - 86400 - 600));
      const missed = Math.max(0, Math.min(3, day - this.day.day - 1)), left = this.day.day ? this.share() - (this.day.gb || 0) + missed * this.limit("DAY_GB") : 0;
      this.day = { day, salt: hex(random(16)), rooms: 0, passes: 0, open, saved: Math.max(0, Math.min(this.limit("DAY_GB_SAVED"), left)) };
      // (no mark of an address outlives its day: not in the rooms' notes, not beside the open rooms)
      for (const o of Object.values(open)) o.w = "";
      for (const [k, g] of await this.state.storage.list({ prefix: "g:" })) {
        if (g.t < t - 172800) await this.state.storage.delete(k);
        else await this.state.storage.put(k, { ...g, w: [] });
      }
      const old = await this.state.storage.list({ prefix: "n:" });
      const keys = [...old.keys()];
      for (let i = 0; i < keys.length; i += 128) await this.state.storage.delete(keys.slice(i, i + 128));
      await this.state.storage.put("day", this.day);
    }
    if (q.kind === "figure") return this.figure(now, t);
    // (the clock that brings a figure every minute may be late, at Cloudflare's end or right after an upload)
    if (["status", "count", "open", "pass"].includes(q.kind) && t - this.use.at > 150 && t - (this.tried || 0) >= 30) {
      this.tried = t;
      await this.figure(now, t);
    }
    if (q.kind === "count") {
      const s = this.brake(t, now, "STOP_ROOMS_GB");
      return { state: s ? s.why : "open", month_gb: this.use.gb, figure_seconds_old: t - this.use.at, open_rooms: Object.keys(this.day.open || {}).length,
        days: [...(await this.state.storage.get("days") || []), this.sums(this.day)] };
    }
    if (q.kind === "status") {
      const s = this.brake(t, now, "STOP_ROOMS_GB");
      return { rooms: s ? s.why : "open", until: s && s.until || 0 };
    }

    // `who`: the marks of the home and, with IPv6, of the wider network; each has its own list of what it did and when
    const mark = async net => (await hash(this.day.salt + net)).slice(0, 24);
    if (q.kind === "closed") {
      if (this.day.open && this.day.open[q.tag]) {
        delete this.day.open[q.tag];
        await this.state.storage.put("day", this.day);
      }
      return { ok: true };
    }
    const who = q.who || [await mark(q.net), ...(wide(q.net) ? [await mark(wide(q.net))] : [])].join(".");
    const lists = [];
    for (const [i, m] of who.split(".").entries()) lists.push({ key: "n:" + m, seen: await this.state.storage.get("n:" + m) || {}, times: i ? this.limit("WIDE") : 1 });
    const wait = (name, seconds, most) => {
      for (const { seen, times } of lists) {
        const last = (seen[name] || []).filter(x => x > t - seconds);
        if (last.length >= most * times) return { ok: false, why: "slow_down", retry: Math.max(1, last[last.length - most * times] + seconds - t) };
      }
      return false;
    };
    const note = async (name, seconds) => {
      for (const { key, seen } of lists) {
        seen[name] = [...(seen[name] || []).filter(x => x > t - seconds), t];
        await this.state.storage.put(key, seen);
      }
    };
    if (["open", "join", "pass"].includes(q.kind) && wait("ban", 86400, 1)) return wait("ban", 86400, 1);
    const L = n => this.limit(n);
    let no;
    switch (q.kind) {
      case "open":
        no = this.brake(t, now, "STOP_ROOMS_GB") || wait("open", 3600, L("OPENS_AN_HOUR")) || wait("open", 86400, L("OPENS_A_DAY"));
        if (!no && (this.day.rooms >= L("ROOMS_A_DAY") || Object.keys(this.day.open || {}).length >= L("ROOMS_OPEN"))) no = { why: "down" };
        // (one home can't hold all the places: 3 open rooms, a /48 twelve)
        if (!no) for (const [i, m] of who.split(".").entries()) {
          if (Object.values(this.day.open || {}).filter(o => (o.w || "").split(".")[i] === m).length >= L("HOME_ROOMS_OPEN") * (i ? L("WIDE") : 1)) no = { why: "slow_down", retry: 600 };
        }
        if (no) return { ok: false, ...no };
        await note("open", 86400);
        ++this.day.rooms;
        q.tag = hex(random(8));   // the room's random id: on its passes, and in Cloudflare's figures
        this.day.open = { ...this.day.open, [q.tag]: { t, w: who } };
        await this.state.storage.put("day", this.day);
        return { ok: true, who, tag: q.tag };
      case "join":
      case "resume":
        no = wait("miss", 600, L("MISSES_IN_10_MINUTES")) || wait(q.kind, 600, L("KNOCKS_IN_10_MINUTES"));
        if (no) return no;
        await note(q.kind, 600);
        return { ok: true, who };
      case "miss":
        await note("miss", 600);
        return { ok: true };
      case "pass": {
        no = this.brake(t, now, "STOP_PASSES_GB") || wait("pass", 60, L("PASSES_A_MINUTE")) || wait("pass", 3600, L("PASSES_AN_HOUR"));
        // (who had passes of a room, and for how many players: readFigure looks whether it uses far more than a game can)
        const got = await this.state.storage.get("g:" + q.tag) || { t: t - q.age, w: [], n: 2 };
        got.n = Math.max(got.n, q.players);
        if (!no && this.tooMuch(q.tag, got, t)) no = { why: "limit", until: 0 };
        const hour = Math.floor(t / 3600), out = this.use.passes || {};
        const inAnHour = (out[hour] || 0) + (out[hour - 1] || 0) * (1 - t % 3600 / 3600);
        if (!no && inAnHour >= L("ALL_PASSES_AN_HOUR") / (q.first ? 2 : 1)) no = { why: "down" };
        if (!no && (this.day.passes || 0) >= L("ALL_PASSES_A_DAY")) no = { why: "down" };
        if (no) return { ok: false, ...no };
        await note("pass", 3600);
        if (!got.w.includes(who)) got.w = [...got.w, who].slice(-32);
        await this.state.storage.put("g:" + q.tag, got);
        this.day.passes = (this.day.passes || 0) + 1;
        await this.state.storage.put("day", this.day);
        this.use.times = [...(this.use.times || []), [t, q.again ? 1 : 0]].slice(-200);   // passes since the figure last moved; 1: asked for by a member who isn't alone, in a room that goes on
        this.use.last = t;
        this.use.passes = { [hour - 1]: out[hour - 1] || 0, [hour]: (out[hour] || 0) + 1 };
        this.use.given[hour] = (this.use.given[hour] || 0) + L("STREAM_BYTES_A_SECOND") * (q.players - 1) * L("RENEW_SECONDS") / 1e9;
        await this.state.storage.put("use", this.use);
        return { ok: true };
      }
    }
    return { ok: false, why: "down" };
  }

  /** What the month has used by now: Cloudflare's figure, and our guess for the hours it may not hold yet. */
  used(t) {
    const from = Math.floor((this.use.at - 3600) / 3600);
    let gb = this.use.gb;
    for (const [hour, x] of Object.entries(this.use.given)) if (Number(hour) >= from) gb += x;
    return gb;
  }
  /** Whether a room used far more than a game of its size can. */
  tooMuch(tag, got, t) {
    return (this.use.rooms[tag] || 0) > 1 + this.limit("STREAM_GB_AN_HOUR") * got.n * (got.n - 1) * (t - got.t) / 3600;
  }
  /** What today may use: its own share, and what the days before left over. */
  share() { return this.limit("DAY_GB") + (this.day.saved || 0); }
  /** Null, or why nothing is given out. */
  brake(t, now, stop) {
    if (String(this.env.OFF || "") === "1") return { why: "down" };   // the switch: no rooms and no passes from now on
    const d = new Date(now);
    // (without a fresh figure nobody knows what is used: closed, first for new rooms, then for all)
    if (t - this.use.at > this.limit(stop === "STOP_ROOMS_GB" ? "FIGURE_OLD_SECONDS" : "FIGURE_TOO_OLD_SECONDS")) return { why: "down" };
    if (this.use.stuck) return { why: "down" };   // (the figure stands still while passes are used: it is an old answer)
    if (this.use.month !== d.getUTCMonth() + 1) return { why: "down" };   // (a new month: until its first figure, a few minutes)
    // (a day's share: no fault and nobody uses up the month)
    if ((this.day.gb || 0) >= this.share() + (stop === "STOP_ROOMS_GB" ? 0 : this.limit("DAY_GB_TO_END"))) return { why: "limit", until: (this.day.day + 1) * 86400 };
    // (Cloudflare bills by a period that begins on any day of a month: the last 31 days hold it, whenever it began)
    const before = Math.max(0, (this.use.gb31 || 0) - this.use.gb), used = this.used(t);
    // (as fast as it grew last, for as long as passes last that are out already, and the figure's own delay)
    const ahead = (this.use.speed || 0) * (this.limit("PASS_SECONDS") + 900);
    // (no date: what these 31 days used leaves them day by day, not on the 1st)
    if (used + before >= this.limit(stop) || used + before + ahead >= this.limit("FREE_GB")) return { why: "limit", until: 0 };
    return null;
  }

  /** Whoever had passes of a room that used far more than a game gets nothing for a day, whether that room asks again or not; and so does a home
   * that used more than its share in all its rooms together. */
  async shares(t) {
    const homes = {}, ban = new Set();
    for (const [tag, gb] of Object.entries(this.use.rooms)) {
      const got = await this.state.storage.get("g:" + tag);
      if (!got || got.banned) continue;
      const marks = [...new Set(got.w.map(w => w.split(".")[0]))];
      for (const m of marks) homes[m] = (homes[m] || 0) + gb / marks.length;
      if (!this.tooMuch(tag, got, t)) continue;
      this.warn("a room used far more than a game");
      marks.forEach(m => ban.add(m));
      await this.state.storage.put("g:" + tag, { ...got, banned: true });
    }
    for (const [m, gb] of Object.entries(homes)) {
      if (gb <= this.limit("HOME_GB") || ban.has(m)) continue;
      this.warn("one home used far more than its share");
      ban.add(m);
    }
    for (const m of ban) {
      const seen = await this.state.storage.get("n:" + m) || {};
      if (!(seen.ban || []).some(x => x > t - 86400)) await this.state.storage.put("n:" + m, { ...seen, ban: [t] });
    }
  }

  /** One look at a time: whoever asks meanwhile gets the same one. */
  figure(now, t) {
    this.looking = this.looking || this.readFigure(now, t).finally(() => { this.looking = null; });
    return this.looking;
  }

  async readFigure(now, t) {
    if (!this.env.ANALYTICS_TOKEN) return { ok: false };
    const d = new Date(now), iso = x => new Date(x).toISOString().slice(0, 10), month = iso(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1));
    // (Cloudflare keeps an answer and gives it again to the same question, for 5 to 26 minutes when tried on 26 December 2026; times in the
    // question are rounded. With another row limit each minute it is a new question, and the answer about a minute old)
    const n = Math.floor(t / 60) % 5000;
    const query = `query($a:string!,$m:Date!,$p:Date!,$y:Date!,$t:Date!){viewer{accounts(filter:{accountTag:$a}){
      total:callsTurnUsageAdaptiveGroups(limit:${1000 + n},filter:{date_geq:$m,date_leq:$t}){dimensions{datetimeHour} sum{egressBytes}}
      byKey:callsTurnUsageAdaptiveGroups(limit:${100 + n},filter:{date_geq:$m,date_leq:$t}){dimensions{keyId} sum{egressBytes}}
      days31:callsTurnUsageAdaptiveGroups(limit:${2000 + n},filter:{date_geq:$p,date_leq:$t}){dimensions{datetimeHour} sum{egressBytes}}
      rooms:callsTurnUsageAdaptiveGroups(limit:${200 + n},orderBy:[sum_egressBytes_DESC],filter:{date_geq:$y,date_leq:$t}){dimensions{customIdentifier} sum{egressBytes}}}}}`;
    try {
      const r = await fetch(this.env.USAGE_API || "https://api.cloudflare.com/client/v4/graphql", {
        method: "POST", signal: AbortSignal.timeout(20000), headers: { Authorization: "Bearer " + this.env.ANALYTICS_TOKEN, "Content-Type": "application/json" },
        body: JSON.stringify({ query, variables: { a: this.env.ACCOUNT_ID, m: month, p: iso(now - 30 * 86400000), y: iso(now - 86400000), t: iso(now) } }),
      });
      const j = await r.json(), account = j.data.viewer.accounts[0];
      if (j.errors && j.errors.length || !account) throw new Error("usage");
      const same = this.use.month === d.getUTCMonth() + 1, before = same ? this.use.gb : 0;
      // (no line at all is what an unused month looks like, and a fault: with much given out it is a fault)
      // (of the last hours only: passes that nobody used leave no line either, and must not keep the server shut for good)
      const from = Math.max(Math.floor(Date.parse(month) / 3600000), Math.floor(t / 3600) - 4);
      const given = Object.entries(this.use.given).filter(([h]) => Number(h) >= from).reduce((a, [, x]) => a + x, 0);
      const lines = account.total.length + account.byKey.length, sum = rows => rows.reduce((a, x) => a + x.sum.egressBytes, 0) / 1e9;
      if (!lines && (before > 0 || given > 5)) throw new Error("usage");
      const said = Math.max(sum(account.total), sum(account.byKey));
      // (a month's sum never gets smaller, but for the noise of Cloudflare's sampling: such a figure is a fault, and no fresh one)
      if (!Number.isFinite(said) || said < before * 0.95 - 1) throw new Error("usage");
      const gb31 = sum(account.days31);
      if (!Number.isFinite(gb31) || gb31 < said * 0.95 - 1) throw new Error("usage");   // (the month lies inside these days)
      // (Cloudflare gives old answers at times, for half an hour on 26 December 2026. Passes are out, and not one byte more after ten minutes: that
      // is an old answer, not a quiet month, and no fresh figure)
      const still = same && said === this.use.said;
      const out = t - (this.use.last || 0) < this.limit("PASS_SECONDS") + 300;
      // (only when passes show that something goes on: a renewal, which only members get who aren't alone, or passes that together cover more than 45
      // minutes since it last moved, however far apart. A few may never have been used, after joins that failed; what was given isn't forgotten while the figure stands)
      const times = (this.use.times || []).filter(([at]) => at > t - 86400);
      let covered = 0, end = 0;
      for (const [at] of times) {
        covered += Math.max(0, Math.min(t, at + this.limit("PASS_SECONDS")) - Math.max(at, end));
        end = Math.max(end, at + this.limit("PASS_SECONDS"));
      }
      const goesOn = times.some(([, again]) => again) || covered > this.limit("FIGURE_STILL_COVERED_SECONDS");
      if (still && goesOn && t - times[0][0] > this.limit("FIGURE_STILL_SECONDS") && !this.use.stuck) {
        this.use.stuck = t;
        this.day.stuck = (this.day.stuck || 0) + 1;
        await this.state.storage.put("day", this.day);
      }
      // (it stays one until it moves, and brake() closes at once. After a while nothing can be running any more, and a figure that stands still is right
      // again: after two hours; the first time in a day after 20 minutes when no renewal said that there was a game, as joins may have failed; from the
      // third time on not before the next day)
      const sure = this.use.sure || times.some(([, again]) => again), often = this.day.stuck || 0;
      if (still && this.use.stuck && t - this.use.stuck < (often > 2 ? 86400 : sure || often > 1 ? 7200 : 1200)) {
        this.use.sure = sure;
        throw new Error("usage");
      }
      const gb = Math.max(said, before);
      // GB a second since the figure before; it falls slowly, so that one quiet look doesn't open everything again
      const speed = same && t > this.use.at ? Math.max((gb - before) / Math.max(60, t - this.use.at), (this.use.speed || 0) * 2 ** (-(t - this.use.at) / 300)) : 0;
      if (same || t - this.use.at < 7200) this.day.gb = (this.day.gb || 0) + gb - before;   // (a first look ever holds the whole month, not a day)
      if (speed * 3600 > this.limit("WARN_GB_AN_HOUR")) this.warn("the use grew unusually fast");
      if (this.day.gb > this.limit("WARN_GB_A_DAY")) this.warn("much used in one day");
      const rooms = {};
      for (const x of account.rooms) if (x.sum.egressBytes > 3e8) rooms[x.dimensions.customIdentifier] = x.sum.egressBytes / 1e9;
      const later = (this.use.times || []).filter(([at]) => at >= t);   // (given while this look was under way)
      this.use = { at: t, month: d.getUTCMonth() + 1, gb, gb31, said, times: still ? (this.use.stuck ? later : times) : out ? [[t, 0], ...later] : later, last: this.use.last || 0, speed, passes: this.use.passes || {}, rooms, given: Object.fromEntries(Object.entries(this.use.given).filter(([h]) => h * 3600 > t - 14400)) };
      await this.shares(t);
    } catch {
      await this.state.storage.put("use", this.use);   // (what was found out about it)
      return { ok: false };   // (the old figure stays, and grows too old by itself)
    }
    for (const [word, n] of Object.entries(this.refused)) this.day.refused = { ...this.day.refused, [word]: (this.day.refused && this.day.refused[word] || 0) + n };
    this.refused = {};
    await this.state.storage.put("use", this.use);
    await this.state.storage.put("day", this.day);
    return { ok: true };
  }
}
