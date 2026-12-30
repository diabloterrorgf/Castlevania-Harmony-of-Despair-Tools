// openhod: a mod skill item's shot by item UUID (src/hod/items/items_shots.h, items_decl.h), offline: the port of the
// DLC shot registry's lookup sub_82486AB0 against the game's generated original on a fake registry; the bindings from
// items.json (a bound pair finds its module by file name, also after a renumbering; an unbound pair gets the game's
// answer; a file not in the registry gives -1); the parser's refusals; the keys of shot libraries without a number of their
// own (KeyFor).
#include "gen_harness.h"

#include <cstring>
#include <string>
#include <vector>

#include "../items/items.h"
#include "../items/items_decl.h"
#include "../items/items_shots.h"

extern "C" REX_FUNC(sub_82486AB0);  // the port (items_shots.cpp built with HOD_PORT_TEST)
#include "gen/shots_lookup.inc"     // gen_sub_82486AB0: the generated original

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace hi = hod::items;
namespace sh = hod::items::shots;

namespace {

constexpr u32 kT[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr u32 kGlobals = 0x8291C000, kGlobalsSize = 0x4000;
constexpr u32 kReg = 0x60000000, kVec = 0x60001000, kHeapSize = 0x20000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

struct Ent {
  u32 type, id;
  std::string path;
};

void Build(GuestMem& m, const std::vector<Ent>& es) {
  m.W32(sh::kRegistryPtr, kReg);
  m.W32(kReg + 68, kVec);
  m.W32(kReg + 72, kVec + static_cast<u32>(es.size()) * sh::kEntryBytes);
  for (size_t i = 0; i < es.size(); ++i) {
    const u32 e = kVec + static_cast<u32>(i) * sh::kEntryBytes;
    for (u32 k = 0; k < sh::kEntryBytes; ++k) m.base()[e + k] = 0;
    m.W32(e, es[i].type);
    m.W32(e + 4, es[i].id);
    m.base()[e + sh::kPathOffset] = static_cast<u8>(es[i].path.size());
    std::memcpy(m.base() + e + sh::kPathOffset + 1, es[i].path.data(), es[i].path.size());
  }
}

int64_t Call(GuestMem& m, void (*f)(PPCContext&, u8*), u32 type, u32 id) {
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = type;
  c.r4.u64 = id;
  f(c, m.base());
  return c.r3.s64;
}

void TestEquivalence() {
  GuestMem m;
  m.Map(kGlobals, kGlobalsSize);
  m.Map(kReg, kHeapSize);
  m.Map(kStack, kStackSize);
  sh::ResetForTest();
  int n = 0;
  // no registry, an empty one, then a filled one: every (type, id) gives the original's answer with no bindings
  m.W32(sh::kRegistryPtr, 0);
  for (u32 t = 0; t < 12; ++t) {
    EXPECT(Call(m, sub_82486AB0, t, 5) == Call(m, gen_sub_82486AB0, t, 5), "no registry: type %u", t);
    ++n;
  }
  Build(m, {});
  EXPECT(Call(m, sub_82486AB0, 3, 9) == Call(m, gen_sub_82486AB0, 3, 9), "empty registry");
  Build(m, {{3, 9, "dlc:07\\dllshotglyph09.dll"}, {0, 60, "dllshotsoul60.dll"}, {3, 9, "dup.dll"},
            {8, 30, "dllshotspell30.dll"}});
  for (u32 t = 0; t < 12; ++t)
    for (u32 id = 0; id < 80; ++id) {
      EXPECT(Call(m, sub_82486AB0, t, id) == Call(m, gen_sub_82486AB0, t, id), "registry: (%u, %u)", t, id);
      ++n;
    }
  std::printf("equivalence: %d lookups\n", n);
}

void TestBindings() {
  GuestMem m;
  m.Map(kGlobals, kGlobalsSize);
  m.Map(kReg, kHeapSize);
  m.Map(kStack, kStackSize);
  // the registry as the package scan made it: an official shot at (3, 9) and a mod's clone keyed by its GetInfo at a
  // key that is not the item's index this start
  Build(m, {{3, 9, "dlc:07\\data\\dllshotglyph09.dll"}, {3, 77, "mod:zz\\DLLSHOTMSG.dll"}, {8, 30, "dllshotx.dll"}});
  u32 g = 0;
  EXPECT(hi::IdOf(kT, 9, 100, &g), "IdOf glyph 100");
  char text[512];
  std::snprintf(text, sizeof text,
                "{\"version\":1,\"items\":[{\"uuid\":\"a\",\"id\":%u,\"kind\":\"glyph\",\"shot\":{\"file\":\"dllshotmsg.dll\","
                "\"type\":3}}]}", g);
  std::vector<hi::decl::Decl> d;
  std::vector<std::string> log;
  EXPECT(hi::decl::Parse(text, &d, &log) && d.size() == 1, "parse a shot (%zu, log %zu)", d.size(), log.size());
  sh::Set(hi::decl::ShotBindings(d));
  EXPECT(Call(m, sub_82486AB0, 3, 100) == 1, "glyph index 100: the clone's position by file");
  EXPECT(Call(m, sub_82486AB0, 3, 9) == 0, "an unbound key: the game's answer");
  EXPECT(Call(m, sub_82486AB0, 3, 77) == 1, "the clone's own key still answers (the game's search)");
  u32 type = 0, id = 0;
  EXPECT(sh::KeyOfFile(m.base(), "dllshotmsg.DLL", &type, &id) && type == 3 && id == 77, "a module's own key, by its file");
  EXPECT(!sh::KeyOfFile(m.base(), "shotmsg.dll", &type, &id) && !sh::KeyOfFile(m.base(), "", &type, &id), "half a file name is none");
  EXPECT(hi::decl::SlotCategory(g) == hi::decl::kNone, "a shot alone declares no slot");
  // the next start numbers the glyph 103: the binding follows
  std::snprintf(text, sizeof text,
                "{\"version\":1,\"items\":[{\"uuid\":\"a\",\"id\":%u,\"kind\":\"glyph\",\"shot\":{\"file\":\"dllshotmsg.dll\"}}]}",
                g + 3);
  EXPECT(hi::decl::Parse(text, &d, &log) && d.size() == 1, "parse renumbered");
  sh::Set(hi::decl::ShotBindings(d));
  EXPECT(Call(m, sub_82486AB0, 3, 100) == -1 || Call(m, sub_82486AB0, 3, 100) == Call(m, gen_sub_82486AB0, 3, 100),
         "index 100: no longer bound");
  EXPECT(Call(m, sub_82486AB0, 3, 103) == 1, "glyph index 103: the clone by file");
  // a registry rebuilt (another vector): the cache follows
  Build(m, {{8, 30, "dllshotx.dll"}, {3, 9, "x\\dllshotglyph09.dll"}, {3, 77, "mod:zz\\dllshotmsg.dll"}});
  EXPECT(Call(m, sub_82486AB0, 3, 103) == 2, "rebuilt registry: the new position");
  // a file not in the registry: -1, never another module
  std::snprintf(text, sizeof text,
                "{\"version\":1,\"items\":[{\"uuid\":\"a\",\"id\":%u,\"kind\":\"glyph\",\"shot\":{\"file\":\"dllshotgone.dll\"}}]}",
                g);
  EXPECT(hi::decl::Parse(text, &d, &log) && d.size() == 1, "parse missing");
  sh::Set(hi::decl::ShotBindings(d));
  EXPECT(Call(m, sub_82486AB0, 3, 100) == -1, "missing file: -1");
  // a name that only ends like the file (no separator before it) is not that file
  Build(m, {{3, 1, "mod:zz\\xdllshotgone.dll"}});
  EXPECT(Call(m, sub_82486AB0, 3, 100) == -1, "suffix inside a longer name: no match");
  sh::Set({});
}

void TestRefusals() {
  u32 g = 0, mart = 0;
  hi::IdOf(kT, 9, 100, &g);
  hi::IdOf(kT, 12, 150, &mart);
  const u32 wp = kT[3] + 7;
  char text[2048];
  std::snprintf(text, sizeof text,
                "{\"version\":1,\"items\":["
                "{\"id\":%u,\"kind\":\"glyph\",\"shot\":{\"file\":\"dllshota.dll\",\"type\":8}},"   // wrong type
                "{\"id\":%u,\"kind\":\"martial\",\"shot\":{\"file\":\"dllshotb.dll\"}},"           // no launcher
                "{\"id\":%u,\"kind\":\"weapon\",\"shot\":{\"file\":\"dllshotc.dll\"}},"            // not a skill
                "{\"id\":%u,\"kind\":\"glyph\",\"shot\":{\"file\":\"..\\\\dllshotd.dll\"}},"       // a folder
                "{\"id\":%u,\"kind\":\"glyph\",\"shot\":{\"file\":\"other.dll\"}},"                 // not dllshot*
                "{\"id\":%u,\"kind\":\"glyph\",\"shot\":{}},"                                       // no file
                "{\"id\":%u,\"kind\":\"glyph\",\"slot\":\"special\",\"shot\":{\"file\":\"dllshote.dll\"}}"  // kept
                "]}",
                g, mart, wp, g, g, g, g);
  std::vector<hi::decl::Decl> d;
  std::vector<std::string> log;
  EXPECT(hi::decl::Parse(text, &d, &log), "parse");
  EXPECT(d.size() == 1 && log.size() == 6, "refusals: %zu kept, %zu logged", d.size(), log.size());
  EXPECT(d.size() == 1 && d[0].category == hi::decl::kSpecial && d[0].shot_type == 3 && d[0].shot_file == "dllshote.dll",
         "slot and shot on one item");
  EXPECT(sh::ShotTypeOf(6) == 0 && sh::ShotTypeOf(5) == 1 && sh::ShotTypeOf(7) == 2 && sh::ShotTypeOf(9) == 3 &&
             sh::ShotTypeOf(10) == 6 && sh::ShotTypeOf(11) == 7 && sh::ShotTypeOf(8) == 8 && sh::ShotTypeOf(12) == -1,
         "shot types");
}

}  // namespace

// The registry asked for a mod's copy of one of the game's skills (items_shots.h): as the original, for its own type.
void TestCopies() {
  GuestMem m;
  m.Map(kGlobals, kGlobalsSize);
  m.Map(kReg, kHeapSize);
  m.Map(kStack, kStackSize);
  sh::ResetForTest();
  Build(m, {{3, 137, "dllshotglyph137.dll"}, {10, 137, "dllshotglyphdextrocustos.dll"},
            {10, 138, "dllshotglyphsinestrocustos.dll"}, {3, 8, "dllshotglyphglobus.dll"}});
  EXPECT(Call(m, sub_82486AB0, 10, 151) == -1, "no copies: 151 has no shot");
  sh::SetCopies({{10, 151, 137}, {10, 152, 133}, {10, 600, 138}, {3, 100, 8}});
  EXPECT(Call(m, sub_82486AB0, 10, 151) == 1 && Call(m, sub_82486AB0, 10, 600) == 2, "copies of the Custos glyphs");
  EXPECT(Call(m, sub_82486AB0, 10, 137) == 1 && Call(m, sub_82486AB0, 10, 138) == 2, "the originals");
  EXPECT(Call(m, sub_82486AB0, 10, 152) == -1, "a copy of Lapiste is in no module");
  EXPECT(Call(m, sub_82486AB0, 3, 100) == 3 && Call(m, sub_82486AB0, 3, 151) == -1, "a glyph's copy; no glyph 151");
  sh::ResetForTest();
  EXPECT(Call(m, sub_82486AB0, 3, 100) == -1, "reset");
}

// Shot libraries that all have the built-in id -1, asked for by the key of their file (items_shots.h KeyFor).
void TestKeys() {
  GuestMem m;
  m.Map(kGlobals, kGlobalsSize);
  m.Map(kReg, kHeapSize);
  m.Map(kStack, kStackSize);
  sh::ResetForTest();
  constexpr u32 kUuidId = 0x6A30EF72, kUuidLast = 0x7FFFFFFF;  // (an enemy made from scratch: an id from its UUID)
  Build(m, {{3, 9, "dlc:07\\dllshotglyph09.dll"}, {11, sh::kNoId, "mod:zz\\dll\\shot\\DLLSHOTAA.dll"}, {11, kUuidId, "dll\\shot\\dllshotown.dll"},
            {11, sh::kNoId, "mod:yy/dll/shot/dllshotbb.dll"}, {11, 0x4068, "dllshotold.dll"}, {11, kUuidLast, "dllshotlast.dll"},
            {0, sh::kNoId, "dllshotsoul.dll"}, {11, 0xFFFF8001, "dllshotli.dll"}});
  const u32 a = sh::KeyFor("dllshotaa.dll"), b = sh::KeyFor("DllShotBB.dll"), s = sh::KeyFor("dllshotsoul.dll"), gone = sh::KeyFor("dllshotgone.dll");
  EXPECT(a >= sh::kKeyFirst && a < sh::kKeyEnd && a != b && b != s && s != gone && a != gone, "keys: one a file, in their range");
  EXPECT(sh::KeyFor("DLLSHOTAA.DLL") == a && sh::KeyFor("dllshotbb.dll") == b && sh::KeyFor("") == 0, "keys: the same file, the same key");
  EXPECT(Call(m, sub_82486AB0, 11, a) == 1 && Call(m, sub_82486AB0, 11, b) == 3, "two libraries with the id -1: each by its key");
  EXPECT(Call(m, sub_82486AB0, 0, s) == 6 && Call(m, sub_82486AB0, 11, s) == -1 && Call(m, sub_82486AB0, 3, a) == -1, "a key with its own type only");
  EXPECT(Call(m, sub_82486AB0, 11, gone) == -1, "a key whose file isn't in the registry");
  EXPECT(Call(m, gen_sub_82486AB0, 11, sh::kNoId) == 1, "(the game's search finds the first one by -1)");
  for (u32 t = 0; t < 12; ++t) EXPECT(Call(m, sub_82486AB0, t, sh::kNoId) == -1, "-1 is nobody's: type %u", t);
  // everything else is asked as before: bare numbers, ids from a UUID, a library's own sign-extended one, keys never given
  for (u32 t = 0; t < 12; ++t)
    for (u32 id : {0u, 9u, 0x4068u, 0xFFFFu, 0x10000u, kUuidId, kUuidLast, 0x80001000u, 0xFFFF7FFFu, 0xFFFF8000u, 0xFFFF8001u, 0xFFFFFFFEu})
      EXPECT(Call(m, sub_82486AB0, t, id) == Call(m, gen_sub_82486AB0, t, id), "no key: (%u, %X)", t, id);
  EXPECT(Call(m, sub_82486AB0, 11, kUuidId) == 2 && Call(m, sub_82486AB0, 11, kUuidLast) == 5 && Call(m, sub_82486AB0, 11, 0xFFFF8001) == 7, "ids of their own");
  u32 type = 0, id = 0;
  EXPECT(sh::KeyOfFile(m.base(), "dllshotbb.dll", &type, &id) && type == 11 && id == sh::kNoId, "its type by its file");
  // the registry built again in another order, in the same memory; a file that came late
  Build(m, {{11, sh::kNoId, "mod:yy/dll/shot/dllshotbb.dll"}, {11, sh::kNoId, "dllshotgone.dll"}, {0, sh::kNoId, "dllshotsoul.dll"},
            {11, kUuidId, "dll\\shot\\dllshotown.dll"}, {11, sh::kNoId, "mod:zz\\dll\\shot\\dllshotaa.dll"}});
  EXPECT(Call(m, sub_82486AB0, 11, a) == 4 && Call(m, sub_82486AB0, 11, b) == 0 && Call(m, sub_82486AB0, 0, s) == 2 && Call(m, sub_82486AB0, 11, gone) == 1,
         "registry in another order: the same keys, the new positions");
  EXPECT(Call(m, sub_82486AB0, 11, kUuidId) == 3, "registry in another order: an id from a UUID");
  // beside the items' bindings and copies; setting those leaves the keys
  sh::Set({{0, 60, "dllshotaa.dll"}});
  sh::SetCopies({{11, 100, kUuidId}});
  EXPECT(Call(m, sub_82486AB0, 0, 60) == 4 && Call(m, sub_82486AB0, 11, 100) == 3 && Call(m, sub_82486AB0, 11, a) == 4 && sh::KeyFor("dllshotaa.dll") == a,
         "bindings, copies and keys side by side");
  m.W32(sh::kRegistryPtr, 0);
  EXPECT(Call(m, sub_82486AB0, 11, a) == -1 && !sh::KeyOfFile(m.base(), "dllshotaa.dll", &type, &id), "no registry");
  // any number of files: past 16 bits, all different, none near the ids of others
  Build(m, {{11, sh::kNoId, "dllshotn69999.dll"}});
  std::vector<u32> keys;
  for (int i = 0; i < 70000; ++i) keys.push_back(sh::KeyFor("dllshotn" + std::to_string(i) + ".dll"));
  bool apart = true;
  for (size_t i = 0; i < keys.size(); ++i) apart &= keys[i] >= sh::kKeyFirst && keys[i] < sh::kKeyEnd && (!i || keys[i] > keys[i - 1]);
  EXPECT(apart && keys[0] > gone && Call(m, sub_82486AB0, 11, keys[69999]) == 0 && Call(m, sub_82486AB0, 11, keys[0]) == -1, "70,000 keys");
  sh::ResetForTest();
  EXPECT(Call(m, sub_82486AB0, 11, a) == -1, "reset");
}

// A mod's shot without a library (items_shots.h SetOwn): asked for by its file, it is past the end of any list
void TestOwn() {
  GuestMem m;
  m.Map(kGlobals, kGlobalsSize);
  m.Map(kReg, kHeapSize);
  sh::ResetForTest();
  u32 type = 0, id = 0;
  for (const bool list : {true, false}) {   // (with and without a list: the game may have made none)
    if (list) Build(m, {{11, 0x4068, "dllshotold.dll"}, {0, sh::kNoId, "mod:zz\\dll\\shot\\dllshotsoul.dll"}});
    else m.W32(sh::kRegistryPtr, 0);
    sh::SetOwn({{"dllshotworm.dll", 11}, {"DllShotSoul.dll", 0}, {"dllshotorb.dll", 8}});
    sh::Set({{0, 512, "dllshotsoul.dll"}, {8, 300, "dllshotORB.dll"}, {3, 9, "dllshotgone.dll"}});
    const u32 worm = sh::KeyFor("DLLSHOTWORM.dll");
    EXPECT(Call(m, sub_82486AB0, 11, worm) == sh::kOwnPlace && Call(m, sub_82486AB0, 0, worm) == -1, "by its key, of its own type");
    EXPECT(Call(m, sub_82486AB0, 0, 512) == sh::kOwnPlace + 1 && Call(m, sub_82486AB0, 8, 300) == sh::kOwnPlace + 2, "by the item that fires it, a library of the same name or not");
    EXPECT(Call(m, sub_82486AB0, 3, 9) == -1 && Call(m, sub_82486AB0, 0, sh::kNoId) == -1 && Call(m, sub_82486AB0, 11, 0x4068) == (list ? 0 : -1), "all else as before");
    EXPECT(sh::KeyOfFile(m.base(), "dllshotworm.dll", &type, &id) && type == 11 && id == sh::kNoId && !sh::KeyOfFile(m.base(), "dllshotgone.dll", &type, &id), "its type by its file");
    {
      const sh::Build build(m.base(), 0, 512, {0, 512});
      EXPECT(sh::AwardOf(0, sh::kNoId) == (sh::Pair{0, 512}) && sh::RowOf(0, 512) == (sh::Pair{0, 512}), "the mastery is the item's");
      sh::OnAlloc(77);
    }
    EXPECT(sh::AwardOf(0, sh::kNoId) == (sh::Pair{0, sh::kNoId}), "only while it runs");
    sh::EnterHit(77);
    EXPECT(sh::AwardOf(0, sh::kNoId) == (sh::Pair{0, 512}), "also when it hits later");
    sh::LeaveHit(), sh::OnFree(77);
  }
  EXPECT(sh::IsOwnPlace(sh::kOwnPlace) && !sh::IsOwnPlace(0) && !sh::IsOwnPlace(0xFFFFFFFF), "no other place is one");
  sh::ResetForTest();
  EXPECT(Call(m, sub_82486AB0, 0, 512) == -1, "reset");
}

// What a registry shot teaches Charlotte (items_shots.h TaughtSpell): GetInfo's learnable byte (+412) and spell index (+416).
void TestTaughtSpells() {
  GuestMem m;
  m.Map(kGlobals, kGlobalsSize);
  m.Map(kReg, kHeapSize);
  sh::ResetForTest();
  struct Info {
    u32 type, id;
    const char* path;
    u8 learnable;
  };
  const Info is[] = {{8, 26, "dllshotlearncerbs.dll", 8}, {8, 5, "dllshotspell05.dll", 0}, {8, sh::kNoId, "mod:zz\\dll\\shot\\DLLSHOTORB.dll", 8},
                     {8, sh::kNoId, "dllshotfar.dll", 8}, {8, sh::kNoId, "dllshotnone.dll", 8}, {0, sh::kNoId, "dllshotsoul.dll", 0},
                     {3, sh::kNoId, "dllshotglyph.dll", 3}, {8, 0, "dllshotfirst.dll", 1}, {8, 203, "dllshotpast.dll", 1}};
  std::vector<Ent> es;
  for (const Info& i : is) es.push_back({i.type, i.id, i.path});
  Build(m, es);
  auto entry = [](size_t i) { return kVec + static_cast<u32>(i) * sh::kEntryBytes; };
  for (size_t i = 0; i < es.size(); ++i) m.base()[entry(i) + 412] = is[i].learnable, m.W32(entry(i) + 416, is[i].id);
  auto taught = [&](size_t i) { return sh::TaughtSpell(m.base(), entry(i), kT); };
  EXPECT(taught(0) == 1887 && taught(1) == 0 && taught(7) == 1861, "a number of its own: the game's sum");
  u32 past = 0, beyond = 0;
  EXPECT(hi::IdOf(kT, 8, 203, &past) && hi::IdOf(kT, 8, 412, &beyond) && hi::IsExt(beyond) && taught(8) == past, "a number past the stock spells, as before");
  for (size_t i : {2, 3, 4, 5, 6}) EXPECT(taught(i) == 0, "-1 without a spell that fires it: none (%zu)", i);
  // (the soul and the glyph that fire a module are no spells it teaches; a spell whose file only ends like another's is not its)
  sh::Set({{0, 60, "dllshotorb.dll"}, {3, 100, "dllshotglyph.dll"}, {8, 150, "dllshotorb.dll"}, {8, 412, "dllshotfar.dll"}, {8, 7, "shotnone.dll"},
           {8, 99, "dllshotlearncerbs.dll"}, {8, 98, "dllshotsoul.dll"}});
  EXPECT(taught(2) == 1861 + 150 && taught(3) == beyond, "-1: the item id of the spell that fires it, stock range and extension (%X)", taught(3));
  EXPECT(taught(4) == 0 && taught(5) == 0 && taught(6) == 0, "-1: no spell's, not learnable, a glyph's");
  EXPECT(taught(0) == 1887 && taught(7) == 1861, "a number of its own wins over a binding");
  sh::ResetForTest();
}

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  TestEquivalence();
  TestBindings();
  TestRefusals();
  TestCopies();
  TestKeys();
  TestOwn();
  TestTaughtSpells();
  std::printf(g_fail ? "test_items_shots: %d FAILED\n" : "test_items_shots: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
