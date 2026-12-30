// bh_data.h: a mod's data files for hod.data (spec §1, §5.10, v0.7 E, v0.21): JSON parsed once at load into C memory
// (counted in the mod's 16 MB), read by the Lua views and the WASM imports in bh_api.h.
//   - strict JSON (RFC 8259): UTF-8 (checked; a leading BOM is skipped), any value at the top, no comments, no trailing
//     commas, no NaN/Infinity; numbers without a fraction or exponent that fit 64 bits are integers, the rest doubles
//     (a number past the double range is refused); duplicate keys in one object are refused;
//   - at most 4 MB of JSON per mod in all, containers nested at most 32 deep, at most 32 files (OpenHoD: any number); the parse is
//     iterative (an explicit stack of 32 levels, no recursion on the native stack);
//   - the nodes are kept in document order (a subtree is a contiguous run), each container's children are listed in
//     `kids`, an object's sorted by key (binary search; Lua's pairs and WASM's data_key go in key order).
// Plain C: no Lua, no wasm3. Nothing here changes after the load, so readers take no lock.
#pragma once
#include <algorithm>
#include <clocale>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "bh_grow.h"
#include "bh_mod.h"

namespace bh {

static const size_t kDataMaxBytes = 4u << 20;   // JSON bytes per mod, all files (spec §1)
static const int kDataMaxDepth = 32;            // nesting (spec §1)
static const int kMaxDataFiles = 32;            // `data` lines per mod (the older proxy; OpenHoD: any number, 4 MB in all)
static const size_t kDataMaxNumber = 64;        // characters in one number
static const uint32_t kNoNode = 0xFFFFFFFFu;
static const uint32_t kNoKey = 0xFFFFFFFFu;
static const uint32_t kNoParent = 0x1FFFFFFFu;   // (29 bits: the root's parent)

enum DType : uint8_t { DT_NULL = 0, DT_FALSE, DT_TRUE, DT_INT, DT_NUM, DT_STR, DT_ARR, DT_OBJ };

struct DNode {
  union {
    double num;    // DT_NUM
    int64_t i;     // DT_INT
    struct {
      uint32_t a, b;   // DT_STR: a = the string's pool offset; DT_ARR/DT_OBJ: a = first kid (into kids), b = count
    } u;
  };
  uint32_t key;   // an object member's key (a pool offset), else kNoKey
  uint32_t pt;    // parent << 3 | type
};
static inline DType dn_type(const DNode& n) { return (DType)(n.pt & 7); }
static inline uint32_t dn_parent(const DNode& n) { return n.pt >> 3; }

struct DataFile {
  char name[41];
  uint32_t root;
};

// The pool holds strings as [uint32 length][bytes][0]
struct DataSet {
  Mod* mod;
  DNode* nodes;
  size_t nnodes, cap_nodes;
  uint32_t* kids;
  size_t nkids, cap_kids;
  uint8_t* pool;
  size_t npool, cap_pool;
  size_t booked;      // bytes counted in mod->mem
  size_t src_bytes;   // JSON bytes parsed so far (≤ kDataMaxBytes)
  int nfiles;
  Grow<DataFile, kMaxDataFiles> files;   // (nfiles of them)
};

static inline const char* ds_str(const DataSet* ds, uint32_t off, uint32_t* len) {
  memcpy(len, ds->pool + off, 4);
  return (const char*)ds->pool + off + 4;
}

static DataSet* data_new(Mod* mod) {
  DataSet* ds = (DataSet*)calloc(1, sizeof(DataSet));
  if (ds) ds->mod = mod;
  return ds;
}

static void data_free(DataSet* ds) {
  if (!ds) return;
  free(ds->nodes);
  free(ds->kids);
  free(ds->pool);
  ds->files.release();
  if (ds->booked) ds->mod->mem.total.fetch_sub(ds->booked);
  free(ds);
}

// Grows an array to hold need elements; the growth is counted in the mod's 16 MB (false past it)
static bool ds_grow(DataSet* ds, void** p, size_t* cap, size_t need, size_t elem) {
  if (need <= *cap) return true;
  size_t nc = *cap ? *cap : 256;
  while (nc < need) nc *= 2;
  ModMem& m = ds->mod->mem;
  size_t total = m.total.load(), room = total < m.cap ? (m.cap - total) / elem : 0;
  for (int pass = 0; pass < 2; pass++) {   // (doubling, then all the room left: never one element at a time)
    if (pass) {
      if (*cap + room < need || *cap + room >= nc) break;
      nc = *cap + room;
    }
    size_t grow = (nc - *cap) * elem;
    if (total + grow > m.cap) continue;
    void* q = realloc(*p, nc * elem);
    if (!q) continue;
    m.total.fetch_add(grow);
    ds->booked += grow;
    *p = q;
    *cap = nc;
    return true;
  }
  return false;
}

// Gives back an array's unused room (after a file is parsed)
static void ds_shrink(DataSet* ds, void** p, size_t* cap, size_t used, size_t elem) {
  if (used >= *cap || !used) return;
  void* q = realloc(*p, used * elem);
  if (!q) return;
  size_t back = (*cap - used) * elem;
  ds->mod->mem.total.fetch_sub(back);
  ds->booked -= back;
  *p = q;
  *cap = used;
}

static int key_cmp(const char* a, uint32_t an, const char* b, uint32_t bn) {
  int c = memcmp(a, b, an < bn ? an : bn);
  return c ? c : an < bn ? -1 : an > bn ? 1 : 0;
}

// --- the parser -------------------------------------------------------------------------------------------------------

struct JParser {
  DataSet* ds;
  const uint8_t* s;
  size_t n, p;
  const char* err;
};

static inline void jp_ws(JParser& j) {
  while (j.p < j.n && (j.s[j.p] == ' ' || j.s[j.p] == '\t' || j.s[j.p] == '\n' || j.s[j.p] == '\r')) j.p++;
}

static uint32_t jp_node(JParser& j, uint32_t parent, uint32_t key, DType t) {
  DataSet* ds = j.ds;
  if (ds->nnodes >= kNoParent - 1) {
    j.err = "too many values";
    return kNoNode;
  }
  if (!ds_grow(ds, (void**)&ds->nodes, &ds->cap_nodes, ds->nnodes + 1, sizeof(DNode))) {
    j.err = "the data is over the mod's 16 MB";
    return kNoNode;
  }
  uint32_t i = (uint32_t)ds->nnodes++;
  DNode& d = ds->nodes[i];
  d.i = 0;
  d.key = key;
  d.pt = parent << 3 | t;
  if (parent != kNoParent) ds->nodes[parent].u.b++;
  return i;
}

static int hex4(const uint8_t* s) {
  int v = 0;
  for (int k = 0; k < 4; k++) {
    int c = s[k], d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
    if (d < 0) return -1;
    v = v * 16 + d;
  }
  return v;
}

// A string at j.p (the opening quote) into the pool; *off: its pool offset
static bool jp_string(JParser& j, uint32_t* off) {
  DataSet* ds = j.ds;
  j.p++;
  // (the unescaped text is never longer than the escaped text up to the closing quote, or the end)
  size_t q = j.p;
  while (q < j.n && j.s[q] != '"') q += j.s[q] == '\\' ? 2 : 1;
  if (q > j.n) q = j.n;
  if (!ds_grow(ds, (void**)&ds->pool, &ds->cap_pool, ds->npool + (q - j.p) + 5, 1)) {
    j.err = "the data is over the mod's 16 MB";
    return false;
  }
  size_t start = ds->npool, o = start + 4;
  uint8_t* out = ds->pool;
  for (;;) {
    if (j.p >= j.n) {
      j.err = "a string is not closed";
      return false;
    }
    uint8_t c = j.s[j.p];
    if (c == '"') {
      j.p++;
      break;
    }
    if (c < 0x20) {
      j.err = "a control character in a string";
      return false;
    }
    if (c == '\\') {
      if (j.p + 1 >= j.n) {
        j.err = "a string is not closed";
        return false;
      }
      uint8_t e = j.s[j.p + 1];
      j.p += 2;
      static const char kEsc[] = "\"\\/bfnrt", kOut[] = "\"\\/\b\f\n\r\t";
      const char* simple = e ? strchr(kEsc, e) : nullptr;
      if (simple) {
        out[o++] = (uint8_t)kOut[simple - kEsc];
        continue;
      }
      if (e != 'u' || j.p + 4 > j.n) {
        j.err = "a bad escape in a string";
        return false;
      }
      int cp = hex4(j.s + j.p);
      j.p += 4;
      if (cp < 0) {
        j.err = "a bad \\u escape";
        return false;
      }
      if (cp >= 0xDC00 && cp <= 0xDFFF) {
        j.err = "a lone surrogate in a \\u escape";
        return false;
      }
      if (cp >= 0xD800 && cp <= 0xDBFF) {
        int lo = j.p + 6 <= j.n && j.s[j.p] == '\\' && j.s[j.p + 1] == 'u' ? hex4(j.s + j.p + 2) : -1;
        if (lo < 0xDC00 || lo > 0xDFFF) {
          j.err = "a lone surrogate in a \\u escape";
          return false;
        }
        j.p += 6;
        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
      }
      if (cp < 0x80) {
        out[o++] = (uint8_t)cp;
      } else if (cp < 0x800) {
        out[o++] = (uint8_t)(0xC0 | cp >> 6);
        out[o++] = (uint8_t)(0x80 | (cp & 0x3F));
      } else if (cp < 0x10000) {
        out[o++] = (uint8_t)(0xE0 | cp >> 12);
        out[o++] = (uint8_t)(0x80 | (cp >> 6 & 0x3F));
        out[o++] = (uint8_t)(0x80 | (cp & 0x3F));
      } else {
        out[o++] = (uint8_t)(0xF0 | cp >> 18);
        out[o++] = (uint8_t)(0x80 | (cp >> 12 & 0x3F));
        out[o++] = (uint8_t)(0x80 | (cp >> 6 & 0x3F));
        out[o++] = (uint8_t)(0x80 | (cp & 0x3F));
      }
      continue;
    }
    if (c < 0x80) {
      out[o++] = c;
      j.p++;
      continue;
    }
    // UTF-8: shortest forms only, no surrogates, at most U+10FFFF
    int len = c < 0xC2 ? 0 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : c < 0xF5 ? 4 : 0;
    bool ok = len && j.p + len <= j.n;
    for (int k = 1; ok && k < len; k++) ok = (j.s[j.p + k] & 0xC0) == 0x80;
    if (ok && len >= 3) {
      uint8_t c1 = j.s[j.p + 1];
      ok = !(c == 0xE0 && c1 < 0xA0) && !(c == 0xED && c1 > 0x9F) && !(c == 0xF0 && c1 < 0x90) && !(c == 0xF4 && c1 > 0x8F);
    }
    if (!ok) {
      j.err = "text that is not UTF-8";
      return false;
    }
    memcpy(out + o, j.s + j.p, (size_t)len);
    o += (size_t)len;
    j.p += (size_t)len;
  }
  uint32_t len = (uint32_t)(o - start - 4);
  memcpy(out + start, &len, 4);
  out[o++] = 0;
  ds->npool = o;
  *off = (uint32_t)start;
  return true;
}

// The C library's strtod reads the locale's decimal point: retry with it in place of '.' (as Lua's l_str2d does)
static bool parse_double(const char* t, size_t len, double* out) {
  char buf[kDataMaxNumber + 1];
  memcpy(buf, t, len);
  buf[len] = 0;
  char* e = nullptr;
  double d = strtod(buf, &e);
  if (e != buf + len) {
    const char* dp = localeconv()->decimal_point;
    char* dot = strchr(buf, '.');
    if (!dot || !dp || !dp[0] || dp[1]) return false;
    *dot = dp[0];
    d = strtod(buf, &e);
    if (e != buf + len) return false;
  }
  *out = d;
  return true;
}

// A number at j.p into node x (made DT_INT or DT_NUM)
static bool jp_number(JParser& j, uint32_t x) {
  size_t st = j.p;
  const uint8_t* s = j.s;
  auto digit = [&](size_t i) { return i < j.n && s[i] >= '0' && s[i] <= '9'; };
  bool neg = s[j.p] == '-';
  if (neg) j.p++;
  if (!digit(j.p)) {
    j.err = "a bad number";
    return false;
  }
  if (s[j.p] == '0') j.p++;
  else
    while (digit(j.p)) j.p++;
  bool flt = false;
  if (j.p < j.n && s[j.p] == '.') {
    j.p++;
    if (!digit(j.p)) {
      j.err = "a bad number";
      return false;
    }
    while (digit(j.p)) j.p++;
    flt = true;
  }
  if (j.p < j.n && (s[j.p] == 'e' || s[j.p] == 'E')) {
    j.p++;
    if (j.p < j.n && (s[j.p] == '+' || s[j.p] == '-')) j.p++;
    if (!digit(j.p)) {
      j.err = "a bad number";
      return false;
    }
    while (digit(j.p)) j.p++;
    flt = true;
  }
  if (digit(j.p) || (j.p < j.n && (s[j.p] == '.' || s[j.p] == '-' || s[j.p] == '+'))) {   // ("01", "1.2.3")
    j.err = "a bad number";
    return false;
  }
  size_t len = j.p - st;
  if (len > kDataMaxNumber) {
    j.err = "a number longer than 64 characters";
    return false;
  }
  DNode& d = j.ds->nodes[x];
  if (!flt) {   // an integer when it fits 64 bits
    uint64_t v = 0, lim = neg ? (1ull << 63) : (1ull << 63) - 1;
    bool fits = true;
    for (size_t i = st + (neg ? 1 : 0); i < j.p && fits; i++) {
      uint64_t dg = (uint64_t)(s[i] - '0');
      if (v > (lim - dg) / 10) fits = false;
      else v = v * 10 + dg;
    }
    if (fits) {
      d.i = neg ? (int64_t)(0 - v) : (int64_t)v;
      d.pt = (d.pt & ~7u) | DT_INT;
      return true;
    }
  }
  double v = 0;
  if (!parse_double((const char*)s + st, len, &v) || !std::isfinite(v)) {
    j.err = "a number out of range";
    return false;
  }
  d.num = v;
  d.pt = (d.pt & ~7u) | DT_NUM;
  return true;
}

static bool jp_lit(JParser& j, const char* w) {
  size_t k = strlen(w);
  if (j.p + k > j.n || memcmp(j.s + j.p, w, k)) return false;
  j.p += k;
  return true;
}

// Builds the kids lists of the nodes from first on (one file) and sorts each object's by key
static bool ds_link(DataSet* ds, size_t first, const char** err) {
  size_t nk = ds->nnodes - first - 1;   // (every node but the root is someone's child)
  if (!ds_grow(ds, (void**)&ds->kids, &ds->cap_kids, ds->nkids + nk, sizeof(uint32_t))) {
    *err = "the data is over the mod's 16 MB";
    return false;
  }
  size_t cur = ds->nkids;
  for (size_t i = first; i < ds->nnodes; i++) {
    DNode& d = ds->nodes[i];
    if (dn_type(d) == DT_ARR || dn_type(d) == DT_OBJ) {
      d.u.a = (uint32_t)cur;
      cur += d.u.b;
    }
  }
  for (size_t i = first + 1; i < ds->nnodes; i++) ds->kids[ds->nodes[dn_parent(ds->nodes[i])].u.a++] = (uint32_t)i;
  for (size_t i = first; i < ds->nnodes; i++) {
    DNode& d = ds->nodes[i];
    if (dn_type(d) == DT_ARR || dn_type(d) == DT_OBJ) d.u.a -= d.u.b;
  }
  ds->nkids = cur;
  for (size_t i = first; i < ds->nnodes; i++) {
    const DNode& d = ds->nodes[i];
    if (dn_type(d) != DT_OBJ || d.u.b < 2) continue;
    uint32_t* k = ds->kids + d.u.a;
    std::sort(k, k + d.u.b, [ds](uint32_t x, uint32_t y) {
      uint32_t xn, yn;
      const char* xs = ds_str(ds, ds->nodes[x].key, &xn);
      const char* ys = ds_str(ds, ds->nodes[y].key, &yn);
      return key_cmp(xs, xn, ys, yn) < 0;
    });
    for (uint32_t m = 1; m < d.u.b; m++) {
      uint32_t an, bn;
      const char* as = ds_str(ds, ds->nodes[k[m - 1]].key, &an);
      const char* bs = ds_str(ds, ds->nodes[k[m]].key, &bn);
      if (!key_cmp(as, an, bs, bn)) {
        *err = "a key used twice in one object";
        return false;
      }
    }
  }
  return true;
}

// Parses one file's JSON as data `name`. why: the refusal ("<name>.json line L col C: ..."). The memory a refused
// file took stays counted until data_free (the mod is turned off anyway).
static bool data_add(DataSet* ds, const char* name, const uint8_t* s, size_t n, char* why, size_t whyn) {
#ifndef HOD_FORK_HOST
  if (ds->nfiles >= kMaxDataFiles) {
    snprintf(why, whyn, "more than %d data files", kMaxDataFiles);
    return false;
  }
#endif
  if (n > kDataMaxBytes - ds->src_bytes) {
    snprintf(why, whyn, "data over 4 MB in all");
    return false;
  }
  JParser j = {ds, s, n, 0, nullptr};
  if (n >= 3 && s[0] == 0xEF && s[1] == 0xBB && s[2] == 0xBF) j.p = 3;
  size_t first = ds->nnodes, pool0 = ds->npool, kids0 = ds->nkids;
  uint32_t stack[kDataMaxDepth];
  int depth = 0;
  uint32_t key = kNoKey;
  bool ok = true;
  while (ok) {
    // a value
    jp_ws(j);
    if (j.p >= j.n) {
      j.err = "the text ends early";
      break;
    }
    uint8_t c = j.s[j.p];
    uint32_t parent = depth ? stack[depth - 1] : kNoParent;
    uint32_t x = jp_node(j, parent, key, DT_NULL);
    key = kNoKey;
    if (x == kNoNode) break;
    bool opened = false;
    if (c == '{' || c == '[') {
      if (depth >= kDataMaxDepth) {
        j.err = "nested deeper than 32";
        break;
      }
      DNode& d = ds->nodes[x];
      d.pt = (d.pt & ~7u) | (c == '{' ? DT_OBJ : DT_ARR);
      d.u.a = d.u.b = 0;
      stack[depth++] = x;
      j.p++;
      jp_ws(j);
      if (j.p < j.n && j.s[j.p] == (c == '{' ? '}' : ']')) {
        j.p++;
        depth--;
      } else if (c == '{') {
        if (j.p >= j.n || j.s[j.p] != '"') {
          j.err = "expected a key";
          break;
        }
        if (!jp_string(j, &key)) break;
        jp_ws(j);
        if (j.p >= j.n || j.s[j.p] != ':') {
          j.err = "expected ':'";
          break;
        }
        j.p++;
        opened = true;
      } else {
        opened = true;
      }
    } else if (c == '"') {
      uint32_t off;
      if (!jp_string(j, &off)) break;
      DNode& d = ds->nodes[x];
      d.pt = (d.pt & ~7u) | DT_STR;
      d.u.a = off;
    } else if (c == '-' || (c >= '0' && c <= '9')) {
      if (!jp_number(j, x)) break;
    } else if (jp_lit(j, "true")) {
      ds->nodes[x].pt = (ds->nodes[x].pt & ~7u) | DT_TRUE;
    } else if (jp_lit(j, "false")) {
      ds->nodes[x].pt = (ds->nodes[x].pt & ~7u) | DT_FALSE;
    } else if (!jp_lit(j, "null")) {
      j.err = "an unexpected character";
      break;
    }
    if (opened) continue;
    // the value is complete: a ',' (the next value), or the closers of the containers it ends
    bool next = false;
    while (depth && !next) {
      jp_ws(j);
      bool obj = dn_type(ds->nodes[stack[depth - 1]]) == DT_OBJ;
      if (j.p < j.n && j.s[j.p] == ',') {
        j.p++;
        if (obj) {
          jp_ws(j);
          if (j.p >= j.n || j.s[j.p] != '"') {
            j.err = "expected a key";
            ok = false;
            break;
          }
          if (!jp_string(j, &key)) {
            ok = false;
            break;
          }
          jp_ws(j);
          if (j.p >= j.n || j.s[j.p] != ':') {
            j.err = "expected ':'";
            ok = false;
            break;
          }
          j.p++;
        }
        next = true;
      } else if (j.p < j.n && j.s[j.p] == (obj ? '}' : ']')) {
        j.p++;
        depth--;
      } else {
        j.err = obj ? "expected ',' or '}'" : "expected ',' or ']'";
        ok = false;
        break;
      }
    }
    if (ok && !next) {   // (the top value is complete)
      jp_ws(j);
      if (j.p != j.n) j.err = "text after the value";
      break;
    }
  }
  if (!j.err && !ds_link(ds, first, &j.err)) {}
  if (j.err) {
    int line = 1, col = 1;
    for (size_t i = 0; i < j.p && i < n; i++) {
      if (s[i] == '\n') line++, col = 1;
      else col++;
    }
    snprintf(why, whyn, "%s.json line %d col %d: %s", name, line, col, j.err);
    ds->nnodes = first;
    ds->npool = pool0;
    ds->nkids = kids0;
    return false;
  }
  ds->src_bytes += n;
  ds_shrink(ds, (void**)&ds->nodes, &ds->cap_nodes, ds->nnodes, sizeof(DNode));
  ds_shrink(ds, (void**)&ds->kids, &ds->cap_kids, ds->nkids, sizeof(uint32_t));
  ds_shrink(ds, (void**)&ds->pool, &ds->cap_pool, ds->npool, 1);
  DataFile* one = ds->files.add();
  if (!one) {
    snprintf(why, whyn, "%s.json: no memory", name);
    return false;
  }
  ds->nfiles++;
  DataFile& f = *one;
  snprintf(f.name, sizeof f.name, "%s", name);
  f.root = (uint32_t)first;
  return true;
}

// --- lookups ----------------------------------------------------------------------------------------------------------

static int ds_file(const DataSet* ds, const char* name, size_t n) {
  if (!ds) return -1;
  for (int i = 0; i < ds->nfiles; i++)
    if (strlen(ds->files[i].name) == n && !memcmp(ds->files[i].name, name, n)) return i;
  return -1;
}

// The position of key k among an object's sorted kids, or -1
static int64_t ds_obj_pos(const DataSet* ds, uint32_t obj, const char* k, size_t kn) {
  const DNode& d = ds->nodes[obj];
  if (dn_type(d) != DT_OBJ || kn > 0xFFFFFFFFu) return -1;
  int64_t lo = 0, hi = (int64_t)d.u.b - 1;
  while (lo <= hi) {
    int64_t mid = (lo + hi) / 2;
    uint32_t mn;
    const char* ms = ds_str(ds, ds->nodes[ds->kids[d.u.a + mid]].key, &mn);
    int c = key_cmp(ms, mn, k, (uint32_t)kn);
    if (!c) return mid;
    if (c < 0) lo = mid + 1;
    else hi = mid - 1;
  }
  return -1;
}

static uint32_t ds_obj_get(const DataSet* ds, uint32_t obj, const char* k, size_t kn) {
  int64_t p = ds_obj_pos(ds, obj, k, kn);
  return p < 0 ? kNoNode : ds->kids[ds->nodes[obj].u.a + p];
}

// i: 0-based
static uint32_t ds_arr_get(const DataSet* ds, uint32_t arr, uint64_t i) {
  const DNode& d = ds->nodes[arr];
  return dn_type(d) == DT_ARR && i < d.u.b ? ds->kids[d.u.a + i] : kNoNode;
}

// A JSON pointer (RFC 6901: "" the root, "/spells/rod/2"; array indexes from 0; ~0 is '~', ~1 is '/') from node x
static uint32_t ds_pointer(const DataSet* ds, uint32_t x, const char* p, size_t n) {
  if (n && p[0] != '/') return kNoNode;
  char seg[4096];
  size_t i = 0;
  while (i < n && x != kNoNode) {
    i++;   // (the '/')
    size_t k = 0;
    while (i < n && p[i] != '/') {
      char c = p[i++];
      if (c == '~') {
        if (i >= n || (p[i] != '0' && p[i] != '1')) return kNoNode;
        c = p[i++] == '0' ? '~' : '/';
      }
      if (k >= sizeof seg) return kNoNode;
      seg[k++] = c;
    }
    const DNode& d = ds->nodes[x];
    if (dn_type(d) == DT_OBJ) {
      x = ds_obj_get(ds, x, seg, k);
    } else if (dn_type(d) == DT_ARR) {
      if (!k || k > 10 || (k > 1 && seg[0] == '0')) return kNoNode;
      uint64_t v = 0;
      for (size_t m = 0; m < k; m++) {
        if (seg[m] < '0' || seg[m] > '9') return kNoNode;
        v = v * 10 + (uint64_t)(seg[m] - '0');
      }
      x = ds_arr_get(ds, x, v);
    } else {
      return kNoNode;
    }
  }
  return x;
}

// --- JSON text out (the WASM `data` import) ---------------------------------------------------------------------------

// Formats a double so it reads back the same, with '.' whatever the locale, and a ".0" when it would read as an
// integer
static size_t fmt_double(double v, char* out, size_t room) {
  char b[40];
  for (int prec = 15; prec <= 17; prec++) {
    snprintf(b, sizeof b, "%.*g", prec, v);
    const char* dp = localeconv()->decimal_point;
    if (dp && dp[0] && dp[0] != '.' && !dp[1])
      for (char* q = b; *q; q++)
        if (*q == dp[0]) *q = '.';
    double back = 0;
    if (parse_double(b, strlen(b), &back) && back == v) break;
  }
  if (!strpbrk(b, ".eE")) strncat(b, ".0", sizeof b - strlen(b) - 1);
  size_t n = strlen(b);
  if (out && n <= room) memcpy(out, b, n);
  return n;
}

// pay(ud, instructions): charges work done, false when the budget is spent (the walk stops)
typedef bool (*DataPayFn)(void* ud, uint64_t instr);

struct JOut {
  char* out;   // null: only count
  size_t o;
  inline void put(const char* b, size_t k) {
    if (out) memcpy(out + o, b, k);
    o += k;
  }
};

static void put_jstring(JOut& w, const char* s, uint32_t n) {
  w.put("\"", 1);
  size_t run = 0;
  for (uint32_t i = 0; i < n; i++) {
    unsigned char c = (unsigned char)s[i];
    if (c >= 0x20 && c != '"' && c != '\\') {
      run++;
      continue;
    }
    w.put(s + i - run, run);
    run = 0;
    char e[8];
    switch (c) {
      case '"': w.put("\\\"", 2); break;
      case '\\': w.put("\\\\", 2); break;
      case '\b': w.put("\\b", 2); break;
      case '\f': w.put("\\f", 2); break;
      case '\n': w.put("\\n", 2); break;
      case '\r': w.put("\\r", 2); break;
      case '\t': w.put("\\t", 2); break;
      default:
        snprintf(e, sizeof e, "\\u%04x", c);
        w.put(e, 6);
    }
  }
  w.put(s + n - run, run);
  w.put("\"", 1);
}

static const int kDataNodeCost = 8;   // instructions per node walked; output bytes cost 1/16 each (v0.21 C)

// Node x's JSON text (compact, members in document order): its size in *size, written to out when out is set (the
// caller made room for the size a counting pass returned). false: pay refused (the budget is spent).
static bool ds_json(const DataSet* ds, uint32_t x, char* out, size_t* size, DataPayFn pay, void* ud) {
  struct Lv {
    uint32_t left;
    bool obj, first;
  };
  Lv st[kDataMaxDepth + 1];
  int d = 0;
  JOut w = {out, 0};
  uint32_t i = x;
  size_t paid_o = 0, walked = 0;
  do {
    const DNode& nd = ds->nodes[i];
    if (d) {
      Lv& l = st[d - 1];
      if (!l.first) w.put(",", 1);
      l.first = false;
      l.left--;
      if (l.obj) {
        uint32_t kn;
        const char* ks = ds_str(ds, nd.key, &kn);
        put_jstring(w, ks, kn);
        w.put(":", 1);
      }
    }
    char b[40];
    switch (dn_type(nd)) {
      case DT_NULL: w.put("null", 4); break;
      case DT_FALSE: w.put("false", 5); break;
      case DT_TRUE: w.put("true", 4); break;
      case DT_INT: w.put(b, (size_t)snprintf(b, sizeof b, "%lld", (long long)nd.i)); break;
      case DT_NUM: w.put(b, fmt_double(nd.num, b, sizeof b)); break;
      case DT_STR: {
        uint32_t sn;
        const char* ss = ds_str(ds, nd.u.a, &sn);
        put_jstring(w, ss, sn);
        break;
      }
      default: {
        bool obj = dn_type(nd) == DT_OBJ;
        w.put(obj ? "{" : "[", 1);
        if (!nd.u.b) w.put(obj ? "}" : "]", 1);
        else st[d++] = {nd.u.b, obj, true};
      }
    }
    i++;
    while (d && !st[d - 1].left) {
      w.put(st[d - 1].obj ? "}" : "]", 1);
      d--;
    }
    if (++walked == 1024 || (w.o - paid_o) >= 64u << 10) {   // (pay as it goes: a large subtree stops early)
      if (pay && !pay(ud, walked * kDataNodeCost + (w.o - paid_o) / 16)) return false;
      walked = 0;
      paid_o = w.o;
    }
  } while (d);
  if (pay && !pay(ud, walked * kDataNodeCost + (w.o - paid_o) / 16)) return false;
  *size = w.o;
  return true;
}

}  // namespace bh
