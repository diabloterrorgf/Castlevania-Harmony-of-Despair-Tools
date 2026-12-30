// OpenHoD online: R1 step 6 measurements (HoD Tools docs/research/R1_NETSYNC_DESIGN.md §10.5, ROLLBACK_FEASIBILITY.md
// §6 "Optional measurements"; row T-recomp-r1-prediction). Pure: times are passed in (unit-tested by
// src/online/tests/test_pred.cpp); pred_game.cpp feeds it and logs the lines.
//
// Per peer, over a window (pred_game.cpp: kWindowUs, and the rest at a stage's end):
//   - player records received (all record types, and PAMA alone) per second;
//   - send-to-arrival delay: our net time when the record was parsed minus the sender's stamp (records_pred.h) mapped
//     to our clock with the clock offset (netframe.h); mean, p50, p95, max;
//   - jitter: the standard deviation of that delay, and the mean change between consecutive delays (RFC 3550 style);
//   - the longest gap between two records;
//   - send-to-apply delay of PAMA records: our net time when the drain replayed it minus the stamp.
// Audio (the SDK's IAudioSystem underrun counter): underruns between the stage enter and the countdown end (the
// load), and during play.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace online::game::measure {

struct Dist {
  uint32_t n = 0;
  double mean_ms = 0, p50_ms = 0, p95_ms = 0, max_ms = 0, sd_ms = 0;
};
// Of `us` (sorted in place).
Dist Of(std::vector<int64_t>& us);

class LinkStats {
 public:
  // A record of `type` parsed at our net time now_us; with a stamp, sent_us is the sender's stamp on our clock.
  void OnRecord(uint8_t type, int64_t now_us, bool stamped, int64_t sent_us);
  // A stamped PAMA replayed by the drain at now_us.
  void OnApply(int64_t now_us, int64_t sent_us);

  struct Summary {
    double seconds = 0;
    uint32_t records = 0, pama = 0, stamped = 0;
    double rate = 0, pama_rate = 0;  // per second
    Dist delay, apply;
    double jitter_ms = 0;  // mean |d_i - d_(i-1)|
    double gap_max_ms = 0;
  };
  // Since the last Take (or the first record); then starts a new window at now_us.
  Summary Take(int64_t now_us);
  bool Empty() const { return records_ == 0 && apply_.empty(); }

 private:
  int64_t start_us_ = -1;
  int64_t last_us_ = -1;
  uint32_t records_ = 0, pama_ = 0;
  std::vector<int64_t> delay_, apply_;
  double jit_sum_ = 0;
  uint32_t jit_n_ = 0;
  int64_t last_delay_ = 0;
  bool have_last_delay_ = false;
  int64_t gap_max_ = 0;
};

std::string Line(const std::string& who, const LinkStats::Summary& s);

// The audio underrun counter around a stage load.
class AudioWatch {
 public:
  void OnStageEnter(uint64_t underruns, int64_t now_us);
  // The countdown end (play starts): returns the load's line ("" when no enter was seen).
  std::string OnPlayStart(uint64_t underruns, int64_t now_us);
  // During play, every window: the line for the underruns since the last call ("" when none and quiet).
  std::string OnWindow(uint64_t underruns, int64_t now_us, bool always);

 private:
  bool entered_ = false;
  uint64_t enter_count_ = 0, play_count_ = 0;
  int64_t enter_us_ = 0, play_us_ = 0;
  bool playing_ = false;
};

}  // namespace online::game::measure
