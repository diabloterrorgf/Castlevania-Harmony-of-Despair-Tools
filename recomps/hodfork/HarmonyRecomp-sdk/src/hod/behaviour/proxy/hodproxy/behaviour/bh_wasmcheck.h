// bh_wasmcheck.h: the pre-validator in front of wasm3 (spec §8.4, v0.4 C, v0.6 E; engine step 2). wasm3 validates
// types itself at compile; this pass only narrows what reaches it, reading the module's bytes once with bounds checks:
//   - WebAssembly 1.0 (MVP) only: every section, form and opcode outside it is refused (bulk memory and the other
//     0xFC ops, SIMD 0xFD, atomics 0xFE, GC 0xFB, sign extension 0xC0-0xC4, reference types, typed select, tables
//     ops, tail calls, exceptions, multi-value results and type-index block types, the data-count section);
//   - imports: functions only, all from the module "hod" (no imported memory, table or global);
//   - memory: at most one, with a declared maximum of at most 256 pages (16 MB), not shared, not 64-bit;
//   - at most one table (funcref), element and data segments in the MVP form only;
//   - size caps against pathological modules (functions, locals, nesting, names), the file itself is ≤ 4 MB (bh_wasm.h).
// Returns true when the module may be handed to wasm3; else false with a short reason (logged as the refusal).
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace bh {

static const uint32_t kWasmMaxPages = 256;        // declared memory maximum (spec §8.4)
static const uint32_t kWasmMaxFuncs = 10000;      // functions (imports + bodies)
static const uint32_t kWasmMaxImports = 512;      // function imports (the hod API is far smaller)
static const uint32_t kWasmMaxTypes = 4096;
static const uint32_t kWasmMaxParams = 64;        // per function type
// wasm3's load is unmetered (gas and the time guard only cover execution), so every cap below also bounds load work
// that grows faster than the file: a local costs wasm3's compile a scan of the slots before it (quadratic per body),
// and an export is compared against every earlier one (quadratic per module); the globals array is reallocated
// at every global (quadratic), data and element segments are evaluated one by one, and see kWasmMaxLocalSets
static const uint32_t kWasmMaxLocals = 1024;      // per body, params excluded
static const uint32_t kWasmMaxLocalsTotal = 65536;   // all bodies together
static const uint32_t kWasmMaxExports = 1024;
static const uint32_t kWasmMaxGlobals = 4096;
// local.set and local.tee: wasm3's compile scans the operand stack (up to wasm3's stack height, 2048 here) at each one, so their number
// times the stack height is the cost (a 4 MB body of them under a deep stack: ~2.8 s); 200,000 keeps it ~0.3 s
static const uint32_t kWasmMaxLocalSets = 200000;
// block, loop and if: wasm3's compile preserves every argument and local (PreserveArgsAndLocals), scanning the
// operand stack for each, so a construct costs (params + locals) x stack height (2000 blocks at 1024 locals under a
// 6500-deep stack: 2.5 s). The module's sum of (params + locals) over its blocks is capped; with wasm3's stack
// height limited to 2048 slots (vendor/flags.txt) the worst case is ~10^9 scan steps (~0.2 s)
static const uint32_t kWasmMaxBlockCost = 500000;
static const uint32_t kWasmMaxSegments = 10000;   // data segments, and element segments (each)
static const uint32_t kWasmMaxDepth = 1024;       // block nesting per body
static const uint32_t kWasmMaxItems = 100000;     // entries of any other vector (br_table)
static const uint32_t kWasmMaxTable = 65536;      // table elements (min and max)

struct WasmReader {
  const uint8_t* p;
  const uint8_t* end;
  const char* why;
};

static inline bool wr_fail(WasmReader& r, const char* why) {
  if (!r.why) r.why = why;
  return false;
}
static inline bool wr_byte(WasmReader& r, uint8_t* out) {
  if (r.p >= r.end) return wr_fail(r, "truncated");
  *out = *r.p++;
  return true;
}
// unsigned LEB128 of at most `bits` bits (32: 5 bytes; the unused high bits of the last byte must be 0)
static bool wr_uleb(WasmReader& r, uint32_t* out) {
  uint64_t v = 0;
  for (int i = 0; i < 5; i++) {
    uint8_t b;
    if (!wr_byte(r, &b)) return false;
    v |= (uint64_t)(b & 0x7F) << (7 * i);
    if (!(b & 0x80)) {
      if (i == 4 && (b & 0x70)) return wr_fail(r, "LEB128 out of range");
      *out = (uint32_t)v;
      return true;
    }
  }
  return wr_fail(r, "LEB128 too long");
}
// signed LEB128: only its length and range are checked (wasm3 decodes the value)
static bool wr_sleb(WasmReader& r, int bits) {
  int maxbytes = (bits + 6) / 7;
  for (int i = 0; i < maxbytes; i++) {
    uint8_t b;
    if (!wr_byte(r, &b)) return false;
    if (!(b & 0x80)) {
      if (i == maxbytes - 1) {   // the unused bits of the last byte must all copy the sign bit
        int used = bits - 7 * i;   // value bits in this byte (1..7)
        uint8_t rest = (uint8_t)(b & 0x7F) >> (used - 1);   // the sign bit and the unused bits above it
        uint8_t all = (uint8_t)(0x7F >> (used - 1));
        if (rest != 0 && rest != all) return wr_fail(r, "LEB128 out of range");
      }
      return true;
    }
  }
  return wr_fail(r, "LEB128 too long");
}
static inline bool wr_skip(WasmReader& r, uint32_t n) {
  if ((uint32_t)(r.end - r.p) < n) return wr_fail(r, "truncated");
  r.p += n;
  return true;
}
static bool wr_count(WasmReader& r, uint32_t* n, uint32_t cap) {
  if (!wr_uleb(r, n)) return false;
  if (*n > cap) return wr_fail(r, "too many entries");
  return true;
}
static bool wr_name(WasmReader& r, const uint8_t** s, uint32_t* len) {
  if (!wr_uleb(r, len)) return false;
  if (*len > 1024) return wr_fail(r, "name too long");
  *s = r.p;
  return wr_skip(r, *len);
}
static inline bool is_valtype(uint8_t t) { return t == 0x7F || t == 0x7E || t == 0x7D || t == 0x7C; }

static bool wr_limits(WasmReader& r, uint32_t* min, uint32_t* max, bool* has_max) {
  uint8_t flags;
  if (!wr_byte(r, &flags)) return false;
  if (flags > 1) return wr_fail(r, "shared or 64-bit limits (not MVP)");
  *has_max = flags == 1;
  if (!wr_uleb(r, min)) return false;
  *max = 0;
  if (*has_max && !wr_uleb(r, max)) return false;
  if (*has_max && *max < *min) return wr_fail(r, "limits: maximum below minimum");
  return true;
}

// A constant expression (globals, segment offsets): one MVP const or global.get, then end
static bool wr_constexpr(WasmReader& r) {
  uint8_t op, e;
  if (!wr_byte(r, &op)) return false;
  switch (op) {
    case 0x41: if (!wr_sleb(r, 32)) return false; break;
    case 0x42: if (!wr_sleb(r, 64)) return false; break;
    case 0x43: if (!wr_skip(r, 4)) return false; break;
    case 0x44: if (!wr_skip(r, 8)) return false; break;
    case 0x23: { uint32_t g; if (!wr_uleb(r, &g)) return false; break; }
    default: return wr_fail(r, "constant expression not MVP");
  }
  if (!wr_byte(r, &e)) return false;
  return e == 0x0B || wr_fail(r, "constant expression not MVP");
}

static bool wr_blocktype(WasmReader& r) {
  uint8_t t;
  if (!wr_byte(r, &t)) return false;
  return t == 0x40 || is_valtype(t) || wr_fail(r, "block type not MVP (multi-value)");
}

// One function body: locals, then the MVP instruction stream, ending exactly at the body's end
static bool wr_body(WasmReader& r, const uint8_t* body_end, uint32_t params, uint32_t* module_locals,
                    uint32_t* module_sets, uint32_t* module_block_cost) {
  uint32_t groups, total = 0;
  if (!wr_count(r, &groups, kWasmMaxLocals)) return false;
  for (uint32_t i = 0; i < groups; i++) {
    uint32_t n;
    uint8_t t;
    if (!wr_uleb(r, &n) || !wr_byte(r, &t)) return false;
    if (n > kWasmMaxLocals || (total += n) > kWasmMaxLocals) return wr_fail(r, "too many locals");
    if (!is_valtype(t)) return wr_fail(r, "local type not MVP");
  }
  if ((*module_locals += total) > kWasmMaxLocalsTotal) return wr_fail(r, "too many locals in the module");
  uint32_t depth = 1;   // (the function's own block)
  while (r.p < body_end) {
    uint8_t op;
    if (!wr_byte(r, &op)) return false;
    uint32_t u;
    switch (op) {
      case 0x00: case 0x01: case 0x0F: case 0x1A: case 0x1B: break;   // unreachable nop return drop select
      case 0x02: case 0x03: case 0x04:                                 // block loop if
        if (!wr_blocktype(r)) return false;
        if ((*module_block_cost += params + total + 1) > kWasmMaxBlockCost)   // (+1: never free; see the cap)
          return wr_fail(r, "too many blocks for the function's locals in the module");
        if (++depth > kWasmMaxDepth) return wr_fail(r, "blocks nested too deep");
        break;
      case 0x05: if (depth < 2) return wr_fail(r, "else outside if"); break;   // (wasm3 checks it is an if)
      case 0x0B:
        if (--depth == 0) return r.p == body_end || wr_fail(r, "code after the function's end");
        break;
      case 0x0C: case 0x0D: if (!wr_uleb(r, &u)) return false; break;  // br br_if
      case 0x0E: {                                                      // br_table
        uint32_t n;
        if (!wr_count(r, &n, kWasmMaxItems)) return false;
        for (uint32_t i = 0; i <= n; i++)
          if (!wr_uleb(r, &u)) return false;
        break;
      }
      case 0x10: if (!wr_uleb(r, &u)) return false; break;              // call
      case 0x11: {                                                      // call_indirect type, table 0
        uint8_t t;
        if (!wr_uleb(r, &u) || !wr_byte(r, &t)) return false;
        if (t != 0) return wr_fail(r, "call_indirect on a table other than 0 (not MVP)");
        break;
      }
      case 0x21: case 0x22:   // local.set / local.tee: wasm3's compile scans the whole operand stack at each
        if (++*module_sets > kWasmMaxLocalSets) return wr_fail(r, "too many local.set/local.tee in the module");
        [[fallthrough]];
      case 0x20: case 0x23: case 0x24:           // local/global get set tee
        if (!wr_uleb(r, &u)) return false;
        break;
      case 0x3F: case 0x40: {                                           // memory.size memory.grow, memory 0
        uint8_t m;
        if (!wr_byte(r, &m)) return false;
        if (m != 0) return wr_fail(r, "memory index other than 0 (not MVP)");
        break;
      }
      case 0x41: if (!wr_sleb(r, 32)) return false; break;
      case 0x42: if (!wr_sleb(r, 64)) return false; break;
      case 0x43: if (!wr_skip(r, 4)) return false; break;
      case 0x44: if (!wr_skip(r, 8)) return false; break;
      default:
        if (op >= 0x28 && op <= 0x3E) {                                 // loads and stores: align, offset
          uint32_t a, o;
          if (!wr_uleb(r, &a) || !wr_uleb(r, &o)) return false;
          if (a > 3) return wr_fail(r, "alignment over 8 bytes");
          break;
        }
        if (op >= 0x45 && op <= 0xBF) break;                            // numeric ops, no immediates
        return wr_fail(r, op == 0xFC   ? "bulk memory / saturating ops (0xFC) are not MVP"
                          : op == 0xFD ? "SIMD (0xFD) is not MVP"
                          : op == 0xFE ? "atomics (0xFE) are not MVP"
                          : op >= 0xC0 && op <= 0xC4 ? "sign-extension ops are not MVP"
                                       : "an opcode outside WebAssembly 1.0 (MVP)");
    }
  }
  return wr_fail(r, "function body without its end");
}

// The "name" custom section, as wasm3 reads it (m3_parse.c ParseSection_Name): subsections of (type, length,
// payload); type 1 is a count of (index, name) pairs. wasm3 reads those pairs up to the section's end, not the
// subsection's, and then re-reads from the next subsection: a crafted section makes it read ~10^10 names. Here every
// pair must lie inside its own subsection and the names in all subsections (of every name section) are capped, so
// wasm3's work is bounded by the section's size.
static bool wr_namesec(WasmReader& s, uint32_t& names) {   // names: across every "name" section
  while (s.p < s.end) {
    uint8_t type;
    uint32_t plen;
    if (!wr_byte(s, &type) || !wr_uleb(s, &plen)) return false;
    if (type & 0x80) return wr_fail(s, "name section: subsection type");
    if ((uint32_t)(s.end - s.p) < plen) return wr_fail(s, "name section: subsection past the end");
    const uint8_t* pend = s.p + plen;
    if (type == 1) {
      WasmReader sub = {s.p, pend, nullptr};
      uint32_t n;
      if (!wr_count(sub, &n, kWasmMaxFuncs)) return wr_fail(s, "name section: too many function names");
      if ((names += n) > kWasmMaxFuncs) return wr_fail(s, "name section: too many function names");
      for (uint32_t i = 0; i < n; i++) {
        uint32_t idx, len;
        if (!wr_uleb(sub, &idx) || !wr_uleb(sub, &len) || len > 10000 || !wr_skip(sub, len))
          return wr_fail(s, "name section: a function name past its subsection");
      }
    }
    s.p = pend;
  }
  return true;
}

static bool wasm_precheck(const uint8_t* bytes, uint32_t len, char* why, size_t whylen) {
  WasmReader r = {bytes, bytes + len, nullptr};
  static const uint8_t kHead[8] = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00};
  bool ok = len >= 8 && !memcmp(bytes, kHead, 8);
  if (!ok) r.why = "not a WebAssembly 1 module";
  r.p += ok ? 8 : 0;
  uint8_t last = 0;
  uint32_t nfunc_imports = 0, nfuncs = 0, nbodies = 0, ntables = 0, nmems = 0;
  bool seen_func = false;
  uint32_t module_locals = 0, all_names = 0, module_sets = 0, module_block_cost = 0, ntypes = 0;
  uint8_t type_params[kWasmMaxTypes];    // parameters per type (<= 64)
  uint8_t func_params[kWasmMaxFuncs];    // parameters per declared (body) function
  while (ok && r.p < r.end) {
    uint8_t id;
    uint32_t size;
    if (!wr_byte(r, &id) || !wr_uleb(r, &size)) { ok = false; break; }
    if ((uint32_t)(r.end - r.p) < size) { ok = wr_fail(r, "section past the end of the file"); break; }
    const uint8_t* sec_end = r.p + size;
    WasmReader s = {r.p, sec_end, nullptr};
    if (id > 11) { ok = wr_fail(r, id == 12 ? "data-count section (bulk memory) is not MVP" : "unknown section"); break; }
    if (id != 0) {
      if (id <= last) { ok = wr_fail(r, "sections out of order or repeated"); break; }
      last = id;
    }
    uint32_t n = 0;
    switch (id) {
      case 0: {   // custom (names, source maps): only its name is read
        uint32_t nl;   // (any length within the section: wasm3 ignores the sections it doesn't read)
        const uint8_t* nm = s.p;
        ok = wr_uleb(s, &nl);
        nm = s.p;
        ok = ok && wr_skip(s, nl);
        // wasm3 parses a section whose name compares equal to "name" with strcmp (so "name\0..." too), and its
        // reader isn't bounded by each subsection: the whole section must be well formed here first
        if (ok && nl >= 4 && !memcmp(nm, "name", 4) && (nl == 4 || nm[4] == 0)) ok = wr_namesec(s, all_names);
        s.p = sec_end;
        break;
      }
      case 1:   // types
        ok = wr_count(s, &n, kWasmMaxTypes);
        ntypes = ok ? n : 0;
        for (uint32_t i = 0; ok && i < n; i++) {
          uint8_t form, t;
          uint32_t np, nr;
          ok = wr_byte(s, &form) && (form == 0x60 || wr_fail(s, "type not a function type"));
          ok = ok && wr_count(s, &np, kWasmMaxParams);
          if (ok) type_params[i] = (uint8_t)np;
          for (uint32_t k = 0; ok && k < np; k++) ok = wr_byte(s, &t) && (is_valtype(t) || wr_fail(s, "parameter type not MVP"));
          ok = ok && wr_uleb(s, &nr) && (nr <= 1 || wr_fail(s, "more than one result (multi-value) is not MVP"));
          for (uint32_t k = 0; ok && k < nr; k++) ok = wr_byte(s, &t) && (is_valtype(t) || wr_fail(s, "result type not MVP"));
        }
        break;
      case 2:   // imports: functions from "hod" only
        ok = wr_count(s, &n, kWasmMaxImports);
        for (uint32_t i = 0; ok && i < n; i++) {
          const uint8_t *mn, *fn;
          uint32_t ml, fl, ti;
          uint8_t kind;
          ok = wr_name(s, &mn, &ml) && wr_name(s, &fn, &fl) && wr_byte(s, &kind);
          if (ok && (ml != 3 || memcmp(mn, "hod", 3))) ok = wr_fail(s, "an import from a module other than \"hod\"");
          if (ok && kind != 0) ok = wr_fail(s, "an imported memory, table or global (only functions may be imported)");
          ok = ok && wr_uleb(s, &ti);
          nfunc_imports++;
        }
        break;
      case 3:   // function declarations
        ok = wr_count(s, &nfuncs, kWasmMaxFuncs);
        for (uint32_t i = 0; ok && i < nfuncs; i++) {
          uint32_t ti;
          ok = wr_uleb(s, &ti);
          // (an index past the types is wasm3's to refuse; until then it counts as the most parameters)
          if (ok) func_params[i] = ti < ntypes ? type_params[ti] : (uint8_t)kWasmMaxParams;
        }
        seen_func = true;
        if (ok && nfuncs + nfunc_imports > kWasmMaxFuncs) ok = wr_fail(s, "too many functions");
        break;
      case 4:   // tables: at most one funcref table
        ok = wr_count(s, &ntables, 1);
        for (uint32_t i = 0; ok && i < ntables; i++) {
          uint8_t et;
          uint32_t mn, mx;
          bool hm;
          ok = wr_byte(s, &et) && (et == 0x70 || wr_fail(s, "table type not MVP"));
          ok = ok && wr_limits(s, &mn, &mx, &hm);
          if (ok && (mn > kWasmMaxTable || (hm && mx > kWasmMaxTable))) ok = wr_fail(s, "table too large");
        }
        break;
      case 5:   // memory: at most one, declared max <= 256 pages
        ok = wr_count(s, &nmems, 1);
        for (uint32_t i = 0; ok && i < nmems; i++) {
          uint32_t mn, mx;
          bool hm;
          ok = wr_limits(s, &mn, &mx, &hm);
          if (ok && !hm) ok = wr_fail(s, "memory without a declared maximum (at most 256 pages)");
          if (ok && mx > kWasmMaxPages) ok = wr_fail(s, "memory maximum over 256 pages (16 MB)");
        }
        break;
      case 6:   // globals
        ok = wr_count(s, &n, kWasmMaxGlobals);
        for (uint32_t i = 0; ok && i < n; i++) {
          uint8_t t, mut;
          ok = wr_byte(s, &t) && (is_valtype(t) || wr_fail(s, "global type not MVP")) && wr_byte(s, &mut) &&
               (mut <= 1 || wr_fail(s, "global mutability")) && wr_constexpr(s);
        }
        break;
      case 7:   // exports
        ok = wr_count(s, &n, kWasmMaxExports);
        for (uint32_t i = 0; ok && i < n; i++) {
          const uint8_t* nm;
          uint32_t nl, idx;
          uint8_t kind;
          ok = wr_name(s, &nm, &nl) && wr_byte(s, &kind) && (kind <= 3 || wr_fail(s, "export kind")) && wr_uleb(s, &idx);
        }
        break;
      case 8: {   // start
        uint32_t f;
        ok = wr_uleb(s, &f);
        break;
      }
      case 9:   // elements: MVP form (table 0, offset, function indices)
        ok = wr_count(s, &n, kWasmMaxSegments);
        for (uint32_t i = 0; ok && i < n; i++) {
          uint32_t flags, cnt, f;
          ok = wr_uleb(s, &flags) && (flags == 0 || wr_fail(s, "element segment form not MVP")) && wr_constexpr(s) &&
               wr_count(s, &cnt, kWasmMaxTable);
          for (uint32_t k = 0; ok && k < cnt; k++) ok = wr_uleb(s, &f);
        }
        break;
      case 10:   // code
        ok = wr_count(s, &nbodies, kWasmMaxFuncs);
        if (ok && (!seen_func || nbodies != nfuncs)) ok = wr_fail(s, "code and function sections disagree");
        for (uint32_t i = 0; ok && i < nbodies; i++) {
          uint32_t bs;
          ok = wr_uleb(s, &bs);
          if (ok && (uint32_t)(s.end - s.p) < bs) ok = wr_fail(s, "function body past the section's end");
          if (ok) {
            const uint8_t* be = s.p + bs;
            WasmReader b = {s.p, be, nullptr};
            ok = wr_body(b, be, func_params[i], &module_locals, &module_sets, &module_block_cost);
            if (!ok) s.why = b.why;
            s.p = be;
          }
        }
        break;
      case 11:   // data: MVP form (memory 0, offset, bytes)
        ok = wr_count(s, &n, kWasmMaxSegments);
        for (uint32_t i = 0; ok && i < n; i++) {
          uint32_t flags, dl;
          ok = wr_uleb(s, &flags) && (flags == 0 || wr_fail(s, "data segment form not MVP (bulk memory)")) &&
               wr_constexpr(s) && wr_uleb(s, &dl) && wr_skip(s, dl);
        }
        if (ok && n && !nmems) ok = wr_fail(s, "data without a memory");
        break;
    }
    if (ok && s.p != sec_end) ok = wr_fail(s, "section size does not match its contents");
    if (!ok) {
      r.why = s.why ? s.why : r.why;
      break;
    }
    r.p = sec_end;
  }
  if (ok && nfuncs && nbodies != nfuncs) ok = wr_fail(r, "functions without bodies");
  if (!ok && why && whylen) snprintf(why, whylen, "%s", r.why ? r.why : "malformed");
  return ok;
}

}  // namespace bh
