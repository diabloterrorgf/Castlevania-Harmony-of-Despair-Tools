// OpenHoD: looks in a lobby (looks_net.h).
#include "looks_net.h"

#include <atomic>
#include <cstring>
#include <mutex>

#include "../net/char_tail.h"
#include "../ports/port_common.h"

namespace hod::chars::looks {
namespace {

namespace ct = hod::net::chartail;

std::atomic<OwnLookFn> g_own{nullptr};
std::atomic<HostSelfFn> g_self{nullptr};
std::atomic<StatingFn> g_stating{nullptr};

// The last pick a guest sent this host. Kept with the member that sent it, so the host's own pick never takes it.
struct RemotePick {
  bool set = false;
  uint32_t member = 0, host = 0;
  Uuid look;
};
// The host's own granted pick: its look stands for the host while OwnLook still says `before` (the commit hasn't landed).
struct OwnGrant {
  bool set = false;
  Uuid look, before;
};
std::mutex g_mu;
RemotePick g_pick;
OwnGrant g_grant;

RemotePick PickOf(uint32_t member) {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_pick.set && g_pick.member == member ? g_pick : RemotePick{};
}

void ForgetPick() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_pick = RemotePick{};
}

int HostSelf() {
  const HostSelfFn fn = g_self.load();
  return fn ? fn() : -1;
}

// What the host wears for the check: its granted look until the commit changes OwnLook, then OwnLook.
Uuid OwnWorn(uint8_t* base) {
  const Uuid now = OwnLook(base);
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_grant.set && now == g_grant.before) return g_grant.look;
  g_grant = OwnGrant{};
  return now;
}

// Who picks: the host itself (`own`), or a guest whose pick message (`remote`, unset when none was heard) is decided.
struct Picker {
  bool own;
  RemotePick remote;
  int host;  // the host's member id; -1: not known
};
Picker WhoPicks(uint32_t picker) {
  const uint32_t who = picker & 0xFF;
  const int self = HostSelf();
  const RemotePick heard = PickOf(who);
  const bool own = self >= 0 ? who == uint32_t(self) : !heard.set;
  return {own, own ? RemotePick{} : heard, self >= 0 ? self : heard.set ? int(heard.host) : -1};
}

}  // namespace

void SetOwnLook(OwnLookFn fn) { g_own.store(fn); }

void SetHostSelf(HostSelfFn fn) { g_self.store(fn); }

Uuid OwnLook(uint8_t* base) {
  const OwnLookFn fn = g_own.load();
  return fn ? fn(base) : Uuid{};
}

void SetStating(StatingFn fn) { g_stating.store(fn); }

Uuid StateOwnLook(uint8_t* base) {
  const Uuid look = OwnLook(base);
  OwnWorn(base);  // (the commit's message: the granted pick is worn now, so its grant ends here and not in a later lobby)
  if (const StatingFn fn = g_stating.load()) fn(base, look);
  return look;
}

void AddPick(PPCContext& ctx, uint8_t* base) {
  if (ctx.r3.u32 != 5 || ctx.r5.u32 != ct::kPickStock) return;
  const Uuid look = Pending();
  for (uint32_t i = 0; i < ct::kLookBytes; ++i) port::S8(base, ctx.r4.u32 + ct::kPickStock + i, look.b[i]);
  ctx.r5.u64 = ct::kPickBytes;
}

Heard Receive(uint32_t member, uint32_t type, const uint8_t* data, uint32_t len, int host, Uuid* look) {
  if (type != 5 || !data || len < 2) return Heard::kNothing;
  const bool states = ct::StockLength(type, data, len) != 0;
  if (!states && !(data[0] == 0 && data[1] == 2)) return Heard::kNothing;
  Uuid u;
  if (const int at = ct::LookOffset(type, data, len); at >= 0) std::memcpy(u.b, data + at, sizeof u.b);
  *look = u;
  if (states) {
    SetMember(member, u);
    return Heard::kMember;
  }
  if (host < 0) {  // (a pick goes to everyone; only the host's game reads it)
    ForgetPick();
    return Heard::kNothing;
  }
  std::lock_guard<std::mutex> lock(g_mu);
  g_pick = {true, member, uint32_t(host), u};
  return Heard::kPick;
}

void MemberLeft(uint32_t member) {
  ForgetMember(member);
  if (PickOf(member).set) ForgetPick();
}

void LobbyOver() {
  ClearMembers();
  ForgetPick();
  std::lock_guard<std::mutex> lock(g_mu);
  g_grant = OwnGrant{};
}

uint32_t PickColor(uint8_t* base, uint32_t record, uint32_t picker, uint32_t color) {
  const uint32_t member = port::L8(base, record);
  const Picker p = WhoPicks(picker);
  const Uuid wanted = p.own ? Pending() : p.remote.look;
  // (this PC states itself to the others only, so its own look isn't among the members')
  const Uuid worn = p.host >= 0 && member == uint32_t(p.host) ? OwnWorn(base) : MemberLook(member);
  if (wanted.IsNil() && worn.IsNil()) return port::L8(base, record + 2);
  return wanted == worn && !IsCustom(wanted) ? color : ~color;
}

void PutPickColor(uint8_t* base, uint32_t at, uint32_t color, uint32_t picker) {
  port::S8(base, at, uint8_t(color));
  const Picker p = WhoPicks(picker);
  if (p.own) {
    const Uuid look = Pending(), before = OwnLook(base);
    std::lock_guard<std::mutex> lock(g_mu);
    g_grant = {true, look, before};
  } else if (p.remote.set) {
    SetMember(p.remote.member, p.remote.look);
  }
}

}  // namespace hod::chars::looks
