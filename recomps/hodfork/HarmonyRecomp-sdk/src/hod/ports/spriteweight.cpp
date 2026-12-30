// openhod: the sprite shaders' smoothing weights come from a getWeights fetch, read like the texels (spriteweight.h).
// Pure code (no SDK): src/hod/tests/test_spriteweight.cpp. Microcode fields as in the SDK's rex/xenos/ucode.h.
#include "spriteweight.h"

#include <atomic>
#include <bit>
#include <map>
#include <mutex>

namespace hod::spriteweight {

namespace {

std::atomic<bool> g_point_reads{true};  // false: the player's filter blends the page's reads

uint32_t Swap(uint32_t v) { return std::byteswap(v); }

struct Exec {
  uint32_t word;     // the dword that holds the sequence bits
  uint32_t shift;    // where they start in it
  uint32_t address;  // first instruction (in 3-dword slots)
  uint32_t count;
  uint32_t sequence;  // 2 bits per instruction, bit 0: fetch
};

struct Slot {
  size_t exec;
  uint32_t index;  // in its exec
  bool fetch;
};

// ALU instruction fields (ucode.h AluInstruction)
struct Alu {
  uint32_t vdest, vdest_rel, abs_const, sdest_rel, exported, vmask, smask, vclamp, sclamp, sop;
  uint32_t s1swiz, s2swiz, negates, pred_cond, predicated, relatives;
  uint32_t r1, r2, vop, sel1, sel2;
};
Alu ReadAlu(const uint32_t* w) {
  const uint32_t x = w[0], y = w[1], z = w[2];
  return Alu{x & 63,          (x >> 6) & 1,     (x >> 7) & 1,  (x >> 14) & 1,     (x >> 15) & 1,     (x >> 16) & 15,
             (x >> 20) & 15,  (x >> 24) & 1,    (x >> 25) & 1, (x >> 26) & 63,    (y >> 16) & 255,   (y >> 8) & 255,
             (y >> 24) & 7,   (y >> 27) & 1,    (y >> 28) & 1, (y >> 29) & 7,     (z >> 16) & 255,   (z >> 8) & 255,
             (z >> 24) & 31,  (z >> 31) & 1,    (z >> 30) & 1};
}

constexpr uint32_t kMul = 1, kFrc = 8, kRetainPrev = 50;   // vector / scalar opcodes
constexpr uint32_t kTextureFetch = 1, kGetWeights = 19;    // fetch opcodes
constexpr uint32_t k2D = 1;                                // fetch dimension

// A plain vector instruction: no scalar part (retain_prev, nothing written), no export, clamp, negation, |constant| or
// relative addressing.
bool PlainVector(const Alu& a) {
  return a.sop == kRetainPrev && a.smask == 0 && !a.exported && !a.vclamp && !a.sclamp && !a.negates && !a.abs_const &&
         !a.relatives && !a.vdest_rel && !a.sdest_rel && a.vmask != 0;
}

// The source component an ALU instruction reads for destination component i (swizzles are relative to i).
uint32_t Pick(uint32_t swizzle, uint32_t i) { return ((swizzle >> (2 * i)) + i) & 3; }

}  // namespace

std::optional<std::vector<uint32_t>> PatchUcode(std::span<const uint32_t> ucode) {
  if (ucode.empty() || ucode.size() % 3) return std::nullopt;
  std::vector<uint32_t> w(ucode.size());
  for (size_t i = 0; i < w.size(); ++i) w[i] = Swap(ucode[i]);
  const uint32_t slots = uint32_t(w.size() / 3);

  // Control flow: pairs of 48-bit instructions in 3 dwords, up to the first exec's instructions.
  std::vector<Exec> execs;
  uint32_t end = slots;
  for (uint32_t k = 0; k < end; ++k) {
    const uint32_t a = w[3 * k], b = w[3 * k + 1], c = w[3 * k + 2];
    const uint32_t lo[2] = {a, (b >> 16) | (c << 16)}, hi[2] = {b & 0xFFFF, c >> 16};
    for (int h = 0; h < 2; ++h) {
      const uint32_t op = hi[h] >> 12;
      // exec, exec_end, cond_exec(_end), cond_pred_exec(_end), cond_exec_pred_clean(_end): same low fields
      if (!(op >= 1 && op <= 6) && op != 13 && op != 14) continue;
      Exec e{h == 0 ? 3 * k : 3 * k + 2, h == 0 ? 16u : 0u, lo[h] & 0xFFF, (lo[h] >> 12) & 7, (lo[h] >> 16) & 0xFFF};
      if (e.address + e.count > slots) return std::nullopt;
      if (e.address < end) end = e.address;
      execs.push_back(e);
    }
  }
  std::map<uint32_t, Slot> at;  // instruction slot -> where its exec says what it is
  for (size_t x = 0; x < execs.size(); ++x)
    for (uint32_t j = 0; j < execs[x].count; ++j) {
      const auto [it, added] = at.emplace(execs[x].address + j, Slot{x, j, ((execs[x].sequence >> (2 * j)) & 1) != 0});
      if (!added) return std::nullopt;  // two execs naming one instruction: not a shape this knows
    }

  // `mul M = rN.ab, c4.xy` then `frc W = M`, the weight's u from c4.x and v from c4.y.
  struct Found {
    uint32_t frc_slot, coord_reg, u_comp, v_comp, dest_swizzle;
    Alu frc;
  };
  std::vector<Found> found;
  for (const auto& [s, where] : at) {
    if (where.fetch) continue;
    const Alu m = ReadAlu(&w[3 * s]);
    if (m.vop != kMul || !PlainVector(m) || !m.sel1 || m.sel2 || m.r2 != 4 || (m.r1 & 0xC0)) continue;
    const auto next = at.find(s + 1);
    if (next == at.end() || next->second.fetch || next->second.exec != where.exec) continue;
    const Alu f = ReadAlu(&w[3 * (s + 1)]);
    if (f.vop != kFrc || !PlainVector(f) || !f.sel1 || f.r1 != m.vdest) continue;
    int comp_of[4] = {-1, -1, -1, -1};  // M's component -> 0 (u) or 1 (v)
    int u = -1, v = -1;
    bool ok = true;
    for (uint32_t i = 0; i < 4 && ok; ++i) {
      if (!((m.vmask >> i) & 1)) continue;
      const uint32_t r = Pick(m.s1swiz, i), c = Pick(m.s2swiz, i);
      int& uv = c == 0 ? u : v;
      if (c > 1 || (uv >= 0 && uv != int(r))) ok = false;
      uv = int(r), comp_of[i] = int(c);
    }
    if (!ok || u < 0 || v < 0) continue;
    uint32_t dest_swizzle = 0;  // per component of W: 3 bits, the getWeights result's x (u) or y (v), 7 = kept
    for (uint32_t j = 0; j < 4 && ok; ++j) {
      if (!((f.vmask >> j) & 1)) {
        dest_swizzle |= 7u << (3 * j);
        continue;
      }
      const int c = comp_of[Pick(f.s1swiz, j)];
      if (c < 0) ok = false;  // reads a component the mul did not write
      dest_swizzle |= uint32_t(c) << (3 * j);
    }
    if (ok) found.push_back({s + 1, m.r1 & 63, uint32_t(u), uint32_t(v), dest_swizzle, f});
  }
  if (found.size() != 1) return std::nullopt;
  const Found& hit = found[0];

  // The page: the 2D texture fetches of rN at u / v (normalized, not relative) must all use one fetch constant.
  const uint32_t* page = nullptr;
  for (const auto& [s, where] : at) {
    if (!where.fetch) continue;
    const uint32_t* t = &w[3 * s];
    if ((t[0] & 31) != kTextureFetch || ((t[0] >> 5) & 63) != hit.coord_reg || ((t[0] >> 11) & 1) ||
        ((t[0] >> 25) & 1) || ((t[2] >> 14) & 3) != k2D || ((t[0] >> 26) & 3) != hit.u_comp ||
        ((t[0] >> 28) & 3) != hit.v_comp)
      continue;
    if (page && ((page[0] >> 20) & 31) != ((t[0] >> 20) & 31)) return std::nullopt;
    if (!page) page = t;
  }
  if (!page) return std::nullopt;

  // getWeights: the page's fetch with W as destination, offset +0.5 texel on u and v, predicated like the frc.
  uint32_t x = page[0], y = page[1], z = page[2];
  x = (x & ~31u) | kGetWeights;
  x = (x & ~(63u << 12)) | (hit.frc.vdest << 12);
  x &= ~((1u << 18) | (1u << 19));  // destination not relative, not fetch_valid_only
  x = (x & ~(63u << 26)) | (hit.u_comp << 26) | (hit.v_comp << 28);
  y = (y & ~0xFFFu) | hit.dest_swizzle;
  y = (y & ~(1u << 31)) | (hit.frc.predicated << 31);
  z = (z & ~(0x7FFFu << 16)) | (1u << 16) | (1u << 21);  // offset_x = offset_y = +1 half texel, offset_z 0
  z = (z & ~(1u << 31)) | (hit.frc.pred_cond << 31);
  w[3 * hit.frc_slot] = x, w[3 * hit.frc_slot + 1] = y, w[3 * hit.frc_slot + 2] = z;
  const Slot& where = at.at(hit.frc_slot);
  const Exec& e = execs[where.exec];
  w[e.word] |= 1u << (e.shift + 2 * where.index);  // now a fetch

  for (auto& d : w) d = Swap(d);
  return w;
}

void SetFilter(std::string_view texture_filter) {
  g_point_reads.store(texture_filter != "bilinear", std::memory_order_relaxed);
}

const uint32_t* Substitute(std::span<const uint32_t> ucode, uint64_t (*hash)(std::span<const uint8_t>)) {
  if (!g_point_reads.load(std::memory_order_relaxed)) return nullptr;
  bool sized = false;
  for (const auto& s : kSpriteShaders) sized |= s.dwords == ucode.size();
  if (!sized) return nullptr;
  const uint64_t h = hash(std::span(reinterpret_cast<const uint8_t*>(ucode.data()), ucode.size_bytes()));
  bool listed = false;
  for (const auto& s : kSpriteShaders) listed |= s.hash == h && s.dwords == ucode.size();
  if (!listed) return nullptr;
  static std::mutex lock;
  static std::map<uint64_t, std::optional<std::vector<uint32_t>>> made;  // never erased: the copies stay put
  std::lock_guard guard(lock);
  auto it = made.find(h);
  if (it == made.end()) it = made.emplace(h, PatchUcode(ucode)).first;
  return it->second ? it->second->data() : nullptr;
}

}  // namespace hod::spriteweight
