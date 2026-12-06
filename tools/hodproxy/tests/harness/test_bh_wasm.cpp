// Tests of the WebAssembly front end's runtime layer (tools/hodproxy/behaviour/bh_wasm.h) on the patched wasm3:
// gas, the CPU time guard in the gas op, memory bounds, stack, memory.grow against the mod's 16 MB, imports.
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_wasm.h"

using namespace bh;
static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static std::string g_log;
static void sink(const char* line) {
  g_log += line;
  g_log += "\n";
}
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }
static std::vector<uint8_t> g_wasm;

m3ApiRawFunction(t_log) {
  m3ApiGetArgMem(const char*, p);
  m3ApiGetArg(int32_t, len);
  if (len < 0 || len > 256) m3ApiTrap("log: length");
  m3ApiCheckMem(p, (size_t)len);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  mod_log(*wm->mod, "%.*s", (int)len, p);
  m3ApiSuccess();
}
static bool link(WasmMod* wm, void*) {
  M3Result r = m3_LinkRawFunction(wm->module, "hod", "log", "v(*i)", &t_log);
  return !r || r == m3Err_functionLookupFailed;
}

struct T {
  Mod mod;
  WasmMod* wm;
};
static T* mk(const char* id) {
  T* t = new T();
  mod_init(t->mod, id, 0, sink);
  t->wm = wm_load(&t->mod, g_wasm.data(), (uint32_t)g_wasm.size(), link, nullptr);
  return t;
}
static void rm(T* t) {
  wm_close(t->wm);
  delete t;
}
static WasmCallResult call1(T* t, const char* fn, int32_t a, int32_t* out, uint64_t units = kWasmHandlerUnits,
                            double cpu = 20) {
  const void* argv[1] = {&a};
  IM3Function f = nullptr;
  IM3Function probe = nullptr;
  uint32_t argc = m3_FindFunction(&probe, t->wm->rt, fn) ? 1 : m3_GetArgCount(probe);
  WasmCallResult r = wm_call(t->wm, fn, argc, argv, units, cpu, &f);
  if (getenv("WDBG")) printf("  [%s(%d) -> %d off=%d err=%s]\n", fn, a, (int)r, (int)t->mod.off.load(), t->wm->last_error);
  if (r == WCALL_OK && out) {
    const void* rv[1] = {out};
    m3_GetResults(f, 1, rv);
  }
  return r;
}

// --- the pre-validator (bh_wasmcheck.h) ---------------------------------------------------------------------------
typedef std::vector<uint8_t> Bytes;
static const uint8_t kAdd[] = {0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00, 0x01, 0x07, 0x01, 0x60, 0x02, 0x7f,
                               0x7f, 0x01, 0x7f, 0x03, 0x02, 0x01, 0x00, 0x07, 0x07, 0x01, 0x03, 0x61, 0x64, 0x64,
                               0x00, 0x00, 0x0a, 0x09, 0x01, 0x07, 0x00, 0x20, 0x00, 0x20, 0x01, 0x6a, 0x0b};
static void leb(Bytes& b, uint32_t v) {
  do {
    uint8_t c = v & 0x7F;
    v >>= 7;
    b.push_back(c | (v ? 0x80 : 0));
  } while (v);
}
static void sec(Bytes& m, uint8_t id, const Bytes& body) {
  m.push_back(id);
  leb(m, (uint32_t)body.size());
  m.insert(m.end(), body.begin(), body.end());
}
static void name(Bytes& b, const char* s) {
  leb(b, (uint32_t)strlen(s));
  b.insert(b.end(), s, s + strlen(s));
}
// A module: type () -> i32 (or `type` bytes), optional import, optional memory, one function `code` (body bytes
// after the locals), exported as "f"
struct ModSpec {
  Bytes type = {0x60, 0x00, 0x01, 0x7F};
  const char* imp_mod = nullptr;
  uint8_t imp_kind = 0;
  Bytes mem;          // memory section body ({} = none)
  Bytes code = {0x41, 0x07, 0x0B};
  Bytes extra;        // raw sections appended at the end
  int extra_id = -1;  // a section inserted after the memory section
  Bytes extra_body;
};
static Bytes build(const ModSpec& sp) {
  Bytes m = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00}, b;
  b = {0x01};
  b.insert(b.end(), sp.type.begin(), sp.type.end());
  sec(m, 1, b);
  if (sp.imp_mod) {
    b = {0x01};
    name(b, sp.imp_mod);
    name(b, "x");
    b.push_back(sp.imp_kind);
    if (sp.imp_kind == 0) b.push_back(0x00);
    else if (sp.imp_kind == 2) { b.push_back(0x01); b.push_back(0x00); b.push_back(0x01); }
    else { b.push_back(0x7F); b.push_back(0x00); }
    sec(m, 2, b);
  }
  sec(m, 3, Bytes{0x01, 0x00});
  if (!sp.mem.empty()) sec(m, 5, sp.mem);
  if (sp.extra_id >= 0) sec(m, (uint8_t)sp.extra_id, sp.extra_body);
  b = {0x01};
  name(b, "f");
  b.push_back(0x00);
  leb(b, sp.imp_mod && sp.imp_kind == 0 ? 1 : 0);
  sec(m, 7, b);
  Bytes body = {0x00};
  body.insert(body.end(), sp.code.begin(), sp.code.end());
  b = {0x01};
  leb(b, (uint32_t)body.size());
  b.insert(b.end(), body.begin(), body.end());
  sec(m, 10, b);
  m.insert(m.end(), sp.extra.begin(), sp.extra.end());
  return m;
}
static std::string pre(const Bytes& m) {
  char why[96] = "";
  return wasm_precheck(m.data(), (uint32_t)m.size(), why, sizeof why) ? std::string("ok") : std::string(why);
}

static void test_precheck() {
  CHECK(pre(Bytes(std::begin(kAdd), std::end(kAdd))) == "ok", "the self-check module passes");
  CHECK(pre(g_wasm) == "ok", "clang's -mcpu=mvp test module passes");
  ModSpec sp;
  CHECK(pre(build(sp)) == "ok", "a minimal module passes");
  sp.mem = {0x01, 0x01, 0x01, 0x80, 0x02};   // min 1, max 256
  CHECK(pre(build(sp)) == "ok", "memory max 256 pages passes");
  sp.mem = {0x01, 0x00, 0x01};
  CHECK(pre(build(sp)).find("declared maximum") != std::string::npos, "memory without a max: refused");
  sp.mem = {0x01, 0x01, 0x01, 0x81, 0x02};   // max 257
  CHECK(pre(build(sp)).find("over 256") != std::string::npos, "memory max 257: refused");
  sp.mem = {0x01, 0x03, 0x01, 0x02};
  CHECK(pre(build(sp)).find("shared") != std::string::npos, "shared memory: refused");
  sp.mem = {0x02, 0x01, 0x00, 0x01, 0x01, 0x00, 0x01};
  CHECK(pre(build(sp)) == "too many entries", "two memories: refused");
  sp = ModSpec();
  sp.imp_mod = "hod";
  CHECK(pre(build(sp)) == "ok", "a function import from hod passes");
  sp.imp_mod = "env";
  CHECK(pre(build(sp)).find("other than \"hod\"") != std::string::npos, "an import from env: refused");
  sp.imp_mod = "hod";
  sp.imp_kind = 2;
  CHECK(pre(build(sp)).find("only functions") != std::string::npos, "an imported memory: refused");
  sp.imp_kind = 3;
  CHECK(pre(build(sp)).find("only functions") != std::string::npos, "an imported global: refused");
  sp = ModSpec();
  sp.mem = {0x01, 0x01, 0x01, 0x01};
  sp.code = {0x41, 0x00, 0x41, 0x00, 0x41, 0x00, 0xFC, 0x0B, 0x00, 0x41, 0x07, 0x0B};   // memory.fill
  CHECK(pre(build(sp)).find("0xFC") != std::string::npos, "bulk memory (memory.fill): refused");
  sp.code = {0x41, 0x00, 0xFD, 0x0F, 0x1A, 0x41, 0x07, 0x0B};
  CHECK(pre(build(sp)).find("SIMD") != std::string::npos, "SIMD: refused");
  sp.code = {0x41, 0x07, 0xC0, 0x0B};
  CHECK(pre(build(sp)).find("sign-extension") != std::string::npos, "i32.extend8_s: refused");
  sp.code = {0xD0, 0x70, 0x1A, 0x41, 0x07, 0x0B};
  CHECK(pre(build(sp)).find("outside") != std::string::npos, "ref.null: refused");
  sp.code = {0x02, 0x00, 0x41, 0x07, 0x0B, 0x0B};   // block with a type-index block type
  CHECK(pre(build(sp)).find("multi-value") != std::string::npos, "a type-index block type: refused");
  sp.code = {0x41, 0x07, 0x0B, 0x01};
  CHECK(pre(build(sp)).find("after the function's end") != std::string::npos, "code after the end: refused");
  sp.code = {0x02, 0x7F, 0x41, 0x07, 0x0B};
  CHECK(pre(build(sp)).find("without its end") != std::string::npos, "a body without its end: refused");
  sp.code = {0x41, 0x80, 0x80, 0x80, 0x80, 0x70, 0x0B};   // i32.const with a bad 5th byte
  CHECK(pre(build(sp)).find("LEB128") != std::string::npos, "an over-long signed LEB128: refused");
  sp.code = {0x41, 0xFF, 0xFF, 0xFF, 0xFF, 0x07, 0x0B};   // i32.const 0x7FFFFFFF
  CHECK(pre(build(sp)) == "ok", "i32.const INT32_MAX passes");
  sp.code = {0x41, 0x80, 0x80, 0x80, 0x80, 0x78, 0x0B};   // i32.const INT32_MIN
  CHECK(pre(build(sp)) == "ok", "i32.const INT32_MIN passes");
  sp = ModSpec();
  sp.type = {0x60, 0x00, 0x02, 0x7F, 0x7F};
  sp.code = {0x41, 0x01, 0x41, 0x02, 0x0B};
  CHECK(pre(build(sp)).find("multi-value") != std::string::npos, "two results: refused");
  sp = ModSpec();
  sp.mem = {0x01, 0x01, 0x01, 0x01};
  sp.extra_id = 12;
  sp.extra_body = {0x00};
  CHECK(pre(build(sp)).find("out of order") != std::string::npos || pre(build(sp)).find("data-count") != std::string::npos,
        "a data-count section: refused");
  Bytes data = {0x01, 0x01, 0x00};   // passive data segment
  Bytes m = build(ModSpec());
  sec(m, 11, data);
  CHECK(pre(m).find("not MVP") != std::string::npos || pre(m).find("without a memory") != std::string::npos,
        "a passive data segment: refused");
  sp = ModSpec();
  sp.mem = {0x01, 0x01, 0x01, 0x01};
  Bytes m2 = build(sp);
  sec(m2, 11, Bytes{0x01, 0x00, 0x41, 0x00, 0x0B, 0x02, 'h', 'i'});
  CHECK(pre(m2) == "ok", "an active data segment passes");
  m2.resize(m2.size() - 1);
  CHECK(pre(m2) != "ok", "a truncated module: refused");
  // a "name" section whose function-name count runs past its subsection (wasm3 would re-read it ~10^10 times)
  Bytes ns;
  name(ns, "name");
  for (int i = 0; i < 2000; i++) ns.insert(ns.end(), {0x01, 0x03, 0xA0, 0x9C, 0x01});
  Bytes m3 = build(ModSpec());
  sec(m3, 0, ns);
  CHECK(pre(m3).find("name section") != std::string::npos, "a name section read past its subsection: refused");
  Bytes ns2;
  name(ns2, "name");
  ns2.insert(ns2.end(), {0x01, 0x04, 0x01, 0x00, 0x01, 'f'});   // function 0 is "f"
  Bytes m4 = build(ModSpec());
  sec(m4, 0, ns2);
  CHECK(pre(m4) == "ok", "a well-formed name section passes");
  // load work that grows faster than the file is capped: many locals per body, many exports
  {
    Bytes mm = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00}, b;
    sec(mm, 1, Bytes{0x01, 0x60, 0x00, 0x00});
    const uint32_t nf = 10000;
    b.clear();
    leb(b, nf);
    for (uint32_t i = 0; i < nf; i++) b.push_back(0x00);
    sec(mm, 3, b);
    b.clear();
    leb(b, nf);
    for (uint32_t i = 0; i < nf; i++) b.insert(b.end(), {0x05, 0x01, 0xFF, 0x1F, 0x7F, 0x0B});   // 4095 i32 locals
    sec(mm, 10, b);
    CHECK(pre(mm).find("too many locals") != std::string::npos, "10000 bodies of 4095 locals: refused");
    Bytes me = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00};
    sec(me, 1, Bytes{0x01, 0x60, 0x00, 0x00});
    sec(me, 3, Bytes{0x01, 0x00});
    b.clear();
    leb(b, 2000);
    for (int i = 0; i < 2000; i++) {
      char nm[8];
      snprintf(nm, sizeof nm, "e%d", i);
      name(b, nm);
      b.insert(b.end(), {0x00, 0x00});
    }
    sec(me, 7, b);
    sec(me, 10, Bytes{0x01, 0x02, 0x00, 0x0B});
    CHECK(pre(me) == "too many entries", "2000 exports: refused");
    // the largest module the caps allow: 64 bodies of 1024 locals and 1024 exports load quickly
    Bytes mx = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00};
    sec(mx, 1, Bytes{0x01, 0x60, 0x00, 0x00});
    b.clear();
    leb(b, 64);
    for (int i = 0; i < 64; i++) b.push_back(0x00);
    sec(mx, 3, b);
    b.clear();
    leb(b, 1024);
    for (int i = 0; i < 1024; i++) {
      char nm[8];
      snprintf(nm, sizeof nm, "e%d", i);
      name(b, nm);
      b.push_back(0x00);
      leb(b, (uint32_t)(i % 64));
    }
    sec(mx, 7, b);
    b.clear();
    leb(b, 64);
    for (int i = 0; i < 64; i++) b.insert(b.end(), {0x05, 0x01, 0x80, 0x08, 0x7F, 0x0B});   // 1024 locals
    sec(mx, 10, b);
    CHECK(pre(mx) == "ok", "the caps' largest case passes the pre-validator");
    int64_t q0 = qpc_now();
    Mod xm;
    mod_init(xm, "maxload", 0, nullptr);
    WasmMod* xw = wm_load(&xm, mx.data(), (uint32_t)mx.size(), nullptr, nullptr);
    double ms = qpc_to_ms(qpc_now() - q0);
    printf("  caps' largest case: wasm3 load %.1f ms (%s)\n", ms, xm.off.load() ? xw->last_error : "loaded");
    CHECK(!xm.off.load() && ms < 500, "it loads in under 0.5 s");
    wm_close(xw);
  }
  {   // globals (wasm3 reallocates the array per global), data and element segments (evaluated one by one), imports
    auto big = [](uint32_t nglob, uint32_t nfn, uint32_t nelem, uint32_t ndata) {
      Bytes m = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00}, b;
      sec(m, 1, Bytes{0x01, 0x60, 0x00, 0x00});
      leb(b, nfn);
      for (uint32_t i = 0; i < nfn; i++) b.push_back(0x00);
      sec(m, 3, b);
      sec(m, 4, Bytes{0x01, 0x70, 0x00, 0x01});
      sec(m, 5, Bytes{0x01, 0x01, 0x01, 0x01});
      b.clear();
      leb(b, nglob);
      for (uint32_t i = 0; i < nglob; i++) b.insert(b.end(), {0x7F, 0x00, 0x41, 0x00, 0x0B});
      sec(m, 6, b);
      b.clear();
      leb(b, nelem);
      for (uint32_t i = 0; i < nelem; i++) b.insert(b.end(), {0x00, 0x41, 0x00, 0x0B, 0x00});
      sec(m, 9, b);
      b.clear();
      leb(b, nfn);
      for (uint32_t i = 0; i < nfn; i++) b.insert(b.end(), {0x02, 0x00, 0x0B});
      sec(m, 10, b);
      b.clear();
      leb(b, ndata);
      for (uint32_t i = 0; i < ndata; i++) b.insert(b.end(), {0x00, 0x41, 0x00, 0x0B, 0x00});
      sec(m, 11, b);
      return m;
    };
    CHECK(pre(big(4097, 1, 1, 1)) == "too many entries", "4097 globals: refused");
    CHECK(pre(big(1, 10001, 1, 1)) == "too many entries", "10001 functions: refused");
    CHECK(pre(big(1, 1, 10001, 1)) == "too many entries", "10001 element segments: refused");
    CHECK(pre(big(1, 1, 1, 10001)) == "too many entries", "10001 data segments: refused");
    Bytes imp = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00}, b;
    sec(imp, 1, Bytes{0x01, 0x60, 0x00, 0x00});
    leb(b, 513);
    for (int i = 0; i < 513; i++) {
      name(b, "hod");
      name(b, "f");
      b.insert(b.end(), {0x00, 0x00});
    }
    sec(imp, 2, b);
    CHECK(pre(imp) == "too many entries", "513 imports: refused");
    Bytes mx = big(4096, 10000, 10000, 10000);
    CHECK(pre(mx) == "ok", "globals, functions and segments at their caps pass");
    int64_t q0 = qpc_now();
    Mod xm;
    mod_init(xm, "maxload2", 0, nullptr);
    WasmMod* xw = wm_load(&xm, mx.data(), (uint32_t)mx.size(), nullptr, nullptr);
    double ms = qpc_to_ms(qpc_now() - q0);
    printf("  globals/functions/segments at their caps: wasm3 load %.1f ms (%s)\n", ms,
           xm.off.load() ? xw->last_error : "loaded");
    CHECK(!xm.off.load() && ms < 1500, "it loads in under 1.5 s");
    wm_close(xw);
  }
  {   // local.set/local.tee under a deep operand stack (wasm3 scans the stack at each one)
    auto tees = [](uint32_t h, uint32_t n) {
      Bytes m = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00}, b, body = {0x01, 0x7F, 0x7F};   // 127 i32 locals
      sec(m, 1, Bytes{0x01, 0x60, 0x00, 0x00});
      sec(m, 3, Bytes{0x01, 0x00});
      for (uint32_t i = 0; i < h; i++) body.insert(body.end(), {0x20, (uint8_t)(i % 127)});
      body.insert(body.end(), {0x41, 0x01});
      for (uint32_t i = 0; i < n; i++) body.insert(body.end(), {0x22, (uint8_t)(i % 127)});
      for (uint32_t i = 0; i <= h; i++) body.push_back(0x1A);
      body.push_back(0x0B);
      b.push_back(0x01);
      leb(b, (uint32_t)body.size());
      b.insert(b.end(), body.begin(), body.end());
      sec(m, 10, b);
      return m;
    };
    CHECK(pre(tees(10, 200001)).find("too many local.set") != std::string::npos, "200001 local.tee: refused");
    Bytes mx = tees(1900, 200000);   // (wasm3's stack: 2048 slots, locals included)
    CHECK(pre(mx) == "ok", "200000 local.tee under a 1900-deep stack passes");
    int64_t q0 = qpc_now();
    Mod xm;
    mod_init(xm, "maxload3", 0, nullptr);
    WasmMod* xw = wm_load(&xm, mx.data(), (uint32_t)mx.size(), nullptr, nullptr);
    double ms = qpc_to_ms(qpc_now() - q0);
    printf("  200000 local.tee, stack 1900: wasm3 load %.1f ms (%s)\n", ms, xm.off.load() ? xw->last_error : "loaded");
    CHECK(!xm.off.load() && ms < 1000, "it loads in under 1 s");
    wm_close(xw);
    Mod dm;
    mod_init(dm, "deep", 0, nullptr);
    Bytes deep = tees(2100, 10);
    CHECK(pre(deep) == "ok", "a 2100-deep stack passes the pre-validator");
    WasmMod* dw = wm_load(&dm, deep.data(), (uint32_t)deep.size(), nullptr, nullptr);
    CHECK(dm.off.load(), "wasm3 refuses a stack over 2048 slots");
    wm_close(dw);
  }
  {   // block/loop/if under a deep stack: (params + locals) x height each (review round 3)
    auto blocks = [](uint32_t h, uint32_t n, uint8_t op) {
      Bytes m = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00}, b, body = {0x01, 0x80, 0x08, 0x7F};   // 1024 locals
      sec(m, 1, Bytes{0x01, 0x60, 0x00, 0x00});
      sec(m, 3, Bytes{0x01, 0x00});
      for (uint32_t i = 0; i < h; i++) body.insert(body.end(), {0x41, 0x01});
      for (uint32_t i = 0; i < n; i++) {
        if (op == 0x04) body.insert(body.end(), {0x41, 0x01});
        body.insert(body.end(), {op, 0x40, 0x0B});
      }
      for (uint32_t i = 0; i < h; i++) body.push_back(0x1A);
      body.push_back(0x0B);
      b.push_back(0x01);
      leb(b, (uint32_t)body.size());
      b.insert(b.end(), body.begin(), body.end());
      sec(m, 10, b);
      return m;
    };
    CHECK(pre(blocks(1, 20000, 0x02)).find("too many blocks") != std::string::npos,
          "20000 blocks at 1024 locals: refused");
    for (uint8_t op : {(uint8_t)0x02, (uint8_t)0x03, (uint8_t)0x04}) {
      Bytes mx = blocks(1000, 487, op);   // (487 x 1025 <= 500000)
      CHECK(pre(mx) == "ok", "487 blocks at 1024 locals under a 1000-deep stack pass");
      int64_t q0 = qpc_now();
      Mod xm;
      mod_init(xm, "blocks", 0, nullptr);
      WasmMod* xw = wm_load(&xm, mx.data(), (uint32_t)mx.size(), nullptr, nullptr);
      double ms = qpc_to_ms(qpc_now() - q0);
      printf("  487 x op %02x, 1024 locals, stack 1000: wasm3 load %.1f ms (%s)\n", op, ms,
             xm.off.load() ? xw->last_error : "loaded");
      CHECK(!xm.off.load() && ms < 1000, "they load in under 1 s");
      wm_close(xw);
    }
  }
  Bytes junk = {0x00, 0x61, 0x73, 0x6D, 0x02, 0x00, 0x00, 0x00};
  CHECK(pre(junk).find("WebAssembly 1") != std::string::npos, "version 2: refused");
  // every prefix of the test module is refused or passes without reading past its end (no crash), and every
  // byte flip that passes the pre-validator then loads or is refused by wasm3 without a crash
  int passed = 0, loaded = 0;
  for (size_t n = 0; n < g_wasm.size(); n++) {
    Bytes cut(g_wasm.begin(), g_wasm.begin() + n);
    if (pre(cut) != "ok") continue;
    passed++;   // (a prefix that ends at a section boundary after the code is a whole module: wasm3 decides)
    Mod pm;
    mod_init(pm, "prefix", 0, nullptr);
    wm_close(wm_load(&pm, cut.data(), (uint32_t)cut.size(), link, nullptr));
  }
  printf("  prefixes: %d of %zu pass the pre-validator (whole sections only)\n", passed, g_wasm.size());
  CHECK(passed < 8, "cut modules are refused unless whole sections remain");
  uint32_t seed = 12345;
  for (int i = 0; i < 3000; i++) {
    Bytes f = g_wasm;
    for (int k = 0; k < 1 + i % 4; k++) {
      seed = seed * 1103515245u + 12345u;
      size_t at = 8 + (seed >> 8) % (f.size() - 8);
      seed = seed * 1103515245u + 12345u;
      f[at] = (uint8_t)(seed >> 16);
    }
    if (pre(f) != "ok") continue;
    Mod fm;
    mod_init(fm, "fuzz", 0, nullptr);
    WasmMod* fw = wm_load(&fm, f.data(), (uint32_t)f.size(), link, nullptr);
    if (!fm.off.load()) loaded++;
    wm_close(fw);
  }
  printf("  fuzz: 3000 flipped modules, %d loaded after the pre-validator\n", loaded);
}

int main(int argc, char** argv) {
  thread_init();
  if (!clock_calibrate()) return 2;
  FILE* f = fopen(argc > 1 ? argv[1] : "out\\testmod.wasm", "rb");
  if (!f) return printf("no testmod.wasm\n"), 2;
  fseek(f, 0, SEEK_END);
  g_wasm.resize((size_t)ftell(f));
  fseek(f, 0, SEEK_SET);
  fread(g_wasm.data(), 1, g_wasm.size(), f);
  fclose(f);

  test_precheck();
  g_log.clear();
  T* t = mk("w");
  CHECK(!t->mod.off, "module loads, links and compiles");
  int32_t a = 2, b = 40, out = 0;
  const void* av[2] = {&a, &b};
  IM3Function fn;
  CHECK(wm_call(t->wm, "add", 2, av, kWasmHandlerUnits, 20, &fn) == WCALL_OK, "call");
  const void* rv[1] = {&out};
  m3_GetResults(fn, 1, rv);
  CHECK(out == 42, "result");
  CHECK(call1(t, "work", 1000, &out) == WCALL_OK, "1,000 iterations fit the budget");
  uint64_t used = m3_GetResourceUsage(t->wm->rt, c_m3Limit_GasUnits);
  printf("  gas units for 1,000 loop iterations: %llu\n", (unsigned long long)used);
  CHECK(call1(t, "divs", 20000, &out) == WCALL_OK, "20,000 divide + remainder iterations fit the budget (divide 900 units)");
  g_log.clear();
  CHECK(call1(t, "hello", 0, &out) == WCALL_OK && logged("w: hello from wasm"), "an import");
  CHECK(t->mod.mem.total.load() == t->wm->pages_booked && t->wm->pages_booked > 0, "initial pages counted");
  CHECK(call1(t, "grow", 4, &out) == WCALL_OK && out >= 0, "memory.grow within the cap");
  size_t before = t->wm->pages_booked;
  CHECK(t->mod.mem.total.load() == before, "grown pages counted");
  CHECK(call1(t, "grow", 300, &out) == WCALL_OK && out == -1, "memory.grow past 16 MB refused (-1)");
  rm(t);

  g_log.clear();
  t = mk("gas");
  CHECK(call1(t, "spin", 1, &out) == WCALL_FATAL && t->mod.off && logged("gas budget spent"), "gas stops a loop: fatal");
  CHECK(call1(t, "add", 1, &out) == WCALL_DECLARED, "off: declared answer");
  rm(t);

  g_log.clear();
  t = mk("time");
  int64_t q = qpc_now();
  CHECK(call1(t, "spin", 1, &out, UINT64_MAX / 4, 20) == WCALL_FATAL && logged("CPU time guard"), "time guard in the gas op: fatal at once");
  double ms = qpc_to_ms(qpc_now() - q);
  printf("  time stop after %.1f ms\n", ms);
  CHECK(ms >= 19 && ms < 80, "stopped at ~20 ms");
  rm(t);

  g_log.clear();
  t = mk("oob");
  CHECK(call1(t, "oob", 0, &out) == WCALL_FATAL && logged("out of bounds"), "a memory bounds trap is caught (no SEH)");
  rm(t);

  g_log.clear();
  t = mk("stack");
  CHECK(call1(t, "rec", 100, &out) == WCALL_OK && out == 100, "recursion within the stack");
  CHECK(call1(t, "rec", 10000000, &out, UINT64_MAX / 4, 2000) == WCALL_FATAL, "deep recursion traps");
  printf("  deep recursion: %s\n", t->wm->last_error);
  rm(t);

  g_log.clear();
  t = mk("badlog");
  CHECK(call1(t, "badlog", 0, &out) == WCALL_FATAL, "an import's bad pointer traps");
  rm(t);

  // a module whose initial memory is past what the mod has left
  g_log.clear();
  Mod m;
  mod_init(m, "full", 0, sink);
  m.mem.total = m.mem.cap - 1000;
  WasmMod* wm = wm_load(&m, g_wasm.data(), (uint32_t)g_wasm.size(), link, nullptr);
  CHECK(m.off.load() && logged("refused"), "initial pages past the mod's 16 MB: refused at start");
  wm_close(wm);

  // no room left and a module with 0 pages: wasm3 reads a limit of 0 as "no limit", so the engine never passes 0
  // (grow0: memory 0 pages, max 1, export "grow" () -> i32 = memory.grow(1))
  static const uint8_t kGrow0[] = {0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00, 0x01, 0x05, 0x01, 0x60, 0x00, 0x01,
                                   0x7f, 0x03, 0x02, 0x01, 0x00, 0x05, 0x04, 0x01, 0x01, 0x00, 0x01, 0x07, 0x08, 0x01, 0x04,
                                   0x67, 0x72, 0x6f, 0x77, 0x00, 0x00, 0x0a, 0x08, 0x01, 0x06, 0x00, 0x41, 0x01, 0x40,
                                   0x00, 0x0b};
  for (int full = 0; full < 2; full++) {
    g_log.clear();
    mod_init(m, full ? "zerofull" : "zero", 0, sink);
    if (full) m.mem.total = m.mem.cap;
    wm = wm_load(&m, kGrow0, sizeof kGrow0, nullptr, nullptr);
    CHECK(!m.off.load(), "a 0-page module loads");
    int32_t r = 7;
    IM3Function gf = nullptr;
    CHECK(wm_call(wm, "grow", 0, nullptr, kWasmHandlerUnits, 20, &gf) == WCALL_OK, "grow call");
    const void* rv[1] = {&r};
    m3_GetResults(gf, 1, rv);
    if (full) {
      CHECK(r == -1, "memory.grow(1) with no room: -1 (a limit of 0 is never passed)");
      CHECK(m.mem.total.load() == m.mem.cap && wm->pages_booked == 0, "nothing grew");
    } else {
      CHECK(r == 0 && wm->pages_booked == 65536, "memory.grow(1) with room: old size 0, one page booked");
    }
    wm_close(wm);
  }

  // garbage bytes
  g_log.clear();
  mod_init(m, "junk", 0, sink);
  uint8_t junk[64] = {0, 'a', 's', 'm', 1, 0, 0, 0, 1, 0xFF, 0xFF, 0xFF};
  wm = wm_load(&m, junk, sizeof junk, link, nullptr);
  CHECK(m.off.load(), "a malformed module is refused");
  wm_close(wm);

  // follow-up B: the deepest WASM recursion (a thin frame) traps on wasm3's stack before the native stack runs out,
  // on a thread with only the 256 KB headroom an entry needs (+ a little), and the traceback
  {
    g_log.clear();
    T* ts = mk("thin");
    struct Arg { T* t; int r; int32_t out; } a = {ts, -1, 0};
    HANDLE th = CreateThread(nullptr, 288u << 10, [](LPVOID p) -> DWORD {
      Arg* a = (Arg*)p;
      a->r = (int)call1(a->t, "rec_thin", 10000000, &a->out, UINT64_MAX / 4, 4000);
      ULONG_PTR lo = 0, hi = 0;   // (the peak: the committed part of the stack)
      GetCurrentThreadStackLimits(&lo, &hi);
      MEMORY_BASIC_INFORMATION mb;
      ULONG_PTR q = hi - 1, low = hi;
      while (q > lo && VirtualQuery((LPCVOID)q, &mb, sizeof mb) && mb.State == MEM_COMMIT && !(mb.Protect & PAGE_GUARD)) {
        low = (ULONG_PTR)mb.BaseAddress;
        q = low - 1;
      }
      printf("  peak native stack: %u KB\n", (unsigned)((hi - low) >> 10));
      return 0;
    }, &a, STACK_SIZE_PARAM_IS_A_RESERVATION, nullptr);
    WaitForSingleObject(th, INFINITE);
    DWORD code = 0;
    GetExitCodeThread(th, &code);
    CloseHandle(th);
    CHECK(a.r == WCALL_FATAL, "thin deep recursion traps on a 288 KB thread (no native overflow)");
    printf("  thin recursion on 288 KB: r=%d %s\n", a.r, ts->wm->last_error);
    rm(ts);
    g_log.clear();
    ts = mk("tb");
    CHECK(call1(ts, "tb_outer", 3, &out) == WCALL_FATAL, "a trap three calls deep");
    printf("  traceback log:\n%s", g_log.c_str());
    CHECK(logged("tb_inner") && logged("tb_mid") && logged("tb_outer"), "the traceback names the three functions");
    rm(ts);
    g_log.clear();
    ts = mk("tbh");
    CHECK(call1(ts, "tb_badlog", 1, &out) == WCALL_FATAL, "a host function's trap");
    printf("  host trap log:\n%s", g_log.c_str());
    CHECK(logged("tb_badlog"), "the traceback of a host function's trap names its caller");
    rm(ts);
    g_log.clear();
    // source maps (bh_wasmtrace.h): rows (offset, file, line) as VLQ deltas; out of order, a run of one line merged
    auto vlq = [](std::string& o, long long v) {
      unsigned long long u = v < 0 ? ((unsigned long long)(-v) << 1) | 1 : (unsigned long long)v << 1;
      do {
        int d = (int)(u & 31);
        u >>= 5;
        if (u) d |= 32;
        o += "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"[d];
      } while (u);
    };
    struct R { long long off, src, line; } rows[] = {{10, 0, 4}, {20, 1, 9}, {30, 1, 9}, {5, 0, 0}};
    std::string mp;
    long long pc = 0, ps = 0, pl = 0;
    for (auto& r : rows) {
      if (!mp.empty()) mp += ',';
      vlq(mp, r.off - pc);
      vlq(mp, r.src - ps);
      vlq(mp, r.line - pl);
      vlq(mp, 0);
      pc = r.off;
      ps = r.src;
      pl = r.line;
    }
    std::string js = std::string("{\"version\":3,\"file\":\"x.wasm\",\"sourcesContent\":[\"a \\\"q\\\" ]}\",null],") +
                     "\"sources\":[\"src/dir/main.c\",\"C:\\\\x\\\\b.c\"],\"names\":[],\"mappings\":\"" + mp + ";AAAA\"}";
    char why[64] = "";
    WasmSrcMap* sm = wm_srcmap_parse(js.data(), js.size(), why, sizeof why);
    CHECK(sm && sm->n == 3 && sm->nsrc == 2, "a source map: 3 rows (a run of one line kept once), 2 files");
    const char* file = nullptr;
    uint32_t line = 0;
    CHECK(sm && !wm_srcmap_find(sm, 4, &file, &line), "no row before the first");
    CHECK(sm && wm_srcmap_find(sm, 7, &file, &line) && !strcmp(file, "main.c") && line == 1, "offset 7: main.c:1");
    CHECK(sm && wm_srcmap_find(sm, 15, &file, &line) && !strcmp(file, "main.c") && line == 5, "offset 15: main.c:5");
    CHECK(sm && wm_srcmap_find(sm, 99, &file, &line) && !strcmp(file, "b.c") && line == 10, "offset 99: b.c:10");
    wm_srcmap_free(sm);
    const char* bad[] = {"", "[]", "{\"sources\":[\"a\"]}", "{\"sources\":[\"a\"],\"mappings\":\"A!\"}",
                         "{\"sources\":[\"a\"],\"mappings\":\"AAAA\"", "{\"mappings\":\"AAAA\"}", "{\"sources\":[\"a\"],\"mappings\":\"\"}",
                         "{\"sources\":[}", "{\"sources\":[\"a\" }", "{\"sources\":[1],\"mappings\":\"AAAA\"}"};
    int refused = 0;
    for (const char* b : bad) {
      WasmSrcMap* x = wm_srcmap_parse(b, strlen(b), why, sizeof why);
      if (!x) refused++;
      wm_srcmap_free(x);
    }
    CHECK(refused == 10, "malformed maps are refused (no crash)");
    // a trap's traceback with the map: one row at offset 0, so every frame names main.c:1
    std::string one = "{\"sources\":[\"main.c\"],\"mappings\":\"AAAA\"}";
    ts = mk("tbm");
    ts->wm->srcmap = wm_srcmap_parse(one.data(), one.size(), why, sizeof why);
    CHECK(call1(ts, "tb_outer", 3, &out) == WCALL_FATAL && logged("main.c:1") && logged("tb_inner"),
          "the traceback names file:line from the map");
    rm(ts);
    g_log.clear();
    // the deep recursion: 16 frames then the count of the rest
    ts = mk("tbr");
    CHECK(call1(ts, "rec_thin", 10000000, &out, UINT64_MAX / 4, 4000) == WCALL_FATAL && logged("more frames)"),
          "a deep traceback shows 16 frames and the rest's count");
    printf("  deep traceback tail: %s\n", g_log.substr(g_log.size() > 120 ? g_log.size() - 120 : 0).c_str());
    rm(ts);
    g_log.clear();
  }

  printf("%d ok, %d failed\n", g_ok, g_fail);
  if (g_fail) printf("--- log ---\n%s", g_log.c_str());
  return g_fail ? 1 : 0;
}
