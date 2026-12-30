// bh_fields.h: field lines (spec v0.30 B) and template field names for reads (D). Pure parsing over the generated
// tables of bh_enemy_templates.h (namespace bhtmpl): no guest memory here. The proxy applies the lines (features.h
// behaviour_apply_fields, the only writer) and reads the fields (behaviour_tmpl_field_read).
// The grammar and refusals are gen_enemy_templates.py's parse_line / resolve / parse_value, line for line, so a
// template's own lines and a mod's lines mean the same; the Mod Loader validates with the same rules against
// tools/enemyhost/catalogue.json.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "bh_enemy_templates.h"

namespace bh {

using FieldLine = bhtmpl::FieldLineGen;   // (spec B's FieldLine: moment, side, field, first, last, op, src, nvals, vals)
#ifdef HOD_FORK_HOST
static const int kMaxFieldLines = INT32_MAX;   // per declaration
#else
static const int kMaxFieldLines = bhtmpl::kMaxLines;   // (32)
#endif
// Reads of catalogued fields go through the engine's field codes (bh_game.h game_enemy_field / game_shot_field):
// code = kTmplFieldCode + row * 64 + element, row a kFields row naming the field (its first row of that name: the
// proxy finds the declaration's own field of that name) or kNumFields + a kSigns row; element 0-63
static const int kTmplFieldCode = 0x1000;

// The kFields row of a field named name (n bytes) in template tmpl's table (the kind's base catalogue, then the
// template's own fields; tmpl 0: the base only), or -1
static inline int field_row_in(int tmpl, int base, const char* name, size_t n) {
  for (int pass = 0; pass < 2; pass++) {
    int t = pass ? tmpl : base;
    if (pass && (t <= bhtmpl::kBaseShot || t >= bhtmpl::kNumTemplates)) break;
    const bhtmpl::EnemyTemplateGen& T = bhtmpl::kTemplates[t];
    for (int i = T.first_field; i < T.first_field + T.nfields; i++)
      if (strlen(bhtmpl::kFields[i].name) == n && !memcmp(bhtmpl::kFields[i].name, name, n)) return i;
  }
  return -1;
}
static inline bool field_is_base(int row) {
  const bhtmpl::EnemyTemplateGen& E = bhtmpl::kTemplates[bhtmpl::kBaseEnemy];
  const bhtmpl::EnemyTemplateGen& S = bhtmpl::kTemplates[bhtmpl::kBaseShot];
  return (row >= E.first_field && row < E.first_field + E.nfields) || (row >= S.first_field && row < S.first_field + S.nfields);
}
static inline bool field_word(const char* s, size_t n) {   // [a-z][a-z0-9_]*
  if (!n || !(s[0] >= 'a' && s[0] <= 'z')) return false;
  for (size_t i = 1; i < n; i++)
    if (!((s[i] >= 'a' && s[i] <= 'z') || (s[i] >= '0' && s[i] <= '9') || s[i] == '_')) return false;
  return true;
}
// A decimal index of 1-3 digits at s (n bytes): its value, or -1
static inline int field_index(const char* s, size_t n) {
  if (n < 1 || n > 3) return -1;
  int v = 0;
  for (size_t i = 0; i < n; i++) {
    if (s[i] < '0' || s[i] > '9') return -1;
    v = v * 10 + (s[i] - '0');
  }
  return v;
}
// The parts of a field name: key (the catalogue's name: x, x.y or a.f for an array element) and the index range.
// Forms: x, x.y, x[k], x.y[k], a[i].f, a[i..j].f (ranges: allow_range). has_index: an index or range was written.
struct FieldName {
  char key[64];
  int first, last;
  bool has_index, array_form;
};
static inline bool field_name_split(const char* s, size_t n, bool allow_range, FieldName* out) {
  memset(out, 0, sizeof *out);
  if (n == 0 || n >= sizeof out->key) return false;
  const char* lb = (const char*)memchr(s, '[', n);
  if (!lb) {   // x or x.y
    const char* dot = (const char*)memchr(s, '.', n);
    if (dot ? !(field_word(s, (size_t)(dot - s)) && field_word(dot + 1, n - (size_t)(dot - s) - 1)) : !field_word(s, n)) return false;
    memcpy(out->key, s, n);
    return true;
  }
  const char* rb = (const char*)memchr(lb, ']', n - (size_t)(lb - s));
  if (!rb) return false;
  const char* in = lb + 1;
  size_t inn = (size_t)(rb - in);
  const char* dd = nullptr;
  for (size_t i = 0; i + 1 < inn; i++)
    if (in[i] == '.' && in[i + 1] == '.') dd = in + i;
  int a, b;
  if (dd) {
    if (!allow_range) return false;
    a = field_index(in, (size_t)(dd - in));
    b = field_index(dd + 2, inn - (size_t)(dd - in) - 2);
  } else {
    a = b = field_index(in, inn);
  }
  if (a < 0 || b < 0) return false;
  size_t head = (size_t)(lb - s), tail = n - (size_t)(rb - s) - 1;
  if (tail) {   // a[i].f / a[i..j].f
    if (rb[1] != '.' || !field_word(s, head) || !field_word(rb + 2, tail - 1)) return false;
    snprintf(out->key, sizeof out->key, "%.*s.%.*s", (int)head, s, (int)(tail - 1), rb + 2);
    out->array_form = true;
  } else {      // x[k] / x.y[k]
    if (dd) return false;
    const char* dot = (const char*)memchr(s, '.', head);
    if (dot ? !(field_word(s, (size_t)(dot - s)) && field_word(dot + 1, head - (size_t)(dot - s) - 1)) : !field_word(s, head)) return false;
    memcpy(out->key, s, head);
  }
  out->first = a, out->last = b, out->has_index = true;
  return true;
}
// gen_enemy_templates.py resolve(): name -> the kFields row and the element / array index range, in template tmpl's
// table (base: the kind's base catalogue row). why: the refusal.
static inline bool field_resolve(int tmpl, int base, const char* name, int* row, int* first, int* last, char* why, size_t whyn) {
  FieldName fn;
  size_t n = strlen(name);
  if (!field_name_split(name, n, true, &fn)) return snprintf(why, whyn, "field %s: not a field name", name), false;
  int r = field_row_in(tmpl, base, fn.key, strlen(fn.key));
  if (r < 0) {   // (another template's field, or one only a template has while none is named)
    bool other = false;
    for (int t = bhtmpl::kBaseShot + 1; t < bhtmpl::kNumTemplates && !other; t++)
      other = bhtmpl::kTemplates[t].kind == bhtmpl::kTemplates[base].kind + 2 && field_row_in(t, base, fn.key, strlen(fn.key)) >= 0;
    if (other && !tmpl) return snprintf(why, whyn, "field %s needs option template", fn.key), false;
    if (other) return snprintf(why, whyn, "field %s is not a field of template %s", fn.key, bhtmpl::kTemplates[tmpl].name), false;
    return snprintf(why, whyn, "unknown field %s", fn.key), false;
  }
  const bhtmpl::EnemyFieldGen& f = bhtmpl::kFields[r];
  if (fn.array_form) {
    if (!f.array_count) return snprintf(why, whyn, "no array field %s", fn.key), false;
    if (!(fn.first <= fn.last && fn.last < f.array_count))
      return snprintf(why, whyn, "field %s: index out of 0..%d", name, f.array_count - 1), false;
  } else {
    if (f.array_count) return snprintf(why, whyn, "field %s is an array field: name an element, a[i].f", name), false;
    if (fn.has_index) {
      if (f.count == 1 || fn.first >= f.count) return snprintf(why, whyn, "field %s: no element %d", fn.key, fn.first), false;
    } else {
      fn.first = 0, fn.last = f.count - 1;
    }
  }
  *row = r, *first = fn.first, *last = fn.last;
  return true;
}
// gen_enemy_templates.py parse_value(): one value of type ty (FT_*). why: the refusal.
static inline bool field_value(const char* s, uint8_t ty, double* out, char* why, size_t whyn) {
  if (ty == bhtmpl::FT_F32) {
    for (const char* q = s; *q; q++)   // (Python's float(): no hex floats, no spaces)
      if (!strchr("0123456789+-.eE", *q)) return snprintf(why, whyn, "'%s' is not a number", s), false;
    char* end = nullptr;
    double v = strtod(s, &end);
    if (!*s || !end || *end) return snprintf(why, whyn, "'%s' is not a number", s), false;
    if (v != v || std::fabs(v) > 3.4e38) return snprintf(why, whyn, "'%s' is out of range", s), false;
    return *out = v, true;
  }
  const char* p = s;
  bool neg = *p == '-';
  if (neg) p++;
  bool hex = p[0] == '0' && p[1] == 'x';
  const char* d = hex ? p + 2 : p;
  size_t nd = strlen(d);
  bool ok = nd >= 1 && nd <= 16;
  for (size_t i = 0; ok && i < nd; i++)
    ok = (d[i] >= '0' && d[i] <= '9') || (hex && ((d[i] >= 'a' && d[i] <= 'f') || (d[i] >= 'A' && d[i] <= 'F')));
  if (ok && !hex && nd > 1 && d[0] == '0') ok = false;   // (no leading zero, as the Mod Loader: is 010 eight or ten?)
  if (!ok) return snprintf(why, whyn, "'%s' is not an integer", s), false;
  unsigned long long u = strtoull(d, nullptr, hex ? 16 : 10);
  if (u > 0xFFFFFFFFull) return snprintf(why, whyn, "%s does not fit %s", s, "its type"), false;
  long long v = neg ? -(long long)u : (long long)u;
  static const long long lo[] = {0, -0x80, 0, -0x8000, 0, -0x80000000ll}, hi[] = {0xFF, 0x7F, 0xFFFF, 0x7FFF, 0xFFFFFFFFll, 0x7FFFFFFF};
  static const char* const tn[] = {"u8", "i8", "u16", "i16", "u32", "i32"};
  if (ty > bhtmpl::FT_I32 || v < lo[ty] || v > hi[ty]) return snprintf(why, whyn, "%s does not fit %s", s, ty <= bhtmpl::FT_I32 ? tn[ty] : "?"), false;
  return *out = (double)v, true;
}
// gen_enemy_templates.py parse_line(): one field line of a declaration of template tmpl (0 none) into *out:
// "<moment>[:before|:after] <name> <op> [<value>]" (recipe: without the moment). Enemy lines only (base: the enemy
// catalogue). why: the refusal.
static inline bool field_line_parse(FieldLine* out, int tmpl, int base, const char* text, bool recipe, char* why, size_t whyn) {
  memset(out, 0, sizeof *out);
  out->src = 0xFFFF;
  char buf[192];
  if (strlen(text) >= sizeof buf) return snprintf(why, whyn, "field line too long"), false;
  strcpy(buf, text);
  char* parts[8];
  int np = 0;
  for (char* t = buf; *t;) {   // (split on spaces and tabs, in place)
    while (*t == ' ' || *t == '\t') *t++ = 0;
    if (!*t) break;
    if (np == 8) return snprintf(why, whyn, "field: <moment> <name> <op> [<value>]"), false;
    parts[np++] = t;
    while (*t && *t != ' ' && *t != '\t') t++;
  }
  int at = 0;
  out->moment = bhtmpl::FM_RECIPE;
  if (!recipe) {
    if (!np) return snprintf(why, whyn, "field: an empty line"), false;
    char* mo = parts[at++];
    char* colon = strchr(mo, ':');
    if (colon) *colon = 0;
    int m = -1;
    for (int i = 0; i < bhtmpl::FM_COUNT; i++)
      if (!strcmp(mo, bhtmpl::kMomentNames[i])) m = i;
    if (m < 0) return snprintf(why, whyn, "field: moment '%s' (setup, activate, died, death_start, death_beside, after_think)", mo), false;
    out->moment = (uint8_t)m;
    if (colon) {
      if (m != bhtmpl::FM_DIED && m != bhtmpl::FM_DEATH_BESIDE) return snprintf(why, whyn, "field: moment %s takes no :before/:after", mo), false;
      if (!strcmp(colon + 1, "before")) out->side = bhtmpl::FS_BEFORE;
      else if (!strcmp(colon + 1, "after")) out->side = bhtmpl::FS_AFTER;
      else return snprintf(why, whyn, "field: suffix '%s' (:before or :after)", colon + 1), false;
    }
  }
  if (np - at < 2) return snprintf(why, whyn, "field: <name> <op> [<value>]"), false;
  const char* name = parts[at];
  const char* op = parts[at + 1];
  char** rest = parts + at + 2;
  int nrest = np - at - 2;
  int o = -1;
  for (int i = 0; i < 4; i++)
    if (!strcmp(op, bhtmpl::kOpNames[i])) o = i;
  if (o < 0) return snprintf(why, whyn, "field: op '%s' (set, or, clear, copy)", op), false;
  out->op = (uint8_t)o;
  int row, first, last;
  if (!field_resolve(tmpl, base, name, &row, &first, &last, why, whyn)) return false;
  const bhtmpl::EnemyFieldGen& f = bhtmpl::kFields[row];
  out->field = (uint16_t)row, out->first = (uint8_t)first, out->last = (uint8_t)last;
  uint8_t ty = f.type;
  if (o == bhtmpl::FOP_COPY) {
    if (nrest < 1 || nrest > 2) return snprintf(why, whyn, "field: copy <name> [k]"), false;
    int sr, sf, sl;
    if (!field_resolve(tmpl, base, rest[0], &sr, &sf, &sl, why, whyn)) return false;
    const bhtmpl::EnemyFieldGen& s = bhtmpl::kFields[sr];
    if (s.type != ty || (sl - sf) != (last - first) || s.array_count || f.array_count)
      return snprintf(why, whyn, "field: copy %s from %s: not the same type and count", name, rest[0]), false;
    if (sf != 0 || sl != s.count - 1 || first != 0 || last != f.count - 1) return snprintf(why, whyn, "field: copy names whole fields"), false;
    out->src = (uint16_t)sr;
    if (nrest == 2) {
      if (f.count != 1) return snprintf(why, whyn, "field: copy ... k is for scalars"), false;
      if (!recipe && (out->moment == bhtmpl::FM_SETUP || out->moment == bhtmpl::FM_ACTIVATE))
        return snprintf(why, whyn, "field: copy ... k is refused at setup and activate (they run twice)"), false;
      if (!field_value(rest[1], ty == bhtmpl::FT_F32 ? bhtmpl::FT_F32 : bhtmpl::FT_I32, &out->vals[0], why, whyn)) return false;
      out->nvals = 1;
    }
    return true;
  }
  if (nrest != 1) return snprintf(why, whyn, "field: %s takes one value", op), false;
  if ((o == bhtmpl::FOP_OR || o == bhtmpl::FOP_CLEAR) && ty == bhtmpl::FT_F32)
    return snprintf(why, whyn, "field: %s is for integer fields", op), false;
  char* v = rest[0];
  if (v[0] == '[') {
    size_t vn = strlen(v);
    if (v[vn - 1] != ']' || f.array_count || first != 0 || last != f.count - 1 || f.count == 1)
      return snprintf(why, whyn, "field: a list of values is for a whole run"), false;
    v[vn - 1] = 0;
    int k = 0;
    for (char* item = v + 1;; k++) {
      char* comma = strchr(item, ',');
      if (comma) *comma = 0;
      if (k >= f.count) return snprintf(why, whyn, "field: more values than a run of %d", f.count), false;
      if (!field_value(item, ty, &out->vals[k], why, whyn)) return false;
      if (!comma) break;
      item = comma + 1;
    }
    if (k + 1 != f.count) return snprintf(why, whyn, "field: %d values for a run of %d", k + 1, f.count), false;
    out->nvals = (uint8_t)f.count;
    return true;
  }
  if (!field_value(v, ty, &out->vals[0], why, whyn)) return false;
  out->nvals = 1;
  return true;
}

// Reads (spec D): the engine field code of a catalogued name of an enemy (shot: a shot) template or base, or -1.
// Forms: x, x.y, x[k], x.y[k], a[i].f (no ranges); a sign name (kSigns). *type: 2 integer, 0 number.
static inline int tmpl_field_code(const char* name, size_t n, bool shot, uint8_t* type) {
  FieldName fn;
  if (!field_name_split(name, n, false, &fn)) return -1;
  size_t kn = strlen(fn.key);
  uint8_t base_kind = shot ? bhtmpl::TK_BASE_SHOT : bhtmpl::TK_BASE_ENEMY, kind = shot ? bhtmpl::TK_SHOT : bhtmpl::TK_ENEMY;
  if (!fn.has_index)
    for (int i = 0; i < bhtmpl::kNumSigns; i++)
      if (strlen(bhtmpl::kSigns[i].name) == kn && !memcmp(bhtmpl::kSigns[i].name, fn.key, kn) &&
          bhtmpl::kTemplates[bhtmpl::kSigns[i].tmpl].kind == kind) {
        *type = 2;
        return kTmplFieldCode + (bhtmpl::kNumFields + i) * 64;
      }
  for (int t = 0; t < bhtmpl::kNumTemplates; t++) {
    const bhtmpl::EnemyTemplateGen& T = bhtmpl::kTemplates[t];
    if (T.kind != base_kind && T.kind != kind) continue;
    for (int i = T.first_field; i < T.first_field + T.nfields; i++) {
      const bhtmpl::EnemyFieldGen& f = bhtmpl::kFields[i];
      if (strlen(f.name) != kn || memcmp(f.name, fn.key, kn)) continue;
      if (fn.array_form != (f.array_count > 0)) return -1;
      int lim = f.array_count ? f.array_count : f.count;
      if (fn.has_index && (fn.first >= lim || fn.first > 63 || (!f.array_count && f.count == 1))) return -1;
      int first_row = i;   // (the first row of this name: the proxy finds the declaration's own field by name)
      for (int j = 0; j < i; j++)
        if (!strcmp(bhtmpl::kFields[j].name, f.name)) {
          first_row = j;
          break;
        }
      *type = f.type == bhtmpl::FT_F32 ? 0 : 2;
      return kTmplFieldCode + first_row * 64 + (fn.has_index ? fn.first : 0);
    }
  }
  return -1;
}
static inline bool tmpl_field_code_ok(int code) {
  return code >= kTmplFieldCode && code < kTmplFieldCode + (bhtmpl::kNumFields + bhtmpl::kNumSigns) * 64;
}

}  // namespace bh
