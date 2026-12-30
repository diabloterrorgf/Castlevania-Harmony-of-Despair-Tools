// OpenHoD: the identity registry in the game (ids_game.h).
#include "ids_game.h"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <exception>
#include <fstream>
#include <mutex>
#include <sstream>
#include <string>
#include <unordered_set>
#include <vector>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "../bus.h"
#include "../enemyrec.h"
#include "../enemyruns.h"
#include "../items/items_shots.h"
#include "../items/itemtable.h"
#include "../platform/nocase.h"
#include "../platform/platform.h"
#include "../scriptenemy/kinds.h"
#include "../scriptenemy/modshots.h"
#include "../texts.h"
#include "registry.h"

namespace hod::ids {

namespace fs = std::filesystem;

namespace {

std::mutex g_mu;
bool g_armed = false;
fs::path g_content;                       // the content folder Arm read the packages from
Inputs g_inputs;                          // the files' part (packages, identity); records are added per build
std::vector<items::PackageItems> g_item_files;  // each package's openhod_items.json, read at Arm
std::mutex g_names_mu;  // guards g_names alone: the online code asks while a table may be building
Names g_names;
std::vector<LoadedRecord> g_records;      // the record map the current table was built from
bool g_records_known = false;
std::unordered_set<std::string> g_logged;        // log lines already written (a rebuild logs only new ones)
std::unordered_set<std::string> g_noticed;       // conflicts already given to the notice sink (once per run)
std::vector<std::string> g_unposted;      // new conflicts of the last build, posted after the lock is released
std::atomic<void (*)(const std::string&)> g_sink{nullptr};

bool GuestRead(uint32_t addr, void* out, uint32_t n) {
  if (!addr || !n || uint64_t(addr) + n > 0x100000000ull) return false;
  auto* memory = REX_GUEST_MEMORY();
  if (!memory) return false;
  auto* p = memory->GetView().TranslateVirtual<uint8_t*>(addr);
  if (!platform::Readable(p, n)) return false;
  std::memcpy(out, p, n);
  return true;
}

bool SameRecords(const std::vector<LoadedRecord>& a, const std::vector<LoadedRecord>& b) {
  if (a.size() != b.size()) return false;
  for (size_t i = 0; i < a.size(); ++i)
    if (a[i].index != b[i].index || a[i].name != b[i].name || a[i].package != b[i].package) return false;
  return true;
}

// (g_mu held)
void BuildLocked() {
  Inputs in = g_inputs;
  in.records_known = g_records_known;
  in.records = g_records;
  auto t = Build(in);
  for (const auto& l : t->Log()) {
    if (g_logged.insert(l).second) REXLOG_WARN("openhod: {}", l);
  }
  for (size_t i = 0; i < t->Conflicts().size(); ++i) {  // (the log has the whole line; the player the two names)
    const auto& [kept, dropped] = t->ConflictPairs()[i];
    if (g_noticed.insert(t->Conflicts()[i]).second)
      g_unposted.push_back(texts::Say(t->BothUsed(i) ? texts::Msg::kIdTwoNames : texts::Msg::kIdConflict, {kept, dropped}));
  }
  REXLOG_INFO(
      "openhod: ids: {} enemies, {} items, {} chapters, {} packages known{}; table hash {:016X}", t->Count(Kind::Enemy),
      t->Count(Kind::Item), t->Count(Kind::Chapter), t->Count(Kind::Package),
      g_records_known ? "" : " (enemy records not made yet: official enemies only)", t->Hash());
  // The item table of format 2 mods answers by run-time id, so it is made again with every ids table (its
  // "not loaded" lines are logged once, like the registry's)
  auto items = items::Build(g_item_files, *t);
  for (const auto& l : items->Log()) {
    if (g_logged.insert(l).second) REXLOG_WARN("openhod: {}", l);
  }
  REXLOG_INFO("openhod: items: {} item entr{}, {} icon page(s), {} chest(s), {} drop(s)", items->ItemCount(),
              items->ItemCount() == 1 ? "y" : "ies", items->Pages().size(), items->Chests().size(), items->Drops().size());
  std::vector<std::string> kinds_log;
  scriptenemy::SetRecords(g_records, in.packages, &kinds_log);  // (which record is which script enemy)
  for (const auto& l : kinds_log)
    if (g_logged.insert(l).second) REXLOG_WARN("openhod: {}", l);
  Publish(std::move(t));
  items::Publish(std::move(items));
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  Refresh();
  return bus::Result::kContinue;
}

// (g_mu not held) The last builds' new conflicts to the sink: the first few, then a count of the rest.
void PostConflicts() {
  std::vector<std::string> todo;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    todo.swap(g_unposted);
  }
  auto* sink = g_sink.load(std::memory_order_acquire);
  if (!sink || todo.empty()) return;
  for (size_t i = 0; i < todo.size() && i < kMaxConflictNotices; ++i) sink(todo[i]);
  if (todo.size() > kMaxConflictNotices)
    sink(texts::Say(texts::Msg::kMoreConflicts, {std::to_string(todo.size() - kMaxConflictNotices)}));
}

}  // namespace

void SetNoticeSink(void (*sink)(const std::string& text)) { g_sink.store(sink, std::memory_order_release); }
void Notify(const std::string& text) {
  if (auto* sink = g_sink.load(std::memory_order_acquire)) sink(text);
}

void Arm(const fs::path& exe_dir, const fs::path& content_folder, bool title_update) {
  {
    std::lock_guard<std::mutex> lock(g_mu);
    g_inputs = {};
    g_content = content_folder;
    {
      std::string text;
      if (ReadTextFile(exe_dir / "hodmods" / "identity.txt", &text)) {
        std::vector<std::string> log;
        g_inputs.identity = ParseIdentity(text, &log);
        for (const auto& l : log) REXLOG_WARN("openhod: hodids: {}", l);
        REXLOG_INFO("openhod: ids: hodmods\\identity.txt: {} line(s)", g_inputs.identity.size());
      } else {
        REXLOG_INFO("openhod: ids: no hodmods\\identity.txt (official numbers and package declarations only)");
      }
    }
    if (std::string text; ReadTextFile(exe_dir / "hodmods" / "baseclones.txt", &text))
      g_inputs.known_names = enemyruns::KnownNames(text);
    try {
      g_inputs.packages = ScanPackages(content_folder);
    } catch (const std::exception& e) {
      REXLOG_WARN("openhod: hodids: the content folder could not be read ({}): no package declarations", e.what());
      g_inputs.packages.clear();
    }
    {
      Names names = NamesOf(g_inputs);
      std::lock_guard<std::mutex> names_lock(g_names_mu);
      g_names = std::move(names);
    }
    g_item_files.clear();
    for (const auto& p : g_inputs.packages) {
      std::string text;
      const bool have = ReadTextFile(content_folder / std::u8string(p.folder.begin(), p.folder.end()) / "openhod_items.json", &text);
      g_item_files.push_back(items::ReadItems(p.number, p.folder, have ? &text : nullptr));
    }
    {  // the packages' script enemies (scriptenemy/kinds.h)
      std::vector<std::shared_ptr<const scriptenemy::Kind>> kinds;
      std::vector<std::string> log;
      for (const auto& p : g_inputs.packages) {
        std::string text;
        if (!ReadTextFile(content_folder / std::u8string(p.folder.begin(), p.folder.end()) / scriptenemy::kFile, &text)) continue;
        auto some = scriptenemy::ReadKinds(p.number, p.folder, text, &log);
        kinds.insert(kinds.end(), some.begin(), some.end());
      }
      const size_t n = kinds.size();
      scriptenemy::SetKinds(std::move(kinds), &log);
      for (const auto& l : log) REXLOG_WARN("openhod: script enemies: {}", l);
      if (n) REXLOG_INFO("openhod: script enemies: {} kind(s) installed", scriptenemy::Kinds().size());
    }
    {  // the mods' shots without a library (scriptenemy/modshots.h)
      namespace ms = scriptenemy::modshots;
      std::vector<ms::Def> defs;
      std::vector<std::string> log;
      for (const auto& p : g_inputs.packages) {
        std::string text;
        if (!ReadTextFile(content_folder / std::u8string(p.folder.begin(), p.folder.end()) / ms::kFile, &text)) continue;
        auto some = ms::Read(p.number, p.folder, text, &log);
        defs.insert(defs.end(), some.begin(), some.end());
      }
      ms::Set(std::move(defs), &log);
      std::vector<items::shots::OwnShot> files;
      for (const auto& f : ms::Files()) files.push_back({f.file, f.type});
      items::shots::SetOwn(files);
      for (const auto& l : log) REXLOG_WARN("openhod: mods' shots: {}", l);
      if (!files.empty()) REXLOG_INFO("openhod: mods' shots: {} without a library", files.size());
    }
    size_t with_ids = 0;
    for (const auto& p : g_inputs.packages) with_ids += p.has_ids ? 1 : 0;
    REXLOG_INFO("openhod: ids: {} installed package(s), {} with openhod_ids.json", g_inputs.packages.size(), with_ids);
    g_records.clear();
    g_records_known = false;
    BuildLocked();
    if (!g_armed && title_update) {
      // The record map as soon as the game has made it (main menu: the Compendium, save.bestiary), then at each stage start
      enemyrec::SetLoadedSink(&Refresh);
      bus::Owner* owner = bus::RegisterOwner("ids");
      // (order 5: before the clones (10) and anything else that may count or list enemies at the stage start)
      bus::Subscribe(HookId::StageEnter, owner, 5, &OnStageEnter);
    }
    g_armed = true;
  }
  PostConflicts();
}

void Refresh() {
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (!g_armed) return;
    std::vector<LoadedRecord> recs;
    std::string why;
    if (!ReadRecordMap(&GuestRead, &recs, &why)) return;  // (no manager yet: the next call)
    std::sort(recs.begin(), recs.end(), [](const auto& a, const auto& b) { return a.index < b.index; });
    // Each record's package from the loader (enemyrec.h): a record past its package's 10 places isn't in its stride.
    for (auto& r : recs) {
      enemyrec::Owner o;
      if (enemyrec::OwnerOf(r.index, &o)) r.package = o.package;
    }
    if (g_records_known && SameRecords(recs, g_records)) return;
    g_records = std::move(recs);
    g_records_known = true;
    BuildLocked();
  }
  PostConflicts();
}

std::vector<DeclaredCharacter> DeclaredCharacters() {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<DeclaredCharacter> out;
  for (const auto& p : g_inputs.packages)
    for (const auto& d : p.characters) out.push_back({p.number, p.folder, d, OwnerOf(p, d)});
  return out;
}

std::vector<InstalledPackage> InstalledPackages() {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<InstalledPackage> out;
  for (const auto& p : g_inputs.packages)
    out.push_back({p.number, p.folder, g_content / std::u8string(p.folder.begin(), p.folder.end())});
  return out;
}

uint32_t PackageOfChapter(uint32_t chapter) {
  Uuid u;
  if (IsOfficial(Kind::Chapter, chapter) || !UuidOf(Kind::Chapter, chapter, &u)) return 0;
  std::lock_guard<std::mutex> lock(g_mu);
  for (const auto& p : g_inputs.packages)
    for (const auto& c : p.chapters)
      if (c.uuid == u) return p.number;
  for (const auto& p : g_inputs.packages)
    if (p.has_uuid && p.uuid == u) return p.number;
  return 0;
}

std::string NameOf(Kind k, const Uuid& u) {
  std::lock_guard<std::mutex> lock(g_names_mu);
  const auto it = g_names.find({k, u});
  return it == g_names.end() ? std::string() : it->second;
}

bool ReadPackageFile(uint32_t package, const std::string& path, std::string* out) {
  fs::path folder;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    for (const auto& p : g_inputs.packages) {
      if (p.number != package) continue;
      folder = g_content / std::u8string(p.folder.begin(), p.folder.end());
      break;
    }
  }
  return !folder.empty() && ReadTextFile(platform::FindFileNoCase(folder, path), out);
}

std::vector<DeclaredSelectVoice> DeclaredSelectVoices() {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<DeclaredSelectVoice> out;
  for (const auto& p : g_inputs.packages)
    for (const auto& [u, d] : p.select_voice) out.push_back({p.number, u, d});
  return out;
}

std::vector<DeclaredGameCharacter> DeclaredGameCharacters() {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<DeclaredGameCharacter> out;
  for (const auto& p : g_inputs.packages)
    for (const auto& d : p.game_characters) out.push_back({p.number, p.folder, d});
  return out;
}

}  // namespace hod::ids
