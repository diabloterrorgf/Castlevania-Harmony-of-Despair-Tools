// OpenHoD online: a cleared chapter leads the whole room into another (chain.h).
#include "chain.h"

#include <cstring>

namespace online::game::chain {

// Wire: u8 what, 16 bytes UUID, u8 the name's bytes, the name (UTF-8)
std::vector<uint8_t> Encode(const Msg& m) {
  std::string who = m.who.substr(0, kMaxName);
  while (who.size() < m.who.size() && !who.empty() && (m.who[who.size()] & 0xC0) == 0x80) who.pop_back();   // (no half letter)
  std::vector<uint8_t> out{uint8_t(m.what)};
  out.insert(out.end(), m.chapter.b, m.chapter.b + 16);
  out.push_back(uint8_t(who.size()));
  out.insert(out.end(), who.begin(), who.end());
  return out;
}

bool Decode(const uint8_t* data, size_t size, Msg* out) {
  if (size < 18 || data[0] < uint8_t(What::kGo) || data[0] > uint8_t(What::kLacks) || data[17] > kMaxName || size != 18u + data[17]) return false;
  Msg m;
  m.what = What(data[0]);
  std::memcpy(m.chapter.b, data + 1, 16);
  m.who.assign(reinterpret_cast<const char*>(data + 18), data[17]);
  if (m.what != What::kOff && m.chapter.IsNil()) return false;
  *out = std::move(m);
  return true;
}

Do Host::Step(const View& v, bool by_itself) {
  if (!on_) return Do::kNothing;
  if (!v.host) return on_ = false, Do::kDrop;
  const bool back = page_ && (v.page != page_ || v.now - seen_ > kAway);
  seen_ = v.now;
  if (v.all_ready && !v.admitting) {
    if (!all_since_) all_since_ = v.now;
    all_seen_ = v.now;
  } else if (v.admitting || v.now - all_seen_ > kBlink) {
    all_since_ = 0;
  }
  if (v.admitting || back) since_ = v.now;   // (the host was busy elsewhere: the others get their time again)
  if (!all_since_ && v.now - since_ >= kHostLimit) return on_ = false, Do::kDrop;
  if (v.page != page_ || back) page_ = v.page, was_ready_ = false;   // (character select and back, or somebody was let in: a new page, not ready)
  if (was_ready_ && !v.ready) return on_ = false, Do::kDrop;  // (the host took it back)
  if (!v.idle) return Do::kNothing;
  if (!v.chosen) return Do::kChoose;
  if (v.admitting || !v.lobby) return Do::kNothing;
  if (!v.ready) return was_ready_ = true, Do::kReady;
  was_ready_ = true;
  return v.all_ready && by_itself && v.now - all_since_ >= kBeforeStart ? Do::kStart : Do::kNothing;
}

Do Guest::Step(const View& v) {
  if (!on_) return Do::kNothing;
  if (v.now - since_ >= kGuestLimit) return on_ = false, Do::kNothing;
  if (v.page != page_ || v.now - seen_ > kAway) page_ = v.page, was_ready_ = forgave_ = false;
  seen_ = v.now;
  if (v.back && v.ready) return on_ = false, Do::kNothing;
  if (was_ready_ && !v.ready && !forgave_ && v.now - since_ready_ < kHabit) was_ready_ = false, forgave_ = true;   // (once more, then it stands)
  if (was_ready_ && !v.ready) return on_ = false, Do::kNothing;   // (this player isn't: the room waits, as always)
  if (!v.idle || !v.lobby) return Do::kNothing;
  if (!v.ready) return was_ready_ = true, said_ = since_ready_ = v.now, Do::kReady;
  if (!was_ready_) was_ready_ = true, said_ = v.now;
  if (v.now - said_ < kAgain) return Do::kNothing;
  said_ = v.now;
  return Do::kAgain;
}

}  // namespace online::game::chain
