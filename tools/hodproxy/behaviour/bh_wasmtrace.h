// WebAssembly tracebacks (spec v0.20 B, v0.21 C; Behaviour API follow-up B). When a module traps on wasm3, the log
// gets up to 16 frames, innermost first:
//   traceback:
//     at tb_inner [func 3] @0x1a3 main.c:12
//     at tb_mid [func 4] @0x1c0 main.c:15
//     ... (2684 more frames)
// <name>: the module's name section (clang, Rust and AssemblyScript write one unless stripped), else "func[<index>]";
// @0x...: the byte offset in the .wasm file (as wasm-objdump -d shows it); <file>:<line>: from the module's source map
// when it ships one (files/behaviour/<id>.wasm.map, at most 1 MB, the single-line form wasm tools write, e.g.
// emscripten's -gsource-map: the generated column is the file offset).
// wasm3 records each frame's code position as the trap unwinds (d_m3RecordBacktraces with d_m3EntryKeepsFrame=0: no
// extra native stack per call level); the function of a frame comes from its offset (bh_wasm_function_at). The
// compiled tier (AOT) records none: a debug-mode mod runs on wasm3 (bh_wasm.h wm_load), and a trap on the compiled
// tier says so. Plain C, engine memory only (the text on the stack, the map in the engine's heap), never the mod's.
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cstdio>

namespace bh {

static const int kWasmTraceFrames = 16;
static const size_t kSrcMapMaxBytes = 1u << 20;     // a bigger map is ignored (logged)
static const uint32_t kSrcMapMaxEntries = 32768;    // (offset, file, line) rows after merging runs of one line
static const int kSrcMapMaxSources = 64;            // later files' rows are dropped
static const size_t kSrcMapNameMax = 48;            // a file's name: its last path part, cut to 47 bytes

struct WasmSrcMap {
  uint32_t n;
  int nsrc;
  uint64_t* rows;   // (offset << 32) | (file << 24) | line (0-based), sorted
  char src[kSrcMapMaxSources][kSrcMapNameMax];
};

static void wm_srcmap_free(WasmSrcMap* m) {
  if (!m) return;
  free(m->rows);
  free(m);
}

// --- a minimal JSON walk (the map's top-level object: "sources" and "mappings"; every other key skipped) ---------
static const char* sm_ws(const char* p, const char* e) {
  while (p < e && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')) p++;
  return p;
}
// A string at p ('"'): its text (escapes as their character, \u.... as '?') into out (n bytes, cut); the position
// after it, or null when it doesn't end
static const char* sm_str(const char* p, const char* e, char* out, size_t n) {
  if (p >= e || *p != '"') return nullptr;
  size_t k = 0;
  for (p++; p < e; p++) {
    char c = *p;
    if (c == '"') {
      if (n) out[k < n ? k : n - 1] = 0;
      return p + 1;
    }
    if (c == '\\') {
      if (++p >= e) return nullptr;
      c = *p;
      if (c == 'u') {
        if (e - p < 5) return nullptr;
        p += 4;
        c = '?';
      } else if (c == 'n' || c == 't' || c == 'r' || c == 'b' || c == 'f') {
        c = ' ';
      }
    }
    if (n && k + 1 < n) out[k++] = c;
  }
  return nullptr;
}
// Skips one value (string, number, literal, object or array, nested to 64); the position after it, or null
static const char* sm_skip(const char* p, const char* e) {
  p = sm_ws(p, e);
  if (p >= e) return nullptr;
  if (*p == '"') return sm_str(p, e, nullptr, 0);
  if (*p == '{' || *p == '[') {
    int depth = 0;
    while (p < e) {
      if (*p == '"') {
        p = sm_str(p, e, nullptr, 0);
        if (!p) return nullptr;
        continue;
      }
      if (*p == '{' || *p == '[') {
        if (++depth > 64) return nullptr;
      } else if (*p == '}' || *p == ']') {
        if (--depth == 0) return p + 1;
      }
      p++;
    }
    return nullptr;
  }
  while (p < e && *p != ',' && *p != '}' && *p != ']' && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n') p++;
  return p;
}

static int sm_b64(char c) {
  if (c >= 'A' && c <= 'Z') return c - 'A';
  if (c >= 'a' && c <= 'z') return c - 'a' + 26;
  if (c >= '0' && c <= '9') return c - '0' + 52;
  if (c == '+') return 62;
  if (c == '/') return 63;
  return -1;
}
// One base64 VLQ value at *p; false when malformed
static bool sm_vlq(const char*& p, const char* e, int64_t* out) {
  uint64_t v = 0;
  int shift = 0;
  while (p < e) {
    int d = sm_b64(*p++);
    if (d < 0 || shift > 35) return false;
    v |= (uint64_t)(d & 31) << shift;
    shift += 5;
    if (!(d & 32)) {
      int64_t m = (int64_t)(v >> 1);
      *out = (v & 1) ? -m : m;
      return true;
    }
  }
  return false;
}

// Reads a source map (bytes, len); null with why (n bytes) when it isn't one this reads
static WasmSrcMap* wm_srcmap_parse(const char* s, size_t len, char* why, size_t whyn) {
  const char* e = s + len;
  const char* p = sm_ws(s, e);
  const char* ms = nullptr;
  const char* me = nullptr;
  WasmSrcMap* m = (WasmSrcMap*)calloc(1, sizeof(WasmSrcMap));
  if (!m) {
    snprintf(why, whyn, "no memory");
    return nullptr;
  }
  bool ok = p < e && *p == '{';
  if (ok) p++;
  char key[32];
  while (ok) {
    p = sm_ws(p, e);
    if (p < e && *p == '}') break;
    if (!(p = sm_str(p, e, key, sizeof key))) { ok = false; break; }
    p = sm_ws(p, e);
    if (p >= e || *p != ':') { ok = false; break; }
    p = sm_ws(p + 1, e);
    if (!strcmp(key, "sources")) {
      if (p >= e || *p != '[') { ok = false; break; }
      p = sm_ws(p + 1, e);
      while (ok && p < e && *p != ']') {
        char full[512];
        const char* q = nullptr;
        if (*p == '"') {
          q = sm_str(p, e, full, sizeof full);
        } else if (e - p >= 4 && !memcmp(p, "null", 4)) {   // (an unnamed file)
          q = p + 4;
          snprintf(full, sizeof full, "?");
        }
        if (!q) { ok = false; break; }   // (anything else: not a source map this reads; never a loop on the spot)
        if (m->nsrc < kSrcMapMaxSources) {   // (its last path part)
          const char* b = full;
          for (const char* c = full; *c; c++)
            if (*c == '/' || *c == '\\') b = c + 1;
          snprintf(m->src[m->nsrc], kSrcMapNameMax, "%s", *b ? b : "?");
        }
        m->nsrc++;
        p = sm_ws(q, e);
        if (p < e && *p == ',') p = sm_ws(p + 1, e);
      }
      if (!ok || p >= e) { ok = false; break; }
      p++;
    } else if (!strcmp(key, "mappings")) {
      if (p >= e || *p != '"') { ok = false; break; }
      ms = p + 1;
      const char* q = sm_str(p, e, nullptr, 0);
      if (!q) { ok = false; break; }
      me = q - 1;
      p = q;
    } else if (!(p = sm_skip(p, e))) {
      ok = false;
      break;
    }
    p = sm_ws(p, e);
    if (p < e && *p == ',') p++;
    else if (p < e && *p == '}') break;
    else { ok = false; break; }
  }
  if (!ok || !ms) {
    snprintf(why, whyn, ok ? "no \"mappings\"" : "not JSON this reads");
    wm_srcmap_free(m);
    return nullptr;
  }
  if (m->nsrc > kSrcMapMaxSources) m->nsrc = kSrcMapMaxSources;
  // the mappings: generated line 0 only (a wasm map's one line), columns being file offsets
  m->rows = (uint64_t*)malloc(sizeof(uint64_t) * kSrcMapMaxEntries);
  if (!m->rows) {
    snprintf(why, whyn, "no memory");
    wm_srcmap_free(m);
    return nullptr;
  }
  int64_t col = 0, src = 0, line = 0;   // (the source column, the 4th field, isn't kept)
  bool sorted = true;
  uint64_t last = 0;
  bool have_last = false;
  for (const char* q = ms; q < me && *q != ';';) {
    if (*q == ',') {
      q++;
      continue;
    }
    int64_t f[5];
    int nf = 0;
    while (q < me && *q != ',' && *q != ';') {
      if (nf >= 5 || !sm_vlq(q, me, &f[nf])) {
        snprintf(why, whyn, "bad \"mappings\" text");
        wm_srcmap_free(m);
        return nullptr;
      }
      nf++;
    }
    if (nf == 0) continue;
    col += f[0];
    if (nf >= 4) {
      src += f[1];
      line += f[2];
      if (col >= 0 && col <= 0xFFFFFFFFll && src >= 0 && src < m->nsrc && line >= 0 && line < (1 << 24) &&
          m->n < kSrcMapMaxEntries) {
        uint64_t sl = ((uint64_t)src << 24) | (uint64_t)line;
        uint64_t row = ((uint64_t)col << 32) | sl;
        if (!(have_last && (last & 0xFFFFFFFFu) == sl && (last >> 32) <= (uint64_t)col)) {   // (a run of one line: kept once)
          if (have_last && row < last) sorted = false;
          m->rows[m->n++] = row;
          last = row;
          have_last = true;
        }
      }
    }
  }
  if (!sorted) std::sort(m->rows, m->rows + m->n);
  if (!m->n) {
    snprintf(why, whyn, "no rows on its first line");
    wm_srcmap_free(m);
    return nullptr;
  }
  return m;
}

// The file and line (1-based) of a file offset: the last row at or before it; false when none
static bool wm_srcmap_find(const WasmSrcMap* m, uint32_t off, const char** file, uint32_t* line) {
  if (!m || !m->n) return false;
  uint64_t key = ((uint64_t)off << 32) | 0xFFFFFFFFu;
  const uint64_t* it = std::upper_bound(m->rows, m->rows + m->n, key);
  if (it == m->rows) return false;
  uint64_t r = it[-1];
  int src = (int)((r >> 24) & 0xFF);
  if (src >= m->nsrc) return false;
  *file = m->src[src];
  *line = (uint32_t)(r & 0xFFFFFF) + 1;
  return true;
}

// The last trap's traceback (wasm3's frames, innermost first) into out (room bytes, NUL kept): the bytes written,
// 0 when there are no frames. Plain C: wasm3's frame list and the name section's strings are only read.
static size_t wm_traceback(IM3Runtime rt, IM3Module module, const WasmSrcMap* map, char* out, size_t room) {
  if (!room) return 0;
  out[0] = 0;
  IM3BacktraceInfo bt = rt ? m3_GetBacktrace(rt) : nullptr;
  if (!bt || !bt->frames) return 0;
  size_t k = 0;
  uint32_t shown = 0, more = 0;
  // (a frame wasm3 had no memory for ends the list: lastFrame then reads M3_BACKTRACE_TRUNCATED, the list itself
  //  still ends in null)
  for (IM3BacktraceFrame fr = bt->frames; fr && fr != M3_BACKTRACE_TRUNCATED; fr = fr->next) {
    if (shown >= (uint32_t)kWasmTraceFrames) {
      if (more < 0xFFFFFFF) more++;
      if (fr == bt->lastFrame) break;
      continue;
    }
    uint32_t idx = 0;
    IM3Function f = bh_wasm_function_at(module, fr->moduleOffset, &idx);
    const char* name = f ? m3_GetFunctionName(f) : nullptr;
    char fname[64];
    if (!f) snprintf(fname, sizeof fname, "?");
    else if (!name || !*name || !strcmp(name, "<unnamed>")) snprintf(fname, sizeof fname, "func[%u]", idx);
    else snprintf(fname, sizeof fname, "%.63s", name);
    for (char* c = fname; *c; c++)
      if ((unsigned char)*c < 0x20) *c = '?';
    char where[80] = "";
    const char* file = nullptr;
    uint32_t line = 0;
    if (wm_srcmap_find(map, fr->moduleOffset, &file, &line)) snprintf(where, sizeof where, " %s:%u", file, line);
    char ln[200];
    int n = f ? snprintf(ln, sizeof ln, "  at %s [func %u] @0x%x%s\n", fname, idx, fr->moduleOffset, where)
              : fr->moduleOffset == 0 ? snprintf(ln, sizeof ln, "  at a hod import (the trap above)\n")   // (its stub)
                                      : snprintf(ln, sizeof ln, "  at ? @0x%x%s\n", fr->moduleOffset, where);
    if (n <= 0) break;
    size_t len = (size_t)n < sizeof ln ? (size_t)n : sizeof ln - 1;
    if (k + len + 1 > room) break;
    memcpy(out + k, ln, len);
    k += len;
    out[k] = 0;
    shown++;
    if (fr == bt->lastFrame) break;
  }
  if (more) {
    char ln[64];
    int n = snprintf(ln, sizeof ln, "  ... (%u more frames)\n", more);
    if (n > 0 && k + (size_t)n + 1 <= room) {
      memcpy(out + k, ln, (size_t)n);
      k += (size_t)n;
      out[k] = 0;
    }
  }
  if (k && out[k - 1] == '\n') out[--k] = 0;   // (mod_log ends the line)
  return k;
}

}  // namespace bh
