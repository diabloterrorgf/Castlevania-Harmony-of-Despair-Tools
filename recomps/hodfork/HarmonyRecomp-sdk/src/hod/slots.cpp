// hodfork: the clone slot allocator (slots.h).
#include "slots.h"

#include <array>
#include <mutex>

namespace hod::slots {

namespace {

std::mutex g_mu;
std::array<std::string, kCount> g_owner;  // "" = free (under g_mu)
std::array<std::string, kPlayerCount> g_player;  // "" = free (under g_mu)

struct PlayerSlot {
  uint32_t base, size;
};
constexpr PlayerSlot kPlayer[kPlayerCount] = {
    {0x836C0000u, 0x140000u},  // P0: up to dllshotregionfire (0x83800000)
    {0x85700000u, kPlayerSlotSize}, {0x85900000u, kPlayerSlotSize}, {0x85B00000u, kPlayerSlotSize},
    {0x85D00000u, kPlayerSlotSize},  // P1-P4: the seat modules' bases, plus the free fourth
    {0x89380000u, kPlayerSlotSize}, {0x89580000u, kPlayerSlotSize}, {0x89780000u, kPlayerSlotSize},
    {0x89980000u, kPlayerSlotSize}, {0x89B80000u, kPlayerSlotSize},  // P5-P9
    {0x89D80000u, 0x180000u},  // P10: up to clone run 1 (0x89F00000)
};

}  // namespace

uint32_t BaseOf(int index) {
  if (index < 0 || index >= kCount) return 0;
  const uint32_t run = index < static_cast<int>(kPerRun) ? kRun0 : kRun1;
  return run + static_cast<uint32_t>(index % kPerRun) * kSlotSize;
}

int IndexOf(uint32_t base) {
  if (base % kSlotSize) return -1;
  if (base >= kRun0 && (base - kRun0) / kSlotSize < kPerRun) return static_cast<int>((base - kRun0) / kSlotSize);
  if (base >= kRun1 && (base - kRun1) / kSlotSize < kPerRun)
    return static_cast<int>(kPerRun + (base - kRun1) / kSlotSize);
  return -1;
}

int SlotOfAddress(uint32_t addr) { return IndexOf(addr - addr % kSlotSize); }

Claim ClaimAt(uint32_t base, const std::string& owner) {
  if (owner.empty()) return Claim::kBadName;
  const int i = IndexOf(base);
  if (i < 0) return Claim::kNotASlot;
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_owner[i] == owner) return Claim::kSame;
  if (!g_owner[i].empty()) return Claim::kTaken;
  g_owner[i] = owner;
  return Claim::kOk;
}

int Release(const std::string& owner) {
  if (owner.empty()) return 0;
  std::lock_guard<std::mutex> lock(g_mu);
  int n = 0;
  for (auto& o : g_owner) {
    if (o == owner) {
      o.clear();
      ++n;
    }
  }
  return n;
}

std::string OwnerOf(int index) {
  if (index < 0 || index >= kCount) return {};
  std::lock_guard<std::mutex> lock(g_mu);
  return g_owner[index];
}

std::vector<Entry> Claimed() {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<Entry> out;
  for (int i = 0; i < kCount; ++i) {
    if (!g_owner[i].empty()) out.push_back({i, BaseOf(i), g_owner[i]});
  }
  return out;
}

int FreeCount() {
  std::lock_guard<std::mutex> lock(g_mu);
  int n = 0;
  for (const auto& o : g_owner) n += o.empty();
  return n;
}

std::vector<Range> FreeRanges(bool slots_known) {
  std::vector<Range> out{kBelowGame};
  if (!slots_known) return out;
  std::lock_guard<std::mutex> lock(g_mu);
  for (int i = 0; i < kCount; ++i) {
    if (!g_owner[i].empty()) continue;
    const uint32_t low = BaseOf(i), high = low + (kSlotSize - 1);
    if (out.back().high + 1 == low) {
      out.back().high = high;
    } else {
      out.push_back({low, high});
    }
  }
  return out;
}

void Reset() {
  std::lock_guard<std::mutex> lock(g_mu);
  for (auto& o : g_owner) o.clear();
  for (auto& o : g_player) o.clear();
}

const char* Text(Claim c) {
  switch (c) {
    case Claim::kOk: return "claimed";
    case Claim::kSame: return "already held by the same owner";
    case Claim::kTaken: return "held by another owner";
    case Claim::kNotASlot: return "not one of the 64 clone slots";
    case Claim::kBadName: return "no owner name";
  }
  return "?";
}

uint32_t PlayerBaseOf(int index) { return index >= 0 && index < kPlayerCount ? kPlayer[index].base : 0; }

uint32_t PlayerSizeOf(int index) { return index >= 0 && index < kPlayerCount ? kPlayer[index].size : 0; }

int PlayerIndexOf(uint32_t base) {
  for (int i = 0; i < kPlayerCount; ++i) {
    if (kPlayer[i].base == base) return i;
  }
  return -1;
}

int PlayerSlotOf(uint32_t addr) {
  for (int i = 0; i < kPlayerCount; ++i) {
    if (addr >= kPlayer[i].base && addr - kPlayer[i].base < kPlayer[i].size) return i;
  }
  return -1;
}

PlayerClaim ClaimPlayer(uint32_t base, uint32_t bytes, const std::string& owner) {
  if (owner.empty()) return PlayerClaim::kBadName;
  const int i = PlayerIndexOf(base);
  if (i < 0) return PlayerClaim::kNotASlot;
  if (bytes > kPlayer[i].size) return PlayerClaim::kTooBig;
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_player[i] == owner) return PlayerClaim::kSame;
  if (!g_player[i].empty()) return PlayerClaim::kTaken;
  g_player[i] = owner;
  return PlayerClaim::kOk;
}

int ReleasePlayer(const std::string& owner) {
  if (owner.empty()) return 0;
  std::lock_guard<std::mutex> lock(g_mu);
  int n = 0;
  for (auto& o : g_player) {
    if (o == owner) {
      o.clear();
      ++n;
    }
  }
  return n;
}

std::string PlayerOwnerOf(int index) {
  if (index < 0 || index >= kPlayerCount) return {};
  std::lock_guard<std::mutex> lock(g_mu);
  return g_player[index];
}

const char* Text(PlayerClaim c) {
  switch (c) {
    case PlayerClaim::kOk: return "claimed";
    case PlayerClaim::kSame: return "already held by the same owner";
    case PlayerClaim::kTaken: return "held by another image (two images at one base in one stage)";
    case PlayerClaim::kNotASlot: return "not one of the 11 player slots";
    case PlayerClaim::kTooBig: return "the image does not fit the slot";
    case PlayerClaim::kBadName: return "no owner name";
  }
  return "?";
}

}  // namespace hod::slots
