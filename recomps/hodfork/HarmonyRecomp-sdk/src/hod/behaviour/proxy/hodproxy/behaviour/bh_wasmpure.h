// bh_wasmpure.h: the pure-function kinds and the validator's "pure" profile (WASM_LOADTIME_COMPILE.md §4, P1; §14).
// Plain parsing, no runtime: the proxy (bh_pure.h), hodwasmprep and the tests use it. tools/hodlib/wasmcheck.py
// pure_check is the Python copy (the Mod Loader's check of a mod's behaviour.pure entries).
//
// A pure function: numbers in, numbers out, the same answer on every machine and every tier. Checked here, from the
// export (and the start function, which every pool instance runs once) over the static call graph (direct calls;
// call_indirect counts every function in the table):
//   - its signature is exactly its kind's;
//   - it reaches no import (no hod.* call at all);
//   - it writes no global but the stack pointer (the first defined global, a mutable i32; the pool resets it per
//     call), and never grows memory;
//   - stores are confined to the 4 KB shadow stack by the injection pass (bh_wasminject.h pure mode), so data segments
//     and the heap are read-only; the pool zeroes the shadow stack after each call.
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "bh_wasminject.h"

namespace bh {

// The engine's pure kinds (§4.4, §14). A kind fixes the signature, the call site, the answer's range and the default.
// available false: declared in the spec but not callable yet (its call site or a game fact is missing): refused at load.
struct PureKind {
  const char* name;
  uint8_t np, params[8];   // WebAssembly value types (0x7F i32, 0x7E i64, 0x7D f32, 0x7C f64)
  uint8_t nr, results[2];
  bool bake;               // baked at load over its finite domain (never called live)
  bool available;
  double lo, hi;           // the answer is clamped to [lo, hi] (NaN: the default)
  const char* site;        // where it runs, or why it isn't available yet
  uint8_t nd;              // a baked kind's domain: its first nd (i32) parameters, each dlo..dhi (any f64 after: 1)
  int32_t dlo[3], dhi[3];
};
static const PureKind kPureKinds[] = {
    {"damage_formula", 3, {0x7C, 0x7F, 0x7F}, 1, {0x7C}, false, true, 0.0, 1e9,
     "a player's incoming damage (amount, element bits, status bits) -> the new amount, after the damage rules and "
     "before the hurt chain (bh_events.h ev_hurt): outside every game lock", 0, {}, {}},
    {"cell_height", 1, {0x7F}, 1, {0x7F}, true, true, 0, 16,
     "a collision shape's body (a collision_shapes entry's \"height\"): column x 0-15 -> its top row 0-16 (body rows "
     "top..15; 16 an empty column), baked at load and built into the kind file's shape after the mods load "
     "(collshapes::fill_pure from hodproxy.cpp install_hooks, WASM_LOADTIME_COMPILE.md section 17): never called live",
     1, {0}, {15}},
    {"stat_curve", 2, {0x7F, 0x7F}, 1, {0x7C}, true, true, -1e9, 1e9,
     "a player's STR / INT / DEF / LCK / ATK total (stat 2-6, the game's total floored 0-1023; the game has no "
     "levels) -> the new total, interpolated between whole totals, before the modifiers, in the stat getters "
     "(features.h behaviour_stat_after): any thread, baked, a table read",
     2, {0, 0}, {15, 1023}},
    {"hit_filter", 3, {0x7F, 0x7F, 0x7F}, 1, {0x7F}, true, true, 0, 1,
     "a hit the game found (attacker class, target class 0-7: 0 no object, 1 stage object, 2 player, 3 enemy, 4 "
     "player sub-weapon, 5 enemy shot, 6 player main weapon (the whip), 7 other; how 0 an attack record, 1 a contact "
     "one, 2-3 "
     "reserved) -> 1 keep, 0 no hit; baked, read after the game's own test (features.h behaviour_hit_filter, "
     "WASM_LOADTIME_COMPILE.md section 18): it only removes hits", 3, {0, 0, 0}, {7, 7, 3}},
    {"shot_path", 5, {0x7C, 0x7C, 0x7C, 0x7C, 0x7F}, 1, {0x7C}, false, true, -1e9, 1e9,
     "a declared shot's offset from where it started (t its age in seconds, p0-p2 its shot line's path_args, axis 0 "
     "x / 1 y) -> pixels, x mirrored for a shot that starts moving left; two calls a frame after the shot's own "
     "update (features.h behaviour_shot_think): the shot's own path on any failure", 0, {}, {}},
};
static const int kNumPureKinds = (int)(sizeof kPureKinds / sizeof kPureKinds[0]);
static const PureKind* pure_kind(const char* name) {
  for (int i = 0; i < kNumPureKinds; i++)
    if (!strcmp(kPureKinds[i].name, name)) return &kPureKinds[i];
  return nullptr;
}

static const uint32_t kPureMaxFrameLocals = 64;   // params + locals of each reachable function
static const uint32_t kPureMaxPages = 8;          // a pure script's initial memory (16 instances x 512 KB at most)

struct WpFunc {
  uint32_t type;
  const uint8_t* body;   // after the size (defined functions)
  const uint8_t* end;
};

// The pure profile: true when export `name` of the module (already accepted by wasm_precheck) may be kind k's
static bool wasm_pure_check(const uint8_t* bytes, uint32_t len, const char* name, const PureKind& k, char* why,
                            size_t whyn) {
  auto fail = [&](const char* fmt, const char* a = "", const char* b = "") {
    snprintf(why, whyn, fmt, a, b);
    return false;
  };
  if (len < 8) return fail("truncated");
  WasmReader s{bytes + 8, bytes + len, nullptr};
  uint32_t ntypes = 0, nimp = 0, ndef = 0, nbodies = 0, start = UINT32_MAX, sp = UINT32_MAX, imp_globals = 0;
  const uint8_t** types = (const uint8_t**)calloc(kWasmMaxTypes, sizeof(void*));   // (each type, after the 0x60)
  uint32_t* ftype = (uint32_t*)calloc(kWasmMaxFuncs, sizeof(uint32_t));
  const uint8_t** imp_name = (const uint8_t**)calloc(kWasmMaxImports, sizeof(void*));
  uint32_t* imp_len = (uint32_t*)calloc(kWasmMaxImports, sizeof(uint32_t));
  WpFunc* fn = (WpFunc*)calloc(kWasmMaxFuncs, sizeof(WpFunc));
  uint32_t* table = (uint32_t*)malloc(kWasmMaxTable * sizeof(uint32_t) + 4);
  uint8_t* seen = (uint8_t*)calloc(kWasmMaxFuncs, 1);
  uint32_t* work = (uint32_t*)malloc(kWasmMaxFuncs * sizeof(uint32_t));
  uint32_t ntable = 0, export_fn = UINT32_MAX, pages = 0, nexp_same = 0;
  int64_t sp_start = 0;
  bool ok = types && ftype && imp_name && imp_len && fn && table && seen && work;
  if (!ok) snprintf(why, whyn, "no memory");
  auto bad = [&](const char* w) {
    snprintf(why, whyn, "%s", w);
    return false;
  };
  while (ok && s.p < s.end) {
    uint8_t id;
    uint32_t size, n = 0;
    if (!wr_byte(s, &id) || !wr_uleb(s, &size) || (uint32_t)(s.end - s.p) < size) { ok = bad("bad section"); break; }
    WasmReader b{s.p, s.p + size, nullptr};
    if (id == 1) {
      wr_uleb(b, &ntypes);
      if (ntypes > kWasmMaxTypes) { ok = bad("too many types"); break; }
      for (uint32_t i = 0; ok && i < ntypes; i++) {
        uint8_t f, t;
        uint32_t np, nr;
        wr_byte(b, &f);
        types[i] = b.p;
        wr_uleb(b, &np);
        for (uint32_t j = 0; j < np; j++) wr_byte(b, &t);
        wr_uleb(b, &nr);
        for (uint32_t j = 0; j < nr; j++) wr_byte(b, &t);
      }
    } else if (id == 2) {
      wr_uleb(b, &n);
      for (uint32_t i = 0; ok && i < n; i++) {
        const uint8_t *mn, *fnm;
        uint32_t ml, fl, ti;
        uint8_t kind, t;
        wr_name(b, &mn, &ml), wr_name(b, &fnm, &fl), wr_byte(b, &kind);
        if (kind == 0) {
          wr_uleb(b, &ti);
          if (nimp >= kWasmMaxImports) { ok = bad("too many imports"); break; }
          imp_name[nimp] = fnm, imp_len[nimp] = fl, ftype[nimp++] = ti;
        } else if (kind == 3) {
          imp_globals++, wr_byte(b, &t), wr_byte(b, &t);
        } else {
          ok = bad("an import other than a function");
        }
      }
    } else if (id == 3) {
      wr_uleb(b, &ndef);
      if (nimp + ndef > kWasmMaxFuncs) { ok = bad("too many functions"); break; }
      for (uint32_t i = 0; i < ndef; i++) wr_uleb(b, &ftype[nimp + i]);
    } else if (id == 5) {
      uint32_t mx = 0;
      bool hm = false;
      wr_uleb(b, &n);
      if (n) wr_limits(b, &pages, &mx, &hm);
    } else if (id == 6) {
      uint32_t ng;
      uint8_t t, mut, op;
      wr_uleb(b, &ng);
      if (ng && wr_byte(b, &t) && wr_byte(b, &mut) && wr_byte(b, &op) && t == 0x7F && mut == 1 && op == 0x41) {
        // (the stack pointer: the first defined global, exactly as the injection pass reads it: a start above 0 and
        //  then `end`. Anything else is no stack pointer, so no global may be set: the pool resets only that one)
        uint64_t v = 0;
        const uint8_t* p = b.p;
        int shift = 0;
        uint8_t c = 0x80;
        while (p < b.end && (c & 0x80) && shift < 35) c = *p++, v |= (uint64_t)(c & 0x7F) << shift, shift += 7;
        int32_t sv = (int32_t)(uint32_t)v;
        if (shift < 32 && (c & 0x40)) sv = (int32_t)(uint32_t)(v | (~0ull << shift));
        if (!(c & 0x80) && p < b.end && *p == 0x0B && sv > 0) sp = imp_globals, sp_start = sv;
      }
    } else if (id == 7) {
      wr_uleb(b, &n);
      for (uint32_t i = 0; i < n; i++) {
        const uint8_t* nm;
        uint32_t nl, idx;
        uint8_t kind;
        wr_name(b, &nm, &nl), wr_byte(b, &kind), wr_uleb(b, &idx);
        if (nm && memchr(nm, 0, nl)) { ok = bad("an export name with a NUL byte"); break; }   // (the runtimes look
        if (kind == 0 && nl == strlen(name) && !memcmp(nm, name, nl)) export_fn = idx, nexp_same++;   //  up by C string)
      }
    } else if (id == 8) {
      wr_uleb(b, &start);
      ok = bad("a start function (a pure module runs none: wasm3 would run it at the first call, the compiled tier "
               "at load)");
    } else if (id == 9) {
      wr_uleb(b, &n);
      for (uint32_t i = 0; ok && i < n; i++) {
        uint32_t flags, cnt, f;
        uint8_t op;
        wr_uleb(b, &flags), wr_byte(b, &op);
        if (op == 0x41) wr_sleb(b, 32);
        else wr_uleb(b, &f);
        wr_byte(b, &op);
        wr_uleb(b, &cnt);
        for (uint32_t j = 0; j < cnt; j++) {
          wr_uleb(b, &f);
          if (ntable < kWasmMaxTable) table[ntable++] = f;
        }
      }
    } else if (id == 10) {
      wr_uleb(b, &nbodies);
      if (nbodies != ndef) { ok = bad("code and function sections disagree"); break; }
      for (uint32_t i = 0; i < nbodies; i++) {
        uint32_t bs;
        wr_uleb(b, &bs);
        if ((uint32_t)(b.end - b.p) < bs) { ok = bad("a body past the section"); break; }
        fn[nimp + i] = {ftype[nimp + i], b.p, b.p + bs};
        b.p += bs;
      }
    }
    if (b.why) ok = bad(b.why);
    s.p += size;
  }
  uint32_t nf = nimp + ndef;
  char ename[80];
  snprintf(ename, sizeof ename, "%.64s", name);
  if (ok && export_fn == UINT32_MAX) ok = fail("no function export %s", ename);
  if (ok && nexp_same > 1) ok = fail("export %s: two function exports of that name", ename);
  if (ok && pages > kPureMaxPages) ok = bad("its initial memory is over 8 pages (512 KB; a pure pool holds 16 copies)");
  if (ok && sp != UINT32_MAX && sp_start > (int64_t)pages * 65536)
    ok = bad("its stack pointer starts past its initial memory");
  if (ok && export_fn >= nf) ok = fail("export %s: a bad function index", ename);
  if (ok && export_fn < nimp) ok = fail("export %s re-exports an import", ename);
  // the signature
  if (ok) {
    uint32_t ti = ftype[export_fn];
    if (ti >= ntypes) {
      ok = fail("export %s: a bad type index", ename);
    } else {
      WasmReader t{types[ti], bytes + len, nullptr};
      uint32_t np, nr;
      uint8_t v;
      bool same = wr_uleb(t, &np) && np == k.np;
      for (uint32_t j = 0; same && j < np; j++) same = wr_byte(t, &v) && v == k.params[j];
      same = same && wr_uleb(t, &nr) && nr == k.nr;
      for (uint32_t j = 0; same && j < nr; j++) same = wr_byte(t, &v) && v == k.results[j];
      if (!same) ok = fail("export %s: not the signature of kind %s", ename, k.name);
    }
  }
  // the call graph from the export and the start function
  uint32_t nw = 0;
  bool table_in = false;
  auto reach = [&](uint32_t f) -> bool {
    if (f >= nf) return bad("a call to a bad function index");
    if (f < nimp) {
      char nm[48];
      snprintf(nm, sizeof nm, "%.*s", (int)(imp_len[f] < 40 ? imp_len[f] : 40), (const char*)imp_name[f]);
      return fail("it reaches the import hod.%s (a pure function calls no import)", nm);
    }
    if (!seen[f]) seen[f] = 1, work[nw++] = f;
    return true;
  };
  if (ok) ok = reach(export_fn);
  if (ok && start != UINT32_MAX) ok = reach(start);
  while (ok && nw) {
    WpFunc& f = fn[work[--nw]];
    WasmReader r{f.body, f.end, nullptr};
    uint32_t groups, c;
    uint8_t t;
    wr_uleb(r, &groups);
    uint32_t nloc = 0;
    for (uint32_t i = 0; i < groups; i++) wr_uleb(r, &c), wr_byte(r, &t), nloc += c;
    {   // (small frames: 64 of them fit wasm3's pool stack and the compiled tier's native stack alike, so the depth
        //  and gas caps decide every stop on both tiers, never a stack overflow on one of them)
      WasmReader tr{f.type < ntypes ? types[f.type] : bytes + len, bytes + len, nullptr};
      uint32_t np = 0;
      wr_uleb(tr, &np);
      if (nloc + np > kPureMaxFrameLocals) {
        ok = bad("a function of more than 64 parameters and locals (a pure function's frames stay small)");
        break;
      }
    }
    while (ok && r.p < r.end) {
      uint8_t op;
      if (!wr_byte(r, &op)) { ok = bad("a malformed body"); break; }
      const uint8_t* imm = r.p;
      if (!wi_skip_imm(r, op)) { ok = bad("a malformed body"); break; }
      WasmReader i{imm, r.p, nullptr};
      uint32_t x = 0;
      if (op == 0x10) {
        wr_uleb(i, &x);
        ok = reach(x);
      } else if (op == 0x11 && !table_in) {
        table_in = true;
        for (uint32_t j = 0; ok && j < ntable; j++) ok = reach(table[j]);
      } else if (op == 0x24) {
        wr_uleb(i, &x);
        if (x != sp) ok = bad("it writes a global other than the stack pointer (a pure function keeps no state)");
      } else if (op == 0x40) {
        ok = bad("it grows memory (memory.grow)");
      }
    }
  }
  free(types), free(ftype), free(imp_name), free(imp_len), free(fn), free(table), free(seen), free(work);
  return ok;
}

}  // namespace bh
