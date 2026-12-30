// Example: the glyph Refectio written in C and compiled to WebAssembly (the HoD Map Editor's proof "proof-refectio-wasm").
// The glyph and its cast art come from DanaCrysalis's CVHDmods (MIT License, NOTICE.md).
// A format 2 mod, so the module runs as api 2 (OpenHoD): the glyph is an item value from the import item("refectio")
// (the item's "id" in hodmod.json), passed where api 1 passed (kind, index) as (item, 0), never a number. A cast of the
// glyph by this machine's live player heals the game's own spell power of the glyph at the cast's level (negative = a
// heal) in `ticks` whole-HP ticks, one every `tick_seconds` of that player's own frames (after_update: WASM handlers
// get every player's update), through the game's recovery, clipped to the room left. Each tick that paid HP gives a
// mastery point (16 a frame at most). A recast restarts it; death and the stage's end end it.
// The cast art: the two ring sequences (additive) and the flecks, for any player this machine sees cast. The art
// reads frames of the sprite data/opd/skill/rfx/p_rfx00.opd, which this example does NOT carry (it would be made from
// game art). So the art is off unless settings.json has "art": 1 (set it only when that sprite file holds
// matching frames, as the real glyphs mod's recipe builds them on the player's PC). With "art": 0 the glyph heals
// and gives mastery with no picture.
// Build: clang --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined
//        -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 main.c -o main.wasm   (build.cmd here does it and
//        packs refectio-wasm.hodmod)
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("data_num") double hod_data_num(const char* name, int nl, const char* path, int pl);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("heal") int hod_heal(int p, double hp);
IMP("item") int hod_item(const char* name, int len);   // (an item value by name; 0: nothing installed has it)
IMP("add_mastery") int hod_add_mastery(int p, int item, int zero, int points);
IMP("skill_power") double hod_skill_power(int p, int item, int zero, int level);
IMP("sprite") int hod_sprite(const char* p, int len);
IMP("sprite_ready") int hod_sprite_ready(int id);
IMP("draw") int hod_draw(int id, int frame, double x, double y, double sx, double sy, double angle, double opacity, int flags,
                         int tint);
IMP("rand") double hod_rand(void);
IMP("claim_skill") int hod_claim_skill(int item, int zero, int result, double mp_cost, int player, int order);

#define MAXP 8
#define FLECKS 16
static const double kFleckLife = 32, kRingStep = 2, kRingDelay = 2, kRingOffsetY = -6, kWispEvery = 4, kWispOffsetY = 4,
                    kSpreadX = 8, kSpreadY = 4, kRiseMin = 2, kRiseMax = 3, kDrift = 0.5;
static const int kRingFrames = 6, kRingA0 = 0, kRingB0 = 6, kFleck0 = 20, kFleckFrames = 6;

static int g_glyph, g_ticks, g_sprite, g_art;
static double g_tick_s;

struct Fleck { double x, y, sx, sy, drift, rise, age; int pose; };
struct Slot {
  int player;                     // (a WASM handle; 0 free)
  int regen;                      // a regen runs (this machine's player)
  double total, clock;
  int done;
  int fx;                         // the art runs
  double ring, smoke, spawn;      // (frames: the ring's clock, the effect's length left, until the next fleck)
  int ring_started;
  struct Fleck flecks[FLECKS];    // (age < 0: free)
};
static struct Slot g_slots[MAXP];

static int slen(const char* s) { int n = 0; while (s[n]) n++; return n; }
static void logs(const char* s) { hod_log(1, s, slen(s)); }
static double get(int p, const char* f) { return hod_get_num(p, f, slen(f)); }
static int isnan_(double v) { return v != v; }
static double dmin(double a, double b) { return a < b ? a : b; }
static double floor_(double v) { return __builtin_floor(v); }

// "refectio-wasm: cast at level L: T HP over N ticks" (T to one decimal)
static char* put_int(char* o, long long v) {
  char t[24];
  int n = 0;
  if (v < 0) *o++ = '-', v = -v;
  do t[n++] = (char)('0' + v % 10), v /= 10; while (v);
  while (n) *o++ = t[--n];
  return o;
}
static void log_cast(int level, double total) {
  char b[96], *o = b;
  const char* a = "refectio-wasm: cast at level ";
  while (*a) *o++ = *a++;
  o = put_int(o, level + 1);
  a = ": ";
  while (*a) *o++ = *a++;
  long long t10 = (long long)floor_(total * 10 + 0.5);
  o = put_int(o, t10 / 10);
  *o++ = '.';
  o = put_int(o, t10 % 10);
  a = " HP over ";
  while (*a) *o++ = *a++;
  o = put_int(o, g_ticks);
  a = " ticks";
  while (*a) *o++ = *a++;
  hod_log(1, b, (int)(o - b));
}

static struct Slot* slot_of(int p, int make) {
  for (int i = 0; i < MAXP; i++)
    if (g_slots[i].player == p) return &g_slots[i];
  if (!make) return 0;
  for (int i = 0; i < MAXP; i++)
    if (!g_slots[i].player) {
      struct Slot* s = &g_slots[i];
      for (int k = 0; k < (int)sizeof *s; k++) ((char*)s)[k] = 0;
      s->player = p;
      for (int k = 0; k < FLECKS; k++) s->flecks[k].age = -1;
      return s;
    }
  return 0;
}
static void slot_check(struct Slot* s) {
  if (!s->regen && !s->fx) s->player = 0;
}

static int on_cast(int p, int item, int kind, int level) {
  (void)kind;
  if (!g_glyph || item != g_glyph) return 0;   // (another skill: the game's own)
  if (get(p, "alive") != 1) return 1;
  struct Slot* s = slot_of(p, 1);
  if (!s) {
    logs("refectio-wasm: 8 casters already: this cast does nothing");
    return 1;
  }
  s->fx = 1, s->ring = 0, s->ring_started = 0, s->smoke = g_ticks * g_tick_s * 60, s->spawn = 0;   // (flecks kept)
  if (get(p, "is_local") != 1) return 1;   // (only the caster's machine heals)
  double power = hod_skill_power(p, g_glyph, 0, level);
  if (isnan_(power)) {
    logs("refectio-wasm: the game's spell power could not be read: nothing to do");
    return 1;
  }
  double total = -power;
  if (!(total > 0) || total > 1e9) {
    logs("refectio-wasm: the glyph's power is not a heal: nothing to do");
    return 1;
  }
  s->regen = 1, s->total = total, s->clock = 0, s->done = 0;   // (recasting restarts it)
  log_cast(level, total);
  return 1;
}

static void art(struct Slot* s, int p, double frames) {
  double cx = get(p, "x"), cy = get(p, "y"), sx = get(p, "scale_x"), sy = get(p, "scale_y");
  if (isnan_(cx) || isnan_(cy) || isnan_(sx) || isnan_(sy)) return;
  int live = 0;
  if (s->ring >= 0 && s->ring_started && (s->ring += frames) >= kRingDelay + kRingFrames * kRingStep) s->ring = -1;
  for (int i = 0; i < FLECKS; i++) {
    struct Fleck* k = &s->flecks[i];
    if (k->age < 0) continue;
    double next = k->age + frames;
    if (next >= kFleckLife) {
      k->age = -1;
      continue;
    }
    k->x += k->drift * frames;
    k->y -= k->rise * frames * (1 - (k->age + next) / (2 * kFleckLife));
    k->age = next;
    live = 1;
  }
  if (s->smoke > 0) {
    double span = dmin(frames, s->smoke);
    s->smoke -= span;
    for (int guard = 0; s->spawn < span && guard < 64; guard++) {
      double age = frames - s->spawn;
      s->spawn += kWispEvery;
      if (age >= kFleckLife) continue;
      for (int i = 0; i < FLECKS; i++) {
        struct Fleck* k = &s->flecks[i];
        if (k->age >= 0) continue;
        double drift = (hod_rand() * 2 - 1) * kDrift * sx, rise = (kRiseMin + hod_rand() * (kRiseMax - kRiseMin)) * sy;
        double x = cx + (hod_rand() * 2 - 1) * kSpreadX * sx, y = cy + (kWispOffsetY + (hod_rand() * 2 - 1) * kSpreadY) * sy;
        int pose = (int)(hod_rand() * kFleckFrames);
        if (pose >= kFleckFrames) pose = kFleckFrames - 1;
        k->x = x + drift * age, k->y = y - rise * age * (1 - age / (2 * kFleckLife));
        k->sx = sx, k->sy = sy, k->drift = drift, k->rise = rise, k->age = age, k->pose = pose;
        live = 1;
        break;
      }
    }
    s->spawn -= span;
  }
  if (!live && s->smoke <= 0 && (!s->ring_started || s->ring < 0)) {
    s->fx = 0;
    return;
  }
  if (!g_art || !hod_sprite_ready(g_sprite)) return;   // (loading: the ring clock starts at its first drawn frame)
  s->ring_started = 1;
  if (s->ring >= 0) {
    double ry = cy + kRingOffsetY * sy;
    int a = (int)(s->ring / kRingStep);
    if (a < kRingFrames) hod_draw(g_sprite, kRingA0 + a, cx, ry, sx, sy, 0, 1, 1, 0xFFFFFF);
    if (s->ring >= kRingDelay) {
      int c = (int)((s->ring - kRingDelay) / kRingStep);
      if (c < kRingFrames) hod_draw(g_sprite, kRingB0 + c, cx, ry, sx, sy, 0, 1, 1, 0xFFFFFF);
    }
  }
  for (int i = 0; i < FLECKS; i++) {
    struct Fleck* k = &s->flecks[i];
    if (k->age < 0) continue;
    double alpha = (1 + floor_(24 * (1 - k->age / kFleckLife) + 0.5)) / 31;
    if (alpha > 1) alpha = 1;
    if (alpha < 0) alpha = 0;
    hod_draw(g_sprite, kFleck0 + k->pose, k->x, k->y, k->sx, k->sy, 0, alpha, 0, 0xFFFFFF);
  }
}

static void on_update(int p, double dt) {
  struct Slot* s = slot_of(p, 0);
  if (!s || !(dt > 0)) return;
  if (get(p, "alive") != 1) {
    s->player = 0;
    return;
  }
  if (s->fx) art(s, p, dt * 60);
  if (s->regen) {
    if (get(p, "is_local") != 1) {
      s->regen = 0;
    } else {
      s->clock += dt;
      double amount = 0;
      int paid = 0;
      for (int n = 0; s->clock >= g_tick_s && s->done < g_ticks && n < 16; n++) {
        s->clock -= g_tick_s;
        s->done++;
        double share = floor_(s->total * s->done / g_ticks) - floor_(s->total * (s->done - 1) / g_ticks);
        amount += share;
        if (share > 0) paid++;
      }
      if (s->done >= g_ticks) s->regen = 0;
      double hp = get(p, "hp"), mx = get(p, "hp_max");
      if (amount > 0 && !isnan_(hp) && !isnan_(mx) && mx - hp > 0) {
        double heal = dmin(amount, __builtin_ceil(mx - hp));   // (whole HP: the game's recovery drops fractions)
        if (hod_heal(p, heal)) {
          int points = paid;
          if (points > (int)__builtin_ceil(heal)) points = (int)__builtin_ceil(heal);
          if (points > 16) points = 16;
          if (points > 0) hod_add_mastery(p, g_glyph, 0, points);
        }
      }
    }
  }
  slot_check(s);
}

static void on_stage_end(void) {
  for (int i = 0; i < MAXP; i++) g_slots[i].player = 0;
}

static double setting(const char* key) {
  return hod_data_num("settings", 8, key, slen(key));
}

EXP("hod_init") void hod_init(void) {
  int glyph = hod_item("refectio", 8);
  double ticks = setting("/ticks"), tick_s = setting("/tick_seconds");
  if (!glyph || !(ticks >= 1 && ticks <= 600 && ticks == floor_(ticks)) || !(tick_s >= 0.05 && tick_s <= 60)) {
    logs("refectio-wasm: item or settings refused (the item refectio, ticks 1..600, tick_seconds 0.05..60): "
         "nothing to do");
    return;
  }
  g_glyph = glyph, g_ticks = (int)ticks, g_tick_s = tick_s;
  g_art = setting("/art") == 1;
  if (g_art) g_sprite = hod_sprite("data/opd/skill/rfx/p_rfx00.opd", 30);
  // (claimed "handled" (1), any player, no MP cost: as a package the Mod Loader adds the glyph's row pre-claimed
  //  "refuse" and only the mod's own claim upgrades it; the cast handler alone never sees the cast. K7 C1, 2026-12-01)
  hod_claim_skill(g_glyph, 0, 1, 0, 0, 0);
  hod_on("cast", 4, (int)(unsigned long)on_cast, 0);
  hod_on("after_update", 12, (int)(unsigned long)on_update, 0);
  hod_on("stage_end", 9, (int)(unsigned long)on_stage_end, 0);
}
