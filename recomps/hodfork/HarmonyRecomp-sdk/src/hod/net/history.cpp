// openhod: the online position history rings (history.h, OPENHOD_NETPOS_DESIGN.md §1.6).
#include "history.h"

#include <mutex>

namespace hod::net::history {

namespace {

struct Store {
  std::mutex mu;
  uint32_t owner = 0;  // the G the rings belong to
  Ring local;
  std::array<Ring, kSlots> remote;

  // Under mu: a call for another G than the rings hold starts that G from empty rings.
  void Bind(uint32_t g) {
    if (g == owner) return;
    owner = g;
    local.Clear();
    for (Ring& r : remote) r.Clear();
  }
};

Store& S() {
  static Store s;
  return s;
}

}  // namespace

void Reset(uint32_t g) {
  Store& s = S();
  std::lock_guard<std::mutex> lock(s.mu);
  s.owner = g;
  s.local.Clear();
  for (Ring& r : s.remote) r.Clear();
}

void PushLocal(uint32_t g, NetPos v) {
  Store& s = S();
  std::lock_guard<std::mutex> lock(s.mu);
  s.Bind(g);
  s.local.Push(v);
}

void PushRemote(uint32_t g, uint32_t slot, NetPos v) {
  if (slot >= kSlots) return;
  Store& s = S();
  std::lock_guard<std::mutex> lock(s.mu);
  s.Bind(g);
  s.remote[slot].Push(v);
}

Ring Local(uint32_t g) {
  Store& s = S();
  std::lock_guard<std::mutex> lock(s.mu);
  s.Bind(g);
  return s.local;
}

Ring Remote(uint32_t g, uint32_t slot) {
  Store& s = S();
  std::lock_guard<std::mutex> lock(s.mu);
  s.Bind(g);
  return slot < kSlots ? s.remote[slot] : Ring{};
}

}  // namespace hod::net::history

// The packer's ABI (sub_8243F648): r3 = out word, r4 = two f32. Only the call at 0x8247AB44 comes here, and that block
// runs only with G != 0 (0x8247AB34); G is read again so the function stands on its own.
extern "C" void HodNetHistory_SampleLocal(PPCContext& __restrict ctx, uint8_t* base) {
  namespace g = hod::net::guest;
  const uint32_t out = ctx.r3.u32, in = ctx.r4.u32;
  const float x = g::LF(base, in), y = g::LF(base, in + 4);
  const uint32_t owner = g::L32(base, hod::net::history::kOwnerPtr);
  if (owner != 0) hod::net::history::PushLocal(owner, hod::net::NetPos::Encode(x, y));
  g::S32(base, out, hod::net::Pack16(x, y));
}
