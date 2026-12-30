// hodfork: the clone-class registry in the game (clones.h): guest memory, the game's map insert and the hooks.
#include "clones_game.h"

#include <cstring>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <vector>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "bus.h"
#include "clones.h"
#include "clonesai.h"
#include "dlcvar.h"
#include "enemyruns.h"
#include "scriptenemy/dlccopy.h"
#include "wallturn.h"
#include "platform/platform.h"
#include "spawn/spawn.h"

namespace hod::clones {

namespace {

Registry g_registry;
std::filesystem::path g_settings_file;
uint64_t g_settings_sig = 0;
bool g_settings_read = false;

// Guest memory through the runtime's view; an address the host can't reach (not committed, a guard page) reads and
// writes nothing, so a wrong pointer in guest data is a refused read, never a host fault.
class GuestMem final : public Mem {
 public:
  bool Read(uint32_t addr, void* out, uint32_t n) override {
    uint8_t* p = At(addr, n);
    if (!p) return false;
    std::memcpy(out, p, n);
    return true;
  }
  bool Write(uint32_t addr, const void* in, uint32_t n) override {
    uint8_t* p = At(addr, n);
    if (!p) return false;
    std::memcpy(p, in, n);
    return true;
  }

 private:
  static uint8_t* At(uint32_t addr, uint32_t n) {
    if (!addr || !n || uint64_t(addr) + n > 0x100000000ull) return nullptr;
    auto* memory = REX_GUEST_MEMORY();
    if (!memory) return nullptr;
    auto* p = memory->GetView().TranslateVirtual<uint8_t*>(addr);
    return platform::GuestReadable(p, addr, n) ? p : nullptr;  // (each copy, each frame: no VirtualQuery)
  }
};

void Log(const std::vector<std::string>& lines) {
  for (const auto& l : lines) REXLOG_INFO("openhod: {}", l);
}

// One call of the game's insert sub_82378958(r3 = out {iterator, inserted}, r4 = map object, r5 = &{key, value}) on the
// stage enter's thread. The pair and the result live in a frame of our own below the caller's r1 (the stage enter's
// first instruction: nothing below r1 is in use), as the HoD proxy's guest_insert; the call opens its own frame below.
bool GameInsert(uint32_t map, uint32_t key, uint32_t value, bool* inserted) {
  auto* runtime = REX_RUNTIME();
  if (!runtime) return false;
  auto found = runtime->FindFunction(kMapInsert);
  if (!found || !*found) return false;
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (!bound.ctx || !bound.base) return false;
  PPCContext& ctx = *bound.ctx;
  const uint32_t sp0 = ctx.r1.u32;
  const uint32_t area = (sp0 - 0x40) & ~15u;  // (16 bytes: the pair, then the out pair)
  GuestMem m;
  uint8_t probe[0x40];
  if (sp0 < 0x3000 || !m.Read(area - 0x2000, probe, sizeof probe) || !m.Read(area, probe, 0x20)) return false;
  m.St32(area + 0, key);
  m.St32(area + 4, value);
  m.St32(area + 0x10, 0);
  m.St32(area + 0x14, 0);
  const auto saved_r1 = ctx.r1;
  ctx.r1.u64 = area - 0x40;  // (the callee's frames go below our area)
  rex::ppc::Call<void>(ctx, bound.base, **found, area + 0x10, map, area);
  ctx.r1 = saved_r1;
  uint8_t ins = 0;
  m.Ld8(area + 0x14, &ins);
  *inserted = ins != 0;
  return true;
}

bool SettingsText(std::string* text) {
  std::ifstream f(g_settings_file, std::ios::binary);
  if (!f) return false;
  std::ostringstream ss;
  ss << f.rdbuf();
  *text = ss.str();
  return true;
}

void ReadSettings() {
  std::string text;
  const bool present = SettingsText(&text);
  uint64_t sig = 1469598103934665603ull;
  for (unsigned char ch : text) sig = (sig ^ ch) * 1099511628211ull;
  sig ^= present ? 1 : 0;
  if (g_settings_read && sig == g_settings_sig) return;
  g_settings_read = true;
  g_settings_sig = sig;
  if (!present) {
    REXLOG_INFO("openhod: clones: no hodmods\\baseclones.txt (base clones are data only, as their base)");
    g_registry.SetSettings({});
    dlcvar::SetText(std::string());
    wallturn::SetText(std::string());
    enemyruns::SetText(std::string());
    scriptenemy::dlccopy::SetText(std::string());
    return;
  }
  // (recoloured DLC variants' own sprite names: the file's dlcopd lines, dlcvar.h)
  Log(dlcvar::SetText(text));
  // (enlarged copies that turn where a wall stops the body: its wallturn lines, wallturn.h)
  Log(wallturn::SetText(text));
  // (which module a custom enemy's record runs: its runs lines, enemyruns.h)
  Log(enemyruns::SetText(text));
  // (copies of DLC enemies on the official modules: its dlccopy lines, scriptenemy/dlccopy.h)
  Log(scriptenemy::dlccopy::SetText(text));
  Settings s = ParseSettings(text);
  // (the proxy's reader in the behaviour host read the same file just before, clonesai::StageEnter: the clone lines it
  // refused or dropped are dropped here too, so one reader decides; without it, as F4 alone)
  if (clonesai::Reading()) s.KeepOnly([](const std::string& name) { return clonesai::Accepts(name.c_str()); });
  Log(s.log);
  size_t with_uuid = 0;
  for (const auto& c : s.items) with_uuid += c.has_uuid ? 1 : 0;
  REXLOG_INFO("openhod: clones: settings for {} clone(s) read ({} with a uuid line)", s.items.size(), with_uuid);
  g_registry.SetSettings(std::move(s));
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  clonesai::StageEnter();   // (the clones' own settings first: ReadSettings keeps the clone lines it took)
  ReadSettings();
  GuestMem m;
  std::vector<std::string> log;
  g_registry.Sync(m, &GameInsert, &log);
  Log(log);
  return bus::Result::kContinue;
}

bus::Result OnStageLeave(bus::HookCall&, void*) {
  g_registry.StageEnd();
  clonesai::StageLeave();
  return bus::Result::kContinue;
}

bus::Result OnStageUpdate(bus::HookCall&, void*) {
  if (!g_registry.CopyCount()) return bus::Result::kContinue;
  GuestMem m;
  std::vector<std::string> log;
  g_registry.OnStageUpdate(m, &log);
  Log(log);
  return bus::Result::kContinue;
}

// obj: made by the class map's factory for the placed name of this hash
void Made(uint32_t obj, uint32_t hash, uint32_t spawn_mgr) {
  GuestMem m;
  std::vector<std::string> log;
  g_registry.OnFactory(m, obj, hash, spawn_mgr, &log);
  Log(log);
  // (a copy with settings of its own: its class's think and first-update hooks run the proxy's bodies for it)
  if (const int c = obj ? g_registry.ClassOfCopy(m, obj) : -1; c >= 0) clonesai::OnFactory(obj, hash, c);
}

bus::Result OnFactoryDone(bus::HookCall& call, void*) {
  Made(call.reg(0).u32, call.reg(1).u32, call.reg(2).u32);
  return bus::Result::kContinue;
}

bool g_armed = false;   // (set at the start, before any game code runs)

// A spawner's member (sub_8224CA78): the spawn's hook above never sees it
void PoolMemberMade(uint32_t name, uint32_t obj) {
  if (!g_armed || !name || !obj) return;
  GuestMem m;
  char nm[17] = {};
  if (!m.Read(name, nm, 16)) return;
  Made(obj, Fnv1(nm), 0);
}

}  // namespace

void MadeForPool(uint32_t name, uint32_t obj) { PoolMemberMade(name, obj); }

std::set<std::string> OfficialCopyFiles() {
  std::string text;
  if (g_settings_file.empty() || !SettingsText(&text)) return {};
  return scriptenemy::dlccopy::ModuleFiles(text);
}

void Arm(const std::filesystem::path& exe_dir, bool title_update) {
  if (!title_update) {
    REXLOG_WARN("openhod: clones off (the clone hooks are compiled into title update 2 builds only)");
    return;
  }
  g_settings_file = exe_dir / "hodmods" / "baseclones.txt";
  spawn::SetModuleOf(&enemyruns::ModuleOf);
  bus::Owner* owner = bus::RegisterOwner("F4 clones");
  // (order 10: after anything at 0 that wants the stage first; the stage enter is a "before" point, so the class map
  // holds the clones before the stage loads its enemies)
  bus::Subscribe(HookId::StageEnter, owner, 10, &OnStageEnter);
  bus::Subscribe(HookId::StageLeave, owner, 10, &OnStageLeave);
  bus::Subscribe(HookId::StageUpdate, owner, 10, &OnStageUpdate);
  bus::Subscribe(HookId::SpawnFactoryDone, owner, 0, &OnFactoryDone);
  g_armed = true;
  REXLOG_INFO("openhod: clones: armed (base clones are added to the class map at each stage start)");
}

void NewLaunch() {
  g_registry.NewLaunch();
  clonesai::StageLeave();   // (a stage the last launch never left)
}

int ClassOfCopy(uint32_t obj) {
  GuestMem m;
  return g_registry.ClassOfCopy(m, obj);
}

}  // namespace hod::clones

// sub_8224CA78(r3 the enemy's name) -> r3 its object, its handle set: both kinds of spawner (822498E8, 822C69F0) make
// their members here, by the class map's factory as the spawn does (sub_8224C478, the hook spawn_factory_done). A copy
// of a base-game enemy in a spawner is a copy here too (B-fork-spawner-copies-plain).
REX_EXTERN(__imp__sub_8224CA78);
REX_HOOK_RAW(sub_8224CA78) {
  const uint32_t name = ctx.r3.u32;
  __imp__sub_8224CA78(ctx, base);
  const PPCContext keep = ctx;
  hod::clones::MadeForPool(name, keep.r3.u32);
  ctx = keep;
}
