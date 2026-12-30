// OpenHoD: software pads (HoD Map Editor docs/research/HODSENSE_SOFTWARE_PAD.md, T-hodsense-software-pad): the pads
// Game-sense's pad server sends a test game, without a virtual controller. No SDK or game types here: the offline test
// runs it; driver.cpp gives the pads to the SDK.
//
// The game is the client of a stream (platform/localstream.h) whose address the starter hands over in HOD_SOFT_PAD.
// First line: {"softpad": 1, "instance": n, "pid": p}. Then the server sends lines
//   {"seq": s, "pads": [{"id": 1, "b": bits, "lt": 0, "rt": 0, "lx": 0, "ly": 0, "rx": 0, "ry": 0}, ...]}
// each with every plugged pad's whole state (a missing axis or button field is 0; a pad not listed is unplugged), and
// gets {"ack": s} once the driver has it. A stream that breaks, or a line that is not that, unplugs every pad; the
// feed then connects again.
//
// Threads: one of its own reads the stream; every other function from any thread (one lock, never held while waiting).
#pragma once

#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

#include "../platform/localstream.h"

namespace hod::softpad {

struct State {
  uint16_t buttons = 0;   // the title's XINPUT bits (rex/hid/pad.h)
  uint8_t lt = 0, rt = 0;
  int16_t lx = 0, ly = 0, rx = 0, ry = 0;
};

struct Pad {
  uint32_t id = 0;   // 1 up
  State state;
};

// HOD_SOFT_PAD's text: "pipe:\\.\pipe\openhod-pad-<name>" (Windows) or "socket:<path>" / "socket:@<name>". false: not one.
bool ParseAddress(const std::string& text, platform::local::Address* out);

// One line of the server's. false: not a state line (nothing written).
bool ParseLine(std::string_view line, uint64_t* seq, std::vector<Pad>* pads);

class Feed {
 public:
  ~Feed() { Stop(); }
  // Starts reading from the server at `address`; log gets a line when it connects and when it loses it.
  void Start(platform::local::Address address, int instance, void (*log)(const char* line));
  void Stop();
  // True once the server's first state is in; waits for it at most ms.
  bool WaitFirst(int ms);

  // Changes whenever a pad is plugged or unplugged.
  uint64_t Revision() const;
  std::vector<uint32_t> Ids() const;
  // The pad's state now. false: no such pad.
  bool Read(uint32_t id, State* out) const;
  // The buttons that went down since the last call.
  uint16_t TakePresses(uint32_t id);
  // Per stick the sample furthest from the centre and per trigger the highest since the last call. false: none came.
  bool TakeExtremes(uint32_t id, State* out);

  // A new list of pads, as a line brings it (the stream's thread; tests).
  void Apply(const std::vector<Pad>& pads);

 private:
  struct Held {
    Pad pad;
    uint16_t presses = 0;
    State extremes;
    bool moved = false;
  };
  void Run(platform::local::Address address, int instance, void (*log)(const char* line));
  // Reads until the stream ends or a line is wrong; why it ended.
  const char* Serve(platform::local::Stream& stream);
  Held* Find(uint32_t id);

  mutable std::mutex mutex_;
  std::condition_variable first_;
  bool has_first_ = false;
  std::vector<Held> pads_;
  uint64_t revision_ = 1;
  platform::local::Signal stop_{true}, wake_{false};
  std::thread thread_;
};

}  // namespace hod::softpad
