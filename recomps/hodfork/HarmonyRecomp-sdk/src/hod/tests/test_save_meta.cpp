// openhod: the save's meta chunk OHMT, offline (OPENHOD_UUID_CONTENT.md §4.2-4.3; src/hod/ports/save_meta.cpp).
//
// The codec (a round trip; short data, a count that doesn't fit, an unknown kind and trailing bytes refused; the same
// number twice keeps the first); through the save's extension area (savefile.h) with fake guest ReadFile / WriteFile:
// the writer (skipped with no non-official entry; an area holding OHMT alone is not written), the early read before
// the Loaded hooks (Numbered and OldUuid there; forgotten at a stock load, an area without OHMT, a reset and a
// refusal; a malformed OHMT refuses the save), and the last chapter / selected character put back at this run's
// numbers when their UUIDs resolve, the stock byte kept when not. Step 7 per module is in test_items_save,
// test_chapters and test_bestiary_save.
#include "gen_harness.h"

#include <algorithm>
#include <cstring>
#include <map>
#include <string>
#include <memory>
#include <vector>

#include "../chars/current.h"
#include "../ids/registry.h"
#include "../ports/save_meta.h"
#include "../ports/savefile.h"

using namespace hod;
namespace sm = hod::savemeta;
using ids::Kind;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

u8* g_base = nullptr;

constexpr u32 kModel = 0x829345A0;  // game state 0x82933588 + 4120
constexpr u32 kStack = 0x70100000;
constexpr u32 kHandle = 0x1234;

std::vector<u8> g_file;
size_t g_pos = 0;
u32 g_short = 0;  // bytes a full disk leaves out of each write, called done

void Put32(u32 a, u32 v) { *reinterpret_cast<u32*>(g_base + a) = __builtin_bswap32(v); }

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
  const u32 n = ctx.r5.u32 - std::min(ctx.r5.u32, g_short);
  g_file.insert(g_file.end(), base + ctx.r4.u32, base + ctx.r4.u32 + n);
  Put32(ctx.r6.u32, n);
  ctx.r3.u64 = 1;
}

namespace {

ids::Uuid U(u8 k) {
  ids::Uuid u{};
  u.b[0] = 0x22;
  u.b[6] = 0x50;
  u.b[8] = 0x80;
  u.b[15] = k;
  return u;
}

// another module's chunk (optional), so the area is written; its Loaded hook records what OHMT's early read gave it
bool g_other = true;
int g_loaded_numbered = -1;
bool g_loaded_old = false;
ids::Uuid g_loaded_uuid;
bool OtherRead(const savefile::Chunk&, uint8_t*) { return true; }
bool OtherWrite(savefile::Chunk* out, uint8_t*) {
  out->data = {7};
  return g_other;
}
void OtherLoaded(bool, uint8_t*) {
  g_loaded_numbered = sm::Numbered();
  g_loaded_old = sm::OldUuid(Kind::Item, 0xD0, &g_loaded_uuid);
}

struct Ent {
  Kind k;
  u32 n;
  ids::Uuid u;
};
void Publish(std::initializer_list<Ent> m) {
  auto t = std::make_shared<ids::Table>();
  t->Insert(Kind::Character, 1, ids::OfficialUuid(Kind::Character, 1), true, false, "test");
  t->Insert(Kind::Chapter, 3, ids::OfficialUuid(Kind::Chapter, 3), true, false, "test");
  for (const Ent& e : m) t->Insert(e.k, e.n, e.u, false, false, "test");
  ids::Publish(t);
}

void ZeroModel() { std::memset(g_base + kModel, 0, savefile::kStockSize); }

std::vector<u8> Write(PPCContext& ctx) {
  const u32 n = savefile::PrepareWrite(g_base, kModel);
  g_file.assign(g_base + kModel, g_base + kModel + savefile::kStockSize);
  ctx.r1.u64 = kStack;
  CHECK(savefile::WriteArea(ctx, g_base, kHandle));
  CHECK(g_file.size() == savefile::kStockSize + n);
  return g_file;
}

void Load(PPCContext& ctx, const std::vector<u8>& f) {
  g_file = f;
  std::memcpy(g_base + kModel, f.data(), savefile::kStockSize);
  g_pos = savefile::kStockSize;
  ctx.r1.u64 = kStack;
  g_loaded_numbered = -1;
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
std::vector<u8> WithArea(const std::vector<u8>& f, const savefile::Area& a) {
  std::vector<u8> o(f.begin(), f.begin() + savefile::kStockSize);
  const std::vector<u8> area = savefile::Serialize(a);
  o.insert(o.end(), area.begin(), area.end());
  return o;
}

void TestCodec() {
  sm::Meta m;
  m.stamp = "v0.6.0-hod.7";
  m.last_chapter = U(1);
  m.selected_character = U(2);
  m.table_hash = 0x0123456789ABCDEFull;
  m.numbers = {{Kind::Item, 0xD0, U(3)}, {Kind::Chapter, 14, U(4)}, {Kind::Enemy, 130, U(5)}};
  const std::vector<u8> d = sm::Encode(m);
  CHECK(d.size() == 2 + 12 + 32 + 8 + 4 + 3 * sm::kNumberBytes);
  CHECK(d[0] == 0 && d[1] == 12 && d[2 + 12 + 32] == 0x01 && d[2 + 12 + 32 + 7] == 0xEF);  // big-endian
  sm::Meta b;
  std::string why;
  CHECK(sm::Decode(d.data(), d.size(), &b, &why));
  CHECK(b.stamp == m.stamp && b.last_chapter == m.last_chapter && b.selected_character == m.selected_character);
  CHECK(b.table_hash == m.table_hash && b.numbers.size() == 3);
  CHECK(b.numbers[1].kind == Kind::Chapter && b.numbers[1].number == 14 && b.numbers[1].uuid == U(4));
  // refusals
  CHECK(!sm::Decode(d.data(), 1, &b, &why));
  CHECK(!sm::Decode(d.data(), 2 + 12 + 40, &b, &why));     // short of the fixed fields
  CHECK(!sm::Decode(d.data(), d.size() - 1, &b, &why));    // the count doesn't fit
  std::vector<u8> t = d;
  t.push_back(0);
  CHECK(!sm::Decode(t.data(), t.size(), &b, &why));        // trailing bytes
  t = d;
  t[2 + 12 + 32 + 8 + 4] = u8(ids::kKindCount);            // an unknown kind
  CHECK(!sm::Decode(t.data(), t.size(), &b, &why));
  t = d;
  t[2 + 12 + 32 + 8 + 3] = 0xFF;                           // a count far past the data
  CHECK(!sm::Decode(t.data(), t.size(), &b, &why));
  // the same (kind, number) twice: the first is kept
  m.numbers.push_back({Kind::Item, 0xD0, U(9)});
  const std::vector<u8> dup = sm::Encode(m);
  CHECK(sm::Decode(dup.data(), dup.size(), &b, &why) && b.numbers.size() == 3 && b.numbers[0].uuid == U(3));
  // a long stamp is cut to 255 bytes
  m.stamp.assign(300, 'x');
  const std::vector<u8> lng = sm::Encode(m);
  CHECK(sm::Decode(lng.data(), lng.size(), &b, &why) && b.stamp.size() == sm::kMaxStamp);
}

void TestWriteAndEarly() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  savefile::ResetForTest();
  ZeroModel();
  // no non-official entry: no OHMT
  Publish({});
  g_other = true;
  std::vector<u8> f = Write(ctx);
  savefile::Area a;
  CHECK(AreaOf(f, &a) && !Find(a, "OHMT"));
  // OHMT alone (no other chunk): the file stays a stock save
  Publish({{Kind::Item, 0xD0, U(3)}});
  g_other = false;
  f = Write(ctx);
  CHECK(f.size() == savefile::kStockSize);
  // with another chunk: OHMT first, required, version 1, this run's numbering
  g_other = true;
  g_base[kModel + sm::kLastChapter] = 3;
  g_base[kModel + sm::kSelectedCharacter] = 1;
  f = Write(ctx);
  CHECK(AreaOf(f, &a) && !a.chunks.empty() && a.chunks[0].tag == savefile::Tag("OHMT"));
  const savefile::Chunk* c = Find(a, "OHMT");
  CHECK(c && c->version == sm::kVersion && (c->flags & savefile::kFlagRequired));
  sm::Meta m;
  std::string why;
  CHECK(c && sm::Decode(c->data.data(), c->data.size(), &m, &why));
  CHECK(m.stamp == "dev" && m.table_hash == ids::TableHash());
  CHECK(m.last_chapter == ids::OfficialUuid(Kind::Chapter, 3));
  CHECK(m.selected_character == ids::OfficialUuid(Kind::Character, 1));
  CHECK(m.numbers.size() == 1 && m.numbers[0].kind == Kind::Item && m.numbers[0].number == 0xD0 &&
        m.numbers[0].uuid == U(3));

  // the load: the other module's Loaded hook already sees the numbering
  Publish({{Kind::Item, 0xD5, U(3)}});
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(g_loaded_numbered == 1 && g_loaded_old && g_loaded_uuid == U(3));
  CHECK(sm::Numbered());
  ids::Uuid u;
  CHECK(sm::OldUuid(Kind::Item, 0xD0, &u) && u == U(3));
  CHECK(!sm::OldUuid(Kind::Item, 0xD5, &u));
  CHECK(!sm::OldUuid(Kind::Chapter, 0xD0, &u));
  CHECK(sm::Numbers().size() == 1);

  // forgotten: a stock load, an area without OHMT, the game's reset
  Load(ctx, std::vector<u8>(f.begin(), f.begin() + savefile::kStockSize));
  CHECK(g_loaded_numbered == 0 && !sm::Numbered() && sm::Numbers().empty());
  Load(ctx, f);
  CHECK(sm::Numbered());
  savefile::Area no;
  CHECK(AreaOf(f, &no));
  no.chunks.erase(no.chunks.begin());
  Load(ctx, WithArea(f, no));
  CHECK(!savefile::Refused() && g_loaded_numbered == 0 && !sm::Numbered());
  Load(ctx, f);
  savefile::AfterReset(g_base, kModel);
  CHECK(!sm::Numbered());

  // a malformed OHMT refuses the save before any Loaded hook; the numbering is forgotten
  savefile::Area bad;
  CHECK(AreaOf(f, &bad));
  bad.chunks[0].data.push_back(0);
  savefile::ResetForTest();
  Load(ctx, WithArea(f, bad));
  CHECK(savefile::Refused() && g_loaded_numbered == -1 && !sm::Numbered());
  savefile::ResetForTest();
}

// last chapter and selected character: resolved this run -> this run's numbers; unresolved -> the stock byte stays
void TestLastChapterAndCharacter() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  savefile::ResetForTest();
  ZeroModel();
  Publish({{Kind::Chapter, 14, U(4)}, {Kind::Character, 13, U(6)}});
  g_other = true;
  g_base[kModel + sm::kLastChapter] = 14;
  g_base[kModel + sm::kSelectedCharacter] = 13;
  const std::vector<u8> f = Write(ctx);
  // the next run numbers the chapter 20 and the character 15
  Publish({{Kind::Chapter, 20, U(4)}, {Kind::Character, 15, U(6)}});
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(g_base[kModel + sm::kLastChapter] == 20);
  CHECK(g_base[kModel + sm::kSelectedCharacter] == 15);
  // neither installed: the stock bytes stay (the game falls back)
  Publish({{Kind::Item, 0xD0, U(3)}});
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(g_base[kModel + sm::kLastChapter] == 14);
  CHECK(g_base[kModel + sm::kSelectedCharacter] == 13);
  // none recorded (no UUID at the write): all zero, the bytes stay
  ZeroModel();
  g_base[kModel + sm::kLastChapter] = 40;  // no UUID
  const std::vector<u8> f2 = Write(ctx);
  savefile::Area a;
  sm::Meta m;
  std::string why;
  CHECK(AreaOf(f2, &a) && Find(a, "OHMT") &&
        sm::Decode(Find(a, "OHMT")->data.data(), Find(a, "OHMT")->data.size(), &m, &why));
  CHECK(m.last_chapter.IsNil() && m.selected_character.IsNil());
  Load(ctx, f2);
  CHECK(g_base[kModel + sm::kLastChapter] == 40);
  savefile::ResetForTest();
}

// a last chapter past 255 (T-recomp-fork-nolimit-chapters): the byte says 1, OHMT which level it is
void TestLastChapterPast255() {
  namespace ch = hod::chars;
  PPCContext ctx = gen_harness::NewContext(kStack);
  const auto last = [] { return ch::GetWideByte(g_base, kModel + sm::kLastChapter); };
  savefile::ResetForTest();
  ZeroModel();
  Publish({{Kind::Chapter, 300, U(4)}, {Kind::Chapter, 14, U(5)}});
  ch::KeepWideByte(g_base, kModel + sm::kLastChapter, 300, ch::Narrow::kChapter);
  const std::vector<u8> f = Write(ctx);
  CHECK(g_base[kModel + sm::kLastChapter] == 1 && last() == 300);
  savefile::Area a;
  sm::Meta m;
  std::string why;
  CHECK(AreaOf(f, &a) && Find(a, "OHMT") && sm::Decode(Find(a, "OHMT")->data.data(), Find(a, "OHMT")->data.size(), &m, &why));
  CHECK(m.last_chapter == U(4));
  Publish({{Kind::Chapter, 512, U(4)}});
  Load(ctx, f);
  CHECK(!savefile::Refused() && last() == 512 && g_base[kModel + sm::kLastChapter] == 1);
  Publish({{Kind::Chapter, 20, U(4)}});  // back to a small number
  Load(ctx, f);
  CHECK(last() == 20 && g_base[kModel + sm::kLastChapter] == 20);
  // what was kept for the save before never shows in the next one: here the level is gone, and the byte is the answer
  Publish({{Kind::Chapter, 512, U(4)}});
  Load(ctx, f);
  CHECK(last() == 512);
  Publish({{Kind::Item, 0xD0, U(3)}});
  Load(ctx, f);
  CHECK(last() == 1);
  savefile::ResetForTest();
}

// The disk side (savefile.h Disk), with files in memory.
std::map<std::string, std::vector<u8>> g_files;
std::vector<std::string> g_notices;
bool g_publish_ok = true, g_keep_ok = true, g_packed = false, g_held = false;

// Two games at once, or a tool that puts another save there: the file this run did not write is never lost.
void TestOther(PPCContext& ctx, const std::string& save, const std::vector<u8>& good) {
  const auto write = [&](std::vector<u8> bytes) {
    g_files[save + ".new"] = std::move(bytes);
    return savefile::FinishWrite(g_base, true);
  };
  const auto kept = [&] {
    std::vector<std::vector<u8>> r;
    for (const auto& [name, bytes] : g_files)
      if (name.find(save + ".other-") == 0) r.push_back(bytes);
    return r;
  };
  savefile::ResetForTest();
  g_notices.clear();
  g_files = {{save, good}};
  Load(ctx, good);
  CHECK(write({2}) && write({3}) && kept().empty() && g_notices.empty());  // alone: no copy
  g_files[save] = {7};                                                     // the second game saved
  CHECK(write({4}) && g_files[save] == std::vector<u8>{4} && g_notices.size() == 1);
  CHECK(kept().size() == 1 && kept()[0] == std::vector<u8>{7});
  CHECK(write({5}) && kept().size() == 1 && kept()[0] == std::vector<u8>{7});
  g_files[save] = {8};  // and again: the newest one is kept, said once
  CHECK(write({6}) && kept().size() == 1 && kept()[0] == std::vector<u8>{8} && g_notices.size() == 1);
  // no copy can be made, or the file can't be read: nothing is written over it
  g_files[save] = {9};
  g_keep_ok = false;
  CHECK(!write({10}) && g_files[save] == std::vector<u8>{9} && savefile::WriteFailed());
  g_keep_ok = true;
  g_held = true;
  CHECK(!write({10}) && g_files[save] == std::vector<u8>{9});
  g_held = false;
  CHECK(write({10}) && kept()[0] == std::vector<u8>{9});
  // no save when this run started, one there at its first write; and none at all
  savefile::ResetForTest();
  g_files = {{save, {1}}};
  CHECK(write({2}) && kept().size() == 1 && kept()[0] == std::vector<u8>{1});
  savefile::ResetForTest();
  g_files.clear();
  CHECK(write({2}) && kept().empty());
}

void TestDisk() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  const std::string save = "save:\\savedata.dat";
  std::memcpy(g_base + 0x821F3FA4, save.c_str(), save.size() + 1);
  std::memset(g_base + kModel, 0, savefile::kStockSize);
  g_other = true;
  savefile::ResetForTest();
  savefile::AfterReset(g_base, kModel);
  const std::vector<u8> good = Write(ctx);
  CHECK(good.size() > savefile::kStockSize);
  // no disk side: the game's own name, and damage refuses the save (as before it existed)
  {
    ctx.r1.u64 = kStack;
    ctx.r3.u64 = 0x821F3FA4;
    savefile::TempName t(ctx, g_base);
    CHECK(ctx.r3.u32 == 0x821F3FA4 && ctx.r1.u32 == kStack);
  }
  CHECK(savefile::ContentFlags() == 18);
  savefile::SetDisk(savefile::Disk{
      [](const std::string& from, const std::string& to, std::string* why) {
        *why = "fake";
        if (!g_publish_ok || !g_files.count(from)) return false;
        g_files[to] = g_files[from];
        g_files.erase(from);
        return true;
      },
      [](const std::string& path) { g_files.erase(path); },
      [](const std::string& path, const std::vector<u8>& bytes, std::string* why) {
        *why = "fake";
        if (g_keep_ok) g_files[path] = bytes;
        return g_keep_ok;
      },
      [](const std::string& text) { g_notices.push_back(text); }, [](const std::string& path) { return g_files.count(path) != 0; },
      [] { return g_packed; },
      [](std::vector<u8>* bytes) {
        if (g_held) return -1;
        const auto f = g_files.find("save:\\savedata.dat");
        if (f == g_files.end()) return 0;
        *bytes = f->second;
        return 1;
      }});
  CHECK(savefile::ContentFlags() == 20);
  g_packed = true;
  CHECK(savefile::ContentFlags() == 18);
  g_packed = false;
  CHECK(!savefile::Unreadable(g_base));
  {
    ctx.r3.u64 = 0x821F3FA4;
    savefile::TempName t(ctx, g_base);
    CHECK(ctx.r1.u32 < kStack && ctx.r3.u32 > ctx.r1.u32 && ctx.r3.u32 + 100 < kStack);
    CHECK(std::string(reinterpret_cast<const char*>(g_base + ctx.r3.u32)) == save + ".new");
  }
  CHECK(ctx.r1.u32 == kStack);
  // a write that failed, one that could not be put in place, a good one
  g_files = {{save, good}, {save + ".new", {2}}};
  Load(ctx, good);
  g_files[save + ".new"] = {2};
  CHECK(!savefile::FinishWrite(g_base, false) && g_files.size() == 1 && g_files[save] == good && g_notices.size() == 1);
  g_files[save + ".new"] = {2};
  g_publish_ok = false;
  CHECK(!savefile::FinishWrite(g_base, true) && g_files.size() == 1 && g_files[save] == good && g_notices.size() == 2);
  CHECK(savefile::WriteFailed() && savefile::Unreadable(g_base));
  g_files[save + ".new"] = {2};
  g_publish_ok = true;
  CHECK(savefile::FinishWrite(g_base, true) && g_files.size() == 1 && g_files[save][0] == 2 && g_notices.size() == 2);
  CHECK(!savefile::WriteFailed());
  // a file cut inside its area: kept whole under another name, loaded as a stock save, and this run saves again
  g_files.clear();
  std::vector<u8> cut(good.begin(), good.end() - 3);
  Load(ctx, cut);
  CHECK(!savefile::Refused() && g_loaded_numbered == 0 && g_notices.size() == 3);
  CHECK(g_files.size() == 1 && g_files.begin()->first.find(save + ".damaged-") == 0 && g_files.begin()->second == cut);
  CHECK(Write(ctx).size() == good.size());
  // the copy can't be made: refused, nothing is written over the file
  g_keep_ok = false;
  Load(ctx, cut);
  CHECK(savefile::Refused() && g_notices.size() == 4);
  g_keep_ok = true;
  // a newer area: refused as it is, no copy
  g_files.clear();
  std::vector<u8> newer = good;
  newer[savefile::kStockSize + 5] = u8(savefile::kAreaVersion + 1);
  savefile::ResetForTest();
  Load(ctx, newer);
  CHECK(savefile::Refused() && g_files.empty() && g_notices.size() == 5);
  TestOther(ctx, save, good);
  savefile::SetDisk(savefile::Disk{});
  savefile::ResetForTest();
  // the stock block written only in part is a failed write
  for (u32 missing : {0u, 4096u}) {
    g_short = missing;
    ctx.r1.u64 = kStack;
    ctx.r3.u64 = kHandle;
    ctx.r4.u64 = kModel;
    ctx.r5.u64 = savefile::kStockSize;
    ctx.r6.u64 = kStack + 64;
    ctx.r7.u64 = 0;
    g_base[kModel + 0x32C8] = 1;
    savefile::WriteStock(ctx, g_base);
    CHECK((ctx.r3.u32 != 0) == (missing == 0));
  }
  g_short = 0;
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_base = mem.base();
  mem.Map(0x82930000, 0x10000);
  mem.Map(0x821F3000, 0x1000);  // the save file's name
  mem.Map(0x70000000, 0x110000);  // the stack for the fake file calls
  savefile::Register(savefile::Tag("ZZOT"), 1, false, OtherRead, OtherWrite, OtherLoaded);
  TestCodec();
  TestWriteAndEarly();
  TestLastChapterAndCharacter();
  TestLastChapterPast255();
  TestDisk();
  if (g_fail) {
    std::printf("test_save_meta: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_save_meta: PASS\n");
  return 0;
}
