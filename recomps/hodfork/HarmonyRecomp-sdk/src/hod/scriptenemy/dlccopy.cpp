// OpenHoD: copies of DLC enemies on the official module (dlccopy.h).
#include "dlccopy.h"
#include "standins.h"
#include "../../online/game/dlckinds.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <shared_mutex>
#include <thread>
#include <unordered_map>

#include <rex/ppc/recompiled_code.h>
#ifndef HOD_PORT_TEST
#include <rex/kernel/title_runtime.h>

#include "../guestfn.h"
#else
#include "../tests/gen_harness.h"
#endif

#ifndef HOD_FORK_HOST
#define HOD_FORK_HOST 1   // (hodai_sound.h: the game loads any number of banks here)
#endif
#include "../ids/json_min.h"
#include "../platform/guarded.h"
#include "../platform/platform.h"
#include "../ports/fallshare.h"
#include "../ports/framestep.h"
#include "guestobj.h"
#include "kinds.h"

// the module code's macros for the engine, on the game's memory
#undef REX_LOAD_U8
#undef REX_LOAD_U32
#undef REX_STORE_U8
#undef REX_STORE_U32
#define REX_LOAD_U8(x) ::hod::scriptenemy::guest::L8(base, static_cast<uint32_t>(x))
#define REX_LOAD_U32(x) ::hod::scriptenemy::guest::L32(base, static_cast<uint32_t>(x))
#define REX_STORE_U8(x, y) ::hod::scriptenemy::guest::S8(base, static_cast<uint32_t>(x), static_cast<uint8_t>(y))
#define REX_STORE_U32(x, y) ::hod::scriptenemy::guest::S32(base, static_cast<uint32_t>(x), (y))
#undef REX_CALL_INDIRECT_FUNC
#define REX_CALL_INDIRECT_FUNC(x) ::hod::scriptenemy::dlccopy::CallAt(ctx, base, static_cast<uint32_t>(x))

namespace hod::scriptenemy::dlccopy {
// A guest function by its address, as the game's bctrl calls it
[[maybe_unused]] static void CallAt(PPCContext& ctx, uint8_t* base, uint32_t fn) {
  ctx.ctr.u64 = fn;
#ifndef HOD_PORT_TEST
  rex::ppc::ResolveFunction(fn)(ctx, base);
#else
  gen_harness::Resolve(fn)(ctx, base);
#endif
}
}  // namespace hod::scriptenemy::dlccopy

#include "../behaviour/proxy/enemyai/hodai_dlc.h"

extern "C" REX_FUNC(sub_8259B9C0);  // r3 the table of mounted packages, r4 a package: its entry, the name first; 0: not mounted

namespace hod::scriptenemy::dlccopy {
namespace {

using namespace guest;

constexpr uint32_t kSlots = 309, kNameAt = 56, kMounts = 0x8291D9D4;
constexpr int kThink = 7, kRelease = 10, kBoss = 12, kPath = 92, kDtor = 0, kDelete = 307;
constexpr int kOurs[] = {kDtor, kThink, kRelease, kBoss, kPath, kDelete};
constexpr int kOurCount = static_cast<int>(std::size(kOurs));

struct Kind {
  std::string record, path;   // (path: what a mod's enemy line names it by)
  const hodlc::Base* base = nullptr;
  uint32_t dlc = 0;
  hodlc::Setup setup;
  hodlc::Sounds sounds;
  std::shared_ptr<hodexe::Script> script;
  std::vector<std::pair<std::string, std::string>> paths;
};
struct Instance {
  std::shared_ptr<const Kind> kind;
  hodlc::State state;
  uint32_t table = 0;   // its kind's (Tables)
};
// What the objects of one record share in guest memory, made once a launch: the table, then the name, then its own pictures' paths
struct Shared {
  uint32_t at = 0;
  std::string name;
  std::vector<std::string> paths;
};
struct All {
  std::shared_mutex mu;   // kinds, live
  std::unordered_map<std::string, std::shared_ptr<Kind>> kinds;
  std::unordered_map<uint32_t, std::unique_ptr<Instance>> live;
  std::atomic<bool> any{false};
  std::mutex shared_mu;
  std::map<std::string, Shared> shared;
  uint32_t thunks[kOurCount] = {};
  bool have_thunks = false;
  std::atomic<LoadScript> load{nullptr};
  std::atomic<void (*)(const std::string&)> log{nullptr};
  std::atomic<int> says{0};   // (a launch's me:say lines)
};
All& G() {
  static All* g = new All();  // never destroyed: a game worker may still call in at exit
  return *g;
}

void Log(const std::string& line) {
  if (auto* sink = G().log.load(std::memory_order_acquire)) sink(line);
}

// A script's me:say, as the copies of base-game enemies write it (bcx.h bcx_say), with the same limit: one in every frame must
// not fill the disk
constexpr int kMostSays = 200;
void Say(uint32_t object, const char* text) {
  const int n = G().says.load(std::memory_order_relaxed) < kMostSays ? G().says.fetch_add(1, std::memory_order_relaxed) + 1 : kMostSays + 1;
  if (n > kMostSays) return;
  char at[16];
  std::snprintf(at, sizeof at, "ai %08X: ", static_cast<unsigned>(object));
  Log(at + std::string(text));
  if (n == kMostSays) Log("ai: more says of copies of DLC enemies are not logged");
}

Instance* Find(uint32_t object) {
  std::shared_lock lock(G().mu);
  const auto it = G().live.find(object);
  return it == G().live.end() ? nullptr : it->second.get();
}

std::string TextAt(const uint8_t* b, uint32_t a, size_t most = 260) {
  if (!a) return {};
  const char* s = reinterpret_cast<const char*>(GuestAt(b, a));
  const size_t n = strnlen(s, most);
  return n < most ? std::string(s, n) : std::string();
}

// ---- Ryukotsuki's room values lie in his module's image, which an official one reads too: while they are a copy's, no other
// Ryukotsuki thinks (OfficialThink)
std::recursive_mutex g_room_mu;
std::atomic<PPCFunc*> g_room_think{nullptr};

int (*g_path_step)(uint8_t*, uint32_t, double, bool, double*, double*) = nullptr;
int (*g_path_has)(uint8_t*, uint32_t) = nullptr;
int (*g_path_anim)(uint8_t*, uint32_t, int) = nullptr;

const hodlc::Env kEnv = {
    [](uint8_t* base, uint32_t a, uint32_t n, uint32_t* lo, uint64_t* hi) {   // (asked for each enemy of a frame: guarded.h)
      if (!platform::GuestReadable(GuestAt(base, a), a, n)) return false;
      *lo = a & ~0xFFFu, *hi = (static_cast<uint64_t>(a) + (n ? n : 1) + 0xFFF) & ~0xFFFull;   // (the pages it touched)
      return true;
    },
    [](uint8_t* base, uint32_t page, uint32_t) { return platform::MakePageWritable(GuestAt(base, page)) == platform::PageWrite::kOk; },
    [](uint8_t* base, uint32_t object) -> const hodlc::Base* {
      if (const Instance* in = Find(object)) return in->kind->base;
      const int i = hodlc::base_index(TextAt(base, L32(base, object + kNameAt), 32).c_str());
      return i < 0 ? nullptr : &hodlc::kBases[i];
    },
    [](uint8_t*, uint32_t object) { return Find(object) != nullptr; },
    [](bool begin) { begin ? g_room_mu.lock() : g_room_mu.unlock(); },
    &framestep::Frames,   // (its own states' limits and waits: 1 a think at the setting 60)
    &Say,
    [](uint8_t* base, uint32_t object, double speed, bool fly, double* vx, double* vy) {
      return g_path_step ? g_path_step(base, object, speed, fly, vx, vy) : -1;
    },
    [](uint8_t* base, uint32_t object) { return g_path_has ? g_path_has(base, object) : 0; },
    [](uint8_t* base, uint32_t object, int k) { return g_path_anim ? g_path_anim(base, object, k) : -1; },
    &fallshare::SayAnew,
};

// ---- the functions of a copy's table. The module's own is asked through its table: the object's may be another by now (the
// behaviour engine gives a mod's enemy a table made from ours)
void Own(PPCContext& ctx, uint8_t* base, const Instance& in, int slot) { REX_CALL_INDIRECT_FUNC(L32(base, in.state.vt + 4 * slot)); }

REX_FUNC(Think) {
  Instance* in = Find(ctx.r3.u32);
  if (!in) return;
  hodlc::think(ctx, base, *in->kind->base, in->kind->setup, in->state, kEnv);
}
REX_FUNC(BossFlag) {
  const Instance* in = Find(ctx.r3.u32);
  if (!in) return;
  if (in->kind->setup.boss < 0) return Own(ctx, base, *in, kBoss);
  ctx.r3.u64 = static_cast<uint64_t>(in->kind->setup.boss);
}
REX_FUNC(PicturePath) {
  const Instance* in = Find(ctx.r3.u32);
  if (!in) return;
  Own(ctx, base, *in, kPath);
  if (!ctx.r3.u32 || in->kind->paths.empty()) return;
  const std::string stock = TextAt(base, ctx.r3.u32);
  uint32_t at = in->table + 4 * kSlots + static_cast<uint32_t>(in->kind->record.size()) + 1;
  for (const auto& [from, to] : in->kind->paths) {
    if (from == stock) {
      ctx.r3.u64 = at;
      return;
    }
    at += static_cast<uint32_t>(to.size()) + 1;
  }
}
void End(PPCContext& ctx, uint8_t* base, int slot) {
  std::unique_ptr<Instance> in;   // (its script's memory of it goes after the lock)
  {
    std::unique_lock lock(G().mu);
    if (auto node = G().live.extract(ctx.r3.u32)) in = std::move(node.mapped());
  }
  if (!in) return;
  S32(base, ctx.r3.u32, in->state.vt);
  Own(ctx, base, *in, slot);
}
REX_FUNC(Dtor) { End(ctx, base, kDtor); }
REX_FUNC(Release) { End(ctx, base, kRelease); }
REX_FUNC(Delete) { End(ctx, base, kDelete); }
constexpr PPCFunc* kFunctions[kOurCount] = {&Dtor, &Think, &Release, &BossFlag, &PicturePath, &Delete};

// ---- the lines
bool Rect(const json::Value* v, hodlc::Box* out) {
  if (!v || !v->IsArray() || v->items.size() != 4) return false;
  int* at[] = {&out->l, &out->t, &out->r, &out->b};
  for (int i = 0; i < 4; ++i) {
    const json::Value& n = v->items[static_cast<size_t>(i)];
    if (n.type != json::Value::Type::Number || !(std::fabs(n.number) <= 4096)) return false;
    *at[i] = static_cast<int>(n.number);
  }
  return true;
}
double Num(const json::Value& v, const char* key, double none) {
  const json::Value* n = v.Get(key);
  return n && n->type == json::Value::Type::Number ? n->number : none;
}
bool PlainPath(const std::string& s) {   // "data/enemy/<folder>/<file>.opd"
  if (s.size() < 16 || s.size() > 100 || s.compare(0, 11, "data/enemy/") || (s.compare(s.size() - 4, 4, ".opd") && s.compare(s.size() - 4, 4, ".OPD"))) return false;
  for (const char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '/' || c == '.')) return false;
  return s.find("..") == std::string::npos;
}

std::shared_ptr<Kind> Read(const std::string& record, const std::string& hex, std::string* why, std::string* note, bool scripts = true) {
  const auto bad = [&](const std::string& what) { return *why = what, nullptr; };
  if (record.size() < 5 || record.size() > 15 || record.compare(0, 4, "DLL_")) return bad("no record's name");
  std::string text;
  for (size_t i = 0; i < hex.size(); i += 2) {
    const auto digit = [&](size_t k) {
      const char c = k < hex.size() ? hex[k] : 'x';
      return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
    };
    const int a = digit(i), b = digit(i + 1);
    if (a < 0 || b < 0) return bad("it is damaged");
    text += static_cast<char>(a << 4 | b);
  }
  json::Value v;
  if (std::string error; !json::Parse(text, &v, &error) || !v.IsObject()) return bad("its description is damaged");
  auto k = std::make_shared<Kind>();
  k->record = record;
  const std::string module = v.Str("module", record);
  for (const char c : module)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-')) return bad("its module's name is none");
  k->path = "dll/enemy/" + module + ".dll";
  for (char& c : k->path) c = c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c;
  const int base = hodlc::base_index(v.Str("base").c_str());
  if (base < 0) return bad("it is no copy of a DLC enemy OpenHoD knows");
  k->base = &hodlc::kBases[base];
  const double dlc = Num(v, "dlc", 0);
  if (!(dlc >= 1 && dlc <= 99)) return bad("it does not say which DLC its enemy is from");
  k->dlc = static_cast<uint32_t>(dlc);
  hodlc::Setup& s = k->setup;
  s.sounds = &k->sounds;
  s.box = k->base->box, s.walk = k->base->walk;
  if ((v.Get("box") && !Rect(v.Get("box"), &s.box)) || (v.Get("walk") && !Rect(v.Get("walk"), &s.walk))) return bad("a box is four numbers");
  if (v.Get("gravity")) {
    s.gravity = static_cast<float>(Num(v, "gravity", 0));
    if (!(s.gravity >= 0.25f && s.gravity <= 3.f)) return bad("its gravity is out of range");
  }
  if (const json::Value* boss = v.Get("boss")) {
    if (boss->type != json::Value::Type::Bool) return bad("\"boss\" must be true or false");
    s.boss = boss->boolean ? 1 : 0;
  }
  if (const json::Value* bank = v.Get("bank")) {
    if (!bank->IsArray() || bank->items.size() != 2 || !bank->items[0].IsString() || !hodsnd::tag_ok(bank->items[0].text.c_str())) return bad("its sound bank has no name");
    const double n = bank->items[1].number;
    if (!(n >= 1 && n <= hodsnd::kMaxSounds)) return bad("its sound bank has no sounds");
    std::snprintf(k->sounds.tag, sizeof k->sounds.tag, "%s", bank->items[0].text.c_str());
    k->sounds.count = static_cast<int>(n);
  }
  if (const json::Value* paths = v.Get("paths")) {
    if (!paths->IsArray()) return bad("\"paths\" must be a list");
    for (const json::Value& p : paths->items) {
      if (!p.IsArray() || p.items.size() != 2 || !PlainPath(p.items[0].text) || !PlainPath(p.items[1].text)) return bad("a picture's path is none");
      k->paths.push_back({p.items[0].text, p.items[1].text});
    }
  }
  const double mode = Num(v, "mode", 0);
  if (mode != 0 && mode != 1 && mode != 2) return bad("\"mode\" must be 0, 1 or 2");
  s.mode = static_cast<int>(mode);
  if (s.mode && scripts) {   // (a script that does not run: its base's own AI, and everything else that is its own)
    std::string wrong = "no script engine";
    if (const LoadScript load = G().load.load(std::memory_order_acquire)) k->script = load(record.c_str(), text, &wrong);
    if (!k->script) s.mode = hodlc::MODE_NONE, *note = wrong;
    s.script = k->script.get();
  }
  return k;
}

// Each dlccopy line of baseclones.txt's text: its record and the hex of its description.
template <typename Fn>
void EachLine(const std::string& text, Fn&& fn) {
  for (size_t pos = 0; pos < text.size();) {
    size_t e = text.find('\n', pos);
    if (e == std::string::npos) e = text.size();
    std::string line = text.substr(pos, e - pos);
    pos = e + 1;
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
    if (!line.starts_with("dlccopy ")) continue;
    const size_t sp = line.find(' ', 8);
    fn(line.substr(8, sp == std::string::npos ? sp : sp - 8), sp == std::string::npos ? std::string() : line.substr(sp + 1));
  }
}

}  // namespace

std::set<std::string> ModuleFiles(const std::string& text) {
  std::set<std::string> files;
  EachLine(text, [&](const std::string& record, const std::string& hex) {
    std::string why, note;
    if (const auto k = Read(record, hex, &why, &note, false)) files.insert(k->path.substr(k->path.rfind('/') + 1));
  });
  return files;
}

void SetLog(void (*sink)(const std::string& line)) { G().log.store(sink, std::memory_order_release); }
void SetScriptLoader(LoadScript load) { G().load.store(load, std::memory_order_release); }

std::vector<std::string> SetText(const std::string& text) {
  std::vector<std::string> log;
  std::unordered_map<std::string, std::shared_ptr<Kind>> got;
  size_t lua = 0;
  EachLine(text, [&](const std::string& record, const std::string& hex) {
    std::string why, note;
    auto k = Read(record, hex, &why, &note);
    if (k && got.contains(record)) why = "a second line of that record", k = nullptr;
    if (!k) {
      log.push_back("copies of DLC enemies: " + record.substr(0, 40) + " refused: " + why);
      return;
    }
    if (!note.empty()) log.push_back("copies of DLC enemies: " + record + ": its script does not run, its base's own AI does: " + note);
    lua += k->setup.mode != 0;
    got.emplace(record, std::move(k));
  });
  const size_t n = got.size();
  {
    std::unique_lock lock(G().mu);
    G().kinds.swap(got);
    G().any.store(n != 0, std::memory_order_release);
  }
  if (n) log.push_back("copies of DLC enemies: " + std::to_string(n) + " on the official modules, " + std::to_string(lua) + " with an AI of their own (Lua)");
  return log;
}
size_t Count() {
  std::shared_lock lock(G().mu);
  return G().kinds.size();
}
size_t Alive() {
  std::shared_lock lock(G().mu);
  return G().live.size();
}

void Install(const std::function<uint32_t(PPCFunc*)>& thunk) {
  All& g = G();
  std::unordered_map<uint32_t, std::unique_ptr<Instance>> gone;
  {
    std::unique_lock lock(g.mu);
    gone.swap(g.live);
  }
  std::lock_guard lock(g.shared_mu);
  g.shared.clear();
  g_room_think.store(nullptr, std::memory_order_release);
  g.says.store(0, std::memory_order_relaxed);
  g.have_thunks = true;
  for (int i = 0; i < kOurCount && g.have_thunks; ++i) g.have_thunks = (g.thunks[i] = thunk(kFunctions[i])) != 0;
}

static std::shared_ptr<const Kind> KindOf(const std::string& record) {
  if (!G().any.load(std::memory_order_acquire)) return nullptr;
  std::shared_lock lock(G().mu);
  const auto it = G().kinds.find(record);
  return it == G().kinds.end() ? nullptr : it->second;
}

bool Boss(const std::string& record) {
  const auto kind = KindOf(record);
  if (!kind || kind->setup.boss >= 0) return kind && kind->setup.boss == 1;
  for (const char* big : ::online::game::dlckinds::kBig)   // (as its base)
    if (!std::strcmp(kind->base->name, big)) return true;
  return false;
}

ModulePath::ModulePath(PPCContext& ctx, uint8_t* base) : ctx_(ctx), r1_(ctx.r1) {
  if (!ctx.r3.u32 || !G().any.load(std::memory_order_acquire)) return;
  const std::string path = TextAt(base, ctx.r3.u32);
  if (path.find("\\enemy\\") == std::string::npos) return;
  const auto kind = KindOf(RecordOfPath(path));
  if (!kind) return;
  const PPCContext saved = ctx;
  std::string mount;
  if (const uint32_t mounts = L32(base, kMounts)) {
    ctx.r3.u64 = mounts, ctx.r4.u64 = kind->dlc;
    sub_8259B9C0(ctx, base);
    mount = TextAt(base, ctx.r3.u32, 32);
  }
  ctx = saved;
  static std::mutex s_mu;
  static std::map<std::string, bool> s_said;
  if (mount.empty()) {
    std::lock_guard lock(s_mu);
    if (!std::exchange(s_said[kind->record], true))
      Log("copies of DLC enemies: " + kind->record + " is left out: it is a copy of " + kind->base->name + ", and the official DLC that brings it (package " +
          std::to_string(kind->dlc) + ") is not installed or is off");
    refused_ = true;
    return;
  }
  const std::string now = mount + ":\\dll\\enemy\\" + kind->base->name + ".dll";
  const uint32_t sp = (r1_.u32 - 0x180) & ~15u;
  S32(base, sp, r1_.u32);
  std::memcpy(GuestAt(base, sp + 0x80), now.c_str(), now.size() + 1);
  ctx.r1.u64 = sp;
  ctx.r3.u64 = sp + 0x80;
  moved_ = true;
}
ModulePath::~ModulePath() {
  if (moved_) ctx_.r1 = r1_;
}

// The official Ryukotsuki's think, once a copy of him is about: the same function, but never while his image holds a copy's room values
static REX_FUNC(OfficialThink) {
  std::lock_guard lock(g_room_mu);
  g_room_think.load(std::memory_order_acquire)(ctx, base);
}

#ifndef HOD_PORT_TEST
static void GuardRoomWords(uint32_t think) {   // (at each copy: a module that was unloaded has its own function again)
  auto* runtime = REX_RUNTIME();
  const auto found = runtime ? runtime->FindFunction(think) : decltype(runtime->FindFunction(0)){};
  if (!found || !*found || *found == &OfficialThink) return;
  g_room_think.store(*found, std::memory_order_release);
  guestfn::Set(*runtime, think, &OfficialThink);
}
#endif

// The guest memory a record's objects share, with the module's table as it is now. 0: no memory
static uint32_t TableOf(PPCContext& ctx, uint8_t* base, const Kind& k, uint32_t vt) {
  std::lock_guard lock(G().shared_mu);
  Shared& s = G().shared[k.record];
  std::vector<std::string> paths;
  for (const auto& [from, to] : k.paths) paths.push_back(to);
  if (!s.at || s.paths != paths) {   // (other pictures than before: memory of its own, the old one may still be read)
    uint32_t bytes = 4 * kSlots + static_cast<uint32_t>(k.record.size()) + 1;
    for (const auto& p : paths) bytes += static_cast<uint32_t>(p.size()) + 1;
    const uint32_t at = Allocate(ctx, base, (bytes + 7) & ~7u);
    if (!at) return 0;
    uint32_t t = at + 4 * kSlots;
    std::memcpy(GuestAt(base, t), k.record.c_str(), k.record.size() + 1);
    t += static_cast<uint32_t>(k.record.size()) + 1;
    for (const auto& p : paths) std::memcpy(GuestAt(base, t), p.c_str(), p.size() + 1), t += static_cast<uint32_t>(p.size()) + 1;
    s.at = at, s.paths = std::move(paths);
  }
  uint32_t ours[kSlots] = {};   // (each word is written once, as it stays: another of these enemies may be using the table)
  for (int i = 0; i < kOurCount; ++i) ours[kOurs[i]] = G().thunks[i];
  for (uint32_t i = 0; i < kSlots; ++i) S32(base, s.at + 4 * i, ours[i] ? ours[i] : L32(base, vt + 4 * i));
  return s.at;
}

void Made(PPCContext& ctx, uint8_t* base, uint32_t standin, uint32_t path, uint32_t mount, uint32_t object) {
  if (!object || !G().any.load(std::memory_order_acquire)) return;
  auto kind = KindOf(RecordOfPath(TextAt(base, path)));
  if (!kind) return;
  const uint32_t vt = L32(base, object);
  const hodlc::Base& b = *kind->base;
  uint32_t moved = 0;   // (one of the big DLC bosses beside another: its module isn't at its own base)
  // (the module is its base's, as the tools know it)
  if (!hodlc::moved_by(base, b, vt, &moved) || !G().have_thunks) {
    Log("copies of DLC enemies: " + kind->record + ": " + (G().have_thunks ? "its module is not the one OpenHoD knows" : "no room for its functions") + ": it runs as " + b.name);
    return;
  }
  const PPCContext saved = ctx;
  const uint32_t table = TableOf(ctx, base, *kind, vt);
  ctx = saved;
  if (!table) return;
  auto in = std::make_unique<Instance>();
  in->state.vt = vt, in->state.moved = moved, in->table = table;
  std::snprintf(in->state.mount, sizeof in->state.mount, "%s", TextAt(base, mount, 32).c_str());
  in->kind = kind;
#ifndef HOD_PORT_TEST
  if (b.room_x >= 0) GuardRoomWords(b.think + moved);
#endif
  S32(base, object, table);
  S32(base, object + kNameAt, table + 4 * kSlots);
  (void)standin;
  {
    std::unique_lock lock(G().mu);
    // the first of its kind again (a new stage, or the last one is gone): its sound bank is looked for afresh. The game
    // unloads banks with the stage, and a bank that is still there is not loaded twice (hodai_sound.h want_load; body.cpp)
    hodlc::Sounds& own = *kind->setup.sounds;
    if (own.count && std::none_of(G().live.begin(), G().live.end(), [&](const auto& one) { return one.second->kind == kind; })) {
      std::lock_guard bank(own.mu);
      own.path[0] = 0;
      own.bank = hodsnd::Bank();
    }
    in.swap(G().live[object]);   // (one that was here and never ended goes)
  }
}

}  // namespace hod::scriptenemy::dlccopy
bool hod::scriptenemy::DlcCopy(uint32_t object, uint32_t think, const char** base, uint32_t* base_think, int* mode) {
  using namespace dlccopy;
  if (!think || think != G().thunks[1]) return false;   // (kOurs: Think)
  std::shared_lock lock(G().mu);
  const auto it = G().live.find(object);
  if (it == G().live.end()) return false;
  const dlccopy::Kind& k = *it->second->kind;
  *base = k.base->name, *base_think = k.base->think, *mode = k.setup.mode;
  return true;
}
bool hod::scriptenemy::DlcCopyMoves(uint32_t object) {
  using namespace dlccopy;
  std::shared_lock lock(G().mu);
  const auto it = G().live.find(object);
  return it != G().live.end() && it->second->state.begun && it->second->state.e.move >= 0;
}
bool hod::scriptenemy::DlcCopyFalls(uint32_t object) {
  using namespace dlccopy;
  std::shared_lock lock(G().mu);
  const auto it = G().live.find(object);
  return it != G().live.end() && it->second->state.begun && it->second->state.e.gravity == 1;
}
namespace hod::scriptenemy::dlccopy {
static_assert(kOurs[1] == kThink);

void SetPaths(int (*step)(uint8_t*, uint32_t, double, bool, double*, double*), int (*has)(uint8_t*, uint32_t), int (*anim)(uint8_t*, uint32_t, int)) {
  g_path_step = step, g_path_has = has, g_path_anim = anim;
}

bool Of(uint32_t object, std::string* path, uint32_t* vtable) {
  if (!G().any.load(std::memory_order_acquire) && !Alive()) return false;
  std::shared_lock lock(G().mu);
  const auto it = G().live.find(object);
  if (it == G().live.end()) return false;
  if (vtable) *vtable = it->second->state.vt;
  if (path) *path = it->second->kind->path;
  return true;
}

}  // namespace hod::scriptenemy::dlccopy
