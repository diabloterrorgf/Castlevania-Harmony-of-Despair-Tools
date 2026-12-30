// OpenHoD online: what the log says about the link to each member (T-recomp-fork-steam-relay-log).
//
//   * one line when a member's route is known, and one on each change (at most one in 10 s, which then says how many there
//     were): Steam relay, Steam direct, IP direct, or
//     through the host (then with the kind of our link to the host);
//   * after 10 s and then every 60 s, one line per member with what our side adds to each game packet: how long a
//     received one waited in the library until the pump took it, and how long a new one would wait in the send queue.
//     The network's own time is the ping, on the same line. For a member reached through the host, the figures are our
//     link to the host; the host's own wait is in the host's log;
//   * with it, one line per member with how much goes over that link each second (T-recomp-fork-relay, step 1): the average
//     of the library's figures (Info::rate), looked at once a second, and the most seen. None for a member reached through
//     the host: those packets are in our figures for the host, and in the host's log for each of the two.
//
// Pure: the caller samples the links and writes the lines (startup.cpp). Unit test: src/online/tests/test_linklog.cpp.
#pragma once

#include <cstdint>
#include <map>
#include <string>
#include <vector>

#include "../link/link.h"

namespace online::game::linklog {

constexpr uint64_t kSampleEveryMs = 1000;
constexpr uint64_t kFirstReportMs = 10000;
constexpr uint64_t kReportEveryMs = 60000;
constexpr uint64_t kRouteEveryMs = 10000;

struct Peer {
  uint32_t vaddr = 0;
  std::string name;
  bool through_host = false;         // no link of our own to this member
  link::ConnId conn = link::kNoConn;  // the link its packets take (kNoConn: none now)
  link::Info info;
};

class Log {
 public:
  // The other members now, about once per kSampleEveryMs. Returns the lines to write.
  std::vector<std::string> Sample(uint64_t now_ms, const std::vector<Peer>& peers);

 private:
  struct Seen {
    std::string route;  // "" = not known yet
    std::string told;   // the one the log has
    int changes = 0;    // since then
    uint64_t next_told = 0;
    link::ConnId conn = link::kNoConn;
    link::RecvWait base;         // the link's counters at the last sample
    link::RecvWait period;       // since the last report, over every link used
    uint64_t next_report = 0;
    uint64_t period_start = 0;
    int64_t queue_sum_us = 0, queue_max_us = 0;
    int queue_samples = 0;
    bool rate_known = false;     // the library's first interval on this link has ended
    link::Info::Rate rate_sum{0, 0, 0, 0};
    float out_most = 0, in_most = 0;  // bytes
    int rate_samples = 0;
  };
  std::map<uint32_t, Seen> seen_;
};

// "Steam relay", "Steam direct", "IP direct", "through the host (Steam relay)", ...; "" while the link isn't up or has no way.
std::string RouteText(const Peer& peer);

}  // namespace online::game::linklog
