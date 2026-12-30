// The room server's own test (test_roomserver.py starts it). `node test_worker.mjs [URL]`: against dev.mjs here, or another server that has POST /dev.
import http from "node:http";
import { start } from "./dev.mjs";
import { network, wide } from "./worker.mjs";

const PROTOCOL = 31;
let failed = 0, passed = 0;
const check = (ok, what, more) => { ok ? ++passed : ++failed; if (!ok) console.log("FAIL " + what + (more === undefined ? "" : ": " + JSON.stringify(more))); };
const own = process.argv[2] && !process.argv[2].startsWith("--") ? null : await start(0, { dev: true });
const url = own ? own.url : process.argv[2];
const dev = async q => (await fetch(url + "/dev", { method: "POST", body: JSON.stringify(q) })).json();
const sleep = ms => new Promise(ok => setTimeout(ok, ms));
// (its day begins at 6:00, whenever it is started: the server counts by days, and a case that ran over midnight counted anew)
const toSix = async (days = 0) => { const { now } = await dev({}); await dev({ clock: (days + 1) * 86400 + 6 * 3600 - Math.floor(now / 1000) % 86400 }); };
await toSix();

class Player {
  constructor(ws) {
    this.ws = ws; this.got = []; this.gone = false; this.wake = [];
    ws.addEventListener("message", e => { this.got.push(e.data === "pong" ? { t: "pong" } : JSON.parse(e.data)); this.wake.forEach(f => f()); });
    ws.addEventListener("close", () => { this.gone = true; this.wake.forEach(f => f()); });
  }
  /** The next message of a kind (those before it stay), or null after a while. */
  async next(t, ms = 1500) {
    const end = Date.now() + ms;
    for (;;) {
      const i = this.got.findIndex(m => m.t === t);
      if (i >= 0) return this.got.splice(i, 1)[0];
      if (Date.now() > end) return null;
      await Promise.race([new Promise(ok => this.wake.push(ok)), sleep(Math.max(1, end - Date.now()))]);
      this.wake = [];
    }
  }
  say(m) { this.ws.send(typeof m === "string" ? m : JSON.stringify(m)); }
  close() { this.ws.close(); }
}
let home = 0;
const newHome = () => `10.${++home >> 8}.${home & 255}.1`;
const headers = (from, more = {}) => ({ "X-Test-Address": from, "X-HoD-Protocol": String(PROTOCOL), ...more });
async function go(path, from, more) {
  const ws = new WebSocket(url.replace("http", "ws") + "/v1/" + path, { headers: headers(from, more) });
  const p = new Player(ws);
  const line = new Error("refused: " + path).stack.split("\n").slice(2, 4).join(" ").replace(/file:\S*\//g, "");
  await new Promise((ok, no) => {
    let open = false;
    ws.addEventListener("open", () => { open = true; ok(); });
    ws.addEventListener("error", async () => { if (open) return; const why = await refused(path, from, more); no(new Error(`refused: ${path}: ${JSON.stringify(why)} ${line}`)); });
  });
  return p;
}
/** What a refusal says. */
const refused = (path, from, more) => new Promise((ok, no) => {
  const r = http.request(url + "/v1/" + path, { headers: { ...headers(from, more), Connection: "Upgrade", Upgrade: "websocket", "Sec-WebSocket-Version": "13", "Sec-WebSocket-Key": "AAAAAAAAAAAAAAAAAAAAAA==" } });
  r.on("response", a => { a.resume(); ok({ status: a.statusCode, why: a.headers["x-hod-error"], retry: Number(a.headers["retry-after"] || 0), until: Number(a.headers["x-hod-until"] || 0), host: a.headers["x-hod-host-protocol"], move: a.headers["x-hod-move"] }); });
  r.on("upgrade", (_a, s) => { s.destroy(); ok({ status: 101 }); });
  r.on("error", no);
  r.end();
});
async function room(from = newHome()) {
  const host = await go("open", from), opened = await host.next("opened");
  return { host, number: opened.room, opened, from };
}
async function guest(r, from = newHome()) {
  const g = await go("join/" + r.number, from), w = await g.next("waiting");
  let k;
  do k = await r.host.next("knock"); while (k && k.member < w.member);   // (others may have knocked before)
  check(k && k.member === w.member, "the host hears who knocks", [k, w]);
  g.number = w.member; g.resume = w.resume; g.from = from;
  r.host.say({ t: "admit", member: w.member });
  g.admitted = await g.next("admitted");
  return g;
}

/** The time moves on while these players are there and ping. */
async function live(seconds, ...players) {
  for (; seconds > 0; seconds -= 80) {
    players.forEach(p => p.say("ping"));
    await sleep(15);
    await dev({ clock: Math.min(80, seconds) });
  }
}

const tests = {
  async "addresses"() {
    const cases = { "1.2.3.4": "1.2.3.4", "::ffff:1.2.3.4": "1.2.3.4", "2001:db8:1:2:3:4:5:6": "2001:db8:1:2", "2001:db8::6": "2001:db8:0:0", "2001:0db8:0001:0002::": "2001:db8:1:2" };
    for (const [a, n] of Object.entries(cases)) check(network(a) === n, "the home of " + a, network(a));
  },
  async "a wider network"() {
    check(wide(network("2001:db8:1:2::6")) === "2001:db8:1:/48" && wide("1.2.3.4") === "", "an IPv6 /48; none with IPv4", wide(network("2001:db8:1:2::6")));
    await dev({ set: { HOME_ROOMS_OPEN: 100 } });
    let n = 0, no;
    for (; n < 60; ++n) if ((no = await refused("open", `2001:db8:42:${n.toString(16)}::1`)).status !== 101) break;
    check(n === 40 && no.why === "slow_down", "many homes in one /48: 4 times one home's rooms", [n, no]);
    check((await refused("open", "2001:db8:43:1::1")).status === 101, "another /48 still can");
    await dev({ set: { HOME_ROOMS_OPEN: 3 } });
    const held = [];
    const one = newHome();
    for (let i = 0; i < 3; ++i) held.push(await room(one));
    check((await refused("open", one)).why === "slow_down", "a home's fourth open room");
    held[0].host.say({ t: "bye" });
    await held[0].host.next("closed");
    await sleep(50);
    held.push(await room(one));
    check(held[3].number, "one closed: again");
    for (n = 0; n < 20; ++n) if ((no = await refused("open", `2001:db8:44:${n.toString(16)}::1`)).status !== 101) break;
    check(n === 12 && no.why === "slow_down", "a /48's thirteenth open room", [n, no]);
    held.slice(1).forEach(h => h.host.say({ t: "bye" }));
  },
  async "nobody but the host ends a room"() {
    const r = await room(), g = await guest(r);
    for (let k = 0; k < 3; ++k) {
      const p = await go("join/" + r.number, newHome()), w = await p.next("waiting");
      await r.host.next("knock");
      for (let i = 0; i < 100; ++i) p.say({ t: "msg", to: 1, d: "eA==" });
      check((await p.next("closed", 3000)).why === "slow_down", "who only knocks has few words");
      await r.host.next("gone");
      let came = 0;
      while (await r.host.next("msg", 30)) ++came;
      check(came <= 8, "and the host hears no more of them", came);
      check(w.member > g.number, "a new number each");
    }
    for (let i = 0; i < 400; ++i) r.host.say({ t: "msg", to: g.number, d: "eA==" });   // (a host that answers too much)
    await sleep(300);
    check(!r.host.gone && !g.gone, "the room stands after a host's 400 messages at once");
    g.got = [];
    await dev({ clock: 20 });
    r.host.say({ t: "msg", to: g.number, d: "bGF0ZXI=" });
    check((await g.next("msg")).d === "bGF0ZXI=", "and goes on");
    for (const d of ["\u0001".repeat(3000), "x y", "\u00e4\u00e4", "\"".repeat(100), "A".repeat(12001)]) r.host.say({ t: "msg", to: g.number, d });
    check(!await g.next("msg", 200), "only base64, 12,000 characters as sent");
    r.host.say({ t: "msg", to: g.number, d: "A".repeat(12000) });
    check((await g.next("msg")).d.length === 12000, "12,000 pass");
    r.host.say({ t: "bye" });
  },
  async "the whole server's passes"() {
    await dev({ clock: 7200, used_gb: 0, set: { ALL_PASSES_AN_HOUR: 8 } });
    const r = await room(), a = await guest(r), b = await guest(r), q = await room();
    check(a.admitted && b.admitted, "three passes");
    const c = await guest(q);
    check(!c.admitted && (await c.next("closed")).why === "down", "the fifth first pass, whoever asks", c.admitted);
    await live(370, r.host, a, b);
    for (const p of [r.host, a, b]) p.say({ t: "renew" });
    check(await r.host.next("pass") && await a.next("pass") && await b.next("pass"), "those who play get theirs renewed");
    await live(370, r.host, a, b);
    for (const p of [r.host, a, b]) { p.say({ t: "renew" }); await sleep(40); }
    const no = await b.next("error");
    check(no && no.why === "down", "up to the whole hour's amount", no);
    await dev({ set: { ALL_PASSES_AN_HOUR: 600 } });
    r.host.say({ t: "bye" });
  },
  async "the whole server's rooms and day"() {
    await dev({ clock: 90000, used_gb: 0 });
    await dev({ clock: 90000, used_gb: 0, set: { ROOMS_OPEN: 2, ALL_PASSES_A_DAY: 3 } });
    const a = await room(), b = await room();
    check((await refused("open", newHome())).why === "down", "no third open room");
    b.host.say({ t: "bye" });
    await b.host.next("closed");
    await sleep(50);
    const c = await room();
    check(c.number, "one closed: a place is free");
    check((await guest(a)).admitted, "two passes");
    const g = await guest(a), h = await guest(a);
    check(g.admitted && !h.admitted && (await h.next("closed")).why === "down", "the day's three passes");
    await dev({ set: { ROOMS_OPEN: 100, ALL_PASSES_A_DAY: 4000 } });
    a.host.say({ t: "bye" }); c.host.say({ t: "bye" });
  },
  async "a day's rooms"() {
    await dev({ set: { HOME_ROOMS_OPEN: 100 } });
    const day = async () => { await dev({ figure: true, clock: 86400 }); await dev({ clock: 60 }); };
    await day();
    const from = newHome();
    let n = 0, no;
    for (; n < 40; ++n) {
      if (n && n % 10 === 0) await dev({ clock: 3601 });
      if ((no = await refused("open", from)).status !== 101) break;
    }
    check(n === 30 && no.why === "slow_down", "one home: 30 rooms a day", [n, no]);
    await day();
    await dev({ set: { ROOMS_A_DAY: 3 } });
    for (n = 0; n < 5; ++n) if ((no = await refused("open", newHome())).status !== 101) break;
    check(n === 3 && no.why === "down", "all together: the day's rooms", [n, no]);
    await day();
    check((await refused("open", newHome())).status === 101, "the next day");
    await dev({ set: { ROOMS_A_DAY: 500, HOME_ROOMS_OPEN: 3 } });
  },
  async "six players behind one address"() {
    const from = newHome(), r = await room(from), all = [];
    for (let i = 0; i < 5; ++i) all.push(await guest(r, from));
    check(all.every(g => g.admitted), "all let in within a minute");
    const players = [r.host, ...all];
    let missed = 0;
    for (let i = 0; i < 9; ++i) {   // (an hour and more)
      await live(450, ...players);
      for (const p of players) { p.got = []; p.say({ t: "renew" }); await sleep(10); }
      for (const p of players) missed += !await p.next("pass");
    }
    check(missed === 0, "each gets every new pass for over an hour", missed);
    r.host.say({ t: "bye" });
  },
  async "coming back while another is let in"() {
    const r = await room(), all = [];
    for (let i = 0; i < 5; ++i) all.push(await guest(r));
    all[0].close();
    await sleep(60);
    const p = await go("join/" + r.number, newHome()), w = await p.next("waiting");
    r.host.say({ t: "admit", member: w.member });
    const back = await go("resume/" + r.number, all[0].from, { "X-HoD-Resume": all[0].resume }).catch(() => null);
    const came = await p.next("admitted", 400), again = back && await back.next("resumed", 400);
    check(!came !== !again, "one of the two, never a seventh player", [came, again]);
    r.host.say({ t: "bye" });
  },
  async "heard again when the place is taken"() {
    for (const word of ["ping", { t: "msg", to: 1, d: "eA==" }]) {
      const r = await room(), all = [];
      for (let i = 0; i < 5; ++i) all.push(await guest(r));
      await live(400, r.host, ...all.slice(1));   // (one is silent, its connection stays open)
      const sixth = await guest(r);
      check(sixth.admitted, "a silent guest's place is free");
      all[0].say(word);
      await live(320, r.host, sixth, ...all);
      const no = await all[0].next("closed");
      check(no && no.why === "full" && !sixth.gone, "the one who comes back too late is told", [word, no]);
      r.host.say({ t: "bye" });
    }
  },
  async "a guest joins a host who waited"() {
    const r = await room(), g = await guest(r);
    g.say({ t: "bye" });
    await live(1200, r.host);
    const h = await guest(r);
    await live(180, r.host, h);
    check(h.admitted && (await (await fetch(url + "/v1/status")).json()).rooms === "open", "nobody else is shut out by it");
    await live(300, r.host, h);
    h.say({ t: "renew" });
    check(await h.next("pass"), "and they play on");
    r.host.say({ t: "bye" });
  },
  async "all a room keeps"() {
    await dev({ set: { MAX_KEPT: 4 } });
    const r = await room();
    for (let i = 0; i < 3; ++i) (await guest(r)).close();
    await sleep(60);
    check((await refused("join/" + r.number, newHome())).why === "full", "those who are away count here");
    await dev({ set: { MAX_KEPT: 32 } });
    check((await guest(r)).admitted, "below it: let in");
    r.host.say({ t: "bye" });
  },
  async "the reserve is for those who play"() {
    await dev({ clock: 7200, figure: true, used_gb: 0 });
    await dev({ clock: 31 * 86400, used_gb: 0, set: { ALL_PASSES_AN_HOUR: 4 } });
    const r = await room(), g = await guest(r), q = await room();
    check(g.admitted, "two passes: half of the hour's four");
    q.host.say({ t: "renew" });
    check((await q.host.next("error")).why === "slow_down", "no first pass as a renewal: alone");
    const h = await guest(q);
    check(!h.admitted && (await h.next("closed")).why === "down", "and none for the next room's players");
    await dev({ set: { ALL_PASSES_AN_HOUR: 600 } });
    q.host.say({ t: "bye" }); r.host.say({ t: "bye" });
  },
  async "words a second, a guest who stays away, many resumes"() {
    const r = await room(), g = await guest(r), h = await guest(r);
    for (let i = 0; i < 200; ++i) g.say({ t: "msg", to: 1, d: "eA==" });
    await sleep(200);
    await dev({ clock: 5 });
    for (let i = 0; i < 90; ++i) g.say({ t: "msg", to: 1, d: "eA==" });
    await sleep(200);
    check(g.gone === false, "20 a second come back");
    for (let i = 0; i < 60; ++i) g.say({ t: "msg", to: 1, d: "eA==" });
    if (!process.argv.includes("--sleep")) check((await g.next("closed")).why === "slow_down", "no more than that");
    h.close();
    await live(660, r.host);
    let left;
    do left = await r.host.next("gone", 500); while (left && left.member !== h.number);   // (the other one went before)
    check(left, "a guest away for 10 minutes is gone");
    check((await refused("resume/" + r.number, h.from, { "X-HoD-Resume": h.resume })).why === "no_room", "and can't come back by resume");
    const from = newHome();
    let n = 0, no;
    for (; n < 40; ++n) if ((no = await refused("resume/" + r.number, from, { "X-HoD-Resume": r.opened.resume })).status !== 101) break;
    check(n === 30 && no.why === "slow_down", "30 resumes in 10 minutes", [n, no]);
  },
  async "many passes at once"() {
    const from = newHome();
    let got = 0;
    for (let i = 0; i < 6; ++i) {
      const r = await room(from), g = await guest(r, from);
      got += !!g.admitted + r.host.got.filter(m => m.t === "pass").length;
      r.host.say({ t: "bye" });
    }
    check(got === 8, "one home: 8 passes in a minute", got);
  },
  async "a room, a guest, their messages"() {
    const r = await room();
    check(/^[0-9A-HJKMNP-TV-Z]{6}$/.test(r.number) && r.opened.member === 1 && /^[0-9a-f]{32}$/.test(r.opened.resume) && r.opened.max === 6 && !r.opened.pass, "opened", r.opened);
    const g = await go("join/" + r.number, newHome()), w = await g.next("waiting");
    await r.host.next("knock");
    g.say({ t: "msg", to: 1, d: "aGk=" });
    let m = await r.host.next("msg");
    check(m && m.from === w.member && m.d === "aGk=", "a knocking player's message to the host", m);
    r.host.say({ t: "msg", to: w.member, d: "eW8=" });
    m = await g.next("msg");
    check(m && m.from === 1 && m.d === "eW8=", "the host's answer", m);
    g.say({ t: "renew" });
    check(!await g.next("pass", 200) , "no pass before the host lets them in");
    r.host.say({ t: "admit", member: w.member });
    const a = await g.next("admitted"), p = await r.host.next("pass"), j = await r.host.next("joined");
    check(a && a.pass.urls.length === 1 && /^turn:[^?]+:\d+$/.test(a.pass.urls[0]) && a.pass.user && a.pass.cred && a.pass.ttl === 900 && a.pass.renew === 420, "the guest's pass", a);
    check(p && p.pass.user && p.pass.user !== a.pass.user, "the host's own pass comes with the first guest", p);
    check(j && j.member === w.member && a.members.join() === "1", "joined, and who is inside", [j, a]);
    const b = await guest(r);
    check(b.admitted.members.sort().join() === "1," + w.member, "the second guest hears of both", b.admitted);
    check(!await r.host.next("pass", 200), "the host's pass is still good: no second one");
    check((await g.next("joined")).member === b.number, "a guest hears of the next one");
    b.say({ t: "msg", to: w.member, d: "Z3Vlc3Q=" });
    check((await g.next("msg")).from === b.number, "guest to guest");
    b.say("ping");
    check(await b.next("pong"), "ping");
    b.say({ t: "bye" });
    check((await g.next("gone")).member === b.number && (await r.host.next("gone")).member === b.number, "gone, to all inside");
    const { asked } = await dev({});
    const ids = new Set(asked.slice(-3).map(x => x.id));
    check(ids.size === 1 && ![...ids][0].includes(r.number) && asked.at(-1).ttl === 900, "each pass carries the room's random id, not its number", asked.slice(-3));
    r.host.say({ t: "bye" });
    check((await g.next("closed")).why === "room_over", "the host leaves: the room is over");
    check((await refused("join/" + r.number, newHome())).why === "no_room", "its code is dead");
  },
  async "who may do what"() {
    const r = await room(), a = await guest(r), b = await go("join/" + r.number, newHome()), w = await b.next("waiting");
    await r.host.next("knock");
    b.say({ t: "msg", to: a.number, d: "eA==" });
    a.say({ t: "msg", to: w.member, d: "eA==" });
    check(!await a.next("msg", 200) && !await b.next("msg", 200), "one who only knocked and a guest can't write to each other");
    a.say({ t: "admit", member: w.member });
    a.say({ t: "remove", member: 1, why: "refused" });
    b.say({ t: "admit", member: w.member });
    check(!await b.next("admitted", 200) && !r.host.gone, "only the host lets in and puts out");
    r.host.say({ t: "refuse", member: w.member, why: "anything" });
    check(!await b.next("closed", 200), "a word of one's own isn't passed on");
    r.host.say({ t: "refuse", member: w.member, why: "wrong_key" });
    check((await b.next("closed")).why === "wrong_key", "refused with the word");
    r.host.say({ t: "remove", member: a.number, why: "refused" });
    check((await a.next("closed")).why === "refused" && (await r.host.next("gone")).member, "put out");
    check((await refused("resume/" + r.number, a.from, { "X-HoD-Resume": a.resume })).why === "no_room", "and no way back by resume");
    for (const bad of ["{", "[]", "null", "7", "{\"t\":\"msg\"}", "{\"t\":\"admit\",\"member\":\"__proto__\"}", "{\"t\":\"msg\",\"to\":\"constructor\",\"d\":\"eA==\"}", JSON.stringify({ t: "msg", to: 1, d: "x".repeat(20000) })]) r.host.say(bad);
    const c = await guest(r);
    check(c.admitted, "nonsense does no harm");
    r.host.close();
  },
  async "refusals before the door"() {
    const r = await room(), v = await go("join/" + r.number, newHome());
    check((await refused("join/ZZZZZZ", newHome())).why === "no_room", "an unknown number");
    check((await refused("join/" + r.number.toLowerCase() + "x", newHome())).why === "no_room", "no number at all");
    const o = await refused("join/" + r.number, newHome(), { "X-HoD-Protocol": "30" });
    check(o.why === "other_version" && o.host === String(PROTOCOL), "another protocol", o);
    check((await refused("join/" + r.number, newHome(), { "X-HoD-Protocol": "x" })).why === "too_old", "no protocol");
    const old = await fetch(url + "/v0/status");
    check(old.headers.get("x-hod-error") === "too_old", "an interface the server doesn't know");
    check((await refused("resume/" + r.number, newHome(), { "X-HoD-Resume": "0".repeat(32) })).why === "no_room", "a wrong resume word");
    v.close();
    r.host.close();
  },
  async "limits of a room"() {
    const r = await room();
    const all = [];
    for (let i = 0; i < 5; ++i) all.push(await guest(r));
    check(all.every(g => g.admitted), "five guests");
    check((await refused("join/" + r.number, newHome())).why === "full", "the seventh player");
    all[0].ws.close();
    await sleep(100);
    const again = await guest(r);
    check(again.admitted, "one who is away leaves a place");
    r.host.say({ t: "bye" });
    const q = await room(), waiting = [];
    for (let i = 0; i < 4; ++i) waiting.push(await go("join/" + q.number, newHome()));
    check((await refused("join/" + q.number, newHome())).why === "door_closed", "a fifth who knocks at once");
    await dev({ clock: 31 });
    check((await waiting[0].next("closed")).why === "door_closed" && (await q.host.next("gone")), "nobody opened in 30 seconds");
    const talker = await guest(q);
    for (let i = 0; i < 260; ++i) talker.say({ t: "msg", to: 1, d: "eA==" });
    if (!process.argv.includes("--sleep")) check((await talker.next("closed")).why === "slow_down", "one who floods is put out");
    q.host.close();
  },
  async "two let in at once"() {
    const r = await room();
    r.host.order = [];
    r.host.ws.addEventListener("message", e => r.host.order.push(JSON.parse(e.data).t));
    const two = [];
    for (let k = 0; k < 2; ++k) { const p = await go("join/" + r.number, newHome()); p.number = (await p.next("waiting")).member; two.push(p); }
    two.forEach(p => r.host.say({ t: "admit", member: p.number }));
    check(await two[0].next("admitted") && await two[1].next("admitted"), "two let in at once");
    for (let k = 0; k < 2; ++k) await guest(r);
    check(r.host.order.filter(x => x === "pass").length === 1, "one pass for the host", r.host.order);
    check(r.host.order.indexOf("pass") >= 0 && r.host.order.indexOf("pass") < r.host.order.indexOf("joined"), "the host's pass comes first", r.host.order);
    const g = [];
    for (let k = 0; k < 2; ++k) { const p = await go("join/" + r.number, newHome()); p.number = (await p.next("waiting")).member; g.push(p); }
    g.forEach(p => r.host.say({ t: "admit", member: p.number }));
    const came = [await g[0].next("admitted"), await g[1].next("admitted", 300)], no = await g[1].next("closed");
    check(came[0] && !came[1] && no && no.why === "full", "five guests, not six", [came, no]);
    r.host.say({ t: "bye" });
  },
  async "limits of an address"() {
    const from = newHome();
    for (let i = 0; i < 10; ++i) (await room(from)).host.say({ t: "bye" });
    let no = await refused("open", from);
    check(no.why === "slow_down" && no.status === 429 && no.retry > 3000 && no.retry <= 3600, "the eleventh room in an hour", no);
    check((await refused("open", newHome())).status === 101, "somebody else still can");
    const guesser = newHome();
    for (let i = 0; i < 10; ++i) await refused("join/ZZZZZ" + i, guesser);
    no = await refused("join/ZZZZZZ", guesser);
    check(no.why === "slow_down" && no.retry <= 600, "the eleventh wrong number", no);
    const r = await room();
    check((await refused("join/" + r.number, guesser)).why === "slow_down", "also with a right one then");
    const six = "2001:db8:7:7:";
    for (let i = 0; i < 10; ++i) await refused("join/ZZZZZ" + i, six + ":" + i);
    check((await refused("join/ZZZZZZ", six + "9:9:9:9")).why === "slow_down", "IPv6: one home, however many addresses");
    const eager = newHome();
    for (let i = 0; i < 30; ++i) await refused("join/" + r.number, eager);   // (each leaves again at once)
    check((await refused("join/" + r.number, eager)).why === "slow_down", "the 31st knock in 10 minutes");
    r.host.close();
  },
  async "passes of an address"() {
    await dev({ set: { PASSES_AN_HOUR: 3 } });
    const from = newHome(), r = await room(from), a = await guest(r, from), b = await guest(r, from), c = await go("join/" + r.number, from), w = await c.next("waiting");
    check(a.admitted && b.admitted, "three passes: the host and two");
    r.host.say({ t: "admit", member: w.member });
    const e = await r.host.next("error");
    check(e && e.why === "slow_down" && (await c.next("closed")).why === "slow_down", "the fourth", e);
    await dev({ set: { PASSES_AN_HOUR: 72 } });
    r.host.close();
  },
  async "renewal"() {
    const r = await room(), g = await guest(r);
    g.say({ t: "renew" });
    let e = await g.next("error");
    check(e && e.why === "slow_down" && e.retry > 300 && e.retry <= 360, "too early", e);
    await live(370, r.host, g);
    g.say({ t: "renew" }); g.say({ t: "renew" });
    const p = await g.next("pass");
    check(p && p.pass.user !== g.admitted.pass.user, "a new pass after 6 minutes", p);
    e = await g.next("error");
    check(e && e.why === "slow_down", "asked twice at once: one", e);
    await dev({ turn: false });
    r.host.say({ t: "renew" });
    e = await r.host.next("error");
    check(e && e.why === "down", "the relay's key fails", e);
    await dev({ turn: true, clock: 60 });
    r.host.say({ t: "renew" });
    check(await r.host.next("pass"), "a minute later it works again");
    r.host.close();
  },
  async "a broken connection"() {
    const r = await room(), g = await guest(r);
    await dev({ drop: String(g.number) });
    await sleep(100);
    r.host.say({ t: "msg", to: g.number, d: "bG9zdA==" });
    const back = await go("resume/" + r.number, g.from, { "X-HoD-Resume": g.resume });
    const m = await back.next("resumed");
    check(m && m.member === g.number && m.admitted && m.members.join() === "1" && !await r.host.next("gone", 100), "the same place again", m);
    back.say({ t: "renew" });
    check(await back.next("pass"), "a pass that may have been lost with the line: one more");
    const twice = await go("resume/" + r.number, g.from, { "X-HoD-Resume": g.resume });
    check((await back.next("closed")).why === "replaced" && await twice.next("resumed"), "resume takes the place of a connection that looks open");
    await sleep(100);
    r.host.say({ t: "msg", to: g.number, d: "aGk=" });
    check((await twice.next("msg")).d === "aGk=", "messages go to the new one");
    twice.say({ t: "renew" });
    check((await twice.next("error")).why === "slow_down", "but not again with the next break");
    await dev({ drop: "1" });
    await sleep(100);
    check((await refused("join/" + r.number, newHome())).why === "door_closed", "the host is away: nobody new");
    const host = await go("resume/" + r.number, r.from, { "X-HoD-Resume": r.opened.resume });
    check((await host.next("resumed")).members.join() === String(g.number), "the host is back");
    r.host = host;
    check((await guest(r)).admitted, "and lets somebody in");
    await dev({ drop: "1" });
    await sleep(100);
    await dev({ clock: 601 });
    check((await twice.next("closed")).why === "room_over", "the host stays away for 10 minutes: over");
  },
  async "a pass lost on a dead line"() {
    const r = await room(), g = await guest(r);
    await live(370, r.host, g);
    g.say({ t: "renew" });
    await g.next("pass");
    await live(80, r.host, g);
    await live(300, r.host);   // (the guest's line is dead: the server hears nothing, and notices late)
    const back = await go("resume/" + r.number, g.from, { "X-HoD-Resume": g.resume });
    back.say({ t: "renew" });
    check(await back.next("pass"), "given within 90 seconds before the last word: one more");
    await live(400, r.host, back);
    back.close();
    await sleep(50);
    const h = await go("resume/" + r.number, r.from, { "X-HoD-Resume": r.opened.resume });
    h.say({ t: "renew" });
    check(await h.next("pass"), "an old pass: as always");
    await live(200, h);
    const later = await go("resume/" + r.number, r.from, { "X-HoD-Resume": r.opened.resume });
    later.say({ t: "renew" });
    check((await later.next("error")).why === "slow_down", "a pass that had arrived long before the break: none");
    later.say({ t: "bye" });
  },
  async "silence, age"() {
    const r = await room(), g = await guest(r);
    await dev({ clock: 100 });   // (no ping of the host for 100 seconds, its connection looks open)
    check((await refused("join/" + r.number, newHome())).why === "door_closed", "a silent host counts as away");
    r.host.say("ping"); g.say("ping");
    await sleep(50);
    const more = await guest(r);
    check(more.admitted, "heard again on the same connection: back");
    r.host.close();
    await sleep(100);
    await dev({ clock: 601 });
    check(await g.next("closed"), "over");
    await dev({ set: { MAX_AGE_SECONDS: 60 } });
    const q = await room();
    await dev({ clock: 301 });
    check((await q.host.next("closed")).why === "room_over", "too old");
    await dev({ set: { MAX_AGE_SECONDS: 86400 } });
    const { stored } = await dev({ clock: 90000 });
    await sleep(200);
    check((await dev({})).stored === 0 || stored === 0, "nothing of a room is kept when it is over", (await dev({})).stored);
  },
  async "the brake"() {
    const status = async () => (await fetch(url + "/v1/status")).json();
    const month = async gb => { await dev({ figure: false, clock: 31 * 86400 }); await dev({ figure: true, used_gb: gb }); };
    await dev({ set: { DAY_GB: 1e6 } });   // (the day's share has its own test)
    await month(600);
    check((await status()).rooms === "open", "600 GB: open", await status());
    const r = await room(), g = await guest(r);
    await live(1140, r.host, g);
    await dev({ used_gb: 590 });
    check((await status()).rooms === "open", "a little smaller is noise");
    await live(1140, r.host, g);
    await dev({ used_gb: 300 });
    await dev({ clock: 1210, used_gb: 300 });
    check((await status()).rooms === "down", "much smaller is a fault: no fresh figure", await status());
    r.host.say({ t: "bye" });

    await month(null);
    check((await status()).rooms === "open", "a month without any use", await status());
    await dev({ set: { STREAM_BYTES_A_SECOND: 1e7 } });
    const o = await room();
    await guest(o);
    await dev({ clock: 1210, used_gb: null });
    check((await status()).rooms === "down", "no line though much was given out: a fault", await status());
    await dev({ clock: 5 * 3600, used_gb: null });
    check((await status()).rooms === "open", "but passes that nobody used don't keep it shut", await status());
    await dev({ set: { STREAM_BYTES_A_SECOND: 10700 } });

    await month(705);
    let s = await status();
    check(s.rooms === "limit" && s.until === 0, "705 GB: no new rooms", s);
    const no = await refused("open", newHome());
    check(no.why === "limit" && no.until === s.until && no.status === 503, "opening says so", no);

    await month(690);
    const q = await room(), h = await guest(q);
    await live(370, q.host, h);
    await dev({ used_gb: 705 });
    check((await status()).rooms === "limit", "705 GB while a game runs");
    h.say({ t: "renew" });
    check(await h.next("pass"), "which gets new passes");
    await live(370, q.host, h);
    await dev({ used_gb: 805 });
    h.say({ t: "renew" });
    let e = await h.next("error");
    check(e && e.why === "limit" && e.until === 0, "805 GB: no new passes", e);
    q.host.say({ t: "bye" });

    await month(100);
    await dev({ clock: 300, used_gb: 100 });
    check((await status()).rooms === "open", "100 GB");
    await dev({ clock: 300, used_gb: 300 });
    check((await status()).rooms === "limit", "200 GB in 5 minutes: at that speed the free amount is gone before the passes are", await status());
    for (let i = 0; i < 12; ++i) await dev({ clock: 300, used_gb: 301 });
    check((await status()).rooms === "open", "calm for an hour: open again", await status());

    const p = await room(), k = await guest(p);
    await dev({ figure: false });
    await live(1140, p.host, k);
    check((await status()).rooms === "open", "no figure for 19 minutes");
    k.say({ t: "renew" });
    check(await k.next("pass"), "passes as well");
    await live(160, p.host, k);
    check((await status()).rooms === "down" && (await refused("open", newHome())).why === "down", "22 minutes: no new rooms");
    await live(560, p.host, k);
    k.say({ t: "renew" });
    e = await k.next("error");
    check(e && e.why === "down", "half an hour: no passes for anybody", e);
    await dev({ figure: true, used_gb: 302 });
    k.say({ t: "renew" });
    e = await k.next("error");
    check(e && e.why === "slow_down", "(asked again too soon)", e);
    await dev({ clock: 50, used_gb: 302 });
    k.say({ t: "renew" });
    check(await k.next("pass"), "the figure is back: they come again");
    p.host.say({ t: "bye" });

    const from = newHome(), x = await room(from), y = await guest(x);
    await live(370, x.host, y);
    await dev({ room_gb: 50 });
    x.host.say({ t: "renew" });
    e = await x.host.next("error");
    check(e && e.why === "slow_down" && e.retry > 80000, "one room uses far more than a game can", e);
    x.host.say({ t: "bye" });
    const banned = await refused("open", from);
    check(banned.why === "slow_down" && banned.retry > 80000, "and its address gets nothing for a day", banned);

    await month(690);
    await dev({ set: { STREAM_BYTES_A_SECOND: 1e7 } });
    const z = await room();
    await guest(z);
    await guest(z);
    check((await status()).rooms === "limit", "our own guess counts for what the figure doesn't hold yet", await status());
    await dev({ set: { STREAM_BYTES_A_SECOND: 10700 } });
    await month(0);
    const last = await room(), one = await guest(last);
    await live(370, last.host, one);
    await dev({ set: { OFF: "1" } });
    one.say({ t: "renew" });
    e = await one.next("error");
    check(e && e.why === "down", "the switch: no passes", e);
    check((await status()).rooms === "down" && (await refused("open", newHome())).why === "down", "the switch: no rooms");
    await dev({ set: { OFF: "" } });
    await dev({ set: { DAY_GB: 33 } });
  },
  async "two ways to ask for the figure"() {
    const month = async () => (await (await fetch(url + "/v1/count", { headers: { "X-HoD-Count": "count-word" } })).json()).month_gb;
    await dev({ figure: false, clock: 31 * 86400 });
    await dev({ figure: true, used_gb: 40, behind: 0.5 });
    check(Math.abs(await month() - 40) < 0.001, "one is behind: the larger counts", await month());
    const before = (await dev({})).questions;
    for (let i = 0; i < 5; ++i) await dev({ clock: 60, used_gb: 40 });
    if (own) check((await dev({})).questions === before + 5, "never the same question twice: it would get the old answer");
    await dev({ used_gb: 40, behind: 1.5 });
    check(Math.abs(await month() - 60) < 0.001, "and the other way round", await month());
    await dev({ figure: false, clock: 31 * 86400 });   // (a new month: the smaller figures after this one are no fault then)
    await dev({ figure: true, used_gb: 0, behind: 1 });
  },
  async "an old answer that looks like a new one"() {
    const status = async () => (await (await fetch(url + "/v1/status")).json()).rooms;
    await dev({ figure: false, clock: 31 * 86400 });
    await dev({ figure: true, used_gb: 10, still: true });
    await dev({ clock: 7200, used_gb: 10 });
    check(await status() === "open", "nobody plays: a figure that stands still is right");
    const lone = await room();
    await guest(lone);
    lone.host.say({ t: "bye" });
    for (let i = 0; i < 30; ++i) await dev({ clock: 120 });
    check(await status() === "open", "passes that nobody used shut nothing", await status());
    for (let k = 0; k < 1; ++k) {
      const failed = await room();
      await guest(failed);
      failed.host.say({ t: "bye" });
      for (let i = 0; i < 8; ++i) await dev({ clock: 120 });
    }
    for (let i = 0; i < 15; ++i) await dev({ clock: 120 });
    check(await status() === "open", "nor a second join that failed, an hour later", await status());
    await dev({ still: false, clock: 3600 });
    await dev({ still: true, clock: 60 });

    const waits = await room(), came = await guest(waits);   // (a host who had a pass, and later a join that fails)
    came.say({ t: "bye" });
    await live(480, waits.host);
    const next = await guest(waits);
    check(next.admitted, "a second guest");
    next.say({ t: "bye" });
    await live(1200, waits.host);
    check(await status() === "open", "a host's second pass is no renewal", await status());
    waits.host.say({ t: "bye" });
    await dev({ still: false, clock: 3600 });
    await dev({ still: true, clock: 60 });

    let k = 0;
    for (; k < 4 && await status() === "open"; ++k) {   // (never a renewal, one new room every 15 minutes: the third may just tip it, when its two passes are a second apart)
      const one = await room();
      await guest(one);
      one.host.say({ t: "bye" });
      for (let i = 0; i < 9 && await status() === "open"; ++i) await dev({ clock: 100 });
    }
    check(await status() === "down" && k >= 3, "passes that cover 45 minutes and not one byte: closed", [await status(), k]);
    for (let i = 0; i < 100; ++i) await dev({ clock: 120 });
    check(await status() === "open", "open again later", await status());

    await dev({ still: false, clock: 86400 });
    await dev({ still: true, clock: 60 });
    let far = 0;
    for (; far < 12 && await status() === "open"; ++far) {   // (one pass an hour)
      const one = await room();
      await guest(one);
      one.host.say({ t: "bye" });
      for (let i = 0; i < 30 && await status() === "open"; ++i) await dev({ clock: 120 });
    }
    check(far >= 3 && far <= 5, "one pass an hour: closed as well, after the fourth", far);
    await dev({ still: false, clock: 86400 });
    await dev({ still: true, clock: 60 });

    const r = await room(), g = await guest(r);
    const play = async seconds => {   // (as a game does it: a new pass every 7 minutes)
      let came = 0;
      for (; seconds > 0; seconds -= 420) {
        await live(420, r.host, g);
        g.got = [];
        g.say({ t: "renew" }); r.host.say({ t: "renew" });
        came = await g.next("pass");
      }
      return came;
    };
    check(await play(420) && await status() === "open", "7 minutes with a game: not yet");
    await live(200, r.host, g);
    check(await status() === "down", "10 minutes with a game and not one byte more: closed at once", await status());
    await play(840);
    g.say({ t: "renew" });
    let e = await g.next("error");
    check(e && ["down", "slow_down"].includes(e.why) && !await play(420), "for passes as well", e);
    await dev({ still: false, clock: 60 });
    check(await status() === "open", "it moves again: open");
    check(await play(420), "and passes come");
    await dev({ still: true });
    await play(840);
    r.host.say({ t: "bye" });
    for (let i = 0; i < 20; ++i) await dev({ clock: 120 });
    check(await status() === "down", "closed though the game is over: the answer may be old");
    for (let i = 0; i < 160; ++i) await dev({ clock: 600 });
    check(await status() === "open", "the next day: a quiet month after all", await status());
    let seen = 0, shut = 0;
    for (let k = 0; k < 90; ++k) {   // (somebody who takes a pass every 13 minutes whenever they can, the figure never moves)
      if (await status() === "open") { ++seen; try { const x = await room(); await guest(x); x.host.say({ t: "bye" }); } catch { /* closed meanwhile */ } } else ++shut;
      for (let i = 0; i < 7; ++i) await dev({ clock: 112 });
    }
    check(seen < 25 && shut > 60, "20 hours of a standing figure: open for some of them at most", [seen, shut]);
    await dev({ still: false, figure: false, clock: 31 * 86400 });
    await dev({ figure: true, used_gb: 0 });
  },
  async "the days before this month, a day's share"() {
    const status = async () => (await fetch(url + "/v1/status")).json();
    await dev({ figure: false });
    await toSix(31);   // ("the next day" and one hour more stay in one day)
    await dev({ figure: true, used_gb: 30, before_gb: 600 });
    check((await status()).rooms === "open", "600 GB last month, 30 in this", await status());
    await dev({ used_gb: 30, before_gb: 680 });
    let s = await status();
    check(s.rooms === "limit" && s.until === 0, "710 GB in 31 days: closed, whenever the bill's month begins", s);
    await dev({ figure: false, clock: 31 * 86400, before_gb: 0 });
    await dev({ figure: true, used_gb: 10 });
    const r = await room(), g = await guest(r);
    await live(370, r.host, g);
    await dev({ set: { FREE_GB: 100000 } });   // (the growth itself would close, too)
    await dev({ used_gb: 10 + 33 + 60 - 1 });
    check((await status()).rooms === "open", "a day's share and what the days before left over", await status());
    await dev({ used_gb: 10 + 33 + 60 + 1 });
    s = await status();
    check(s.rooms === "limit" && s.until % 86400 === 0 && s.until * 1000 > 0, "94 GB: no new rooms until tomorrow", s);
    g.say({ t: "renew" });
    check(await g.next("pass"), "who plays goes on");
    await live(370, r.host, g);
    await dev({ used_gb: 10 + 33 + 60 + 13 });
    g.say({ t: "renew" });
    const e = await g.next("error");
    check(e && e.why === "limit" && e.until > 0, "12 GB more: games that run end, too", e);
    r.host.say({ t: "bye" });
    await dev({ clock: 86400, used_gb: 116 });
    await dev({ clock: 3600, used_gb: 116 });
    check((await status()).rooms === "open", "the next day", await status());
    await dev({ used_gb: 116 + 34 });
    check((await status()).rooms === "limit", "with nothing left over: 33 GB", await status());
    await dev({ set: { FREE_GB: 1000 }, figure: false, clock: 31 * 86400 });
    await dev({ figure: true, used_gb: 0 });
  },
  async "alone"() {
    const r = await room(), g = await guest(r);
    g.say({ t: "bye" });
    await r.host.next("gone");
    await live(800, r.host);
    r.host.got = [];
    r.host.say({ t: "renew" });
    const e = await r.host.next("error");
    check(e && e.why === "slow_down" && !await r.host.next("pass", 100), "a host alone gets no pass", e);
    const h = await guest(r);
    check(h.admitted && await r.host.next("pass"), "with the next guest they get one");
    r.host.say({ t: "bye" });
    const lonely = await room(), had = await room();
    (await guest(had)).say({ t: "bye" });
    await dev({ set: { LONELY_SECONDS: 400 } });
    await live(720, lonely.host, had.host);
    await dev({ clock: 1 });
    check((await lonely.host.next("closed"))?.why === "room_over" && !had.host.gone, "a room that nobody joined ends sooner");
    await dev({ set: { LONELY_SECONDS: 21600 } });
    had.host.say({ t: "bye" });
  },
  async "who had passes of an overused room"() {
    const a = newHome(), b = newHome(), r = await room(a), g = await guest(r, b);
    check(g.admitted, "two homes");
    r.host.say({ t: "bye" });
    await sleep(50);
    await dev({ room_gb_all: 40, clock: 60 });
    check((await refused("open", a)).why === "slow_down" && (await refused("open", b)).why === "slow_down", "both get nothing for a day, though the room never asked again");
    check((await refused("open", newHome())).status === 101, "others do");
    await dev({ room_gb_all: 0 });
    const c = newHome(), p = await room(c), q = await guest(p, c);
    check(q.admitted, "one home, two players");
    p.host.say({ t: "bye" });
    await sleep(50);
    await dev({ set: { HOME_GB: 0.5 } });
    await dev({ room_gb_all: 0.4, clock: 60 });
    check((await refused("open", c)).status === 101, "0.4 GB: its share");
    await dev({ room_gb_all: 0.8, clock: 60 });
    check((await refused("open", c)).why === "slow_down", "0.8 GB of 0.5: more than its share, though no room was too big");
    await dev({ room_gb_all: 0, set: { HOME_GB: 10 } });
  },
  async "a host's flood"() {
    if (process.argv.includes("--sleep")) return;   // (counted in memory)
    const r = await room(), g = await guest(r);
    for (let i = 0; i < 520; ++i) r.host.say({ t: "msg", to: g.number, d: "eA==" });
    await sleep(400);
    check(r.host.gone && !g.gone, "the line is cut after 300 dropped messages, the room stands");
    const back = await go("resume/" + r.number, r.from, { "X-HoD-Resume": r.opened.resume });
    check((await back.next("resumed")).members.length === 1, "and the host comes back");
    back.say({ t: "bye" });
  },
  async "the server moves"() {
    const r = await room();
    await dev({ set: { MOVE: "https://rooms.example.org" } });
    const no = await refused("open", newHome()), join = await refused("join/ZZZZZZ", newHome());
    check(no.why === "moved" && no.status === 421 && no.move === "https://rooms.example.org" && join.move === no.move, "whoever opens or joins is told where", [no, join]);
    check((await guest(r)).admitted && (await (await fetch(url + "/v1/status")).json()).move === no.move, "a room that stands goes on; the status says it, too");
    for (const bad of ["http://rooms.example.org", "https://a.b/c", "javascript:1", ""]) {
      await dev({ set: { MOVE: bad } });
      check((await refused("open", newHome())).status === 101, "no address: " + bad);
    }
    r.host.say({ t: "bye" });
  },
  async "the clock is late"() {
    await dev({ figure: false, clock: 1300 });
    const status = async () => (await (await fetch(url + "/v1/status")).json()).rooms;
    check(await status() === "down", "no figure for 21 minutes");
    await dev({ figure: true });   // (this alone brings none)
    await dev({ figure: false, clock: 31 });
    await dev({ figure: true });
    check(await status() === "open", "the server looks by itself when somebody asks");
  },
  async "the count for us"() {
    const count = async word => fetch(url + "/v1/count", { headers: word ? { "X-HoD-Count": word } : {} });
    check((await count()).status === 404 && (await count("wrong")).headers.get("x-hod-error") === "no_room", "nobody else sees it");
    await dev({ figure: true, clock: 86400, used_gb: 0 });
    await dev({ clock: 86400, used_gb: 0, set: { HOME_ROOMS_OPEN: 100 } });
    const from = newHome(), r = await room(from), g = await guest(r);
    await refused("join/ZZZZZZ", from);
    for (let i = 0; i < 10; ++i) await refused("open", from);
    await dev({ clock: 300, used_gb: 2 });
    let c = await (await count("count-word")).json(), d = c.days.at(-1);
    check(g.admitted && c.state === "open" && c.open_rooms >= 1 && Math.abs(c.month_gb - 2) < 0.001 && c.figure_seconds_old < 60, "the server's state", c);
    check(d.passes === 2 && d.rooms === 10 && d.gb === 2 && (process.argv.includes("--sleep") || d.refused["open slow_down"] === 1), "the day's sums", d);
    check(d.warnings.includes("the use grew unusually fast") && !d.warnings.includes("much used in one day"), "2 GB in 5 minutes: a warning", d);
    check(!JSON.stringify(c).includes(r.number) && !/\d+\.\d+\.\d+\.\d+/.test(JSON.stringify(c)), "no room, no address");
    r.host.say({ t: "bye" });
    await dev({ clock: 86400, used_gb: 60 });
    await dev({ clock: 60, used_gb: 60 });
    c = await (await count("count-word")).json();
    check(c.days.at(-2).rooms === 10 && c.days.at(-1).rooms === 0 && c.days.length <= 32, "the days before", c.days.slice(-2));
    check(c.days.at(-1).warnings.includes("much used in one day"), "58 GB in a day", c.days.at(-1));
    await dev({ set: { HOME_ROOMS_OPEN: 3 } });
  },
  async "what is kept"() {
    const from = "203.0.113.77", r = await room(from), g = await guest(r, "203.0.113.78");
    const texts = (await dev({ dump: true })).texts.join("\n");
    check(texts.includes(r.number) && !texts.includes("203.0.113") && !texts.includes(r.opened.resume) && !texts.includes(g.resume) && !texts.includes(g.admitted.pass.cred), "no address, resume word or pass is stored in the open");
    r.host.say({ t: "bye" });
    await sleep(50);
    check(!(await dev({ dump: true })).texts.join("\n").includes(r.number), "a room's number goes with it");
    await guest(await room(newHome()));
    const marks = t => [...t.matchAll(/"(?:w|who)":\s*\[?"([0-9a-f]{24})|n:([0-9a-f]{24})/g)].map(m => m[1] || m[2]);
    check(marks((await dev({ dump: true })).texts.filter(x => !x.includes('"room"')).join("\n")).length > 0, "marks of today");
    await dev({ clock: 86400 });
    await dev({ clock: 60 });
    const left = marks((await dev({ dump: true })).texts.filter(x => !x.includes('"room"')).join("\n"));
    check(left.length === 0, "no mark of an address outlives its day", left);
  },
};

const only = process.argv.find(a => a.startsWith("--only="));
for (const [name, test] of Object.entries(tests)) {
  if (only && !name.includes(only.slice(7))) continue;
  try { await test(); } catch (e) { check(false, name, String(e.stack || e)); }
}
if (own) check(own.problems.length === 0, "no error inside the server", own.problems.slice(0, 3));
console.log(`test_worker${process.argv.includes("--sleep") ? " (asleep between events)" : ""}: ${passed} ok, ${failed} failed`);
process.exit(failed ? 1 : 0);
