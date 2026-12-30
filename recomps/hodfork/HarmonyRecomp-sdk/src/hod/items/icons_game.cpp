// OpenHoD: item icons of format 2 mods in the game (icons.h): the packages' pages go into the game's own vector of icon
// sheets, and the ported functions of items_walks.cpp ask Cell / Sheet (icons_game.h).
//
// [code] The sheet loader sub_82595678(manager) runs at the title only (the package job sub_8247FCF8, after sub_825959C8
// has freed every element of the vector, whatever the count). A sheet is a 16-byte handle from the game heap
// [0x828F57A4]: {vtable 0x821E9E2C, file record -1, name hash 0, texture 0}; sub_824760C0(handle, path, 0) starts the
// load, and the handle goes on the vector at manager + 224 (+4 begin, +8 end, +12 capacity; sub_823916C0(vector, end,
// &handle) when full). A package's path is "<mount>:data/...", forward slashes, the mount name being the first field of
// its record (sub_8259B9C0(*0x8291D9D4, number)), as the loader does for a package's own icon sheets.
// sub_824761F0(handle): still loading; after that sub_82476250(handle) is the texture, or 0 when there is none (a file
// record is only "done" once its texture is registered: sub_825B4A70 state 5, sub_825BCA10).
#include "icons_game.h"

#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <string>

#include "../ports/guest_ui.h"  // StackRoom, Call
#include "../ports/port_common.h"
#include "icons.h"
#include "items.h"

#if defined(HOD_PORT_TEST)
#define ICON_LOG(s) std::printf("log: %s\n", std::string(s).c_str())
extern "C" REX_FUNC(__imp__sub_82595678);
#else
#include "../../dlc.h"
#define ICON_LOG(s) REXLOG_WARN("openhod: icons: {}", s)
REX_EXTERN(__imp__sub_82595678);
#endif

extern "C" REX_FUNC(sub_823916C0);  // (vector, position, &word): insert, growing the vector
extern "C" REX_FUNC(sub_824760C0);  // (handle, path, 0): load
extern "C" REX_FUNC(sub_824761F0);  // (handle) -> u8 still loading
extern "C" REX_FUNC(sub_82476250);  // (handle) -> texture or 0
extern "C" REX_FUNC(sub_8259B9C0);  // (package table, number) -> the package's record or 0

namespace hod::items::icons {

#if defined(HOD_PORT_TEST)
bool ReadHead(const PageRef& p, uint8_t head[kDdsHeader], uint64_t* size);  // (the test's)
bool SameFile(const PageRef& a, const PageRef& b);
#else
static std::filesystem::path HostPath(const PageRef& p) {
  return harmony::DlcContentFolder() / std::u8string(p.folder.begin(), p.folder.end()) /
         std::u8string(p.path.begin(), p.path.end());
}
static bool SameFile(const PageRef& a, const PageRef& b) {  // (asked only for two pages with one name)
  std::ifstream fa(HostPath(a), std::ios::binary), fb(HostPath(b), std::ios::binary);
  if (!fa || !fb) return false;
  const std::string da{std::istreambuf_iterator<char>(fa), {}}, db{std::istreambuf_iterator<char>(fb), {}};
  return da == db;
}
static bool ReadHead(const PageRef& p, uint8_t head[kDdsHeader], uint64_t* size) {
  std::ifstream f(HostPath(p), std::ios::binary | std::ios::ate);
  if (!f) return false;
  *size = static_cast<uint64_t>(f.tellg());
  f.seekg(0);
  std::memset(head, 0, kDdsHeader);
  f.read(reinterpret_cast<char*>(head), kDdsHeader);
  return true;
}
#endif

namespace {

using gui::Call;
using port::L32;
using port::L8;
using port::S32;
using port::S8;

constexpr uint32_t kManager = 0x8291D9C8, kPackageTable = 0x8291D9D4, kHeap = 0x828F57A4;
constexpr uint32_t kHandleVtable = 0x821E9E2C, kHandleBytes = 16;
constexpr uint32_t kVector = 224, kBegin = 4, kEnd = 8, kCapacity = 12;
constexpr uint32_t kMountMax = 8;    // (the record's name field: its flags word is at +8)
constexpr uint32_t kPathMax = 120;   // (the file record keeps 125 letters)

struct Guest {
  PPCContext& ctx;
  uint8_t* base;
};

bool Failed(uint32_t sheet, const PageRef& page, void* arg) {
  Guest& g = *static_cast<Guest*>(arg);
  const uint32_t m = L32(g.base, kManager);
  if (!m) return false;
  const uint32_t begin = L32(g.base, m + kVector + kBegin), end = L32(g.base, m + kVector + kEnd);
  if (sheet >= (end - begin) / 4) return false;  // (the game then draws no icon)
  const uint32_t h = L32(g.base, begin + 4 * sheet);
  if (!h) return true;
  PPCContext keep = g.ctx;  // (asked from the middle of a game function: every register comes back)
  const bool loading = (Call(g.ctx, g.base, sub_824761F0, h) & 0xFF) != 0;
  const bool failed = !loading && !Call(g.ctx, g.base, sub_82476250, h);
  g.ctx = keep;
  if (failed) ICON_LOG(page.folder + ": " + page.path + " did not load: its items have no icons of their own until the next title");
  return failed;
}

Answer AskGame(PPCContext& ctx, uint8_t* base, uint32_t id) {
  Guest g{ctx, base};
  return Ask(id, &Failed, &g);
}

// The path the game gets for a page, its cell count and its bare name. False with the reason: the page can't be used.
bool CheckPage(PPCContext& ctx, uint8_t* base, const PageRef& p, std::string* name, uint32_t* cells, std::string* path,
               std::string* why) {
  if (!NameOk(p, name, why)) return false;
  uint8_t head[kDdsHeader];
  uint64_t size = 0;
  if (!ReadHead(p, head, &size)) {
    *why = "can't be opened";
    return false;
  }
  if (!ReadHeader(head, size, cells, why)) return false;
  const uint32_t table = L32(base, kPackageTable);
  const uint32_t rec = table ? Call(ctx, base, sub_8259B9C0, table, p.package) : 0;
  for (uint32_t k = 0; rec && k < kMountMax && L8(base, rec + k); ++k) *path += char(L8(base, rec + k));
  if (path->empty()) {
    *why = "is in a package that is not mounted";
    return false;
  }
  *path += ":" + p.path;
  if (path->size() > kPathMax) {
    *why = "is too long a path";
    return false;
  }
  return true;
}

// Loads every page that can be used and pushes it; each other one is named in the log and leaves out its own items' icons.
void LoadPages(PPCContext& ctx, uint8_t* base, uint32_t manager, PageSet& set) {
  const std::vector<PageRef>& pages = set.table->Pages();
  set.pages = std::vector<LoadedPage>(pages.size());
  const uint32_t vec = manager + kVector;
  if (!L32(base, vec + kBegin) || L32(base, vec + kEnd) == L32(base, vec + kBegin)) {
    ICON_LOG("the game's own sheets are missing: no mod item has its own icon");
    return;
  }
  gui::StackRoom room(ctx, base, kPathMax + 1 + 16);
  const uint32_t word = room.at(), text = room.at() + 16;
  std::map<std::string, size_t> loaded;  // bare name -> the page that has it
  for (size_t i = 0; i < pages.size(); ++i) {
    const PageRef& p = pages[i];
    if (p.path.empty()) continue;  // (refused by the reader; no item points at it)
    const auto leave_out = [&p](const std::string& why) {
      ICON_LOG(p.folder + ": " + p.path + " " + why + ": its items have no icons of their own");
    };
    std::string name, path, why;
    uint32_t cells = 0;
    if (!CheckPage(ctx, base, p, &name, &cells, &path, &why)) {
      leave_out(why);
      continue;
    }
    if (const auto it = loaded.find(name); it != loaded.end()) {
      const PageRef& first = pages[it->second];
      if (SameFile(first, p)) {  // (two mods with the same icons: one texture does for both)
        set.pages[i].sheet = set.pages[it->second].sheet;
        set.pages[i].cells = cells;
      } else {
        leave_out("has the file name of another page (" + first.folder + ": " + first.path + ")");
      }
      continue;
    }
    const uint32_t h = Call(ctx, base, sub_825FC4B0, L32(base, kHeap), kHandleBytes, 0);
    if (!h) {
      leave_out("has no room on the game's heap");
      continue;
    }
    S32(base, h + 0, kHandleVtable);
    S32(base, h + 4, 0xFFFFFFFFu);
    S32(base, h + 8, 0);
    S32(base, h + 12, 0);
    for (size_t k = 0; k <= path.size(); ++k) S8(base, text + uint32_t(k), uint8_t(path.c_str()[k]));
    Call(ctx, base, sub_824760C0, h, text, 0);
    const uint32_t begin = L32(base, vec + kBegin), end = L32(base, vec + kEnd);
    set.pages[i].sheet = (end - begin) / 4;
    set.pages[i].cells = cells;
    loaded.emplace(name, i);
    if (end < L32(base, vec + kCapacity)) {
      S32(base, end, h);
      S32(base, vec + kEnd, end + 4);
    } else {
      S32(base, word, h);
      Call(ctx, base, sub_823916C0, vec, end, word);
    }
  }
}

}  // namespace

bool CellSlow(PPCContext& ctx, uint8_t* base) {
  const Answer a = AskGame(ctx, base, ctx.r3.u32);
  if (a.kind == Answer::Kind::kOwn) {
    ctx.r3.u64 = a.cell;
    return true;
  }
  if (a.kind == Answer::Kind::kLike) ctx.r3.u64 = a.id;
  return false;
}

uint32_t SheetSlow(PPCContext& ctx, uint8_t* base, uint32_t id, uint32_t stock) {
  const Answer a = AskGame(ctx, base, id);
  if (a.kind == Answer::Kind::kOwn) return a.sheet;
  if (a.kind != Answer::Kind::kLike) return stock;
  uint32_t t[17];
  for (uint32_t k = 0; k < 17; ++k) t[k] = L32(base, kTypeTable + 4 * k);
  return StockSheet(t, a.id);
}

}  // namespace hod::items::icons

// The sheet loader: the game's own four, then the packages' pages.
PORT_FUNC(sub_82595678) {
  using namespace hod::items;
  const uint32_t manager = ctx.r3.u32;
  icons::Publish(nullptr);
  __imp__sub_82595678(ctx, base);
  auto set = std::make_shared<icons::PageSet>();
  set->table = Current();
  if (set->table->Pages().empty()) return;
  icons::LoadPages(ctx, base, manager, *set);
  icons::Publish(std::move(set));
}
