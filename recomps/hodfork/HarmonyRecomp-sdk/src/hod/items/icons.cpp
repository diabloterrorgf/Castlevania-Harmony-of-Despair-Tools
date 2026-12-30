// OpenHoD: item icons of format 2 mods, the part without the game (icons.h).
#include "icons.h"

#include <cctype>

#include "../platform/atomic_shared.h"
#include "items.h"

namespace hod::items::icons {
namespace {

platform::AtomicShared<PageSet> g_set;

bool SamePages(const std::vector<PageRef>& a, const std::vector<PageRef>& b) {
  if (a.size() != b.size()) return false;
  for (size_t i = 0; i < a.size(); ++i)
    if (a[i].package != b[i].package || a[i].folder != b[i].folder || a[i].path != b[i].path) return false;
  return true;
}

// Decided once per page and load: see the header.
bool On(LoadedPage& p, const PageRef& page, FailedFn failed, void* arg) {
  uint8_t now = p.state.load(std::memory_order_acquire);
  if (now == LoadedPage::kUndecided) {
    const uint8_t want = failed && failed(p.sheet, page, arg) ? LoadedPage::kOff : LoadedPage::kOn;
    if (p.state.compare_exchange_strong(now, want, std::memory_order_acq_rel)) now = want;
  }
  return now == LoadedPage::kOn;
}

// (a DDS header is little-endian on the Xbox too: all 482 .dds files of the game's data are, 2026-12-20)
uint32_t Le32(const uint8_t* p) { return p[0] | p[1] << 8 | p[2] << 16 | uint32_t(p[3]) << 24; }

}  // namespace

void Publish(std::shared_ptr<PageSet> set) { g_set.store(std::move(set), std::memory_order_release); }

Answer Ask(uint32_t id, FailedFn failed, void* arg) {
  const std::shared_ptr<const Table> table = Current();
  const IconAnswer icon = table->IconOf(id);
  if (icon.kind == IconAnswer::Kind::kNone) return {};
  Answer a;
  if (icon.kind == IconAnswer::Kind::kLike) {
    a.kind = Answer::Kind::kLike;
    a.id = icon.like_id;
    return a;
  }
  const std::shared_ptr<PageSet> set = g_set.load(std::memory_order_acquire);
  if (!set || (set->table != table && !SamePages(set->table->Pages(), table->Pages()))) return {};
  if (icon.page >= set->pages.size()) return {};
  LoadedPage& p = set->pages[icon.page];
  if (!p.sheet || icon.cell >= p.cells || !On(p, set->table->Pages()[icon.page], failed, arg)) return {};
  a.kind = Answer::Kind::kOwn;
  a.sheet = p.sheet;
  a.cell = icon.cell;
  return a;
}

bool NameOk(const PageRef& p, std::string* out, std::string* why) {
  std::string name = p.path.substr(p.path.rfind('/') + 1);
  for (char& c : name) c = char(std::tolower(static_cast<unsigned char>(c)));
  // oh<digits>_<8 hex>.dds
  const size_t us = name.find('_');
  bool ok = us != std::string::npos && us > 2 && name.size() == us + 13 && name.rfind("oh", 0) == 0 &&
            name.compare(us + 9, 4, ".dds") == 0;
  for (size_t i = 2; ok && i < us; ++i) ok = std::isdigit(static_cast<unsigned char>(name[i])) != 0;
  for (size_t i = us + 1; ok && i < us + 9; ++i) ok = std::isxdigit(static_cast<unsigned char>(name[i])) != 0;
  if (!ok) {
    *why = "is not named oh<number>_<8 hex digits>.dds";
    return false;
  }
  *out = name;
  return true;
}

bool ReadHeader(const uint8_t* h, uint64_t file_size, uint32_t* cells, std::string* why) {
  if (file_size < kDdsHeader || h[0] != 'D' || h[1] != 'D' || h[2] != 'S' || h[3] != ' ') {
    *why = "is not a DDS file";
    return false;
  }
  const uint32_t height = Le32(h + 12), width = Le32(h + 16), bits = Le32(h + 88);
  if (width != kPageWidth || height < kCellSize || height > kMaxPageHeight || bits != 16) {
    *why = "is " + std::to_string(width) + " x " + std::to_string(height) + " with " + std::to_string(bits) +
           " bits a pixel (a page is 256 wide, 16 to 8192 high, 16 bits)";
    return false;
  }
  if (file_size < kDdsHeader + uint64_t(width) * height * 2) {
    *why = "is shorter than its header says";
    return false;
  }
  *cells = height / kCellSize * (kPageWidth / kCellSize);
  return true;
}

uint32_t StockSheet(const uint32_t t[17], uint32_t id) {
  const uint32_t type = Decode(t, id).type;
  if (type == 3) return 2;
  if (type == 4) return 1;
  return type >= 5 && type <= 12 ? 3 : 0;
}

}  // namespace hod::items::icons
