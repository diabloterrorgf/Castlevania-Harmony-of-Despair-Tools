// OpenHoD online: one enemy count for every PC of a mod chapter's stage (countsync.h).
#include "countsync.h"

#include <algorithm>
#include <charconv>

namespace online::game::countsync {
namespace {

void Put32(std::vector<uint8_t>* b, uint32_t v) {
  for (int i = 0; i < 4; ++i) b->push_back(static_cast<uint8_t>(v >> (8 * i)));
}
uint32_t Get32(const uint8_t* p) {
  return p[0] | (uint32_t{p[1]} << 8) | (uint32_t{p[2]} << 16) | (uint32_t{p[3]} << 24);
}
bool HasStage(What w) { return w == What::kOffer || w == What::kCount; }

constexpr size_t kHead = 6, kWhole = kHead + 12;

// Milliseconds from `then` to now. A message is stamped when it arrives, on another thread: it can be younger than `now`.
uint64_t Since(uint64_t now, uint64_t then) { return now > then ? now - then : 0; }

}  // namespace

std::vector<uint8_t> Encode(const Msg& m) {
  std::vector<uint8_t> b = {kVersion, static_cast<uint8_t>(m.what)};
  Put32(&b, m.seed);
  if (HasStage(m.what)) Put32(&b, m.stage.count), Put32(&b, m.stage.floor), Put32(&b, m.stage.digest);
  return b;
}

bool Decode(const uint8_t* data, size_t size, Msg* out) {
  if (size < kHead || data[0] != kVersion || data[1] < static_cast<uint8_t>(What::kLoading) ||
      data[1] > static_cast<uint8_t>(What::kGone))
    return false;
  Msg m;
  m.what = static_cast<What>(data[1]);
  m.seed = Get32(data + 2);
  if (size != (HasStage(m.what) ? kWhole : kHead)) return false;
  if (HasStage(m.what)) m.stage = {Get32(data + kHead), Get32(data + kHead + 4), Get32(data + kHead + 8)};
  *out = m;
  return true;
}

void Sync::Clear() { *this = Sync(); }

void Sync::StageOver() { running_ = false; }

bool Sync::ToldGone() const {
  if (!running_ || !have_role_ || host_) return false;
  const auto it = heard_.find(host_addr_);
  return it != heard_.end() && it->second.seed == seed_ && it->second.gone;
}

bool Sync::Take(uint32_t from, const Msg& m, uint64_t now, Out* answer) {
  Heard& h = heard_[from];
  if (h.seed != m.seed) h = Heard{m.seed};
  h.at = now;
  switch (m.what) {
    case What::kLoading: break;
    case What::kOffer: h.offered = true, h.stage = m.stage; break;
    case What::kHold: break;
    case What::kCount:
      if (!h.count) h.count = true, h.stage = m.stage;  // (the first one counts: the host decides once)
      break;
    case What::kGone: h.gone = true; break;
  }
  if (!decided_ || m.seed != seed_ || (m.what != What::kOffer && m.what != What::kLoading)) return false;
  if (gone_.contains(from)) {
    *answer = {from, {What::kGone, seed_, {}}};
    return true;
  }
  if (m.what != What::kOffer) return false;
  *answer = {from, {What::kCount, seed_, decision_}};
  return true;
}

Result Sync::End(Verdict v, Why w, uint32_t count) { return result_ = {v, w, count}; }

// Time to say it again (at once when said_ was taken back: there is news)
bool Sync::DueToSay(uint64_t now) {
  if (said_ && now - said_at_ < kSayEvery) return false;
  said_ = true, said_at_ = now;
  return true;
}

TestRule ParseTest(std::string_view text, std::string_view instance) {
  const size_t eq = text.find('=');
  if (eq == std::string_view::npos) return {};
  std::string_view who = text.substr(0, eq);
  const std::string_view what = text.substr(eq + 1);
  if (const size_t at = who.find('@'); at != std::string_view::npos) {
    if (who.substr(at + 1) != (instance.empty() ? std::string_view("1") : instance)) return {};
    who = who.substr(0, at);
  }
  TestRule r;
  if (who != "host" && who != "guest") return r;
  r.host = who == "host", r.mute = what == "mute";
  const auto [end, error] = std::from_chars(what.data(), what.data() + what.size(), r.number);
  r.on = r.mute || (error == std::errc{} && end == what.data() + what.size());
  return r;
}

// The own files get no further (asked each frame until they are there)
bool Sync::StandsStill(uint64_t files, uint64_t now) {
  still_ = files == files_ ? still_ + std::min(Since(now, looked_at_), kLongFrame) : 0;
  files_ = files, looked_at_ = now;
  return still_ >= kStall;
}

Result Sync::Step(uint32_t seed, const View& v, const Stage* own, uint64_t files, uint64_t now, std::vector<Out>* out) {
  if (!running_ || seed != seed_) {
    running_ = true, seed_ = seed;
    began_ = now, loaded_ = said_ = have_role_ = decided_ = waits_ready_ = false;
    set_.clear(), gone_.clear(), waiting_ = 0, result_ = {};
    files_ = files, looked_at_ = now, still_ = 0;
  }
  if (result_.verdict == Verdict::kLeave && own) result_.count = own->count;  // (it left before its files were there)
  // (it left while its files loaded, and now they stand still: its loader can't end either)
  if (result_.verdict == Verdict::kLeave && !own && result_.why != Why::kStalled && StandsStill(files, now)) result_.why = Why::kStalled;
  if (result_.verdict != Verdict::kWait) return result_;
  if (own && !loaded_) loaded_ = true, loaded_at_ = now, said_ = false;
  if (!v.in_session) return own ? End(Verdict::kGo, Why::kAlone, own->count) : Result{};
  if (!own && StandsStill(files, now)) return End(Verdict::kLeave, Why::kStalled, 0);
  if (!have_role_ && v.known && (v.host || v.host_addr != 0)) {
    have_role_ = true, host_ = v.host, host_addr_ = v.host_addr;
    for (uint32_t a : v.others) set_[a] = true;
  }
  if (!have_role_) return now - began_ >= kSilence ? End(Verdict::kLeave, Why::kNoAnswer, own ? own->count : 0) : Result{};
  return host_ ? Host(v, own, now, out) : Guest(v, own, now, out);
}

Result Sync::Host(const View& v, const Stage* own, uint64_t now, std::vector<Out>* out) {
  for (const auto& [from, h] : heard_)  // (whoever speaks for this stage is in it)
    if (h.seed == seed_) set_.try_emplace(from, true);
  if (v.known)
    for (auto& [a, in] : set_) in = std::find(v.others.begin(), v.others.end(), a) != v.others.end();
  waiting_ = 0;
  for (const auto& [a, in] : set_) {
    if (!in) continue;
    const auto h = heard_.find(a);
    const bool here = h != heard_.end() && h->second.seed == seed_;
    if (here && h->second.offered) continue;
    const uint64_t last = std::max(began_, here ? h->second.at : uint64_t{0});
    if (Since(now, last) >= kSilence) continue;
    ++waiting_;
  }
  const bool alone = std::none_of(set_.begin(), set_.end(), [](const auto& p) { return p.second; });   // (then as offline)
  if (own && own->count < own->floor && !alone) return End(Verdict::kLeave, Why::kTooSmall, own->count);
  if (!own || waiting_ != 0) {
    if (DueToSay(now))
      for (const auto& [a, in] : set_)
        if (in) out->push_back({a, {What::kHold, seed_, {}}});
    return {};
  }
  decision_ = *own;
  for (const auto& [a, in] : set_) {
    const auto h = heard_.find(a);
    if (!in) continue;
    if (h == heard_.end() || h->second.seed != seed_ || !h->second.offered) {
      gone_.insert(a);
      out->push_back({a, {What::kGone, seed_, {}}});
      continue;
    }
    const Stage& s = h->second.stage;
    if (s.digest == own->digest && s.count >= own->floor) decision_.count = std::min(decision_.count, s.count);
  }
  decided_ = true;
  bool any = false;
  for (const auto& [a, in] : set_)
    if (in && !gone_.contains(a)) out->push_back({a, {What::kCount, seed_, decision_}}), any = true;
  return End(Verdict::kGo, any ? Why::kAgreed : Why::kAlone, decision_.count);
}

Result Sync::Guest(const View& v, const Stage* own, uint64_t now, std::vector<Out>* out) {
  if (own && own->count < own->floor) return End(Verdict::kLeave, Why::kTooSmall, own->count);
  const uint32_t mine = own ? own->count : 0;
  if (v.known && std::find(v.others.begin(), v.others.end(), host_addr_) == v.others.end())
    return End(Verdict::kLeave, Why::kHostLeft, mine);
  const auto it = heard_.find(host_addr_);
  const bool here = it != heard_.end() && it->second.seed == seed_;
  if (here && it->second.gone) return End(Verdict::kLeave, Why::kGone, mine);
  if (own && here && it->second.count) {
    const Stage& s = it->second.stage;
    if (s.digest != own->digest) return End(Verdict::kLeave, Why::kDiffers, own->count);
    if (s.count > own->count) return End(Verdict::kLeave, Why::kTooSmall, own->count);
    return End(Verdict::kGo, Why::kAgreed, s.count);
  }
  if (DueToSay(now))
    out->push_back({host_addr_, {own ? What::kOffer : What::kLoading, seed_, own ? *own : Stage{}}});
  const uint64_t last = std::max(loaded_at_, here ? it->second.at : uint64_t{0});
  if (own && (Since(now, last) >= kSilence || Since(now, loaded_at_) >= kHoldCap)) return End(Verdict::kLeave, Why::kNoAnswer, mine);
  return {};
}

std::vector<uint32_t> Sync::Ready(const View& v, const std::vector<uint32_t>& not_ready, uint64_t now,
                                  std::vector<Out>* out, Why* leave) {
  std::vector<uint32_t> gone;
  *leave = Why::kNone;
  if (result_.verdict != Verdict::kGo || !v.in_session || !have_role_) return gone;
  if (!waits_ready_) waits_ready_ = true, ready_at_ = now;
  if (!host_) {
    if (ToldGone()) *leave = Why::kGone;
    else if (now - ready_at_ >= kReadyCap + kSilence) *leave = Why::kNoAnswer;
    return gone;
  }
  for (uint32_t a : not_ready) {
    if (!gone_.contains(a)) {
      if (now - ready_at_ < kReadyCap) continue;
      gone_.insert(a);
      out->push_back({a, {What::kGone, seed_, {}}});
    }
    gone.push_back(a);
  }
  return gone;
}

}  // namespace online::game::countsync
