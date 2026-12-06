// bh_character_api.h: host characters, the load steps and the Lua calls (spec v0.23 B-E), included by bh_api.h inside
// namespace bh. The design notes and what is not in this build: bh_character.h.

static const charhost::Template* char_template(const HostChar& c) {
  return c.tmpl_index >= 0 && c.tmpl_index < charhost::kNumTemplates ? &charhost::kTemplates[c.tmpl_index] : nullptr;
}
static bool char_id_ok(const char* s, size_t n) {   // (the .hodmod id rule, ^[a-z0-9][a-z0-9-]{0,39}$)
  if (!n || n > 40) return false;
  for (size_t i = 0; i < n; i++) {
    char c = s[i];
    bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || (c == '-' && i > 0);
    if (!ok) return false;
  }
  return true;
}

// --- load ---------------------------------------------------------------------------------------------------------------

// The `character` line's template (the loader, before the data): false and *why when this proxy has none of that name
static bool char_line_init(HostChar& c, char* why, size_t whyn) {
  c.tmpl_index = charhost::template_index(c.tmpl);
  c.norder = c.nstates = c.ncmd = 0;
  c.off_start = 0;
  c.off_now.store(0);
  for (float& m : c.move) m = 0;
  c.air_jumps = -1;
  c.air_jumps_now.store(-1);
  c.fallen.store(false);
  c.nmotions = 0;
  c.nheld = 0;
  c.nhurt = 0;
  c.hurt_bad_said.store(0);
  c.hurt_busy_said.store(false);
  c.nborrow = 0;
  c.mute_voice.store(false);
  for (auto& e : c.mmap) e.store(0);
  if (c.tmpl_index < 0) {
    snprintf(why, whyn, "character %s: this proxy has no character host template '%s'", c.name, c.tmpl);
    return false;
  }
  const charhost::Template& t = charhost::kTemplates[c.tmpl_index];
  for (int g = 0; g < t.noff; g++)
    if (t.off[g].required) c.off_start |= 1u << g;
  c.off_now.store(c.off_start);
  return true;
}

static bool ds_string_of(const DataSet* ds, uint32_t x, const char** s, uint32_t* n) {
  if (x == kNoNode || dn_type(ds->nodes[x]) != DT_STR) return false;
  *s = ds_str(ds, ds->nodes[x].u.a, n);
  return true;
}
static bool ds_number_of(const DataSet* ds, uint32_t x, double* v) {
  if (x == kNoNode) return false;
  const DNode& d = ds->nodes[x];
  if (dn_type(d) == DT_INT) return *v = (double)d.i, true;
  if (dn_type(d) == DT_NUM) return *v = d.num, true;
  return false;
}
static uint32_t ds_root_of(const DataSet* ds, const char* file) {
  int f = ds ? ds_file(ds, file, strlen(file)) : -1;
  return f >= 0 ? ds->files[f].root : kNoNode;
}

static bool char_motion_name_ok(const char* s, size_t n) {   // (a motion name: a-z, 0-9, _ and -; up to 40)
  if (!n || n > 40) return false;
  for (size_t i = 0; i < n; i++) {
    char c = s[i];
    if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-')) return false;
  }
  return true;
}
// The named motions (spec v0.23 D, Q7) from data file `file`: {"<name>": {"anim": n, "speed": s, "loop": b}} or
// {"<name>": {"action": native id, "anim": n}}; new names take the template's free ids in the file's order
static bool char_motions(Mod& m, HostChar& c, const charhost::Template& t, const char* file, char* why, size_t whyn) {
  const DataSet* ds = m.data;
  uint32_t r = ds_root_of(ds, file);
  if (r == kNoNode || dn_type(ds->nodes[r]) != DT_OBJ || ds->nodes[r].u.b > (uint32_t)kMaxCharMotions) {
    snprintf(why, whyn, "character %s: %s.json must be {\"<motion name>\": {\"anim\": n, ...}, ...} (at most %d)", c.name,
             file, kMaxCharMotions);
    return false;
  }
  uint32_t n = ds->nodes[r].u.b, kids[kMaxCharMotions];
  for (uint32_t k = 0; k < n; k++) kids[k] = ds->kids[ds->nodes[r].u.a + k];
  std::sort(kids, kids + n);   // (an object's kids are sorted by key; node order is the file's order)
  int nfree = 0;
  for (uint32_t k = 0; k < n; k++) {
    const DNode& e = ds->nodes[kids[k]];
    uint32_t kn;
    const char* key = ds_str(ds, e.key, &kn);
    CharMotion& mo = c.motions[c.nmotions];
    double anim = 0, action = 0, speed = 1;
    bool ok = char_motion_name_ok(key, kn) && dn_type(e) == DT_OBJ;
    uint32_t xa = ok ? ds_obj_get(ds, kids[k], "action", 6) : kNoNode, xs = ok ? ds_obj_get(ds, kids[k], "speed", 5) : kNoNode,
             xl = ok ? ds_obj_get(ds, kids[k], "loop", 4) : kNoNode;
    ok = ok && ds_number_of(ds, ds_obj_get(ds, kids[k], "anim", 4), &anim) && anim == std::floor(anim) && anim >= 0 && anim < 255;
    ok = ok && (xa == kNoNode || (ds_number_of(ds, xa, &action) && action == std::floor(action) && action >= 0 &&
                                  action < t.motion_count));
    ok = ok && (xs == kNoNode || (ds_number_of(ds, xs, &speed) && speed > 0 && speed <= 8));
    ok = ok && (xl == kNoNode || (dn_type(ds->nodes[xl]) == DT_TRUE || dn_type(ds->nodes[xl]) == DT_FALSE));
    if (!ok) {
      snprintf(why, whyn, "character %s: %s.json motion %u: a name (a-z, 0-9, _, -) and {\"anim\": 0-254, \"action\": "
               "0-%d, \"speed\": above 0 to 8, \"loop\": true/false}", c.name, file, (unsigned)k + 1, t.motion_count - 1);
      return false;
    }
    memcpy(mo.name, key, kn);
    mo.name[kn] = 0;
    mo.anim = (int16_t)anim;
    mo.speed = (float)speed;
    mo.remap = xa != kNoNode;
    mo.loop = xl == kNoNode ? (int8_t)-1 : dn_type(ds->nodes[xl]) == DT_TRUE ? (int8_t)1 : (int8_t)0;
    if (mo.remap) {
      mo.id = (int16_t)action;
      for (int j = 0; j < c.nmotions; j++)
        if (c.motions[j].remap && c.motions[j].id == mo.id) {
          snprintf(why, whyn, "character %s: %s.json remaps motion %d twice", c.name, file, (int)action);
          return false;
        }
    } else {
      if (nfree >= t.nfree) {
        snprintf(why, whyn, "character %s: %s.json has more new motions than host %s's %d free motion ids", c.name, file,
                 t.name, t.nfree);
        return false;
      }
      mo.id = (int16_t)t.free_motions[nfree++];
    }
    c.nmotions++;
  }
  return true;
}
static const CharMotion* char_motion_named(const HostChar& c, const char* s) {
  for (int i = 0; i < c.nmotions; i++)
    if (!strcmp(c.motions[i].name, s)) return &c.motions[i];
  return nullptr;
}

// The entry's "held" rules: [{"state": native state, "release": the state it goes to on its own, "swing": the native
// motion it plays, "motion": a named motion or a native motion id, "button": a native_off group that suppresses pressed
// bits}, optional "phase": {"field": a ctrl i32/u32 field of the template, "held": n, "release": n}] (at most 4).
// While the button is held, the state's own setState(release) during `swing` or `motion` is refused and `motion`
// starts (once); letting go in `motion` requests `release` (Dana's hold-to-spin, re-made generic). The phase field is
// written `held` while held and `release` at the release, only when the rule names it (audit A5; Nathan's host package
// names attack_phase, ctrl+612: 2 / 3)
static bool char_held_parse(const DataSet* ds, uint32_t hd, HostChar& c, const charhost::Template& t, char* why, size_t whyn) {
  if (dn_type(ds->nodes[hd]) != DT_ARR || ds->nodes[hd].u.b > (uint32_t)kMaxCharHeld) {
    snprintf(why, whyn, "character %s: \"held\" must be a list of at most %d rules", c.name, kMaxCharHeld);
    return false;
  }
  for (uint32_t k = 0; k < ds->nodes[hd].u.b; k++) {
    uint32_t r = ds_arr_get(ds, hd, k);
    CharHeld h{};
    double st = 0, rel = 0, sw = 0, mo = -1;
    const char *bs = nullptr, *ms = nullptr;
    uint32_t bn = 0, mn = 0;
    bool ok = r != kNoNode && dn_type(ds->nodes[r]) == DT_OBJ && ds_number_of(ds, ds_obj_get(ds, r, "state", 5), &st) &&
              ds_number_of(ds, ds_obj_get(ds, r, "release", 7), &rel) && ds_number_of(ds, ds_obj_get(ds, r, "swing", 5), &sw) &&
              ds_string_of(ds, ds_obj_get(ds, r, "button", 6), &bs, &bn);
    uint32_t xm = ok ? ds_obj_get(ds, r, "motion", 6) : kNoNode;
    ok = ok && xm != kNoNode && (ds_number_of(ds, xm, &mo) || (ds_string_of(ds, xm, &ms, &mn) && char_motion_name_ok(ms, mn)));
    auto native_state = [&](double v) {
      if (v != std::floor(v) || v < 1 || v >= t.count || (int)v == t.death) return false;
      for (int s = 0; s < t.nslots; s++)
        if (t.slots[s] == (int)v) return false;   // (a script slot is the engine's, not a native attack)
      return true;
    };
    ok = ok && native_state(st) && native_state(rel) && (int)st != (int)rel && sw == std::floor(sw) && sw >= 0 &&
         sw < t.motion_count && (ms || (mo == std::floor(mo) && mo >= 0 && mo < t.motion_count && mo != sw));
    int g = ok ? charhost::group_index(t, bs, bn) : -1;
    ok = ok && g >= 0 && t.off[g].kind == charhost::OK_SUPPRESS && t.off[g].mask;
    if (!ok) {
      snprintf(why, whyn, "character %s: held rule %u: {\"state\", \"release\": host %s's native states (not a script "
               "slot, not death), \"swing\": a motion 0-%d, \"motion\": a named motion or another motion id, \"button\": "
               "a native_off group of buttons}", c.name, (unsigned)k + 1, t.name, t.motion_count - 1);
      return false;
    }
    uint32_t ph = ds_obj_get(ds, r, "phase", 5);
    if (ph != kNoNode) {   // (audit A5: {"field": a ctrl i32/u32 field of the template, "held": n, "release": n})
      const char* fs = nullptr;
      uint32_t fln = 0;
      double hv = 0, rv = 0;
      bool pok = dn_type(ds->nodes[ph]) == DT_OBJ && ds_string_of(ds, ds_obj_get(ds, ph, "field", 5), &fs, &fln) &&
                 ds_number_of(ds, ds_obj_get(ds, ph, "held", 4), &hv) && ds_number_of(ds, ds_obj_get(ds, ph, "release", 7), &rv);
      const charhost::Field* f = pok ? charhost::field_named(t, fs, fln) : nullptr;
      auto fits = [&](double v) {
        return v == std::floor(v) && (f->type == charhost::FT_I32 ? v >= -2147483648.0 && v <= 2147483647.0 : v >= 0 && v <= 4294967295.0);
      };
      pok = pok && f && f->obj == charhost::FO_CTRL && f->off >= 4 && (f->type == charhost::FT_I32 || f->type == charhost::FT_U32) && fits(hv) && fits(rv);
      if (!pok) {
        snprintf(why, whyn, "character %s: held rule %u: \"phase\": {\"field\": a ctrl i32 or u32 field of host %s, "
                 "\"held\", \"release\": whole numbers of its type}", c.name, (unsigned)k + 1, t.name);
        return false;
      }
      h.phase_at = f->off;
      h.phase_held = (int32_t)(int64_t)hv, h.phase_release = (int32_t)(int64_t)rv;
    }
    h.state = (int16_t)st, h.release = (int16_t)rel, h.swing = (int16_t)sw, h.mask = t.off[g].mask;
    h.motion = ms ? (int16_t)-1 : (int16_t)mo;
    if (ms) memcpy(h.mname, ms, mn), h.mname[mn] = 0;
    for (int j = 0; j < c.nheld; j++)
      if (c.held[j].state == h.state) {
        snprintf(why, whyn, "character %s: two held rules for state %d", c.name, (int)st);
        return false;
      }
    c.held[c.nheld++] = h;
  }
  return true;
}

// `hurt` rules (spec v0.44 hurt_react): the character entry's "hurt" list and hod.hurt_rule{character, ...} take the
// same rule, {"kind": 1-13 | a list of those | "any", or "native": 26-30, optional "from": a state, "state": a state}
// (at most 8 in all; the first match wins). A state is a script state's or a borrowed move's id, or a native state
// number; numbers and names are checked once the scripts have declared their states (char_hurt_resolve), as the
// borrowed moves' remaps are. A rule's shape is checked here: false and *why (the load is refused, or hod.hurt_rule
// raises)
struct CharHurtSpec {   // (a rule as given, before it is kept)
  uint16_t kinds;        // (bits 1-13)
  int native;            // (26-30, 0 none)
  bool from_given;
  const char* from_s;    // (a name, else from_n)
  size_t from_len;
  double from_n;
  const char* to_s;
  size_t to_len;
  double to_n;
};
static bool char_hurt_add(HostChar& c, const CharHurtSpec& r, const char* who, char* why, size_t whyn) {
  if (c.nhurt >= kMaxCharHurt)
    return snprintf(why, whyn, "character %s: %s: more than %d hurt rules", c.name, who, kMaxCharHurt), false;
  if (!r.kinds == !r.native)
    return snprintf(why, whyn, "character %s: %s: give \"kind\" (1-13, a list of those, or \"any\") or \"native\" "
                    "(26-30), not both", c.name, who), false;
  auto state_ok = [](const char* s, size_t n, double v) {
    return s ? char_id_ok(s, n) : v == std::floor(v) && v >= 1 && v < 54;
  };
  if (!state_ok(r.to_s, r.to_len, r.to_n) || (r.from_given && !state_ok(r.from_s, r.from_len, r.from_n)))
    return snprintf(why, whyn, "character %s: %s: \"state\" (and \"from\") must be a script state's id or a native state "
                    "number 1-53", c.name, who), false;
  CharHurt& h = c.hurt[c.nhurt];
  h = CharHurt{};
  h.kinds = r.kinds, h.native = (int8_t)r.native;
  h.to = r.to_s ? (int16_t)0 : (int16_t)r.to_n;
  if (r.to_s) memcpy(h.to_name, r.to_s, r.to_len), h.to_name[r.to_len] = 0;
  h.from = !r.from_given ? (int16_t)0 : r.from_s ? (int16_t)-1 : (int16_t)r.from_n;
  if (r.from_given && r.from_s) memcpy(h.from_name, r.from_s, r.from_len), h.from_name[r.from_len] = 0;
  c.nhurt++;
  return true;
}
static uint16_t char_hurt_kind_bit(double v) {
  return v == std::floor(v) && v >= 1 && v <= 13 ? (uint16_t)(1u << (int)v) : (uint16_t)0;
}
static const uint16_t kHurtKindsAny = 0x3FFE;   // (kinds 1-13)
static bool char_hurt_parse(const DataSet* ds, uint32_t hd, HostChar& c, char* why, size_t whyn) {
  if (dn_type(ds->nodes[hd]) != DT_ARR || ds->nodes[hd].u.b > (uint32_t)kMaxCharHurt) {
    snprintf(why, whyn, "character %s: \"hurt\" must be a list of at most %d rules", c.name, kMaxCharHurt);
    return false;
  }
  for (uint32_t k = 0; k < ds->nodes[hd].u.b; k++) {
    uint32_t r = ds_arr_get(ds, hd, k);
    char who[24];
    snprintf(who, sizeof who, "hurt rule %u", (unsigned)k + 1);
    CharHurtSpec sp{};
    bool ok = r != kNoNode && dn_type(ds->nodes[r]) == DT_OBJ;
    uint32_t xk = ok ? ds_obj_get(ds, r, "kind", 4) : kNoNode, xn = ok ? ds_obj_get(ds, r, "native", 6) : kNoNode,
             xf = ok ? ds_obj_get(ds, r, "from", 4) : kNoNode, xs = ok ? ds_obj_get(ds, r, "state", 5) : kNoNode;
    if (ok) {   // (only known keys: a typo is an error)
      for (uint32_t i = 0; i < ds->nodes[r].u.b && ok; i++) {
        uint32_t kn;
        const char* key = ds_str(ds, ds->nodes[ds->kids[ds->nodes[r].u.a + i]].key, &kn);
        static const char* const kKeys[] = {"kind", "native", "from", "state"};
        bool known = false;
        for (const char* kk : kKeys) known = known || (strlen(kk) == kn && !memcmp(kk, key, kn));
        ok = known;
      }
    }
    double v = 0;
    const char* s = nullptr;
    uint32_t sn = 0;
    if (ok && xk != kNoNode) {
      if (ds_string_of(ds, xk, &s, &sn)) ok = sn == 3 && !memcmp(s, "any", 3), sp.kinds = kHurtKindsAny;
      else if (ds_number_of(ds, xk, &v)) ok = (sp.kinds = char_hurt_kind_bit(v)) != 0;
      else if (dn_type(ds->nodes[xk]) == DT_ARR && ds->nodes[xk].u.b >= 1 && ds->nodes[xk].u.b <= 13) {
        for (uint32_t i = 0; ok && i < ds->nodes[xk].u.b; i++) {
          uint16_t bit = ds_number_of(ds, ds_arr_get(ds, xk, i), &v) ? char_hurt_kind_bit(v) : 0;
          ok = bit != 0;
          sp.kinds |= bit;
        }
      } else {
        ok = false;
      }
    }
    if (ok && xn != kNoNode)
      ok = ds_number_of(ds, xn, &v) && v == std::floor(v) && v >= 26 && v <= 30, sp.native = (int)v;
    auto state_of = [&](uint32_t x, const char** str, size_t* len, double* num) {
      uint32_t n = 0;
      if (ds_string_of(ds, x, str, &n)) return *len = n, true;
      return ds_number_of(ds, x, num);
    };
    ok = ok && xs != kNoNode && state_of(xs, &sp.to_s, &sp.to_len, &sp.to_n);
    if (ok && xf != kNoNode) ok = sp.from_given = state_of(xf, &sp.from_s, &sp.from_len, &sp.from_n);
    if (!ok) {
      snprintf(why, whyn, "character %s: %s: {\"kind\": 1-13, a list of those or \"any\" (or \"native\": 26-30), "
               "optional \"from\": a state, \"state\": a script state's id or a native state number}", c.name, who);
      return false;
    }
    if (!char_hurt_add(c, sp, who, why, whyn)) return false;
  }
  return true;
}

// The entry's "borrow" moves (spec v0.31): [{"from": a template name or its character id, "state": the donor's native
// state, "name": a script-state id, optional "fields": {"<ctrl offset>": n}, optional "remap": {"<donor state>": a host
// state number or a script-state / borrowed name}, optional "attack": 0 or 1, the game's weapon-attack kind its enter
// starts] (at most 4). Borrow k takes the host template's slot nslots-1-k (the script states keep theirs from the first
// one up). Remap names are resolved once the scripts have declared their states (char_borrow_resolve).
static bool char_borrow_ctrl_off_ok(double v, uint32_t ctrl_size) {   // (a word of the host's ctrl that the engine and
  if (v != std::floor(v) || v < 8 || v + 4 > ctrl_size || ((int)v & 3)) return false;   //  the state machine don't own)
  int o = (int)v;
  return !(o >= (int)charhost::kStatesAt && o < (int)charhost::kStatesAt + 4 * 54) && !(o >= 556 && o < 596);
}
static bool char_borrow_parse(const DataSet* ds, uint32_t bw, HostChar& c, const charhost::Template& t, char* why,
                              size_t whyn) {
  int cap = kMaxCharBorrows < t.nslots ? kMaxCharBorrows : t.nslots;
  const charhost::BorrowModule* hm = charhost::borrow_module(t.name);
  uint32_t ctrl_size = hm ? hm->ctrl_size : 840;   // (the host's ctrl: fields stay inside it)
  if (dn_type(ds->nodes[bw]) != DT_ARR || ds->nodes[bw].u.b > (uint32_t)cap) {
    snprintf(why, whyn, "character %s: \"borrow\" must be a list of at most %d moves", c.name, cap);
    return false;
  }
  for (uint32_t k = 0; k < ds->nodes[bw].u.b; k++) {
    uint32_t r = ds_arr_get(ds, bw, k);
    CharBorrow& bo = c.borrow[c.nborrow];
    bo = CharBorrow{};
    const char *fs = nullptr, *ns = nullptr;
    uint32_t fn = 0, nn = 0;
    double fid = -1, st = 0;
    bool ok = r != kNoNode && dn_type(ds->nodes[r]) == DT_OBJ;
    uint32_t xf = ok ? ds_obj_get(ds, r, "from", 4) : kNoNode;
    int d = -1;
    if (ds_string_of(ds, xf, &fs, &fn)) {
      char nm[17] = {};
      if (fn < sizeof nm) memcpy(nm, fs, fn), d = charhost::template_index(nm);
    } else if (ds_number_of(ds, xf, &fid) && fid == std::floor(fid)) {
      for (int i = 0; i < charhost::kNumTemplates && d < 0; i++)
        if (charhost::kTemplates[i].base_id == (int)fid) d = i;
    }
    ok = ok && d >= 0 && ds_number_of(ds, ds_obj_get(ds, r, "state", 5), &st) && st == std::floor(st) && st >= 1 &&
         st < charhost::kTemplates[d].count && ds_string_of(ds, ds_obj_get(ds, r, "name", 4), &ns, &nn) && char_id_ok(ns, nn);
    if (!ok) {
      snprintf(why, whyn, "character %s: borrow %u: {\"from\": a host template's name or character id, \"state\": one of "
               "its states (1 up), \"name\": a script-state id}", c.name, (unsigned)k + 1);
      return false;
    }
    memcpy(bo.name, ns, nn);
    bo.name[nn] = 0;
    for (int j = 0; j < c.nborrow; j++)
      if (!strcmp(c.borrow[j].name, bo.name)) return snprintf(why, whyn, "character %s: borrow '%s' is named twice", c.name, bo.name), false;
    for (int j = 0; j < c.norder; j++)
      if (!strcmp(c.order[j], bo.name))
        return snprintf(why, whyn, "character %s: borrow '%s' is also in \"states\" (a borrowed move is not a script state)",
                        c.name, bo.name), false;
    bo.donor = (int8_t)d, bo.state = (int16_t)st, bo.slot = (int8_t)(t.nslots - 1 - c.nborrow), bo.attack = -1;
    uint32_t xa = ds_obj_get(ds, r, "attack", 6);
    if (xa != kNoNode) {   // (the exe's attack record, as its own attack input starts it: CHARACTER_PARTS §9.5)
      double av = -1;
      if (!ds_number_of(ds, xa, &av) || (av != 0 && av != 1))
        return snprintf(why, whyn,
                        "character %s: borrow '%s': \"attack\" must be 0 or 1 (the game's weapon-attack kind)",
                        c.name, bo.name), false;
      bo.attack = (int8_t)av;
    }
    uint32_t xd = ds_obj_get(ds, r, "fields", 6);
    if (xd != kNoNode) {
      if (dn_type(ds->nodes[xd]) != DT_OBJ || ds->nodes[xd].u.b > (uint32_t)kMaxBorrowFields)
        return snprintf(why, whyn, "character %s: borrow '%s': \"fields\" must be {\"<ctrl offset>\": n} (at most %d)", c.name,
                        bo.name, kMaxBorrowFields), false;
      uint32_t n = ds->nodes[xd].u.b, kids[kMaxBorrowFields];
      for (uint32_t i = 0; i < n; i++) kids[i] = ds->kids[ds->nodes[xd].u.a + i];
      std::sort(kids, kids + n);   // (the file's order)
      for (uint32_t i = 0; i < n; i++) {
        const DNode& e = ds->nodes[kids[i]];
        uint32_t kn;
        const char* key = ds_str(ds, e.key, &kn);
        char kb[16] = {};
        char* end = nullptr;
        double off = -1, v = 0;
        if (kn && kn < sizeof kb) {
          memcpy(kb, key, kn);
          bool hex = kb[0] == '0' && (kb[1] == 'x' || kb[1] == 'X');
          unsigned long x = strtoul(hex ? kb + 2 : kb, &end, hex ? 16 : 10);   // ("0x260" or "608")
          if (end == (hex ? kb + 2 : kb)) end = nullptr;
          if (end && !*end) off = (double)x;
        }
        if (!char_borrow_ctrl_off_ok(off, ctrl_size) || !ds_number_of(ds, kids[i], &v) || v != std::floor(v) ||
            v < -2147483648.0 || v > 4294967295.0)
          return snprintf(why, whyn, "character %s: borrow '%s': field '%.*s': a ctrl offset (8-0x%X, a multiple of 4, not "
                          "the state slots 0x5C-0x133 or the state words 556-595) and a whole number", c.name, bo.name,
                          (int)(kn < 15 ? kn : 15), key, (unsigned)ctrl_size - 4), false;
        for (int j = 0; j < bo.nfields; j++)
          if (bo.field_at[j] == (uint16_t)off)
            return snprintf(why, whyn, "character %s: borrow '%s': field %s given twice", c.name, bo.name, kb), false;
        bo.field_at[bo.nfields] = (uint16_t)off;
        bo.field_val[bo.nfields++] = (uint32_t)(int64_t)v;
      }
    }
    uint32_t xr = ds_obj_get(ds, r, "remap", 5);
    if (xr != kNoNode) {
      if (dn_type(ds->nodes[xr]) != DT_OBJ || ds->nodes[xr].u.b > (uint32_t)kMaxBorrowRemaps)
        return snprintf(why, whyn, "character %s: borrow '%s': \"remap\" must be {\"<donor state>\": a host state} (at most "
                        "%d)", c.name, bo.name, kMaxBorrowRemaps), false;
      uint32_t n = ds->nodes[xr].u.b, kids[kMaxBorrowRemaps];
      for (uint32_t i = 0; i < n; i++) kids[i] = ds->kids[ds->nodes[xr].u.a + i];
      std::sort(kids, kids + n);
      for (uint32_t i = 0; i < n; i++) {
        const DNode& e = ds->nodes[kids[i]];
        uint32_t kn, vn = 0;
        const char* key = ds_str(ds, e.key, &kn);
        const char* vs = nullptr;
        char kb[8] = {};
        char* end = nullptr;
        long from = -1;
        double v = 0;
        if (kn && kn < sizeof kb) {
          memcpy(kb, key, kn);
          from = strtol(kb, &end, 10);
          if (!end || *end) from = -1;
        }
        bool vok = ds_string_of(ds, kids[i], &vs, &vn) ? char_id_ok(vs, vn)
                   : ds_number_of(ds, kids[i], &v) && v == std::floor(v) && v >= 1 && v < t.count &&
                       charhost::slot_index(t, (int)v) < 0;   // (a script slot by name only)
        if (from < 1 || from >= charhost::kTemplates[d].count || !vok)
          return snprintf(why, whyn, "character %s: borrow '%s': remap '%.*s': a donor state (1 up) to a host native state "
                          "(1-%d, not a script slot) or a script-state / borrowed name", c.name, bo.name,
                          (int)(kn < 7 ? kn : 7), key, t.count - 1), false;
        for (int j = 0; j < bo.nremap; j++)
          if (bo.remap_from[j] == (int16_t)from)
            return snprintf(why, whyn, "character %s: borrow '%s': remap %ld given twice", c.name, bo.name, from), false;
        bo.remap_from[bo.nremap] = (int16_t)from;
        bo.remap_to[bo.nremap] = vs ? (int16_t)0 : (int16_t)v;
        if (vs) memcpy(bo.remap_name[bo.nremap], vs, vn), bo.remap_name[bo.nremap][vn] = 0;
        bo.nremap++;
      }
    }
    c.nborrow++;
  }
  return true;
}

// The entry's "select_voice" {"bank": an id of the mod's "assets" sounds, "cue", optional "cue_ja"} (the Mod Loader
// writes it from the host entry, hodlib/behaviourmod.py): the bank joins the sound banks (bh_sound.h, queued with
// every stage and on Character Select; not one of the mod's 4 hod.sound_bank calls) and the cues go to
// c.select_voice. false and *why: a shape the Mod Loader never writes, or a bank refused (16 in all)
static bool char_select_voice(Mod& m, HostChar& c, uint32_t sv, char* why, size_t whyn) {
  const DataSet* ds = m.data;
  const char *s = nullptr, *xs = nullptr, *xw = nullptr;
  uint32_t n = 0, xn = 0, wn = 0;
  uint32_t bk = dn_type(ds->nodes[sv]) == DT_OBJ ? ds_obj_get(ds, sv, "bank", 4) : kNoNode;
  uint32_t assets = ds_root_of(ds, "assets");
  uint32_t sounds = assets != kNoNode && dn_type(ds->nodes[assets]) == DT_OBJ ? ds_obj_get(ds, assets, "sounds", 6) : kNoNode;
  uint32_t a = bk != kNoNode && ds_string_of(ds, bk, &s, &n) && sounds != kNoNode && dn_type(ds->nodes[sounds]) == DT_OBJ
                 ? ds_obj_get(ds, sounds, s, n) : kNoNode;
  if (a == kNoNode || dn_type(ds->nodes[a]) != DT_OBJ || !ds_string_of(ds, ds_obj_get(ds, a, "xsb", 3), &xs, &xn) ||
      !ds_string_of(ds, ds_obj_get(ds, a, "xwb", 3), &xw, &wn)) {
    snprintf(why, whyn, "character %s: \"select_voice\" must name one of the mod's sound banks (assets.sounds)", c.name);
    return false;
  }
  static const char* const kKeys[2] = {"cue", "cue_ja"};
  for (int k = 0; k < 2; k++) {
    uint32_t x = ds_obj_get(ds, sv, kKeys[k], strlen(kKeys[k]));
    c.select_voice[k][0] = 0;
    if (x == kNoNode && k) continue;
    if (x == kNoNode || !ds_string_of(ds, x, &s, &n) || !sound_name_ok(s, n, kCueMax)) {
      snprintf(why, whyn, "character %s: select_voice.%s must be a cue name ([A-Za-z0-9_], 1-63 characters)", c.name,
               kKeys[k]);
      return false;
    }
    memcpy(c.select_voice[k], s, n);
    c.select_voice[k][n] = 0;
  }
  const char* refused = nullptr;
  if (!sound_bank_add(m, xs, xn, xw, wn, &refused, false)) {
    snprintf(why, whyn, "character %s: select_voice's bank: %s", c.name, refused);
    return false;
  }
  return true;
}

static bool char_menu_palettes(Mod& m, HostChar& c, uint32_t mp, char* why, size_t whyn);   // (bh_menupal.h)
static void menu_palette_drop(const Mod* mod);
// The `characters` data entry of each host character (after the data is parsed, before any script): false and *why on
// a shape the Mod Loader never writes (the load is refused)
static bool char_config(Mod& m, char* why, size_t whyn) {
  const DataSet* ds = m.data;
  uint32_t root = ds_root_of(ds, "characters");
  menu_palette_drop(&m);   // (a reload: the entry's menu_palettes again, the scripts' calls again)
  for (int i = 0; i < m.nchars; i++) {
    HostChar& c = m.chars[i];
    const charhost::Template& t = *char_template(c);
    c.select_voice[0][0] = c.select_voice[1][0] = 0;
    uint32_t e = root != kNoNode && dn_type(ds->nodes[root]) == DT_OBJ ? ds_obj_get(ds, root, c.name, strlen(c.name)) : kNoNode;
    const char *cmd_file = nullptr, *mo_file = nullptr;
    char cmd_name[41] = {}, mo_name[41] = {};
    if (e != kNoNode && dn_type(ds->nodes[e]) == DT_OBJ) {
      uint32_t st = ds_obj_get(ds, e, "states", 6);
      if (st != kNoNode) {
        if (dn_type(ds->nodes[st]) != DT_ARR || ds->nodes[st].u.b > (uint32_t)t.nslots) {
          snprintf(why, whyn, "character %s: \"states\" must list at most %d script states (host %s's slots)", c.name,
                   t.nslots, t.name);
          return false;
        }
        for (uint32_t k = 0; k < ds->nodes[st].u.b; k++) {
          const char* s;
          uint32_t n;
          if (!ds_string_of(ds, ds_arr_get(ds, st, k), &s, &n) || !char_id_ok(s, n)) {
            snprintf(why, whyn, "character %s: \"states\" entry %u is not a script-state id", c.name, (unsigned)k + 1);
            return false;
          }
          memcpy(c.order[c.norder], s, n);
          c.order[c.norder++][n] = 0;
        }
      }
      uint32_t no = ds_obj_get(ds, e, "native_off", 10);
      if (no != kNoNode && dn_type(ds->nodes[no]) == DT_ARR)
        for (uint32_t k = 0; k < ds->nodes[no].u.b; k++) {
          const char* s;
          uint32_t n;
          int g = ds_string_of(ds, ds_arr_get(ds, no, k), &s, &n) ? charhost::group_index(t, s, n) : -1;
          if (g < 0) {
            snprintf(why, whyn, "character %s: native_off entry %u is not one of host %s's groups", c.name,
                     (unsigned)k + 1, t.name);
            return false;
          }
          c.off_start |= 1u << g;
        }
      uint32_t mv = ds_obj_get(ds, e, "move", 4);
      if (mv != kNoNode && dn_type(ds->nodes[mv]) == DT_OBJ) {
        static const char* const kScales[kCharMoveScales] = {"walk_speed", "jump_velocity", "gravity_scale"};
        for (int k = 0; k < kCharMoveScales; k++) {
          uint32_t x = ds_obj_get(ds, mv, kScales[k], strlen(kScales[k]));
          double v;
          if (x == kNoNode) continue;
          if (!ds_number_of(ds, x, &v) || !(v >= t.move_lo && v <= t.move_hi)) {
            snprintf(why, whyn, "character %s: move.%s must be a number from %g to %g", c.name, kScales[k], t.move_lo,
                     t.move_hi);
            return false;
          }
          c.move[k] = (float)v;
        }
        uint32_t x = ds_obj_get(ds, mv, "air_jumps_max", 13);
        double v;
        if (x != kNoNode) {
          if (!ds_number_of(ds, x, &v) || v != std::floor(v) || v < 0 || v > t.aj_max) {
            snprintf(why, whyn, "character %s: move.air_jumps_max must be an integer from 0 to %d", c.name, t.aj_max);
            return false;
          }
          c.air_jumps = (int8_t)v;
        }
      }
      uint32_t cf = ds_obj_get(ds, e, "commands", 8);
      const char* s;
      uint32_t n;
      if (cf != kNoNode) {
        if (!ds_string_of(ds, cf, &s, &n) || n >= sizeof cmd_name) {
          snprintf(why, whyn, "character %s: \"commands\" must name one of the mod's data files", c.name);
          return false;
        }
        memcpy(cmd_name, s, n);
        cmd_file = cmd_name;
      }
      uint32_t hd = ds_obj_get(ds, e, "held", 4);
      if (hd != kNoNode && !char_held_parse(ds, hd, c, t, why, whyn)) return false;
      uint32_t hu = ds_obj_get(ds, e, "hurt", 4);
      if (hu != kNoNode && !char_hurt_parse(ds, hu, c, why, whyn)) return false;
      uint32_t bw = ds_obj_get(ds, e, "borrow", 6);
      if (bw != kNoNode && !char_borrow_parse(ds, bw, c, t, why, whyn)) return false;
      uint32_t mf = ds_obj_get(ds, e, "motions", 7);
      if (mf != kNoNode) {
        if (!ds_string_of(ds, mf, &s, &n) || n >= sizeof mo_name) {
          snprintf(why, whyn, "character %s: \"motions\" must name one of the mod's data files", c.name);
          return false;
        }
        memcpy(mo_name, s, n);
        mo_file = mo_name;
      }
      uint32_t sv = ds_obj_get(ds, e, "select_voice", 12);
      if (sv != kNoNode && dn_type(ds->nodes[sv]) != DT_NULL && !char_select_voice(m, c, sv, why, whyn)) return false;
      uint32_t mp = ds_obj_get(ds, e, "menu_palettes", 13);
      if (mp != kNoNode && !char_menu_palettes(m, c, mp, why, whyn)) return false;
    }
    // (as "commands": a mod with one host character and a data file "motions", before the Mod Loader writes the key)
    if (!mo_file && m.nchars == 1 && ds_root_of(ds, "motions") != kNoNode) mo_file = "motions";
    if (mo_file && !char_motions(m, c, t, mo_file, why, whyn)) return false;
    for (int k = 0; k < c.nheld; k++) {   // (a `held` motion name: one of the character's named motions)
      CharHeld& h = c.held[k];
      const CharMotion* mo = h.motion < 0 ? char_motion_named(c, h.mname) : nullptr;
      if (mo) h.motion = mo->id;
      if (h.motion < 0) {
        snprintf(why, whyn, "character %s: held rule %d: motion '%s' is not one of its motions", c.name, k + 1, h.mname);
        return false;
      }
    }
    if (c.nheld && m.sink) {   // (the parse result at boot: the set-up's install line follows at each stage)
      char line[200];
      int at = snprintf(line, sizeof line, "behaviour: character %s: %d held rule(s) (", c.name, c.nheld);
      for (int k = 0; k < c.nheld && at > 0 && at < (int)sizeof line; k++)
        at += snprintf(line + at, sizeof line - (size_t)at, "%s%d -> %d", k ? ", " : "", c.held[k].state, c.held[k].motion);
      if (at > 0 && at < (int)sizeof line) snprintf(line + at, sizeof line - (size_t)at, ")");
      m.sink(line);
    }
    // (H6's proof before the Mod Loader writes "commands": a mod with one host character and a data file "commands")
    if (!cmd_file && m.nchars == 1 && ds_root_of(ds, "commands") != kNoNode) cmd_file = "commands";
    c.off_now.store(c.off_start);
    c.air_jumps_now.store(c.air_jumps);
    if (!cmd_file) continue;
    uint32_t cr = ds_root_of(ds, cmd_file);
    uint32_t mq = cr != kNoNode && dn_type(ds->nodes[cr]) == DT_OBJ ? ds_obj_get(ds, cr, "martial_query", 13) : kNoNode;
    if (cr == kNoNode || (mq != kNoNode && dn_type(ds->nodes[mq]) != DT_ARR) ||
        (mq != kNoNode && ds->nodes[mq].u.b > (uint32_t)kMaxCharCommands)) {
      snprintf(why, whyn, "character %s: %s.json must be {\"martial_query\": [{\"command\", \"art\", \"type\"}, ...]} "
               "(at most %d)", c.name, cmd_file, kMaxCharCommands);
      return false;
    }
    for (uint32_t k = 0; mq != kNoNode && k < ds->nodes[mq].u.b; k++) {
      uint32_t r = ds_arr_get(ds, mq, k);
      double cmd, art, type;
      bool ok = r != kNoNode && dn_type(ds->nodes[r]) == DT_OBJ && ds_number_of(ds, ds_obj_get(ds, r, "command", 7), &cmd) &&
                ds_number_of(ds, ds_obj_get(ds, r, "art", 3), &art) && ds_number_of(ds, ds_obj_get(ds, r, "type", 4), &type);
      ok = ok && cmd == std::floor(cmd) && cmd >= 0 && cmd < 64 && art == std::floor(art) && art >= -1 && art < 4096 &&
           (type == 9 || type == 10);
      for (int j = 0; ok && j < c.ncmd; j++) ok = c.cmd[j].command != (int32_t)cmd;
      if (!ok) {
        snprintf(why, whyn, "character %s: %s.json martial_query entry %u: command 0-63 (each once), art a number "
                 "(-1: none), type 9 or 10", c.name, cmd_file, (unsigned)k + 1);
        return false;
      }
      c.cmd[c.ncmd++] = {(int32_t)cmd, (int32_t)art, (int32_t)type};
    }
  }
  return true;
}

// The state record's layout tag (12 bits): what makes slot numbers and motion ids mean the same on two machines (the
// states' ids in slot order, each one's motion, the named motions); a remote copy with another tag runs no display
static uint16_t char_layout_tag(const HostChar& c) {
  uint32_t h = 2166136261u;
  auto mix = [&](const void* p, size_t n) {
    for (size_t i = 0; i < n; i++) h = (h ^ ((const uint8_t*)p)[i]) * 16777619u;
  };
  mix(c.tmpl, strlen(c.tmpl) + 1);
  for (int i = 0; i < c.nstates; i++) {
    mix(c.states[i].id, strlen(c.states[i].id) + 1);
    mix(&c.states[i].motion, sizeof c.states[i].motion);
  }
  for (int i = 0; i < c.nmotions; i++) {
    mix(c.motions[i].name, strlen(c.motions[i].name) + 1);
    mix(&c.motions[i].id, sizeof c.motions[i].id);
  }
  for (int i = 0; i < c.nborrow; i++) {   // (v0.31: a borrowed move's slot means the same donor state on both machines;
    const CharBorrow& bo = c.borrow[i];   //  no borrows: the tag is the one before v0.31)
    mix(bo.name, strlen(bo.name) + 1);
    mix(&bo.donor, sizeof bo.donor);
    mix(&bo.state, sizeof bo.state);
  }
  return (uint16_t)((h ^ (h >> 12) ^ (h >> 24)) & 0xFFF);
}

// The borrowed moves' remap targets given by name: a script state's or a borrowed move's base state (after the scripts
// declared their states). False and *why: a name the character doesn't have
static int char_target(const HostChar& c, const char* s, size_t n, bool is_id, bool isint, int64_t v);
static bool char_borrow_resolve(HostChar& c, char* why, size_t whyn) {
  for (int i = 0; i < c.nborrow; i++) {
    CharBorrow& bo = c.borrow[i];
    for (int k = 0; k < bo.nremap; k++) {
      if (!bo.remap_name[k][0]) continue;
      int to = char_target(c, bo.remap_name[k], strlen(bo.remap_name[k]), true, false, 0);
      if (!to)
        return snprintf(why, whyn, "character %s: borrow '%s': remap %d -> '%s' is not one of its script states or "
                        "borrowed moves", c.name, bo.name, (int)bo.remap_from[k], bo.remap_name[k]), false;
      bo.remap_to[k] = (int16_t)to;
    }
  }
  return true;
}

// The `hurt` rules' states (after the scripts declared theirs): each name a script state or borrowed move of the
// character, each number a native state (a script slot's number only where one is declared), never death. False and *why
static bool char_hurt_resolve(HostChar& c, char* why, size_t whyn) {
  const charhost::Template& t = *char_template(c);
  for (int k = 0; k < c.nhurt; k++) {
    CharHurt& h = c.hurt[k];
    int to = h.to_name[0] ? char_target(c, h.to_name, strlen(h.to_name), true, false, 0) : char_target(c, nullptr, 0, false, true, h.to);
    if (!to || to == t.death)
      return snprintf(why, whyn, "character %s: hurt rule %d: state %s%s%s is not one of its states%s", c.name, k + 1,
                      h.to_name[0] ? "'" : "", h.to_name[0] ? h.to_name : "", h.to_name[0] ? "'" : "",
                      to == t.death && to ? " (death can't be a hurt reaction)" : ""), false;
    h.to = (int16_t)to;
    if (h.from) {
      int from = h.from_name[0] ? char_target(c, h.from_name, strlen(h.from_name), true, false, 0)
                                : char_target(c, nullptr, 0, false, true, h.from);
      if (!from)
        return snprintf(why, whyn, "character %s: hurt rule %d: from %s%s%s is not one of its states", c.name, k + 1,
                        h.from_name[0] ? "'" : "", h.from_name[0] ? h.from_name : "", h.from_name[0] ? "'" : ""), false;
      h.from = (int16_t)from;
    }
  }
  return true;
}

// After the scripts loaded: every state the data lists was declared (false and *why: the load is refused); the
// state record's layout tags
static bool char_check_declared(Mod& m, char* why, size_t whyn) {
  for (int i = 0; i < m.nchars; i++) {
    HostChar& c = m.chars[i];
    if (c.norder && c.nstates != c.norder) {
      snprintf(why, whyn, "character %s: \"states\" lists %d script states, the scripts declare %d with hod.state",
               c.name, c.norder, c.nstates);
      return false;
    }
    if (!char_borrow_resolve(c, why, whyn)) return false;
    if (!char_hurt_resolve(c, why, whyn)) return false;
    if (c.nhurt && m.sink) {   // (the parse result at boot: the set-up's install line follows at each stage)
      char line[240];
      int at = snprintf(line, sizeof line, "behaviour: character %s: %d hurt rule(s) (", c.name, c.nhurt);
      for (int k = 0; k < c.nhurt && at > 0 && at < (int)sizeof line; k++) {
        const CharHurt& h = c.hurt[k];
        if (h.native) at += snprintf(line + at, sizeof line - (size_t)at, "%snative %d", k ? ", " : "", (int)h.native);
        else at += snprintf(line + at, sizeof line - (size_t)at, "%skinds %04X", k ? ", " : "", (unsigned)h.kinds);
        if (at > 0 && at < (int)sizeof line && h.from) at += snprintf(line + at, sizeof line - (size_t)at, " from %d", (int)h.from);
        if (at > 0 && at < (int)sizeof line) at += snprintf(line + at, sizeof line - (size_t)at, " -> %d", (int)h.to);
      }
      if (at > 0 && at < (int)sizeof line) snprintf(line + at, sizeof line - (size_t)at, ")");
      m.sink(line);
    }
    if (c.nborrow && m.sink) {   // (the parse result at boot: the proxy's set-up line follows at each stage)
      char line[240];
      int at = snprintf(line, sizeof line, "behaviour: character %s: %d borrowed move(s) (", c.name, c.nborrow);
      for (int k = 0; k < c.nborrow && at > 0 && at < (int)sizeof line; k++)
        at += snprintf(line + at, sizeof line - (size_t)at, "%s'%s' = %s state %d in slot %d", k ? ", " : "", c.borrow[k].name,
                       charhost::kTemplates[c.borrow[k].donor].name, (int)c.borrow[k].state,
                       char_template(c)->slots[c.borrow[k].slot]);
      if (at > 0 && at < (int)sizeof line) snprintf(line + at, sizeof line - (size_t)at, ")");
      m.sink(line);
    }
    c.layout = char_layout_tag(c);
    memset(c.rec_times, 0, sizeof c.rec_times);
  }
  return true;
}

// --- reading a player -------------------------------------------------------------------------------------------------

static int char_seat_of_guest(uint32_t g) {
  double v;
  return g && game_field(g, PF_CHARACTER, &v) && v >= kFirstHostSeat && v < kFirstHostSeat + kMaxHostChars ? (int)v : -1;
}
// The mod's host character whose seat player h is (nullptr: none), and its player object
static HostChar* char_of_player(Mod& m, uint64_t h, uint32_t* guest = nullptr) {
  uint32_t g = player_guest(h);
  int seat = m.nchars ? char_seat_of_guest(g) : -1;
  if (guest) *guest = g;
  for (int i = 0; seat >= 0 && i < m.nchars; i++)
    if (m.chars[i].seat == seat) return &m.chars[i];
  return nullptr;
}
static bool char_read(uint32_t g, const charhost::Field& f, double* v) { return game_host_rd(g, f.obj, f.off, f.type, v); }
static bool char_read_named(uint32_t g, const charhost::Template& t, const char* name, double* v) {
  const charhost::Field* f = charhost::field_named(t, name, strlen(name));
  return f && char_read(g, *f, v);
}
static const ScriptStateDecl* char_state_of_base(const HostChar& c, int base) {
  const charhost::Template* t = char_template(c);
  int slot = t ? charhost::slot_index(*t, base) : -1;
  for (int i = 0; slot >= 0 && i < c.nstates; i++)
    if (c.states[i].slot == slot) return &c.states[i];
  return nullptr;
}

// A state as an event argument: the script state's id (its interned registry string), else the number
static void char_state_arg(LuaMod* lm, const HostChar& c, int base, EmitArg* a, int* id_refs) {
  const ScriptStateDecl* d = char_state_of_base(c, base);
  int k = d ? (int)(d - c.states) : -1;
  if (k >= 0 && id_refs && id_refs[k] != LUA_NOREF) {
    a->t = EmitArg::REF;
    a->i = id_refs[k];
  } else {
    a->t = EmitArg::INT;
    a->i = base;
  }
  (void)lm;
}

// --- the API (Lua) ------------------------------------------------------------------------------------------------------

static HostChar* char_arg(lua_State* L, Mod& m, int idx, const char* what) {
  if (!m.nchars) return nullptr;
  if (lua_isnoneornil(L, idx)) {
    if (m.nchars == 1) return &m.chars[0];
    luaL_error(L, "%s: this mod has %d host characters: name one (character = \"...\")", what, m.nchars);
  }
  const char* s = luaL_checkstring(L, idx);
  for (int i = 0; i < m.nchars; i++)
    if (!strcmp(m.chars[i].name, s)) return &m.chars[i];
  luaL_error(L, "%s: '%s' is not one of this mod's host characters", what, s);
  return nullptr;
}

// The checks hod.state and WASM hod_state share: the id, a second declaration, the slots left, the data's "states"
// order. The slot it takes, or -1 and *why
static int char_state_slot(const HostChar& c, const char* id, size_t n, char* why, size_t whyn) {
  const charhost::Template& t = *char_template(c);
  if (!id || !char_id_ok(id, n)) return snprintf(why, whyn, "id must be a script-state id (a-z, 0-9, -; up to 40)"), -1;
  for (int i = 0; i < c.nstates; i++)
    if (!strcmp(c.states[i].id, id)) return snprintf(why, whyn, "'%s' is declared twice", id), -1;
  for (int i = 0; i < c.nborrow; i++)   // (v0.31: a borrowed move's name is taken)
    if (strlen(c.borrow[i].name) == n && !memcmp(c.borrow[i].name, id, n))
      return snprintf(why, whyn, "'%s' is the name of a borrowed move", c.borrow[i].name), -1;
  if (c.nstates >= t.nslots - c.nborrow)
    return snprintf(why, whyn, "character %s has all %d of host %s's script-state slots%s", c.name, t.nslots - c.nborrow,
                    t.name, c.nborrow ? " (the rest hold its borrowed moves)" : ""), -1;
  int slot = c.nstates;
  if (c.norder && (slot >= c.norder || strcmp(c.order[slot], id)))
    return snprintf(why, whyn, "'%s' is declared out of the order of the character's \"states\" (slot %d is '%s')", id,
                    slot + 1, slot < c.norder ? c.order[slot] : "-"), -1;
  return slot;
}
// Keeps a checked declaration (no handlers yet: the caller sets them)
static ScriptStateDecl& char_state_put(HostChar& c, int slot, const char* id, size_t n, const CharMotion* motion, bool air) {
  ScriptStateDecl& d = c.states[c.nstates];
  memcpy(d.id, id, n);
  d.id[n] = 0;
  d.slot = (int8_t)slot;
  d.air = air;
  d.motion = motion ? motion->id : (int16_t)-1;
  d.enter = d.update = d.exit = d.display = d.motion_end = LUA_NOREF;
  d.wmod = nullptr;
  d.wenter_args = false;
  for (void*& f : d.wfn) f = nullptr;
  c.nstates++;
  return d;
}

// hod.state{id, enter, update, exit, display, motion_end, motion, cancel, air, character}: at load only
static int api_state(lua_State* L) {
  LuaMod* lm = lm_of(L);
  Mod& m = *lm->mod;
  luaL_checktype(L, 1, LUA_TTABLE);
  if (!lm->load.loading) return luaL_error(L, "hod.state: only while the mod loads");
  if (!m.nchars) return luaL_error(L, "hod.state: this mod has no host character (behaviour.txt character lines)");
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known keys: a typo is an error)
    static const char* const kKeys[] = {"id",     "enter",  "update", "exit", "display", "motion_end",
                                        "motion", "cancel", "air",    "character"};
    bool known = false;
    if (lua_type(L, -2) == LUA_TSTRING)
      for (const char* k : kKeys) known = known || !strcmp(k, lua_tostring(L, -2));
    if (!known) return luaL_error(L, "hod.state: unknown key '%s'", lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
    lua_pop(L, 1);
  }
  lua_getfield(L, 1, "character");
  HostChar* c = char_arg(L, m, lua_gettop(L), "hod.state");
  lua_pop(L, 1);
  lua_getfield(L, 1, "id");
  size_t n = 0;
  const char* id = lua_type(L, -1) == LUA_TSTRING ? lua_tolstring(L, -1, &n) : nullptr;
  char why[200];
  int slot = char_state_slot(*c, id, n, why, sizeof why);
  if (slot < 0) return luaL_error(L, "hod.state: %s", why);
  static const char* const kFns[] = {"enter", "update", "exit", "display", "motion_end"};
  for (const char* k : kFns) {
    int ty = lua_getfield(L, 1, k);
    if (ty != LUA_TNIL && ty != LUA_TFUNCTION) return luaL_error(L, "hod.state: %s must be a function", k);
    lua_pop(L, 1);
  }
  int ty = lua_getfield(L, 1, "motion");
  if (ty != LUA_TNIL && ty != LUA_TSTRING) return luaL_error(L, "hod.state: motion must be a motion name");
  const CharMotion* motion = ty == LUA_TSTRING ? char_motion_named(*c, lua_tostring(L, -1)) : nullptr;
  if (ty == LUA_TSTRING && !motion)
    return luaL_error(L, "hod.state: motion '%s' is not one of character %s's motions", lua_tostring(L, -1), c->name);
  lua_pop(L, 1);
  ty = lua_getfield(L, 1, "cancel");
  if (ty != LUA_TNIL && ty != LUA_TTABLE) return luaL_error(L, "hod.state: cancel must be a table");
  lua_pop(L, 1);
  lua_getfield(L, 1, "air");
  bool air = lua_toboolean(L, -1);
  lua_pop(L, 1);
  // phase 1 done: the references (luaL_ref may raise: before anything is kept)
  int refs[5];
  for (int k = 0; k < 5; k++) {
    lua_getfield(L, 1, kFns[k]);
    refs[k] = lua_isnil(L, -1) ? (lua_pop(L, 1), LUA_NOREF) : luaL_ref(L, LUA_REGISTRYINDEX);
  }
  lua_pushvalue(L, -1);   // (the id string, interned: the state events push it with no allocation)
  int id_ref = luaL_ref(L, LUA_REGISTRYINDEX);
  lua_pop(L, 1);
  bh_engine_enter(L);
  lm->char_id_refs[c - m.chars][c->nstates] = id_ref;
  ScriptStateDecl& d = char_state_put(*c, slot, id, n, motion, air);
  d.enter = refs[0], d.update = refs[1], d.exit = refs[2], d.display = refs[3], d.motion_end = refs[4];
  bh_engine_leave(L);
  return 0;
}

// The base state of hod.set_state's second argument for character c (0: not one)
static int char_target(const HostChar& c, const char* s, size_t n, bool is_id, bool isint, int64_t v) {
  const charhost::Template& t = *char_template(c);
  if (is_id) {
    for (int i = 0; i < c.nstates; i++)
      if (strlen(c.states[i].id) == n && !memcmp(c.states[i].id, s, n)) return t.slots[c.states[i].slot];
    for (int i = 0; i < c.nborrow; i++)   // (v0.31: a borrowed move by its name)
      if (strlen(c.borrow[i].name) == n && !memcmp(c.borrow[i].name, s, n)) return t.slots[c.borrow[i].slot];
    return 0;
  }
  if (!isint || v < 1 || v >= t.count) return 0;
  int slot = charhost::slot_index(t, (int)v);
  if (slot >= 0) {   // (a slot number names a script state only when one is declared there, or a borrowed move)
    bool declared = false;
    for (int i = 0; i < c.nstates; i++) declared = declared || c.states[i].slot == slot;
    for (int i = 0; i < c.nborrow; i++) declared = declared || c.borrow[i].slot == slot;
    if (!declared) return 0;
  }
  return (int)v;
}
static int char_state_target(lua_State* L, const HostChar& c, int idx) {
  size_t n = 0;
  const char* s = lua_type(L, idx) == LUA_TSTRING ? lua_tolstring(L, idx, &n) : nullptr;
  int isint = 0;
  lua_Integer v = s ? 0 : lua_tointegerx(L, idx, &isint);
  return char_target(c, s, n, s != nullptr, isint != 0, (int64_t)v);
}
static bool char_owner(uint32_t g) {
  double v;
  return game_field(g, PF_LOCAL, &v) && v != 0;
}

// hod.set_state(p, id | n) -> bool: the mod's own character, this machine's player
static int api_set_state(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.set_state: the first argument must be a player handle");
  if (lua_type(L, 2) != LUA_TSTRING && !lua_isinteger(L, 2))
    return luaL_error(L, "hod.set_state: the state must be a script state's id or a state number");
  if (lm->cur_event == EV_HURT_REACT)   // (the handler's return value is the answer: hurt_react, bh_character.h)
    return luaL_error(L, "hod.set_state: not inside hurt_react (return {state = ...} instead)");
  bh_engine_enter(L);
  uint32_t g = 0;
  HostChar* c = char_of_player(*lm->mod, h, &g);
  int target = c && !c->fallen.load() ? char_state_target(L, *c, 2) : 0;
  bool ok = target && char_owner(g) && game_host_wr(g, charhost::FO_CTRL, 580, charhost::FT_I32, target) &&
            game_host_wr(g, charhost::FO_CTRL, 588, charhost::FT_I32, 0);
  bh_engine_leave(L);
  if (!c && lm->mod->nchars == 0) return luaL_error(L, "hod.set_state: this mod has no host character");
  lua_pushboolean(L, ok);
  return 1;
}

// hod.hurt_rule{character, kind | native, from, state}: one `hurt` rule (char_hurt_add; after the entry's "hurt" list),
// while the mod loads only. Its states are checked once the scripts have declared theirs (a bad one refuses the load)
static int api_hurt_rule(lua_State* L) {
  LuaMod* lm = lm_of(L);
  Mod& m = *lm->mod;
  luaL_checktype(L, 1, LUA_TTABLE);
  if (!lm->load.loading) return luaL_error(L, "hod.hurt_rule: only while the mod loads");
  if (!m.nchars) return luaL_error(L, "hod.hurt_rule: this mod has no host character (behaviour.txt character lines)");
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known keys: a typo is an error)
    static const char* const kKeys[] = {"character", "kind", "native", "from", "state"};
    bool known = false;
    if (lua_type(L, -2) == LUA_TSTRING)
      for (const char* k : kKeys) known = known || !strcmp(k, lua_tostring(L, -2));
    if (!known)
      return luaL_error(L, "hod.hurt_rule: unknown key '%s'", lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
    lua_pop(L, 1);
  }
  lua_getfield(L, 1, "character");
  HostChar* c = char_arg(L, m, lua_gettop(L), "hod.hurt_rule");
  lua_pop(L, 1);
  CharHurtSpec sp{};
  bool ok = true;
  int ty = lua_getfield(L, 1, "kind");   // (stays on the stack with the others: their strings live until the add)
  if (ty == LUA_TSTRING) {
    ok = !strcmp(lua_tostring(L, -1), "any");
    sp.kinds = kHurtKindsAny;
  } else if (ty == LUA_TNUMBER) {
    ok = (sp.kinds = char_hurt_kind_bit(lua_tonumber(L, -1))) != 0;
  } else if (ty == LUA_TTABLE) {
    lua_Integer n = (lua_Integer)lua_rawlen(L, -1);
    ok = n >= 1 && n <= 13;
    for (lua_Integer i = 1; ok && i <= n; i++) {
      lua_rawgeti(L, -1, i);
      uint16_t bit = lua_type(L, -1) == LUA_TNUMBER ? char_hurt_kind_bit(lua_tonumber(L, -1)) : 0;
      lua_pop(L, 1);
      ok = bit != 0;
      sp.kinds |= bit;
    }
  } else if (ty != LUA_TNIL) {
    ok = false;
  }
  if (!ok) return luaL_error(L, "hod.hurt_rule: kind must be 1-13, a list of those, or \"any\"");
  ty = lua_getfield(L, 1, "native");
  if (ty != LUA_TNIL) {
    int isint = 0;
    lua_Integer v = lua_tointegerx(L, -1, &isint);
    if (!isint || v < 26 || v > 30) return luaL_error(L, "hod.hurt_rule: native must be 26-30 (TryHurt's reaction)");
    sp.native = (int)v;
  }
  auto state_of = [&](const char* key, const char** str, size_t* len, double* num) {
    int t = lua_getfield(L, 1, key);
    if (t == LUA_TSTRING) return *str = lua_tolstring(L, -1, len), 1;
    if (t == LUA_TNUMBER) return *num = lua_tonumber(L, -1), 1;
    return t == LUA_TNIL ? 0 : -1;
  };
  int got = state_of("from", &sp.from_s, &sp.from_len, &sp.from_n);
  sp.from_given = got > 0;
  if (got < 0 || state_of("state", &sp.to_s, &sp.to_len, &sp.to_n) <= 0)
    return luaL_error(L, "hod.hurt_rule: state (and from) must be a script state's id or a native state number");
  char why[240];
  bh_engine_enter(L);   // (phase 2: plain C)
  ok = char_hurt_add(*c, sp, "hod.hurt_rule", why, sizeof why);
  bh_engine_leave(L);
  if (!ok) return luaL_error(L, "hod.hurt_rule: %s", why);
  return 0;
}

// hod.character(p) -> the mod's local name for p's character, or nil
static int api_character(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.character: the argument must be a player handle");
  bh_engine_enter(L);
  HostChar* c = char_of_player(*lm->mod, h);
  bh_engine_leave(L);
  if (c) lua_pushstring(L, c->name);
  else lua_pushnil(L);
  return 1;
}

static bool char_grounded(uint32_t g, const charhost::Template& t, bool* out) {
  double v;
  if (!char_read_named(g, t, "air_mode", &v)) return false;
  *out = charhost::in_list(t.grounded, t.ngrounded, (int)v);
  return true;
}
// hod.grounded(p) -> bool, or nil (not one of the mod's host characters, or unreadable)
static int api_grounded(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.grounded: the argument must be a player handle");
  bh_engine_enter(L);
  uint32_t g = 0;
  HostChar* c = char_of_player(*lm->mod, h, &g);
  bool on = false, ok = c && char_grounded(g, *char_template(*c), &on);
  bh_engine_leave(L);
  if (ok) lua_pushboolean(L, on);
  else lua_pushnil(L);
  return 1;
}

// hod.native_off(p, group, off) -> bool: the mod's own character, this machine's player (the group's switch)
static int api_native_off(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  size_t n = 0;
  const char* name = luaL_checklstring(L, 2, &n);
  luaL_checktype(L, 3, LUA_TBOOLEAN);
  bool off = lua_toboolean(L, 3);
  if (!h) return luaL_error(L, "hod.native_off: the first argument must be a player handle");
  bh_engine_enter(L);
  uint32_t g = 0;
  HostChar* c = char_of_player(*lm->mod, h, &g);
  int grp = c ? charhost::group_index(*char_template(*c), name, n) : -1;
  bool ok = grp >= 0 && char_owner(g) && !c->fallen.load();
  if (ok && !off && char_template(*c)->off[grp].required) ok = false;   // (a required group stays off)
  if (ok) {
    uint32_t bit = 1u << grp;
    if (off) c->off_now.fetch_or(bit);
    else c->off_now.fetch_and(~bit);
  }
  bh_engine_leave(L);
  if (c && grp < 0) return luaL_error(L, "hod.native_off: host %s has no group '%s'", char_template(*c)->name, name);
  lua_pushboolean(L, ok);
  return 1;
}

// hod.play_motion(p, name) -> bool: the mod's own character (any copy: a remote one's display handler shows it too):
// requests the named motion as the module's own code does (ctrl+584; the base update starts its animation)
static int api_play_motion(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  const char* name = luaL_checkstring(L, 2);
  if (!h) return luaL_error(L, "hod.play_motion: the first argument must be a player handle");
  bh_engine_enter(L);
  uint32_t g = 0;
  HostChar* c = char_of_player(*lm->mod, h, &g);
  const CharMotion* mo = c ? char_motion_named(*c, name) : nullptr;
  bool ok = mo && !c->fallen.load() && game_host_wr(g, charhost::FO_CTRL, charhost::kMotionAt, charhost::FT_U32, mo->id) &&
            game_host_wr(g, charhost::FO_CTRL, charhost::kRateAt, charhost::FT_F32, mo->speed);   // (its speed, v0.26)
  bh_engine_leave(L);
  if (!c && lm->mod->nchars == 0) return luaL_error(L, "hod.play_motion: this mod has no host character");
  if (c && !mo) return luaL_error(L, "hod.play_motion: '%s' is not one of character %s's motions", name, c->name);
  lua_pushboolean(L, ok);
  return 1;
}

// hod.motion_map(p, {[motion id] = anim, ...} | nil) -> bool (K7 C4 prep, DSS_PLAN step 2): the mod's own character
// (any copy): word 0 of the player's own motion table copy (the .opd animation a native motion id plays) for each id
// in the map, held from the player's next hold (charhost.h, right after before_update: the same update when set there); the whole map is replaced by each call,
// an id that leaves it (or nil: all) gets back the word it had before the first change; at most 16 entries, ids
// within the template's motion table, anims 0-65535. Like Dana's Animations(), a motion already playing keeps its
// animation until it starts again. Cleared once the character falls (the words come back).
static int api_motion_map(lua_State* L) {
  LuaMod* lm = lm_of(L);
  const char* fn = "hod.motion_map";
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "%s: the first argument must be a player handle", fn);
  uint32_t ent[kMaxMotionMap] = {};
  int n = 0;
  bool has_map = !lua_isnoneornil(L, 2);
  if (has_map) luaL_checktype(L, 2, LUA_TTABLE);
  bh_engine_enter(L);
  HostChar* c = char_of_player(*lm->mod, h);
  const charhost::Template* t = c ? char_template(*c) : nullptr;
  const char* bad = nullptr;
  if (c && t && has_map) {
    lua_pushnil(L);
    while (lua_next(L, 2)) {
      int ik = 0, iv = 0;
      lua_Integer k = lua_tointegerx(L, -2, &ik), v = lua_tointegerx(L, -1, &iv);
      lua_pop(L, 1);
      if (lua_type(L, -1) != LUA_TNUMBER || !ik || !iv || k < 0 || k >= t->motion_count || v < 0 || v > 65535) {
        bad = "entries are {[motion id] = anim}: ids within the template's motion table, anims 0-65535";
        lua_pop(L, 1);
        break;
      }
      if (n >= kMaxMotionMap) {
        bad = "at most 16 entries";
        lua_pop(L, 1);
        break;
      }
      ent[n++] = ((uint32_t)(k + 1) << 16) | (uint32_t)v;
    }
  }
  bool ok = c && t && !bad && !c->fallen.load();
  if (ok)
    for (int i = 0; i < kMaxMotionMap; i++) c->mmap[i].store(ent[i], std::memory_order_relaxed);
  bh_engine_leave(L);
  if (!c && lm->mod->nchars == 0) return luaL_error(L, "%s: this mod has no host character", fn);
  if (bad) return luaL_error(L, "%s: %s", fn, bad);
  lua_pushboolean(L, ok);
  return 1;
}

// hod.mute_native_voice(p, on) -> bool: the mod's own character (any copy): the seat's voice cue (the template's
// voice_cue slot) answers "silent" while on, for every copy of the character; the native voice is back once it falls
static int api_mute_native_voice(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  luaL_checktype(L, 2, LUA_TBOOLEAN);
  bool on = lua_toboolean(L, 2);
  if (!h) return luaL_error(L, "hod.mute_native_voice: the first argument must be a player handle");
  bh_engine_enter(L);
  HostChar* c = char_of_player(*lm->mod, h);
  bool ok = c && !c->fallen.load() && char_template(*c)->voice_entry > 0;
  if (ok) c->mute_voice.store(on);
  bh_engine_leave(L);
  if (!c && lm->mod->nchars == 0) return luaL_error(L, "hod.mute_native_voice: this mod has no host character");
  lua_pushboolean(L, ok);
  return 1;
}

// hod.facing(p, dir) -> bool: the mod's own character, this machine's player: turns it (dir 1 right, -1 left) as
// the module's own turn does (ctrl vtable entry 15 on both templates is `stw r4,0x250(r3)`: ctrl+592, 1 = left)
static int api_facing(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  int isint = 0;
  lua_Integer dir = lua_tointegerx(L, 2, &isint);
  if (!h) return luaL_error(L, "hod.facing: the first argument must be a player handle");
  if (!isint || (dir != 1 && dir != -1)) return luaL_error(L, "hod.facing: the direction must be 1 (right) or -1 (left)");
  bh_engine_enter(L);
  uint32_t g = 0;
  HostChar* c = char_of_player(*lm->mod, h, &g);
  bool ok = c && !c->fallen.load() && char_owner(g) &&
            game_host_wr(g, charhost::FO_CTRL, kCharFacingAt, charhost::FT_U32, dir == -1 ? 1 : 0);
  bh_engine_leave(L);
  if (!c && lm->mod->nchars == 0) return luaL_error(L, "hod.facing: this mod has no host character");
  lua_pushboolean(L, ok);
  return 1;
}

// hod.is_replay() -> bool: true inside a display handler (a remote copy's script state: draw and sounds only)
static int api_is_replay(lua_State* L) {
  lua_pushboolean(L, lm_is_replay(L));
  return 1;
}

// The host fields of hod.get / hod.set beyond the template's own: velocity, move.*, grounded/crouching/seat
enum CharExtra : int { CX_NONE = -1, CX_VX = 0, CX_VY, CX_GROUNDED, CX_CROUCHING, CX_SEAT, CX_WALK, CX_JUMP, CX_GRAVITY,
                       CX_AIR_JUMPS };
static int char_extra_of(const char* s, size_t n) {
  static const char* const k[] = {"velocity.x", "velocity.y", "grounded", "crouching", "seat", "move.walk_speed",
                                  "move.jump_velocity", "move.gravity_scale", "move.air_jumps_max"};
  for (int i = 0; i < (int)(sizeof k / sizeof k[0]); i++)
    if (strlen(k[i]) == n && !memcmp(k[i], s, n)) return i;
  return CX_NONE;
}
static const char* const kScaleField[3] = {"walk_base", "jump_vy", "jump_g"};
static const double kVelMax = 3000;   // (v0.3 A: px/s)

// A host field of the mod's character p (hod.get / WASM get_num): 1 read into *v (*ty 0 a number, 1 a bool, 2 an
// integer), 0 unreadable now, -1 not a host field of the mod's character p (the caller goes on to its own fields)
static int char_field_get(Mod& m, uint64_t h, const char* name, size_t n, double* v, int* ty) {
  if (!m.nchars) return -1;
  uint32_t g = 0;
  HostChar* c = char_of_player(m, h, &g);
  const charhost::Template* t = c ? char_template(*c) : nullptr;
  const charhost::Field* f = t ? charhost::field_named(*t, name, n) : nullptr;
  int x = t && !f ? char_extra_of(name, n) : CX_NONE;
  if (!f && x == CX_NONE) return -1;
  bool ok = false, is_bool = false, is_int = false;
  *v = 0;
  if (f) {
    ok = char_read(g, *f, v);
    is_int = f->type != charhost::FT_F32;
  } else if (x == CX_VX || x == CX_VY) {
    ok = game_host_rd(g, charhost::FO_BODY, x == CX_VX ? 336 : 340, charhost::FT_F32, v);
  } else if (x == CX_GROUNDED) {
    bool on = false;
    ok = char_grounded(g, *t, &on), *v = on, is_bool = true;
  } else if (x == CX_CROUCHING) {
    ok = char_read_named(g, *t, "state", v), *v = charhost::in_list(t->crouch, t->ncrouch, (int)*v), is_bool = true;
  } else if (x == CX_SEAT) {
    ok = true, *v = c->seat, is_int = true;
  } else if (x >= CX_WALK && x <= CX_GRAVITY) {
    const charhost::Field* sf = charhost::field_named(*t, kScaleField[x - CX_WALK], strlen(kScaleField[x - CX_WALK]));
    ok = sf && sf->def != 0 && char_read(g, *sf, v), *v = ok ? *v / sf->def : 0;
  } else if (x == CX_AIR_JUMPS) {
    int8_t a = c->air_jumps_now.load();
    ok = true, *v = a < 0 ? t->aj_native : a, is_int = true;
  }
  *ty = is_bool ? 1 : is_int ? 2 : 0;
  return ok ? 1 : 0;
}
// hod.get(p, name) for a host field: pushes 1 value (nil: unreadable now) and returns 1; -1 when name is not a host
// field of the mod's character p (the caller goes on to its own fields)
static int char_get_field(lua_State* L, uint64_t h, const char* name, size_t n) {
  LuaMod* lm = lm_of(L);
  if (!lm->mod->nchars) return -1;
  bh_engine_enter(L);
  double v = 0;
  int ty = 0, r = char_field_get(*lm->mod, h, name, n, &v, &ty);
  bh_engine_leave(L);
  if (r < 0) return -1;
  if (!r) lua_pushnil(L);
  else if (ty == 1) lua_pushboolean(L, v != 0);
  else if (ty == 2) lua_pushinteger(L, (lua_Integer)v);
  else lua_pushnumber(L, v);
  return 1;
}

// hod.set / WASM set: a host character's writable field (the mod's own character, this machine's player): the
// template's owner_write fields (range-checked), velocity.x/y, move.* (scales of the native value). The write's
// result, or false with *refuse (the call raises / traps) when the field or value is never allowed.
static bool char_field_set(Mod& m, uint64_t h, const char* name, size_t n, double v, const char** refuse) {
  uint32_t g = 0;
  HostChar* c = m.nchars ? char_of_player(m, h, &g) : nullptr;
  const charhost::Template* t = c ? char_template(*c) : nullptr;
  const charhost::Field* f = t ? charhost::field_named(*t, name, n) : nullptr;
  int x = t && !f ? char_extra_of(name, n) : CX_NONE;
  bool ok = false;
  bool owner = c && char_owner(g) && !c->fallen.load();
  *refuse = nullptr;
  if (!c) *refuse = "only a host character's fields of this mod's own characters";
  else if (f && f->access != charhost::FA_OWNER_WRITE) *refuse = "that field is read-only";
  else if (f && !(v >= f->lo && v <= f->hi)) *refuse = "the value is out of the field's range";
  else if (!f && (x == CX_VX || x == CX_VY) && !(v >= -kVelMax && v <= kVelMax)) *refuse = "velocity is -3000..3000 px/s";
  else if (!f && x >= CX_WALK && x <= CX_GRAVITY && !(v >= t->move_lo && v <= t->move_hi)) *refuse = "a move scale is out of range";
  else if (!f && x == CX_AIR_JUMPS && !(v == std::floor(v) && v >= 0 && v <= t->aj_max)) *refuse = "move.air_jumps_max is out of range";
  else if (!f && (x == CX_NONE || x == CX_GROUNDED || x == CX_CROUCHING || x == CX_SEAT)) *refuse = "not a writable host field";
  if (!*refuse && owner) {
    if (f) {
      ok = game_host_wr(g, f->obj, f->off, f->type, v);
    } else if (x == CX_VX || x == CX_VY) {   // (the x/y velocity and its acceleration: Q5)
      ok = game_host_wr(g, charhost::FO_BODY, x == CX_VX ? 336 : 340, charhost::FT_F32, v) &&
           game_host_wr(g, charhost::FO_BODY, x == CX_VX ? 344 : 348, charhost::FT_F32, 0);
    } else if (x >= CX_WALK && x <= CX_GRAVITY) {
      const charhost::Field* sf = charhost::field_named(*t, kScaleField[x - CX_WALK], strlen(kScaleField[x - CX_WALK]));
      ok = sf && game_host_wr(g, sf->obj, sf->off, sf->type, sf->def * v);
    } else if (x == CX_AIR_JUMPS) {
      c->air_jumps_now.store((int8_t)v);
      ok = true;
    }
  }
  return ok;
}
// hod.set(h, name, v) -> bool
static int api_set(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  size_t n = 0;
  const char* name = lua_type(L, 2) == LUA_TSTRING ? lua_tolstring(L, 2, &n) : nullptr;
  if (!h) return luaL_error(L, "hod.set: the first argument must be a player handle");
  if (!name) return luaL_error(L, "hod.set: the field must be a name");
  double v = luaL_checknumber(L, 3);
  if (!std::isfinite(v)) return luaL_error(L, "hod.set: the value must be a finite number");
  bh_engine_enter(L);
  const char* refuse = nullptr;
  bool ok = char_field_set(*lm->mod, h, name, n, v, &refuse);
  bh_engine_leave(L);
  if (refuse) return luaL_error(L, "hod.set('%s'): %s", name, refuse);
  lua_pushboolean(L, ok);
  return 1;
}

// The character filter (player_match, bh_api.h): true when player h is the mod's character `name`
static bool char_filter_match(Mod& m, uint64_t h, const char* name) {
  HostChar* c = char_of_player(m, h);
  return c && !strcmp(c->name, name);
}

// CH-2: the first time the seat's mod is seen off (here or by the undo): fallen, one log line. True: it is off.
static void char_fallen_note(Mod& m) {
  bool any = false;
  for (int i = 0; i < m.nchars; i++) any |= !m.chars[i].fallen.exchange(true);
  if (!any || !m.sink) return;
  char line[160];   // (the sink directly: the Mod Loader matches this line, so the engine log's cap never drops it)
  snprintf(line, sizeof line, "%s: scripts stopped; playing on the host's own moves", m.id);
  m.sink(line);
}

// --- the API (WebAssembly; v0.23 C, H5 part 4) -------------------------------------------------------------------------
//   hod_state(opts ptr, len, enter, update, exit, display) -> i32: hod.state, in hod_init only. opts: a JSON object
//     {"id", "motion", "air", "character", "cancel"} (Lua's keys but the functions; "cancel" is taken, as Lua's). The
//     callbacks are table indices, -1 none: enter(p, from) returning nothing or an i32 (the state record's two args,
//     a | b << 8, each 0-255), update(p, f64 dt), exit(p, to), display(p, a, b) (a = b = -1 without the record). A
//     state as an i32: a native number, a script state -(its declaration index + 1), 0 none (exit's nil). 1: kept;
//     every refusal traps (the load fails, as `on`'s).
//   set_state(p, id ptr, len, n) -> i32: hod.set_state (len 0: the state number n)
//   play_motion(p, name ptr, len) -> i32 (an unknown name traps); facing(p, dir) -> i32; is_replay() -> i32

static bool char_wasm_sig(IM3Function f, int ret, const char* args) {
  if (!f || (int)m3_GetRetCount(f) != ret || (ret && m3_GetRetType(f, 0) != c_m3Type_i32)) return false;
  uint32_t n = (uint32_t)strlen(args);
  if (m3_GetArgCount(f) != n) return false;
  for (uint32_t i = 0; i < n; i++)
    if (m3_GetArgType(f, i) != (args[i] == 'F' ? c_m3Type_f64 : c_m3Type_i32)) return false;
  return true;
}

// The options' parse and checks (false + *why); the declaration is kept by the caller
struct CharWasmOpts {
  char id[41];
  size_t n;
  bool air;
  const CharMotion* motion;
  HostChar* c;
};
static bool char_wasm_opts(Mod& m, const char* s, size_t len, CharWasmOpts* o, char* why, size_t whyn) {
  memset(o, 0, sizeof *o);
  DataSet* ds = data_new(&m);
  if (!ds) return snprintf(why, whyn, "no memory"), false;
  char jwhy[120];
  bool ok = data_add(ds, "opts", (const uint8_t*)s, len, jwhy, sizeof jwhy);
  if (!ok) snprintf(why, whyn, "the options are not JSON: %s", jwhy);
  uint32_t root = ok ? ds->files[0].root : kNoNode;
  if (ok && dn_type(ds->nodes[root]) != DT_OBJ) ok = false, snprintf(why, whyn, "the options must be a JSON object");
  for (uint32_t k = 0; ok && k < ds->nodes[root].u.b; k++) {   // (only known keys: a typo is an error, as Lua's)
    uint32_t kn;
    const char* ks = ds_str(ds, ds->nodes[ds->kids[ds->nodes[root].u.a + k]].key, &kn);
    static const char* const kKeys[] = {"id", "motion", "air", "character", "cancel"};
    bool known = false;
    for (const char* kk : kKeys) known = known || (strlen(kk) == kn && !memcmp(kk, ks, kn));
    if (!known) ok = false, snprintf(why, whyn, "unknown key '%.*s'", (int)(kn > 40 ? 40 : kn), ks);
  }
  auto node = [&](const char* k) { return ds_obj_get(ds, root, k, strlen(k)); };
  auto str = [&](const char* k, uint32_t* n) -> const char* {
    uint32_t x = node(k);
    if (x == kNoNode || dn_type(ds->nodes[x]) != DT_STR) return nullptr;
    return ds_str(ds, ds->nodes[x].u.a, n);
  };
  uint32_t n = 0;
  if (ok) {   // the character
    const char* ch = str("character", &n);
    if (node("character") != kNoNode && !ch) ok = false, snprintf(why, whyn, "character must be a string");
    else if (!ch && m.nchars != 1)
      ok = false, snprintf(why, whyn, "this mod has %d host characters: name one (\"character\")", m.nchars);
    for (int i = 0; ok && i < m.nchars && !o->c; i++)
      if (!ch || (strlen(m.chars[i].name) == n && !memcmp(m.chars[i].name, ch, n))) o->c = &m.chars[i];
    if (ok && !o->c)
      ok = false, snprintf(why, whyn, "'%.*s' is not one of this mod's host characters", (int)(n > 40 ? 40 : n), ch);
  }
  if (ok) {   // the id (its rule: char_state_slot)
    const char* id = str("id", &n);
    if (!id || n > 40) ok = false, snprintf(why, whyn, "id must be a script-state id (a-z, 0-9, -; up to 40)");
    else memcpy(o->id, id, n), o->id[n] = 0, o->n = n;
  }
  if (ok && node("motion") != kNoNode) {
    const char* mo = str("motion", &n);
    char name[41];
    if (!mo || n > 40 || memchr(mo, 0, n)) {
      ok = false, snprintf(why, whyn, "motion must be a motion name");
    } else {
      memcpy(name, mo, n), name[n] = 0;
      o->motion = char_motion_named(*o->c, name);
      if (!o->motion) ok = false, snprintf(why, whyn, "motion '%s' is not one of character %s's motions", name, o->c->name);
    }
  }
  if (ok && node("air") != kNoNode) {
    DType t = dn_type(ds->nodes[node("air")]);
    if (t != DT_TRUE && t != DT_FALSE) ok = false, snprintf(why, whyn, "air must be true or false");
    o->air = t == DT_TRUE;
  }
  if (ok && node("cancel") != kNoNode && dn_type(ds->nodes[node("cancel")]) != DT_OBJ)
    ok = false, snprintf(why, whyn, "cancel must be an object");
  data_free(ds);
  return ok;
}

m3ApiRawFunction(wapi_hod_state) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, opts);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(int32_t, fn0);
  m3ApiGetArg(int32_t, fn1);
  m3ApiGetArg(int32_t, fn2);
  m3ApiGetArg(int32_t, fn3);
  int32_t fn[4] = {fn0, fn1, fn2, fn3};
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  Mod& m = *wm->mod;
  if (len < 2 || len > 1024) m3ApiTrap("hod.hod_state: options of 2-1024 bytes");
  m3ApiCheckMem(opts, (size_t)len);
  if (!m.loading) m3ApiTrap("hod.hod_state: only in hod_init");
  if (!m.nchars) m3ApiTrap("hod.hod_state: this mod has no host character (behaviour.txt character lines)");
  if (!wm_pay(runtime, (uint64_t)kDataNodeCost * 16 + (uint64_t)len / 16)) m3ApiTrap(wm_pay_trap(runtime));
  char why[200] = "";
  CharWasmOpts o;
  int slot = -1;
  if (char_wasm_opts(m, opts, (size_t)len, &o, why, sizeof why)) slot = char_state_slot(*o.c, o.id, o.n, why, sizeof why);
  IM3Function f[4] = {};
  static const char* const kSigs[4] = {"ii", "iF", "ii", "iii"};
  static const char* const kNames[4] = {"enter", "update", "exit", "display"};
  bool enter_args = false;
  for (int k = 0; slot >= 0 && k < 4; k++) {
    if (fn[k] == -1) continue;
    if (fn[k] < 0 || m3_GetTableFunction(&f[k], wm->module, (uint32_t)fn[k]) || !f[k]) {
      snprintf(why, sizeof why, "no function at %s's table index", kNames[k]);
      slot = -1;
    } else if (k == 0 && char_wasm_sig(f[k], 1, kSigs[0])) {
      enter_args = true;
    } else if (!char_wasm_sig(f[k], 0, kSigs[k])) {
      snprintf(why, sizeof why, "%s must be %s(%s)", kNames[k], k == 0 ? "v or i" : "v", kSigs[k]);
      slot = -1;
    }
  }
  if (slot < 0) {
    mod_log(m, "hod.hod_state: %s", why);
    m3ApiTrap("hod.hod_state: refused (the mod's log says why)");
  }
  ScriptStateDecl& d = char_state_put(*o.c, slot, o.id, o.n, o.motion, o.air);
  d.wmod = wm;
  d.wenter_args = enter_args;
  for (int k = 0; k < 4; k++) d.wfn[k] = f[k];
  m3ApiReturn(1);
}

m3ApiRawFunction(wapi_char_set_state) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const char*, id);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(int32_t, n);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (len < 0 || len > 40) m3ApiTrap("hod.set_state: an id of up to 40 bytes (0: the number)");
  if (len) m3ApiCheckMem(id, (size_t)len);
  if (!wm->mod->nchars) m3ApiTrap("hod.set_state: this mod has no host character");
  if (!wh) m3ApiTrap("hod.set_state: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t g = 0;
  HostChar* c = char_of_player(*wm->mod, h, &g);
  int target = c && !c->fallen.load() ? char_target(*c, id, (size_t)len, len > 0, true, n) : 0;
  bool ok = target && char_owner(g) && game_host_wr(g, charhost::FO_CTRL, 580, charhost::FT_I32, target) &&
            game_host_wr(g, charhost::FO_CTRL, 588, charhost::FT_I32, 0);
  m3ApiReturn(ok ? 1 : 0);
}

m3ApiRawFunction(wapi_char_play_motion) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, len);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (len < 1 || len > 40) m3ApiTrap("hod.play_motion: a motion name of 1-40 bytes");
  m3ApiCheckMem(name, (size_t)len);
  if (!wm->mod->nchars) m3ApiTrap("hod.play_motion: this mod has no host character");
  if (!wh) m3ApiTrap("hod.play_motion: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  char nm[41];
  memcpy(nm, name, (size_t)len), nm[len] = 0;
  uint32_t g = 0;
  HostChar* c = char_of_player(*wm->mod, h, &g);
  const CharMotion* mo = c ? char_motion_named(*c, nm) : nullptr;
  if (c && !mo) m3ApiTrap("hod.play_motion: not one of the character's motions");
  bool ok = mo && !c->fallen.load() && game_host_wr(g, charhost::FO_CTRL, charhost::kMotionAt, charhost::FT_U32, mo->id) &&
            game_host_wr(g, charhost::FO_CTRL, charhost::kRateAt, charhost::FT_F32, mo->speed);   // (its speed, v0.26)
  m3ApiReturn(ok ? 1 : 0);
}

m3ApiRawFunction(wapi_char_facing) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, dir);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (dir != 1 && dir != -1) m3ApiTrap("hod.facing: the direction must be 1 (right) or -1 (left)");
  if (!wm->mod->nchars) m3ApiTrap("hod.facing: this mod has no host character");
  if (!wh) m3ApiTrap("hod.facing: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t g = 0;
  HostChar* c = char_of_player(*wm->mod, h, &g);
  bool ok = c && !c->fallen.load() && char_owner(g) &&
            game_host_wr(g, charhost::FO_CTRL, kCharFacingAt, charhost::FT_U32, dir == -1 ? 1 : 0);
  m3ApiReturn(ok ? 1 : 0);
}

m3ApiRawFunction(wapi_char_is_replay) {
  m3ApiReturnType(int32_t);
  m3ApiReturn(wm_is_replay((WasmMod*)m3_GetUserData(runtime)) ? 1 : 0);
}

// --- Lua/WASM parity (user 2026-12-03): the host-character calls that were Lua-only ------------------------------------
//   set(p, name ptr, len, f64 v) -> i32: hod.set (1 written, 0 not now); a field or value never allowed traps
//   character(p, dst, cap) -> i32: the mod's local name of p's character, its length (copied when it fits), 0 nil
//   grounded(p) -> i32: 1 / 0, -1 nil
//   native_off(p, group ptr, len, off) -> i32: hod.native_off; a group the host lacks traps
//   motion_map(p, entries ptr, n) -> i32: hod.motion_map with n (0-16) i32 pairs {motion id, anim}; n 0 is nil (all back)
//   mute_native_voice(p, on) -> i32
// get_num reads the host fields too (bh_game_api.h, char_field_get), as hod.get does.
static bool char_field_known(Mod& m, const char* name, size_t n) {   // (a stale handle's get_num: some character's field)
  if (char_extra_of(name, n) != CX_NONE) return m.nchars > 0;
  for (int i = 0; i < m.nchars; i++)
    if (charhost::field_named(*char_template(m.chars[i]), name, n)) return true;
  return false;
}
m3ApiRawFunction(wapi_char_set) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(double, v);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (len < 1 || len > 48) m3ApiTrap("hod.set: a field name of 1-48 bytes");
  m3ApiCheckMem(name, (size_t)len);
  if (!std::isfinite(v)) m3ApiTrap("hod.set: the value must be a finite number");
  if (!wh) m3ApiTrap("hod.set: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  const char* refuse = nullptr;
  bool ok = char_field_set(*wm->mod, h, name, (size_t)len, v, &refuse);
  if (refuse) {
    mod_log(*wm->mod, "hod.set('%.*s'): %s", len, name, refuse);
    m3ApiTrap("hod.set: refused (the mod's log says why)");
  }
  m3ApiReturn(ok ? 1 : 0);
}
m3ApiRawFunction(wapi_character) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(char*, dst);
  m3ApiGetArg(int32_t, cap);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (cap < 0) m3ApiTrap("hod.character: negative buffer length");
  m3ApiCheckMem(dst, (size_t)cap);
  if (!wh) m3ApiTrap("hod.character: the argument must be a player");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  HostChar* c = h ? char_of_player(*wm->mod, h) : nullptr;
  if (!c) m3ApiReturn(0);
  size_t len = strlen(c->name);
  if (len <= (size_t)cap) memcpy(dst, c->name, len);
  m3ApiReturn((int32_t)len);
}
m3ApiRawFunction(wapi_grounded) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wh) m3ApiTrap("hod.grounded: the argument must be a player");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  uint32_t g = 0;
  HostChar* c = h ? char_of_player(*wm->mod, h, &g) : nullptr;
  bool on = false, ok = c && char_grounded(g, *char_template(*c), &on);
  m3ApiReturn(ok ? (on ? 1 : 0) : -1);
}
m3ApiRawFunction(wapi_native_off) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(int32_t, off);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (len < 1 || len > 40) m3ApiTrap("hod.native_off: a group name of 1-40 bytes");
  m3ApiCheckMem(name, (size_t)len);
  if (off != 0 && off != 1) m3ApiTrap("hod.native_off: off is 1 (off) or 0 (on)");
  if (!wh) m3ApiTrap("hod.native_off: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t g = 0;
  HostChar* c = char_of_player(*wm->mod, h, &g);
  int grp = c ? charhost::group_index(*char_template(*c), name, (size_t)len) : -1;
  if (c && grp < 0) m3ApiTrap("hod.native_off: the host has no such group");
  bool ok = grp >= 0 && char_owner(g) && !c->fallen.load();
  if (ok && !off && char_template(*c)->off[grp].required) ok = false;   // (a required group stays off)
  if (ok) {
    uint32_t bit = 1u << grp;
    if (off) c->off_now.fetch_or(bit);
    else c->off_now.fetch_and(~bit);
  }
  m3ApiReturn(ok ? 1 : 0);
}
m3ApiRawFunction(wapi_motion_map) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const int32_t*, ents);
  m3ApiGetArg(int32_t, n);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (n < 0 || n > kMaxMotionMap) m3ApiTrap("hod.motion_map: at most 16 entries");
  if (n) m3ApiCheckMem(ents, (size_t)n * 8);
  if (!wm->mod->nchars) m3ApiTrap("hod.motion_map: this mod has no host character");
  if (!wh) m3ApiTrap("hod.motion_map: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGetCost * (1 + (uint64_t)n))) m3ApiTrap(wm_pay_trap(runtime));
  HostChar* c = char_of_player(*wm->mod, h);
  const charhost::Template* t = c ? char_template(*c) : nullptr;
  uint32_t ent[kMaxMotionMap] = {};
  for (int i = 0; t && i < n; i++) {
    int32_t pair[2];
    memcpy(pair, ents + 2 * i, sizeof pair);
    if (pair[0] < 0 || pair[0] >= t->motion_count || pair[1] < 0 || pair[1] > 65535)
      m3ApiTrap("hod.motion_map: entries are {motion id, anim}: ids within the template's motion table, anims 0-65535");
    ent[i] = ((uint32_t)(pair[0] + 1) << 16) | (uint32_t)pair[1];
  }
  bool ok = c && t && !c->fallen.load();
  if (ok)
    for (int i = 0; i < kMaxMotionMap; i++) c->mmap[i].store(ent[i], std::memory_order_relaxed);
  m3ApiReturn(ok ? 1 : 0);
}
m3ApiRawFunction(wapi_mute_native_voice) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, on);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (on != 0 && on != 1) m3ApiTrap("hod.mute_native_voice: on is 1 or 0");
  if (!wm->mod->nchars) m3ApiTrap("hod.mute_native_voice: this mod has no host character");
  if (!wh) m3ApiTrap("hod.mute_native_voice: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  HostChar* c = char_of_player(*wm->mod, h);
  bool ok = c && !c->fallen.load() && char_template(*c)->voice_entry > 0;
  if (ok) c->mute_voice.store(on != 0);
  m3ApiReturn(ok ? 1 : 0);
}
