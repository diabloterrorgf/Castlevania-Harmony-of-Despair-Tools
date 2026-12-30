// OpenHoD: run-time enemy spawns, offline (row T-recomp-fork-spawn-enemy): spawn.cpp's queue, refusals, declared kinds,
// tickets, the SPN codec and the net id a run-time call gives (the copy-port's edit), with no game.
#include <array>
#include <bit>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include "../ids/uuid.h"
#include "../spawn/spawn.h"

namespace sp = hod::spawn;

static int g_fail = 0;
#define CHECK(c, what)                                   \
  do {                                                   \
    if (!(c)) {                                          \
      std::printf("FAIL %s (line %d)\n", what, __LINE__); \
      ++g_fail;                                          \
    }                                                    \
  } while (0)

static const char* kZombiUuid = "0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978";

static sp::Facts Playing() {
  sp::Facts f;
  f.in_stage = true;
  f.mod_chapter = true;
  f.chapter = 40;
  f.w_px = 1024;
  f.h_px = 512;
  return f;
}

static void Records() {
  std::vector<sp::Record> recs;
  sp::Record z;
  z.name = "zombi";
  const uint8_t u[16] = {0x0f, 0x8b, 0x8d, 0x7e, 0x6a, 0x5c, 0x4b, 0x3a, 0x9e, 0x1f, 0x2d, 0x3c, 0x4b, 0x5a, 0x69, 0x78};
  std::memcpy(z.uuid, u, 16);
  z.has_uuid = true;
  recs.push_back(z);
  for (const char* n : {"bat", "skel.011", "brau", "brau.012", "DLL_FCmedusa", "fu_sg"}) {
    sp::Record r;
    r.name = n;
    recs.push_back(r);
  }
  sp::SetRecords(recs);
}

static sp::Why PushWhy(const std::string& kind, int32_t x = 100, int32_t y = 100) {
  sp::Why w = sp::Why::kOk;
  sp::Push(kind, x, y, 1, 0, &w);
  return w;
}

int main() {
  Records();
  sp::ResetStage();
  // ---- refusals before the queue
  {
    sp::SetFacts(sp::Facts{});
    CHECK(PushWhy("zombi") == sp::Why::kNoStage, "no stage");
    sp::Facts f = Playing();
    f.mod_chapter = false;
    sp::SetFacts(f);
    CHECK(PushWhy("zombi") == sp::Why::kOfficial, "an official chapter");
    sp::SetFacts(Playing());
    CHECK(PushWhy("zombi") == sp::Why::kNotDeclared, "not placed, no line");
    sp::AddPlaced("zombi\0\0\0\0\0\0\0\0\0\0", 16);
    sp::AddPlaced("bat", 3);
    sp::AddPlaced("brau", 4);
    CHECK(PushWhy("brau") == sp::Why::kBoss, "a boss class");
    CHECK(PushWhy("brau.012") == sp::Why::kBoss, "a boss copy");
    CHECK(PushWhy("DLL_FCmedusa") == sp::Why::kBoss, "Queen Medusa");
    CHECK(PushWhy("nosuch") == sp::Why::kNoRecord, "no record");
    CHECK(PushWhy("a name far too long") == sp::Why::kBadKind, "a bad name");
    CHECK(PushWhy("zombi", -1, 5) == sp::Why::kOutside, "x < 0");
    CHECK(PushWhy("zombi", 1024, 5) == sp::Why::kOutside, "x past the map");
    CHECK(PushWhy("zombi", 5, 512) == sp::Why::kOutside, "y past the map");
    CHECK(PushWhy("11111111-2222-4333-8444-555555555555") == sp::Why::kNoRecord, "a UUID no record has");
    f = Playing();
    f.online = true;
    sp::SetFacts(f);
    CHECK(PushWhy("zombi") == sp::Why::kNotHost, "online guest");
    f.host = true;
    sp::SetFacts(f);
    CHECK(PushWhy("zombi") == sp::Why::kNoPeerSupport, "online host, a member lacks spawn");
    f.peers_ok = true;
    sp::SetFacts(f);
    CHECK(PushWhy("zombi") == sp::Why::kOk, "online host, every member has spawn");
    sp::SetFacts(Playing());
    sp::Take();
  }
  // ---- declared by a mod line: every chapter, or the level script's own
  {
    CHECK(PushWhy("fu_sg") == sp::Why::kNotDeclared, "fu_sg not yet declared");
    sp::SetModKinds({{41, "fu_sg"}});
    CHECK(PushWhy("fu_sg") == sp::Why::kNotDeclared, "a level script's line for another chapter");
    sp::SetModKinds({{40, "fu_sg"}});
    CHECK(PushWhy("fu_sg") == sp::Why::kOk, "a level script's line for this chapter");
    sp::SetModKinds({{-1, "skel.011"}});
    CHECK(PushWhy("skel.011") == sp::Why::kOk, "a mod's line: every chapter");
    sp::Take();
    sp::ResetStage();
    sp::SetModKinds({{-1, kZombiUuid}});
    CHECK(PushWhy("zombi") == sp::Why::kOk, "a line by UUID declares the record");
    sp::SetModKinds({});
    sp::Take();
  }
  // ---- one enemy in two packages: the running chapter's, not the first package's
  {
    const uint8_t u[16] = {0x22, 0x22, 0x22, 0x22, 0x22, 0x22, 0x42, 0x22, 0x82, 0x22, 0x22, 0x22, 0x22, 0x22, 0x22, 0x22};
    const std::string worm = "22222222-2222-4222-8222-222222222222";
    std::vector<sp::Record> recs;
    for (const auto& [name, package] : {std::pair{"wormA", 19u}, {"wormB", 20u}}) {
      sp::Record r;
      r.name = name;
      std::memcpy(r.uuid, u, 16);
      r.has_uuid = true;
      r.package = package;
      recs.push_back(r);
    }
    sp::SetRecords(recs);
    const auto made = [&worm]() -> std::string {
      sp::Why w = sp::Why::kOk;
      if (!sp::Push(worm, 100, 100, 1, 0, &w)) return sp::WhyText(w);
      return sp::Take().at(0).name;
    };
    sp::ResetStage();
    sp::SetFacts(Playing());
    sp::AddPlaced("wormB", 5);
    CHECK(made() == "wormB", "placed by the second package's chapter");
    sp::ResetStage();
    sp::AddPlaced("wormA", 5);
    CHECK(made() == "wormA", "placed by the first's");
    // not placed, a script's line by UUID: the chapter's own package
    sp::ResetStage();
    sp::SetModKinds({{-1, worm}});
    sp::Facts f = Playing();
    f.package = 20;
    sp::SetFacts(f);
    CHECK(made() == "wormB", "a line by UUID in the second's chapter");
    CHECK(sp::Declared("wormA") && sp::Declared("wormB"), "the line declares the enemy, whichever record");
    f.package = 7;
    sp::SetFacts(f);
    CHECK(made() == "wormA", "a chapter of another package: the first");
    sp::SetModKinds({});
    CHECK(made() == sp::WhyText(sp::Why::kNotDeclared), "neither placed nor declared");
    sp::SetFacts(Playing());
    Records();
  }
  // ---- tickets, the queue, answers
  {
    sp::ResetStage();
    sp::AddPlaced("zombi", 5);
    sp::AddPlaced("bat", 3);
    sp::Why w = sp::Why::kOk;
    const uint32_t t1 = sp::Push(kZombiUuid, 200, 300, -1, 7, &w);
    const uint32_t t2 = sp::Push("zombi", 10, 20, 1, 0, &w);
    CHECK(t1 && t2 && t2 != t1, "two tickets");
    CHECK(sp::Query(t1).state == sp::State::kPending, "pending");
    std::vector<sp::Request> q = sp::Take();
    CHECK(q.size() == 2 && q[0].ticket == t1 && q[0].name == "zombi" && q[0].has_uuid && q[0].x == 200 &&
              q[0].y == 300 && q[0].facing == 0 && q[0].param == 7 && q[1].facing == 1,
          "the queue: oldest first, the UUID resolved, facing -1 (left) = 0, as the game reads it");
    CHECK(sp::Take().empty(), "taken once");
    sp::Done(t1, 0x00030011, 0x40001000, 9);
    sp::Refuse(t2, sp::Why::kListFull);
    sp::Answer a = sp::Query(t1);
    CHECK(a.state == sp::State::kDone && a.handle == 0x00030011 && a.obj == 0x40001000 && a.net_id == 9, "done");
    a = sp::Query(t2);
    CHECK(a.state == sp::State::kRefused && a.why == sp::Why::kListFull, "refused");
    CHECK(sp::Query(999999).state == sp::State::kUnknown, "never given");
    CHECK(sp::StageCounts().made == 1 && sp::StageCounts().refused == 1, "counts");
    // a wave of 3,000 in one frame: all wait, all are taken, each ticket keeps its answer
    uint32_t wave0 = 0, wave1 = 0;
    for (int i = 0; i < 3000; i++) {
      wave1 = sp::Push("zombi", 1, 1, 1, static_cast<uint32_t>(i), &w);
      if (!i) wave0 = wave1;
    }
    q = sp::Take();
    CHECK(q.size() == 3000 && q[2999].param == 2999 && wave1 == wave0 + 2999, "a wave of 3,000");
    for (const sp::Request& r : q) sp::Done(r.ticket, r.ticket, 1, 1);
    CHECK(sp::Query(wave0).handle == wave0 && sp::Query(wave1).handle == wave1, "every ticket of the wave answered");
    const uint32_t t3 = sp::Push("bat", 1, 1, 1, 0, &w);
    sp::ResetStage();
    CHECK(sp::Query(t3).state == sp::State::kRefused && sp::Query(t3).why == sp::Why::kStageEnded,
          "the stage ended: refused");
    CHECK(sp::StageCounts().made == 0, "counts reset");
    CHECK(PushWhy("bat") == sp::Why::kNotDeclared, "the placed kinds went with the stage");
    for (int i = 0; i < sp::kKeep + 5; i++) {
      sp::AddPlaced("bat", 3);
      const uint32_t t = sp::Push("bat", 1, 1, 1, 0, &w);
      sp::Take();
      sp::Done(t, 1, 1, 1);
    }
    CHECK(sp::Query(t1).state == sp::State::kUnknown, "old answers forgotten");
  }
  // ---- an enemy's child: no line has to declare it, but it is no boss, has a record, and comes inside the map
  {
    sp::ResetStage();
    sp::Record owl;
    owl.name = "DLL_Owl", owl.has_uuid = true;
    hod::ids::Uuid u;
    CHECK(hod::ids::Parse("6706fdaf-49b7-42c6-937c-9598c6ebf32f", &u), "a UUID");
    std::memcpy(owl.uuid, u.b, 16);
    sp::Record boss;
    boss.name = "death";
    sp::SetRecords({owl, boss});
    sp::Facts f;
    f.in_stage = f.mod_chapter = true, f.chapter = 40, f.w_px = 1000, f.h_px = 500;
    f.online = true, f.host = false;   // (who makes it is settled before)
    sp::SetFacts(f);
    sp::Request r;
    sp::Why w = sp::Why::kFailed;
    CHECK(sp::ChildRequest("6706FDAF-49b7-42c6-937c-9598c6ebf32f", 10, 20, 0, &r, &w) && w == sp::Why::kOk && r.name == "DLL_Owl" && r.has_uuid && r.x == 10 &&
              r.y == 20 && r.facing == 0 && r.ticket == 0 && r.parent == sp::kNoParent, "a child nobody declared");
    CHECK(!sp::Push("DLL_Owl", 10, 20, 1, 0, &w), "a mod's own spawn of it is refused as before");
    CHECK(sp::ChildRequest("DLL_Owl", 10, 20, 1, &r, &w) && r.name == "DLL_Owl" && r.has_uuid && r.uuid[0] == 0x67, "by its record's name, with the UUID its record has here");
    CHECK(!sp::ChildRequest("6706fdaf-49b7-42c6-937c-9598c6ebf32f", 1000, 20, 0, &r, &w) && w == sp::Why::kOutside, "outside");
    CHECK(!sp::ChildRequest("11111111-2222-4333-8444-555555555555", 10, 20, 0, &r, &w) && w == sp::Why::kNoRecord, "not installed");
    CHECK(!sp::ChildRequest("death", 10, 20, 0, &r, &w) && w == sp::Why::kBoss, "a boss");
    sp::ResetStage();
    sp::SetRecords({});
    sp::SetFacts({});
  }
  // ---- SPN
  {
    sp::Spn s;
    s.seq = 77;
    s.chapter = 40;
    s.net_id = 0x1234;
    std::memcpy(s.name, "skel.011", 9);
    s.uuid[0] = 0xAB;
    s.x = -100;
    s.y = 4000;
    s.facing = 1;
    s.param = 0xDEADBEEF;
    s.run = 0xC0FFEE01;
    s.parent = 0x0203, s.entry = 0x0405, s.asker = 0x0A000002, s.number = 0x11223344;
    const std::vector<uint8_t> w = sp::Encode(s);
    CHECK(w.size() == sp::kSpnBytes, "SPN size");
    sp::Spn d;
    CHECK(sp::Decode(w.data(), w.size(), &d) && d.seq == 77 && d.chapter == 40 && d.net_id == 0x1234 &&
              !std::strcmp(d.name, "skel.011") && d.uuid[0] == 0xAB && d.x == -100 && d.y == 4000 && d.facing == 1 &&
              d.param == 0xDEADBEEF && d.run == 0xC0FFEE01 && d.parent == 0x0203 && d.entry == 0x0405 && d.asker == 0x0A000002 && d.number == 0x11223344 &&
              sp::Spn{}.parent == sp::kNoParent,
          "SPN round trip");
    CHECK(!sp::Decode(w.data(), w.size() - 1, &d), "short SPN");
    std::vector<uint8_t> bad = w;
    bad[0] = 9;
    CHECK(!sp::Decode(bad.data(), bad.size(), &d), "another SPN version");
    // (a same-stage restart: the same chapter, a new seed)
    CHECK(sp::SpnFits(s, 40, 40, 0xC0FFEE01) == sp::Fit::kYes, "this run's SPN");
    CHECK(sp::SpnFits(s, 40, 40, 0xC0FFEE02) == sp::Fit::kOtherRun, "a late SPN of the run before the restart");
    CHECK(sp::SpnFits(s, 41, 40, 0xC0FFEE01) == sp::Fit::kOtherChapter, "another chapter's SPN");
    CHECK(sp::SpnFits(s, 40, 40, 0) == sp::Fit::kYes, "no seed here: not compared");
    s.run = 0;
    CHECK(sp::SpnFits(s, 40, 40, 5) == sp::Fit::kYes, "no seed from the host: not compared");
  }
  // ---- the net id a run-time call gives (the copy-port's edit at loc_8224C834)
  {
    CHECK(sp::NetIdFor(41) == 41 && !sp::RunTime(), "no call: the game's own counter");
    sp::BeginCall(false, 0);
    CHECK(sp::RunTime(), "a run-time call");
    CHECK(sp::NetIdFor(50) == 50, "the host: its own counter");
    CHECK(sp::NetIdFor(51) == 51, "a second store (an enemy it made) follows");
    uint16_t first = 0;
    CHECK(sp::EndCall(&first) && first == 50 && !sp::RunTime(), "the call's first id");
    sp::BeginCall(true, 70);
    CHECK(sp::NetIdFor(60) == 70, "a guest: the host's first id");
    CHECK(sp::NetIdFor(71) == 71, "then its counter, which followed");
    CHECK(sp::EndCall(&first) && first == 70, "the guest's first");
    sp::BeginCall(true, 70);
    CHECK(!sp::EndCall(&first), "nothing stored: no first");
    sp::BeginCall(true, 90);
    std::thread other([] { CHECK(sp::NetIdFor(5) == 5 && !sp::RunTime(), "another thread's spawn is the game's"); });
    other.join();
    CHECK(sp::NetIdFor(6) == 90, "this thread's call");
    sp::EndCall(nullptr);
    CHECK(sp::NetIdFor(0x10005) == 0x10005, "a counter past 16 bits stays a word");
  }
  // ---- what a guest makes of an SPN: the host's only, and only what the host could have asked for
  {
    sp::Facts f;
    f.in_stage = f.mod_chapter = f.online = true;
    f.w_px = 640, f.h_px = 480;
    sp::Spn s;
    s.net_id = 9, s.x = 639, s.y = 0;
    const auto why = [&](bool from_host = true, const char* name = "zombi") { return sp::SpnAllowed(s, name, from_host, f); };
    CHECK(why() == sp::Why::kOk, "the host's");
    CHECK(why(false) == sp::Why::kNotHost, "another member's");
    CHECK(why(true, "death.003") == sp::Why::kBoss && why(true, "") == sp::Why::kBadKind, "a boss, no name");
    const int32_t far = 0x7FFFFFFF;
    const std::pair<int32_t, int32_t> out[] = {{640, 0}, {0, 480}, {-1, 0}, {0, -1}, {far, 0}, {0, -far - 1}};
    for (const auto& [x, y] : out) {
      s.x = x, s.y = y;
      CHECK(why() == sp::Why::kOutside, "outside the map");
    }
    s.x = 5000, s.y = 0, f.w_px = f.h_px = 0;
    CHECK(why() == sp::Why::kOk, "a map of unknown size: only below 0 is outside");
    s.net_id = 0xFFFF;
    CHECK(why() == sp::Why::kBadKind, "no net id");
    s.net_id = 9, f.mod_chapter = false;
    CHECK(why() == sp::Why::kOfficial, "an official chapter");
  }
  // ---- boss names
  CHECK(sp::IsBossName("x1dr00") && sp::IsBossName("honeb") && sp::IsBossName("death.003") && sp::IsBossName("x1dr01") && sp::IsBossName("DRA3.002") &&
            sp::IsBossName("DLL_FCmedusa.004") && !sp::IsBossName("medusa") && !sp::IsBossName("medusa.004") &&
            !sp::IsBossName("zombi") && !sp::IsBossName("deathx"),
        "boss names");
  // ---- a guest that loads for long keeps every spawn, in order; only a byte bound loses any, and says how many
  {
    sp::HeldSpns held;
    uint64_t lost = 9;
    bool all = true;
    for (uint32_t i = 0; i < 5000; i++) {
      sp::Spn s;
      s.seq = i;
      all = held.Add(7, s) && all;
    }
    const auto got = held.Take(&lost);
    bool order = got.size() == 5000;
    for (uint32_t i = 0; order && i < 5000; i++) order = got[i].spn.seq == i && got[i].from == 7;
    CHECK(all && order && lost == 0 && held.Take(&lost).empty(), "5,000 held spawns");
    sp::HeldSpns small(3 * sizeof(sp::HeldSpn));
    for (uint32_t i = 0; i < 5; i++) small.Add(1, sp::Spn{});
    CHECK(small.Take(&lost).size() == 3 && lost == 2 && small.Take(&lost).empty() && lost == 0, "the byte bound");
  }
  // ---- a new host's spawns wait until this PC knows it is the host, in order, and not for ever
  {
    sp::HeldSpns held;
    uint64_t lost = 0;
    for (uint32_t i = 0; i < 3; i++) {
      sp::Spn s;
      s.seq = i;
      held.Add(7, s);
    }
    auto got = held.Take(&lost);
    CHECK(got[0].MayWait(1000) && got[0].MayWait(1000 + sp::HeldSpn::kNewHostMs - 1) &&
              !got[0].MayWait(1000 + sp::HeldSpn::kNewHostMs) && got[1].MayWait(50000),
          "waits for a while");
    sp::Spn later;
    later.seq = 3;
    held.Add(7, later);
    const uint64_t since = got[1].since;
    held.Return(std::move(got));
    const auto next = held.Take(&lost);
    bool order = next.size() == 4 && next[1].since == since && next[3].since == 0;
    for (uint32_t i = 0; order && i < 4; i++) order = next[i].spn.seq == i;
    CHECK(order && lost == 0 && held.Take(&lost).empty(), "in front of what came since");
  }
  // ---- the area of the two enemies that fly between the ends of one
  {
    using sp::AreaOf;
    const auto f = [](float v) { return std::bit_cast<uint32_t>(v); };
    const auto at = [](const std::vector<sp::FieldWrite>& w, uint32_t field) {
      for (const auto& one : w)
        if (one.at == field) return one.value;
      return 0xDEADu;
    };
    const auto none = [](const sp::AreaWrites& w) { return w.now.empty() && w.then.empty(); };
    CHECK(none(AreaOf("zombi", 100, 50, 1, 4000)) && none(AreaOf("DLL_FCmedusa", 100, 50, 1, 4000)) && none(AreaOf("", 0, 0, 1, 0)), "nobody else has one");
    auto w = AreaOf("medusa", 2060, 675, 1, 4000);
    CHECK(w.now.size() == 4 && at(w.now, 62504) == f(2060) && at(w.now, 62508) == f(2060) && at(w.now, 62512) == f(675) && at(w.now, 62516) == f(675), "she starts where she was made, whichever end she draws");
    CHECK(w.then.size() == 2 && at(w.then, 62504) == f(2060) && at(w.then, 62508) == f(2540), "then to the right: she is at the left end");
    w = AreaOf("medusa", 2060, 675, 0, 4000);
    CHECK(at(w.now, 62504) == f(2060) && at(w.now, 62508) == f(2060) && at(w.then, 62504) == f(1580) && at(w.then, 62508) == f(2060), "to the left: at the right end");
    w = AreaOf("DLL_FCmeduhead", 2060, 675, 0, 4000);
    CHECK(w.then.empty() && w.now.size() == 5 && w.now[0].at == 62340 && w.now[0].value == 1 && w.now[0].bytes == 1 && at(w.now, 62344) == f(1580) && at(w.now, 62348) == f(675) &&
              at(w.now, 62352) == f(2060) && at(w.now, 62356) == f(675) && w.now[1].bytes == 4,
          "R. Medusa's, on the game's side");
    // {x, facing, the stage's width, the area}
    for (const auto& [x, facing, width, l, r] : {std::array{3700, 1, 4000, 3700, 4000}, {3900, 1, 4000, 3420, 3900}, {100, 0, 4000, 100, 580}, {300, 0, 4000, 0, 300}, {3900, 1, 0, 3900, 4380},
                                                 {100, 0, 0, -380, 100}, {150, 1, 320, 150, 320}, {200, 1, 320, 0, 200}, {-30, 1, 4000, -30, 450}, {4100, 0, 4000, 3620, 4100}}) {
      w = AreaOf("medusa", x, 5, static_cast<uint8_t>(facing), width);
      CHECK(at(w.then, 62504) == f(static_cast<float>(l)) && at(w.then, 62508) == f(static_cast<float>(r)), "near the stage's edge");
      CHECK(l == x || r == x, "she always starts where she was made");
    }
  }
  // ---- what a record was made from: its name's, or the module its runs line names (enemyruns.h)
  {
    sp::Record z, m;
    z.name = "DLL_FCzombi", m.name = "DLL_FCmedusa";
    z.official = m.official = true;
    sp::SetRecords({z, m});
    CHECK(sp::BaseOf("DLL_fCzombi") == "DLL_FCzombi" && sp::BaseOf("zombi.1912") == "zombi" &&
              sp::BaseOf("DLL_ABCDEFGHJKM") == "DLL_ABCDEFGHJKM" && !sp::IsBossName("DLL_ABCDEFGHJKM"),
          "by the name alone");
    sp::SetModuleOf([](const std::string& n) -> std::string {
      return n == "DLL_ABCDEFGHJKM" ? "DLL_FCzombi" : n == "DLL_NPQRSTUVWXY" ? "DLL_FCmedusa" : n == "DLL_ZZZZZZZZZZZ" ? "DLL_AAAAB" : n;
    });
    CHECK(sp::BaseOf("DLL_ABCDEFGHJKM") == "DLL_FCzombi" && sp::BaseOf("DLL_fCzombi") == "DLL_FCzombi" &&
              sp::BaseOf("zombi.1912") == "zombi",
          "a record with a runs line: its module's enemy");
    CHECK(sp::BaseOf("DLL_ZZZZZZZZZZZ") == "DLL_ZZZZZZZZZZZ", "a module of its own: the record's name");
    CHECK(sp::IsBossName("DLL_NPQRSTUVWXY") && !sp::IsBossName("DLL_ABCDEFGHJKM") && sp::IsBossName("DLL_fCmedusa"),
          "a copy of Medusa whatever its record is called");
    sp::SetModuleOf(nullptr);
  }
  if (g_fail) {
    std::printf("test_spawn: %d failed\n", g_fail);
    return 1;
  }
  std::printf("test_spawn: ok\n");
  return 0;
}
