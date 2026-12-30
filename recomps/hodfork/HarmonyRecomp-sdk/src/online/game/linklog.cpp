// OpenHoD online: the log lines about each member's link (linklog.h).

#include "linklog.h"

#include <algorithm>
#include <cstdio>
#include <iterator>

namespace online::game::linklog {

std::string RouteText(const Peer& peer) {
  if (peer.conn == link::kNoConn || !peer.info.connected || peer.info.no_way) return {};
  const link::Kind kind = link::KindOfRemote(peer.info.remote);
  const std::string own = std::string(kind == link::Kind::kSteam ? "Steam " : kind == link::Kind::kCode ? "Cloudflare " : "IP ") + (peer.info.relayed ? "relay" : "direct");
  return peer.through_host ? "through the host (" + own + ")" : own;
}

std::vector<std::string> Log::Sample(uint64_t now_ms, const std::vector<Peer>& peers) {
  std::vector<std::string> lines;
  for (auto it = seen_.begin(); it != seen_.end();) {
    const bool here = std::any_of(peers.begin(), peers.end(), [&](const Peer& p) { return p.vaddr == it->first; });
    it = here ? std::next(it) : seen_.erase(it);
  }
  for (const Peer& p : peers) {
    const std::string route = RouteText(p);
    if (route.empty()) continue;  // not up (yet, or for a moment): the last known route stands
    Seen& s = seen_[p.vaddr];
    if (route != s.route) {
      if (s.route.empty()) {
        lines.push_back("link to '" + p.name + "': " + route);
        s.told = route;
        s.period_start = now_ms;
        s.next_report = now_ms + kFirstReportMs;
      } else {
        ++s.changes;
      }
      s.route = route;
    }
    if (s.changes && now_ms >= s.next_told) {
      lines.push_back("link to '" + p.name + "': " + route + " (was " + s.told +
                      (s.changes > 1 ? ", " + std::to_string(s.changes) + " changes)" : ")"));
      s.told = route;
      s.changes = 0;
      s.next_told = now_ms + kRouteEveryMs;
    }
    // Another link, or one whose counters are gone (it closed during the look): count from what it has now.
    if (p.conn != s.conn || p.info.recv.count < s.base.count) {
      s.rate_known = s.rate_known && p.conn == s.conn;
      s.conn = p.conn;
      s.base = p.info.recv;
    }
    s.period.count += p.info.recv.count - s.base.count;
    s.period.sum_us += p.info.recv.sum_us - s.base.sum_us;
    s.period.over_1ms += p.info.recv.over_1ms - s.base.over_1ms;
    s.base = p.info.recv;
    if (p.info.queue_us >= 0) {
      s.queue_sum_us += p.info.queue_us;
      s.queue_max_us = std::max(s.queue_max_us, p.info.queue_us);
      ++s.queue_samples;
    }
    const link::Info::Rate& r = p.info.rate;
    s.rate_known = s.rate_known || r.out_bytes > 0 || r.in_bytes > 0;
    if (p.through_host) {  // (what the own link had before would be told under the wrong route)
      s.rate_sum = {0, 0, 0, 0};
      s.out_most = s.in_most = 0;
      s.rate_samples = 0;
    } else if (s.rate_known && r.out_bytes >= 0) {
      s.rate_sum.out_packets += r.out_packets;
      s.rate_sum.out_bytes += r.out_bytes;
      s.rate_sum.in_packets += r.in_packets;
      s.rate_sum.in_bytes += r.in_bytes;
      s.out_most = std::max(s.out_most, r.out_bytes);
      s.in_most = std::max(s.in_most, r.in_bytes);
      ++s.rate_samples;
    }
    if (now_ms < s.next_report) continue;
    if (s.period.count > 0) {
      const double n = static_cast<double>(s.period.count);
      char queue[80] = "unknown";
      if (s.queue_samples > 0)
        std::snprintf(queue, sizeof(queue), "average %.2f ms, longest seen %.2f ms",
                      static_cast<double>(s.queue_sum_us) / s.queue_samples / 1000.0, s.queue_max_us / 1000.0);
      char text[320];
      std::snprintf(text, sizeof(text),
                    "%llu game packets in %llu s, each waited %.2f ms on average before we took it (%.1f %% over 1 ms); "
                    "send queue %s; ping %d ms",
                    static_cast<unsigned long long>(s.period.count),
                    static_cast<unsigned long long>((now_ms - s.period_start) / 1000),
                    static_cast<double>(s.period.sum_us) / n / 1000.0,
                    100.0 * static_cast<double>(s.period.over_1ms) / n, queue, p.info.ping_ms);
      lines.push_back("link to '" + p.name + "', " + s.route + ": " + text);
    }
    if (s.rate_samples > 0) {
      const float n = static_cast<float>(s.rate_samples);
      char text[240];
      std::snprintf(text, sizeof(text),
                    "sent %.0f bytes in %.1f packets a second (most %.0f bytes), received %.0f bytes in %.1f packets "
                    "a second (most %.0f bytes), over %d s",
                    s.rate_sum.out_bytes / n, s.rate_sum.out_packets / n, s.out_most, s.rate_sum.in_bytes / n,
                    s.rate_sum.in_packets / n, s.in_most, s.rate_samples);
      lines.push_back("traffic with '" + p.name + "', " + s.route + ": " + text);
    }
    s.rate_sum = {0, 0, 0, 0};
    s.out_most = s.in_most = 0;
    s.rate_samples = 0;
    s.period = {};
    s.queue_sum_us = s.queue_max_us = 0;
    s.queue_samples = 0;
    s.period_start = now_ms;
    s.next_report = now_ms + kReportEveryMs;
  }
  return lines;
}

}  // namespace online::game::linklog
