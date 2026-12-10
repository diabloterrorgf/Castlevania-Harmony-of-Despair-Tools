// bh_enemies.h: the enemies the behaviour mods declare (spec §9; plan docs/research/behaviour_api/
// COTM_ENEMIES_BEHAVIOUR_PLAN.md part A). A mod's enemy is a clone of a DLC enemy module at a clone slot (1 MB at
// 0x86000000..0x87F00000 or 0x89F00000..0x8BE00000: modlines.h clone_slot_ok); its manifest line `enemy <id> <slot hex> beside|instead` ties the slot to the mod. The
// proxy's stand-in hook (features.h, 82250B78) gives each new module object of a declared slot a vtable copy whose
// think slot runs the declaring mod's `think` handlers (bh_events.h ev_enemy_think).
// Parts B + F: `option <enemy id> <name> [value]` lines name the template and the generic options (EnemyOptions;
// spec v0.30: `field` lines, never raw pokes); the death sequence (bh_events.h ev_enemy_dying) and the hit absorb are read by the proxy's thunks.
// Parts C + D: `preload <enemy id> <category> <shot id>` lines (the stand-in hook asks the game to preload those shots
// right after the enemy is made); `shot <id> <slot hex> beside|instead` lines declare a mod's DLL shot module clones,
// whose module objects get a vtable copy with the shot think (s9) as the enemies get theirs (bh_events.h
// ev_shot_think); enemies and shots share the table, the slot space and the per-mod count.
// The table is filled at load, on the boot thread, before any hook can run, and is read-only afterwards (no lock).
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "bh_fields.h"

namespace bh {

static const int kMaxEnemiesPerMod = 16;
static const int kMaxEnemyDecls = 48;   // (the proxy keeps one vtable copy each: enemies 1236 bytes in one 64 KB block, shots up to 1536 in two)
static const uint32_t kEnemySlotSize = 0x100000u;   // (the 64 slots: enemy_slot_ok, the same rule as modlines.h's)
static const int kMaxDeathTicks = 1800;   // (a death sequence: 30 s at 60 fps; Cerberus's is 450)

// Templates (spec v0.30 A): the DLC module classes a clone may be made from are the generated table
// bh_enemy_templates.h (bhtmpl::kTemplates, from tools/enemyhost/templates/*.json): the think (s7, or s9 for a shot)
// and its 8 code words, checked in the clone when its vtable copy is made (a mismatch: the template's field lines,
// recipes and reads are off for that declaration, logged once), the hit flag, the allocator globals, the sprite
// pointer, a shot's "end now" slot and recipes. `option template <name>` names a row (an enemy line: kind enemy; a
// shot line: kind shot).
// Options left (generic): template, bank, own_shots_only. The per-enemy writes are field lines (spec v0.30 B):
// `field <enemy id> <moment>[:before|:after] <name> <op> [<value>]`, applied by the proxy's apply_fields at their
// moment (features.h). The five option names of CotM part F refuse ("use field lines").
enum EnemyOptionBit : uint16_t {
  EOPT_BANK = 32,               // vtable s103 answers the sound bank's name
  EOPT_OWN_SHOTS_ONLY = 64,     // (part E, B1) while a death sequence runs with the template beside: the module's shot
                                //  requests are cut to those its preload lines name, after the template's think
};
struct EnemyOptions {
  uint8_t tmpl;          // a bhtmpl::kTemplates row (>= 2), 0 none
  uint16_t opts;         // EnemyOptionBit
  char bank[32];
  // (shot lines, WASM_LOADTIME_COMPILE.md 15.4: `option <shot id> path <pure id>` names the mod's shot_path function;
  //  `option <shot id> path_args <p0>,<p1>,<p2>` its constants (0,0,0 without); path_fn: its index among the mod's
  //  pure lines, set by the manifest's check)
  char path[41];
  int8_t path_fn;
  bool has_args;
  double path_args[3];
};

static const int kMaxPreloads = 4;   // per enemy
static const uint32_t kMaxShotCategory = 11, kMaxShotId = 0xFFFF;
struct ShotPreload {
  uint32_t category, id;
};
struct EnemyDecl {
  char id[41];
  uint16_t mod;     // the declaring mod's load index
  uint32_t slot;    // the clone's image base
  bool instead;     // the template's think doesn't run while the enemy lives (else: beside, after it)
  bool shot;        // a shot line (a DLL shot module clone: its think is the update, s9), not an enemy line
  EnemyOptions o;
  int npreload;     // the enemy's preload lines (part C)
  ShotPreload preload[kMaxPreloads];
  int nfields;      // its field lines (spec v0.30 B), in markup order
  FieldLine fields[kMaxFieldLines];
};

// One option line's name and value ("" when none) into o (shot: the line names a shot line's id). why: the refusal.
static inline bool enemy_option_parse(EnemyOptions* o, const char* name, const char* value, char* why, size_t whyn,
                                      bool shot = false) {
  static const char* const kRemoved[] = {"poison_touch", "floor_walker", "no_collision_dying", "hide_layers", "no_corpses"};
  for (const char* r : kRemoved)
    if (!strcmp(name, r)) return snprintf(why, whyn, "option %s: use field lines (spec v0.30)", name), false;
  if (!strcmp(name, "path") || !strcmp(name, "path_args")) {   // (a shot's shot_path function, 15.4)
    if (!shot) return snprintf(why, whyn, "option %s is for shot lines", name), false;
    if (name[4] == 0) {
      size_t n = strlen(value);
      bool ok = n >= 1 && n < sizeof o->path;
      for (size_t i = 0; ok && i < n; i++) {
        char c = value[i];
        ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-';
      }
      if (!ok) return snprintf(why, whyn, "option path: a pure function's id"), false;
      if (o->path[0]) return snprintf(why, whyn, "option path given twice"), false;
      memcpy(o->path, value, n + 1);
      o->path_fn = -1;
      return true;
    }
    if (o->has_args) return snprintf(why, whyn, "option path_args given twice"), false;
    const char* p = value;
    for (int i = 0; i < 3; i++) {
      char* e = nullptr;
      double v = strtod(p, &e);
      bool ok = e != p && v == v && v >= -1e9 && v <= 1e9 && *e == (i < 2 ? ',' : 0);
      if (!ok) return snprintf(why, whyn, "option path_args: three numbers <p0>,<p1>,<p2> (each within 1e9)"), false;
      o->path_args[i] = v;
      p = e + 1;
    }
    o->has_args = true;
    return true;
  }
  if (shot && strcmp(name, "template"))
    return snprintf(why, whyn, "option %s: shots take only option template (and path, path_args)", name), false;
  auto flag = [&](uint16_t bit) {
    if (*value) return snprintf(why, whyn, "option %s takes no value", name), false;
    if (o->opts & bit) return snprintf(why, whyn, "option %s given twice", name), false;
    o->opts |= bit;
    return true;
  };
  if (!strcmp(name, "template")) {
    if (o->tmpl) return snprintf(why, whyn, "option template given twice"), false;
    uint8_t want = shot ? bhtmpl::TK_SHOT : bhtmpl::TK_ENEMY;
    for (int t = bhtmpl::kBaseShot + 1; t < bhtmpl::kNumTemplates; t++)
      if (bhtmpl::kTemplates[t].kind == want && !strcmp(value, bhtmpl::kTemplates[t].name)) return o->tmpl = (uint8_t)t, true;
    int m = snprintf(why, whyn, "option template: one of");
    for (int t = bhtmpl::kBaseShot + 1; t < bhtmpl::kNumTemplates && m > 0 && (size_t)m < whyn; t++)
      if (bhtmpl::kTemplates[t].kind == want) m += snprintf(why + m, whyn - (size_t)m, " %s", bhtmpl::kTemplates[t].name);
    return false;
  }
  if (!strcmp(name, "own_shots_only")) return flag(EOPT_OWN_SHOTS_ONLY);
  if (!strcmp(name, "bank")) {
    size_t n = strlen(value);
    bool ok = n >= 1 && n < sizeof o->bank;
    for (size_t i = 0; ok && i < n; i++) {
      char c = value[i];
      ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_';
    }
    if (!ok) return snprintf(why, whyn, "option bank: a name of 1-31 letters, digits or _"), false;
    if (o->opts & EOPT_BANK) return snprintf(why, whyn, "option bank given twice"), false;
    o->opts |= EOPT_BANK;
    memcpy(o->bank, value, n + 1);
    return true;
  }
  return snprintf(why, whyn, "unknown option %s", name), false;
}
// An enemy's options taken together. why: the refusal.
static inline bool enemy_options_check(const EnemyOptions& o, char* why, size_t whyn) {
  if (o.tmpl && bhtmpl::kTemplates[o.tmpl].kind == bhtmpl::TK_SHOT && o.opts)
    return snprintf(why, whyn, "shots take only option template"), false;
  if ((o.opts & EOPT_OWN_SHOTS_ONLY) && !o.tmpl) return snprintf(why, whyn, "option own_shots_only needs an option template"), false;
  if (o.has_args && !o.path[0]) return snprintf(why, whyn, "option path_args needs an option path"), false;
  return true;
}
// One field line's tail ("<moment>[:side] <name> <op> [<value>]") into d, after its option lines (a template field
// needs option template). why: the refusal.
static inline bool enemy_field_add(EnemyDecl* d, const char* tail, char* why, size_t whyn) {
  if (d->shot) return snprintf(why, whyn, "field lines are for enemy lines (shots: recipes and reads)"), false;
  if (d->nfields >= kMaxFieldLines) return snprintf(why, whyn, "more than %d field lines", kMaxFieldLines), false;
  if (!field_line_parse(&d->fields[d->nfields], d->o.tmpl, bhtmpl::kBaseEnemy, tail, false, why, whyn)) return false;
  d->nfields++;
  return true;
}
static EnemyDecl g_enemy_decls[kMaxEnemyDecls];
static int g_nenemy_decls;

// One of the 64 clone slots (hodlib/enemyclone.SLOTS): 0-31 at 0x86000000..0x87F00000, 32-63 at 0x89F00000..0x8BE00000
static inline bool enemy_slot_ok(uint32_t slot) {
  if (slot & (kEnemySlotSize - 1)) return false;
  return (slot >= 0x86000000u && slot <= 0x87F00000u) || (slot >= 0x89F00000u && slot <= 0x8BE00000u);
}
// One preload line's values into d (an enemy line's declaration). why: the refusal.
static inline bool enemy_preload_parse(EnemyDecl* d, const char* category, const char* id, char* why, size_t whyn) {
  char* e1 = nullptr;
  char* e2 = nullptr;
  unsigned long c = strtoul(category, &e1, 0), i = strtoul(id, &e2, 0);
  if (!*category || !*id || *e1 || *e2 || *category == '-' || *id == '-' || c > kMaxShotCategory || i > kMaxShotId)
    return snprintf(why, whyn, "preload: <enemy id> <category 0-11> <shot id 0-0xFFFF>"), false;
  if (d->shot) return snprintf(why, whyn, "preload: %s is a shot line, not an enemy line", d->id), false;
  for (int k = 0; k < d->npreload; k++)
    if (d->preload[k].category == c && d->preload[k].id == i) return snprintf(why, whyn, "preload listed twice"), false;
  if (d->npreload >= kMaxPreloads) return snprintf(why, whyn, "preload: more than %d for %s", kMaxPreloads, d->id), false;
  d->preload[d->npreload++] = {(uint32_t)c, (uint32_t)i};
  return true;
}
// The declaration whose slot holds guest address a (a module object's vtable), or -1
static inline int enemy_decl_of_addr(uint32_t a) {
  for (int i = 0; i < g_nenemy_decls; i++)
    if (a >= g_enemy_decls[i].slot && a - g_enemy_decls[i].slot < kEnemySlotSize) return i;
  return -1;
}
// The declaration of mod's enemy id (shot: of its shot id), or -1
static inline int enemy_decl_of_id(uint16_t mod, const char* id, bool shot = false) {
  for (int i = 0; i < g_nenemy_decls; i++)
    if (g_enemy_decls[i].mod == mod && g_enemy_decls[i].shot == shot && !strcmp(g_enemy_decls[i].id, id)) return i;
  return -1;
}
static inline bool enemy_mod_has_any(uint16_t mod, bool shot = false) {
  for (int i = 0; i < g_nenemy_decls; i++)
    if (g_enemy_decls[i].mod == mod && g_enemy_decls[i].shot == shot) return true;
  return false;
}

}  // namespace bh
