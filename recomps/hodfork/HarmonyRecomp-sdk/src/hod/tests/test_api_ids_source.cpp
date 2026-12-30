// OpenHoD game API 6: the IdsSource over the real identity registry (api_ids_source.cpp), offline. A table with a mod
// enemy, a mod item and a package is published; lookup / uuid_of / canon / list / hash answer from it, the record map
// walk reads a fake guest map, and the Compendium snapshot is listed with its entries resolved or dormant.
// Build and run: src\hod\tests\run_tests.cmd.
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "gen_harness.h"

#include "../api/api_ext.h"
#include "../bestiary.h"
#include "../chars/chars.h"
#include "../ids/registry.h"

using namespace hod;
using namespace hod::api;

static int g_pass;   // (g_fail: gen_harness.h)
#define CHECK(c, ...)                          \
  do {                                         \
    if (c) {                                   \
      g_pass++;                                \
    } else {                                   \
      g_fail++;                                \
      std::printf("FAIL line %d: ", __LINE__); \
      std::printf(__VA_ARGS__);                \
      std::printf("\n");                       \
    }                                          \
  } while (0)

static size_t Two() { return 2; }
static size_t One() { return 1; }

// A guest image of bytes, big-endian words.
static std::map<uint32_t, uint8_t> g_mem;
static void U32(uint32_t a, uint32_t v) {
  for (int i = 0; i < 4; i++) g_mem[a + i] = uint8_t(v >> (24 - 8 * i));
}
static void U8(uint32_t a, uint8_t v) { g_mem[a] = v; }
static bool Read(uint32_t a, void* out, uint32_t n) {
  for (uint32_t i = 0; i < n; i++) {
    auto it = g_mem.find(a + i);
    if (it == g_mem.end()) return false;
    static_cast<uint8_t*>(out)[i] = it->second;
  }
  return true;
}

int main() {
  ids::Uuid enemy, item, pkg;
  CHECK(ids::Parse("11111111-2222-4333-8444-555555555555", &enemy), "parse");
  ids::Parse("aaaaaaaa-2222-4333-8444-555555555555", &item);
  ids::Parse("bbbbbbbb-2222-4333-8444-555555555555", &pkg);
  auto t = std::make_shared<ids::Table>();
  CHECK(t->Insert(ids::Kind::Enemy, 1046, enemy, false, false, "test"), "insert enemy");
  CHECK(t->Insert(ids::Kind::Item, 0x10000 + (9u << 20), item, false, false, "test"), "insert item");
  CHECK(t->Insert(ids::Kind::Package, 77, pkg, false, true, "test"), "insert package");
  ids::Publish(t);

  const IdsSource* s = RegistryIdsSource(&Two, &One);
  CHECK(s && s->lookup && s->uuid_of && s->canon && s->list && s->hash && s->records && s->bestiary, "all filled");
  uint32_t index = 0;
  CHECK(s->lookup(0, "11111111-2222-4333-8444-555555555555", &index) == 1 && index == 1046, "lookup enemy");
  CHECK(s->lookup(0, "111111112222433384445555555555 55", &index) == -1, "bad text: -1");
  CHECK(s->lookup(0, "11111111222243338444555555555555", &index) == 1, "the compact form too");
  CHECK(s->lookup(1, "11111111-2222-4333-8444-555555555555", &index) == 0, "another kind: not found");
  CHECK(s->lookup(9, "11111111-2222-4333-8444-555555555555", &index) == 0, "a kind out of range: not found");
  std::string u;
  CHECK(s->uuid_of(1, 0x10000 + (9u << 20), &u) && u == "aaaaaaaa-2222-4333-8444-555555555555", "uuid_of item");
  CHECK(!s->uuid_of(0, 1047, &u), "uuid_of none");
  CHECK(s->canon("AAAAAAAA-2222-4333-8444-555555555555", &u) && u == "aaaaaaaa-2222-4333-8444-555555555555", "canon");
  const auto list = s->list();
  bool saw_pkg = false;
  for (const auto& e : list) saw_pkg |= e.kind == 4 && e.index == 77 && e.unstable;
  CHECK(list.size() >= 3 && saw_pkg, "list holds the non-official entries (%zu)", list.size());
  CHECK(s->hash() == t->Hash(), "hash");

  // characters: the official ones and the roster's (chars.h), a mod character by its number this run
  {
    namespace ch = hod::chars;
    gen_harness::GuestMem g;
    g.Map(0x82900000, 0x40000);
    g.Map(0x70000000, 0x10000);
    g.W32(ch::kTableGlobal, 0x70000000);
    g.W32(0x70000004, 0x70001000);
    const uint32_t ids_[3] = {1, 16, ch::kBuildIdFirst};
    for (uint32_t i = 0; i < 3; i++) g.W32(0x70001000 + i * ch::kRecBytes, ids_[i]);
    g.W32(0x70000008, 0x70001000 + 3 * ch::kRecBytes);
    g.W32(0x7000000C, 0x70001000 + 3 * ch::kRecBytes);
    ids::Uuid chr;
    ids::Parse("dddddddd-2222-4333-8444-555555555555", &chr);
    ch::Global().BeforeBuild(g.base());
    ch::Global().AfterBuild(g.base(), [&](uint32_t, ids::Uuid* out) { return *out = chr, true; });
    uint32_t run = 0;
    CHECK(s->lookup(3, "dddddddd-2222-4333-8444-555555555555", &run) == 1 && run == ch::kRunFirst, "a mod character's number");
    CHECK(s->uuid_of(3, run, &u) && u == "dddddddd-2222-4333-8444-555555555555", "its UUID back");
    CHECK(!s->uuid_of(3, run + 1, &u) && !s->uuid_of(3, 13, &u), "a number no character has");
    CHECK(s->uuid_of(3, 5, &u) && s->lookup(3, u, &index) == 1 && index == 5, "an official character");
    CHECK(s->lookup(3, "11111111-2222-4333-8444-555555555555", &index) == 0, "no such character: not installed");
    const auto all = s->list();
    int at = -1;
    bool sorted = true;
    for (size_t i = 0; i < all.size(); i++) {
      if (all[i].kind == 3) at = int(i);
      if (i) sorted = sorted && std::pair(all[i - 1].kind, all[i - 1].index) < std::pair(all[i].kind, all[i].index);
    }
    CHECK(all.size() == list.size() + 1 && at >= 0 && all[at].index == run && sorted, "listed in (kind, index) order");
  }
  CHECK(s->dormant_items() == 2 && s->dormant_equips() == 1, "the glue's dormant counts");

  // the record map: manager global -> manager; +0x30 head (a nil-flagged sentinel), +0x34 size; one node
  const uint32_t mgr = 0x50000000, head = 0x50001000, node = 0x50002000, rec = 0x50003000;
  U32(ids::kEnemyMgrGlobal, mgr);
  U32(mgr + ids::kRecordMapHead, head);
  U32(mgr + ids::kRecordMapSize, 1);
  // (head: left = node? the walk follows the std::map layout: head's parent at +4 is the root)
  U32(head + 0, node);
  U32(head + 4, node);
  U32(head + 8, node);
  U8(head + 0x15, 1);
  U32(node + 0, head);
  U32(node + 4, head);
  U32(node + 8, head);
  U32(node + 0xC, 1046);
  U32(node + 0x10, rec);
  U8(node + 0x15, 0);
  const char name[16] = "zombie_mod";
  for (int i = 0; i < 16; i++) U8(rec + ids::kRecordName + i, uint8_t(name[i]));
  const auto recs = s->records(&Read);
  CHECK(recs.size() == 1 && recs[0].first == 1046 && recs[0].second == "zombie_mod", "record map walk: %zu",
        recs.size());
  g_mem.clear();
  CHECK(s->records(&Read).empty(), "no manager: no records");

  // the Compendium: one resolved entry, one dormant (from an OHEN chunk)
  bestiary::Reset();
  std::vector<uint8_t> chunk;
  auto put32 = [&](uint32_t v) {
    for (int i = 0; i < 4; i++) chunk.push_back(uint8_t(v >> (24 - 8 * i)));
  };
  ids::Uuid dormant;
  ids::Parse("99999999-2222-4333-8444-555555555555", &dormant);
  for (const ids::Uuid* x : {&enemy, &dormant}) {
    chunk.insert(chunk.end(), x->b, x->b + 16);
    put32(x == &enemy ? 12 : 3);
    put32(bestiary::kFlagSeen);
    put32(0);
  }
  std::vector<uint8_t> base(0x4000);
  bestiary::LoadBegin(base.data(), 0);
  // (OHEN's data: 28-byte entries, bestiary.h kOhenEntryBytes)
  CHECK(bestiary::LoadChunk(chunk.data(), chunk.size()), "OHEN chunk loaded");
  bestiary::LoadEnd(base.data(), 0, true);
  const auto b = s->bestiary();
  bool r = false, d = false;
  for (const auto& e : b) {
    r |= e.uuid == "11111111-2222-4333-8444-555555555555" && e.resolved && e.record == 1046 && e.kills == 12;
    d |= e.uuid == "99999999-2222-4333-8444-555555555555" && !e.resolved && e.kills == 3;
  }
  CHECK(r && d, "Compendium: resolved and dormant entries (%zu)", b.size());
  std::printf("test_api_ids_source: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
