// tape.h: what the old AI engine did in the made-up games of runner.cpp, copies.h and dlc_run.cpp, frame by frame, so that the new one
// can be held against it when the old one is gone (SCRIPT_ENEMIES_STEP12_LIST.md, D7). hodlib/aitraces.py keeps the tapes.
//
// A tape is written while both engines run side by side, from the old one's side, and only of a case that is the same in both. Of each
// frame: its calls as text; the numbers that may be a rounding apart (speeds, places, the script's values), each when it changes; and
// from time to time a hash over all frames so far of everything that has to be the same to the last bit (the game's memory, what the
// engine keeps). A replay runs the new engine alone in the same made-up game and takes over the old one's numbers after each frame, as
// the comparison does.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>
#include <string>

// 0: without the old engine: only the replays (and the preview) are left. Step 12 takes out what this leaves out
#ifndef HOD_OLD_AI
#define HOD_OLD_AI 1
#endif

struct Tape {
  static constexpr int kHashEvery = 20;   // (frames)
  std::string data;
  size_t at = 0;
  bool on = false, bad = false;
  void num(uint64_t v) {
    for (; v > 127; v >>= 7) data += (char)(v & 127 | 128);
    data += (char)v;
  }
  uint64_t num() {
    uint64_t v = 0;
    for (int s = 0; s < 64; s += 7) {
      if (at >= data.size()) return bad = true, 0;
      const uint8_t c = (uint8_t)data[at++];
      v |= (uint64_t)(c & 127) << s;
      if (c < 128) return v;
    }
    return bad = true, 0;
  }
  template <typename T>
  void raw(T v) { data.append((const char*)&v, sizeof v); }
  template <typename T>
  T raw() {
    T v{};
    if (data.size() - at < sizeof v) return bad = true, at = data.size(), v;
    memcpy(&v, data.data() + at, sizeof v), at += sizeof v;
    return v;
  }
  void text(const std::string& s) { num(s.size()), data += s; }
  std::string text() {
    const size_t n = (size_t)num();
    if (data.size() - at < n) return bad = true, at = data.size(), "";
    at += n;
    return data.substr(at - n, n);
  }
};

// A hash of everything a case has to have in common, over all its frames
struct Sum {
  uint64_t h = 0x9E3779B97F4A7C15ull;
  void add(const void* p, size_t n) {
    const uint8_t* b = (const uint8_t*)p;
    uint64_t l[4] = {h, h ^ 0xC2B2AE3D27D4EB4Full, h + 0x165667B19E3779F9ull, ~h};
    size_t i = 0;
    for (; i + 32 <= n; i += 32)
      for (int k = 0; k < 4; k++) {
        uint64_t v;
        memcpy(&v, b + i + 8 * k, 8);
        l[k] = (l[k] ^ v) * 0x9FB21C651E98DF25ull, l[k] ^= l[k] >> 32;
      }
    for (; i < n; i++) l[0] = (l[0] ^ b[i]) * 0x100000001B3ull;
    for (uint64_t v : l) h = (h ^ v) * 0x9E3779B185EBCA87ull, h ^= h >> 29;
    h ^= n;
  }
  void add(const std::string& s) { add(s.data(), s.size()); }
};
