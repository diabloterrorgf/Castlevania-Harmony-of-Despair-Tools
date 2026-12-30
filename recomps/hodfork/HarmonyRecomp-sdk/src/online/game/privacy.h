// OpenHoD online: what a log line may say about a player (B-fork-log-shows-address). Players post their logs in public, so
// Private() takes out of a text what gives somebody away or lets a stranger in, and leaves what a fault is found by:
//   a public internet address   <address 1>, <address 2>: numbered as this process met them, so two players stay two
//   the key of a direct code     ip:port#<key> (a host's name there counts as its address); the key of this start (AddSecret) wherever it stands
//   a Steam id, a lobby's id     the last four digits: ..1234 (also the 16 hex digits form)
// A home network's, this PC's and a not-an-address value (192.168.x.x, 127.0.0.1, 0.x) stay as they are.
// For the log alone: the code on the Online page, the pipe to HoD Tools and messages to the player are never sent through it.
// HOD_LOG_FULL=1 leaves everything as it is: for our tests, which read the code out of the log. No setting, no page has it.
// Header only and without the SDK: the online tests link it wherever a log line is written.
#pragma once

#include <algorithm>
#include <atomic>
#include <cctype>
#include <cstdint>
#include <cstdlib>
#include <mutex>
#include <string>
#include <string_view>
#include <vector>

namespace online::privacy {

namespace detail {

struct State {
  std::mutex mu;
  std::vector<std::string> addresses;  // in the order they were met: the number is the place + 1
  std::vector<std::string> secrets;    // the longest first: one may hold another
  std::vector<std::string> hosts;      // names in place of an address
};

inline State& S() {
  static State* s = new State();  // (never destroyed: a line may be written while the process ends)
  return *s;
}

inline bool FullFromEnv() {
#if defined(_WIN32)
  char* value = nullptr;
  size_t size = 0;
  const bool on = _dupenv_s(&value, &size, "HOD_LOG_FULL") == 0 && value && std::string_view(value) == "1";
  std::free(value);
  return on;
#else
  const char* value = std::getenv("HOD_LOG_FULL");
  return value && std::string_view(value) == "1";
#endif
}

inline std::atomic<bool>& FullFlag() {
  static std::atomic<bool> full{FullFromEnv()};
  return full;
}

inline bool Digit(char c) { return c >= '0' && c <= '9'; }
inline bool Hex(char c) { return Digit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'); }
inline bool Word(char c) { return Digit(c) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }
inline bool KeyChar(char c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '2' && c <= '7'); }

inline std::string Numbered(const std::string& address) {
  auto& s = S();
  std::lock_guard lock(s.mu);
  auto it = std::find(s.addresses.begin(), s.addresses.end(), address);
  if (it == s.addresses.end()) it = s.addresses.insert(s.addresses.end(), address);
  return "<address " + std::to_string(it - s.addresses.begin() + 1) + ">";
}

// The length of an IPv4 address at `at`, 0 when there is none; *out: its number.
inline size_t Ip4At(std::string_view t, size_t at, uint32_t* out) {
  size_t p = at;
  uint32_t ip = 0;
  for (int part = 0; part < 4; ++part) {
    if (part && (p >= t.size() || t[p++] != '.')) return 0;
    const size_t start = p;
    uint32_t v = 0;
    while (p < t.size() && Digit(t[p]) && p - start < 4) v = v * 10 + static_cast<uint32_t>(t[p++] - '0');
    if (p == start || p - start > 3 || v > 255) return 0;
    ip = ip << 8 | v;
  }
  // (a fifth part: a version number)
  if (p < t.size() && (Word(t[p]) || (t[p] == '.' && p + 1 < t.size() && Digit(t[p + 1])))) return 0;
  *out = ip;
  return p - at;
}

inline bool HomeIp4(uint32_t ip) {
  const uint32_t a = ip >> 24, b = ip >> 16 & 255;
  return a == 0 || a == 10 || a == 127 || a >= 224 || (a == 172 && b >= 16 && b < 32) || (a == 192 && b == 168) ||
         (a == 169 && b == 254);
}

// The length of an IPv6 address at `at` (without brackets and port), 0 when there is none.
inline size_t Ip6At(std::string_view t, size_t at) {
  size_t p = at, colons = 0, digits = 0, groups = 0;
  bool twice = false;
  while (p < t.size() && (Hex(t[p]) || t[p] == ':')) {
    if (t[p] == ':') {
      ++colons;
      if (p + 1 < t.size() && t[p + 1] == ':') {
        if (twice) return 0;
        twice = true;
      }
      digits = 0;
    } else {
      if (!digits) ++groups;
      if (++digits > 4) {  // (a port after it, without the brackets: 2001:db8::5:47661)
        const size_t group = p - 4;
        while (p < t.size() && Digit(t[p])) ++p;
        if (p - group != 5 || group < at + 2 || !std::all_of(t.begin() + group, t.begin() + p, Digit) || (p < t.size() && Word(t[p]))) return 0;
        p = group - 1;
        --groups, --colons;
        break;
      }
    }
    ++p;
  }
  if (p < t.size() && Word(t[p])) return 0;
  if (p + 1 < t.size() && t[p] == '.' && Digit(t[p + 1])) return 0;  // (::ffff:1.2.3.4: the IPv4 one is looked at by itself)
  while (p > at + 1 && t[p - 1] == ':' && t[p - 2] != ':') --p, --colons;  // (a colon of the sentence after it)
  if (colons == 8 && !twice && groups == 9 && digits) {  // (all eight parts, and a short port without the brackets)
    size_t group = p;
    while (t[group - 1] != ':') --group;
    if (!std::all_of(t.begin() + group, t.begin() + p, Digit)) return 0;
    p = group - 1;
    --groups, --colons;
  }
  if (std::none_of(t.begin() + at, t.begin() + p, Digit)) return 0;  // (a::b, a name in a program)
  if (colons > 7 || groups < 2 || (twice ? groups > 7 : colons != 7)) return 0;
  return p - at;
}

inline bool HomeIp6(std::string_view a) {
  std::string first(a.substr(0, a.find(':')));
  for (char& c : first) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return first.empty() || first == "0" || (first.size() == 4 && (first.compare(0, 3, "fe8") == 0 || first.compare(0, 3, "fe9") == 0 ||
         first.compare(0, 3, "fea") == 0 || first.compare(0, 3, "feb") == 0 || first.compare(0, 2, "fc") == 0 || first.compare(0, 2, "fd") == 0 ||
         first.compare(0, 2, "ff") == 0));
}

inline std::string Shortened(std::string_view id) { return ".." + std::string(id.substr(id.size() - 4)); }

// Whether a run of digits or hex digits is a Steam account's or lobby's 64-bit id (universe 1, public).
inline bool SteamId(std::string_view run) {
  if (std::all_of(run.begin(), run.end(), Digit) && (run.size() == 17 || run.size() == 18)) {
    const uint64_t v = std::strtoull(std::string(run).c_str(), nullptr, 10);
    return v >> 56 == 1 && (v >> 52 & 15) != 0;
  }
  if (run.size() != 16) return false;
  const uint64_t v = std::strtoull(std::string(run).c_str(), nullptr, 16);
  return v >> 56 == 1 && (v >> 52 & 15) != 0;
}

}  // namespace detail

/** A text of this start that never goes into a log: a direct code's key. */
inline void AddSecret(const std::string& secret) {
  if (secret.size() < 6) return;  // (a word that short would be found in half the lines)
  auto& s = detail::S();
  std::lock_guard lock(s.mu);
  if (std::find(s.secrets.begin(), s.secrets.end(), secret) != s.secrets.end()) return;
  s.secrets.insert(std::find_if(s.secrets.begin(), s.secrets.end(), [&](const std::string& o) { return o.size() < secret.size(); }), secret);
}

/** A host's name that stands for an address (my-home.example.org): masked as one from now on, wherever it is a word of its own. */
inline void AddHost(const std::string& name) {
  if (name.size() < 4 || name == "localhost") return;
  auto& s = detail::S();
  std::lock_guard lock(s.mu);
  if (std::find(s.hosts.begin(), s.hosts.end(), name) == s.hosts.end()) s.hosts.push_back(name);
}

/** Whether log lines are written in full (HOD_LOG_FULL=1). */
inline bool Full() { return detail::FullFlag().load(std::memory_order_relaxed); }
/** For the tests of this file. */
inline void SetFull(bool full) { detail::FullFlag().store(full); }

/** A log line's text as it may be posted in public. */
inline std::string Private(std::string_view in) {
  using namespace detail;
  if (Full()) return std::string(in);
  std::string text(in);
  std::vector<std::string> hosts;
  {
    auto& s = S();
    std::lock_guard lock(s.mu);
    for (const auto& secret : s.secrets)
      for (size_t at = text.find(secret); at != std::string::npos; at = text.find(secret, at + 5)) text.replace(at, secret.size(), "<key>");
    hosts = s.hosts;
  }
  for (const auto& host : hosts) {
    for (size_t at = 0; (at = text.find(host, at)) != std::string::npos;) {
      const size_t end = at + host.size();
      if ((at && (Word(text[at - 1]) || text[at - 1] == '-' || text[at - 1] == '.')) || (end < text.size() && (Word(text[end]) || text[end] == '-'))) {
        ++at;
        continue;
      }
      const std::string number = Numbered(host);
      text.replace(at, host.size(), number);
      at += number.size();  // (never into what it just wrote: a host may be called "address")
    }
  }
  const std::string_view t = text;
  std::string out;
  out.reserve(t.size());
  size_t at = 0;
  while (at < t.size()) {
    const char c = t[at];
    const char before = at ? t[at - 1] : ' ';
    if (Word(before) && (Word(c) || c == ':')) {  // (in the middle of a word)
      out += c;
      ++at;
      continue;
    }
    // ip:port#KEY or name:port#KEY: a hash after digits, with a key's characters after it
    if (c == '#' && Digit(before)) {
      size_t digits = at, end = at + 1;
      while (digits > 0 && Digit(t[digits - 1])) --digits;
      while (end < t.size() && KeyChar(t[end])) ++end;
      if (digits > 0 && t[digits - 1] == ':' && end > at + 1) {
        // (a host's name says as much as its address: my-home.example.org:47661#KEY)
        size_t name = digits - 1;
        while (name > 0 && (Word(t[name - 1]) || t[name - 1] == '.' || t[name - 1] == '-')) --name;
        const std::string host(t.substr(name, digits - 1 - name)), tail = host + std::string(t.substr(digits - 1, at - digits + 1));
        if (std::any_of(host.begin(), host.end(), [](char ch) { return Word(ch) && !Digit(ch); }) && host != "localhost" && out.ends_with(tail)) {
          out.resize(out.size() - tail.size());
          out += Numbered(host) + tail.substr(host.size());
        }
        out += "#<key>";
        at = end;
        continue;
      }
    }
    if (Digit(c) && before != '.') {
      uint32_t ip = 0;
      if (const size_t n = Ip4At(t, at, &ip)) {
        out += HomeIp4(ip) ? std::string(t.substr(at, n)) : Numbered(std::string(t.substr(at, n)));
        at += n;
        continue;
      }
    }
    if ((Hex(c) || c == ':') && before != ':') {
      if (const size_t n = Ip6At(t, at)) {
        const std::string_view a = t.substr(at, n);
        out += HomeIp6(a) ? std::string(a) : Numbered(std::string(a));
        at += n;
        continue;
      }
    }
    if (Hex(c)) {
      size_t end = at;
      while (end < t.size() && Word(t[end])) ++end;
      const std::string_view run = t.substr(at, end - at);
      if (run.size() >= 16 && std::all_of(run.begin(), run.end(), Hex) && SteamId(run)) {
        out += Shortened(run);
        at = end;
        continue;
      }
    }
    out += c;
    ++at;
  }
  return out;
}

}  // namespace online::privacy
