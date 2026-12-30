// hodfork F4 offline tests: the clone slot allocator (slots.h) and the clone-class registry (clones.h) on a fake guest
// (the class map, the record map, objects). Run by run_tests.cmd.
#include <atomic>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <thread>
#include <vector>

#include "../clones.h"
#include "../enemyrec.h"
#include "../slots.h"
#include "../standin.h"

using namespace hod;

static int g_failures = 0;
static int g_checks = 0;

#define CHECK(cond, ...)                               \
  do {                                                 \
    ++g_checks;                                        \
    if (!(cond)) {                                     \
      ++g_failures;                                    \
      std::printf("FAIL %s:%d: ", __FILE__, __LINE__); \
      std::printf(__VA_ARGS__);                        \
      std::printf("\n");                               \
    }                                                  \
  } while (0)

static bool Has(const std::vector<std::string>& log, const std::string& part) {
  for (const auto& l : log)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

// ---- slots ----

static void TestSlots() {
  slots::Reset();
  CHECK(slots::BaseOf(0) == 0x86000000 && slots::BaseOf(31) == 0x87F00000, "run 0");
  CHECK(slots::BaseOf(32) == 0x89F00000 && slots::BaseOf(63) == 0x8BE00000, "run 1");
  CHECK(slots::BaseOf(64) == 0 && slots::BaseOf(-1) == 0, "out of range");
  for (int i = 0; i < slots::kCount; ++i) CHECK(slots::IndexOf(slots::BaseOf(i)) == i, "index %d", i);
  CHECK(slots::IndexOf(0x88000000) == -1 && slots::IndexOf(0x86000001) == -1 && slots::IndexOf(0x8BF00000) == -1,
        "not slots");
  CHECK(slots::SlotOfAddress(0x86080000) == 0 && slots::SlotOfAddress(0x89FA0004) == 32, "address in a slot");
  CHECK(slots::SlotOfAddress(0x88080000) == -1, "a DLC enemy's address");
  CHECK(slots::ClaimAt(0x86100000, "module a") == slots::Claim::kOk, "claim 1");
  CHECK(slots::ClaimAt(0x86100000, "module a") == slots::Claim::kSame, "same");
  CHECK(slots::ClaimAt(0x86100000, "module b") == slots::Claim::kTaken, "taken");
  CHECK(slots::ClaimAt(0x88000000, "module b") == slots::Claim::kNotASlot, "not a slot");
  CHECK(slots::ClaimAt(0x86000000, "") == slots::Claim::kBadName, "no name");
  CHECK(slots::ClaimAt(0x89F00000, "module y") == slots::Claim::kOk, "run 1's first");
  CHECK(slots::OwnerOf(1) == "module a" && slots::OwnerOf(5).empty(), "owners");
  CHECK(slots::Claimed().size() == 2 && slots::FreeCount() == 62, "counts");
  // what modules that run at any address may use: below the game, then the runs of slots nobody claimed
  {
    const auto r = slots::FreeRanges(true);
    CHECK(r.size() == 4, "ranges: %zu", r.size());
    if (r.size() == 4) {
      CHECK(r[0].low == 0x80100000 && r[0].high == 0x81FFFFFF, "below the game");
      CHECK(r[1].low == 0x86000000 && r[1].high == 0x860FFFFF, "slot 0 alone");
      CHECK(r[2].low == 0x86200000 && r[2].high == 0x87FFFFFF, "slots 2-31");
      CHECK(r[3].low == 0x8A000000 && r[3].high == 0x8BEFFFFF, "slots 33-63");
    }
    CHECK(slots::FreeRanges(false).size() == 1, "a module at an unknown address: no slots");
  }
  CHECK(slots::Release("module a") == 1 && slots::OwnerOf(1).empty(), "release");
  // many threads claim one slot at once: one of them gets it
  slots::Reset();
  std::vector<std::thread> t;
  std::atomic<int> handed{0};
  for (int i = 0; i < 128; ++i)
    t.emplace_back([i, &handed] {
      handed += slots::ClaimAt(slots::BaseOf(i % 64), "t" + std::to_string(i)) == slots::Claim::kOk;
    });
  for (auto& x : t) x.join();
  CHECK(handed == 64 && slots::FreeCount() == 0 && slots::FreeRanges(true).size() == 1, "threads: %d handed out",
        handed.load());
  slots::Reset();
  // an enemy whose module didn't load (standin.h): only a stand-in whose module object is 0
  {
    uint32_t object = 0;
    bool readable = true;
    const auto load = [&](uint32_t at, uint32_t* out) {
      CHECK(at == 0x41000000 + 62424, "reads the module object's word: %08X", at);
      *out = object;
      return readable;
    };
    CHECK(hod::standin::IsEmpty(0x41000000, load), "no module object: empty");
    object = 0x42000000;
    CHECK(!hod::standin::IsEmpty(0x41000000, load), "a module object: kept");
    object = 0, readable = false;
    CHECK(!hod::standin::IsEmpty(0x41000000, load), "unreadable: kept");
    CHECK(!hod::standin::IsEmpty(0, load), "no stand-in: nothing to do");
  }
  // a spawner's pool with members left out: its counts follow the member list
  {
    std::map<uint32_t, uint32_t> m;
    const uint32_t s = 0x41000000;
    const auto load = [&](uint32_t at) { return m.count(at) ? m[at] : 0u; };
    const auto store = [&](uint32_t at, uint32_t word) { m[at] = word; };
    const auto pool = [&](uint32_t asked, uint32_t begin, uint32_t made) {
      m = {{s + 212, asked}, {s + 216, 9}, {s + 220, asked}, {s + 240, begin}, {s + 244, begin + 4 * made}};
      return hod::standin::TrimPool(s, load, store);
    };
    CHECK(!pool(5, 0x42000000, 5) && m[s + 212] == 5 && m[s + 220] == 5, "whole: unchanged");
    CHECK(pool(5, 0x42000000, 3) && m[s + 212] == 3 && m[s + 220] == 3 && m[s + 216] == 9, "short: 3 of 5");
    CHECK(pool(5, 0, 0) && m[s + 212] == 0 && m[s + 220] == 0, "none made: no list, no members");
    CHECK(!pool(0, 0, 0) && m[s + 220] == 0, "an unfilled spawner: unchanged");
  }
  // player slots (OPENHOD_CHAR_MODULES.md F1): 11 fixed bases, P0 and P10 small, claimed per image at load
  CHECK(slots::PlayerBaseOf(0) == 0x836C0000 && slots::PlayerSizeOf(0) == 0x140000, "P0 small");
  CHECK(slots::PlayerBaseOf(5) == 0x89380000 && slots::PlayerSizeOf(5) == 0x200000, "P5");
  CHECK(slots::PlayerBaseOf(10) == 0x89D80000 && slots::PlayerSizeOf(10) == 0x180000, "P10 small");
  CHECK(slots::PlayerBaseOf(11) == 0 && slots::PlayerIndexOf(0x86000000) == -1, "not player slots");
  for (int i = 0; i < slots::kPlayerCount; ++i) {
    CHECK(slots::PlayerIndexOf(slots::PlayerBaseOf(i)) == i, "player index %d", i);
    // no player slot overlaps another, a clone slot, or the next game image (dllshotregionfire 0x83800000)
    const uint32_t lo = slots::PlayerBaseOf(i), hi = lo + slots::PlayerSizeOf(i);
    CHECK(slots::SlotOfAddress(lo) == -1 && slots::SlotOfAddress(hi - 1) == -1, "P%d not in a clone run", i);
    CHECK(!(lo < 0x83800000u && hi > 0x83800000u), "P%d below dllshotregionfire", i);
    for (int j = i + 1; j < slots::kPlayerCount; ++j)
      CHECK(hi <= slots::PlayerBaseOf(j) || slots::PlayerBaseOf(j) + slots::PlayerSizeOf(j) <= lo, "P%d/P%d", i, j);
  }
  CHECK(slots::PlayerSlotOf(0x89380000 + 0x1FFFFC) == 5 && slots::PlayerSlotOf(0x837FFFFC) == 0, "address in P");
  CHECK(slots::PlayerSlotOf(0x83800000) == -1 && slots::PlayerSlotOf(0x89F00000) == -1, "address past P0 / P10");
  CHECK(slots::ClaimPlayer(0x89380000, 0x1A0000, "tmpl:simon") == slots::PlayerClaim::kOk, "claim P5");
  CHECK(slots::ClaimPlayer(0x89380000, 0x1A0000, "tmpl:simon") == slots::PlayerClaim::kSame, "same image");
  CHECK(slots::ClaimPlayer(0x89380000, 0x100000, "char:0123") == slots::PlayerClaim::kTaken, "two images, one base");
  CHECK(slots::ClaimPlayer(0x836C0000, 0x1A0000, "tmpl:maria") == slots::PlayerClaim::kTooBig, "too big for P0");
  CHECK(slots::ClaimPlayer(0x836C0000, 0x140000, "tmpl:maria") == slots::PlayerClaim::kOk, "fits P0 exactly");
  CHECK(slots::ClaimPlayer(0x85800000, 0x1000, "tmpl:yoko") == slots::PlayerClaim::kNotASlot, "not a base");
  CHECK(slots::ClaimPlayer(0x85700000, 0x1000, "") == slots::PlayerClaim::kBadName, "no name");
  CHECK(slots::PlayerOwnerOf(5) == "tmpl:simon" && slots::PlayerOwnerOf(1).empty(), "player owners");
  CHECK(slots::ClaimAt(0x86000000, "module c") == slots::Claim::kOk && slots::FreeCount() == 63,
        "clone slots apart from player slots");
  CHECK(slots::ReleasePlayer("tmpl:simon") == 1 && slots::PlayerOwnerOf(5).empty(), "release at unload");
  CHECK(slots::ClaimPlayer(0x89380000, 0x100000, "char:0123") == slots::PlayerClaim::kOk, "base reused after");
  slots::Reset();
  CHECK(slots::PlayerOwnerOf(0).empty() && slots::PlayerOwnerOf(5).empty(), "reset clears player slots");
}

// ---- a fake guest ----

struct FakeMem final : clones::Mem {
  std::map<uint32_t, std::vector<uint8_t>> pages;  // 4 KiB pages
  void Map(uint32_t a, uint32_t n) {
    for (uint32_t p = a & ~0xFFFu; p < a + n; p += 0x1000) pages.emplace(p, std::vector<uint8_t>(0x1000, 0));
  }
  uint8_t* At(uint32_t a) {
    auto it = pages.find(a & ~0xFFFu);
    return it == pages.end() ? nullptr : &it->second[a & 0xFFF];
  }
  bool Read(uint32_t a, void* out, uint32_t n) override {
    for (uint32_t i = 0; i < n; ++i) {
      uint8_t* p = At(a + i);
      if (!p) return false;
      static_cast<uint8_t*>(out)[i] = *p;
    }
    return true;
  }
  bool Write(uint32_t a, const void* in, uint32_t n) override {
    for (uint32_t i = 0; i < n; ++i) {
      uint8_t* p = At(a + i);
      if (!p) return false;
      *p = static_cast<const uint8_t*>(in)[i];
    }
    return true;
  }
  uint32_t L32(uint32_t a) {
    uint32_t v = 0;
    Ld32(a, &v);
    return v;
  }
};

// The game's std::map layout (node: +0 left, +4 parent, +8 right, +0xC key, +0x10 value, +0x15 isnil; head: +4 root,
// isnil 1). The fake insert is a plain BST insert (the real one also rebalances; the registry only searches).
struct Guest {
  FakeMem m;
  uint32_t heap = 0x40000000;
  static constexpr uint32_t kMgr = 0x50000000;
  uint32_t class_head = 0, rec_head = 0;
  int insert_calls = 0;
  bool insert_fails = false, insert_says_no = false;

  uint32_t Alloc(uint32_t n) {
    const uint32_t a = heap;
    heap += (n + 15) & ~15u;
    m.Map(a, n);
    return a;
  }
  uint32_t NewHead() {
    const uint32_t h = Alloc(0x18);
    m.St32(h + 0, h), m.St32(h + 4, h), m.St32(h + 8, h);
    m.St8(h + 0x15, 1);
    return h;
  }
  void TreeInsert(uint32_t head, uint32_t key, uint32_t value) {
    const uint32_t n = Alloc(0x18);
    m.St32(n + 0, head), m.St32(n + 8, head), m.St32(n + 0xC, key), m.St32(n + 0x10, value);
    m.St8(n + 0x15, 0);
    uint32_t cur = m.L32(head + 4), parent = head;
    bool left = true;
    while (cur != head) {
      parent = cur;
      left = key < m.L32(cur + 0xC);
      cur = m.L32(cur + (left ? 0 : 8));
    }
    m.St32(n + 4, parent);
    if (parent == head)
      m.St32(head + 4, n);
    else
      m.St32(parent + (left ? 0 : 8), n);
  }
  Guest() {
    m.Map(clones::kMgrGlobal, 4);
    m.Map(kMgr, 0x400);
    m.St32(clones::kMgrGlobal, kMgr);
    // the class table: 56 entries, entry 9 zombi
    m.Map(clones::kClassTable, 8 * 56);
    const uint32_t zname = Alloc(16);
    m.Write(zname, "zombi", 6);
    m.St32(clones::kClassTable + 8 * 9, zname);
    m.St32(clones::kClassTable + 8 * 9 + 4, 0x8236E708);
    class_head = NewHead();
    m.St32(kMgr + 0x24, class_head);
    // the 56 classes: every base the tools offer, then fillers
    int n = 0;
    for (int i = 0; i < clones::kNumBase; ++i, ++n)
      TreeInsert(class_head, clones::Fnv1(clones::kBaseClasses[i].name), clones::kBaseClasses[i].factory);
    for (; n < 56; ++n) TreeInsert(class_head, 0x1000 + n, 0x82000000 + n);
    m.St32(kMgr + 0x28, 56);
    rec_head = NewHead();
    m.St32(kMgr + 0x30, rec_head);
    m.Map(0x82000000, 0x10);  // (nothing)
  }
  void AddRecord(uint32_t index, const char* name) {
    const uint32_t rec = Alloc(0x60);
    m.Write(rec + 0x50, name, static_cast<uint32_t>(std::strlen(name)));
    TreeInsert(rec_head, index, rec);
  }
  clones::InsertFn Insert() {
    return [this](uint32_t map, uint32_t key, uint32_t value, bool* inserted) {
      ++insert_calls;
      if (insert_fails) return false;
      if (map != kMgr + 0x20) return false;
      if (insert_says_no) {
        *inserted = false;
        return true;
      }
      TreeInsert(class_head, key, value);
      m.St32(kMgr + 0x28, m.L32(kMgr + 0x28) + 1);
      *inserted = true;
      return true;
    };
  }
  uint32_t NewObject(int cls, uint32_t handle) {
    const uint32_t o = Alloc(0xF800);
    m.St32(o, clones::kBaseClasses[cls].vtable);
    m.St32(o + clones::kHandle, handle);
    return o;
  }
};

static uint32_t FactoryOf(Guest& g, const char* name) {
  const int64_t n = clones::TreeFind(g.m, g.class_head, clones::Fnv1(name));
  return n > 0 ? g.m.L32(static_cast<uint32_t>(n) + 0x10) : 0;
}

static void TestParse() {
  auto s = clones::ParseSettings(
      "# tools\r\nengine 3\r\nclone zombi.010 0 0 -\r\nclone fafni.011 0 0 -\npoke fafni.011 EC 00\npoke fafni.011 "
      "F3C1 01\nclone zombi.012 1 1 41424344\ngravity zombi.012 1.5\npoke zombi.012 EC 01\npoke zombi.012 EC 01\npoke "
      "zombi.010 EC 00\npoke zombi.010 F3C1 01\nclone nope.013 0 0 -\nclone zombi.10 0 0 -\nclone zombi.010 0 0 -\n"
      "poke ghost.014 EC 01\nwhat now\nclone zombi.015 3 0 -\n");
  CHECK(s.items.size() == 3, "kept %zu", s.items.size());
  const auto* z10 = s.Find(clones::Fnv1("zombi.010"));
  const auto* f11 = s.Find(clones::Fnv1("fafni.011"));
  const auto* z12 = s.Find(clones::Fnv1("zombi.012"));
  CHECK(z10 && z10->boss == -1 && !z10->fall_done && !z10->NeedsEngine(), "zombi.010 plain");
  CHECK(f11 && f11->boss == 0 && f11->fall_done, "fafni.011 mini-boss, fall done");
  CHECK(z12 && z12->boss == 1 && z12->NeedsEngine() && z12->gravity && z12->mode == 1, "zombi.012");
  CHECK(Has(s.log, "a second boss poke"), "second poke refused");
  CHECK(Has(s.log, "poke EC 00 is not allowed on zombi"), "EC 00 on a non-boss refused");
  CHECK(Has(s.log, "poke F3C1 01 is not allowed on zombi"), "F3C1 on non-fafni refused");
  CHECK(Has(s.log, "nope.013 is not a base clone's name") && Has(s.log, "zombi.10 is not"), "names refused");
  CHECK(Has(s.log, "a second clone line"), "duplicate clone");
  CHECK(Has(s.log, "ghost.014: no clone line before"), "orphan poke");
  CHECK(Has(s.log, "refused: unknown"), "unknown line");
  CHECK(Has(s.log, "not 'clone <name>"), "bad mode");
  CHECK(!Has(s.log, "need the behaviour engine"), "no F5 note (bh_clonesai.h runs them)");
  auto noeng = clones::ParseSettings("clone zombi.010 0 0 -\n");
  CHECK(noeng.items.empty() && Has(noeng.log, "no engine line"), "engine first");
  CHECK(clones::ParseSettings("engine 3\n#" + std::string(9u << 20, 'x') + "\nclone zombi.010 0 0 -\n").items.size() == 1,
        "a file of any size is read");
  size_t many = 0;
  std::string big = "engine 3\n";
  for (int p = 17; p <= 20; ++p)
    for (int k = 0; k < 99; ++k) big += "clone zombi." + std::to_string(p) + std::to_string(k) + " 0 0 -\n", many++;
  CHECK(clones::ParseSettings(big).items.size() == many, "all %zu kept", many);
}

// The name's shape: the place has as many digits as it needs, one name per place.
static void TestCopyName() {
  std::string c;
  uint32_t p = 0, k = 0;
  CHECK(clones::CopyName("zombi.190", &c, &p, &k) && c == "zombi" && p == 19 && k == 0, "zombi.190");
  CHECK(clones::CopyName("zombi.1912", &c, &p, &k) && p == 19 && k == 12, "zombi.1912");
  CHECK(clones::CopyName("YA_SK7.9998", &c, &p, &k) && c == "YA_SK7" && p == 99 && k == 98, "YA_SK7.9998");
  CHECK(clones::CopyName("zombi.1010", &c, &p, &k) && p == 10 && k == 10, "zombi.1010");
  CHECK(clones::CopyName("zombi.101x0", &c, &p, &k) && c == "zombi" && p == 101 && k == 0, "zombi.101x0");
  CHECK(clones::CopyName("YA_SK7.99999x98", &c, &p, &k) && c == "YA_SK7" && p == 99999 && k == 98, "YA_SK7.99999x98");
  for (const char* n : {"zombi.99x0", "zombi.0101x0", "zombi.101x", "zombi.x0", "zombi.101x00", "zombi.101x1x2", "zombi.101xa"})
    CHECK(!clones::CopyName(n, nullptr, nullptr, nullptr), "%s is no copy's name", n);
  for (const char* n : {"zombi.19", "zombi.1901", "zombi.19x", "zombi", ".190", "zombies.190", "zombi.1900", "zombi.19012345678"})
    CHECK(!clones::CopyName(n, nullptr, nullptr, nullptr), "%s is no copy's name", n);
}

// The clone-uuids feature: "uuid <name> <uuid>" after a clone line keys it by that UUID; a file without one finds a
// clone by its record's UUID (the registry's), as before.
static void TestUuidLines() {
  const char* a = "c4c4c4c4-0000-5000-8000-000000000001";
  const char* b = "c4c4c4c40000500080000000000000aa";  // (the compact form)
  auto s = clones::ParseSettings(std::string("engine 3\nclone zombi.010 0 0 -\nuuid zombi.010 ") + a +
                                 "\nclone zombi.011 0 0 -\nuuid zombi.011 " + b + "\nuuid zombi.011 " + a +
                                 "\nclone zombi.012 0 0 -\nuuid zombi.012 " + a + "\nuuid ghost.013 " + a +
                                 "\nuuid zombi.012 nope\nuuid zombi.012\nclone zombi.014 0 0 -\n");
  CHECK(s.items.size() == 4, "kept %zu", s.items.size());
  hod::ids::Uuid ua, ub, uc;
  CHECK(hod::ids::Parse(a, &ua) && hod::ids::Parse(b, &ub), "parse");
  const auto* z10 = s.Find(clones::Fnv1("zombi.010"));
  const auto* z11 = s.Find(clones::Fnv1("zombi.011"));
  const auto* z12 = s.Find(clones::Fnv1("zombi.012"));
  CHECK(z10 && z10->has_uuid && z10->uuid == ua, "zombi.010 by its uuid line");
  CHECK(z11 && z11->has_uuid && z11->uuid == ub, "zombi.011: the first uuid line");
  CHECK(z12 && !z12->has_uuid, "zombi.012: a UUID another clone has is refused");
  CHECK(Has(s.log, "zombi.011: a second uuid line"), "second uuid line");
  CHECK(Has(s.log, "zombi.012: its UUID is zombi.010's"), "a taken UUID");
  CHECK(Has(s.log, "ghost.013: no clone line before its uuid line"), "orphan uuid line");
  CHECK(Has(s.log, "not 'uuid <name> <uuid>'"), "a bad uuid line");
  CHECK(!Has(s.log, "refused: unknown"), "uuid lines are known");
  CHECK(s.FindByUuid(ua, nullptr) == z10 && s.FindByUuid(ub, nullptr) == z11, "by uuid");
  // no uuid line: the record's UUID (the registry's, derived or declared) finds it; a uuid line wins over it
  CHECK(hod::ids::Parse("c4c4c4c4-0000-5000-8000-0000000000cc", &uc), "parse c");
  const auto rec = [&](const std::string& name, hod::ids::Uuid* out) {
    if (name == "zombi.012") *out = uc;
    else if (name == "zombi.010") *out = uc;  // (ignored: zombi.010 has its own line)
    else return false;
    return true;
  };
  CHECK(s.FindByUuid(uc, rec) == z12, "derived: by its record's UUID");
  CHECK(s.FindByUuid(uc, nullptr) == nullptr, "no resolver: none");
  CHECK(s.FindByUuid(hod::ids::Uuid{}, rec) == nullptr, "nil: none");
}

static void TestSync() {
  Guest g;
  clones::Registry r;
  // records: base game (index < 56), a DLC enemy's own, clones at their package places, a misplaced one, an unknown base
  g.AddRecord(9, "zombi");
  g.AddRecord(56, "DLL_FCaxe");
  g.AddRecord(56 + 0 * 10 + 1, "zombi.011");    // package 1 slot 1
  g.AddRecord(56 + 1 * 10 + 3, "fafni.023");    // package 2 slot 3
  g.AddRecord(56 + 2 * 10 + 0, "x1dr00.030");   // package 3 slot 0
  g.AddRecord(80, "zombi.015");                 // not package 1 slot 5's place (61)
  g.AddRecord(56 + 3 * 10 + 1, "ghost.041");    // not a base
  g.AddRecord(56 + 4 * 10 + 2, "zombi.x52");    // not the shape
  r.SetSettings(clones::ParseSettings("engine 3\nclone fafni.023 0 0 -\npoke fafni.023 EC 00\npoke fafni.023 F3C1 01\n"
                                      "clone zombi.011 0 0 -\npoke zombi.011 EC 01\nclone x1dr00.030 0 0 -\n"));
  std::vector<std::string> log;
  r.Sync(g.m, g.Insert(), &log);
  CHECK(!r.Off() && r.Added() == 3, "added %u off %d", r.Added(), r.Off());
  CHECK(Has(log, "clones: ready (class map of 56 classes)"), "ready");
  CHECK(FactoryOf(g, "zombi.011") == 0x8236E708 && FactoryOf(g, "fafni.023") == 0x8228ECD8 &&
            FactoryOf(g, "x1dr00.030") == 0x8225D2B0,
        "factories");
  CHECK(FactoryOf(g, "zombi.015") == 0 && Has(log, "zombi.015 -> zombi skipped: its record is not at its own"), "misplaced");
  CHECK(Has(log, "ghost.041 -> ghost skipped: not a base"), "unknown base");
  CHECK(!Has(log, "zombi.x52") && !Has(log, "DLL_FCaxe"), "other shapes silent");
  CHECK(Has(log, "fafni.023 -> fafni (8228ECD8) added (with its boss settings)"), "boss settings noted");
  // a second stage: nothing new, "present" not logged again
  log.clear();
  const int calls = g.insert_calls;
  r.Sync(g.m, g.Insert(), &log);
  CHECK(g.insert_calls == calls && r.Added() == 3 && Has(log, "zombi.011 -> zombi (8236E708) present"),
        "second stage: present, nothing inserted");
  log.clear();
  r.Sync(g.m, g.Insert(), &log);
  CHECK(log.empty(), "third stage quiet (%zu lines)", log.size());

  // the spawn: a copy's object
  const uint32_t mgr = Guest::kMgr;
  g.m.St32(mgr + clones::kMgrNetCounter, 40);
  const int fafni = clones::ClassIndex("fafni"), zombi = clones::ClassIndex("zombi"), dra = clones::ClassIndex("x1dr00");
  const uint32_t of = g.NewObject(fafni, 0x101), oz = g.NewObject(zombi, 0x102), od = g.NewObject(dra, 0x103),
                 stock = g.NewObject(zombi, 0x104);
  g.m.St8(of + clones::kBossByte, 1);
  log.clear();
  r.OnFactory(g.m, of, clones::Fnv1("fafni.023"), mgr, &log);
  r.OnFactory(g.m, oz, clones::Fnv1("zombi.011"), mgr, &log);
  r.OnFactory(g.m, od, clones::Fnv1("x1dr00.030"), mgr, &log);
  r.OnFactory(g.m, stock, clones::Fnv1("zombi"), mgr, &log);
  uint8_t b = 0;
  g.m.Ld8(of + clones::kBossByte, &b);
  CHECK(b == 0, "fafni copy mini-boss: %u", b);
  g.m.Ld8(of + clones::kFallDone, &b);
  CHECK(b == 1, "fafni fall done");
  g.m.Ld8(oz + clones::kBossByte, &b);
  CHECK(b == 1, "zombi copy boss");
  CHECK(g.m.L32(od + clones::kDraNetIds) == 40 && g.m.L32(mgr + clones::kMgrNetCounter) == 43, "dracula ids");
  CHECK(Has(log, "x1dr00 copy object") && Has(log, "net ids 40..42"), "dracula logged");
  CHECK(r.ClassOfCopy(g.m, of) == fafni && r.ClassOfCopy(g.m, oz) == zombi && r.ClassOfCopy(g.m, od) == dra,
        "copies known");
  CHECK(r.ClassOfCopy(g.m, stock) == -1, "the stock zombie is no copy");
  // a Dracula copy made by another manager: its ids are left
  const uint32_t od2 = g.NewObject(dra, 0x105);
  log.clear();
  r.OnFactory(g.m, od2, clones::Fnv1("x1dr00.030"), mgr + 4, &log);
  CHECK(g.m.L32(od2 + clones::kDraNetIds) == 0 && Has(log, "not made by the spawn"), "other manager");
  // an object of another class under a clone hash: left alone
  const uint32_t odd = g.NewObject(clones::ClassIndex("evil"), 0x106);
  log.clear();
  r.OnFactory(g.m, odd, clones::Fnv1("zombi.011"), mgr, &log);
  CHECK(r.ClassOfCopy(g.m, odd) == -1 && Has(log, "not the class's own object"), "wrong vtable");
  r.OnFactory(g.m, 0, clones::Fnv1("zombi.011"), mgr, &log);  // (no object: nothing)

  // the defeat of a copy made a boss
  log.clear();
  r.OnStageUpdate(g.m, &log);
  g.m.Ld8(oz + clones::kDefeated, &b);
  CHECK(b == 0 && log.empty(), "alive: not defeated");
  g.m.St8(oz + clones::kDying, 1);
  g.m.St8(of + clones::kDying, 1);
  g.m.St8(of + clones::kFallDone, 0);
  r.OnStageUpdate(g.m, &log);
  g.m.Ld8(oz + clones::kDefeated, &b);
  CHECK(b == 1 && Has(log, "zombi.011 object") && Has(log, "defeated"), "dying -> defeated");
  g.m.Ld8(of + clones::kDefeated, &b);
  CHECK(b == 0, "a mini-boss is never defeated by us");
  g.m.Ld8(of + clones::kFallDone, &b);
  CHECK(b == 1, "fall done kept");
  // an object freed and reused (another handle) is forgotten
  g.m.St32(oz + clones::kHandle, 0x999);
  r.OnStageUpdate(g.m, &log);
  CHECK(r.ClassOfCopy(g.m, oz) == -1 && r.CopyCount() == 3, "freed copy forgotten (%zu)", r.CopyCount());
  r.StageEnd();
  CHECK(r.CopyCount() == 0 && r.ClassOfCopy(g.m, of) == -1, "stage end");
}

// 300 copies in 4 packages, most past their package's 10th record: each in the class map, each with its own settings.
static void TestMany() {
  Guest g;
  clones::Registry r;
  hod::enemyrec::Begin(56);
  std::vector<std::pair<uint32_t, std::string>> recs;
  std::string text = "engine 3\n";
  for (uint32_t p = 17; p <= 20; ++p)
    for (uint32_t k = 0; k < 75; ++k) {
      const std::string name = (k % 2 ? "zombi." : "fafni.") + std::to_string(p) + std::to_string(k);
      recs.emplace_back(hod::enemyrec::Assign(p, k), name);
      text += "clone " + name + " 0 0 -\n";
      if (k % 4 < 2) text += "poke " + name + (k % 2 ? " EC 01\n" : " EC 00\n");
    }
  for (size_t i = 0; i < recs.size(); ++i) {  // (a mixed order: the fake's tree isn't balanced)
    const auto& [index, name] = recs[i * 137 % recs.size()];
    g.AddRecord(index, name.c_str());
  }
  g.AddRecord(5000, "zombi.1775");  // (a name of a place its package has no record at)
  r.SetSettings(clones::ParseSettings(text));
  std::vector<std::string> log;
  r.Sync(g.m, g.Insert(), &log);
  CHECK(!r.Off() && r.Added() == 300, "added %u off %d", r.Added(), r.Off());
  CHECK(Has(log, "zombi.1775 -> zombi skipped"), "a misplaced one");
  uint32_t handle = 0x100;
  for (const auto& [index, name] : recs) {
    const bool zombi = name[0] == 'z';
    const int c = clones::ClassIndex(zombi ? "zombi" : "fafni");
    const uint32_t o = g.NewObject(c, ++handle);
    g.m.St8(o + clones::kBossByte, 7);
    r.OnFactory(g.m, o, clones::Fnv1(name.c_str()), Guest::kMgr, &log);
    const bool poked = text.find("poke " + name + " ") != std::string::npos;
    uint8_t b = 0;
    g.m.Ld8(o + clones::kBossByte, &b);
    CHECK(r.ClassOfCopy(g.m, o) == c && b == (poked ? (zombi ? 1 : 0) : 7), "%s: boss byte %u", name.c_str(), b);
  }
  CHECK(r.CopyCount() == 300, "300 live copies (%zu)", r.CopyCount());
  hod::enemyrec::Begin(56);
}

// the title started again in this process (Exit Game, "Restart"): a new class map without our entries; and a spawner's
// member, made with no spawn manager by its name's hash
static void TestRestart() {
  clones::Registry r;
  r.SetSettings(clones::ParseSettings("engine 3\nclone zombi.011 0 0 -\npoke zombi.011 EC 01\n"));
  for (int launch = 0; launch < 3; ++launch) {
    Guest g;
    g.AddRecord(56 + 0 * 10 + 1, "zombi.011");
    std::vector<std::string> log;
    if (launch) r.NewLaunch();
    r.Sync(g.m, g.Insert(), &log);
    CHECK(!r.Off() && r.Added() == 1 && FactoryOf(g, "zombi.011") == 0x8236E708, "launch %d: off %d added %u", launch,
          r.Off(), r.Added());
    const int zombi = clones::ClassIndex("zombi");
    const uint32_t o = g.NewObject(zombi, 0x102);
    r.OnFactory(g.m, o, clones::Fnv1("zombi.011"), 0, &log);
    CHECK(r.ClassOfCopy(g.m, o) == zombi, "launch %d: a spawner's member is a copy", launch);
    uint8_t boss = 0;
    g.m.Ld8(o + clones::kBossByte, &boss);
    CHECK(boss == 1, "launch %d: with its settings", launch);
  }
}

static void TestFailClosed() {
  {  // a map that changed size without us
    Guest g;
    clones::Registry r;
    g.AddRecord(57, "zombi.011");
    std::vector<std::string> log;
    r.Sync(g.m, g.Insert(), &log);
    g.m.St32(Guest::kMgr + 0x28, 99);
    r.Sync(g.m, g.Insert(), &log);
    CHECK(r.Off() && Has(log, "changed size without us"), "size");
    const uint32_t o = g.NewObject(clones::ClassIndex("zombi"), 1);
    r.OnFactory(g.m, o, clones::Fnv1("zombi.011"), Guest::kMgr, &log);
    CHECK(r.ClassOfCopy(g.m, o) == -1, "off: no copies");
  }
  {  // another class table
    Guest g;
    clones::Registry r;
    g.m.St32(clones::kClassTable + 8 * 9 + 4, 0x82000000);
    std::vector<std::string> log;
    r.Sync(g.m, g.Insert(), &log);
    CHECK(r.Off() && Has(log, "not title update 2's"), "class table");
  }
  {  // no manager yet: wait
    Guest g;
    clones::Registry r;
    g.m.St32(clones::kMgrGlobal, 0);
    std::vector<std::string> log;
    r.Sync(g.m, g.Insert(), &log);
    CHECK(!r.Off() && log.empty(), "no manager: next stage");
  }
  {  // the insert can't be called: skipped, not off
    Guest g;
    clones::Registry r;
    g.AddRecord(57, "zombi.011");
    g.insert_fails = true;
    std::vector<std::string> log;
    r.Sync(g.m, g.Insert(), &log);
    CHECK(!r.Off() && Has(log, "could not be called") && FactoryOf(g, "zombi.011") == 0, "insert refused");
    g.insert_fails = false;
    log.clear();
    r.Sync(g.m, g.Insert(), &log);
    CHECK(FactoryOf(g, "zombi.011") == 0x8236E708 && Has(log, "added"), "next stage adds it");
  }
  {  // the map says it did not take it: off
    Guest g;
    clones::Registry r;
    g.AddRecord(57, "zombi.011");
    g.insert_says_no = true;
    std::vector<std::string> log;
    r.Sync(g.m, g.Insert(), &log);
    CHECK(r.Off() && Has(log, "did not change as expected"), "not inserted");
  }
  {  // a hash already there with another class's factory
    Guest g;
    clones::Registry r;
    g.TreeInsert(g.class_head, clones::Fnv1("zombi.011"), 0x82111111);
    g.m.St32(Guest::kMgr + 0x28, 57);
    g.AddRecord(57, "zombi.011");
    std::vector<std::string> log;
    r.Sync(g.m, g.Insert(), &log);
    CHECK(r.Off() && Has(log, "56 classes"), "map not 56 at first: off");
  }
  {  // a broken record map
    Guest g;
    clones::Registry r;
    g.m.St32(Guest::kMgr + 0x30, 0x7F000000);
    std::vector<std::string> log;
    r.Sync(g.m, g.Insert(), &log);
    CHECK(r.Off() && Has(log, "record map does not look like one"), "record map");
  }
}

int main() {
  TestSlots();
  TestParse();
  TestUuidLines();
  TestCopyName();
  TestSync();
  TestMany();
  TestFailClosed();
  TestRestart();
  std::printf("test_f4: %d checks, %d failures\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
