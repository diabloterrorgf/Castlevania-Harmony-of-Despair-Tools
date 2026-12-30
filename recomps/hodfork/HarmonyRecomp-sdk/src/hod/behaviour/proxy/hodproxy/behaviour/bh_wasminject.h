// bh_wasminject.h: the injection pass (WASM_LOADTIME_COMPILE.md §3.2; C2's AOT gas copy, G1's pure mode, §14).
//
// Input: a module wasm_precheck (bh_wasmcheck.h) accepted, so strict WebAssembly 1.0 with every body well formed
// (indices are checked here where the pass reads them; wasm3 / WAMR validate the output in full).
// Two modes, the same metering:
//   - normal (wasm_inject_gas: the AOT copy of a normal module, C2; its bytes, and so the cache keys, are unchanged
//     by G1): one more defined global, mutable i64 = 0, exported as "__hod_gas" (the engine sets it to the entry's
//     budget in gas units before each call and reads what is left after; host functions subtract their work from
//     it); a charge at each function's entry and at the head of each loop: `gas -= cost; if (gas < 0) unreachable`,
//     where cost = kInjectUnitsPerOp x the instructions of that region (the entry's: the body outside its loops; a
//     loop's: its body outside nested loops). Both arms of an `if` count, so a region's charge is an upper bound for
//     one pass, and every executed instruction is charged at least once.
//   - pure (wasm_inject_pure: the pure-function pool's copy, run by BOTH tiers, §4.3 / §14), the same charges plus:
//       * a mutable i32 global exported as "__hod_depth": +1 at each function entry (past kPureDepthCap:
//         unreachable), -1 at each exit. The body is wrapped in one `block <its result>` so a branch to the
//         function's own label lands before the -1; each `return` gets the -1 first;
//       * stores confined to the shadow stack: the module's __stack_pointer (its first defined global, a mutable i32
//         with an i32.const start) gives the window [start - kPureStackBytes, start); every store checks
//         `addr + offset` against it (`unreachable` outside), through five scratch locals added to each body. No
//         stack pointer: an empty window, and every store traps. A data segment inside the window is refused;
//       * "__hod_sp" exports the stack pointer global (when there is one), so the engine resets it per call.
//     The gas and the depth cap are the same bytes on wasm3 and on WAMR, so a pure call stops at the same point on
//     either tier (the determinism §4.3 asks for). wasm3 runs the pure copy with its own gas not armed.
// Every path that runs again (a loop iteration, a call, a recursion) passes a charge of at least one op, so the gas
// ends any entry. Branch depths are relative and every inserted `if ... end` / `block ... end` is closed in place
// around whole instructions, so no original branch changes its target.
// Gas is in the engine's units (bh_wasm.h kWasmUnitsPerInstr per op, the per-frame budget's op count).
// The key (FNV-1a 64 of the output) names the .aot made from exactly these bytes (wamr/hodwasmprep.cpp).
// tools/hodlib/wasminject.py is the reference copy: byte-identical output (test_wasminject.py).
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include "bh_wasmcheck.h"

namespace bh {

static const uint64_t kInjectUnitsPerOp = 50;   // (= bh_wasm.h kWasmUnitsPerInstr)
static const char kInjectGasExport[] = "__hod_gas";
static const char kInjectDepthExport[] = "__hod_depth";
static const char kInjectSpExport[] = "__hod_sp";
static const uint32_t kPureDepthCap = 64;        // calls deep, both tiers (the floor §3.2 gives every module)
static const uint32_t kPureStackBytes = 4096;    // the writable shadow stack below __stack_pointer's start

struct WiBuf {
  uint8_t* p = nullptr;
  size_t n = 0, cap = 0;
  bool bad = false;
};
static bool wi_put(WiBuf& b, const void* s, size_t n) {
  if (b.bad) return false;
  if (b.n + n > b.cap) {
    size_t c = b.cap ? b.cap * 2 : 4096;
    while (c < b.n + n) c *= 2;
    uint8_t* q = (uint8_t*)realloc(b.p, c);
    if (!q) return !(b.bad = true);
    b.p = q, b.cap = c;
  }
  if (n) memcpy(b.p + b.n, s, n);
  b.n += n;
  return true;
}
static bool wi_byte(WiBuf& b, uint8_t v) { return wi_put(b, &v, 1); }
static bool wi_uleb(WiBuf& b, uint64_t v) {
  do {
    uint8_t c = v & 0x7F;
    v >>= 7;
    if (v) c |= 0x80;
    if (!wi_byte(b, c)) return false;
  } while (v);
  return true;
}
static bool wi_sleb(WiBuf& b, int64_t v) {
  for (;;) {
    uint8_t c = v & 0x7F;
    v >>= 7;   // (arithmetic)
    bool done = (v == 0 && !(c & 0x40)) || (v == -1 && (c & 0x40));
    if (!done) c |= 0x80;
    if (!wi_byte(b, c)) return false;
    if (done) return true;
  }
}

static uint64_t wi_fnv64(const uint8_t* p, size_t n) {
  uint64_t h = 0xcbf29ce484222325ull;
  for (size_t i = 0; i < n; i++) h = (h ^ p[i]) * 0x100000001b3ull;
  return h;
}

// `gas -= cost; if (gas < 0) unreachable`
static bool wi_charge(WiBuf& o, uint32_t g, uint64_t ops) {
  int64_t cost = (int64_t)((ops ? ops : 1) * kInjectUnitsPerOp);
  wi_byte(o, 0x23), wi_uleb(o, g);                 // global.get g
  wi_byte(o, 0x42), wi_sleb(o, cost);              // i64.const cost
  wi_byte(o, 0x7D);                                // i64.sub
  wi_byte(o, 0x24), wi_uleb(o, g);                 // global.set g
  wi_byte(o, 0x23), wi_uleb(o, g);                 // global.get g
  wi_byte(o, 0x42), wi_byte(o, 0x00);              // i64.const 0
  wi_byte(o, 0x53);                                // i64.lt_s
  wi_byte(o, 0x04), wi_byte(o, 0x40);              // if
  wi_byte(o, 0x00);                                // unreachable
  return wi_byte(o, 0x0B);                         // end
}

// `depth += 1; if (depth > cap) unreachable` (pure)
static bool wi_depth_in(WiBuf& o, uint32_t d) {
  wi_byte(o, 0x23), wi_uleb(o, d);                 // global.get d
  wi_byte(o, 0x41), wi_byte(o, 0x01);              // i32.const 1
  wi_byte(o, 0x6A);                                // i32.add
  wi_byte(o, 0x24), wi_uleb(o, d);                 // global.set d
  wi_byte(o, 0x23), wi_uleb(o, d);                 // global.get d
  wi_byte(o, 0x41), wi_sleb(o, kPureDepthCap);     // i32.const cap
  wi_byte(o, 0x4B);                                // i32.gt_u
  wi_byte(o, 0x04), wi_byte(o, 0x40);              // if
  wi_byte(o, 0x00);                                // unreachable
  return wi_byte(o, 0x0B);                         // end
}
// `depth -= 1` (pure)
static bool wi_depth_out(WiBuf& o, uint32_t d) {
  wi_byte(o, 0x23), wi_uleb(o, d);                 // global.get d
  wi_byte(o, 0x41), wi_byte(o, 0x01);              // i32.const 1
  wi_byte(o, 0x6B);                                // i32.sub
  return wi_byte(o, 0x24) && wi_uleb(o, d);        // global.set d
}

// Steps over one instruction's immediates (the stream is already validated: wasm_precheck)
static bool wi_skip_imm(WasmReader& r, uint8_t op) {
  uint32_t u;
  uint8_t t;
  switch (op) {
    case 0x02: case 0x03: case 0x04: return wr_byte(r, &t);
    case 0x0C: case 0x0D: case 0x10: case 0x20: case 0x21: case 0x22: case 0x23: case 0x24: return wr_uleb(r, &u);
    case 0x0E: {
      uint32_t n;
      if (!wr_uleb(r, &n)) return false;
      for (uint32_t i = 0; i <= n; i++)
        if (!wr_uleb(r, &u)) return false;
      return true;
    }
    case 0x11: return wr_uleb(r, &u) && wr_byte(r, &t);
    case 0x3F: case 0x40: return wr_byte(r, &t);
    case 0x41: return wr_sleb(r, 32);
    case 0x42: return wr_sleb(r, 64);
    case 0x43: return wr_skip(r, 4);
    case 0x44: return wr_skip(r, 8);
    default:
      if (op >= 0x28 && op <= 0x3E) return wr_uleb(r, &u) && wr_uleb(r, &u);
      return true;
  }
}

// A store's width in bytes and the value type it takes (0 when op is not a store)
static int wi_store(uint8_t op, uint8_t* vt) {
  switch (op) {
    case 0x36: *vt = 0x7F; return 4;   // i32.store
    case 0x37: *vt = 0x7E; return 8;   // i64.store
    case 0x38: *vt = 0x7D; return 4;   // f32.store
    case 0x39: *vt = 0x7C; return 8;   // f64.store
    case 0x3A: *vt = 0x7F; return 1;   // i32.store8
    case 0x3B: *vt = 0x7F; return 2;   // i32.store16
    case 0x3C: *vt = 0x7E; return 1;   // i64.store8
    case 0x3D: *vt = 0x7E; return 2;   // i64.store16
    case 0x3E: *vt = 0x7E; return 4;   // i64.store32
    default: return 0;
  }
}

struct WiPure {        // pure mode, per body
  uint32_t d;          // the depth global
  int64_t lo, hi;      // the writable window [lo, hi); lo == hi: none
  uint8_t bt;          // the function's result as a block type (0x40: none)
  uint32_t nparams;
};

// One body (after its size): locals copied, charges inserted. Two passes: the region costs, then the copy.
static bool wi_body(WasmReader r, const uint8_t* end, uint32_t g, WiBuf& o, const WiPure* pu = nullptr) {
  const uint8_t* loc0 = r.p;
  uint32_t groups, n, nlocals = 0;
  uint8_t t;
  if (!wr_uleb(r, &groups)) return false;
  const uint8_t* groups0 = r.p;
  for (uint32_t i = 0; i < groups; i++) {
    if (!wr_uleb(r, &n) || !wr_byte(r, &t)) return false;
    nlocals += n;
  }
  const uint8_t* code0 = r.p;
  // pass 1: ops per region, in the order the regions open (0 = the entry)
  size_t bytes = (size_t)(end - code0);
  const int kMaxRegions = bytes / 2 + 2 < 65536 ? (int)(bytes / 2 + 2) : 65536;   // (a loop is 2 bytes or more)
  uint32_t* cost = (uint32_t*)calloc((size_t)kMaxRegions, sizeof(uint32_t));
  uint16_t* stack = (uint16_t*)malloc((kWasmMaxDepth + 2) * sizeof(uint16_t) * 2);   // (region, is a loop)
  if (!cost || !stack) return free(cost), free(stack), false;
  int nreg = 1, sp = 0;
  bool ok = true;
  stack[0] = 0, stack[1] = 0;
  while (ok && r.p < end) {
    uint8_t op;
    if (!wr_byte(r, &op) || !wi_skip_imm(r, op)) { ok = false; break; }
    uint16_t cur = stack[sp * 2];
    cost[cur]++;
    if (op == 0x02 || op == 0x03 || op == 0x04) {
      if (sp + 1 > (int)kWasmMaxDepth) { ok = false; break; }
      sp++;
      if (op == 0x03) {
        if (nreg >= kMaxRegions) { ok = false; break; }
        stack[sp * 2] = (uint16_t)nreg++, stack[sp * 2 + 1] = 1;
      } else {
        stack[sp * 2] = cur, stack[sp * 2 + 1] = 0;
      }
    } else if (op == 0x0B) {
      if (sp == 0) break;   // (the function's end)
      sp--;
    }
  }
  // pass 2: copy with the charges
  if (ok && !pu) {
    wi_put(o, loc0, (size_t)(code0 - loc0));
    wi_charge(o, g, cost[0]);
    WasmReader c{code0, end, nullptr};
    int reg = 1;
    while (c.p < end) {
      const uint8_t* at = c.p;
      uint8_t op;
      if (!wr_byte(c, &op) || !wi_skip_imm(c, op)) { ok = false; break; }
      wi_put(o, at, (size_t)(c.p - at));
      if (op == 0x03) wi_charge(o, g, cost[reg++]);
    }
  } else if (ok) {   // (pure: five scratch locals after the body's own, the depth count, checked stores)
    uint64_t base = (uint64_t)pu->nparams + nlocals;   // (a, then the value of each type)
    if (base + 5 > 0xFFFFFFFFull) ok = false;
    static const uint8_t kScratch[5] = {0x7F, 0x7F, 0x7E, 0x7D, 0x7C};
    wi_uleb(o, (uint64_t)groups + 5);
    wi_put(o, groups0, (size_t)(code0 - groups0));
    for (int i = 0; i < 5; i++) wi_byte(o, 0x01), wi_byte(o, kScratch[i]);
    wi_charge(o, g, cost[0]);
    wi_depth_in(o, pu->d);
    wi_byte(o, 0x02), wi_byte(o, pu->bt);   // block <result>: the body's own label lands before the exit
    WasmReader c{code0, end, nullptr};
    int reg = 1, depth = 0;
    bool closed = false;
    while (ok && c.p < end) {
      const uint8_t* at = c.p;
      uint8_t op, vt = 0;
      if (!wr_byte(c, &op)) { ok = false; break; }
      int width = wi_store(op, &vt);
      if (width) {
        uint32_t align, off;
        if (!wr_uleb(c, &align) || !wr_uleb(c, &off)) { ok = false; break; }
        uint32_t lv = (uint32_t)base + (vt == 0x7F ? 1 : vt == 0x7E ? 2 : vt == 0x7D ? 3 : 4);
        int64_t limit = pu->hi - width - pu->lo;   // (ea - lo, unsigned, may be at most this)
        if (limit < 0) {   // (no window: every store traps)
          wi_byte(o, 0x1A), wi_byte(o, 0x1A), wi_byte(o, 0x00);   // drop, drop, unreachable
          continue;
        }
        wi_byte(o, 0x21), wi_uleb(o, lv);                     // local.set v
        wi_byte(o, 0x22), wi_uleb(o, base);                   // local.tee a
        wi_byte(o, 0xAD);                                     // i64.extend_i32_u
        wi_byte(o, 0x42), wi_sleb(o, (int64_t)off - pu->lo);  // i64.const offset - lo
        wi_byte(o, 0x7C);                                     // i64.add
        wi_byte(o, 0x42), wi_sleb(o, limit);                  // i64.const limit
        wi_byte(o, 0x56);                                     // i64.gt_u
        wi_byte(o, 0x04), wi_byte(o, 0x40), wi_byte(o, 0x00), wi_byte(o, 0x0B);   // if unreachable end
        wi_byte(o, 0x20), wi_uleb(o, base);                   // local.get a
        wi_byte(o, 0x20), wi_uleb(o, lv);                     // local.get v
        wi_put(o, at, (size_t)(c.p - at));                    // the store itself
        continue;
      }
      if (!wi_skip_imm(c, op)) { ok = false; break; }
      if (op == 0x0B && depth == 0) {   // (the function's end: close the block, count the exit)
        wi_byte(o, 0x0B), wi_depth_out(o, pu->d), wi_byte(o, 0x0B);
        closed = true;
        break;
      }
      if (op == 0x0F) wi_depth_out(o, pu->d);   // (return)
      wi_put(o, at, (size_t)(c.p - at));
      if (op == 0x02 || op == 0x03 || op == 0x04) depth++;
      else if (op == 0x0B) depth--;
      if (op == 0x03) wi_charge(o, g, cost[reg++]);
    }
    if (!closed || c.p != end) ok = false;
  }
  free(cost), free(stack);
  return ok && !o.bad;
}

// Writes a section (id, then its size and payload)
static bool wi_section(WiBuf& o, uint8_t id, const WiBuf& payload) {
  return wi_byte(o, id) && wi_uleb(o, payload.n) && wi_put(o, payload.p, payload.n);
}

static bool wi_reserved(const uint8_t* nm, uint32_t nl) {
  const char* names[3] = {kInjectGasExport, kInjectDepthExport, kInjectSpExport};
  for (const char* s : names)
    if (nl == strlen(s) && !memcmp(nm, s, nl)) return true;
  return false;
}

// What pure mode reads about the module, besides the bodies
struct WiInfo {
  uint32_t imp_globals = 0, def_globals = 0, nimp_funcs = 0, ntypes = 0, nfuncs = 0;
  bool have_global = false, have_export = false;
  uint8_t* type_bt = nullptr;     // per type: its result as a block type
  uint32_t* type_np = nullptr;    // per type: its parameter count
  uint32_t* func_type = nullptr;  // per defined function: its type
  bool sp = false;                // a stack pointer global (the first defined: mutable i32, i32.const start)
  int64_t sp_start = 0;
  ~WiInfo() { free(type_bt), free(type_np), free(func_type); }
};

static bool wi_scan(const uint8_t* bytes, uint32_t len, bool pure, WiInfo& in, const char** why) {
  WasmReader s{bytes + 8, bytes + len, nullptr};
  while (s.p < s.end) {
    uint8_t id;
    uint32_t size;
    if (!wr_byte(s, &id) || !wr_uleb(s, &size) || (uint32_t)(s.end - s.p) < size) return *why = "bad section", false;
    WasmReader b{s.p, s.p + size, nullptr};
    uint32_t n = 0;
    if (id == 1 && pure) {
      if (!wr_uleb(b, &n) || n > kWasmMaxTypes) return *why = "bad types", false;
      in.ntypes = n;
      in.type_bt = (uint8_t*)calloc(n ? n : 1, 1), in.type_np = (uint32_t*)calloc(n ? n : 1, 4);
      if (!in.type_bt || !in.type_np) return *why = "no memory", false;
      for (uint32_t i = 0; i < n; i++) {
        uint8_t form, t;
        uint32_t np, nr;
        if (!wr_byte(b, &form) || !wr_uleb(b, &np)) return *why = "bad types", false;
        for (uint32_t k = 0; k < np; k++)
          if (!wr_byte(b, &t)) return *why = "bad types", false;
        if (!wr_uleb(b, &nr) || nr > 1) return *why = "bad types", false;
        in.type_np[i] = np, in.type_bt[i] = 0x40;
        if (nr && !wr_byte(b, &in.type_bt[i])) return *why = "bad types", false;
      }
    } else if (id == 2) {
      wr_uleb(b, &n);
      for (uint32_t i = 0; i < n; i++) {
        const uint8_t* nm;
        uint32_t nl;
        uint8_t kind, t;
        uint32_t u;
        wr_name(b, &nm, &nl), wr_name(b, &nm, &nl), wr_byte(b, &kind);
        if (kind == 0) wr_uleb(b, &u), in.nimp_funcs++;
        else if (kind == 3) in.imp_globals++, wr_byte(b, &t), wr_byte(b, &t);
        else return *why = "an import other than a function or global", false;   // (precheck: hod functions)
      }
    } else if (id == 3 && pure) {
      if (!wr_uleb(b, &n) || n > kWasmMaxFuncs) return *why = "bad functions", false;
      in.nfuncs = n;
      if (!(in.func_type = (uint32_t*)calloc(n ? n : 1, 4))) return *why = "no memory", false;
      for (uint32_t i = 0; i < n; i++)
        if (!wr_uleb(b, &in.func_type[i]) || in.func_type[i] >= in.ntypes) return *why = "a function's type index", false;
    } else if (id == 6) {
      in.have_global = true;
      wr_uleb(b, &in.def_globals);
      uint8_t t, mut, op;
      if (pure && in.def_globals && wr_byte(b, &t) && wr_byte(b, &mut) && wr_byte(b, &op) && t == 0x7F && mut == 1 &&
          op == 0x41) {
        uint64_t v = 0;
        const uint8_t* p = b.p;
        int shift = 0;
        uint8_t c = 0x80;
        while (p < b.end && (c & 0x80) && shift < 35) c = *p++, v |= (uint64_t)(c & 0x7F) << shift, shift += 7;
        int32_t sv = (int32_t)(uint32_t)v;   // (sleb32: sign from the last byte's bit 6)
        if (shift < 32 && (c & 0x40)) sv = (int32_t)(uint32_t)(v | (~0ull << shift));
        if (!(c & 0x80) && p < b.end && *p == 0x0B && sv > 0) in.sp = true, in.sp_start = sv;
      }
    } else if (id == 7) {
      in.have_export = true;
      wr_uleb(b, &n);
      for (uint32_t i = 0; i < n; i++) {
        const uint8_t* nm;
        uint32_t nl, u;
        uint8_t kind;
        if (!wr_name(b, &nm, &nl) || !wr_byte(b, &kind) || !wr_uleb(b, &u)) return *why = "bad export", false;
        if (pure ? wi_reserved(nm, nl) : (nl == sizeof kInjectGasExport - 1 && !memcmp(nm, kInjectGasExport, nl)))
          return *why = pure ? "the module exports a reserved name (__hod_gas, __hod_depth, __hod_sp)"
                             : "the module exports __hod_gas (reserved)", false;
      }
    } else if (id == 11 && pure && in.sp) {   // (no data inside the shadow stack: it is the only writable memory)
      int64_t lo = in.sp_start > (int64_t)kPureStackBytes ? in.sp_start - kPureStackBytes : 0;
      if (!wr_uleb(b, &n)) return *why = "bad data", false;
      for (uint32_t i = 0; i < n; i++) {
        uint32_t flags, dl;
        uint8_t op;
        if (!wr_uleb(b, &flags) || !wr_byte(b, &op)) return *why = "bad data", false;
        int64_t at = -1;
        if (op == 0x41) {
          uint64_t v = 0;
          int shift = 0;
          uint8_t c = 0x80;
          while (b.p < b.end && (c & 0x80) && shift < 35) c = *b.p++, v |= (uint64_t)(c & 0x7F) << shift, shift += 7;
          int32_t sv = (int32_t)(uint32_t)v;
          if (shift < 32 && (c & 0x40)) sv = (int32_t)(uint32_t)(v | (~0ull << shift));
          at = (int64_t)(uint32_t)sv;
        } else if (op == 0x23) {
          uint32_t gi;
          if (!wr_uleb(b, &gi)) return *why = "bad data", false;
        } else {
          return *why = "bad data", false;
        }
        uint8_t e;
        if (!wr_byte(b, &e) || e != 0x0B || !wr_uleb(b, &dl) || !wr_skip(b, dl)) return *why = "bad data", false;
        if (at < 0) return *why = "a data segment at a global's address (pure: fixed addresses only)", false;
        if (dl && at < in.sp_start && at + dl > lo)
          return *why = "a data segment inside the shadow stack (pure: 4 KB below __stack_pointer's start)", false;
      }
    }
    if (b.why) return *why = b.why, false;
    s.p += size;
  }
  return true;
}

// The injected module (malloc'd, *out_len) or null with *why. pure: the pure-function pool's copy (see the top).
static uint8_t* wasm_inject(const uint8_t* bytes, uint32_t len, bool pure, uint32_t* out_len, const char** why) {
  *why = nullptr;
  if (len < 8) return *why = "truncated", nullptr;
  WiInfo in;
  if (!wi_scan(bytes, len, pure, in, why)) return nullptr;
  WasmReader r{bytes + 8, bytes + len, nullptr};
  uint32_t g = in.imp_globals + in.def_globals, d = g + 1;
  uint32_t spg = in.imp_globals;   // (the first defined global)
  int64_t lo = 0, hi = 0;
  if (pure && in.sp) hi = in.sp_start, lo = hi > (int64_t)kPureStackBytes ? hi - kPureStackBytes : 0;
  WiBuf o;
  wi_put(o, bytes, 8);
  auto emit_global = [&](const uint8_t* body, uint32_t size) {   // (body: the old section's payload, or null)
    WiBuf p;
    uint32_t n = 0;
    WasmReader b{body, body + size, nullptr};
    if (body) wr_uleb(b, &n);
    wi_uleb(p, (uint64_t)n + (pure ? 2 : 1));
    if (body) wi_put(p, b.p, (size_t)(b.end - b.p));
    const uint8_t add[] = {0x7E, 0x01, 0x42, 0x00, 0x0B};   // i64, mutable, i64.const 0, end
    wi_put(p, add, sizeof add);
    if (pure) {
      const uint8_t dep[] = {0x7F, 0x01, 0x41, 0x00, 0x0B};   // i32, mutable, i32.const 0, end
      wi_put(p, dep, sizeof dep);
    }
    bool ok = !p.bad && wi_section(o, 6, p);
    free(p.p);
    return ok;
  };
  auto emit_export = [&](const uint8_t* body, uint32_t size) {
    WiBuf p;
    uint32_t n = 0;
    WasmReader b{body, body + size, nullptr};
    if (body) wr_uleb(b, &n);
    wi_uleb(p, (uint64_t)n + (pure ? (in.sp ? 3 : 2) : 1));
    if (body) wi_put(p, b.p, (size_t)(b.end - b.p));
    wi_uleb(p, sizeof kInjectGasExport - 1), wi_put(p, kInjectGasExport, sizeof kInjectGasExport - 1);
    wi_byte(p, 0x03), wi_uleb(p, g);
    if (pure) {
      wi_uleb(p, sizeof kInjectDepthExport - 1), wi_put(p, kInjectDepthExport, sizeof kInjectDepthExport - 1);
      wi_byte(p, 0x03), wi_uleb(p, d);
      if (in.sp) {
        wi_uleb(p, sizeof kInjectSpExport - 1), wi_put(p, kInjectSpExport, sizeof kInjectSpExport - 1);
        wi_byte(p, 0x03), wi_uleb(p, spg);
      }
    }
    bool ok = !p.bad && wi_section(o, 7, p);
    free(p.p);
    return ok;
  };
  bool did_global = false, did_export = false, ok = true;
  while (ok && r.p < r.end) {
    uint8_t id;
    uint32_t size;
    wr_byte(r, &id), wr_uleb(r, &size);
    const uint8_t* body = r.p;
    if (id != 0) {   // (the new sections go before the first section that must follow them)
      if (!did_global && !in.have_global && id > 6) ok = ok && emit_global(nullptr, 0), did_global = true;
      if (!did_export && !in.have_export && id > 7) ok = ok && emit_export(nullptr, 0), did_export = true;
    }
    if (id == 6) ok = ok && emit_global(body, size), did_global = true;
    else if (id == 7) ok = ok && emit_export(body, size), did_export = true;
    else if (id == 10) {
      WasmReader b{body, body + size, nullptr};
      uint32_t n;
      WiBuf p;
      wr_uleb(b, &n);
      wi_uleb(p, n);
      if (pure && n != in.nfuncs) ok = false;
      for (uint32_t i = 0; ok && i < n; i++) {
        uint32_t bs;
        if (!wr_uleb(b, &bs) || (uint32_t)(b.end - b.p) < bs) { ok = false; break; }
        WiBuf f;
        WiPure pu{};
        if (pure) {
          uint32_t ti = in.func_type[i];
          pu = {d, lo, hi, in.type_bt[ti], in.type_np[ti]};
        }
        ok = wi_body(WasmReader{b.p, b.p + bs, nullptr}, b.p + bs, g, f, pure ? &pu : nullptr);
        if (ok) ok = wi_uleb(p, f.n) && wi_put(p, f.p, f.n);
        free(f.p);
        b.p += bs;
      }
      ok = ok && !p.bad && wi_section(o, 10, p);
      free(p.p);
    } else {
      ok = ok && wi_byte(o, id) && wi_uleb(o, size) && wi_put(o, body, size);
    }
    r.p = body + size;
  }
  if (ok && !did_global) ok = emit_global(nullptr, 0);
  if (ok && !did_export) ok = emit_export(nullptr, 0);
  if (!ok || o.bad) {
    free(o.p);
    *why = "the gas pass failed (out of memory or a malformed body)";
    return nullptr;
  }
  *out_len = (uint32_t)o.n;
  return o.p;
}

// The AOT copy of a normal module (C2; unchanged bytes, so unchanged keys)
static uint8_t* wasm_inject_gas(const uint8_t* bytes, uint32_t len, uint32_t* out_len, const char** why) {
  return wasm_inject(bytes, len, false, out_len, why);
}
// The pure-function pool's copy (both tiers)
static uint8_t* wasm_inject_pure(const uint8_t* bytes, uint32_t len, uint32_t* out_len, const char** why) {
  return wasm_inject(bytes, len, true, out_len, why);
}

}  // namespace bh
