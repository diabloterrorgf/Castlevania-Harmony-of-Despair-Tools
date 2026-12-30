// OpenHoD offline test: the AI in Lua of copies of base-game enemies (behaviour/bh_clonescript.h, T-em-script-enemies step 9), from
// a clone line of hodmods\baseclones.txt to a copy that moves: bcx.h's reader, the hooks' dispatch (bh_clonesai.h), the copies'
// engine (hodai_exe.h) and the behaviour engine. A fake guest, as in test_f5ai.cpp. That a script does what the bytecode did is
// proven in HoD Tools (hodlib/test_clonescript.py), over all of a copy's memory.
#include "gen_harness.h"

#include <filesystem>
#include <fstream>

#define gok env_gok   // (that header's says yes to every address; this guest has holes)
#include "enemybrain_env.h"
#undef gok
static bool gok(uint8_t* base, uint32_t a, uint32_t n, uint32_t align = 4) {
  if (!a || (a & (align - 1)) || uint64_t(a) + n > 0x100000000ull) return false;
  MEMORY_BASIC_INFORMATION m;
  const uint8_t* p = base + a;
  if (!VirtualQuery(p, &m, sizeof m) || m.State != MEM_COMMIT || (m.Protect & (PAGE_NOACCESS | PAGE_GUARD))) return false;
  return p + n <= static_cast<const uint8_t*>(m.BaseAddress) + m.RegionSize;
}

static uint64_t& reg(void* ctx, int n) {
  const int i = n == 3 ? 0 : n == 0 ? 1 : n == 1 ? 2 : n == 2 ? 3 : n;
  return static_cast<uint64_t*>(ctx)[i];
}
static void st32(uint8_t* base, uint32_t a, uint32_t v) { *reinterpret_cast<uint32_t*>(base + a) = _byteswap_ulong(v); }

#include "../behaviour/bh_clonesai.h"
#include "../behaviour/bh_clonescript.h"

static void host_any(void*, uint8_t*) {}
static BcxPPCFunc cai_host_fn(uint32_t) { return &host_any; }
static const wchar_t* cai_host_dir() { return g_dir; }
static uint32_t cai_stack_limit(void*, uint8_t*) { return 0; }
static int g_own = 0;   // the class's own think ran
static void own_think(void*, uint8_t*) { ++g_own; }
static BcxPPCFunc cai_imp(uint32_t) { return &own_think; }

namespace {

uint8_t* g_base;
void Commit(uint32_t a, uint32_t n) {
  if (!VirtualAlloc(g_base + (a & ~0xFFFu), ((a & 0xFFFu) + n + 0xFFF) & ~0xFFFu, MEM_COMMIT, PAGE_READWRITE)) std::exit(2);
}
int Cls(const char* n) {
  for (int c = 0; c < kNumBase; c++)
    if (!strcmp(kCaiClasses[c].name, n)) return c;
  return -1;
}
bool Logged(const char* s) { return g_log.find(s) != std::string::npos; }
std::string Hex(const std::string& s) {
  std::string out;
  for (const unsigned char c : s) {
    char b[3];
    snprintf(b, sizeof b, "%02x", c);
    out += b;
  }
  return out;
}
std::string Json(const std::string& lua, const std::string& more = "") {
  std::string q;
  for (const char c : lua) q += c == '\n' ? std::string("\\n") : c == '"' ? std::string("\\\"") : std::string(1, c);
  return "{\"id\":\"copy\",\"lua\":\"" + q + "\"" + more + "}";
}
void Settings(const std::string& lines) {
  g_log.clear();
  std::ofstream(std::filesystem::path(g_dir) / "hodmods" / "baseclones.txt", std::ios::binary) << "engine 3\n" << lines;
  cai_stage_enter(g_base);
}
constexpr uint32_t kObj = 0x40000000, kRec = kObj + 0x20000;
void MakeObj(int c, const char* name, uint32_t handle) {
  memset(g_base + kObj, 0, 0x21000);
  st32(g_base, kObj, kCaiClasses[c].vtable);
  st32(g_base, kObj + hodexe::kHandle, handle);
  st32(g_base, kObj + hodexe::kRecord, kRec);
  strncpy(reinterpret_cast<char*>(g_base) + kRec + 0x50, name, 16);
  g_base[kObj + hodexe::kActivated] = 1;
  hodexe::stf(g_base, kObj + hodexe::kPosX, 500), hodexe::stf(g_base, kObj + hodexe::kPosY, 300);
  hodexe::stf(g_base, kObj + hodexe::kHp, 40), hodexe::stf(g_base, kObj + hodexe::kHpMax, 40);
  hodexe::stf(g_base, kObj + hodexe::kAttack, 12), hodexe::stf(g_base, kObj + hodexe::kGravityK, 1);
  EXPECT(cai_factory(g_base, kObj, fnv1(name), c), "%s is routed", name);
}
void Think(int c, int n = 1) {
  for (; n > 0; --n) {
    PPCContext ctx{};
    ctx.r1.u64 = 0x30018000;
    ctx.r3.u64 = kObj;
    ctx.f1.f64 = 1.0 / 60;
    bh::budget_new_frame();
    cai_wrap(0, kCaiClasses[c].think, &ctx, g_base, &own_think);
    EXPECT(ctx.r3.u32 == kObj && ctx.r1.u32 == 0x30018000, "the registers are the caller's again");
  }
}
float Vx() { return hodexe::ldf(g_base, kObj + hodexe::kVelX); }

const char* const kWalk =
    "local it = hod.enemy('copy')\nit.first = 'go'\n"
    "function it.states.go(me) me:velocity(60, 0) me:wait(0.1) return 'back' end\n"
    "function it.states.back(me) me:velocity(me:setting('Slow') == 1 and -30 or -60, 0) me:wait(5) end\n";

void Lives() {
  const int z = Cls("zombi");
  const std::string settings = ",\"settings\":[[\"Slow\",\"field(4096, u8)\"]]";
  Settings("clone zombi.310 1 0 lua:" + Hex(Json(kWalk, settings)) + "\nclone zombi.311 2 0 lua:" + Hex(Json(kWalk, settings)) + "\n");
  EXPECT(bcx_cfg_of("zombi.310") >= 0 && bcx_cfg_of("zombi.311") >= 0 && Logged("zombi.310: AI beside its own (Lua)") && ep_copy_mode("zombi.311") == 2, "%s", g_log.c_str());
  for (const char* name : {"zombi.310", "zombi.311"}) {
    const bool beside = name[8] == '0';
    MakeObj(z, name, 0xA1);
    g_base[kObj + 4096] = 1;
    g_own = 0;
    Think(z);
    EXPECT(Vx() == 60 && g_own == beside, "%s goes: %g, its own think ran %d times", name, Vx(), g_own);
    Think(z, 5);
    EXPECT(Vx() == 60, "%s waits: %g", name, Vx());
    Think(z, 3);
    EXPECT(Vx() == -30 && g_own == (beside ? 9 : 0), "%s turns back as its setting says: %g", name, Vx());
  }
  // another object at its place: a script life of its own
  MakeObj(z, "zombi.310", 0xA2);
  Think(z);
  EXPECT(Vx() == 60, "a new one starts anew: %g", Vx());
  // the settings read again while it lives
  Settings("clone zombi.310 1 0 lua:" + Hex(Json("local it = hod.enemy('copy')\nfunction it.states.s(me) me:velocity(12, 0) end\n")) + "\n");
  Think(z);
  EXPECT(Vx() == 12, "new settings: %g", Vx());
}

void Mistakes() {
  const int z = Cls("zombi");
  const std::string good = Json(kWalk);
  struct Row { std::string program; const char* says; };
  for (const Row& r : {Row{"lua:", "its description is damaged"}, Row{"lua:zz", "it is damaged"}, Row{"lua:7b7", "it is damaged"}, Row{"lua:" + Hex("[1]"), "its description is damaged"},
                       Row{"lua:" + Hex("{\"id\":\"copy\"}"), "has no script"}, Row{"lua:" + Hex(good.substr(0, good.size() / 2)), "its description is damaged"},
                       Row{"lua:" + Hex(Json("local x = = 1")), "unexpected symbol"}, Row{"lua:" + Hex(Json(kWalk, ",\"anims\":5")), "\"anims\" must be a list"},
                       Row{"lua:" + Hex(Json(kWalk, ",\"settings\":[[1,2]]")), "\"settings\""}, Row{"lua:" + Hex(Json(kWalk, ",\"limits\":{\"x\":1}")), "\"limits\" has no \"x\""}}) {
    Settings("clone zombi.310 1 0 " + r.program + "\ngravity zombi.310 1.50\npoke zombi.310 EC 01\n");
    const int i = bcx_cfg_of("zombi.310");   // (its base's own AI, and everything else that is its own)
    EXPECT(i >= 0 && g_bcx.cfg[i].mode == 0 && !g_bcx.cfg[i].script && g_bcx.cfg[i].gravity == 1.5f && g_bcx.cfg[i].boss == 1 &&
               Logged("zombi.310: its script does not run, its base's own AI does: ") && Logged(r.says), "%s: %s", r.says, g_log.c_str());
  }
  // a script that makes a mistake while it runs: the enemy is its base again, with what the script had changed put back
  for (const int mode : {1, 2}) {
    Settings("clone zombi.310 " + std::to_string(mode) + " 0 lua:" +
             Hex(Json("local it = hod.enemy('copy')\nfunction it.states.s(me) me:harmless(true) me:gravity(false) me:walls(false) me:velocity(0, -60) me:opacity(0) me:offset(9, 9) me:wait(0.1) me.x.y = 1 end\n")) + "\n");
    MakeObj(z, "zombi.310", 0xA3);
    g_base[kObj + hodexe::kGravityOn] = g_base[kObj + hodexe::kCollide] = 1;
    const uint32_t list = kObj + 0x1F000, sprite = list + 0x100;   // (one sprite, half see-through)
    st32(g_base, kObj + hodexe::kSprites + 4, list), st32(g_base, kObj + hodexe::kSprites + 8, list + 4), st32(g_base, list, sprite), st32(g_base, sprite + 4, sprite + 0x200);
    const uint32_t vt = list + 0x800;   // (the game's own sprite functions: only on such a one does the engine change the picture)
    st32(g_base, sprite, vt), st32(g_base, vt + 0x20, hodexe::kFnSprShow), st32(g_base, vt + 0x38, hodexe::kFnSprOffBox), st32(g_base, vt + 0x64, hodexe::kFnSprRot),
        st32(g_base, vt + 0x8C, hodexe::kFnSprColor);
    g_base[sprite + hodexe::kSprColor + 3] = 128, g_base[sprite + hodexe::kSprVisible] = 1;
    g_own = 0;
    Think(z);
    EXPECT(hodexe::ldf(g_base, kObj + hodexe::kAttack) == 0 && !g_base[kObj + hodexe::kGravityOn] && !g_base[kObj + hodexe::kCollide] && hodexe::ldf(g_base, kObj + hodexe::kVelY) == -60 &&
               g_base[sprite + hodexe::kSprColor + 3] == 0, "mode %d: harmless, without gravity and walls, unseen", mode);
    Think(z, 20);
    const int ran = g_own;
    EXPECT(g_base[kObj + hodexe::kGravityOn] == 1 && g_base[kObj + hodexe::kCollide] == 1 && hodexe::ldf(g_base, kObj + hodexe::kVelY) == 0 &&
               g_base[sprite + hodexe::kSprColor + 3] == 128 && hodexe::ldf(g_base, sprite + hodexe::kSprOffX) == 0, "mode %d: all of it goes back (gravity %d, walls %d, vy %g, alpha %d)", mode,
           g_base[kObj + hodexe::kGravityOn], g_base[kObj + hodexe::kCollide], hodexe::ldf(g_base, kObj + hodexe::kVelY), g_base[sprite + hodexe::kSprColor + 3]);
    EXPECT(hodexe::ldf(g_base, kObj + hodexe::kAttack) == 12 && Logged("attempt to index a nil value"), "mode %d: it hurts again (%g): %s", mode,
           hodexe::ldf(g_base, kObj + hodexe::kAttack), g_log.c_str());
    hodexe::stf(g_base, kObj + hodexe::kVelX, 33);
    Think(z, 10);
    EXPECT(g_own == ran + 10 && Vx() == 33, "mode %d: its base's own think runs, nothing else (%d of 10, %g)", mode, g_own - ran, Vx());
  }
}

// A demon's body is a part of its own, and nothing but the AI writes its looks after it has loaded
void DemonPart() {
  const int d = Cls("thdm");
  g_bcx.dm_sync_ok[d] = g_bcx.dm_look_ok = true, g_bcx.dm_latch = g_bcx.dm_step = &host_any;
  Settings("clone thdm.310 2 0 lua:" +
           Hex(Json("local it = hod.enemy('copy')\nfunction it.states.s(me) me:opacity(0) me:scale(3) me:rotate(90) me:wait(0.1) me.x.y = 1 end\n")) + "\n");
  MakeObj(d, "thdm.310", 0xA4);
  const uint32_t part = kObj + 0x1E000, data = part + 0x100, joints = part + 0x200, joint = part + 0x300;
  st32(g_base, kObj + hodexe::kDmPart, part), st32(g_base, part + hodexe::kDmLoad, 3), st32(g_base, part + hodexe::kDmData, data), st32(g_base, part + hodexe::kDmJoints, joints);
  g_base[data + hodexe::kDmDataJoints] = 2;
  for (uint32_t i = 0; i < 2; i++) st32(g_base, joints + 4 * i, joint + 0x40 * i), g_base[joint + 0x40 * i + hodexe::kDmJointColor + 3] = uint8_t(255 - 55 * i);
  hodexe::stf(g_base, part + hodexe::kDmScale, 1), hodexe::stf(g_base, part + hodexe::kDmScale + 4, 1);
  const auto alpha = [&](uint32_t i) { return int(g_base[joint + 0x40 * i + hodexe::kDmJointColor + 3]); };
  const auto angle = [&] { return g_base[part + hodexe::kDmAngle] << 8 | g_base[part + hodexe::kDmAngle + 1]; };
  Think(d, 2);
  EXPECT(alpha(0) == 0 && alpha(1) == 0 && hodexe::ldf(g_base, part + hodexe::kDmScale) == 3 && angle() != 0, "the demon's part: unseen, large, turned (%d, %g, %d): %s", alpha(0),
         hodexe::ldf(g_base, part + hodexe::kDmScale), angle(), g_log.c_str());
  Think(d, 20);
  EXPECT(Logged("attempt to index a nil value") && alpha(0) == 255 && alpha(1) == 200 && hodexe::ldf(g_base, part + hodexe::kDmScale) == 1 &&
             hodexe::ldf(g_base, part + hodexe::kDmScale + 4) == 1 && angle() == 0, "the demon's part as before (%d, %d, %g, %d)", alpha(0), alpha(1),
         hodexe::ldf(g_base, part + hodexe::kDmScale), angle());
}

// Beside its own AI: a script's move waits while the enemy's own attack or leap flies to its place (bcx.h's kOwnTrip, each
// class with its code words as the game has them; B-em-preset-stops-own-flight)
void OwnFlights() {
  const auto code_is = [](uint32_t at, uint32_t word) { return gok(g_base, at, 4) && ld32(g_base, at) == word; };
  bcx_check_trips(code_is);
  for (const OwnTripClass& t : kOwnTrip) EXPECT(!g_bcx.trip_ok[Cls(t.name)], "%s: no code, no wait", t.name);
  for (const OwnTripClass& t : kOwnTrip)
    for (const TurnSite& s : t.site)
      if (s.at) Commit(s.at, 4), st32(g_base, s.at, s.word);
  bcx_check_trips(code_is);
  const std::string stand = "local it = hod.enemy('copy')\nfunction it.states.s(me) me:velocity(0, 0) end\n";
  for (const OwnTripClass& t : kOwnTrip) {
    const int c = Cls(t.name);
    EXPECT(c >= 0 && g_bcx.trip_ok[c], "%s: its words", t.name);
    if (c < 0) continue;
    const std::string name = std::string(t.name) + ".310";
    Settings("clone " + name + " 1 0 lua:" + Hex(Json(stand)) + "\n");
    const auto speed = [&](uint32_t state, uint32_t sub) {
      MakeObj(c, name.c_str(), 0xB0);
      st32(g_base, kObj + t.w.state_off, state);
      if (t.w.sub_off) st32(g_base, kObj + t.w.sub_off, sub);
      hodexe::stf(g_base, kObj + hodexe::kVelX, 90), hodexe::stf(g_base, kObj + hodexe::kVelY, 90);
      Think(c);
      // (vertical: sideways the script's move goes on)
      EXPECT(Vx() == (t.w.vertical ? 0 : hodexe::ldf(g_base, kObj + hodexe::kVelY)), "%s state %u: sideways %g", t.name, state, Vx());
      return hodexe::ldf(g_base, kObj + hodexe::kVelY);
    };
    int sub = 0;
    while (t.w.sub_off && !(t.w.subs >> sub & 1)) sub++;
    for (uint32_t s = 0; s < 32; s++) {
      const bool flies = t.w.states >> s & 1;
      EXPECT(speed(s, sub) == (flies ? 90 : 0), "%s state %u: %g: %s", t.name, s, hodexe::ldf(g_base, kObj + hodexe::kVelY), g_log.c_str());
      if (flies && t.w.sub_off) EXPECT(speed(s, sub + 1) == 0, "%s state %u, another sub-state: %g", t.name, s, hodexe::ldf(g_base, kObj + hodexe::kVelY));
    }
    for (const uint32_t at : t.w.at)
      if (at) EXPECT(speed(at, 0) == 90, "%s in %08X: %g", t.name, at, hodexe::ldf(g_base, kObj + hodexe::kVelY));
    // one word another way: the script's move counts everywhere, as before
    st32(g_base, t.site[0].at, t.site[0].word ^ 1);
    bcx_check_trips(code_is);
    EXPECT(!g_bcx.trip_ok[c] && Logged(t.name), "%s: another word", t.name);
    st32(g_base, t.site[0].at, t.site[0].word);
    bcx_check_trips(code_is);
  }
}

}  // namespace

int main() {
  g_base = static_cast<uint8_t*>(VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_READWRITE));
  if (!g_base || !bh::enemy_engine_ready()) return 2;
  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  const std::filesystem::path dir = std::filesystem::path(tmp) / (L"openhod_test_clonescript_" + std::to_wstring(GetCurrentProcessId()));
  std::filesystem::create_directories(dir / "hodmods");
  wcsncpy_s(g_dir, (dir.wstring() + L"/").c_str(), _TRUNCATE);   // (a slash: std::filesystem takes no other on Linux)
  Commit(0x30000000, 0x20000), Commit(kObj, 0x21000);
  for (int c = 0; c < kNumBase; c++) {
    Commit(kCaiClasses[c].vtable, 0x200);
    st32(g_base, kCaiClasses[c].vtable + 8, kCaiClasses[c].vt8), st32(g_base, kCaiClasses[c].vtable + 112, kCaiClasses[c].think);
  }
  bh::clone_scripts_on([](const char*) { return -1; }, &log_line);
  Lives();
  g_bcx.pic_ok = true;   // (a sprite's colour and place: the code words that say so are not in this guest)
  Mistakes();
  DemonPart();
  OwnFlights();
  std::error_code ec;
  std::filesystem::remove_all(dir, ec);
  if (g_fail) return std::printf("%d FAILED\n", g_fail), 1;
  std::printf("copies with an AI in Lua: all passed\n");
  return 0;
}
