// OpenHoD: the character table as a roster, the game side (chars_game.h).
#include "chars_game.h"

#include <atomic>
#include <cctype>
#include <cstring>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include <rex/kernel/heap.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "../ids/ids_game.h"
#include "../ids/json_min.h"
#include "../ids/registry.h"
#include "../items/items.h"
#include "../items/items_mastery.h"
#include "../ports/char_select.h"
#include "../ports/save_meta.h"
#include "../texts.h"
#include "charpack.h"
#include "declindex.h"
#include "equip.h"
#include "modules.h"
#include "notinstalled.h"
#include "rows.h"
#include "rows_save.h"
#include "select.h"
#include "table_build.h"
#include "wsprites.h"

namespace hod::chars {

namespace {

std::atomic<bool> g_armed{false};

// The build's def files, for matching a record to a package's "characters" declaration (keyed by def path): while the
// builder runs (on its thread only), the def file being read (sub_8259C750's path) and each record made from it
// (sub_8245D4A8's id) are noted.
std::atomic<std::thread::id> g_build_thread{};
std::atomic<bool> g_in_build{false};
std::mutex g_build_mu;
std::string g_def_path;                                   // the def file read last
std::vector<build::Record> g_made;                        // the records that got a build id (table_build.h)
std::set<std::string> g_told;                             // the texts about refused characters shown since Arm
DeclIndex g_decls;                                        // the declarations, read once per build
uint32_t g_next_build_id = 0;                             // the next unique build id (from kBuildIdFirst up)

bool InBuild() {
  return g_in_build.load(std::memory_order_relaxed) &&
         g_build_thread.load(std::memory_order_relaxed) == std::this_thread::get_id();
}

// The number of the package a record is made from: its entry in the game's package list (sub_8245D4A8's r7; 0: the base
// game's own def file), +32.
uint32_t PackageOf(uint8_t* base, uint32_t entry) {
  uint32_t be = 0;
  if (entry) std::memcpy(&be, base + entry + 32, 4);
  return __builtin_bswap32(be);
}

// A record's def file -> the declaring package's UUID for it (declindex.h). (g_build_mu held)
bool MatchDeclaration(const std::string& def_path, uint32_t package, Uuid* out, bool quiet = false) {
  const DeclIndex::Found f = g_decls.Match(def_path, out, package);
  if (f == DeclIndex::Found::kSeveral && !quiet)
    REXLOG_WARN("openhod: chars: {} is declared by more than one package: no UUID", def_path);
  return f == DeclIndex::Found::kOne;
}

// How many characters a package's def file holds, from the file itself (charpack.h SetDefCount).
uint32_t DefCount(uint32_t package, const std::string& path) {
  std::string bytes;
  if (!ids::ReadPackageFile(package, path, &bytes) || bytes.size() < 4) return 0;
  uint32_t be;
  std::memcpy(&be, bytes.data(), 4);
  return __builtin_bswap32(be);
}

// A mod's title: its mod.json "title", else its folder's name.
std::string ModTitle(uint32_t package) {
  std::string text, err;
  json::Value v;
  if (ids::ReadPackageFile(package, "mod.json", &text) && json::Parse(text, &v, &err) && v.IsObject())
    if (std::string t = v.Str("title"); !t.empty()) return t;
  for (const auto& p : ids::InstalledPackages())
    if (p.number == package) return p.folder;
  return "package " + std::to_string(package);
}

std::mutex g_shown_mu;
std::map<Uuid, ToOthers> g_to_others;  // the installed mods' characters

// The player and the log are told which characters the build refused, and what to do: each text once (the table is built
// at every title visit).
void TellRefused(const build::Result& res) {
  if (res.undeclared.empty() && res.twice.empty()) return;
  std::map<Uuid, std::string> names;
  for (const auto& d : ids::DeclaredCharacters()) names.emplace(d.decl.uuid, d.decl.name.empty() ? d.decl.key : d.decl.name);
  const auto name = [&names](const Uuid& u) { return names[u]; };
  std::map<uint32_t, std::string> titles;  // (a file read each: once)
  const auto title = [&titles](uint32_t package) {
    const auto [it, fresh] = titles.try_emplace(package);
    if (fresh) it->second = ModTitle(package);
    return it->second;
  };
  const auto mod = [&res, &title](uint32_t package) {
    std::string t = title(package);
    // (the same mod in two packages has one title twice: the folders tell them apart)
    for (const auto& tw : res.twice) {
      const uint32_t other = tw.used.package == package ? tw.left_out.package : tw.left_out.package == package ? tw.used.package : package;
      if (other == package || title(other) != t) continue;
      for (const auto& p : ids::InstalledPackages())
        if (p.number == package && p.folder != t) return t + " [" + p.folder + "]";
    }
    return t;
  };
  const auto log = build::RefusedTexts(res, 0, false, mod, name),
             text = build::RefusedTexts(res, texts::Language(), true, mod, name);
  for (size_t i = 0; i < text.size(); ++i) {
    if (!g_told.insert(text[i]).second) continue;
    REXLOG_WARN("openhod: chars: {}", log[i]);
    ids::Notify(text[i]);
  }
}

void LogLine(const char* line) { REXLOG_INFO("openhod: {}", line); }

// A chunk of row blocks (table_build.h).
uint32_t SystemHeap(uint32_t bytes) {
  auto* runtime = REX_RUNTIME();
  return runtime ? runtime->GetGuestHeap().SystemHeapAlloc(bytes) : 0;
}

// What the other players' PCs need of our mod characters (ForOthers).
void ReadForOthers() {
  std::map<Uuid, ToOthers> all;
  std::map<uint32_t, std::string> titles;  // (a file read each: once)
  for (const auto& d : ids::DeclaredCharacters()) {
    ToOthers t;
    if (d.decl.module.kind == ids::ModuleDecl::Kind::kTemplate) t.template_id = notinstalled::TemplateId(d.decl.module.tmpl);
    t.mod = d.decl.mod_title;
    if (t.mod.empty() && d.decl.owner.IsNil()) {  // (else the package holds many mods' characters: its title says nothing)
      const auto [it, fresh] = titles.try_emplace(d.package);
      if (fresh) it->second = ModTitle(d.package);
      t.mod = it->second;
    }
    all.emplace(d.decl.uuid, std::move(t));
  }
  std::lock_guard lock(g_shown_mu);
  g_to_others = std::move(all);
}

}  // namespace

ToOthers ForOthers(const Uuid& character) {
  std::lock_guard lock(g_shown_mu);
  const auto it = g_to_others.find(character);
  return it == g_to_others.end() ? ToOthers{} : it->second;
}

void Arm(bool title_update) {
  ReadForOthers();
  if (!title_update) {
    REXLOG_INFO("openhod: chars: off (the character table's hooks are title update 2 addresses)");
    return;
  }
  // (at every launch: a "Restart" reads the packages again, and these only replace values)
  SetLogSink(&LogLine);
  g_told.clear();
  std::set<Uuid> hidden;
  for (const auto& d : ids::DeclaredCharacters())
    if (d.decl.hidden) hidden.insert(d.decl.uuid);
  Global().SetHidden(std::move(hidden));
  // (equipment: a non-official character's "equips" decides what it may use: equip.h, the port in items_ports.cpp)
  std::map<Uuid, equip::Rule> rules;
  for (const auto& d : ids::DeclaredCharacters()) {
    if (!d.decl.has_equips) continue;
    std::string why;
    rules[d.decl.uuid] = equip::RuleFrom(d.decl.equips, &why);
    if (!why.empty()) REXLOG_WARN("openhod: chars: {} ({}): equips {}", d.decl.key, d.folder, why);
  }
  equip::SetResolvers([](uint32_t run, Uuid* out) { return Global().UuidOfRun(run, out); },
                      [](uint32_t item, Uuid* out) { return ids::UuidOf(ids::Kind::Item, item, out); },
                      [](uint32_t run) { return Global().SeatOfRun(run); });
  equip::SetLogSink(&LogLine);
  equip::SetRules(std::move(rules));
  // (weapon art: a non-official character's "weapon_sprites" names the official character whose sprite slot its
  // weapons draw with; else its seat's, else its "equips" "like"'s: wsprites.h, the ports in ports/weapon_art.cpp)
  std::map<Uuid, uint32_t> like_ids;
  for (const auto& d : ids::DeclaredCharacters()) {
    if (!d.decl.has_weapon_sprites) continue;
    std::string why;
    const uint32_t like = wsprites::LikeIdFrom(d.decl.weapon_sprites, &why);
    if (!like) {
      REXLOG_WARN("openhod: chars: {} ({}): weapon_sprites {}", d.decl.key, d.folder, why);
      continue;
    }
    like_ids[d.decl.uuid] = like;
  }
  wsprites::SetResolver([](uint32_t run, Uuid* out) { return Global().UuidOfRun(run, out); },
                        [](uint32_t run) { return Global().SeatOfRun(run); }, &equip::LikeIdOf);
  wsprites::SetMap(std::move(like_ids));
  if (wsprites::Count())
    REXLOG_INFO("openhod: chars: {} characters draw their weapons with an official character's sprites",
                wsprites::Count());
  // (rows: a non-official character's 9 save rows by UUID in OHCR, in its row block while it is in the table: rows.h)
  pack::SetDefCount(&DefCount);
  rows::Hooks h;
  h.item_uuid = [](uint32_t id, Uuid* out) {
    return id != 0 && !ids::IsOfficial(ids::Kind::Item, id) && ids::UuidOf(ids::Kind::Item, id, out);
  };
  h.item_id = [](const Uuid& u, uint32_t* id) { return ids::IndexOf(ids::Kind::Item, u, id); };
  h.file_item_uuid = [](uint32_t id, Uuid* out) {
    if (id == 0 || ids::IsOfficial(ids::Kind::Item, id)) return false;
    return savemeta::Numbered() ? savemeta::OldUuid(ids::Kind::Item, id, out) : ids::UuidOf(ids::Kind::Item, id, out);
  };
  h.seat_in_use = [](uint8_t* base, uint32_t seat) { return PositionOf(base, seat) >= 0; };
  h.drop_number = [](uint32_t id) { return items::IsExt(id); };
  h.mastery_of = [](uint32_t model, uint32_t ch) {
    std::vector<std::pair<uint32_t, uint32_t>> out;
    for (const auto& e : items::mastery::Of(model, ch)) out.push_back({e.id, e.points});
    return out;
  };
  h.mastery_set = [](uint32_t model, uint32_t ch, uint32_t id, uint32_t points) {
    items::mastery::Set(model, ch, id, points);
  };
  rows::Global().SetHooks(std::move(h));
  rows::ArmSave();
  // (the game's own characters: what the packages' "game_characters" add to their equipment test and rows: equip.h)
  {
    std::vector<ids::GameCharacterDecl> decls;
    for (auto& d : ids::DeclaredGameCharacters()) decls.push_back(std::move(d.decl));
    std::vector<std::string> log;
    auto added = equip::GameAddedFrom(decls, &log);
    for (const auto& l : log) REXLOG_WARN("openhod: chars: {}", l);
    if (!added.empty()) REXLOG_INFO("openhod: chars: {} of the game's characters may equip more", added.size());
    equip::SetGameAdded(std::move(added));
  }
  if (equip::RuleCount())
    REXLOG_INFO("openhod: chars: {} characters declare what they may equip", equip::RuleCount());
  g_armed.store(true);
  REXLOG_INFO("openhod: chars: every installed character is in the table (non-official ones by UUID, run ids from {:#x})",
              kRunFirst);
}

}  // namespace hod::chars

// The def file loader (r3 the loader, r4 the path): while the table builds, the path is noted.
REX_EXTERN(__imp__sub_8259C750);
REX_HOOK_RAW(sub_8259C750) {
  using namespace hod::chars;
  if (InBuild() && ctx.r4.u32) {
    const char* s = reinterpret_cast<const char*>(base + ctx.r4.u32);
    std::lock_guard lock(g_build_mu);
    g_def_path.assign(s, strnlen(s, 512));
  }
  __imp__sub_8259C750(ctx, base);
}

// A record made from a def entry (r3 the record, true when made): while the table builds, its id and def file noted.
// The function itself is the copy-port (src/hod/ports/char_record.cpp: menu art by UUID), with the record's character
// (its def file's declaration) set while it runs.
extern "C" REX_FUNC(openhod_port_sub_8245D4A8);
REX_HOOK_RAW(sub_8245D4A8) {
  using namespace hod::chars;
  if (!InBuild()) return openhod_port_sub_8245D4A8(ctx, base);
  const uint32_t rec = ctx.r3.u32, package = PackageOf(base, ctx.r7.u32);
  Uuid art;
  bool has_art;
  {
    std::lock_guard lock(g_build_mu);
    has_art = MatchDeclaration(g_def_path, package, &art, true);
  }
  select::SetRecordArt(has_art, art);
  openhod_port_sub_8245D4A8(ctx, base);
  select::SetRecordArt(false, Uuid{});
  if ((ctx.r3.u32 & 0xFF) == 0) return;
  uint32_t be;
  std::memcpy(&be, base + rec, 4);
  const uint32_t def_id = __builtin_bswap32(be);
  // (every record of every build passes here, official ones too, before the builder copies it into the table)
  equip::SwitchRowsOn(def_id, base + rec);
  std::lock_guard lock(g_build_mu);
  // A non-official record gets a unique build id (OPENHOD_CHAR_MODULES.md F3, E-5): defs that share one def id (a
  // placeholder the tools write) are all matched; one that no package declares keeps a nil UUID and is refused after the
  // build. The stock code above already used the def id (its mask bit, its seat-numbered names); AfterBuild sets the mask
  // again from the records left.
  if (IsOfficialId(def_id)) return;
  build::Record m{def_id, def_id, Uuid{}, package, g_def_path};
  if (!build::GetsBuildId(def_id, MatchDeclaration(g_def_path, package, &m.uuid))) return;
  m.id = g_next_build_id++;
  const uint32_t out = __builtin_bswap32(m.id);
  std::memcpy(base + rec, &out, 4);
  g_made.push_back(std::move(m));
}

// A character's id -> its table position, -1: none (the game's own search). A stand-in number (notinstalled.h) has the
// position of the character it is shown as: the lobby's cards, and the stage start's files and player.
REX_HOOK_RAW(sub_8245C6E8) { ctx.r3.s64 = hod::chars::TablePositionOf(base, ctx.r3.u32); }

// Two players' dual attack (r3 the one who starts it, +2672 the other's handle): chosen by both characters' ids, player +2328. A
// DLC character that isn't here has a stand-in number there, so for this call it is his own id, as on the other PC.
REX_EXTERN(__imp__sub_8244FD40);
REX_EXTERN(sub_8245CD58);  // (handle) -> the player object, 0: none
REX_HOOK_RAW(sub_8244FD40) {
  using namespace hod::chars;
  constexpr uint32_t kOther = 2672, kCharacter = 2328;
  const auto load = [base](uint32_t a) { return current_detail::L32(base, a); };
  const auto store = [base](uint32_t a, uint32_t v) {
    v = __builtin_bswap32(v);
    std::memcpy(hod::GuestAt(base, a), &v, 4);
  };
  const uint32_t first = ctx.r3.u32;
  PPCContext c = ctx;
  c.r3.u64 = first ? load(first + kOther) : 0;
  if (first) sub_8245CD58(c, base);
  const uint32_t players[2] = {first, first ? c.r3.u32 : 0};
  uint32_t was[2] = {};
  for (int i = 0; i < 2; ++i)
    if (players[i]) {
      was[i] = load(players[i] + kCharacter);
      if (const uint32_t id = notinstalled::PairId(was[i]); id != was[i]) store(players[i] + kCharacter, id);
    }
  __imp__sub_8244FD40(ctx, base);
  for (int i = 1; i >= 0; --i)  // (backwards: both may be one player, if a record says so)
    if (players[i] && load(players[i] + kCharacter) != was[i]) store(players[i] + kCharacter, was[i]);
}

// The table's build (the title, at every visit: sub_824802F8 twice, sub_8247FCF8). r3 on return: GameData+60.
// (The behaviour engine's source hook sub_8245BFA8 runs this as the game's own function: gen_bh_hooks.py PORTED.)
REX_EXTERN(__imp__sub_8245BFA8);
extern "C" REX_FUNC(openhod_charpack_sub_8245BFA8);  // (its copy-port: every character of a package, charpack.h)
extern "C" REX_FUNC(openhod_port_sub_8245BFA8) {
  using namespace hod::chars;
  if (!g_armed.load(std::memory_order_acquire)) return __imp__sub_8245BFA8(ctx, base);
  build::Before(base);
  {
    std::lock_guard lock(g_build_mu);
    g_def_path.clear();
    g_made.clear();
    g_decls.Clear();
    for (const auto& d : hod::ids::DeclaredCharacters()) g_decls.Add(d.decl.key, d.folder, d.decl.uuid, d.package);
    g_next_build_id = kBuildIdFirst;
  }
  g_build_thread.store(std::this_thread::get_id(), std::memory_order_relaxed);
  g_in_build.store(true, std::memory_order_relaxed);
  openhod_charpack_sub_8245BFA8(ctx, base);
  g_in_build.store(false, std::memory_order_relaxed);
  if (TableObject(base) == 0) return;
  std::vector<build::Record> made;
  {
    std::lock_guard lock(g_build_mu);
    made.swap(g_made);
    g_decls.Clear();
  }
  const build::Result res = build::After(base, made, &SystemHeap);
  for (const Uuid& u : res.tag_clash)
    REXLOG_WARN("openhod: chars: {} has the name tag {} of an earlier character: not installed", hod::ids::Format(u),
                hod::chars::modules::Tag(u));
  if (res.no_block)
    REXLOG_ERROR("openhod: chars: no guest memory for the rows of {} character(s): not installed", res.no_block);
  TellRefused(res);
  if (!made.empty()) {  // (the count and the order changed: the answer is GameData+60 as it is now)
    uint32_t listed;
    std::memcpy(&listed, base + kGameData + kListedCount, 4);
    ctx.r3.u64 = __builtin_bswap32(listed);
  }
}
