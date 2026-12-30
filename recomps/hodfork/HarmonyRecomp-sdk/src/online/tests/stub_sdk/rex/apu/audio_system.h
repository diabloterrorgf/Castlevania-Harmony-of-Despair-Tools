#pragma once
#include <cstdint>
namespace rex::apu {
struct AudioStats {
  uint64_t underruns = 0;
};
class IAudioSystem {  // (pred_game.cpp reads the underruns)
 public:
  virtual ~IAudioSystem() = default;
  virtual AudioStats GetStats() = 0;
};
}  // namespace rex::apu
