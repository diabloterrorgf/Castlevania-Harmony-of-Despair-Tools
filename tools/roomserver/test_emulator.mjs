// The server's test in Cloudflare's own runtime on this PC (miniflare): node test_emulator.mjs FOLDER_WITH_node_modules
// Whatever the server asks of the internet is answered here; nothing leaves the PC.
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const { Miniflare, Response, convertV4MiniflareOptions } = createRequire(path.resolve(process.argv[2], "x.js"))("miniflare");
const test = { used: 0, rooms: {}, figure: true, turn: true, asked: [] };

async function internet(request) {
  const q = JSON.parse(await request.text() || "{}"), url = new URL(request.url);
  if (url.hostname === "steer.test") {
    if (q.used_gb !== undefined) test.used = q.used_gb;
    if (q.room_gb !== undefined) for (const t of q.tags) test.rooms[t] = q.room_gb;
    if (q.room_gb_all !== undefined) test.rooms = q.room_gb_all ? Object.fromEntries(test.asked.slice(-2).map(x => [x.id, q.room_gb_all])) : {};
    if (q.figure !== undefined) test.figure = q.figure;
    if (q.turn !== undefined) test.turn = q.turn;
    if (q.still !== undefined) test.still = q.still;
    if (q.behind !== undefined) test.behind = q.behind;
    if (q.before_gb !== undefined) test.before = q.before_gb;
    return Response.json({ asked: test.asked });
  }
  if (url.hostname === "rtc.live.cloudflare.com") {
    test.asked.push({ ttl: q.ttl, id: q.customIdentifier });
    if (!test.turn) return new Response("{}", { status: 500 });
    return Response.json({ iceServers: [{ urls: ["stun:stun.cloudflare.com:3478"] }, { urls: ["turn:turn.cloudflare.com:3478?transport=udp", "turn:turn.cloudflare.com:3478?transport=tcp"],
      username: "user" + test.asked.length, credential: "word" + test.asked.length }] }, { status: 201 });
  }
  if (url.hostname === "api.cloudflare.com" && test.figure)
    return Response.json({ data: { viewer: { accounts: [{ total: test.used === null ? [] : [{ sum: { egressBytes: test.used * 0.4e9 + (test.still ? 0 : test.tick = (test.tick || 0) + 1) } }, { sum: { egressBytes: test.used * 0.6e9 } }], days31: test.used === null && !test.before ? [] : [{ sum: { egressBytes: ((test.used || 0) * Math.max(1, test.behind || 1) + (test.before || 0)) * 1e9 + 1e6 } }], byKey: test.used === null ? [] : [{ sum: { egressBytes: test.used * (test.behind || 1) * 1e9 } }],
      rooms: Object.entries(test.rooms).map(([id, gb]) => ({ dimensions: { customIdentifier: id }, sum: { egressBytes: gb * 1e9 } })) }] } }, errors: null });
  return new Response("{}", { status: 500 });
}

const mf = new Miniflare(convertV4MiniflareOptions({
  host: "127.0.0.1", port: 0, modulesRoot: here,
  modules: ["emulator_worker.mjs", "worker.mjs"].map(f => ({ type: "ESModule", path: path.join(here, f), contents: readFileSync(path.join(here, f), "utf8") })),
  compatibilityDate: "2026-12-01", outboundService: internet, cf: false,
  durableObjects: { ROOM: { className: "TestRoom", useSQLite: true }, GATE: { className: "TestGate", useSQLite: true } },
  bindings: { TURN_KEY_ID: "local", TURN_KEY_SECRET: "local", ANALYTICS_TOKEN: "local", ACCOUNT_ID: "local", COUNT_WORD: "count-word" },
}));
const url = String(await mf.ready).replace(/\/$/, "");
await fetch(url + "/dev", { method: "POST", body: JSON.stringify({ used_gb: 0 }) });
const code = await new Promise(ok => spawn(process.execPath, [path.join(here, "test_worker.mjs"), url, ...process.argv.slice(3)], { stdio: "inherit" }).on("exit", ok));
await mf.dispose();
console.log("test_emulator: " + (code ? "failed" : "0 failed"));
process.exit(code || 0);
