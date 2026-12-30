// OpenHoD: what is done around the game's build of the character table (table_build.h).
#include "table_build.h"

#include <algorithm>
#include <cstring>
#include <map>

#include "chars.h"
#include "modules.h"
#include "rowblocks.h"
#include "rows.h"
#include "rows_save.h"
#include "select.h"
#include "../texts.h"

namespace hod::chars::build {

namespace {

static_assert(kBlockStride >= kRowBlockBytes && kBlockStride % 32 == 0);

std::map<Uuid, uint32_t> g_block_of;  // (game thread)
uint32_t g_chunk = 0, g_chunk_left = 0;

// The character has a block (made now if it had none). False: no room for another chunk.
bool EnsureBlock(uint8_t* base, const Uuid& u, const GuestAlloc& alloc) {
  if (g_block_of.count(u)) return true;
  if (!g_chunk_left) {
    constexpr uint32_t kBytes = kBlocksPerChunk * kBlockStride;
    const uint32_t at = alloc ? alloc(kBytes) : 0;
    if (!at) return false;
    std::memset(base + at, 0, kBytes);
    g_chunk = at;
    g_chunk_left = kBlocksPerChunk;
  }
  g_block_of[u] = g_chunk + (kBlocksPerChunk - g_chunk_left) * kBlockStride;
  --g_chunk_left;
  return true;
}

}  // namespace

void Before(uint8_t* base) { Global().BeforeBuild(base); }

Result After(uint8_t* base, const std::vector<Record>& made, const GuestAlloc& alloc) {
  Result res;
  if (TableObject(base) == 0) return res;
  // (two characters with one name tag: the later one is refused, so it can't overwrite the first one's banks)
  std::vector<Uuid> order;
  for (const Record& m : made)
    if (!m.uuid.IsNil()) order.push_back(m.uuid);
  const auto clash = modules::TagClashes(order);
  // each record's build id -> its character. One this leaves out is refused: AfterBuild sets a record with a build id
  // and no UUID aside.
  std::map<uint32_t, const Record*> by_id;
  std::map<Uuid, const Record*> used;
  for (const Record& m : made) {
    if (m.uuid.IsNil()) {
      res.undeclared.push_back(m);
    } else if (const auto it = used.find(m.uuid); it != used.end()) {
      res.twice.push_back({*it->second, m});
    } else if (clash.count(m.uuid)) {
      res.tag_clash.push_back(m.uuid);
    } else if (!EnsureBlock(base, m.uuid, alloc)) {
      // (without a block its row accesses would land in other save fields: not in the table. Its saved rows stay in the
      // store as the file had them, and are written back)
      ++res.no_block;
    } else {
      by_id[m.id] = &m;
      used[m.uuid] = &m;
    }
  }
  const UuidOfBuildId uuid_of = [&by_id](uint32_t id, Uuid* out) {
    const auto it = by_id.find(id);
    if (it == by_id.end()) return false;
    *out = it->second->uuid;
    return true;
  };
  const DefIdOfRecord def_id_of = [&by_id](uint32_t id) {
    const auto it = by_id.find(id);
    return it == by_id.end() ? id : it->second->def_id;
  };
  // (a character's block is at its run id before anything can look the run id up: the API and net threads read rows too)
  Global().AfterBuild(base, uuid_of, def_id_of, [](uint32_t run, const Uuid& u) {
    if (const auto it = g_block_of.find(u); it != g_block_of.end()) SetRowBlock(run, it->second);
  });
  // the rows into the blocks (rows.h), and the selected character the last load was waiting for
  rows::SyncNow(base, kSaveModel);
  if (rows::ResolveSelected(base, kSaveModel, kGameData)) FollowTable(base);
  return res;
}

std::vector<std::string> RefusedTexts(const Result& res, int lang, bool short_list, const std::function<std::string(uint32_t)>& mod,
                                      const std::function<std::string(const Uuid&)>& name) {
  std::vector<std::string> out;
  const auto add = [](std::string* list, const std::string& s) { *list += (list->empty() ? "" : ", ") + s; };
  if (!res.undeclared.empty()) {
    // each mod once, with its files (the first few when it has many: every one is in the log)
    constexpr size_t kFiles = 3;
    std::vector<std::pair<uint32_t, std::vector<std::string>>> mods;  // (in the order met; no package: each its own)
    for (const Record& m : res.undeclared) {
      auto it = std::find_if(mods.begin(), mods.end(), [&m](const auto& x) { return m.package && x.first == m.package; });
      if (it == mods.end()) {
        mods.emplace_back(m.package, std::vector<std::string>{});
        it = mods.end() - 1;
      }
      it->second.push_back(m.path.substr(m.path.find_last_of("/\\:") + 1));
    }
    std::string list;
    for (const auto& [package, files] : mods) {
      std::string some;
      const size_t n = short_list && files.size() > kFiles ? kFiles : files.size();
      for (size_t i = 0; i < n; ++i) add(&some, files[i]);
      if (n < files.size()) some += " +" + std::to_string(files.size() - n);
      add(&list, package ? mod(package) + " (" + some + ")" : some);
    }
    out.push_back(texts::In(lang, texts::Msg::kCharNoId, {list}));
  }
  std::map<std::pair<uint32_t, uint32_t>, std::string> pairs;
  for (const auto& t : res.twice)
    // (twice in one package: a fault of that package alone, for the log: there is no other mod to turn off)
    if (t.used.package != t.left_out.package || !t.used.package) add(&pairs[{t.used.package, t.left_out.package}], name(t.used.uuid));
  for (const auto& [p, names] : pairs)
    out.push_back(texts::In(lang, texts::Msg::kCharTwice, {names, mod(p.first), mod(p.second)}));
  return out;
}

void NewLaunch() {
  Global().NewLaunch();  // (first: no run id is looked up while its block is gone)
  ClearRowBlocks();
  g_block_of.clear();
  g_chunk = g_chunk_left = 0;
  ForgetCurrent();
  rows::NewLaunch();
  select::DropAll();  // (their guest blocks went with the old memory: not freed)
}

}  // namespace hod::chars::build
