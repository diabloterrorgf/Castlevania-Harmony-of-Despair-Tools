// openhod: packages with any number (packages.h). Copy-ports (gen_copyport.py) of the functions named there, and two
// ports around the generated original. The equivalence test: src/hod/tests/test_packages.cpp.
//
// HOD_PORT_TEST builds the file for that test: plain C functions instead of the hooks.
#include "packages.h"

#include <algorithm>
#include <map>
#include <string>

#include "../ids/pkgname.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define ORIGINAL(name) gen_##name
#define CALLEE(name) extern "C" REX_FUNC(name);
CALLEE(__savegprlr_14) CALLEE(__restgprlr_14) CALLEE(__savegprlr_23) CALLEE(__restgprlr_23) CALLEE(__savegprlr_25)
CALLEE(__restgprlr_25) CALLEE(__savegprlr_29) CALLEE(__restgprlr_29)
CALLEE(sub_82249098) CALLEE(sub_822490E8) CALLEE(sub_822491D0) CALLEE(sub_822492F8) CALLEE(sub_8224DFC8)
CALLEE(sub_82371AF8) CALLEE(sub_82378958) CALLEE(sub_823916C0) CALLEE(sub_824B96F8) CALLEE(sub_824F6238)
CALLEE(sub_82523DC8) CALLEE(sub_82593EB0) CALLEE(sub_825947D8) CALLEE(sub_82596208) CALLEE(sub_82596378)
CALLEE(sub_825964A0) CALLEE(sub_82599908) CALLEE(sub_82599FD8) CALLEE(sub_8259A750) CALLEE(sub_8259B9C0)
CALLEE(sub_8259BF48) CALLEE(sub_8259C2B0) CALLEE(sub_8259C750) CALLEE(sub_8259C830) CALLEE(sub_825B3598)
CALLEE(sub_825B5180) CALLEE(sub_825B5568) CALLEE(sub_825B65C0) CALLEE(sub_825FC4B0) CALLEE(sub_825FC588)
CALLEE(sub_82655B00) CALLEE(sub_82655CB0) CALLEE(sub_826561E0) CALLEE(sub_826562F8) CALLEE(sub_82656390)
CALLEE(sub_82656938) CALLEE(sub_82656CF0) CALLEE(sub_82656D08) CALLEE(sub_82656DF0) CALLEE(sub_82755080)
CALLEE(sub_827551C0) CALLEE(sub_82656290) CALLEE(sub_825FCF60) CALLEE(sub_8259BBC0) CALLEE(sub_826561F8)
CALLEE(gen_sub_8259AF90)
extern "C" REX_FUNC(sub_825B3350);
extern "C" REX_FUNC(sub_825B36A8);
#undef CALLEE
#else
#include "harmonyrecomp_funcs.h"
#include "../ids/ids_game.h"
#define ORIGINAL(name) __imp__##name
REX_EXTERN(__imp__sub_8259AF90);
#endif

#include "port_common.h"
#include "textbank.h"
#include "../survivalarena.h"

namespace hod::packages {

std::vector<size_t> OneForEach(const std::vector<Stage>& list, const std::function<bool(uint32_t)>& official_chapter,
                               const std::function<bool(uint32_t)>& official_package,
                               const std::function<uint32_t(uint32_t)>& preferred) {
  std::map<uint32_t, std::vector<size_t>> of;  // number -> its positions
  for (size_t i = 0; i < list.size(); ++i) of[list[i].number].push_back(i);
  std::vector<size_t> keep;
  for (const auto& [number, at] : of) {
    size_t best = at.front();
    if (at.size() > 1) {
      const bool official = official_chapter(number);
      const uint32_t want = official ? 0 : preferred(number);
      const auto it = std::find_if(at.begin(), at.end(), [&](size_t i) {
        const uint32_t p = list[i].package;
        return official ? p == 0 || official_package(p) : want != 0 && p == want;
      });
      if (it != at.end()) best = *it;
    }
    keep.push_back(best);
  }
  std::sort(keep.begin(), keep.end());
  return keep;
}

namespace {

using port::L32;
using port::L8;
using port::S32;

// A game string object's text (+4 the characters, or their address when +24 is 16 or more; +20 the length).
std::string TextOf(uint8_t* base, uint32_t s) {
  const uint32_t n = L32(base, s + 20), at = L32(base, s + 24) >= 16 ? L32(base, s + 4) : s + 4;
  std::string out;
  for (uint32_t i = 0; i < n && n < 0x1000; ++i) out.push_back(static_cast<char>(L8(base, at + i)));
  return out;
}

// The number of a package from the path of one of its files, "<drive>:000info/package<number>.dat"; 0: another file.
uint32_t NumberOfPath(const std::string& path, const std::string& drive) {
  const std::string head = drive + ":000info";  // (the game writes the rest of a path with '/' or '\')
  if (path.size() <= head.size() + 1 || path.compare(0, head.size(), head) != 0) return 0;
  if (path[head.size()] != '/' && path[head.size()] != '\\') return 0;
  return ids::PackageOfFileName(std::string_view(path).substr(head.size() + 1));
}

// The package an entry of the stage list is from: its place in the package list (record +4, -1: the game) -> its number.
uint32_t PackageAt(uint8_t* base, uint32_t place) {
  const uint32_t list = L32(base, kListGlobal);
  if (place == 0xFFFFFFFFu || !list) return 0;
  const uint32_t begin = L32(base, list + 4), end = L32(base, list + 8);
  if (place >= (end - begin) / kRecordBytes) return 0;
  return L32(base, begin + place * kRecordBytes + kRecordNumber);
}

#if defined(HOD_PORT_TEST)
}  // namespace
std::function<bool(uint32_t)> g_test_official_chapter, g_test_official_package;
std::function<uint32_t(uint32_t)> g_test_preferred;
namespace {
bool OfficialChapter(uint32_t n) { return g_test_official_chapter && g_test_official_chapter(n); }
bool OfficialPackage(uint32_t n) { return g_test_official_package && g_test_official_package(n); }
uint32_t Preferred(uint32_t n) { return g_test_preferred ? g_test_preferred(n) : 0; }
#else
bool OfficialChapter(uint32_t n) { return ids::IsOfficial(ids::Kind::Chapter, n); }
bool OfficialPackage(uint32_t n) { return ids::IsOfficial(ids::Kind::Package, n); }
uint32_t Preferred(uint32_t n) { return ids::PackageOfChapter(n); }
#endif

// The stage list (manager +204 begin, +208 end: addresses of stage records, +0 the number, +4 the package's place) with
// one chapter for each number. The records stay the manager's (its table by package, +188, frees them); only their
// place in the list goes. The player is told by the identity registry's own notice (registry.h Conflicts).
void KeepOneForEach(uint8_t* base, uint32_t manager) {
  const uint32_t begin = L32(base, manager + 204), end = L32(base, manager + 208);
  if (!begin || end <= begin) return;
  const uint32_t n = (end - begin) / 4;
  std::vector<Stage> list(n);
  for (uint32_t i = 0; i < n; ++i) {
    const uint32_t record = L32(base, begin + 4 * i);
    list[i] = {L32(base, record), PackageAt(base, L32(base, record + 4))};
  }
  const auto keep = OneForEach(list, OfficialChapter, OfficialPackage, Preferred);
  if (keep.size() == n) return;
  std::map<uint32_t, uint32_t> kept;  // number -> its package
  for (const size_t i : keep) kept[list[i].number] = list[i].package;
  size_t at = 0;
  for (uint32_t i = 0; i < n; ++i) {
    if (at < keep.size() && keep[at] == i) {
      S32(base, begin + 4 * static_cast<uint32_t>(at++), L32(base, begin + 4 * i));
      continue;
    }
    PORT_LOG("openhod: chapter %u comes twice: package %u's stays, package %u's is left out (install one of them with "
             "another number)",
             list[i].number, kept[list[i].number], list[i].package);
  }
  S32(base, manager + 208, begin + 4 * static_cast<uint32_t>(keep.size()));
}

REX_FUNC(StageList) {
#include "stage_list_build.inc"
}

}  // namespace
}  // namespace hod::packages

// A file of a package (r3 the package's record, r4 its path as a string object): from 000info the number is taken.
PORT_FUNC(sub_8259AF90) {
  const uint32_t record = ctx.r3.u32, path = ctx.r4.u32;
  ORIGINAL(sub_8259AF90)(ctx, base);
  using namespace hod::packages;
  // (as the original: only once the 000info folder was seen, and only the first number)
  if (!(L32(base, record + 8) & 0x100) || L32(base, record + kRecordNumber)) return;
  std::string drive;
  for (uint32_t i = 0; i < 8 && L8(base, record + i); ++i) drive.push_back(static_cast<char>(L8(base, record + i)));
  if (const uint32_t n = NumberOfPath(TextOf(base, path), drive)) S32(base, record + kRecordNumber, n);
}

PORT_FUNC(sub_8259B5E8) {
#include "package_scan.inc"
}

PORT_FUNC(sub_8259A170) {
#include "package_mount.inc"
}

PORT_FUNC(sub_825B36A8) {
#include "text_bank_load.inc"
}

PORT_FUNC(sub_825B3350) {
#include "text_bank_name.inc"
}

PORT_FUNC(sub_82594168) {
  const uint32_t manager = ctx.r3.u32;
  hod::packages::StageList(ctx, base);
  hod::packages::KeepOneForEach(base, manager);
  hod::survivalarena::ListMade();
}

PORT_FUNC(sub_82599A20) {
#include "music_list_build.inc"
}
