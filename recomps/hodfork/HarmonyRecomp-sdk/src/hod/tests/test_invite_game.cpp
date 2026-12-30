// openhod: the lobby's invite entries (ports/invite.h) on a fake lobby page: what is copied, the window's words and text, that
// it is one window at a time, that A closes it and frees it once, and what the players' bar sees meanwhile.
#include "gen_harness.h"

#include <cstdio>
#include <string>
#include <vector>

#include "../../online_page.h"
#include "../ports/invite.h"
#include "../ports/online_page_game.h"
#include "../textkeys.h"

namespace tk = hod::textkeys;
using online::game::Now;

namespace {

constexpr u32 kPage = 0x40010000, kHeap = 0x40020000, kScene = 0x5A5A, kStack = 0x40100000, kStackSize = 0x10000;

int g_failures = 0;
#define CHECK(x) ((x) ? void() : (++g_failures, void(std::printf("FAIL line %d: %s\n", __LINE__, #x))))

gen_harness::GuestMem* g_m = nullptr;
u32 g_next = kHeap;
bool g_no_memory = false;
u32 g_answer = 0;
std::vector<u32> g_sounds, g_ended, g_still, g_moves;
std::vector<std::string> g_copied;
Now g_now;

u32 Alloc(u32 n) {
  const u32 at = g_next;
  g_next += (n + 15) & ~15u;
  return at;
}

}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(sub_825FC4B0) {
  CHECK(ctx.r3.u32 == g_m->R32(0x828F5778 + 4) && ctx.r4.u32 == 4 && ctx.r5.u32 == 0);
  ctx.r3.u64 = g_no_memory ? 0 : Alloc(ctx.r4.u32);
}
FAKE(sub_823DDBA0) { g_m->W32(ctx.r3.u32, Alloc(52)); }
FAKE(sub_823DDC70) {
  CHECK(g_m->R32(ctx.r3.u32) != 0);
  ctx.r3.u64 = g_answer;
}
FAKE(sub_823DBB88) {
  CHECK(g_m->R32(ctx.r3.u32) != 0);  // (never twice)
  g_m->W32(ctx.r3.u32, 0);
  g_ended.push_back(ctx.r3.u32);
}
FAKE(sub_823DC270) { g_sounds.push_back(ctx.r3.u32); }
FAKE(sub_823DC940) { g_moves.push_back(ctx.r3.u32); }
FAKE(sub_823DCA50) {
  CHECK(ctx.f1.f64 == 0.5);
  g_still.push_back(ctx.r3.u32);
}

namespace online::game {
Now Look() { return g_now; }
}  // namespace online::game
namespace hod::onlinepage {
void CopyText(const std::string& text) { g_copied.push_back(text); }
}  // namespace hod::onlinepage

namespace {

namespace invite = hod::invite;
using State = Now::State;

void Clear() { g_sounds.clear(), g_ended.clear(), g_still.clear(), g_moves.clear(), g_copied.clear(), g_answer = 0; }

void One(const invite::Lobby& lobby, const Now& now, const std::string& copied, tk::ForkText text) {
  Clear();
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x100);
  uint8_t* base = g_m->base();
  g_now = now;
  const u32 hand = Alloc(4), rec = Alloc(32);
  g_m->W32(hand, rec);
  g_m->W32(kPage + lobby.state, 1);
  g_m->W32(kPage + lobby.window, 0);
  g_m->W32(kPage + lobby.scene, kScene);
  g_m->W32(kPage + lobby.hand, hand);

  CHECK(!invite::Window(c, base, kPage, lobby));  // (none is up: the list reads its buttons)
  CHECK(invite::StateForBar(base, kPage, lobby) == 1);
  invite::Press(c, base, kPage, lobby);
  CHECK(copied.empty() ? g_copied.empty() : g_copied == std::vector<std::string>{copied});
  CHECK(g_sounds == std::vector<u32>{copied.empty() ? 3u : 4u});
  const u32 window = g_m->R32(kPage + lobby.window);
  CHECK(window != 0);
  if (!window) return;
  const u32 w = g_m->R32(window);
  CHECK(g_m->R32(w) == tk::ForkId(text) && g_m->R8(w + 8) == 1 && g_m->R32(w + 12) == kScene && g_m->R32(w + 24) == 1);
  CHECK(g_still == std::vector<u32>{hand} && g_moves.empty());

  // up: the list waits, the bar takes the page for one with a question; a second press changes nothing
  CHECK(invite::Window(c, base, kPage, lobby) && g_m->R32(kPage + lobby.window) == window);
  CHECK(invite::StateForBar(base, kPage, lobby) == 2 && g_m->R32(kPage + lobby.state) == 1);
  invite::Press(c, base, kPage, lobby);
  CHECK(g_m->R32(kPage + lobby.window) == window && g_copied.size() == (copied.empty() ? 0u : 1u) && g_sounds.size() == 1);
  // A: gone, freed once, the hand moves again; that frame is not the list's, the next one is
  g_answer = 1;
  CHECK(invite::Window(c, base, kPage, lobby));
  CHECK(g_m->R32(kPage + lobby.window) == 0 && g_ended == std::vector<u32>{window} && g_moves == std::vector<u32>{rec});
  CHECK(!invite::Window(c, base, kPage, lobby) && g_ended.size() == 1);
  g_m->W32(kPage + lobby.state - 4, 1);  // (down, as the page steps it)
  invite::OnlyRow(base, kPage, lobby);
  CHECK(g_m->R32(kPage + lobby.state - 4) == 0 && g_m->R32(kPage + lobby.state) == 1);
  CHECK(invite::StateForBar(base, kPage, lobby) == 1);
}

void All() {
  Now steam;
  steam.state = State::kOpen, steam.host = steam.steam = true, steam.lobby = 109775241234567890ull;
  Now both = steam;
  both.join = "192.0.2.7:47661#ABCDEFGH";
  Now direct;
  direct.state = State::kIn, direct.host = true, direct.join = both.join;
  Now home = direct;
  home.lan_only = true;
  Now guest;
  guest.state = State::kIn;
  Now starting = steam;
  starting.state = State::kStarting, starting.lobby = 0;
  Now coded;
  coded.state = State::kOpen, coded.host = coded.code = true, coded.join = "K7QM-4XTR-9BHD";
  for (const auto& lobby : {invite::kHost, invite::kGuest}) {
    One(lobby, coded, coded.join, tk::ForkText::kInviteRoomCode);
    One(lobby, steam, "109775241234567890", tk::ForkText::kInviteRoom);
    One(lobby, both, "109775241234567890", tk::ForkText::kInviteRoomAndCode);
    One(lobby, direct, direct.join, tk::ForkText::kInviteCode);
    One(lobby, home, direct.join, tk::ForkText::kInviteHomeCode);
    One(lobby, guest, "", tk::ForkText::kInviteHostHasIt);
    One(lobby, starting, "", tk::ForkText::kInviteNotYet);
    One(lobby, Now{}, "", tk::ForkText::kInviteOffline);
  }
  // no memory for a window: nothing is up, so the list goes on
  Clear();
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x100);
  g_now = steam, g_no_memory = true;
  invite::Press(c, g_m->base(), kPage, invite::kHost);
  CHECK(g_m->R32(kPage + invite::kHost.window) == 0 && !invite::Window(c, g_m->base(), kPage, invite::kHost));
  // the page's own question (state 2) is not ours: the bar sees what is there
  g_m->W32(kPage + invite::kHost.state, 2);
  CHECK(invite::StateForBar(g_m->base(), kPage, invite::kHost) == 2);
  g_m->W32(kPage + invite::kHost.state, 0);
  g_m->W32(kPage + invite::kHost.window, kHeap);
  CHECK(invite::StateForBar(g_m->base(), kPage, invite::kHost) == 0);
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_m = &mem;
  mem.Map(kPage, 0x1000);
  mem.Map(kHeap, 0x10000);
  mem.Map(kStack, kStackSize);
  mem.Map(0x828F5000, 0x1000);
  mem.Map(0x82103000, 0x1000);
  mem.W32(0x828F5778 + 4, 0x1234);
  mem.W32(0x821030C8, 0x3F000000);  // 0.5
  All();
  std::printf(g_failures ? "test_invite_game: %d FAILED\n" : "test_invite_game: ok\n", g_failures);
  return g_failures ? 1 : 0;
}
