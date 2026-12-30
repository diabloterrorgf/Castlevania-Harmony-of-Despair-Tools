// openhod: any number of mod characters, from the roster to the save to a lobby (OPENHOD_UUID_CONTENT.md §4c; row
// T-recomp-fork-chars-unlimited-table). The fork's own files together, on a fake guest memory; no logic of theirs is
// repeated here except where the game calls them from (chars_game.cpp, idsync_game.cpp, 8247CB18: named below).
//
// Two sessions of the game, the second a process of its own (a run id lives for one session):
//   1. 400 mod characters installed. Each is selected (select.cpp's list, pick and position; the game's 822244B0 port
//      for the current character), plays (rows of its own, an item in a slot), and the save is written (savefile.cpp's write,
//      OHCR and OHMT), character 300 selected.
//   2. The same mods in the other order, 37 new ones before them, number 5 not installed. The save is read before the
//      table is built, as the game does. Every character has its rows, under another run id; 300 is selected; 5's rows are
//      still in the file after a write.
//      Then a lobby: another PC has session 1's mods in session 1's order. It sends each of its 400 characters in turn
//      (chapter_unlocks.cpp's send port) into one receive buffer; idsync maps it, the member's store port (82401F10) keeps
//      it. Every one is the same character here, by UUID, at the right table position, also those whose run ids' low
//      bytes wrap past 255 (equal low bytes: 0x120, 0x220); number 5 is missing and never stored as another. Six members
//      at once, two of them leaving. A message with a made-up number, one with no table behind it, one while ids are not
//      synced: no character at all.
#include "gen_harness.h"

#include <algorithm>
#include <cstring>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "../../online/game/idsync.h"
#include "../../online/game/idsync_chars.h"
#include "../chars/chars.h"
#include "../chars/looks_net.h"
#include "../chars/notinstalled.h"
#include "../chars/rowblocks.h"
#include "../chars/rows.h"
#include "../chars/rows_save.h"
#include "../chars/select.h"
#include "../chars/table_build.h"
#include "../ids/registry.h"
#include "../net/char_tail.h"
#include "../ports/chapter_unlocks.h"
#include "../ports/save_meta.h"
#include "../ports/savefile.h"

using namespace hod;
namespace ch = hod::chars;
namespace cs = hod::chars::select;
namespace rw = hod::chars::rows;
namespace idn = online::game::idsync;
using gen_harness::GuestMem;
using gen_harness::NewContext;
using ids::Uuid;

#define CHECK(c) EXPECT(c, "%s", #c)

namespace {

constexpr u32 kModel = ch::kGameData + 4120;
constexpr u32 kTable = 0x70000000, kRecs = 0x70010000, kCapRecords = 600;
constexpr u32 kBlocks = 0x70200000, kStride = 320, kView = 0x70300000;
constexpr u32 kObj = 0x71000000, kLobby = 0x71010000, kMembers = 0x71011000, kPacket = 0x71020000, kRecv = 0x71030000;
constexpr u32 kStack = 0x7F000000, kStackSize = 0x100000;
constexpr u32 kHandle = 0x1234, kCount = kObj + 0x8000;
constexpr u32 kMembersBegin = 284, kMembersEnd = 288, kMembersCap = 292, kMemberBytes = 40, kLobbyOff = 19228;
constexpr u32 kMods = 400, kNew = 37, kGone = 5, kPicked = 300;

u8* g_base = nullptr;  // this PC's memory
void Put32(u8* b, u32 a, u32 v) {
  v = __builtin_bswap32(v);
  std::memcpy(b + a, &v, 4);
}
u32 Get32(u8* b, u32 a) {
  u32 v;
  std::memcpy(&v, b + a, 4);
  return __builtin_bswap32(v);
}
PPCContext Ctx() { return NewContext(kStack + kStackSize - 0x1000); }

Uuid U(u32 n, u8 kind = 0xC4) {
  Uuid u;
  u.b[0] = kind;
  u.b[2] = u8(n >> 8);  // (the first 4 bytes are a character's name tag: one each)
  u.b[3] = u8(n);
  u.b[6] = 0x50;
  u.b[14] = u8(n >> 8);
  u.b[15] = u8(n);
  return u;
}
Uuid Item(u32 n) { return U(n, 0x17); }

// The save file and what the peer sent last.
std::vector<u8> g_file;
size_t g_pos = 0;
std::vector<u8> g_sent;

void MapMemory(GuestMem& m) {
  m.Map(0, 0x100000);  // (code reads through null pointers the fakes answer)
  m.Map(0x82800000, 0x200000);
  m.Map(kTable, 0x10000);
  m.Map(kRecs, kCapRecords * ch::kRecBytes);
  m.Map(kBlocks, kCapRecords * kStride);
  m.Map(kView, 0x1000 + kCapRecords * ch::kRecBytes);
  m.Map(kObj, 0x40000);
  m.Map(kStack, kStackSize);
}

// The game's build of the table for these mods (numbers; U(n)). Returns the records made.
std::vector<ch::build::Record> StockBuild(u8* base, const std::vector<u32>& mods) {
  std::vector<ch::build::Record> made;
  for (u32 i = 0; i < mods.size(); ++i) made.push_back({ch::kBuildIdFirst + i, 32, U(mods[i])});
  Put32(base, ch::kTableGlobal, kTable);
  Put32(base, kTable + ch::kBegin, kRecs);
  Put32(base, kTable + ch::kCapEnd, kRecs + kCapRecords * ch::kRecBytes);
  std::vector<u32> ids = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16};
  for (u32 i = 0; i < mods.size(); ++i) ids.push_back(ch::kBuildIdFirst + i);
  std::memset(base + kRecs, 0, kCapRecords * ch::kRecBytes);
  for (u32 i = 0; i < ids.size(); ++i) {
    Put32(base, kRecs + i * ch::kRecBytes, ids[i]);
    if (ids[i] >= ch::kBuildIdFirst) Put32(base, kRecs + i * ch::kRecBytes + 668, mods[ids[i] - ch::kBuildIdFirst]);
  }
  Put32(base, kTable + ch::kEnd, kRecs + u32(ids.size()) * ch::kRecBytes);
  return made;
}
// The game's hook of the build (chars_game.cpp).
u32 g_next_chunk = kBlocks;
void Build(const std::vector<u32>& mods) {
  if (Get32(g_base, ch::kTableGlobal)) ch::build::Before(g_base);
  const auto made = StockBuild(g_base, mods);
  const auto res = ch::build::After(g_base, made, [](u32 bytes) -> u32 {
    if (g_next_chunk + bytes > kBlocks + kCapRecords * kStride) return 0;
    const u32 at = g_next_chunk;
    g_next_chunk += bytes;
    return at;
  });
  CHECK(res.tag_clash.empty() && res.no_block == 0 && ch::Global().All().size() == mods.size());
}
// B-fork-char-undeclared-id32: a character no package declares, and one that is in two packages. Neither is in the table
// as a record without rows: a write to every row of every character there leaves the save model past the 16 stock rows as
// it was (id 32's rows would be there: the inventory, a high score, other characters' values).
void TestRefused() {
  namespace b = ch::build;
  for (u32 id : {1u, 11u, 16u}) CHECK(!b::GetsBuildId(id, true) && !b::GetsBuildId(id, false));
  for (u32 id : {12u, 15u}) CHECK(b::GetsBuildId(id, true) && !b::GetsBuildId(id, false));
  for (u32 id : {0u, 17u, 32u, 33u, 0x120u, 0xFFFFFFFFu}) CHECK(b::GetsBuildId(id, true) && b::GetsBuildId(id, false));

  if (Get32(g_base, ch::kTableGlobal)) b::Before(g_base);
  auto made = StockBuild(g_base, {0, 1, 1, 2, 3});
  made[0].uuid = Uuid{};
  const u32 packages[] = {60, 61, 62, 62, 60};
  for (u32 i = 0; i < 5; ++i) made[i].package = packages[i], made[i].path = "DLC01:data/player/player_c" + std::to_string(i) + ".def";
  const auto res = b::After(g_base, made, [](u32 bytes) -> u32 {
    if (g_next_chunk + bytes > kBlocks + kCapRecords * kStride) return 0;
    return std::exchange(g_next_chunk, g_next_chunk + bytes);
  });
  CHECK(res.undeclared.size() == 1 && res.undeclared[0].package == 60);
  CHECK(res.twice.size() == 1 && res.twice[0].used.package == 61 && res.twice[0].left_out.package == 62);
  CHECK(ch::Global().All().size() == 3 && ch::RecordCount(g_base) == 15 && ch::PositionOf(g_base, 32) < 0);

  std::vector<u8> model(0x3B00);
  for (u32 i = 0; i < model.size(); ++i) model[i] = u8(i * 31 + 7);
  std::memcpy(g_base + ch::kSaveModel, model.data(), model.size());
  for (u32 p = 0; p < ch::RecordCount(g_base); ++p) {
    const u32 id = ch::RecordId(g_base, p);
    if (id <= 16) continue;  // (a stock character: its stock rows)
    for (u32 f = 0; f < 9; ++f) {
      const auto& at = ch::kRowFieldAt[f];
      for (u32 k = 0; k < at.bytes; ++k)
        g_base[ch::RowEA(g_base, ch::kSaveModel + at.model_off + (id - 1) * at.bytes + k, ch::RowField(f))] = 0xEE;
    }
  }
  CHECK(std::memcmp(g_base + ch::kSaveModel, model.data(), model.size()) == 0);
  std::memset(g_base + ch::kSaveModel, 0, model.size());

  // what the player reads: the mod, the file, both packages
  const auto t = b::RefusedTexts(res, 0, true, [](u32 p) { return "Mod " + std::to_string(p); }, [](const Uuid& u) { return u == U(1) ? "Nathan" : "?"; });
  CHECK(t.size() == 2 && t[0].find("Can't be played: Mod 60 (player_c0.def).") == 0 && t[0].find("HoD Tools") != std::string::npos);
  CHECK(t[1].find("Installed twice: Nathan. The game uses the one from Mod 61 and leaves out the one from Mod 62.") == 0);
  CHECK(b::RefusedTexts(b::Result{}, 0, true, nullptr, nullptr).empty());
  // many in one mod: the mod once
  b::Result many;
  for (u32 i = 0; i < 100; ++i) many.undeclared.push_back({ch::kBuildIdFirst + i, 32, Uuid{}, 60, "data/player/c" + std::to_string(i) + ".def"});
  const auto title = [](u32) { return std::string("Mods"); };
  CHECK(b::RefusedTexts(many, 0, true, title, nullptr).at(0).find("played: Mods (c0.def, c1.def, c2.def +97).") != std::string::npos);
  CHECK(b::RefusedTexts(many, 0, false, title, nullptr).at(0).find("c99.def") != std::string::npos);
  // the next build with the mods put right takes both
  Build({0, 1, 2, 3});
  CHECK(ch::RecordCount(g_base) == 16);
}
u32 RunOf(const ch::Roster& r, u32 n) {
  u32 run = 0;
  return r.Lookup(U(n), &run) ? run : 0;
}
// The character (its number) whose record is at a table position.
u32 AtPosition(u32 pos) { return Get32(g_base, kRecs + pos * ch::kRecBytes + 668); }

// What character n's play leaves in its rows: 290 bytes of its own, slot 3 an item of a mod.
std::vector<u8> Pattern(u32 n) {
  std::vector<u8> r(rw::kRowBytes);
  for (u32 k = 0; k < rw::kRowBytes; ++k) r[k] = u8(n * 13 + (n >> 8) * 5 + k * 3 + 1);
  std::memset(r.data(), 0, 60);
  return r;
}
u32 SlotAt(u32 run) { return ch::RowEA(g_base, kModel + 0x28 + (run - 1) * 60 + 3 * 4, ch::kRowEquip); }
bool RowsAre(u32 run, u32 n, u32 item) {
  std::vector<u8> r(rw::kRowBytes), want = Pattern(n);
  if (!rw::Read(g_base, kModel, run, r.data())) return false;
  const bool slot = Get32(g_base, SlotAt(run)) == item;
  std::memset(r.data() + 12, 0, 4);
  return slot && r == want;
}

u32 g_item_base = 0;  // mod item n is g_item_base + n this session
void Hooks() {
  rw::Hooks h;
  h.item_uuid = [](u32 id, Uuid* out) {
    if (id < g_item_base || id >= g_item_base + 1000) return false;
    *out = Item(id - g_item_base);
    return true;
  };
  h.item_id = [](const Uuid& u, u32* id) {
    if (u.b[0] != 0x17) return false;
    *id = g_item_base + ((u32(u.b[14]) << 8) | u.b[15]);
    return true;
  };
  rw::Global().SetHooks(std::move(h));
  rw::ArmSave();
  cs::Sources s;
  s.uuid_of_run = [](u32 run, Uuid* out) { return ch::Global().UuidOfRun(run, out); };
  s.hidden = [](const Uuid& u) { return ch::Global().Hidden(u); };
  s.lookup = [](const Uuid& u, u32* run) { return ch::Global().Lookup(u, run); };
  s.notice = [](const std::string& t) { EXPECT(false, "a pick was refused: %s", t.c_str()); };
  cs::SetSources(std::move(s));
}

}  // namespace

// ---- the game's functions the ports call: fakes that do nothing, but for these ----
#define FAKE(n) extern "C" REX_FUNC(n)
static void Fake(const char* name, PPCContext& ctx, u8* base) {
  if (!std::strncmp(name, "__save", 6) || !std::strncmp(name, "__rest", 6)) return;
  if (!std::strcmp(name, "sub_82223348")) ctx.r3.u64 = ch::kGameData;
  else if (!std::strcmp(name, "sub_8245C6E8")) ctx.r3.u64 = uint64_t(int64_t(ch::PositionOf(base, ctx.r3.u32)));  // the table lookup
  else if (!std::strcmp(name, "sub_825FC4B0")) EXPECT(false, "the member vector should have had room");
  else ctx.r3.u64 = 0;
}
#define CALLEE(n) \
  FAKE(n) { Fake(#n, ctx, base); }
#define PORTED(n) extern "C" REX_FUNC(n);
#define sub_82441518 openhod_unused_82441518  // (this file's own fake, below, answers it)
#include "gen/chars_wide_callees.h"
#undef sub_82441518
#undef CALLEE
#undef PORTED
FAKE(sub_82657128) {  // ReadFile(handle, buffer, bytes, &read, 0)
  const size_t n = std::min<size_t>(ctx.r5.u32, g_file.size() - g_pos);
  std::memcpy(base + ctx.r4.u32, g_file.data() + g_pos, n);
  g_pos += n;
  Put32(base, ctx.r6.u32, u32(n));
  ctx.r3.u64 = ctx.r3.u32 == kHandle;
}
FAKE(sub_826573F0) {  // WriteFile(handle, buffer, bytes, &written, 0)
  g_file.insert(g_file.end(), base + ctx.r4.u32, base + ctx.r4.u32 + ctx.r5.u32);
  Put32(base, ctx.r6.u32, ctx.r5.u32);
  ctx.r3.u64 = 1;
}
FAKE(sub_82441518) { g_sent.assign(base + ctx.r4.u32, base + ctx.r4.u32 + ctx.r5.u32); }  // the message send

namespace {

void WriteFileNow() {
  PPCContext ctx = Ctx();
  g_file.clear();
  const u32 area = savefile::PrepareWrite(g_base, kModel);
  ctx.r3.u64 = kHandle;
  ctx.r4.u64 = kModel;
  ctx.r5.u64 = savefile::kStockSize;
  ctx.r6.u64 = kCount;
  ctx.r7.u64 = 0;
  savefile::WriteStock(ctx, g_base);
  CHECK(ctx.r3.u32 != 0 && g_file.size() == savefile::kStockSize);
  CHECK(savefile::WriteArea(ctx, g_base, kHandle) && g_file.size() == savefile::kStockSize + area);
}
void LoadFile() {
  PPCContext ctx = Ctx();
  std::memcpy(g_base + kModel, g_file.data(), savefile::kStockSize);
  g_pos = savefile::kStockSize;
  savefile::AfterStockRead(ctx, g_base, kHandle, kModel, true);
  CHECK(!savefile::Refused());
  ctx = Ctx();
  sub_822244B0(ctx, g_base);  // (the game copies the selection into the current character)
}

// Character Select: the list, the cursor on this character's row, A, the commit (its port writes these two values).
bool SelectCharacter(u32 run) {
  cs::Session& s = cs::Make(kObj);
  cs::BuildList(g_base, Get32(g_base, ch::kGameData + ch::kListedCount), &s);
  u32 row = 0;
  while (row < s.rows.size() && s.rows[row].table_id != run) ++row;
  if (row == s.rows.size()) return false;
  // (the view: the rows' records in the list's order, as ports/char_select.cpp's init lays them out)
  s.view = kView;
  const u32 b = kView + cs::kViewHeader;
  Put32(g_base, kView + ch::kBegin, b);
  Put32(g_base, kView + ch::kEnd, b + u32(s.rows.size()) * ch::kRecBytes);
  for (u32 i = 0; i < s.rows.size(); ++i)
    std::memcpy(g_base + b + i * ch::kRecBytes,
                g_base + kRecs + u32(ch::PositionOf(g_base, s.rows[i].table_id)) * ch::kRecBytes, ch::kRecBytes);
  Put32(g_base, kObj + cs::kObjCursor, row);
  if (!cs::Pick(g_base, kObj)) return false;
  const u32 pos = cs::PositionOfRow(g_base, kObj, row);
  ch::PutWideByte(g_base, kModel + rw::kSelected, run, ch::Narrow::kId);
  ch::SetCurrent(g_base, 0, 0);
  PPCContext ctx = Ctx();
  sub_822244B0(ctx, g_base);
  cs::Drop(kObj);
  return ch::CurrentId(g_base) == run && ch::CurrentPosition(g_base) == pos;
}

std::vector<u32> FirstMods() {
  std::vector<u32> v;
  for (u32 n = 0; n < kMods; ++n) v.push_back(n);
  return v;
}

int SessionOne(const char* path) {
  g_item_base = 5000;
  Hooks();
  savefile::AfterReset(g_base, kModel);  // (a new save)
  Build(FirstMods());
  const auto& r = ch::Global();
  u32 bad = 0;
  for (u32 n = 0; n < kMods; ++n) {
    const u32 run = RunOf(r, n);
    bool ok = run && SelectCharacter(run) && AtPosition(ch::CurrentPosition(g_base)) == n;
    ok = ok && rw::Write(g_base, kModel, ch::CurrentId(g_base), Pattern(n).data());
    if (ok) Put32(g_base, SlotAt(ch::CurrentId(g_base)), g_item_base + n);
    bad += !ok;
  }
  EXPECT(bad == 0, "%u of %u characters could not be selected and played", bad, kMods);
  for (u32 id = 12; id <= 16; ++id) {  // (none of it in the stock rows)
    std::vector<u8> z(rw::kRowBytes);
    CHECK(rw::Read(g_base, kModel, id, z.data()) && std::all_of(z.begin(), z.end(), [](u8 b) { return !b; }));
  }
  CHECK(SelectCharacter(RunOf(r, kPicked)));
  WriteFileNow();
  CHECK(g_file[rw::kSelected] == 1);  // (a stock game finds an official character)
  std::ofstream(path, std::ios::binary).write(reinterpret_cast<const char*>(g_file.data()), std::streamsize(g_file.size()));
  std::printf("session 1: %u characters selected and played, %zu bytes saved\n", kMods, g_file.size());
  return g_fail ? 1 : 0;
}

// ---- the lobby ----

// A type 5 member record (sub-op 0) from the PC `mem` for character id `id`, as its sender builds and sends it.
std::vector<u8> PeerSends(u8* peer, u32 id) {
  std::memset(peer + kPacket, 0, 14);
  ch::PutWideByte(peer, kPacket + 2, id, ch::Narrow::kId);
  PPCContext ctx = Ctx();
  ctx.r3.u64 = 5;
  ctx.r4.u64 = kPacket;
  ctx.r5.u64 = 14;
  g_sent.clear();
  chapters::online::Send(ctx, peer);
  return g_sent;
}

constexpr u32 kPeer = 0x0A000002;  // its address
enum class Got { kStored, kDropped };
bool g_stand_ins = false;  // a missing character gets a number of its own (idsync_game.cpp; false: the message is dropped)
// The message comes in for lobby member `member`: idsync_game.cpp's OnArrive and OnDispatch, then 8247CB18's store. The
// receive buffer is always the same one.
Got Receive(const idn::Tables& tables, const std::vector<u8>& msg, u32 member, idn::How* how = nullptr) {
  std::memcpy(g_base + kRecv, msg.data(), msg.size());
  u8* data = g_base + kRecv;
  const u32 len = u32(msg.size());
  idn::ForgetReceived(5, len, kRecv);
  const idn::Local local = idn::CharacterLocal(ch::Global(), g_base);
  for (const idn::Field& f : idn::Fields(5, data, len)) {
    const idn::Mapped m = tables.MapField(kPeer, f, data, local);
    if (how) *how = m.how;
    if (m.how != idn::How::kMissing) continue;
    if (!g_stand_ins || m.uuid == idn::Uuid{}) return Got::kDropped;
    idn::WriteField(data, f, ch::notinstalled::NumberFor(idn::FromUuid(m.uuid)));
  }
  idn::KeepReceived(g_base, 5, data, len, kRecv);
  PPCContext ctx = Ctx();
  ctx.r3.u64 = kLobby;
  ctx.r4.u64 = member;
  ctx.r5.u64 = ch::GetWideByte(g_base, kRecv + 2);
  sub_82401F10(ctx, g_base);
  return Got::kStored;
}
// The character the lobby has for a member (0: no such member).
u32 MemberCharacter(u32 member) {
  for (u32 a = Get32(g_base, kLobby + kMembersBegin); a < Get32(g_base, kLobby + kMembersEnd); a += kMemberBytes)
    if (g_base[a] == member) return ch::GetWideByte(g_base, a + 1);
  return 0;
}

void Lobby() {
  // the other PC: session 1's mods and order, its own table and roster
  GuestMem peer_mem;
  MapMemory(peer_mem);
  u8* peer = peer_mem.base();
  ch::Roster theirs;
  const auto their_made = StockBuild(peer, FirstMods());
  CHECK(theirs.AfterBuild(peer, [&](u32 id, Uuid* out) {
          *out = their_made.at(id - ch::kBuildIdFirst).uuid;
          return true;
        }) == kMods);
  const ch::Roster& ours = ch::Global();
  idn::Tables tables;
  for (const auto& w : idn::EncodeTable(idn::Content::kCharacter, idn::CharacterTable(theirs, peer))) {
    idn::Part p;
    CHECK(idn::DecodePart(w.data(), w.size(), &p));
    tables.Apply(kPeer, p);
  }
  CHECK(tables.Complete(kPeer, idn::Content::kCharacter));

  Put32(g_base, ch::kGameData + kLobbyOff, kLobby);
  Put32(g_base, kLobby + 296, kLobby + 0x900);  // (its lock object: no lock)
  Put32(g_base, kLobby + kMembersBegin, kMembers);
  Put32(g_base, kLobby + kMembersEnd, kMembers);
  Put32(g_base, kLobby + kMembersCap, kMembers + 16 * kMemberBytes);

  // every character of theirs, one after the other, as member 9
  CHECK((RunOf(theirs, 0) & 0xFF) == (RunOf(theirs, 224) & 0xFF) && RunOf(theirs, 224) == 0x220);
  u32 bad = 0, wrapped = 0, renumbered = 0;
  for (u32 n = 0; n < kMods; ++n) {
    const u32 there = RunOf(theirs, n), here = RunOf(ours, n), before = MemberCharacter(9);
    const auto msg = PeerSends(peer, there);
    CHECK(msg.size() == 14 + hod::net::chartail::kTailBytes);
    idn::How how{};
    const Got got = Receive(tables, msg, 9, &how);
    bool ok;
    if (n == kGone) {
      ok = !here && got == Got::kDropped && how == idn::How::kMissing && MemberCharacter(9) == before;
    } else {
      const u32 c = MemberCharacter(9);
      Uuid u;
      ok = got == Got::kStored && c == here && ours.UuidOfRun(c, &u) && u == U(n) &&
           AtPosition(u32(ch::PositionOf(g_base, c))) == n;
      wrapped += there > 0x1FF;
      renumbered += there != here;
    }
    bad += !ok;
  }
  EXPECT(bad == 0, "%u of their %u characters are not the same character here", bad, kMods);
  CHECK(wrapped == kMods - 0xE0 && renumbered > kMods / 2);
  for (u32 id : {1u, 11u, 16u}) CHECK(Receive(tables, PeerSends(peer, id), 9) == Got::kStored && MemberCharacter(9) == id);

  // their look travels with the character and stays as it was sent, whatever number the character gets here
  {
    namespace lk = ch::looks;
    static Uuid worn;
    worn = U(0xABC);
    lk::SetOwnLook([](u8*) { return worn; });
    const auto msg = PeerSends(peer, RunOf(theirs, 2));
    lk::SetOwnLook(nullptr);
    CHECK(Receive(tables, msg, 9) == Got::kStored && MemberCharacter(9) == RunOf(ours, 2));
    Uuid look;
    CHECK(lk::Receive(9, 5, g_base + kRecv, u32(msg.size()), -1, &look) == lk::Heard::kMember && look == worn);
    CHECK(lk::MemberLook(9) == worn);
    const auto plain = PeerSends(peer, RunOf(theirs, 2));
    CHECK(lk::Receive(9, 5, plain.data(), u32(plain.size()), -1, &look) == lk::Heard::kMember && lk::MemberLook(9).IsNil());
  }

  // six at once, all narrowed to the same byte; two leave
  const u32 who[] = {224, 0, 399, 225, 1, 300};
  for (u32 i = 0; i < 6; ++i) CHECK(Receive(tables, PeerSends(peer, RunOf(theirs, who[i])), 20 + i) == Got::kStored);
  auto all = [&](std::vector<u32> left) {
    for (u32 i : left) CHECK(MemberCharacter(20 + i) == RunOf(ours, who[i]));
  };
  all({0, 1, 2, 3, 4, 5});
  for (u32 gone : {20u, 23u}) {
    PPCContext ctx = Ctx();
    ctx.r3.u64 = gone;
    sub_8247D450(ctx, g_base);
    CHECK(MemberCharacter(gone) == 0);
  }
  all({1, 2, 4, 5});
  // a seventh where one was
  CHECK(Receive(tables, PeerSends(peer, RunOf(theirs, 226)), 30) == Got::kStored && MemberCharacter(30) == RunOf(ours, 226));
  all({1, 2, 4, 5});

  // the one this PC hasn't got, with a stand-in: the lobby has his number whole, and every lookup finds Axe Armor.
  // Installed ones beside him, his move in the list after another left, and his own pick keep it
  {
    namespace ni = ch::notinstalled;
    g_stand_ins = true;
    CHECK(Receive(tables, PeerSends(peer, RunOf(theirs, kGone)), 31) == Got::kStored);
    const u32 number = MemberCharacter(31);
    Uuid u;
    CHECK(ch::IsStandInId(number) && ni::UuidOf(number, &u) && u == U(kGone) && !ours.UuidOfRun(number, &u));
    CHECK(ch::PositionOf(g_base, number) == ch::PositionOf(g_base, 16) && ch::PositionOf(g_base, 16) >= 0);
    all({1, 2, 4, 5});
    PPCContext ctx = Ctx();
    ctx.r3.u64 = 21;
    sub_8247D450(ctx, g_base);
    CHECK(MemberCharacter(21) == 0 && MemberCharacter(31) == number);
    CHECK(Receive(tables, PeerSends(peer, RunOf(theirs, who[1])), 21) == Got::kStored);
    // (the host's check of a pick: the member record keeps the number the pick carries)
    ctx = Ctx();
    ctx.r3.u64 = kLobby;
    ctx.r4.u64 = 31;
    ctx.r5.u64 = number;
    ctx.r6.u64 = 3;
    sub_824022D0(ctx, g_base);
    CHECK(MemberCharacter(31) == number);
    CHECK(Receive(tables, PeerSends(peer, RunOf(theirs, 2)), 31) == Got::kStored && MemberCharacter(31) == RunOf(ours, 2));
    all({1, 2, 4, 5});
    g_stand_ins = false;
  }

  // a DLC character: theirs, not ours. The game's table here has no record of him; he is missing like a mod's, gets a number of
  // his own, shown as Axe Armor; back with his record he is himself. Who has him, only a table says; a base-game one everybody has
  {
    const int at = ch::PositionOf(g_base, 10);
    CHECK(at >= 0 && Receive(tables, PeerSends(peer, 10), 31) == Got::kStored && MemberCharacter(31) == 10);
    const idn::Local full = idn::CharacterLocal(ours, g_base);
    const auto simon = idn::ToUuid(ids::OfficialUuid(ids::Kind::Character, 10)), soma = idn::ToUuid(ids::OfficialUuid(ids::Kind::Character, 1));
    CHECK(tables.Contains(kPeer, idn::Content::kCharacter, simon, full) && idn::CharacterTable(ours, g_base).size() == ours.All().size() + 7);
    Put32(g_base, kRecs + u32(at) * ch::kRecBytes, 13);  // (his place is somebody else's)
    CHECK(ch::PositionOf(g_base, 10) == -1 && idn::LacksCharacter(g_base, 10) && !idn::LacksCharacter(g_base, 4) && !idn::LacksCharacter(nullptr, 10));
    const auto mine = idn::CharacterTable(ours, g_base);
    CHECK(mine.size() == ours.All().size() + 6);
    idn::How how{};
    CHECK(Receive(tables, PeerSends(peer, 10), 32, &how) == Got::kDropped && how == idn::How::kMissing);
    g_stand_ins = true;
    CHECK(Receive(tables, PeerSends(peer, 10), 32) == Got::kStored && ch::IsStandInId(MemberCharacter(32)));
    CHECK(ch::PositionOf(g_base, MemberCharacter(32)) == ch::PositionOf(g_base, 16));
    CHECK(Receive(tables, PeerSends(peer, 1), 32) == Got::kStored && MemberCharacter(32) == 1);
    g_stand_ins = false;
    // what we tell the others: they know that we lack him, and have Soma
    idn::Tables of_us;
    for (const auto& w : idn::EncodeTable(idn::Content::kCharacter, mine)) {
      idn::Part p;
      CHECK(idn::DecodePart(w.data(), w.size(), &p));
      of_us.Apply(7, p);
    }
    const idn::Local peers = idn::CharacterLocal(theirs, peer);
    CHECK(idn::SaysWhatIsThere(of_us, 7) && !idn::SaysWhatIsThere(of_us, 8));
    idn::Tables starting;  // (sent before its game built the table: nothing is known from it)
    for (const auto& w : idn::EncodeTable(idn::Content::kCharacter, idn::CharacterTable(ours, nullptr))) {
      idn::Part p;
      CHECK(idn::DecodePart(w.data(), w.size(), &p));
      starting.Apply(7, p);
    }
    CHECK(starting.Complete(7, idn::Content::kCharacter) && !idn::SaysWhatIsThere(starting, 7));
    CHECK(!of_us.Contains(7, idn::Content::kCharacter, simon, peers) && of_us.Contains(7, idn::Content::kCharacter, soma, peers));
    Put32(g_base, kRecs + u32(at) * ch::kRecBytes, 10);
    CHECK(Receive(tables, PeerSends(peer, 10), 32) == Got::kStored && MemberCharacter(32) == 10);
  }

  // numbers that are nobody's: the message never reaches the game, the member keeps what it had
  auto msg = PeerSends(peer, RunOf(theirs, 2));
  const int tail = idn::Fields(5, msg.data(), u32(msg.size()))[0].offset;
  for (u32 n : {0x103u, 12u, 17u, 0x20u, 0xFFu, 0x100u, 0x2FFu, 0x10000003u, 0xFFFFFFFFu}) {
    hod::net::chartail::Write(msg.data() + tail, n);
    CHECK(Receive(tables, msg, 30) == Got::kDropped && MemberCharacter(30) == RunOf(ours, 226));
  }
  // their table not here: only an official number is known
  const idn::Tables none;
  CHECK(Receive(none, PeerSends(peer, RunOf(theirs, 2)), 30) == Got::kDropped);
  CHECK(Receive(none, PeerSends(peer, 4), 30) == Got::kStored && MemberCharacter(30) == 4);
  // without id sync at all: an official one passes, a mod character's number (ours too, by chance) does not
  const idn::Local local = idn::CharacterLocal(ours, g_base);
  for (u32 id : {4u, RunOf(theirs, 2)}) {
    const auto m = PeerSends(peer, id);
    CHECK(idn::Unmappable(5, m.data(), u32(m.size()), local) == (id != 4));
  }
  // (the game reads the byte at +2: one that is not the tail's number is refused, whatever the tail says)
  for (u8 byte : {u8(0), u8(5), u8(0x20), u8(0xFF)}) {
    auto m = PeerSends(peer, 4);
    m[hod::net::chartail::kIdOffset] = byte;
    CHECK(idn::Unmappable(5, m.data(), u32(m.size()), local));
  }
  std::printf("the lobby: %u characters of another PC resolved by UUID (%u with a run id past 0x1FF, %u with another number)\n",
              kMods - 1, wrapped, renumbered);
}

int SessionTwo(const char* path) {
  g_item_base = 7000;  // (the items' numbers moved too)
  Hooks();
  {
    std::ifstream f(path, std::ios::binary);
    g_file.assign(std::istreambuf_iterator<char>(f), {});
  }
  CHECK(g_file.size() > savefile::kStockSize);
  if (g_fail) return 1;
  LoadFile();
  std::vector<u32> mods;
  for (u32 n = 0; n < kNew; ++n) mods.push_back(1000 + n);
  for (u32 n = kMods; n-- > 0;)
    if (n != kGone) mods.push_back(n);
  Build(mods);
  const auto& r = ch::Global();
  CHECK(r.All().size() == kMods - 1 + kNew);
  auto all_rows = [&](const char* when) {
    u32 bad = 0;
    for (u32 n = 0; n < kMods; ++n)
      if (n != kGone) bad += !RowsAre(RunOf(r, n), n, g_item_base + n);
    EXPECT(bad == 0, "%s: %u of %u characters have not their own rows", when, bad, kMods - 1);
  };
  all_rows("read back");
  const u32 picked = RunOf(r, kPicked);
  CHECK(picked != ch::RunIdAt(kPicked));  // (another number than in session 1)
  CHECK(ch::GetWideByte(g_base, kModel + rw::kSelected) == picked && ch::CurrentId(g_base) == picked &&
        AtPosition(ch::CurrentPosition(g_base)) == kPicked);
  // each can be selected here too; the new ones have never played
  u32 bad = 0;
  for (u32 n : mods) bad += !(SelectCharacter(RunOf(r, n)) && AtPosition(ch::CurrentPosition(g_base)) == n);
  EXPECT(bad == 0, "%u of %zu characters could not be selected", bad, mods.size());
  // written and read again with the table standing; then rebuilt (the next title visit) in the first order
  WriteFileNow();
  LoadFile();
  all_rows("written and read again");
  {
    std::vector<u32> sorted = mods;
    std::sort(sorted.begin(), sorted.end());
    const u32 run = RunOf(r, 399);
    Build(sorted);
    CHECK(RunOf(r, 399) == run);
    all_rows("after a rebuild in another order");
  }
  // the one not installed: its rows still in the file, and its own again once it is
  {
    rw::Entry e;
    CHECK(rw::Global().Get(U(kGone), &e) && e.rows == Pattern(kGone) && e.equips.size() == 1 && e.equips[0].second == Item(kGone));
    auto with = mods;
    with.push_back(kGone);
    Build(with);
    CHECK(RowsAre(RunOf(r, kGone), kGone, g_item_base + kGone));
    Build(mods);
  }
  std::printf("session 2: %zu characters, every save row with its own\n", mods.size());
  Lobby();
  return g_fail ? 1 : 0;
}

// A fault (a guest address outside the fake memory): say where, then stop.
LONG CALLBACK OnFault(EXCEPTION_POINTERS* e) {
  if (e->ExceptionRecord->ExceptionCode != EXCEPTION_ACCESS_VIOLATION) return EXCEPTION_CONTINUE_SEARCH;
  const auto at = static_cast<uintptr_t>(e->ExceptionRecord->ExceptionInformation[1]);
  std::printf("FAIL: access at %016llX (guest memory is at %p)\n", static_cast<unsigned long long>(at), static_cast<void*>(g_base));
  std::exit(1);
}

}  // namespace

int main(int argc, char** argv) {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc != 3 || (std::string(argv[1]) != "1" && std::string(argv[1]) != "2")) {
    std::printf("usage: test_chars_unlimited 1|2 SAVE_FILE (session 1 writes it, session 2 reads it)\n");
    return 2;
  }
  AddVectoredExceptionHandler(1, &OnFault);
  GuestMem mem;
  MapMemory(mem);
  g_base = mem.base();
  const int rc = argv[1][0] == '1' ? SessionOne(argv[2]) : SessionTwo(argv[2]);
  if (argv[1][0] == '1') TestRefused();
  const int bad = rc || g_fail;
  std::printf("test_chars_unlimited, session %s: %s\n", argv[1], bad ? "FAILED" : "PASS");
  return bad;
}
