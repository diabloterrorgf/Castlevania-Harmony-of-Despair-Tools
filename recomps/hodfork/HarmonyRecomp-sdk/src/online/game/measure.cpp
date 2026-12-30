// OpenHoD online: R1 step 6 measurements (measure.h).
#include "measure.h"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace online::game::measure {

namespace {
double Ms(int64_t us) { return static_cast<double>(us) / 1000.0; }
double At(const std::vector<int64_t>& sorted, double q) {
  if (sorted.empty()) return 0;
  size_t i = static_cast<size_t>(q * static_cast<double>(sorted.size() - 1) + 0.5);
  if (i >= sorted.size()) i = sorted.size() - 1;
  return Ms(sorted[i]);
}
}  // namespace

Dist Of(std::vector<int64_t>& us) {
  Dist d;
  d.n = static_cast<uint32_t>(us.size());
  if (us.empty()) return d;
  std::sort(us.begin(), us.end());
  double sum = 0;
  for (int64_t v : us) sum += static_cast<double>(v);
  const double mean = sum / static_cast<double>(us.size());
  double sq = 0;
  for (int64_t v : us) sq += (static_cast<double>(v) - mean) * (static_cast<double>(v) - mean);
  d.mean_ms = mean / 1000.0;
  d.sd_ms = std::sqrt(sq / static_cast<double>(us.size())) / 1000.0;
  d.p50_ms = At(us, 0.5);
  d.p95_ms = At(us, 0.95);
  d.max_ms = Ms(us.back());
  return d;
}

void LinkStats::OnRecord(uint8_t type, int64_t now_us, bool stamped, int64_t sent_us) {
  if (start_us_ < 0) start_us_ = now_us;
  if (last_us_ >= 0 && now_us - last_us_ > gap_max_) gap_max_ = now_us - last_us_;
  last_us_ = now_us;
  ++records_;
  if (type == 0) ++pama_;
  if (!stamped) return;
  const int64_t d = now_us - sent_us;
  delay_.push_back(d);
  if (have_last_delay_) {
    jit_sum_ += std::fabs(static_cast<double>(d - last_delay_));
    ++jit_n_;
  }
  last_delay_ = d;
  have_last_delay_ = true;
}

void LinkStats::OnApply(int64_t now_us, int64_t sent_us) {
  if (start_us_ < 0) start_us_ = now_us;
  apply_.push_back(now_us - sent_us);
}

LinkStats::Summary LinkStats::Take(int64_t now_us) {
  Summary s;
  s.seconds = start_us_ >= 0 && now_us > start_us_ ? static_cast<double>(now_us - start_us_) / 1e6 : 0;
  s.records = records_;
  s.pama = pama_;
  s.stamped = static_cast<uint32_t>(delay_.size());
  if (s.seconds > 0) {
    s.rate = records_ / s.seconds;
    s.pama_rate = pama_ / s.seconds;
  }
  s.delay = Of(delay_);
  s.apply = Of(apply_);
  s.jitter_ms = jit_n_ ? jit_sum_ / jit_n_ / 1000.0 : 0;
  s.gap_max_ms = Ms(gap_max_);
  // the next window (the last record's time and delay carry over: gaps and jitter span the boundary)
  start_us_ = now_us;
  records_ = pama_ = 0;
  delay_.clear();
  apply_.clear();
  jit_sum_ = 0;
  jit_n_ = 0;
  gap_max_ = 0;
  return s;
}

std::string Line(const std::string& who, const LinkStats::Summary& s) {
  char buf[512];
  std::snprintf(buf, sizeof buf,
                "R1 measure: %s: %.1f s, records %u (%.1f/s; PAMA %u, %.1f/s; stamped %u), delay ms mean %.2f p50 %.2f "
                "p95 %.2f max %.2f sd %.2f, jitter %.2f ms, longest gap %.1f ms, applied %u: delay ms mean %.2f p95 "
                "%.2f max %.2f",
                who.c_str(), s.seconds, s.records, s.rate, s.pama, s.pama_rate, s.stamped, s.delay.mean_ms,
                s.delay.p50_ms, s.delay.p95_ms, s.delay.max_ms, s.delay.sd_ms, s.jitter_ms, s.gap_max_ms, s.apply.n,
                s.apply.mean_ms, s.apply.p95_ms, s.apply.max_ms);
  return buf;
}

void AudioWatch::OnStageEnter(uint64_t underruns, int64_t now_us) {
  entered_ = true;
  playing_ = false;
  enter_count_ = underruns;
  enter_us_ = now_us;
}

std::string AudioWatch::OnPlayStart(uint64_t underruns, int64_t now_us) {
  playing_ = true;
  play_count_ = underruns;
  play_us_ = now_us;
  if (!entered_) return "";
  entered_ = false;
  char buf[200];
  std::snprintf(buf, sizeof buf, "R1 measure: audio: stage load %.2f s, %llu underrun(s)",
                static_cast<double>(now_us - enter_us_) / 1e6,
                static_cast<unsigned long long>(underruns >= enter_count_ ? underruns - enter_count_ : 0));
  return buf;
}

std::string AudioWatch::OnWindow(uint64_t underruns, int64_t now_us, bool always) {
  if (!playing_) return "";
  const uint64_t n = underruns >= play_count_ ? underruns - play_count_ : 0;
  const double secs = static_cast<double>(now_us - play_us_) / 1e6;
  play_count_ = underruns;
  play_us_ = now_us;
  if (n == 0 && !always) return "";
  char buf[200];
  std::snprintf(buf, sizeof buf, "R1 measure: audio: play %.1f s, %llu underrun(s)", secs,
                static_cast<unsigned long long>(n));
  return buf;
}

}  // namespace online::game::measure
