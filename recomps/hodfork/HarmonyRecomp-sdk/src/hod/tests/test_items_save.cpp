// openhod: non-official items in the save by UUID, offline (OPENHOD_UUID_CONTENT.md §4.2-4.3;
// src/hod/items/items_save.cpp).
//
// OHIT and OHEQ through the save's extension area (savefile.h) with fake guest ReadFile / WriteFile, as the ported
// load and write run them: a round trip (a stock mod id, an extension id, equipped words); a renumbering (the item's
// UUID at another id lands there); a mod off (dormant) then on again (re-equipped); a stock save (nothing cleared);
// an area without OHIT/OHEQ (nothing cleared); an OHEQ v1 chunk; an occupied slot not overwritten; a slot past 14 and
// a mastery tail kept as read; malformed chunks refused; mastery by item and character UUID (TestMastery).
// And the save proof of format 2 mods (TestFormat2Swap, TestFormat2ModOff): two numberings of one package, 178 items,
// 25 characters (12 official, 13 declared in the roster with OHCR).
#include "gen_harness.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <new>
#include <memory>
#include <set>
#include <string>
#include <vector>

#include "../chars/chars.h"
#include "../chars/offitems.h"
#include "../chars/rowblocks.h"
#include "../chars/rows.h"
#include "../chars/rows_save.h"
#include "../ids/registry.h"
#include "../items/items.h"
#include "../items/items_inv.h"
#include "../items/items_mastery.h"
#include "../items/items_save.h"
#include "../ports/save_meta.h"
#include "../ports/save_record.h"
#include "../ports/savefile.h"

using namespace hod;
namespace is = hod::items::save;
namespace inv = hod::items::inv;
namespace mastery = hod::items::mastery;
using ids::Kind;

namespace {

#define CHECK(...) EXPECT((__VA_ARGS__), "%s", #__VA_ARGS__)

u8* g_base = nullptr;

constexpr u32 kModel = 0x829345A0;  // game state 0x82933588 + 4120
constexpr u32 kStack = 0x70100000;
constexpr u32 kHandle = 0x1234;

std::vector<u8> g_file;
size_t g_pos = 0;

void Put32(u32 a, u32 v) { *reinterpret_cast<u32*>(g_base + a) = __builtin_bswap32(v); }
u32 Get32(u32 a) { return __builtin_bswap32(*reinterpret_cast<u32*>(g_base + a)); }

}  // namespace

// ReadFile(handle, buffer, bytes, &read, 0)
extern "C" REX_FUNC(sub_82657128) {
  if (ctx.r3.u32 != kHandle) {
    ctx.r3.u64 = 0;
    return;
  }
  const size_t n = std::min<size_t>(ctx.r5.u32, g_file.size() - g_pos);
  std::memcpy(base + ctx.r4.u32, g_file.data() + g_pos, n);
  g_pos += n;
  Put32(ctx.r6.u32, u32(n));
  ctx.r3.u64 = 1;
}
// WriteFile(handle, buffer, bytes, &written, 0)
extern "C" REX_FUNC(sub_826573F0) {
  if (ctx.r3.u32 != kHandle) {
    ctx.r3.u64 = 0;
    return;
  }
  g_file.insert(g_file.end(), base + ctx.r4.u32, base + ctx.r4.u32 + ctx.r5.u32);
  Put32(ctx.r6.u32, ctx.r5.u32);
  ctx.r3.u64 = 1;
}

namespace {

// ids: a stock non-official weapon id (official weapons are 0x33..0xC3), a second one, an official one, and an
// extension id (type 3)
constexpr u32 kModA = 0xD0, kModA2 = 0xD5, kOfficial = 0x40;
constexpr u32 kExtB = items::kExtBase + (3u << items::kExtShift) + 5;
constexpr u32 kExtB2 = items::kExtBase + (3u << items::kExtShift) + 9;
static_assert(items::IsExt(kExtB) && items::IsExt(kExtB2));

ids::Uuid U(u8 k) {
  ids::Uuid u{};
  u.b[0] = 0x11;
  u.b[6] = 0x40;
  u.b[8] = 0x80;
  u.b[15] = k;
  return u;
}
const ids::Uuid kUA = U(1), kUB = U(2), kUC = U(3), kUChar1 = U(0x41), kUChar14 = U(0x4E);

struct Ent {
  Kind k;
  u32 n;
  ids::Uuid u;
};
void PublishIds(std::initializer_list<Ent> m) {
  auto t = std::make_shared<ids::Table>();
  t->Insert(Kind::Character, 1, kUChar1, true, false, "test");
  t->Insert(Kind::Character, 14, kUChar14, false, false, "test");
  for (const Ent& e : m) t->Insert(e.k, e.n, e.u, false, false, "test");
  ids::Publish(t);
}

u32 InvAddr(u32 id) { return kModel + inv::kInvOffset + id; }
u8 Byte(u32 id) { return items::IsExt(id) ? inv::Get(kModel, id) : g_base[InvAddr(id)]; }
void SetByte(u32 id, u8 v) {
  if (items::IsExt(id)) inv::Set(kModel, id, v);
  else g_base[InvAddr(id)] = v;
}
u32 EqAddr(u32 ch, u32 slot) { return kModel + is::kEquipOffset + (ch - 1) * is::kEquipRow + slot * 4; }
u32 Eq(u32 ch, u32 slot) { return Get32(EqAddr(ch, slot)); }
void SetEq(u32 ch, u32 slot, u32 id) { Put32(EqAddr(ch, slot), id); }

void ZeroModel() { std::memset(g_base + kModel, 0, savefile::kStockSize); }

void Fresh() {
  savefile::ResetForTest();
  inv::Clear(kModel);
  ZeroModel();
}

std::vector<u8> Write(PPCContext& ctx) {
  const u32 n = savefile::PrepareWrite(g_base, kModel);
  g_file.assign(g_base + kModel, g_base + kModel + savefile::kStockSize);
  ctx.r1.u64 = kStack;
  CHECK(savefile::WriteArea(ctx, g_base, kHandle));
  CHECK(g_file.size() == savefile::kStockSize + n);
  return g_file;
}

// the ported load: a new run's model (zeroed, empty extension store), the game's ReadFile fills the stock block,
// then the area is read
void Load(PPCContext& ctx, const std::vector<u8>& f) {
  Fresh();
  g_file = f;
  std::memcpy(g_base + kModel, f.data(), savefile::kStockSize);
  g_pos = savefile::kStockSize;
  ctx.r1.u64 = kStack;
  savefile::AfterStockRead(ctx, g_base, kHandle, kModel, true);
}

const savefile::Chunk* Find(const savefile::Area& a, const char (&tag)[5]) {
  for (const auto& c : a.chunks)
    if (c.tag == savefile::Tag(tag)) return &c;
  return nullptr;
}
bool AreaOf(const std::vector<u8>& f, savefile::Area* a) {
  if (f.size() <= savefile::kStockSize) return false;
  std::string why;
  return savefile::Parse(f.data() + savefile::kStockSize, f.size() - savefile::kStockSize, a, &why);
}
std::vector<u8> WithArea(const std::vector<u8>& stock, const savefile::Area& a) {
  std::vector<u8> f(stock.begin(), stock.begin() + savefile::kStockSize);
  const std::vector<u8> area = savefile::Serialize(a);
  f.insert(f.end(), area.begin(), area.end());
  return f;
}
void SetRowHooks();
std::vector<u8> StockBlock() { return std::vector<u8>(g_base + kModel, g_base + kModel + savefile::kStockSize); }

void PutU(std::vector<u8>* o, const ids::Uuid& u) { o->insert(o->end(), u.b, u.b + 16); }
std::vector<u8> OhitEntry(const ids::Uuid& u, u8 byte, std::vector<std::pair<ids::Uuid, u32>> mastery = {}) {
  std::vector<u8> o;
  PutU(&o, u);
  o.push_back(byte);
  o.insert(o.end(), 3, 0);
  o.push_back(u8(mastery.size()));
  for (const auto& [c, pts] : mastery) {
    PutU(&o, c);
    for (int s = 24; s >= 0; s -= 8) o.push_back(u8(pts >> s));
  }
  return o;
}
std::vector<u8> OheqEntry(const ids::Uuid& ch, u32 slot, const ids::Uuid& item, int version) {
  std::vector<u8> o;
  PutU(&o, ch);
  if (version == 1) {
    o.push_back(u8(slot));
    o.insert(o.end(), 3, 0);
  } else {
    o.push_back(u8(slot >> 8));
    o.push_back(u8(slot));
    o.insert(o.end(), 2, 0);
  }
  PutU(&o, item);
  return o;
}
savefile::Chunk MakeChunk(const char (&tag)[5], u16 version, std::vector<u8> data) {
  savefile::Chunk c;
  c.tag = savefile::Tag(tag);
  c.version = version;
  c.flags = savefile::kFlagRequired;
  c.data = std::move(data);
  return c;
}

// the round trip; then the same file under another numbering
void TestRoundTripAndRenumber() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  PublishIds({{Kind::Item, kModA, kUA}, {Kind::Item, kExtB, kUB}});
  Fresh();
  savefile::AfterReset(g_base, kModel);
  SetByte(kModA, 3);
  SetByte(kExtB, 1);
  SetByte(kOfficial, 2);
  SetEq(1, 0, kOfficial);
  SetEq(1, 2, kModA);
  SetEq(14, 3, kExtB);
  const std::vector<u8> f = Write(ctx);
  savefile::Area a;
  CHECK(AreaOf(f, &a));
  const savefile::Chunk* ohit = Find(a, "OHIT");
  const savefile::Chunk* oheq = Find(a, "OHEQ");
  CHECK(ohit && ohit->version == is::kOhitVersion && (ohit->flags & savefile::kFlagRequired));
  CHECK(oheq && oheq->version == is::kOheqVersion && (oheq->flags & savefile::kFlagRequired));
  CHECK(ohit && ohit->data.size() == 2 * is::kOhitHead);  // A and B; the official item stays in the stock block
  CHECK(oheq && oheq->data.size() == 2 * is::kOheqEntry);

  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 3);
  CHECK(Byte(kExtB) == 1);
  CHECK(Byte(kOfficial) == 2);
  CHECK(Eq(1, 0) == kOfficial);
  CHECK(Eq(1, 2) == kModA);
  CHECK(Eq(14, 3) == kExtB);
  CHECK(is::DormantItems() == 0 && is::DormantEquips() == 0);

  // another run numbers A at kModA2 and B at kExtB2; kModA now belongs to another item C (with a UUID): its stale
  // byte and equipped word are cleared and A's land at A's new numbers
  PublishIds({{Kind::Item, kModA2, kUA}, {Kind::Item, kExtB2, kUB}, {Kind::Item, kModA, kUC}});
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 0);
  CHECK(Byte(kModA2) == 3);
  CHECK(Byte(kExtB) == 0);
  CHECK(Byte(kExtB2) == 1);
  CHECK(Eq(1, 2) == kModA2);
  CHECK(Eq(14, 3) == kExtB2);
  CHECK(Eq(1, 0) == kOfficial);
}

// a mod turned off: its entries stay dormant through a write; turned on again, the item comes back equipped
void TestModOffOn() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  PublishIds({{Kind::Item, kModA, kUA}, {Kind::Item, kExtB, kUB}});
  Fresh();
  savefile::AfterReset(g_base, kModel);
  SetByte(kModA, 3);
  SetByte(kExtB, 1);
  SetEq(1, 2, kModA);
  SetEq(14, 3, kExtB);
  const std::vector<u8> f1 = Write(ctx);

  // run 2: both mods off (no item UUIDs). The game unequips and drops what it doesn't know (simulated), then saves.
  PublishIds({});
  Load(ctx, f1);
  CHECK(!savefile::Refused());
  CHECK(is::DormantItems() == 2);
  CHECK(is::DormantEquips() == 2);
  // (the title starts again in this process: nothing of this save is left; then it is read as before)
  mastery::Set(kModel, 1, kModA2, 9);
  SetByte(kExtB2, 1);
  is::NewLaunch(kModel);
  CHECK(is::DormantItems() == 0 && is::DormantEquips() == 0 && inv::Snapshot(kModel).empty() &&
        mastery::Snapshot(kModel).empty());
  Load(ctx, f1);
  CHECK(is::DormantItems() == 2 && is::DormantEquips() == 2);
  CHECK(Byte(kExtB) == 0);
  SetByte(kModA, 0);
  SetEq(1, 2, 0);
  SetEq(14, 3, 0);
  const std::vector<u8> f2 = Write(ctx);
  savefile::Area a;
  CHECK(AreaOf(f2, &a));
  CHECK(Find(a, "OHIT") && Find(a, "OHIT")->data.size() == 2 * is::kOhitHead);
  CHECK(Find(a, "OHEQ") && Find(a, "OHEQ")->data.size() == 2 * is::kOheqEntry);

  // run 3: the mods are on again (at other numbers, for good measure)
  PublishIds({{Kind::Item, kModA2, kUA}, {Kind::Item, kExtB2, kUB}});
  Load(ctx, f2);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA2) == 3);
  CHECK(Byte(kExtB2) == 1);
  CHECK(Eq(1, 2) == kModA2);
  CHECK(Eq(14, 3) == kExtB2);
  CHECK(is::DormantItems() == 0 && is::DormantEquips() == 0);
}

// a mod weapon whose mod was off for a stage: the game gave the hand Bare Knuckles (172), the weapon comes back; a kept
// item is handed over once (the skill sets take it along)
void TestBareHandAndTake() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  PublishIds({{Kind::Item, kModA, kUA}, {Kind::Item, kExtB, kUB}});
  Fresh();
  savefile::AfterReset(g_base, kModel);
  SetByte(kModA, 1);
  SetByte(kExtB, 1);
  SetEq(1, 0, kModA);
  SetEq(1, 8, kExtB);
  const std::vector<u8> f1 = Write(ctx);
  PublishIds({});
  Load(ctx, f1);
  SetEq(1, 0, 172);
  const std::vector<u8> f2 = Write(ctx);
  PublishIds({{Kind::Item, kModA, kUA}, {Kind::Item, kExtB, kUB}});
  Load(ctx, f2);
  CHECK(Eq(1, 0) == kModA && Eq(1, 8) == kExtB);
  PublishIds({});
  Load(ctx, f2);
  ids::Uuid soma;
  CHECK(ids::UuidOf(Kind::Character, 1, &soma));
  CHECK(is::TakeKeptEquip(soma, 9).IsNil() && is::DormantEquips() == 2);
  CHECK(is::TakeKeptEquip(soma, 8) == kUB && is::DormantEquips() == 1 && is::TakeKeptEquip(soma, 8).IsNil());
}

// the mod off and the game not touching the slot (the character never selected): the file's OHMT names the old
// number, so the slot is cleared at the load (OHEQ keeps the entry dormant; before OHMT the old number stayed in the
// slot); with the mod back at another number, the entry is equipped again. A character without a UUID (13) keeps its
// equipped mod item at its number: neither OHEQ nor OHMT's step 7 can hold it.
void TestStaleAndNoUuidCharacter() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  PublishIds({{Kind::Item, kModA, kUA}});
  Fresh();
  savefile::AfterReset(g_base, kModel);
  SetByte(kModA, 3);
  SetEq(1, 2, kModA);
  SetEq(13, 1, kModA);
  const std::vector<u8> f1 = Write(ctx);
  savefile::Area a;
  CHECK(AreaOf(f1, &a));
  CHECK(Find(a, "OHEQ") && Find(a, "OHEQ")->data.size() == is::kOheqEntry);  // character 1's only

  Load(ctx, f1);
  CHECK(Eq(1, 2) == kModA);
  CHECK(Eq(13, 1) == kModA);  // not cleared: nothing would put it back

  PublishIds({});
  // (a skill set or slot group moves the slot's content: the kept item goes along and comes back, chars/offitems.h)
  Load(ctx, f1);
  CHECK(is::TakeKeptEquip(kUChar1, 3).IsNil() && is::DormantEquips() == 1);
  CHECK(is::TakeKeptEquip(kUChar1, 2) == kUA && is::DormantEquips() == 0 && is::TakeKeptEquip(kUChar1, 2).IsNil());
  CHECK(!is::KeepEquip(kUChar1, 15, kUA) && !is::KeepEquip(kUA, 2, kUA) && is::DormantEquips() == 0);
  CHECK(is::KeepEquip(kUChar1, 2, kUA) && is::DormantEquips() == 1);
  const std::vector<u8> moved = Write(ctx);
  PublishIds({{Kind::Item, kModA2, kUA}});
  Load(ctx, moved);
  CHECK(Eq(1, 2) == kModA2 && is::DormantEquips() == 0);
  PublishIds({});

  Load(ctx, f1);
  CHECK(Eq(1, 2) == 0);  // OHMT names the old number: cleared (OPENHOD_UUID_CONTENT.md §4.3 step 2 with OHMT)
  CHECK(Eq(13, 1) == kModA);
  CHECK(is::DormantEquips() == 1);
  const std::vector<u8> f2 = Write(ctx);

  PublishIds({{Kind::Item, kModA2, kUA}});
  Load(ctx, f2);
  CHECK(!savefile::Refused());
  CHECK(Eq(1, 2) == kModA2);
  CHECK(Byte(kModA2) == 3);
  CHECK(is::DormantEquips() == 0);
}

// ---- an old save read by the numbers kept beside it (save_record.h)

std::string g_record;  // numbers.json's text ("": there is none)
std::string g_listed;  // characters.json's
bool g_listed_newer = false, g_held = false;
std::vector<std::string> g_notices;
void OldSaves(bool on) {
  savefile::SetOldSaveReader(on ? &saverecord::Convert : nullptr);
  savefile::Disk d{};
  d.notice = [](const std::string& t) { g_notices.push_back(t); };
  d.beside = [](savefile::Beside* b) { b->numbers = g_record; b->numbers_held = g_held; b->characters = g_listed; b->characters_newer = g_listed_newer; };
  savefile::SetDisk(on ? d : savefile::Disk{});
}
void TestOldSave() {
  using Record = saverecord::Numbers;
  // the hash (FIPS 180-2's vectors, and one over two blocks)
  const auto sha = [](const std::string& t) { return saverecord::Sha256Hex(reinterpret_cast<const u8*>(t.data()), t.size()); };
  CHECK(sha("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
  CHECK(sha("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  CHECK(sha("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") == "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");

  constexpr u32 kSub = 1551 + 30, kSub2 = 1551 + 31, kSub3 = 1551 + 32;  // subweapons past the game's own 20
  const ids::Uuid kChar = U(0x60), kLevel = U(0x70), kSoma = ids::OfficialUuid(Kind::Character, 1);
  const auto id = [](const ids::Uuid& u) { return "\"" + ids::Format(u) + "\": "; };
  const std::string numbers = "{\"weapon\": {" + id(kUA) + "157}, \"subweapon\": {" + id(kUB) + "30, " + id(kUC) + "31}, \"chapter\": {" +
                              id(kLevel) + "14}, \"character\": {" + id(kChar) + "13}, \"soon\": {" + id(kUA) + "4}}";
  const std::string h0(64, '0'), hs = sha("the save");
  const auto text = [&](const std::string& pending) {
    return "{\"version\": 1, \"numbers\": " + numbers + ", \"save_sha256\": \"" + h0 + "\"" + (pending.empty() ? "" : ", \"pending\": " + pending) + "}";
  };
  // which numbers count
  Record r;
  std::string why;
  CHECK(saverecord::ReadRecord(text(""), hs, &r, &why) && r.size() == 5 && r[{Kind::Item, kModA}] == kUA && r[{Kind::Item, kSub}] == kUB &&
        r[{Kind::Chapter, 14}] == kLevel && r[{Kind::Character, 13}] == kChar);
  const std::string to = "\"to\": {\"weapon\": {" + id(kUA) + "160}}, \"save_sha256_before\": \"";
  CHECK(saverecord::ReadRecord(text("{" + to + hs + "\"}"), hs, &r, &why) && r.count({Kind::Item, kModA}));   // cut off before the save
  CHECK(saverecord::ReadRecord(text("{" + to + h0 + "\"}"), hs, &r, &why) && r.size() == 1 && r.count({Kind::Item, 51 + 160}));  // after it
  CHECK(!saverecord::ReadRecord(text("{" + to + h0 + "\", \"converted\": true}"), hs, &r, &why));  // used up
  CHECK(saverecord::ReadRecord(text("{" + to + hs + "\", \"converted\": true}"), hs, &r, &why));
  CHECK(!saverecord::ReadRecord(text("{\"to\": null, \"save_sha256_before\": \"" + h0 + "\"}"), hs, &r, &why));
  CHECK(!saverecord::ReadRecord(text("{\"to\": {}, \"save_sha256_before\": \"x\"}"), hs, &r, &why));
  CHECK(!saverecord::ReadRecord(text("3"), hs, &r, &why));
  for (const char* bad : {"", "{", "[]", "{\"version\": 2, \"numbers\": {}}", "{\"version\": 1}", "{\"version\": 1, \"numbers\": []}",
                          "{\"version\": 1, \"numbers\": {\"weapon\": {\"x\": 1}}}", "{\"version\": 1, \"numbers\": {\"weapon\": 1}}"})
    CHECK(!saverecord::ReadRecord(bad, hs, &r, &why) && !why.empty());
  for (const std::string& by : {id(kUA) + "1.5", id(kUA) + "-1", id(kUA) + "\"1\"", id(kUA) + "5, " + id(kUB) + "5", id(kUA) + "5, " + id(kUA) + "6"})
    CHECK(!saverecord::ReadRecord("{\"version\": 1, \"numbers\": {\"weapon\": {" + by + "}}}", hs, &r, &why));

  // the save: A owned and worn, B (30) and C (31) owned with mastery for Soma, who wears B; seat 13 wears A and C
  PPCContext ctx = gen_harness::NewContext(kStack);
  const auto publish = [&](std::initializer_list<Ent> m) {
    auto t = std::make_shared<ids::Table>();
    t->Insert(Kind::Character, 1, kSoma, true, false, "test");
    for (const Ent& e : m) t->Insert(e.k, e.n, e.u, false, false, "test");
    ids::Publish(t);
  };
  SetRowHooks();
  Fresh();
  SetByte(kModA, 0x13);
  SetByte(kSub, 0x21);
  SetByte(kSub2, 0x31);
  SetEq(1, 2, kModA);
  SetEq(1, 13, kSub);
  Put32(kModel + 0x2638 + 30 * 4, 500);
  Put32(kModel + 0x2638 + 31 * 4, 600);
  SetEq(13, 0, kModA);
  SetEq(13, 13, kSub2);
  Put32(kModel + 0x2638 + 12 * 200 + 31 * 4, 700);
  Put32(kModel + 0x2478 + 12 * 4, 99);  // (a counter of its own)
  g_base[kModel + savemeta::kSelectedCharacter] = 13;
  const std::vector<u8> old = StockBlock();
  OldSaves(true);
  g_record = text("");
  // every number has moved, B and C have changed places
  publish({{Kind::Item, 0xD7, kUA}, {Kind::Item, kSub2, kUB}, {Kind::Item, kSub, kUC}});
  Load(ctx, old);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 0 && Byte(0xD7) == 0x13 && Byte(kSub2) == 0x21 && Byte(kSub) == 0x31);
  CHECK(Eq(1, 2) == 0xD7 && Eq(1, 13) == kSub2);
  std::map<u32, u32> soma;
  for (const auto& e : mastery::Snapshot(kModel))
    if (e.character == 1) soma[e.id] = e.points;
  CHECK((soma == std::map<u32, u32>{{kSub2, 500}, {kSub, 600}}));
  chars::rows::Entry e;
  CHECK(chars::rows::Global().Get(kChar, &e) && !chars::rows::Global().Has(chars::rows::SeatUuid(13)));
  CHECK((std::map<u32, ids::Uuid>(e.equips.begin(), e.equips.end()) == std::map<u32, ids::Uuid>{{0, kUA}, {13, kUC}}));
  CHECK((e.mastery == std::vector<std::pair<ids::Uuid, u32>>{{kUC, 700}}));
  CHECK(savemeta::Last().selected_character == kChar);
  // written: an ordinary save, with the mark that every later one keeps; the record counts no more
  const std::vector<u8> f = Write(ctx);
  savefile::Area a;
  CHECK(AreaOf(f, &a) && Find(a, "OHIT") && Find(a, "OHCR") && Find(a, "OHRN"));
  g_record = "damaged";
  Load(ctx, f);
  CHECK(!savefile::Refused() && Byte(0xD7) == 0x13 && Byte(kSub2) == 0x21 && Eq(1, 13) == kSub2);
  CHECK(AreaOf(Write(ctx), &a) && Find(a, "OHRN"));

  // the old game gave seat 13 to another character since the record: its list says who, for this very save
  {
    const ids::Uuid kOther = U(0x61);
    const std::string head = "{\"format\": 1, \"seats\": {\"13\": {\"character\": \"" + ids::Format(kOther) + "\", \"mod\": \"x\"}}, \"bench\": {}, \"save_sha256\": \"";
    g_record = text("");
    g_listed = head + saverecord::Sha256Hex(old.data(), old.size()) + "\"}";
    Load(ctx, old);
    CHECK(!savefile::Refused() && chars::rows::Global().Has(kOther) && !chars::rows::Global().Has(kChar));
    CHECK(savemeta::Last().selected_character == kOther);
    // a list of another state of the save: out of date, or nobody can tell
    g_listed = head + h0 + "\"}";
    Load(ctx, old);
    CHECK(!savefile::Refused() && chars::rows::Global().Has(kChar) && !chars::rows::Global().Has(kOther));
    g_listed_newer = true;
    Load(ctx, old);
    CHECK(savefile::Refused());
    g_listed = "damaged";
    Load(ctx, old);
    CHECK(!savefile::Refused() && chars::rows::Global().Has(kChar));
    g_listed.clear();
    g_listed_newer = false;
  }

  // not to be trusted, and the numbers belong to something now: refused, nothing written
  const std::string records[] = {"", "damaged", text("{" + to + h0 + "\", \"converted\": true}"), "{\"version\": 1, \"numbers\": {}}"};
  for (const std::string& t : records) {
    g_record = t;
    g_notices.clear();
    Load(ctx, old);
    CHECK(savefile::Refused() && g_notices.size() == 1 && savefile::PrepareWrite(g_base, kModel) == 0);
  }
  // C's number is another thing's now, and C is nothing this start knows: an old name for the same thing, or its mod is gone
  g_record = text("");
  publish({{Kind::Item, 0xD7, kUA}, {Kind::Item, kSub3, kUB}, {Kind::Item, kSub2, U(9)}});
  Load(ctx, old);
  CHECK(savefile::Refused());
  // nothing has the numbers (a start with no identity.txt, or their mod is off): without a record they stay; with one they are
  // kept under their names, worn ones too, until a start knows them
  publish({});
  g_record.clear();
  Load(ctx, old);
  CHECK(!savefile::Refused() && Byte(kModA) == 0x13 && Eq(1, 2) == kModA);
  g_record = text("");
  Load(ctx, old);
  CHECK(!savefile::Refused() && Byte(kModA) == 0 && is::DormantItems() == 3 && is::DormantEquips() == 2);
  const std::vector<u8> off = Write(ctx);
  publish({{Kind::Item, 0xD7, kUA}, {Kind::Item, kSub, kUB}, {Kind::Item, kSub2, kUC}});
  Load(ctx, off);
  CHECK(Byte(0xD7) == 0x13 && Byte(kSub) == 0x21 && Byte(kSub2) == 0x31 && Eq(1, 2) == 0xD7 && Eq(1, 13) == kSub);
  g_held = true;  // (another program holds the record)
  publish({});
  Load(ctx, old);
  CHECK(savefile::Refused());
  g_held = false;
  // an old name in the record is the item's own (a card of Circle of the Moon)
  {
    ids::Uuid card;
    CHECK(ids::Parse("56e4d462-09ea-464a-9569-eab72e96087d", &card));
    const std::string pin = "\"063c84f7-30b9-59ea-8ec5-61593856b17f\": 116", own = id(card) + "116";
    const auto souls = [&](const std::string& by) { return "{\"version\": 1, \"numbers\": {\"soul\": {" + by + "}}}"; };
    CHECK(saverecord::ReadRecord(souls(pin), hs, &r, &why) && r.size() == 1 && r[{Kind::Item, 1651 + 116}] == card);
    CHECK(saverecord::ReadRecord(souls(own), hs, &r, &why) && r[{Kind::Item, 1651 + 116}] == card);
    CHECK(saverecord::ReadRecord(souls(pin + ", " + id(card) + "120"), hs, &r, &why) && !(r[{Kind::Item, 1651 + 116}] == card));
  }
  publish({});
  Load(ctx, old);
  CHECK(chars::rows::Global().Get(kChar, &e) && e.equips.size() == 2 && !e.rows[3]);
  // a level nobody knows stays, too; one at a number another has is kept under its name
  {
    Fresh();
    Put32(kModel + 0x32DC + 8 * 13, 1234);
    const std::vector<u8> level = StockBlock();
    Load(ctx, level);
    CHECK(!savefile::Refused() && !savemeta::OldUuid(Kind::Chapter, 14, nullptr));
    publish({{Kind::Chapter, 14, U(0x71)}});
    Load(ctx, level);
    CHECK(!savefile::Refused() && savemeta::OldUuid(Kind::Chapter, 14, nullptr));
  }
  // kills before the enemy records are there: a package has the place, and the record doesn't name the enemy
  {
    Fresh();
    Put32(kModel + 0x3700 + 200 * 4, 5);
    const std::vector<u8> kills = StockBlock();
    publish({});
    Load(ctx, kills);
    CHECK(!savefile::Refused());
    publish({{Kind::Package, ids::EnemyPackage(200), U(0x72)}});
    Load(ctx, kills);
    CHECK(savefile::Refused());
  }
  // an old save is copied before the first write over it, once; no copy, no write
  {
    publish({{Kind::Item, 0xD7, kUA}, {Kind::Item, kSub2, kUB}, {Kind::Item, kSub, kUC}});
    static int kept;
    static bool can;
    static std::vector<u8> copy;
    kept = 0;
    can = false;
    savefile::Disk d{};
    d.publish = [](const std::string&, const std::string&, std::string*) { return true; };
    d.discard = [](const std::string&) {};
    d.beside = [](savefile::Beside* b) { b->numbers = g_record; };
    d.keep_old = [](const std::vector<u8>& bytes, const std::string& numbers, std::string* where, std::string*) {
      if (!can || numbers != g_record) return false;
      ++kept;
      copy = bytes;
      *where = "there";
      return true;
    };
    savefile::SetDisk(d);
    Load(ctx, old);
    CHECK(!savefile::FinishWrite(g_base, true) && kept == 0);
    can = true;
    CHECK(savefile::FinishWrite(g_base, true) && kept == 1 && copy == old);
    CHECK(savefile::FinishWrite(g_base, true) && kept == 1);
    OldSaves(true);
  }
  // a level's record at a number the record doesn't name
  Fresh();
  Put32(kModel + 0x32DC + 8 * 14, 1234);
  const std::vector<u8> level = StockBlock();
  publish({{Kind::Chapter, 15, U(0x71)}});
  Load(ctx, level);
  CHECK(savefile::Refused());
  // nothing of a mod in it: a stock save, whatever lies beside it
  Fresh();
  SetByte(kOfficial, 3);
  const std::vector<u8> clean = StockBlock();
  g_record = "damaged";
  Load(ctx, clean);
  CHECK(!savefile::Refused() && Write(ctx).size() == savefile::kStockSize);
  OldSaves(false);
  savefile::ResetForTest();
}

// a stock save (no area), and an area without OHIT/OHEQ: the stock block's non-official numbers stay where they are
// (extension ids excepted)
void TestNothingCleared() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  PublishIds({{Kind::Item, kModA, kUA}});
  Fresh();
  SetByte(kModA, 3);
  SetEq(1, 2, kModA);
  SetEq(14, 3, kExtB);  // an extension id's word is cleared on every load: its number only meant something then
  const std::vector<u8> stock = StockBlock();
  Load(ctx, stock);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 3);
  CHECK(Eq(1, 2) == kModA);
  CHECK(Eq(14, 3) == 0);

  // an OpenHoD area written before OHIT/OHEQ existed (an unknown optional chunk only)
  savefile::Area a;
  savefile::Chunk other;
  other.tag = savefile::Tag("ZZZZ");
  other.version = 1;
  other.data = {1, 2, 3};
  a.chunks.push_back(other);
  Load(ctx, WithArea(stock, a));
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 3);
  CHECK(Eq(1, 2) == kModA);
}

// an OHEQ v1 chunk; an occupied slot; a slot past 14 and an unknown character kept; a mastery tail kept
void TestV1AndKept() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  PublishIds({{Kind::Item, kModA, kUA}, {Kind::Item, kExtB, kUB}});
  Fresh();
  SetEq(1, 4, kOfficial);  // slot 4 holds an official item: the chunk's entry for it doesn't replace it
  const std::vector<u8> stock = StockBlock();
  std::vector<u8> ohit = OhitEntry(kUA, 1, {{kUChar1, 700}, {kUChar14, 5}});
  const std::vector<u8> b = OhitEntry(kUB, 2);
  ohit.insert(ohit.end(), b.begin(), b.end());
  std::vector<u8> oheq;
  for (const auto& e : {OheqEntry(kUChar1, 2, kUA, 1), OheqEntry(kUChar1, 4, kUB, 1), OheqEntry(kUChar1, 20, kUB, 1),
                        OheqEntry(U(0x7F), 1, kUA, 1)})
    oheq.insert(oheq.end(), e.begin(), e.end());
  savefile::Area a;
  a.chunks.push_back(MakeChunk("OHIT", 1, ohit));
  a.chunks.push_back(MakeChunk("OHEQ", 1, oheq));
  Load(ctx, WithArea(stock, a));
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 1);
  CHECK(Byte(kExtB) == 2);
  CHECK(Eq(1, 2) == kModA);
  CHECK(Eq(1, 4) == kOfficial);
  CHECK(is::DormantItems() == 0);
  CHECK(is::DormantEquips() == 2);  // slot 20, and the unknown character

  const std::vector<u8> f = Write(ctx);
  savefile::Area w;
  CHECK(AreaOf(f, &w));
  const savefile::Chunk* wi = Find(w, "OHIT");
  const savefile::Chunk* we = Find(w, "OHEQ");
  // A's entry carries its mastery tail as read
  const std::vector<u8> a_entry = OhitEntry(kUA, 1, {{kUChar1, 700}, {kUChar14, 5}});
  CHECK(wi && std::search(wi->data.begin(), wi->data.end(), a_entry.begin(), a_entry.end()) != wi->data.end());
  // OHEQ is written as v2: slot 2 from the model, the two kept entries converted
  CHECK(we && we->data.size() == 3 * is::kOheqEntry);
  const std::vector<u8> kept20 = OheqEntry(kUChar1, 20, kUB, 2);
  CHECK(we && std::search(we->data.begin(), we->data.end(), kept20.begin(), kept20.end()) != we->data.end());

  // the item with mastery is no longer owned: its entry is still written (byte 0), so the tail survives
  SetByte(kModA, 0);
  SetEq(1, 2, 0);
  const std::vector<u8> f2 = Write(ctx);
  savefile::Area w2;
  CHECK(AreaOf(f2, &w2));
  const std::vector<u8> a0 = OhitEntry(kUA, 0, {{kUChar1, 700}, {kUChar14, 5}});
  wi = Find(w2, "OHIT");
  CHECK(wi && std::search(wi->data.begin(), wi->data.end(), a0.begin(), a0.end()) != wi->data.end());
}

void TestMalformed() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  PublishIds({{Kind::Item, kModA, kUA}});
  Fresh();
  const std::vector<u8> stock = StockBlock();
  {
    std::vector<u8> ohit = OhitEntry(kUA, 1, {{kUChar1, 7}});
    ohit.resize(ohit.size() - 3);  // the mastery list runs past the chunk
    savefile::Area a;
    a.chunks.push_back(MakeChunk("OHIT", 1, ohit));
    Load(ctx, WithArea(stock, a));
    CHECK(savefile::Refused());
    CHECK(Byte(kModA) == 0);  // nothing of it applied
  }
  {
    std::vector<u8> oheq = OheqEntry(kUChar1, 2, kUA, 2);
    oheq.push_back(0);
    savefile::Area a;
    a.chunks.push_back(MakeChunk("OHEQ", 2, oheq));
    Load(ctx, WithArea(stock, a));
    CHECK(savefile::Refused());
  }
  {
    savefile::Area a;
    a.chunks.push_back(MakeChunk("OHEQ", 3, {}));  // newer than this build
    Load(ctx, WithArea(stock, a));
    CHECK(savefile::Refused());
  }
}

// OHMT's step 7 (items_save.h): a file whose stock block holds mod items at numbers OHMT names, with no OHIT / OHEQ
// entry for them (written before those chunks held them, or by a converter)
savefile::Chunk Ohmt(std::initializer_list<savemeta::Number> numbers) {
  savemeta::Meta m;
  m.stamp = "test";
  m.numbers = numbers;
  return MakeChunk("OHMT", savemeta::kVersion, savemeta::Encode(m));
}
void TestOhmtLegacy() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Fresh();
  SetByte(kModA, 3);
  SetByte(kModA2, 4);    // a number with no UUID in either run: stock-numbered, it stays
  SetEq(1, 2, kModA);
  SetEq(14, 3, kModA);
  SetEq(13, 1, kModA);   // a character OHMT can't name: its row keeps its words
  SetEq(1, 5, kModA2);   // no UUID in either run: stays
  const std::vector<u8> stock = StockBlock();
  savefile::Area a;
  a.chunks.push_back(Ohmt({{Kind::Item, kModA, kUA}, {Kind::Character, 14, kUChar14}}));
  const std::vector<u8> f = WithArea(stock, a);

  // renumbered: A is at 0xD7 this run (and kModA is nobody's): the byte and both equipped words land there
  constexpr u32 kModA3 = 0xD7;
  PublishIds({{Kind::Item, kModA3, kUA}});
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 0 && Byte(kModA3) == 3 && Byte(kModA2) == 4);
  CHECK(Eq(1, 2) == kModA3 && Eq(14, 3) == kModA3);
  CHECK(Eq(13, 1) == kModA && Eq(1, 5) == kModA2);
  CHECK(is::DormantItems() == 0 && is::DormantEquips() == 0);

  // not installed: cleared, kept dormant, written back in OHIT / OHEQ; installed again, back in place
  PublishIds({});
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 0 && Eq(1, 2) == 0 && Eq(14, 3) == 0);
  CHECK(is::DormantItems() == 1 && is::DormantEquips() == 2);
  const std::vector<u8> f2 = Write(ctx);
  savefile::Area w;
  CHECK(AreaOf(f2, &w));
  const std::vector<u8> ia = OhitEntry(kUA, 3), e1 = OheqEntry(kUChar1, 2, kUA, 2), e14 = OheqEntry(kUChar14, 3, kUA, 2);
  const savefile::Chunk* wi = Find(w, "OHIT");
  const savefile::Chunk* we = Find(w, "OHEQ");
  CHECK(wi && wi->data == ia);
  CHECK(we && we->data.size() == 2 * is::kOheqEntry &&
        std::search(we->data.begin(), we->data.end(), e1.begin(), e1.end()) != we->data.end() &&
        std::search(we->data.begin(), we->data.end(), e14.begin(), e14.end()) != we->data.end());
  PublishIds({{Kind::Item, kModA3, kUA}});
  Load(ctx, f2);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA3) == 3 && Eq(1, 2) == kModA3 && Eq(14, 3) == kModA3);

  // an OHIT / OHEQ entry of the same item (slot) wins over the stock block's legacy byte (word)
  savefile::Area b = a;
  b.chunks.push_back(MakeChunk("OHIT", 1, OhitEntry(kUA, 5)));
  b.chunks.push_back(MakeChunk("OHEQ", 2, OheqEntry(kUChar1, 2, kUB, 2)));
  PublishIds({{Kind::Item, kModA3, kUA}, {Kind::Item, kExtB, kUB}});
  Load(ctx, WithArea(stock, b));
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA3) == 5);
  CHECK(Eq(1, 2) == kExtB);    // OHEQ's entry for the slot, not the legacy word
  CHECK(Eq(14, 3) == kModA3);  // no OHEQ entry for this slot: the legacy word
}

// with OHMT, a number it doesn't name had no UUID when written: its byte and word stay, even with a UUID this run;
// an OHMT-only save (no OHIT) at the same numbering keeps its named byte; a character renumbered (old 14, now 15)
// takes its legacy equip; a legacy equip whose slot is taken is kept dormant; two old numbers on one UUID keep one entry
void TestOhmtUnnamedAndMoves() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  constexpr u32 kModA3 = 0xD7;
  auto publish = [](std::initializer_list<Ent> m) {
    auto t = std::make_shared<ids::Table>();
    t->Insert(Kind::Character, 1, kUChar1, true, false, "test");
    for (const Ent& e : m) t->Insert(e.k, e.n, e.u, false, false, "test");
    ids::Publish(t);
  };
  Fresh();
  SetByte(kModA, 3);
  SetByte(kModA2, 4);
  SetEq(1, 6, kModA2);
  SetEq(14, 3, kModA);
  const std::vector<u8> stock = StockBlock();
  savefile::Area a;
  a.chunks.push_back(Ohmt({{Kind::Item, kModA, kUA}, {Kind::Character, 14, kUChar14}}));
  const std::vector<u8> f = WithArea(stock, a);

  // the same numbering, and kModA2 has a UUID this run (C) that OHMT doesn't name: kept at its number
  publish({{Kind::Item, kModA, kUA}, {Kind::Item, kModA2, kUC}, {Kind::Character, 14, kUChar14}});
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 3 && Byte(kModA2) == 4);
  CHECK(Eq(1, 6) == kModA2 && Eq(14, 3) == kModA);
  CHECK(is::DormantItems() == 0 && is::DormantEquips() == 0);

  // character 14 is 15 this run, A at kModA3: the equip follows the character
  publish({{Kind::Item, kModA3, kUA}, {Kind::Character, 15, kUChar14}});
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(Eq(14, 3) == 0 && Eq(15, 3) == kModA3 && Byte(kModA3) == 3);

  // the same, with character 15's slot 3 holding C (kModA2, a UUID this run, not named): C stays, A's equip is kept
  std::vector<u8> s2 = stock;
  const u32 off = is::kEquipOffset + (15 - 1) * is::kEquipRow + 3 * 4;
  s2[off] = 0;
  s2[off + 1] = 0;
  s2[off + 2] = 0;
  s2[off + 3] = u8(kModA2);
  publish({{Kind::Item, kModA3, kUA}, {Kind::Item, kModA2, kUC}, {Kind::Character, 15, kUChar14}});
  Load(ctx, WithArea(s2, a));
  CHECK(!savefile::Refused());
  CHECK(Eq(15, 3) == kModA2 && is::DormantEquips() == 1);
  const std::vector<u8> w = Write(ctx);
  savefile::Area wa;
  CHECK(AreaOf(w, &wa));
  const std::vector<u8> kept = OheqEntry(kUChar14, 3, kUA, 2);
  const savefile::Chunk* we = Find(wa, "OHEQ");
  CHECK(we && std::search(we->data.begin(), we->data.end(), kept.begin(), kept.end()) != we->data.end());

  // two old numbers on one UUID (A not installed): one dormant entry, written once
  savefile::Area d;
  d.chunks.push_back(Ohmt({{Kind::Item, kModA, kUA}, {Kind::Item, kModA2, kUA}}));
  publish({{Kind::Character, 15, kUChar14}});
  Load(ctx, WithArea(stock, d));
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 0 && Byte(kModA2) == 0 && is::DormantItems() == 1);
  const std::vector<u8> w2 = Write(ctx);
  savefile::Area wd;
  CHECK(AreaOf(w2, &wd) && Find(wd, "OHIT") && Find(wd, "OHIT")->data == OhitEntry(kUA, 3));
}

// a mod's character with an entry in OHCR wears what that says: the old copy of its row at a seat of the stock block (OHMT names
// the character there, by numbers that may be another item's) gives it nothing, and an OHEQ entry an earlier build made of one goes
void TestOhcrStandsForOheq() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  SetRowHooks();
  const ids::Uuid kChar = U(0x60), kNoRows = U(0x61);
  Fresh();
  SetByte(kModA, 0x13);
  SetEq(1, 2, kModA);
  SetEq(13, 5, kModA);
  SetEq(13, 6, kModA);  // (with no OHEQ entry for the slot)
  SetEq(15, 5, kModA);
  const std::vector<u8> stock = StockBlock();
  chars::rows::Entry e;
  e.rows.assign(chars::rows::kRowBytes, 0);
  e.rows[63] = 9;  // (some play time)
  e.equips = {{5, kUB}};
  savefile::Area a;
  a.chunks.push_back(Ohmt({{Kind::Item, kModA, kUA}, {Kind::Item, kModA2, kUB}, {Kind::Character, 13, kChar}, {Kind::Character, 15, kNoRows}}));
  std::vector<u8> oheq;
  for (const auto& x : {OheqEntry(kChar, 5, kUA, 2), OheqEntry(kChar, 7, kUA, 2), OheqEntry(kChar, 20, kUA, 2), OheqEntry(kNoRows, 3, kUB, 2)}) oheq.insert(oheq.end(), x.begin(), x.end());
  a.chunks.push_back(MakeChunk("OHEQ", 2, oheq));
  a.chunks.push_back(MakeChunk("OHCR", 1, chars::rows::Encode({{kChar, e}})));
  a.chunks.back().flags = 0;
  PublishIds({{Kind::Item, kModA, kUA}, {Kind::Item, kModA2, kUB}});
  for (int again = 0; again < 2; ++again) {
    Load(ctx, again ? g_file : WithArea(stock, a));
    CHECK(!savefile::Refused() && Byte(kModA) == 0x13 && Eq(1, 2) == kModA);
    CHECK(is::TakeKeptEquip(kChar, 5).IsNil() && is::TakeKeptEquip(kChar, 6).IsNil());
    // kept: a slot past 14, one the character has nothing in, and the character with no entry
    CHECK(is::DormantEquips() == 4);
    chars::rows::Entry got;
    CHECK(chars::rows::Global().Get(kChar, &got) && got.equips == e.equips && got.rows == e.rows);
    Write(ctx);
    savefile::Area w;
    CHECK(AreaOf(g_file, &w));
    const savefile::Chunk* we = Find(w, "OHEQ");
    CHECK(we && we->data.size() == 5 * is::kOheqEntry);  // (and the game's own character's)
    const std::vector<u8> old = OheqEntry(kNoRows, 5, kUA, 2);
    CHECK(we && std::search(we->data.begin(), we->data.end(), old.begin(), old.end()) != we->data.end());
  }
  savefile::ResetForTest();
}

// nothing non-official owned or equipped: no chunk, and the file stays a stock save
// OHIT's mastery lists (T-recomp-fork-uuid-mastery): a mod item with a UUID keeps its mastery in items::mastery (never a
// stock word); the reader puts each installed character's entry into the store and keeps the others; the writer saves
// the store by character UUID, owned or not, with the kept entries after; a load and the game's reset clear the store.
void TestMastery() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  PublishIds({{Kind::Item, kModA, kUA}, {Kind::Item, kExtB, kUB}});
  // routing: a mod item with a UUID goes to the store, whatever its index; an official one and a mod item with no UUID
  // keep the stock word
  CHECK(mastery::Routed(kModA, 3));
  CHECK(mastery::Routed(kExtB, 3));
  CHECK(!mastery::Routed(kOfficial, 3));
  CHECK(!mastery::Routed(kModA2, 3));
  CHECK(mastery::Routed(kModA2, 50));

  Fresh();
  const std::vector<u8> stock = StockBlock();
  const ids::Uuid kUnknownChar = U(0x7E);
  std::vector<u8> ohit = OhitEntry(kUA, 2, {{kUChar1, 700}, {kUnknownChar, 9}, {kUChar14, 5}});
  savefile::Area a;
  a.chunks.push_back(MakeChunk("OHIT", 1, ohit));
  mastery::Set(kModel, 1, kExtB, 77);  // the last run's: a load clears it
  Load(ctx, WithArea(stock, a));
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA) == 2);
  CHECK(mastery::Get(kModel, 1, kModA) == 700);
  CHECK(mastery::Get(kModel, 14, kModA) == 5);
  CHECK(mastery::Get(kModel, 1, kExtB) == 0);

  // earned this run: B (not owned) for character 1; A for a character with no UUID (not saved)
  mastery::Add(kModel, 1, kExtB, 40);
  mastery::Add(kModel, 5, kModA, 3);
  mastery::Add(kModel, 1, kModA, 1);
  const std::vector<u8> f = Write(ctx);
  savefile::Area w;
  CHECK(AreaOf(f, &w));
  const savefile::Chunk* wi = Find(w, "OHIT");
  const std::vector<u8> a_entry = OhitEntry(kUA, 2, {{kUChar1, 701}, {kUChar14, 5}, {kUnknownChar, 9}});
  const std::vector<u8> b_entry = OhitEntry(kUB, 0, {{kUChar1, 40}});
  CHECK(wi && std::search(wi->data.begin(), wi->data.end(), a_entry.begin(), a_entry.end()) != wi->data.end());
  CHECK(wi && std::search(wi->data.begin(), wi->data.end(), b_entry.begin(), b_entry.end()) != wi->data.end());
  CHECK(wi && wi->data.size() == a_entry.size() + b_entry.size());

  // the next run numbers A and B otherwise: their mastery follows the UUIDs
  PublishIds({{Kind::Item, kModA2, kUA}, {Kind::Item, kExtB2, kUB}});
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(Byte(kModA2) == 2 && Byte(kModA) == 0);
  CHECK(mastery::Get(kModel, 1, kModA2) == 701);
  CHECK(mastery::Get(kModel, 14, kModA2) == 5);
  CHECK(mastery::Get(kModel, 1, kExtB2) == 40);
  CHECK(mastery::Get(kModel, 1, kModA) == 0);
  // a mod off for a run: its whole entry, mastery included, is kept and comes back
  PublishIds({{Kind::Item, kModA2, kUA}});
  Load(ctx, f);
  CHECK(is::DormantItems() == 1);
  const std::vector<u8> f2 = Write(ctx);
  PublishIds({{Kind::Item, kModA2, kUA}, {Kind::Item, kExtB2, kUB}});
  Load(ctx, f2);
  CHECK(mastery::Get(kModel, 1, kExtB2) == 40);
  CHECK(mastery::Get(kModel, 1, kModA2) == 701);

  // the game's reset (a new save) clears the store
  savefile::AfterReset(g_base, kModel);
  CHECK(mastery::Snapshot(kModel).empty());
  // a stock save (no area) clears it too
  mastery::Set(kModel, 1, kModA2, 9);
  Load(ctx, stock);
  CHECK(mastery::Snapshot(kModel).empty());
}

void TestEmpty() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  PublishIds({{Kind::Item, kModA, kUA}});
  Fresh();
  savefile::AfterReset(g_base, kModel);
  SetByte(kOfficial, 1);
  const std::vector<u8> f = Write(ctx);
  CHECK(f.size() == savefile::kStockSize);
}

// ---- the save proof of format 2 mods: one package's openhod_ids.json read twice, with two numberings ----
// (MODS_100_INSTALL_PLAN.md; items_save.h.) An item's number can change between two starts, its UUID doesn't. The old
// file and the new file hold the same 178 items (13 owners) and 13 characters, with other numbers (129 numbers mean one
// item in the old file and another in the new; the new file has 40 extension ids, the old one 20). A save written under
// one table and loaded under the other must bring every inventory count, equipped word and mastery back by UUID.
//
// The characters: the 12 official ones (stock rows, OHEQ / OHIT) and the 13 declared ones, installed through the real
// roster (chars.h: run ids from 0x120, a row block each, chars/rows.h's OHCR store with the game's hooks). Their
// equipped words and mastery are kept by item UUID in OHCR; a mod character equips items of every owner.
//
// A character's run id is the session's own (the order the packages load in) and is never saved: TestFormat2OtherRunIds
// loads each save in a session that gave every declared character another one.
//
// Left out: the stock block's own mastery words and the
// inventory bit meanings (counts are plain bytes here); slots past 14 and the rows' other fields (play time, colour...).
struct Pkg {
  ids::PackageDecl d;
  std::vector<ids::Uuid> owners;         // the items' owners, in the file's order, without repeats
  std::map<ids::Uuid, ids::Uuid> owner_of_char;  // declared character -> its owner
  std::vector<ids::Uuid> chars;          // the declared characters, in the file's order
};

bool ReadPkg(const char* path, Pkg* out) {
  std::string text;
  if (!ids::ReadTextFile(path, &text)) return false;
  out->d = ids::ReadPackage(1, "mods2_save", nullptr, &text);
  for (const ids::Declared& it : out->d.items) {
    const ids::Uuid o = ids::OwnerOf(out->d, it);
    if (std::find(out->owners.begin(), out->owners.end(), o) == out->owners.end()) out->owners.push_back(o);
  }
  for (const ids::Declared& c : out->d.characters) {
    out->chars.push_back(c.uuid);
    out->owner_of_char[c.uuid] = ids::OwnerOf(out->d, c);
  }
  return out->d.has_ids && out->d.has_uuid && out->d.log.empty();
}

struct Spec {
  const Pkg* pkg = nullptr;
  std::set<ids::Uuid> off;           // owners whose mod is off: their items and character are not installed
  bool swap = false;                 // two items exchange their numbers (the test's own mutation)
  ids::Uuid swap_a, swap_b;
};

std::map<ids::Uuid, u32> Numbers(const Spec& s) {
  std::map<ids::Uuid, u32> n;
  for (const ids::Declared& d : s.pkg->d.items) n[d.uuid] = u32(std::stoul(d.key));
  if (s.swap) std::swap(n[s.swap_a], n[s.swap_b]);
  return n;
}

constexpr u32 kOfficialChars[] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16};

// the item table (and the official characters, whose rows OHEQ holds by UUID)
std::shared_ptr<const ids::Table> MakeTable(const Spec& s) {
  auto t = std::make_shared<ids::Table>();
  for (u32 c : kOfficialChars) t->Insert(Kind::Character, c, ids::OfficialUuid(Kind::Character, c), true, false, "official");
  const std::map<ids::Uuid, u32> num = Numbers(s);
  for (const ids::Declared& d : s.pkg->d.items) {
    const ids::Uuid o = ids::OwnerOf(s.pkg->d, d);
    if (s.off.count(o)) continue;
    CHECK(t->Insert(Kind::Item, num.at(d.uuid), d.uuid, false, false, "package", o));
  }
  return t;
}

// ---- the character roster, as the game builds it (test_char_rows.cpp's Build) ----
constexpr u32 kChTable = 0x70010000, kChRecs = 0x70020000, kChBlocks = 0x70040000, kChStride = 320, kChMaxBlocks = 400;
std::map<ids::Uuid, u32> g_runs;  // every declared character's run id so far (the roster keeps them)
size_t g_first = 0;               // where in UUID order the table's build starts (it goes round)

// The game started again: no character has a run id yet, and the packages load in another order.
void NewSession(size_t first) {
  auto& r = chars::Global();
  r.~Roster();
  new (&r) chars::Roster();
  chars::rows::Global().Reset(false);
  for (const auto& [u, run] : g_runs) chars::SetRowBlock(run, 0);
  g_runs.clear();
  g_first = first;
}

void BuildRoster(const Pkg& p, const std::set<ids::Uuid>& off) {
  auto& r = chars::Global();
  Put32(chars::kTableGlobal, kChTable);
  Put32(kChTable + chars::kBegin, kChRecs);
  Put32(kChTable + chars::kCapEnd, kChRecs + 64 * chars::kRecBytes);
  if (!Get32(kChTable + chars::kEnd)) Put32(kChTable + chars::kEnd, kChRecs);
  r.BeforeBuild(g_base);
  std::memset(g_base + kChRecs, 0, 64 * chars::kRecBytes);
  std::vector<u32> rec_ids = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16};
  std::map<u32, ids::Uuid> by_build;
  std::vector<ids::Uuid> order = p.chars;  // (by UUID: the same order whichever of the two files the package is)
  std::sort(order.begin(), order.end());
  std::rotate(order.begin(), order.begin() + g_first, order.end());
  for (const ids::Uuid& cu : order) {
    if (off.count(p.owner_of_char.at(cu))) continue;
    const u32 b = chars::kBuildIdFirst + u32(by_build.size());
    by_build[b] = cu;
    rec_ids.push_back(b);
  }
  std::sort(rec_ids.begin(), rec_ids.end());
  for (size_t i = 0; i < rec_ids.size(); ++i) Put32(kChRecs + u32(i) * chars::kRecBytes, rec_ids[i]);
  Put32(kChTable + chars::kEnd, kChRecs + u32(rec_ids.size()) * chars::kRecBytes);
  r.AfterBuild(
      g_base,
      [&](u32 id, ids::Uuid* out) {
        *out = by_build[id];
        return true;
      },
      [&](u32) { return 32u; });  // (the tools' placeholder def id)
  for (const auto& [run, u] : r.All()) {
    chars::SetRowBlock(run, kChBlocks + chars::RunOrdinal(run) * kChStride);
    g_runs[u] = run;
  }
  chars::rows::SyncNow(g_base, kModel);
}
void ZeroBlocks() { std::memset(g_base + kChBlocks, 0, kChMaxBlocks * kChStride); }

// the rows' hooks as chars_game.cpp sets them (against the published item table)
void SetRowHooks() {
  chars::rows::Hooks h;
  h.item_uuid = [](u32 id, ids::Uuid* out) { return id != 0 && !ids::IsOfficial(Kind::Item, id) && ids::UuidOf(Kind::Item, id, out); };
  h.item_id = [](const ids::Uuid& u, u32* id) { return ids::IndexOf(Kind::Item, u, id); };
  h.file_item_uuid = [](u32 id, ids::Uuid* out) {
    if (id == 0 || ids::IsOfficial(Kind::Item, id)) return false;
    return savemeta::Numbered() ? savemeta::OldUuid(Kind::Item, id, out) : ids::UuidOf(Kind::Item, id, out);
  };
  h.seat_in_use = [](u8* base, u32 seat) { return chars::PositionOf(base, seat) >= 0; };
  h.drop_number = [](u32 id) { return items::IsExt(id); };
  h.mastery_of = [](u32 model, u32 c) {
    std::vector<std::pair<u32, u32>> out;
    for (const auto& e : mastery::Snapshot(model))
      if (e.character == c) out.push_back({e.id, e.points});
    return out;
  };
  h.mastery_set = [](u32 model, u32 c, u32 id, u32 points) { mastery::Set(model, c, id, points); };
  chars::rows::Global().SetHooks(std::move(h));
  chars::rows::ArmSave();
}

// a character's equipped word through the row accessor (a stock row for ids 1-16, the block for a run id)
u32 RowEq(u32 run, u32 slot) {
  return Get32(chars::RowEA(g_base, kModel + is::kEquipOffset + (run - 1) * is::kEquipRow + slot * 4, chars::kRowEquip));
}
void SetRowEq(u32 run, u32 slot, u32 v) {
  Put32(chars::RowEA(g_base, kModel + is::kEquipOffset + (run - 1) * is::kEquipRow + slot * 4, chars::kRowEquip), v);
}

bool IsOfficialChar(const ids::Uuid& u) {
  for (u32 c : kOfficialChars)
    if (u == ids::OfficialUuid(Kind::Character, c)) return true;
  return false;
}
// the character is installed in a run whose off-set is `off`
bool CharOn(const Pkg& p, const std::set<ids::Uuid>& off, const ids::Uuid& cu) {
  return IsOfficialChar(cu) || !off.count(p.owner_of_char.at(cu));
}

// The save's content by UUID, whatever the numbers.
struct State {
  std::map<ids::Uuid, u32> count;                         // item -> inventory byte
  std::map<std::pair<ids::Uuid, u32>, ids::Uuid> equip;   // (character, slot) -> item
  std::map<std::pair<ids::Uuid, ids::Uuid>, u32> mast;    // (character, item) -> points
  bool official_ok = true;                                // an official item's byte and equipped words untouched
};

// Every item its own non-zero byte (1 + i * 37 mod 255: distinct for i < 255, fits a byte); every 3rd item equipped by
// one of the 25 rows' characters (12 official, 13 declared), every 5th with mastery for two of them.
State MakeState(const Pkg& p) {
  std::vector<ids::Uuid> rows;
  for (u32 c : kOfficialChars) rows.push_back(ids::OfficialUuid(Kind::Character, c));
  for (const ids::Uuid& c : p.chars) rows.push_back(c);
  State s;
  const size_t n = p.d.items.size();
  for (size_t i = 0; i < n; ++i) {
    const ids::Uuid& u = p.d.items[i].uuid;
    s.count[u] = u32(1 + (i * 37) % 255);
    if (i % 3 == 0) {
      const size_t k = i / 3;
      s.equip[{rows[k % rows.size()], u32((k / rows.size()) % 15)}] = u;
    }
    if (i % 5 == 0) {
      s.mast[{rows[(i / 5) % rows.size()], u}] = u32(100 + 3 * i);
      s.mast[{rows[(i / 5 + 7) % rows.size()], u}] = u32(5000 + i);
    }
  }
  return s;
}

constexpr u32 kOfficialItem = 0x40;

// The state into the model, at the table's numbers and the roster's run ids.
void Apply(const State& s, const ids::Table& t, const Pkg& p, const std::set<ids::Uuid>& off) {
  Fresh();
  savefile::AfterReset(g_base, kModel);
  BuildRoster(p, off);
  ZeroBlocks();
  SetByte(kOfficialItem, 2);
  for (u32 c : kOfficialChars) SetRowEq(c, 14, kOfficialItem);
  for (const auto& [u, c] : s.count) {
    u32 id = 0;
    if (!t.IndexOf(Kind::Item, u, &id)) continue;
    CHECK(id < items::kStockIdEnd || items::IsExt(id));
    SetByte(id, u8(c));
  }
  for (const auto& [k, iu] : s.equip) {
    u32 ch = 0, id = 0;
    if (chars::Global().Lookup(k.first, &ch) && t.IndexOf(Kind::Item, iu, &id)) SetRowEq(ch, k.second, id);
  }
  for (const auto& [k, pts] : s.mast) {
    u32 ch = 0, id = 0;
    if (chars::Global().Lookup(k.first, &ch) && t.IndexOf(Kind::Item, k.second, &id)) mastery::Set(kModel, ch, id, pts);
  }
}

struct Seen {
  State st;
  std::vector<std::string> strays;  // a byte, word or mastery entry at a number or row the table gives no item
};
std::string Short(const ids::Uuid& u) { return ids::Format(u).substr(0, 8); }

// The model read back through the table `t` and the roster (the numbering the reader means).
Seen Extract(const Pkg& p, const ids::Table& t) {
  Seen r;
  char buf[112];
  for (const ids::Declared& d : p.d.items) {
    u32 id = 0;
    if (t.IndexOf(Kind::Item, d.uuid, &id) && Byte(id)) r.st.count[d.uuid] = Byte(id);
  }
  for (u32 id = 1; id < items::kStockIdEnd; ++id) {
    if (ids::IsOfficial(Kind::Item, id) || !Byte(id) || t.UuidOf(Kind::Item, id, nullptr)) continue;
    std::snprintf(buf, sizeof buf, "byte %u at number %u: no item there", Byte(id), id);
    r.strays.push_back(buf);
  }
  for (const auto& [id, b] : inv::Snapshot(kModel))
    if (!t.UuidOf(Kind::Item, id, nullptr)) {
      std::snprintf(buf, sizeof buf, "byte %u at extension number %u: no item there", b, id);
      r.strays.push_back(buf);
    }
  r.st.official_ok = Byte(kOfficialItem) == 2;
  u32 official_words = 0;
  // the rows: ids 1-16 (stock rows) and every run id of a declared character (its block while installed)
  std::vector<std::pair<u32, ids::Uuid>> rows;
  for (u32 c = 1; c <= 16; ++c) {
    ids::Uuid cu;
    const bool has = chars::IsOfficialId(c);
    if (has) cu = ids::OfficialUuid(Kind::Character, c);
    rows.push_back({c, has ? cu : ids::Uuid{}});
  }
  for (const auto& [u, run] : g_runs) rows.push_back({run, u});
  for (const auto& [run, cu] : rows) {
    const bool has_char = !cu.IsNil() && (run <= 16 || chars::Global().Installed(cu));
    if (run > 16 && !chars::RowBlock(run)) continue;  // (no block: the character is not in the table)
    for (u32 s = 0; s < is::kEquipSlots; ++s) {
      const u32 w = RowEq(run, s);
      if (!w) continue;
      ids::Uuid iu;
      if (ids::IsOfficial(Kind::Item, w)) {
        if (s == 14 && w == kOfficialItem && has_char && run <= 16) {
          ++official_words;
          continue;
        }
        r.st.official_ok = false;
      } else if (!t.UuidOf(Kind::Item, w, &iu) || !has_char) {
        std::snprintf(buf, sizeof buf, "row %x slot %u holds %u: no %s there", run, s, w, has_char ? "item" : "character");
        r.strays.push_back(buf);
      } else {
        r.st.equip[{cu, s}] = iu;
      }
    }
  }
  if (official_words != 12) r.st.official_ok = false;
  for (const mastery::Entry& e : mastery::Snapshot(kModel)) {
    ids::Uuid cu, iu;
    const bool got_char = e.character <= 16 ? t.UuidOf(Kind::Character, e.character, &cu)
                                            : chars::Global().UuidOfRun(e.character, &cu);
    if (!got_char || !t.UuidOf(Kind::Item, e.id, &iu)) {
      std::snprintf(buf, sizeof buf, "mastery %u of character %x item %u: no such one", e.points, e.character, e.id);
      r.strays.push_back(buf);
    } else {
      r.st.mast[{cu, iu}] = e.points;
    }
  }
  return r;
}

// What the full state must be after a load under `t` with the characters of `off` missing: what is installed there.
// `stock_only`: the file has only the stock block and OHMT (no OHIT / OHEQ / OHCR): the counts of items numbered in the
// stock block (< 8331) by the writing table and the official characters' equipped words (extension ids included: OHMT
// names them); no mastery, no extension count, nothing of the declared characters (their rows are not in the stock block).
State Expected(const State& full, const ids::Table& t, bool stock_only, const std::map<ids::Uuid, u32>& writer, const Pkg& p,
               const std::set<ids::Uuid>& off) {
  State e;
  for (const auto& [u, c] : full.count)
    if (t.IndexOf(Kind::Item, u, nullptr) && (!stock_only || writer.at(u) < items::kStockIdEnd)) e.count[u] = c;
  auto has_char = [&](const ids::Uuid& cu) { return CharOn(p, off, cu) && (!stock_only || IsOfficialChar(cu)); };
  for (const auto& [k, iu] : full.equip)
    if (has_char(k.first) && t.IndexOf(Kind::Item, iu, nullptr)) e.equip[k] = iu;
  if (!stock_only)
    for (const auto& [k, pts] : full.mast)
      if (has_char(k.first) && t.IndexOf(Kind::Item, k.second, nullptr)) e.mast[k] = pts;
  return e;
}

// How many entries differ (and the first few, printed).
int Diff(const char* what, const State& e, const State& a, const std::vector<std::string>& strays) {
  int n = 0;
  auto show = [&](const std::string& s) {
    if (++n <= 4) std::printf("  %s: %s\n", what, s.c_str());
  };
  for (const auto& [u, c] : e.count) {
    auto it = a.count.find(u);
    if (it == a.count.end() || it->second != c)
      show("count of " + Short(u) + " expected " + std::to_string(c) + " got " + (it == a.count.end() ? "none" : std::to_string(it->second)));
  }
  for (const auto& [u, c] : a.count)
    if (!e.count.count(u)) show("count of " + Short(u) + " is " + std::to_string(c) + ", expected none");
  for (const auto& [k, iu] : e.equip) {
    auto it = a.equip.find(k);
    if (it == a.equip.end() || it->second != iu) show("equip " + Short(k.first) + "/" + std::to_string(k.second) + " expected " + Short(iu));
  }
  for (const auto& [k, iu] : a.equip)
    if (!e.equip.count(k)) show("equip " + Short(k.first) + "/" + std::to_string(k.second) + " is " + Short(iu) + ", expected none");
  for (const auto& [k, pts] : e.mast) {
    auto it = a.mast.find(k);
    if (it == a.mast.end() || it->second != pts) show("mastery " + Short(k.first) + "/" + Short(k.second) + " expected " + std::to_string(pts));
  }
  for (const auto& [k, pts] : a.mast)
    if (!e.mast.count(k)) show("mastery " + Short(k.first) + "/" + Short(k.second) + " is " + std::to_string(pts) + ", expected none");
  if (!a.official_ok) show("an official item's byte or equipped word changed");
  for (const std::string& s : strays) show(s);
  return n;
}

// the 129 numbers that mean one item in `a` and another in `b`
std::vector<u32> Clashes(const Spec& a, const Spec& b) {
  std::map<u32, ids::Uuid> by_a;
  for (const auto& [u, n] : Numbers(a)) by_a[n] = u;
  std::vector<u32> c;
  for (const auto& [u, n] : Numbers(b)) {
    auto it = by_a.find(n);
    if (it != by_a.end() && it->second != u) c.push_back(n);
  }
  return c;
}

// what the comparisons covered (printed at the end)
size_t g_cmp_counts = 0, g_cmp_equips = 0, g_cmp_mast = 0, g_cmp_loads = 0, g_cmp_clash = 0, g_cmp_mod_equips = 0,
       g_cmp_mod_mast = 0;

struct Proof {
  State full;
  Spec so, sn;  // the old and the new full tables
  std::vector<u32> clash;
};

// Writes `full` under `w` and returns the file; optionally keeps only the stock block and OHMT.
std::vector<u8> WriteSave(PPCContext& ctx, Proof& P, const Spec& w, bool stock_only) {
  const auto tw = MakeTable(w);
  ids::Publish(tw);
  SetRowHooks();
  Apply(P.full, *tw, *w.pkg, w.off);
  std::vector<u8> f = Write(ctx);
  savefile::Area a;
  CHECK(AreaOf(f, &a));
  CHECK(Find(a, "OHMT") && Find(a, "OHIT") && Find(a, "OHEQ") && Find(a, "OHCR"));
  if (const savefile::Chunk* ohit = Find(a, "OHIT")) {
    size_t entries = 0;
    for (size_t i = 0; i < ohit->data.size(); i += is::kOhitHead + size_t(ohit->data[i + 20]) * is::kMasteryEntry) ++entries;
    CHECK(entries == P.full.count.size());  // all 178 items, owned and distinct
  }
  if (stock_only) {
    a.chunks.erase(std::remove_if(a.chunks.begin(), a.chunks.end(),
                                  [](const savefile::Chunk& c) {
                                    return c.tag == savefile::Tag("OHIT") || c.tag == savefile::Tag("OHEQ") ||
                                           c.tag == savefile::Tag("OHCR");
                                  }),
                   a.chunks.end());
    f = WithArea(f, a);
  }
  return f;
}

// Loads `f` under `load_as` (the table and characters the game runs on; it differs from `r` only in the mutation) and
// compares with what `r` should show. Returns the number of differences.
int LoadAndCompare(PPCContext& ctx, Proof& P, const std::vector<u8>& f, const Spec& w, const Spec& r, const Spec& load_as,
                   bool stock_only, const char* what) {
  const auto tl = MakeTable(load_as);
  const auto tr = MakeTable(r);
  ids::Publish(tl);
  SetRowHooks();
  BuildRoster(*r.pkg, load_as.off);
  ZeroBlocks();
  Load(ctx, f);
  CHECK(!savefile::Refused());
  ids::Publish(tr);  // (read back through the true numbering)
  const Seen got = Extract(*r.pkg, *tr);
  const State want = Expected(P.full, *tr, stock_only, Numbers(w), *r.pkg, r.off);
  if (!load_as.swap) {
    ++g_cmp_loads;
    g_cmp_counts += want.count.size();
    g_cmp_equips += want.equip.size();
    g_cmp_mast += want.mast.size();
    for (const auto& [k, iu] : want.equip) g_cmp_mod_equips += !IsOfficialChar(k.first);
    for (const auto& [k, pts] : want.mast) g_cmp_mod_mast += !IsOfficialChar(k.first);
  }
  return Diff(what, want, got.st, got.strays);
}

// the clashing numbers, explicitly: each holds the count of the item the reader's table puts there (none when the save
// has none of it), and never the count of the item the writer's table put there
void CheckClashes(Proof& P, const Spec& w, const Spec& r, bool stock_only) {
  const auto tw = MakeTable(w);
  const auto tr = MakeTable(r);
  const std::map<ids::Uuid, u32> wn = Numbers(w);
  int bad = 0;
  for (u32 n : P.clash) {
    ids::Uuid ur, uw;
    CHECK(tr->UuidOf(Kind::Item, n, &ur) && tw->UuidOf(Kind::Item, n, &uw) && ur != uw);
    ++g_cmp_clash;
    const u32 want = (!stock_only || wn.at(ur) < items::kStockIdEnd) && P.full.count.count(ur) ? P.full.count.at(ur) : 0;
    const u32 other = P.full.count.at(uw);
    if (Byte(n) != want || Byte(n) == other) {
      if (++bad <= 4) std::printf("  clash number %u: byte %u, expected %u (the other item's is %u)\n", n, Byte(n), want, other);
    }
  }
  CHECK(bad == 0);
}

void SetupProof(Proof& P, const Pkg& po, const Pkg& pn) {
  P.full = MakeState(po);
  P.so.pkg = &po;
  P.sn.pkg = &pn;
  P.clash = Clashes(P.so, P.sn);
}

// 1-3 (and 5 with stock_only): old -> new and new -> old, each with the clashing numbers checked, and the same load
// again with two UUIDs swapped in the reader's table (the mutation: the comparison must find it)
void TestFormat2Swap(const Pkg& po, const Pkg& pn, bool stock_only) {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Proof P;
  SetupProof(P, po, pn);
  const std::string tag = stock_only ? "stock+OHMT" : "OHIT/OHEQ/OHCR";
  if (!stock_only) {
    // the inputs are what the tools side described
    CHECK(P.clash.size() == 129);
    CHECK(std::find(P.clash.begin(), P.clash.end(), 200u) != P.clash.end());
    const auto no = Numbers(P.so), nn = Numbers(P.sn);
    ids::Uuid a200, b200;
    CHECK(ids::Parse("7d47b930-42c2-5981-aafe-91fef5f2b8f6", &a200) && ids::Parse("36e442ee-6aea-5806-924e-4c8e3de17329", &b200));
    CHECK(no.at(a200) == 200 && nn.at(a200) == 198 && nn.at(b200) == 200 && no.at(b200) == 215);
    size_t ext_o = 0, ext_n = 0;
    for (const auto& [u, n] : no) ext_o += items::IsExt(n);
    for (const auto& [u, n] : nn) ext_n += items::IsExt(n);
    CHECK(ext_o == 20 && ext_n == 40 && no.size() == 178 && nn.size() == 178);
    CHECK(po.chars.size() == 13 && pn.chars.size() == 13);
    CHECK(std::set<ids::Uuid>(po.chars.begin(), po.chars.end()) == std::set<ids::Uuid>(pn.chars.begin(), pn.chars.end()));
    CHECK(P.full.count.size() == 178 && P.full.equip.size() == 60 && P.full.mast.size() == 72);
    std::set<u32> distinct;
    for (const auto& [u, c] : P.full.count) distinct.insert(c);
    CHECK(distinct.size() == 178 && *distinct.begin() >= 1 && *distinct.rbegin() <= 255);
    // mod characters do equip and have mastery in the state
    size_t me = 0, mm = 0;
    for (const auto& [k, iu] : P.full.equip) me += !IsOfficialChar(k.first);
    for (const auto& [k, pts] : P.full.mast) mm += !IsOfficialChar(k.first);
    CHECK(me > 20 && mm > 20);
  }
  // an item that is equipped, mastered and numbered differently: the pair the mutation swaps
  ids::Uuid sa = po.d.items[0].uuid, sb = po.d.items[15].uuid;
  struct Dir {
    const Spec* w;
    const Spec* r;
    const char* name;
  } dirs[] = {{&P.so, &P.sn, "old->new"}, {&P.sn, &P.so, "new->old"}, {&P.so, &P.so, "old->old"}, {&P.sn, &P.sn, "new->new"}};
  for (const Dir& d : dirs) {
    const std::vector<u8> f = WriteSave(ctx, P, *d.w, stock_only);
    const std::string what = std::string(d.name) + " " + tag;
    const int diff = LoadAndCompare(ctx, P, f, *d.w, *d.r, *d.r, stock_only, what.c_str());
    if (diff) std::printf("%s: %d difference(s)\n", what.c_str(), diff);
    CHECK(diff == 0);
    if (!stock_only) CHECK(is::DormantItems() == 0 && is::DormantEquips() == 0);
    if (d.w != d.r) CheckClashes(P, *d.w, *d.r, stock_only);
    // the same, the game running on a table with two items' numbers exchanged: the comparison must find that
    Spec swapped = *d.r;
    swapped.swap = true;
    swapped.swap_a = sa;
    swapped.swap_b = sb;
    const int mutated = LoadAndCompare(ctx, P, f, *d.w, *d.r, swapped, stock_only, "mutation (expected)");
    std::printf("%s %s: the swapped table gives %d difference(s) (must be > 0)\n", d.name, tag.c_str(), mutated);
    CHECK(mutated > 0);
  }
}

// The same loads in a session of its own, where every declared character has another run id than when the save was
// written (two starts with other mods, or two PCs): its equipped words and mastery follow its UUID
void TestFormat2OtherRunIds(const Pkg& po, const Pkg& pn) {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Proof P;
  SetupProof(P, po, pn);
  struct Dir {
    const Spec* w;
    const Spec* r;
    const char* name;
  } dirs[] = {{&P.so, &P.sn, "old->new"}, {&P.sn, &P.so, "new->old"}, {&P.so, &P.so, "old->old"}};
  for (const Dir& d : dirs) {
    for (size_t first : {size_t{1}, size_t{6}}) {
      NewSession(0);
      const std::vector<u8> f = WriteSave(ctx, P, *d.w, false);
      const std::map<ids::Uuid, u32> before = g_runs;
      NewSession(first);
      const std::string what = std::string(d.name) + " other run ids";
      const int diff = LoadAndCompare(ctx, P, f, *d.w, *d.r, *d.r, false, what.c_str());
      if (diff) std::printf("%s: %d difference(s)\n", what.c_str(), diff);
      CHECK(diff == 0);
      CHECK(before.size() == 13 && g_runs.size() == 13);
      for (const auto& [u, run] : before) CHECK(g_runs.at(u) != run);
    }
  }
  NewSession(0);
}

// 4: one owner's entries left out of the reader's table (its mod is off: its items and its character): nothing of it
// anywhere, the others right, and back, with equipped items and mastery, after a write and a load with the full table
void TestFormat2ModOff(const Pkg& po, const Pkg& pn) {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Proof P;
  SetupProof(P, po, pn);
  struct Dir {
    const Spec* w;
    const Spec* r;
    const char* name;
  } dirs[] = {{&P.so, &P.sn, "old->new"}, {&P.sn, &P.so, "new->old"}};
  size_t chars_off = 0, rows_kept = 0;
  for (const ids::Uuid& owner : po.owners) {
    for (const Dir& d : dirs) {
      Spec off = *d.r;
      off.off.insert(owner);
      const std::vector<u8> f = WriteSave(ctx, P, *d.w, false);
      const std::string what = "off " + Short(owner) + " " + d.name;
      const auto toff = MakeTable(off);
      size_t items_off = 0, equips_kept = 0;
      for (const ids::Declared& it : d.r->pkg->d.items) items_off += ids::OwnerOf(d.r->pkg->d, it) == owner;
      // the official characters' unplaced words are OHEQ's kept entries
      for (const auto& [k, iu] : P.full.equip)
        equips_kept += IsOfficialChar(k.first) && !toff->IndexOf(Kind::Item, iu, nullptr);
      const int diff = LoadAndCompare(ctx, P, f, *d.w, off, off, false, what.c_str());
      if (diff) std::printf("%s: %d difference(s)\n", what.c_str(), diff);
      CHECK(diff == 0);
      CHECK(items_off >= 5);
      CHECK(is::DormantItems() == items_off);
      CHECK(is::DormantEquips() == equips_kept);
      // the declared characters' rows (OHCR): an installed one holds back the words and mastery of items not installed,
      // one that is off keeps its whole entry
      for (const ids::Uuid& cu : po.chars) {
        size_t eq = 0, ms = 0;
        const bool on = CharOn(*d.r->pkg, off.off, cu);
        for (const auto& [k, iu] : P.full.equip)
          eq += k.first == cu && (!on || !toff->IndexOf(Kind::Item, iu, nullptr));
        for (const auto& [k, pts] : P.full.mast)
          ms += k.first == cu && (!on || !toff->IndexOf(Kind::Item, k.second, nullptr));
        chars::rows::Entry e;
        const bool has = chars::rows::Global().Get(cu, &e);
        CHECK(has || (eq == 0 && ms == 0));
        CHECK(!has || (e.equips.size() == eq && e.mastery.size() == ms));
        if (!on) {
          ++chars_off;
          rows_kept += eq;
        }
      }
      // nothing of that mod at any number: no item of it in the table, so a byte, word or mastery entry anywhere would be
      // a stray (Extract); and the table has no entry of it
      for (const ids::Declared& it : d.r->pkg->d.items)
        if (ids::OwnerOf(d.r->pkg->d, it) == owner) CHECK(!toff->IndexOf(Kind::Item, it.uuid, nullptr));
      // write with the mod off, load with the mods on again (the full table of either numbering)
      const std::vector<u8> f2 = Write(ctx);
      for (const Spec* back : {d.r, d.w}) {
        const std::string w2 = what + " back to " + (back == &P.so ? "old" : "new");
        const int diff2 = LoadAndCompare(ctx, P, f2, off, *back, *back, false, w2.c_str());
        if (diff2) std::printf("%s: %d difference(s)\n", w2.c_str(), diff2);
        CHECK(diff2 == 0);
        CHECK(is::DormantItems() == 0 && is::DormantEquips() == 0);
        // the whole state is back: all 178 counts, 60 equipped words, 72 mastery entries
        const Seen all = Extract(*back->pkg, *MakeTable(*back));
        CHECK(all.st.count.size() == 178 && all.st.equip.size() == 60 && all.st.mast.size() == 72 && all.strays.empty());
        for (const ids::Uuid& cu : po.chars) {
          chars::rows::Entry e;
          CHECK(!chars::rows::Global().Get(cu, &e) || (e.equips.empty() && e.mastery.empty()));
        }
      }
    }
  }
  CHECK(chars_off == 13 * 2);  // each declared character was off in exactly one owner's run per direction
  std::printf("mod off: %zu owners x 2 directions; %zu equipped words of off characters kept in OHCR\n", po.owners.size(), rows_kept);
}

// ---- the clean-up of the worn slots at a stage's entry: the game's own function (items_walks.cpp), with its calls faked ----
std::set<u32> g_no_row;  // item ids whose table is not in the game
u32 g_entry_slots = 0;   // slots the clean-up emptied

}  // namespace

namespace hod::items::walks {
static u8 InvLoad(u8* base, u32 addr, u32 id) {
  return items::IsExt(id) ? inv::Get(addr - inv::kInvOffset - id, id) : base[addr];
}
}  // namespace hod::items::walks
extern "C" {
REX_FUNC(__savegprlr_22) { (void)ctx; (void)base; }
REX_FUNC(__restgprlr_22) { (void)ctx; (void)base; }
// an item's row (its place in its kind's table; below 0: none)
REX_FUNC(sub_823C8C40) {
  (void)base;
  ctx.r3.s64 = ctx.r3.u32 == 0 || g_no_row.count(ctx.r3.u32) ? -1 : 1;
}
// the character's place in the table, and a fixed slot's default (none here: the table's global is null)
REX_FUNC(sub_8245C6E8) { (void)base; ctx.r3.u64 = 0; }
REX_FUNC(sub_822248A8) { (void)base; ctx.r3.u64 = 0; }
// (model, character, slot): the slot emptied; a hand holds the bare hand then
REX_FUNC(sub_82224C80) {
  if (Get32(chars::RowEA(base, ctx.r3.u32 + is::kEquipOffset + (ctx.r4.u32 - 1) * is::kEquipRow + ctx.r5.u32 * 4, chars::kRowEquip))) ++g_entry_slots;
  *reinterpret_cast<u32*>(base + chars::RowEA(base, ctx.r3.u32 + is::kEquipOffset + (ctx.r4.u32 - 1) * is::kEquipRow + ctx.r5.u32 * 4, chars::kRowEquip)) =
      __builtin_bswap32(ctx.r5.u32 < chars::rows::kHands ? chars::rows::kBareHand : 0u);
}
}
#include "stageentry_ports.inc"

namespace {

// Every character enters a stage: the official ones and the declared ones that are installed.
void StageEntry(PPCContext& ctx) {
  std::vector<u32> who(std::begin(kOfficialChars), std::end(kOfficialChars));
  for (const auto& [u, run] : g_runs)
    if (chars::Global().Installed(u) && chars::RowBlock(run)) who.push_back(run);
  for (u32 c : who) {
    g_base[chars::RowEA(g_base, kModel + 0x2628 + c - 1, chars::kRowInit)] = 1;  // (played before: not the first start's equipment)
    ctx.r1.u64 = kStack;
    ctx.r3.u64 = kModel;
    ctx.r4.u64 = c;
    port_sub_82224DD0(ctx, g_base);
  }
}

// The game's own things the characters here wear, owned: the item in slot 14 and the bare hand.
void OwnOfficials() {
  SetByte(kOfficialItem, 0x12);
  SetByte(chars::rows::kBareHand, 0x13);
}

// A mod whose tables are not in the game although its items have their numbers (a start without the Mod Loader): what was
// worn is emptied at the stage's entry, and is worn again in the next session with the tables.
void TestRowlessKept(const Pkg& p) {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Proof P;
  SetupProof(P, p, p);
  for (auto& [u, c] : P.full.count) c |= 0x10;  // (at least one copy: the clean-up also empties what is not owned)
  const std::vector<u8> f = WriteSave(ctx, P, P.so, false);
  size_t emptied = 0;
  for (const ids::Uuid& owner : p.owners) {
    const auto t = MakeTable(P.so);
    CHECK(LoadAndCompare(ctx, P, f, P.so, P.so, P.so, false, "rowless") == 0);
    ids::Publish(t);
    g_no_row.clear();
    for (const auto& [u, n] : Numbers(P.so))
      for (const ids::Declared& d : p.d.items)
        if (d.uuid == u && ids::OwnerOf(p.d, d) == owner) g_no_row.insert(n);
    g_entry_slots = 0;
    OwnOfficials();
    StageEntry(ctx);
    emptied += g_entry_slots;
    const Seen now = Extract(p, *t);
    for (const auto& [k, iu] : now.st.equip) CHECK(!g_no_row.count(Numbers(P.so).at(iu)));
    StageEntry(ctx);  // (a second stage: nothing more)
    std::vector<u8> f2 = Write(ctx);
    g_no_row.clear();
    f2[inv::kInvOffset + kOfficialItem] = 2;  // (as LoadAndCompare wants it)
    CHECK(LoadAndCompare(ctx, P, f2, P.so, P.so, P.so, false, "rowless, the tables back") == 0);
  }
  CHECK(emptied > 40);
  std::printf("a stage without a mod's tables: %zu worn slots emptied, all worn again with the tables\n", emptied);
}

// ---- a save file through the game's own load and write (HoD Tools' tools/modloader/test_modswap.py) ----
// test_items_save --make IDS OUT            a save with every item of IDS (an openhod_ids.json) owned, some worn and
//                                           mastered, and every declared character's row fields filled
// test_items_save --play IDS IN OUT [OFF..] IN loaded in a session with the numbers of IDS and written to OUT. OFF: the
//                                           UUIDs of mods that are off
//   An OFF as "record:PATH": an old save is read by the numbers.json there, as the game does (PATH empty: there is none).
//   An OFF as "norow:UUID": the mod's items have their numbers, but its tables are not in the game, and every character enters
//   a stage before the write (the state printed is the one after it).
// Both print what the player has then, by UUID: "count ITEM n", "equip CHAR slot ITEM", "mastery CHAR ITEM n",
// "row CHAR hex" (its 290 bytes after the equipped words), "kept ITEMS EQUIPS" and "stray ..." (a number that is no item).
bool ReadBytes(const char* path, std::vector<u8>* out) {
  std::FILE* f = std::fopen(path, "rb");
  if (!f) return false;
  u8 b[4096];
  for (size_t n; (n = std::fread(b, 1, sizeof b, f)) > 0;) out->insert(out->end(), b, b + n);
  std::fclose(f);
  return out->size() >= savefile::kStockSize;
}
bool WriteBytes(const char* path, const std::vector<u8>& d) {
  std::FILE* f = std::fopen(path, "wb");
  if (!f) return false;
  const bool ok = std::fwrite(d.data(), 1, d.size(), f) == d.size();
  return std::fclose(f) == 0 && ok;
}
int SaveCommand(int argc, char** argv) {
  const bool make = std::strcmp(argv[1], "--make") == 0;
  Pkg p;
  std::vector<u8> in;
  if (argc < (make ? 4 : 5) || !ReadPkg(argv[2], &p) || (!make && !ReadBytes(argv[3], &in))) {
    std::printf("error the arguments or files can't be read\n");
    return 2;
  }
  Spec s;
  s.pkg = &p;
  for (int i = make ? argc : 5; i < argc; ++i) {
    ids::Uuid u;
    if (std::strncmp(argv[i], "record:", 7) == 0) {
      const std::filesystem::path numbers = argv[i] + 7, listed = numbers.parent_path() / "characters.json";
      const auto text = [](const std::filesystem::path& p) {
        std::ifstream f(p, std::ios::binary);
        return std::string(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
      };
      g_record = text(numbers);
      g_listed = text(listed);
      std::error_code a, b;
      const auto t1 = std::filesystem::last_write_time(listed, a), t2 = std::filesystem::last_write_time(numbers, b);
      g_listed_newer = !a && !b && t1 > t2;
      OldSaves(true);
      continue;
    }
    const bool no_row = std::strncmp(argv[i], "norow:", 6) == 0;
    if (!ids::Parse(argv[i] + (no_row ? 6 : 0), &u)) return 2;
    if (!no_row) {
      s.off.insert(u);
      continue;
    }
    for (const auto& [iu, n] : Numbers(s))
      for (const ids::Declared& d : p.d.items)
        if (d.uuid == iu && ids::OwnerOf(p.d, d) == u) g_no_row.insert(n);
  }
  PPCContext ctx = gen_harness::NewContext(kStack);
  const auto t = MakeTable(s);
  ids::Publish(t);
  SetRowHooks();
  NewSession(p.chars.empty() ? 0 : std::hash<std::string>{}(argv[make ? 3 : 4]) % p.chars.size());
  if (make) {
    State st = MakeState(p);
    for (auto& [u, c] : st.count) c |= 0x10;  // (at least one copy: what is worn is owned)
    Apply(st, *t, p, s.off);
    for (const auto& [u, run] : g_runs)
      for (u32 i = chars::rows::kEquipWords * 4; i < chars::rows::kRowBytes; ++i)
        g_base[chars::RowBlock(run) + i] = u8(1 + (i * 7 + u.b[15]) % 250);
  } else {
    BuildRoster(p, s.off);
    ZeroBlocks();
    Load(ctx, in);
    if (savefile::Refused()) {
      std::printf("error the game refuses this save (%s)\n", savefile::RefusedWhy().c_str());
      return 3;
    }
  }
  if (!g_no_row.empty()) {
    OwnOfficials();
    StageEntry(ctx);
  }
  const Seen got = Extract(p, *t);
  for (const auto& [u, n] : got.st.count) std::printf("count %s %u\n", ids::Format(u).c_str(), n);
  for (const auto& [k, iu] : got.st.equip) std::printf("equip %s %u %s\n", ids::Format(k.first).c_str(), k.second, ids::Format(iu).c_str());
  for (const auto& [k, n] : got.st.mast) std::printf("mastery %s %s %u\n", ids::Format(k.first).c_str(), ids::Format(k.second).c_str(), n);
  for (const auto& [u, run] : g_runs) {
    u8 row[chars::rows::kRowBytes];
    if (!chars::Global().Installed(u) || !chars::rows::Read(g_base, kModel, run, row)) continue;
    std::printf("row %s ", ids::Format(u).c_str());
    for (u32 i = chars::rows::kEquipWords * 4; i < chars::rows::kRowBytes; ++i) std::printf("%02x", row[i]);
    std::printf("\n");
  }
  std::printf("kept %zu %zu\n", is::DormantItems(), is::DormantEquips());
  for (const std::string& x : got.strays) std::printf("stray %s\n", x.c_str());
  if (!WriteBytes(argv[make ? 3 : 4], Write(ctx))) return 2;
  return g_fail ? 1 : 0;
}

}  // namespace

int main(int argc, char** argv) {
  gen_harness::GuestMem mem;
  g_base = mem.base();
  mem.Map(0x82930000, 0x10000);
  mem.Map(0x821F0000, 0x10000);   // the save file's name
  mem.Map(0x8291D000, 0x1000);    // the character table's global (chars/current.h)
  mem.Map(0x70000000, 0x110000);  // the stack for the fake file calls
  OldSaves(false);  // (on where a test asks for it)
  if (argc > 1 && std::strncmp(argv[1], "--", 2) == 0) return SaveCommand(argc, argv);
  TestRoundTripAndRenumber();
  TestModOffOn();
  TestBareHandAndTake();
  TestStaleAndNoUuidCharacter();
  TestNothingCleared();
  TestV1AndKept();
  TestMalformed();
  TestEmpty();
  TestOhmtLegacy();
  TestOhmtUnnamedAndMoves();
  TestMastery();
  TestOldSave();
  TestOhcrStandsForOheq();
  // format 2 mods: the save proof; argv[1], argv[2]: the old and the new openhod_ids.json (run_tests.cmd passes them)
  Pkg po, pn;
  if (argc < 3 || !ReadPkg(argv[1], &po) || !ReadPkg(argv[2], &pn) || po.chars.size() != 13) {
    std::printf("test_items_save: needs the two openhod_ids.json files (old, new) as arguments, and they must read clean\n");
    return 1;
  }
  TestFormat2Swap(po, pn, false);
  TestFormat2Swap(po, pn, true);
  TestFormat2ModOff(po, pn);
  TestFormat2OtherRunIds(po, pn);
  TestRowlessKept(pn);
  std::printf("format 2 save proof: %zu loads compared, %zu counts, %zu equipped words (%zu of declared characters), %zu mastery entries "
              "(%zu of declared characters), %zu clashing-number checks\n",
              g_cmp_loads, g_cmp_counts, g_cmp_equips, g_cmp_mod_equips, g_cmp_mast, g_cmp_mod_mast, g_cmp_clash);
  if (g_fail) {
    std::printf("test_items_save: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_items_save: PASS\n");
  return 0;
}
