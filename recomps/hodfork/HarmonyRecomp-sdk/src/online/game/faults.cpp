// OpenHoD online: test faults for kits (faults.h; R1_NETSYNC_DESIGN.md §8 H9 in the HoD Tools repo).

#include "faults.h"

#include <cstdlib>
#include <sstream>

namespace online::faults {
namespace {

bool ParseInt(const std::string& v, int lo, int hi, int* out) {
  if (v.empty() || v.size() > 9) return false;
  for (char ch : v)
    if (ch < '0' || ch > '9') return false;
  const int n = std::atoi(v.c_str());
  if (n < lo || n > hi) return false;
  *out = n;
  return true;
}

bool ParseKnock(const std::string& v, int* out) {
  const bool left = !v.empty() && v[0] == '-';
  int n = 0;
  if (!ParseInt(left ? v.substr(1) : v, 1, 2000, &n)) return false;
  *out = left ? -n : n;
  return true;
}

bool ParseAddr(const std::string& v, uint32_t* out) {
  uint32_t a = 0;
  int parts = 0;
  size_t i = 0;
  while (i <= v.size()) {
    size_t j = v.find('.', i);
    if (j == std::string::npos) j = v.size();
    int n;
    if (!ParseInt(v.substr(i, j - i), 0, 255, &n)) return false;
    a = (a << 8) | static_cast<uint32_t>(n);
    ++parts;
    i = j + 1;
  }
  if (parts != 4 || a == 0) return false;
  *out = a;
  return true;
}

}  // namespace

bool Parse(const std::string& text, Config* out, std::string* error) {
  Config c;
  std::stringstream ss(text);
  std::string item;
  while (std::getline(ss, item, ',')) {
    while (!item.empty() && item.front() == ' ') item.erase(item.begin());
    while (!item.empty() && item.back() == ' ') item.pop_back();
    if (item.empty()) continue;
    const size_t eq = item.find('=');
    const std::string k = item.substr(0, eq), v = eq == std::string::npos ? "" : item.substr(eq + 1);
    bool ok;
    if (k == "drop") ok = ParseInt(v, 0, 100, &c.drop_pct);
    else if (k == "burst") ok = ParseInt(v, 0, 10000, &c.burst);
    else if (k == "burst_every") ok = ParseInt(v, 1, 600000, &c.burst_every_ms);
    else if (k == "delay") ok = ParseInt(v, 0, 10000, &c.delay_ms);
    else if (k == "jitter") ok = ParseInt(v, 0, 10000, &c.jitter_ms);
    else if (k == "rdelay") ok = ParseInt(v, 0, 60000, &c.rdelay_ms);
    else if (k == "rkind") ok = ParseInt(v, 0, 255, &c.rdelay_kind);
    else if (k == "to") ok = ParseAddr(v, &c.to);
    else if (k == "type") ok = ParseInt(v, 0, 255, &c.drop_type);
    else if (k == "knock") ok = ParseKnock(v, &c.knock_px);
    else if (k == "cutlink") ok = !(c.cut_link = v).empty();
    else ok = false;
    if (!ok) {
      if (error) *error = "HOD_FAULTS: bad item \"" + item + "\"";
      return false;
    }
  }
  if (c.jitter_ms > c.delay_ms) {  // (a negative hold would be no hold: say so instead of quietly clipping it)
    if (error) *error = "HOD_FAULTS: jitter must not be above delay";
    return false;
  }
  if (c.rdelay_kind >= 0 && c.rdelay_ms <= 0) {  // (rkind alone would hold nothing: say so)
    if (error) *error = "HOD_FAULTS: rkind needs rdelay";
    return false;
  }
  *out = c;
  return true;
}

std::string Describe(const Config& c) {
  std::ostringstream o;
  o << "drop " << c.drop_pct << "%";
  if (c.burst) o << ", burst " << c.burst << " every " << c.burst_every_ms << " ms";
  if (c.delay_ms || c.jitter_ms) o << ", delay " << c.delay_ms << " +/- " << c.jitter_ms << " ms";
  if (c.rdelay_ms) o << ", reliable messages held " << c.rdelay_ms << " ms";
  if (c.rdelay_ms && c.rdelay_kind >= 0) o << " (side kind " << c.rdelay_kind << " only)";
  if (c.to)
    o << ", to " << (c.to >> 24) << '.' << ((c.to >> 16) & 255) << '.' << ((c.to >> 8) & 255) << '.' << (c.to & 255);
  else
    o << ", to all";
  if (c.drop_type >= 0) o << ", drop type " << c.drop_type << " once";
  if (c.knock_px) o << ", eased enemy copies here pushed " << c.knock_px << " px once";
  if (!c.cut_link.empty()) o << ", the direct link to \"" << c.cut_link << "\" cut once, at a handoff to it";
  return o.str();
}

void Engine::Configure(const Config& c, uint64_t seed) {
  std::lock_guard lock(mu_);
  c_ = c;
  rng_.seed(seed);
  next_burst_ = 0;
  burst_left_ = 0;
  type_used_ = false;
  cut_used_ = false;
  n_ = {};
}

bool Engine::Active() const {
  std::lock_guard lock(mu_);
  return c_.Any();
}

bool Engine::Decide(uint32_t dst, uint64_t now_ms, uint64_t* release_ms) {
  std::lock_guard lock(mu_);
  *release_ms = now_ms;
  if (c_.to && dst != c_.to) return true;
  ++n_.seen;
  if (c_.burst > 0) {
    if (next_burst_ == 0) next_burst_ = now_ms + static_cast<uint64_t>(c_.burst_every_ms);
    if (now_ms >= next_burst_) {
      burst_left_ = c_.burst;
      next_burst_ = now_ms + static_cast<uint64_t>(c_.burst_every_ms);
    }
    if (burst_left_ > 0) {
      --burst_left_;
      ++n_.dropped;
      return false;
    }
  }
  if (c_.drop_pct > 0 && static_cast<int>(rng_() % 100) < c_.drop_pct) {
    ++n_.dropped;
    return false;
  }
  if (c_.delay_ms > 0 || c_.jitter_ms > 0) {
    int64_t hold = c_.delay_ms;
    if (c_.jitter_ms > 0) hold += static_cast<int64_t>(rng_() % (2 * static_cast<uint64_t>(c_.jitter_ms) + 1)) - c_.jitter_ms;
    if (hold > 0) {
      *release_ms = now_ms + static_cast<uint64_t>(hold);
      ++n_.delayed;
    }
  }
  return true;
}

int Engine::HoldReliable(uint32_t dst, int kind) {
  std::lock_guard lock(mu_);
  if (c_.rdelay_ms <= 0 || (c_.to && dst != c_.to)) return 0;
  if (c_.rdelay_kind >= 0 && kind != c_.rdelay_kind) return 0;
  ++n_.rdelayed;
  return c_.rdelay_ms;
}

bool Engine::TakeDropType(int type) {
  std::lock_guard lock(mu_);
  if (c_.drop_type < 0 || type_used_ || type != c_.drop_type) return false;
  type_used_ = true;
  ++n_.type_drops;
  return true;
}

int Engine::KnockPx() const {
  std::lock_guard lock(mu_);
  return c_.knock_px;
}

bool Engine::CutsLink(const std::string& name) const {
  std::lock_guard lock(mu_);
  return !c_.cut_link.empty() && !cut_used_ && name == c_.cut_link;
}

void Engine::UseCutLink() {
  std::lock_guard lock(mu_);
  cut_used_ = true;
}

Counts Engine::counts() const {
  std::lock_guard lock(mu_);
  return n_;
}

}  // namespace online::faults
