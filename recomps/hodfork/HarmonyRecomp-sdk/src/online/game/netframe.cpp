// OpenHoD online: R1 H2 net frame, the pure clock (netframe.h). No SDK headers.

#include "netframe.h"

#include <algorithm>

namespace online::game::netframe {
namespace {

constexpr uint8_t kPing = 0, kPong = 1;
constexpr size_t kPingSize = 1 + 2 + 8, kPongSize = 1 + 2 + 8 + 2 + 8;

void Put16(std::vector<uint8_t>& out, uint16_t v) {
  out.push_back(static_cast<uint8_t>(v));
  out.push_back(static_cast<uint8_t>(v >> 8));
}
void Put64(std::vector<uint8_t>& out, int64_t v) {
  const uint64_t u = static_cast<uint64_t>(v);
  for (int i = 0; i < 8; ++i) out.push_back(static_cast<uint8_t>(u >> (8 * i)));
}
uint16_t Get16(const uint8_t* p) { return static_cast<uint16_t>(p[0] | (p[1] << 8)); }
int64_t Get64(const uint8_t* p) {
  uint64_t u = 0;
  for (int i = 7; i >= 0; --i) u = (u << 8) | p[i];
  return static_cast<int64_t>(u);
}

int64_t FloorDiv(int64_t a, int64_t b) {
  const int64_t q = a / b;
  return (a % b != 0 && ((a < 0) != (b < 0))) ? q - 1 : q;
}

}  // namespace

int64_t FrameOf(int64_t net_us) { return FloorDiv(net_us * 60, 1000000); }

void Clock::Start(int64_t now_us) {
  std::lock_guard lock(mu_);
  started_ = true;
  ++gen_;
  start_us_ = now_us;
  for (auto& [_, p] : peers_) p.samples.clear();  // (measured against our earlier start)
}

void Clock::Stop() {
  std::lock_guard lock(mu_);
  started_ = false;
  for (auto& [_, p] : peers_) p.samples.clear();
}

bool Clock::Started() const {
  std::lock_guard lock(mu_);
  return started_;
}

uint16_t Clock::Gen() const {
  std::lock_guard lock(mu_);
  return gen_;
}

int64_t Clock::NetUs(int64_t now_us) const {
  std::lock_guard lock(mu_);
  return started_ ? now_us - start_us_ : 0;
}

uint32_t Clock::Frame(int64_t now_us) const {
  const int64_t f = FrameOf(NetUs(now_us));
  return f > 0 ? static_cast<uint32_t>(f) : 0;
}

std::vector<uint8_t> Clock::MakePing(int64_t now_us) const {
  std::lock_guard lock(mu_);
  std::vector<uint8_t> out;
  if (!started_) return out;
  out.push_back(kPing);
  Put16(out, gen_);
  Put64(out, now_us - start_us_);
  return out;
}

std::vector<uint8_t> Clock::OnMessage(uint32_t from, const uint8_t* data, size_t size, int64_t now_us) {
  std::vector<uint8_t> out;
  if (!data || size < 1) return out;
  std::lock_guard lock(mu_);
  if (!started_) return out;
  const int64_t net = now_us - start_us_;
  if (data[0] == kPing && size >= kPingSize) {
    out.push_back(kPong);
    out.insert(out.end(), data + 1, data + kPingSize);  // (their gen and time, echoed)
    Put16(out, gen_);
    Put64(out, net);
    return out;
  }
  if (data[0] != kPong || size < kPongSize) return out;
  const uint16_t gen_a = Get16(data + 1);
  const int64_t t_a = Get64(data + 3);
  const uint16_t gen_b = Get16(data + 11);
  const int64_t t_b = Get64(data + 13);
  if (gen_a != gen_) return out;  // (a ping from our earlier start)
  // (net times count from a stage's start: one before it, or past kMaxNetUs, is no clock and would overflow the frame math)
  if (t_a < 0 || t_b < 0 || t_b > kMaxNetUs) return out;
  const int64_t rtt = net - t_a;
  if (rtt < 0 || rtt > 10000000) return out;  // (a bad echo; over 10 s is no clock sample)
  Peer& p = peers_[from];
  if (p.have_gen && p.gen != gen_b) p.samples.clear();  // (the peer started a new stage)
  p.gen = gen_b;
  p.have_gen = true;
  p.samples.push_back({rtt, t_b + rtt / 2 - net});
  if (p.samples.size() > static_cast<size_t>(kSamples)) p.samples.erase(p.samples.begin());
  return out;
}

const Clock::Sample* Clock::Best(uint32_t peer) const {
  auto it = peers_.find(peer);
  if (it == peers_.end() || it->second.samples.empty()) return nullptr;
  const auto& s = it->second.samples;
  return &*std::min_element(s.begin(), s.end(), [](const Sample& a, const Sample& b) { return a.rtt_us < b.rtt_us; });
}

bool Clock::OffsetUs(uint32_t peer, int64_t* out) const {
  std::lock_guard lock(mu_);
  const Sample* s = Best(peer);
  if (!s) return false;
  *out = s->offset_us;
  return true;
}

bool Clock::MapFrame(uint32_t peer, uint32_t their_frame, uint32_t* out) const {
  int64_t offset = 0;
  if (!OffsetUs(peer, &offset)) return false;
  // their frame f covers their net time [f, f+1) / 60 s; ours = theirs - offset. Map the frame's middle.
  const int64_t their_us = FloorDiv((2 * static_cast<int64_t>(their_frame) + 1) * 1000000, 120);
  const int64_t ours = FrameOf(their_us - offset);
  *out = ours > 0 ? static_cast<uint32_t>(ours) : 0;
  return true;
}

bool Clock::RttUs(uint32_t peer, int64_t* out) const {
  std::lock_guard lock(mu_);
  const Sample* s = Best(peer);
  if (!s) return false;
  *out = s->rtt_us;
  return true;
}

void Clock::Forget(uint32_t peer) {
  std::lock_guard lock(mu_);
  peers_.erase(peer);
}

}  // namespace online::game::netframe
