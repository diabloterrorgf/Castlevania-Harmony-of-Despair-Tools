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
// T-recomp-fork-nolimit-script-tables (c): the table grows (bh::Stable: its elements never move, a reader reads the
// published count, then the element); there is no count of declarations of its own. The real bound is the clone slots:
// every enemy or shot line names its own slot and no two declarations share one (bh_loader.h), so there are at most
// kEnemySlotCount (64) declarations in all and in one mod, in lines that name a slot.
// T-recomp-fork-enemy-slots step 6.2 (OpenHoD only): `enemy|shot <id> module <guest path> beside|instead` names the
// module's file instead of a slot (dll/enemy/... or dll/shot/..., lower case). Such a module may run at any guest
// address, another one at each load, so an object's module is asked for by the handle the game keeps beside it
// (g_module_of), never by its address. These lines have no bound.
// Step 6.3 (OpenHoD only): `preload <enemy id> shot <shot id>` names one of the mod's own shot lines, above or below it;
// what the game calls that shot this start (enemy_shot_key) is asked when an enemy is made, never kept. An enemy has any
// number of preload lines.
#pragma once
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "bh_fields.h"
#include "bh_grow.h"
#include "bh_stable.h"
#ifdef HOD_FORK_HOST
#include "../../../bh_values.h"   // (OpenHoD only: what the game's shot list has a shot line's module under, g_shot_of)
#endif

namespace bh {

static const uint32_t kEnemySlotSize = 0x100000u;   // (the 64 slots: enemy_slot_ok, the same rule as modlines.h's)
// The two runs of clone slots (hodlib/enemyclone.SLOTS; OpenHoD src/hod/slots.h kRun0 / kRun1, kCount 64): their first
// and last slot
static const uint32_t kEnemySlotRun0 = 0x86000000u, kEnemySlotRun0Last = 0x87F00000u;
static const uint32_t kEnemySlotRun1 = 0x89F00000u, kEnemySlotRun1Last = 0x8BE00000u;
static const int kEnemySlotCount = (int)((kEnemySlotRun0Last - kEnemySlotRun0) / kEnemySlotSize + 1 +
                                         (kEnemySlotRun1Last - kEnemySlotRun1) / kEnemySlotSize + 1);
static_assert(kEnemySlotCount == 64, "the 64 clone slots");
// (a mod's enemy and shot lines have no count of their own either: each names a slot of its own, so the slots are the
//  bound; bh_loader.h's Manifest keeps them in a list that grows)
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
                                //  requests are cut to those its preload lines name, after the template's think,
                                //  and the sprite pieces it threw are taken back
};
struct EnemyOptions {
  uint8_t tmpl;          // a bhtmpl::kTemplates row (>= 2), 0 none
  uint16_t opts;         // EnemyOptionBit
  char bank[32];
  // (shot lines, WASM_LOADTIME_COMPILE.md 15.4: `option <shot id> path <pure id>` names the mod's shot_path function;
  //  `option <shot id> path_args <p0>,<p1>,<p2>` its constants (0,0,0 without); path_fn: its index among the mod's
  //  pure lines, set by the manifest's check)
  char path[41];
  int32_t path_fn;
  bool has_args;
  double path_args[3];
};

#ifndef HOD_FORK_HOST
static const int kMaxPreloads = 4;   // per enemy (the proxy's own rule; OpenHoD has none)
#endif
static const uint32_t kMaxShotCategory = 11, kMaxShotId = 0xFFFF;   // (of a number in a line or a script: a named shot's id lies above)
// One preload line. A Manifest (bh_loader.h) has them in the file's order; g_enemy_preloads has each enemy's together.
// No pointer and no gap in it: a reload compares the bytes
struct ShotPreload {
  uint32_t category, id;   // (0, 0 where it names a shot)
  int32_t enemy;           // its enemy line's place in the Manifest
  int32_t shot;            // the shot line it names: its place in the Manifest, in g_enemy_preloads its declaration; -1: a number's
  char name[44];           // that line's id; "" for a number's
};
static_assert(sizeof(ShotPreload) == 60, "no gap");
struct EnemyDecl {
  char id[41];
  uint16_t mod;     // the declaring mod's load index
  uint32_t slot;    // the clone's image base; 0 for a module line
  char module[96];  // a module line's guest path ("dll/enemy/dll_exbat.dll"), zero filled; "" for a slot line
  bool instead;     // the template's think doesn't run while the enemy lives (else: beside, after it)
  bool shot;        // a shot line (a DLL shot module clone: its think is the update, s9), not an enemy line
  EnemyOptions o;
  int npreload;     // the enemy's preload lines (part C)
  int first_preload;   // the first one's place in g_enemy_preloads, the others follow (0 in a Manifest)
  int nfields;      // its field lines (spec v0.30 B), in markup order
  int fields_cap;
  FieldLine* fields;   // [nfields] (malloc'd and grown: the Manifest's until its declaration is made, then that one's for good)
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
  if (!array_room(d->fields, d->fields_cap, d->nfields + 1)) return snprintf(why, whyn, "no memory for its field lines"), false;
  if (!field_line_parse(&d->fields[d->nfields], d->o.tmpl, bhtmpl::kBaseEnemy, tail, false, why, whyn)) return false;
  d->nfields++;
  return true;
}
// Declarations 0 .. g_nenemy_decls - 1 (load index order). The loader writes an element, then publishes the count; a
// reader checks d < g_nenemy_decls first, then reads g_enemy_decls[d]. Tests that fill it by hand write through at().
static Stable<EnemyDecl> g_enemy_decls;
static std::atomic<int> g_nenemy_decls{0};
// The preload lines of all declarations: written before their declaration is published, then only read (enemy_preload)
static Stable<ShotPreload> g_enemy_preloads;
static int g_nenemy_preloads;   // (the loading thread's)
static inline const ShotPreload& enemy_preload(const EnemyDecl& d, int k) { return g_enemy_preloads[(size_t)d.first_preload + (size_t)k]; }

// One of the 64 clone slots (hodlib/enemyclone.SLOTS): 0-31 at 0x86000000..0x87F00000, 32-63 at 0x89F00000..0x8BE00000
static inline bool enemy_slot_ok(uint32_t slot) {
  if (slot & (kEnemySlotSize - 1)) return false;
  return (slot >= kEnemySlotRun0 && slot <= kEnemySlotRun0Last) || (slot >= kEnemySlotRun1 && slot <= kEnemySlotRun1Last);
}
// A module line's path: dll/enemy/ (an enemy) or dll/shot/ (a shot), then a plain lower-case file name with .dll. The
// same text the game's runtime keeps for a loaded module
static inline bool enemy_module_ok(const char* path, bool shot) {
  const char* dir = shot ? "dll/shot/" : "dll/enemy/";
  const size_t n = strlen(path), dn = strlen(dir);
  if (n >= sizeof EnemyDecl::module || n <= dn + 4 || strncmp(path, dir, dn) || strcmp(path + n - 4, ".dll")) return false;
  for (const char* p = path + dn; p < path + n - 4; p++)
    if (!((*p >= 'a' && *p <= 'z') || (*p >= '0' && *p <= '9') || *p == '_' || *p == '-')) return false;
  return true;
}
// One preload line's values into out, for d, an enemy line's declaration and the `enemy`th of its Manifest, whose n lines
// so far are list. (OpenHoD: the category "shot" makes id a shot line's, looked up once the whole file is read.) why: the refusal.
static inline bool enemy_preload_parse(EnemyDecl* d, int enemy, const ShotPreload* list, int n, const char* category, const char* id,
                                       ShotPreload* out, char* why, size_t whyn) {
  memset(out, 0, sizeof *out);
  out->enemy = enemy, out->shot = -1;
#ifdef HOD_FORK_HOST
  if (!strcmp(category, "shot")) {
    if (!*id || strlen(id) >= sizeof EnemyDecl::id) return snprintf(why, whyn, "preload: shot <the id of one of the mod's shot lines>"), false;
    if (d->shot) return snprintf(why, whyn, "preload: %s is a shot line, not an enemy line", d->id), false;
    for (int k = 0; k < n; k++)
      if (list[k].enemy == enemy && !strcmp(list[k].name, id)) return snprintf(why, whyn, "preload listed twice"), false;
    memcpy(out->name, id, strlen(id) + 1);
    d->npreload++;
    return true;
  }
#endif
  char* e1 = nullptr;
  char* e2 = nullptr;
  unsigned long c = strtoul(category, &e1, 0), i = strtoul(id, &e2, 0);
  if (!*category || !*id || *e1 || *e2 || *category == '-' || *id == '-' || c > kMaxShotCategory || i > kMaxShotId)
    return snprintf(why, whyn, "preload: <enemy id> <category 0-11> <shot id 0-0xFFFF>"), false;
  if (d->shot) return snprintf(why, whyn, "preload: %s is a shot line, not an enemy line", d->id), false;
  for (int k = 0; k < n; k++)
    if (list[k].enemy == enemy && !list[k].name[0] && list[k].category == c && list[k].id == i)
      return snprintf(why, whyn, "preload listed twice"), false;
#ifndef HOD_FORK_HOST
  if (d->npreload >= kMaxPreloads) return snprintf(why, whyn, "preload: more than %d for %s", kMaxPreloads, d->id), false;
#endif
  out->category = (uint32_t)c, out->id = (uint32_t)i;
  d->npreload++;
  return true;
}
// The declaration whose slot holds guest address a (a module object's vtable), or -1
static inline int enemy_decl_of_addr(uint32_t a) {
  for (int i = 0, n = g_nenemy_decls.load(); i < n; i++)
    if (g_enemy_decls[i].slot && a >= g_enemy_decls[i].slot && a - g_enemy_decls[i].slot < kEnemySlotSize) return i;
  return -1;
}
// A module of the game as its runtime has it loaded now. path: the guest path it was loaded by, lower case ("" for one
// too long for a module line); fixed: built for one clone slot and registered there (not merely loaded at that address)
struct LoadedModule {
  char path[sizeof EnemyDecl::module];
  uint32_t base, size;
  bool fixed;
};
// The module of a guest module handle (the word the game's LoadModule gave), or false. Null: a host whose modules all
// sit at their slots (the HoD proxy); an object's address names its declaration then
static bool (*g_module_of)(uint8_t* base, uint32_t hmodule, LoadedModule* out) = nullptr;
// A shot that has no module (OpenHoD's own object for a mod's shot, src/hod/scriptenemy/modshots.h): the path its line names
// ("dll/shot/<name>.dll", no such file is there) and the template whose behaviour and fields it has (a kTemplates name).
// false: another object. Null: a host without such shots
static bool (*g_own_shot)(uint8_t* base, uint32_t obj, char path[sizeof EnemyDecl::module], const char** tmpl) = nullptr;
// A copy of a DLC enemy that runs on the official module (OpenHoD src/hod/scriptenemy/dlccopy.h): the path its line names
// ("dll/enemy/<name>.dll", no such file is there), and the module's own vtable (the object's is the copy's). false: another
// object. Null: a host without such copies
static bool (*g_copy_of)(uint32_t obj, char path[sizeof EnemyDecl::module], uint32_t* vtable) = nullptr;
// The declaration of a module line's path, or -1
static inline int enemy_decl_of_path(const char* path) {
  for (int i = 0, n = path[0] ? g_nenemy_decls.load() : 0; i < n; i++)
    if (!strcmp(g_enemy_decls[i].module, path)) return i;
  return -1;
}
// The declaration of a loaded module: the line that names its path, else the slot line of a fixed module's own slot (a
// module that runs at any address may be given an unclaimed slot's memory: no slot line means it), or -1
static inline int enemy_decl_of_module(const LoadedModule& m) {
  const int d = enemy_decl_of_path(m.path);
  return d >= 0 || !m.fixed ? d : enemy_decl_of_addr(m.base);
}
// The declaration of mod's enemy id (shot: of its shot id), or -1
static inline int enemy_decl_of_id(uint16_t mod, const char* id, bool shot = false) {
  for (int i = 0, n = g_nenemy_decls.load(); i < n; i++)
    if (g_enemy_decls[i].mod == mod && g_enemy_decls[i].shot == shot && !strcmp(g_enemy_decls[i].id, id)) return i;
  return -1;
}
static inline bool enemy_mod_has_any(uint16_t mod, bool shot = false) {
  for (int i = 0, n = g_nenemy_decls.load(); i < n; i++)
    if (g_enemy_decls[i].mod == mod && g_enemy_decls[i].shot == shot) return true;
  return false;
}
#ifdef HOD_FORK_HOST
// The category and id the game's shot list has shot line d's module under: for a module line a key of this start, above
// every number a script may write (kMaxShotId); for a slot line the module's own. false: the game doesn't have it now.
// May take a lock of the host: not under g_bh_enemy_lk
static inline bool enemy_shot_key(uint8_t* base, int d, uint32_t* category, uint32_t* id) {
  const EnemyDecl& s = g_enemy_decls[d];
  return bhfork::g_shot_of && bhfork::g_shot_of(base, s.slot, s.module, category, id) && *category <= kMaxShotCategory &&
         (s.module[0] || *id <= kMaxShotId);
}
#endif
// What a preload line asks the game for now. false: it names a shot the game doesn't have now
static inline bool enemy_preload_key(uint8_t* base, const ShotPreload& p, uint32_t* category, uint32_t* id) {
#ifdef HOD_FORK_HOST
  if (p.shot >= 0) return enemy_shot_key(base, p.shot, category, id);
#endif
  *category = p.category, *id = p.id;
  return true;
}

}  // namespace bh
