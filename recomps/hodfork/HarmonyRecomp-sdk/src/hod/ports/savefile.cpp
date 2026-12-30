// openhod: the save file's extension area (savefile.h).
#include "savefile.h"

#include <algorithm>
#include <atomic>
#include <ctime>
#include <mutex>

#include "../chars/current.h"
#include "../texts.h"
#include "port_common.h"

// The game's file calls, as its save load and write make them (title update 2).
extern "C" REX_FUNC(sub_82657128);  // ReadFile(handle, buffer, bytes, &read, overlapped)
extern "C" REX_FUNC(sub_826573F0);  // WriteFile(handle, buffer, bytes, &written, overlapped)

namespace hod::savefile {

using port::Get16;
using port::Get32;
using port::Put16;
using port::Put32;

namespace {

// The readers' order (OPENHOD_UUID_CONTENT.md §4.3): the meta chunk first (it holds the numbering the others' old
// bytes are read back through), then items, equipment, the Compendium, chapters, characters.
constexpr uint32_t kOrder[] = {Tag("OHMT"), Tag("OHIT"), Tag("OHEQ"), Tag("OHEN"), Tag("CHUU"), Tag("OHCR")};

struct Reg {
  uint32_t tag;
  uint16_t version;
  bool required;
  Reader reader;
  Writer writer;
  Loaded loaded;
  Finished finished;
};

constexpr uint32_t kSelected = 0x32C8;  // save model: the selected character id (u8)
constexpr uint32_t kSaveName = 0x821F3FA4;  // the game's string: the save file's path (its load and write open it)
constexpr uint32_t kMaxName = 200;
constexpr const char* kTemp = ".new";
constexpr uint32_t kPiece = 4096;  // the guest stack buffer the area moves through

std::mutex g_mu;  // the registrations and the state below
std::vector<Reg>& Regs() {
  static std::vector<Reg> r;
  return r;
}
struct EarlyReg {
  uint32_t tag;
  Early early;
};
std::vector<EarlyReg>& Earlies() {
  static std::vector<EarlyReg> r;
  return r;
}
std::vector<Chunk> g_kept;           // chunks of the last load no reader knows, written back unchanged
std::vector<uint32_t> g_tags;        // the tags of the last load's area (Has)
std::vector<uint8_t> g_out;          // the area PrepareWrite built
uint32_t g_model = 0;
bool g_alone = false;                // this write's OHMT is written even alone (KeepAlone)
bool g_refused = false;
std::string g_why;
unsigned g_skipped = 0;

Disk g_disk{};
bool g_write_failed = false;
uint64_t g_known = 0;       // the save file as this run last read or wrote it (Print; 0: none)
std::vector<uint8_t> g_old;  // an old save read by its numbers and not written over yet: its bytes (KeepOld)
std::string g_old_numbers;
std::string g_other;        // this run's name for a save another program wrote

std::atomic<OldSaveReader> g_old_save{nullptr};

uint64_t Print(const uint8_t* p, size_t n, uint64_t h = 14695981039346656037ull) {  // FNV-1a
  for (size_t i = 0; i < n; ++i) h = (h ^ p[i]) * 1099511628211ull;
  return h;
}

void Notice(const std::string& text) {
  if (g_disk.notice) g_disk.notice(text);
}

std::string SaveName(uint8_t* base);

// Before the save is replaced: a file this run neither read nor wrote is kept beside it. False: it could not be.
bool KeepOther(const std::string& name, std::string* why) {
  if (!g_disk.current || !g_disk.keep) return true;
  std::vector<uint8_t> now;
  const int there = g_disk.current(&now);
  if (there == 0) return true;
  if (there < 0) {
    *why = "the save on the disk can't be read (another program holds it?)";
    return false;
  }
  if (Print(now.data(), now.size()) == g_known) return true;
  const bool first = g_other.empty();
  const std::string other = first ? name + port::Fmt(".other-%lld", static_cast<long long>(std::time(nullptr))) : g_other;
  std::string error;
  // (through a new file: a copy that can't be written must not cost the one kept before)
  bool kept = g_disk.keep(other + kTemp, now, &error);
  if (kept && !g_disk.publish(other + kTemp, other, &error)) {
    g_disk.discard(other + kTemp);
    kept = false;
  }
  if (!kept) {
    *why = "another program changed the save, and no copy of it could be made: " + error;
    return false;
  }
  g_other = other;
  PORT_LOG("openhod: save: another program changed the save since this run read or wrote it: kept as %s", other.c_str());
  if (first) Notice(texts::Say(texts::Msg::kSaveOther, {other.substr(other.find_last_of("\\/:") + 1)}));
  return true;
}

// Before an old save is written over for the first time: the copy to go back to the old game with. False: none could be made.
bool KeepOld(std::string* why) {
  if (g_old.empty() || !g_disk.keep_old) return true;
  std::string where, error;
  if (!g_disk.keep_old(g_old, g_old_numbers, &where, &error)) {
    *why = "no copy of the old game's save could be made: " + error;
    return false;
  }
  g_old.clear();
  g_old_numbers.clear();
  PORT_LOG("openhod: save: the old game's save is kept in %s", where.c_str());
  if (!where.empty()) Notice(texts::Say(texts::Msg::kSaveConverted, {where}));
  return true;
}

std::string SaveName(uint8_t* base) {
  std::string s;
  for (uint32_t i = 0; i < kMaxName; ++i) {
    const char c = char(port::L8(base, kSaveName + i));
    if (!c) break;
    s += c;
  }
  return s;
}

size_t Rank(uint32_t tag) {
  for (size_t i = 0; i < std::size(kOrder); ++i)
    if (kOrder[i] == tag) return i;
  return std::size(kOrder);
}

// Registrations in reader order (stable: equal ranks keep registration order).
std::vector<Reg> Ordered() {
  std::vector<Reg> r = Regs();
  std::stable_sort(r.begin(), r.end(), [](const Reg& a, const Reg& b) { return Rank(a.tag) < Rank(b.tag); });
  return r;
}

// Every early reader forgets the last load's data.
void ClearEarly() {
  for (const EarlyReg& e : Earlies()) e.early(nullptr);
}

void Refuse(const std::string& why, const std::string& notice = {}) {
  if (!g_refused) {
    PORT_LOG("openhod: save: refused (%s): kept on disk as it is, not written this run", why.c_str());
    Notice(notice.empty() ? texts::Say(texts::Msg::kSaveOff, {why}) : notice);
  }
  g_refused = true;
  g_tags.clear();
  if (g_why.empty()) g_why = why;
  ClearEarly();
}

// Moves the guest stack pointer down for a buffer of kPiece bytes plus a word for the transfer count, as a frame of
// the port's own; returns the old r1.
struct GuestBuffer {
  PPCContext& ctx;
  uint8_t* base;
  uint32_t old_sp, buf, count;
  GuestBuffer(PPCContext& c, uint8_t* b) : ctx(c), base(b) {
    old_sp = ctx.r1.u32;
    const uint32_t sp = (old_sp - (kPiece + 256)) & ~0xFu;
    port::S32(base, sp, old_sp);  // the back chain, as stwu writes it
    count = sp + 112;
    buf = sp + 128;
    ctx.r1.u64 = sp;
  }
  ~GuestBuffer() { ctx.r1.u64 = old_sp; }
};

}  // namespace

std::string TagText(uint32_t tag) {
  std::string s(4, '?');
  for (int i = 0; i < 4; ++i) {
    const char c = char(tag >> (24 - 8 * i));
    s[i] = (c >= 0x20 && c < 0x7F) ? c : '?';
  }
  return s;
}

bool Parse(const uint8_t* p, size_t n, Area* out, std::string* why) {
  auto fail = [&](const std::string& w) {
    if (why) *why = w;
    return false;
  };
  out->chunks.clear();
  if (n < kHeaderSize) return fail("the area is shorter than its header");
  if (Get32(p) != kMagic) return fail("no OHSV magic after the stock block");
  out->version = Get16(p + 4);
  if (out->version == 0 || out->version > kAreaVersion)
    return fail(port::Fmt("area version %u (this build reads %u)", out->version, kAreaVersion));
  const uint32_t count = Get16(p + 6);
  const uint32_t total = Get32(p + 8);
  if (total != n) return fail(port::Fmt("area length %u, the file has %zu", total, n));
  if (total > kMaxArea) return fail(port::Fmt("area length %u", total));
  size_t at = kHeaderSize;
  for (uint32_t i = 0; i < count; ++i) {
    if (n - at < kChunkHeaderSize) return fail(port::Fmt("chunk %u's header runs past the area", i));
    Chunk c;
    c.tag = Get32(p + at);
    c.version = Get16(p + at + 4);
    c.flags = Get16(p + at + 6);
    const uint32_t len = Get32(p + at + 8);
    at += kChunkHeaderSize;
    if (n - at < len) return fail(port::Fmt("chunk %s runs past the area", TagText(c.tag).c_str()));
    c.data.assign(p + at, p + at + len);
    at += len;
    out->chunks.push_back(std::move(c));
  }
  if (at != n) return fail(port::Fmt("%zu bytes after the last chunk", n - at));
  return true;
}

std::vector<uint8_t> Serialize(const Area& a) {
  size_t total = kHeaderSize;
  for (const Chunk& c : a.chunks) total += kChunkHeaderSize + c.data.size();
  std::vector<uint8_t> out(total);
  uint8_t* p = out.data();
  Put32(p, kMagic);
  Put16(p + 4, a.version);
  Put16(p + 6, uint16_t(a.chunks.size()));
  Put32(p + 8, uint32_t(total));
  size_t at = kHeaderSize;
  for (const Chunk& c : a.chunks) {
    Put32(p + at, c.tag);
    Put16(p + at + 4, c.version);
    Put16(p + at + 6, c.flags);
    Put32(p + at + 8, uint32_t(c.data.size()));
    at += kChunkHeaderSize;
    std::copy(c.data.begin(), c.data.end(), p + at);
    at += c.data.size();
  }
  return out;
}

void Register(uint32_t tag, uint16_t version, bool required, Reader r, Writer w, Loaded loaded, Finished finished) {
  std::lock_guard<std::mutex> lock(g_mu);
  for (const Reg& g : Regs()) {
    if (g.tag == tag) {
      PORT_LOG("openhod: save: chunk %s registered twice: the second is ignored", TagText(tag).c_str());
      return;
    }
  }
  Regs().push_back(Reg{tag, version, required, r, w, loaded, finished});
}

void RegisterEarly(uint32_t tag, Early e) {
  std::lock_guard<std::mutex> lock(g_mu);
  for (const EarlyReg& g : Earlies()) {
    if (g.tag == tag) {
      PORT_LOG("openhod: save: early reader of %s registered twice: the second is ignored", TagText(tag).c_str());
      return;
    }
  }
  if (e) Earlies().push_back(EarlyReg{tag, e});
}

uint32_t Model() { return g_model; }

void KeepAlone() { g_alone = true; }

bool Has(uint32_t tag) { return std::find(g_tags.begin(), g_tags.end(), tag) != g_tags.end(); }

void AfterStockRead(PPCContext& ctx, uint8_t* base, uint32_t handle, uint32_t model, bool ok) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_model = model;
  g_kept.clear();
  g_tags.clear();
  ClearEarly();
  if (!ok) return;  // the game's own read failed: the game handles it, there is no area to read
  if (g_refused) return;  // a refused file stays refused for the run
  // the rest of the file, through the game's ReadFile on the same handle
  std::vector<uint8_t> tail;
  {
    GuestBuffer gb(ctx, base);
    for (;;) {
      ctx.r3.u64 = handle;
      ctx.r4.u64 = gb.buf;
      ctx.r5.u64 = kPiece;
      ctx.r6.u64 = gb.count;
      ctx.r7.u64 = 0;
      port::S32(base, gb.count, 0);
      sub_82657128(ctx, base);
      if (ctx.r3.u32 == 0) {
        Refuse("a read error in the extension area");
        return;
      }
      const uint32_t got = std::min(port::L32(base, gb.count), kPiece);
      if (got == 0) break;
      tail.insert(tail.end(), base + gb.buf, base + gb.buf + got);
      if (tail.size() > kMaxArea) {
        Refuse("the extension area is longer than 64 MiB");
        return;
      }
    }
  }
  g_old.clear();
  g_old_numbers.clear();
  g_known = Print(tail.data(), tail.size(), Print(base + model, kStockSize));
  Area a;
  std::string why;
  bool damaged = false;
  if (!tail.empty() && !Parse(tail.data(), tail.size(), &a, &why)) {
    // a newer build's area is refused as it is; anything else is damage: the file kept under another name, then a stock save
    const bool newer = tail.size() >= kHeaderSize && Get32(tail.data()) == kMagic && Get16(&tail[4]) > kAreaVersion;
    if (newer || !g_disk.keep) {
      Refuse(why);
      return;
    }
    const std::string name = SaveName(base) + port::Fmt(".damaged-%lld", static_cast<long long>(std::time(nullptr)));
    std::vector<uint8_t> all(base + model, base + model + kStockSize);
    all.insert(all.end(), tail.begin(), tail.end());
    std::string error;
    if (!g_disk.keep(name, all, &error)) {
      Refuse(why + "; no copy of it could be made: " + error);
      return;
    }
    PORT_LOG("openhod: save: the extension area is damaged (%s): the file is kept as %s, loaded as a stock save",
             why.c_str(), name.c_str());
    Notice(texts::Say(texts::Msg::kSaveModsDamaged, {name.substr(name.find_last_of("\\/:") + 1)}));
    tail.clear();
    damaged = true;  // (the numbers beside it are not that block's)
  }
  const std::vector<Reg> regs = Ordered();
  const OldSaveReader old_save = g_old_save.load();
  bool plain = tail.empty();
  if (plain && !damaged && old_save) {
    Beside beside;
    if (g_disk.beside) g_disk.beside(&beside);
    const OldSave how = old_save(base + model, beside, &a, &why);
    if (how == OldSave::kUnsure) {
      Refuse("a save of the old game: " + why, texts::Say(texts::Msg::kSaveOldNumbers));
      return;
    }
    plain = how != OldSave::kNumbered;
    if (!plain) {
      PORT_LOG("openhod: save: a save of the old game, read by the numbers kept beside it");
      g_old.assign(base + model, base + model + kStockSize);
      g_old_numbers = std::move(beside.numbers);
    }
  }
  if (plain) {  // a stock save
    for (const Reg& g : regs)
      if (g.loaded) g.loaded(false, base);
    for (const Reg& g : regs)
      if (g.finished) g.finished(false, base);
    return;
  }
  // a required chunk this build has no reader for, or any chunk of a known tag at a newer version than its reader
  // (its writer would write it back at the older version), refuses the whole save before anything is applied
  for (const Chunk& c : a.chunks) {
    const auto g = std::find_if(regs.begin(), regs.end(), [&](const Reg& r) { return r.tag == c.tag; });
    if (g == regs.end() && (c.flags & kFlagRequired)) {
      Refuse("chunk " + TagText(c.tag) + " is required and this build does not know it");
      return;
    }
    if (g != regs.end() && (c.version == 0 || c.version > g->version)) {
      Refuse(port::Fmt("chunk %s is version %u (this build reads up to %u)", TagText(c.tag).c_str(),
                       unsigned(c.version), unsigned(g->version)));
      return;
    }
  }
  for (const Chunk& c : a.chunks) g_tags.push_back(c.tag);
  // the early readers (OHMT's numbering), before any Loaded hook: those read the old numbers through them
  for (const EarlyReg& e : Earlies()) {
    for (const Chunk& c : a.chunks) {
      if (c.tag != e.tag) continue;
      if (!e.early(&c)) {
        Refuse("chunk " + TagText(c.tag) + "'s early reader refused it");
        return;
      }
      break;  // (the first chunk of the tag)
    }
  }
  for (const Reg& g : regs)
    if (g.loaded) g.loaded(true, base);
  for (const Reg& g : regs) {
    for (const Chunk& c : a.chunks) {
      if (c.tag != g.tag) continue;
      if (!g.reader(c, base)) {
        Refuse("chunk " + TagText(c.tag) + "'s reader refused it");
        return;
      }
    }
  }
  for (const Chunk& c : a.chunks) {
    const bool known = std::any_of(regs.begin(), regs.end(), [&](const Reg& g) { return g.tag == c.tag; });
    if (!known) g_kept.push_back(c);
  }
  for (const Reg& g : regs)
    if (g.finished) g.finished(true, base);
  PORT_LOG("openhod: save: extension area read (%zu bytes, %zu chunks, %zu kept unread)", tail.size(),
           a.chunks.size(), g_kept.size());
}

uint32_t PrepareWrite(uint8_t* base, uint32_t model) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_model = model;
  g_out.clear();
  g_alone = false;
  if (g_refused) return 0;
  Area a;
  for (const Reg& g : Ordered()) {
    Chunk c;
    c.tag = g.tag;
    c.version = g.version;
    c.flags = g.required ? kFlagRequired : 0;
    if (!g.writer || !g.writer(&c, base)) continue;
    c.tag = g.tag;  // the registration's stamp, whatever the writer left (but an older version of its own chunk)
    if (c.version == 0 || c.version > g.version) c.version = g.version;
    c.flags = g.required ? kFlagRequired : 0;
    a.chunks.push_back(std::move(c));
  }
  for (const Chunk& c : g_kept) a.chunks.push_back(c);
  // nothing to add (or only OHMT, the numbering of a stock block no chunk refers to): the file stays a stock save
  // (unless OHMT is what names the selected character: KeepAlone)
  if (!g_alone && std::all_of(a.chunks.begin(), a.chunks.end(), [](const Chunk& c) { return c.tag == Tag("OHMT"); }))
    return 0;
  if (a.chunks.empty()) return 0;
  g_out = Serialize(a);
  return uint32_t(g_out.size());
}

static std::atomic<WaitingSeatFn> g_waiting_seat{nullptr};
void SetWaitingSeat(WaitingSeatFn fn) { g_waiting_seat.store(fn); }

uint8_t FileSelected(uint8_t* base, uint32_t model) {
  if (const WaitingSeatFn waiting = g_waiting_seat.load())
    if (const uint32_t seat = waiting(); seat >= chars::kSeatFirst && seat <= chars::kSeatLast) return uint8_t(seat);
  const uint32_t id = chars::GetWideByte(base, model + kSelected);
  if (chars::IsOfficialId(id)) return uint8_t(id);
  if (id >= chars::kSeatFirst && id <= chars::kSeatLast && chars::TablePositionOf(base, id) >= 0) return uint8_t(id);
  return 1;
}

void WriteStock(PPCContext& ctx, uint8_t* base) {
  const uint32_t handle = ctx.r3.u32, model = ctx.r4.u32, size = ctx.r5.u32, count = ctx.r6.u32;
  const uint8_t selected = FileSelected(base, model);
  if (size <= kSelected || port::L8(base, model + kSelected) == selected) {
    sub_826573F0(ctx, base);
    if (ctx.r3.u32 != 0 && port::L32(base, count) != size) {  // (a full disk may write a part and call it done)
      PORT_LOG("openhod: save: only %u of the stock block's %u bytes were written", port::L32(base, count), size);
      ctx.r3.u64 = 0;
    }
    return;
  }
  // three writes in a row on the same file: up to the byte, the byte (from a buffer of its own), the rest
  GuestBuffer gb(ctx, base);
  port::S8(base, gb.buf, selected);
  const struct {
    uint32_t from, bytes;
  } parts[] = {{model, kSelected}, {gb.buf, 1}, {model + kSelected + 1, size - kSelected - 1}};
  for (const auto& p : parts) {
    port::S32(base, gb.count, 0);
    ctx.r3.u64 = handle;
    ctx.r4.u64 = p.from;
    ctx.r5.u64 = p.bytes;
    ctx.r6.u64 = gb.count;
    ctx.r7.u64 = 0;
    sub_826573F0(ctx, base);
    if (ctx.r3.u32 == 0 || port::L32(base, gb.count) != p.bytes) {
      PORT_LOG("openhod: save: writing the stock block failed (%u bytes)", p.bytes);
      ctx.r3.u64 = 0;
      return;
    }
  }
  port::S32(base, count, size);
}

bool WriteArea(PPCContext& ctx, uint8_t* base, uint32_t handle) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_out.empty()) return true;
  GuestBuffer gb(ctx, base);
  for (size_t at = 0; at < g_out.size();) {
    const uint32_t n = uint32_t(std::min<size_t>(kPiece, g_out.size() - at));
    std::copy(g_out.begin() + at, g_out.begin() + at + n, base + gb.buf);
    port::S32(base, gb.count, 0);
    ctx.r3.u64 = handle;
    ctx.r4.u64 = gb.buf;
    ctx.r5.u64 = n;
    ctx.r6.u64 = gb.count;
    ctx.r7.u64 = 0;
    sub_826573F0(ctx, base);
    if (ctx.r3.u32 == 0 || port::L32(base, gb.count) != n) {
      PORT_LOG("openhod: save: writing the extension area failed at byte %zu of %zu", at, g_out.size());
      return false;
    }
    at += n;
  }
  return true;
}

void SetOldSaveReader(OldSaveReader fn) { g_old_save.store(fn); }

void SetDisk(const Disk& d) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_disk = d;
}

TempName::TempName(PPCContext& ctx, uint8_t* base) : ctx_(ctx), old_sp_(ctx.r1.u64) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_disk.publish) return;
  const uint32_t old_sp = ctx.r1.u32, sp = (old_sp - 512) & ~0xFu;
  port::S32(base, sp, old_sp);  // the back chain, as stwu writes it
  const std::string name = SaveName(base) + kTemp;
  for (uint32_t i = 0; i <= name.size(); ++i) port::S8(base, sp + 128 + i, uint8_t(name.c_str()[i]));
  ctx.r1.u64 = sp;
  ctx.r3.u64 = sp + 128;
}

TempName::~TempName() { ctx_.r1.u64 = old_sp_; }

bool FinishWrite(uint8_t* base, bool ok) {
  std::lock_guard<std::mutex> lock(g_mu);
  std::string why = "the file could not be written";
  if (g_disk.publish) {
    const std::string name = SaveName(base);
    if (ok) ok = KeepOther(name, &why) && KeepOld(&why);
    if (ok) ok = g_disk.publish(name + kTemp, name, &why);
    if (ok && g_disk.current) {
      std::vector<uint8_t> now;
      g_known = g_disk.current(&now) == 1 ? Print(now.data(), now.size()) : 0;
    }
    if (!ok) g_disk.discard(name + kTemp);
  }
  if (!ok) {
    PORT_LOG("openhod: save: not saved (%s)%s", why.c_str(), g_disk.publish ? ": the save before it is still there" : "");
    Notice(texts::Say(texts::Msg::kSaveFailed));
  }
  g_write_failed = !ok;
  return ok;
}

bool WriteFailed() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_write_failed;
}

uint32_t ContentFlags() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_disk.publish && !(g_disk.packed && g_disk.packed()) ? 20 : 18;
}

bool Unreadable(uint8_t* base) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_disk.exists || !g_disk.exists(SaveName(base))) return false;
  PORT_LOG("openhod: save: the save file is there but can't be opened (another program holds it?): not loaded");
  return true;
}

void AfterReset(uint8_t* base, uint32_t model) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_model = model;
  g_kept.clear();
  g_tags.clear();
  ClearEarly();
  const std::vector<Reg> regs = Ordered();
  for (const Reg& g : regs)
    if (g.loaded) g.loaded(false, base);
  for (const Reg& g : regs)
    if (g.finished) g.finished(false, base);
}

bool Refused() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_refused;
}

std::string RefusedWhy() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_why;
}

void SkippedWrite() {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_skipped++ < 8) PORT_LOG("openhod: save: write skipped (the save file was refused: %s)", g_why.c_str());
}

void ResetForTest() { NewLaunch(); }

void NewLaunch() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_kept.clear();
  g_tags.clear();
  g_out.clear();
  g_model = 0;
  g_alone = false;
  g_refused = false;
  g_write_failed = false;
  g_known = 0;
  g_other.clear();
  g_why.clear();
  g_skipped = 0;
  ClearEarly();
}

}  // namespace hod::savefile
