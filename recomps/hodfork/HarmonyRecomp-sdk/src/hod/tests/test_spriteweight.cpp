// openhod: the sprite shaders' getWeights patch (src/hod/ports/spriteweight.h) on made-up microcode, read back with the
// SDK's own ucode.h decoders, and the cases it must leave alone.
//   test_spriteweight.exe [shader.arc]   (the game's archive given: exactly the eight listed shaders are patched, and
//                                         their hashes and sizes are the listed ones; it prints the list)
#include <algorithm>
#include <bit>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <set>
#include <vector>

#include <rex/hash.h>
#include <rex/xenos/ucode.h>

#include "../ports/spriteweight.h"
#include "../shader_arc.h"

namespace sw = hod::spriteweight;
namespace uc = rex::xenos::ucode;

static int g_fail = 0, g_checks = 0;
#define CHECK(cond, what)                                                \
  do {                                                                   \
    ++g_checks;                                                          \
    if (!(cond)) ++g_fail, std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, what); \
  } while (0)

namespace {

// Instruction words (native order); fields as in ucode.h.
struct Words3 {
  uint32_t x, y, z;
};
constexpr uint32_t kKeep = 7;
Words3 TFetch(uint32_t dst, uint32_t dst_swz, uint32_t src, uint32_t u, uint32_t v, uint32_t tf) {
  return {1u | (src << 5) | (dst << 12) | (tf << 20) | (u << 26) | (v << 28),
          dst_swz | (3u << 12) | (3u << 14) | (3u << 16) | (1u << 28), 1u << 14};
}
// vector op with no scalar part (retain_prev); swizzles relative per component
Words3 Alu(uint32_t op, uint32_t dst, uint32_t mask, uint32_t s1, bool s1_temp, uint32_t s1swz, uint32_t s2,
           bool s2_temp, uint32_t s2swz) {
  return {dst | (mask << 16) | (50u << 26), (s1swz << 16) | (s2swz << 8),
          (s1 << 16) | (s2 << 8) | (op << 24) | (uint32_t(s1_temp) << 31) | (uint32_t(s2_temp) << 30)};
}
uint32_t Rel(const char* sw) {  // "xxyy" -> relative swizzle bits
  uint32_t r = 0;
  for (uint32_t i = 0; i < 4; ++i) r |= ((uint32_t(std::strchr("xyzw", sw[i]) - "xyzw") - i) & 3) << (2 * i);
  return r;
}

// One exec_end over `ins` (slot 1 on), sequence from which are fetches; padded with zero slots to `dwords`.
std::vector<uint32_t> Shader(const std::vector<std::pair<Words3, bool>>& ins, size_t dwords = 0) {
  uint32_t seq = 0;
  for (size_t j = 0; j < ins.size(); ++j) seq |= uint32_t(ins[j].second) << (2 * j);
  std::vector<uint32_t> w = {1u | (uint32_t(ins.size()) << 12) | (seq << 16), 2u << 12, 0};
  for (const auto& [i, fetch] : ins) w.insert(w.end(), {i.x, i.y, i.z});
  if (w.size() < dwords) w.resize(dwords, 0);
  for (auto& d : w) d = std::byteswap(d);
  return w;
}
std::vector<uint32_t> Native(const std::vector<uint32_t>& be) {
  std::vector<uint32_t> w(be);
  for (auto& d : w) d = std::byteswap(d);
  return w;
}

const Words3 kRead = TFetch(0, kKeep | kKeep << 3 | kKeep << 6 | 0 << 9, 0, 0, 1, 3);  // tfetch r0.___x <- r0.xy tf3
const Words3 kMulM = Alu(1, 2, 0b0011, 0, true, Rel("xyyy"), 4, false, Rel("xyyy"));  // mul r2.xy = r0.xy, c4.xy
const Words3 kFrcW = Alu(8, 4, 0b0110, 2, true, Rel("xxyy"), 0, true, 0);              // frc r4.yz = r2.xxyy

uint64_t FakeHash(std::span<const uint8_t>) { return sw::kSpriteShaders[0].hash; }
uint64_t OtherHash(std::span<const uint8_t>) { return 1; }

}  // namespace

int main(int argc, char** argv) {
  // The shape: read, mul, frc.
  {
    const auto in = Shader({{kRead, true}, {kMulM, false}, {kFrcW, false}});
    const auto out = sw::PatchUcode(in);
    CHECK(out && out->size() == in.size(), "the shape is patched");
    if (out) {
      const auto w = Native(*out), was = Native(in);
      uc::ControlFlowInstruction cf[2];
      uc::UnpackControlFlowInstructions(w.data(), cf);
      CHECK(cf[0].exec.GetSequence() == (1u | 1u << 4), "the exec calls instruction 3 a fetch now");
      CHECK(cf[0].exec.GetAddress() == 1 && cf[0].exec.GetCount() == 3, "the exec is otherwise the same");
      uc::TextureFetchInstruction t;
      std::memcpy(&t, &w[9], sizeof(t));
      CHECK(t.GetOpcode() == uc::FetchOpcode::kGetTextureWeights, "getWeights");
      CHECK(t.GetFetchConstantIndex() == 3, "of the page the read uses");
      CHECK(t.GetDest() == 4 && !t.IsDestRelative(), "into the frc's register");
      CHECK(t.GetDestSwizzle() == (kKeep | 0u << 3 | 1u << 6 | kKeep << 9), "u weight to .y, v weight to .z, x / w kept");
      CHECK(t.GetSrcReg() == 0 && !t.IsSrcRelative() && (t.GetSrcSwizzle() & 15) == (0u | 1u << 2), "at r0.xy");
      CHECK(t.GetDimension() == rex::xenos::FetchOpDimension::k2D && !t.HasUnnormalizedCoordinates(), "2D, normalized");
      CHECK(t.GetOffsetX() == 0.5f && t.GetOffsetY() == 0.5f && t.GetOffsetZ() == 0.0f, "offset +0.5 texel");
      CHECK(!t.IsPredicated() && !t.IsFetchValidOnly(), "not predicated");
      CHECK(std::equal(w.begin() + 3, w.begin() + 9, was.begin() + 3), "the read and the mul are untouched");
      CHECK(w[1] == was[1] && w[2] == was[2] && (w[0] & ~(1u << 20)) == was[0], "only the one sequence bit changes");
    }
  }
  // Predicated, the mul writing .zw from r0.xxxy (u from x, v from y), frc r5.xy = r1.zwww; and in the second CF slot.
  {
    Words3 mul = Alu(1, 1, 0b1100, 0, true, Rel("xxxy"), 4, false, Rel("xxxy"));
    Words3 frc = Alu(8, 5, 0b0011, 1, true, Rel("zwww"), 0, true, 0);
    frc.y |= (1u << 28) | (1u << 27);  // (p0)
    std::vector<uint32_t> w = {0, (1u << 16) /* nop in slot 0, exec_end in slot 1 */, 0};
    const uint32_t lo = 1u | (3u << 12) | (1u << 16);
    w[1] = (lo & 0xFFFF) << 16, w[2] = (lo >> 16) | ((2u << 12) << 16);
    w.insert(w.end(), {kRead.x, kRead.y, kRead.z, mul.x, mul.y, mul.z, frc.x, frc.y, frc.z});
    for (auto& d : w) d = std::byteswap(d);
    const auto out = sw::PatchUcode(w);
    CHECK(out.has_value(), "second CF slot, .zw, predicated");
    if (out) {
      const auto n = Native(*out);
      uc::ControlFlowInstruction cf[2];
      uc::UnpackControlFlowInstructions(n.data(), cf);
      CHECK(cf[1].exec.GetSequence() == (1u | 1u << 4), "the second slot's exec has the bit");
      uc::TextureFetchInstruction t;
      std::memcpy(&t, &n[9], sizeof(t));
      CHECK(t.GetDest() == 5 && t.GetDestSwizzle() == (0u | 1u << 3 | kKeep << 6 | kKeep << 9), "r5.xy = u, v");
      CHECK(t.IsPredicated() && t.GetPredicateCondition(), "(p0) like the frc");
    }
  }
  // Left alone.
  {
    auto frc_scalar = kFrcW;
    frc_scalar.x = (frc_scalar.x & ~(63u << 26)) | (0u << 26);  // adds in the scalar slot
    CHECK(!sw::PatchUcode(Shader({{kRead, true}, {kMulM, false}, {frc_scalar, false}})), "frc with a scalar part");
    CHECK(!sw::PatchUcode(Shader({{kRead, true}, {kMulM, false}, {kRead, true}, {kFrcW, false}})), "frc not next");
    CHECK(!sw::PatchUcode(Shader({{kRead, true}, {kMulM, false}, {kFrcW, false}, {kMulM, false}, {kFrcW, false}})),
          "two of them");
    const Words3 c5 = Alu(1, 2, 0b0011, 0, true, Rel("xyyy"), 5, false, Rel("xyyy"));
    CHECK(!sw::PatchUcode(Shader({{kRead, true}, {c5, false}, {kFrcW, false}})), "another constant than c4");
    const Words3 cyx = Alu(1, 2, 0b0011, 0, true, Rel("xyyy"), 4, false, Rel("yxxx"));
    CHECK(!sw::PatchUcode(Shader({{kRead, true}, {cyx, false}, {kFrcW, false}})), "u against c4.y");
    CHECK(!sw::PatchUcode(Shader({{kMulM, false}, {kFrcW, false}})), "no read of the page");
    const Words3 other = TFetch(1, kKeep | kKeep << 3 | kKeep << 6 | 0 << 9, 0, 0, 1, 5);
    CHECK(!sw::PatchUcode(Shader({{kRead, true}, {other, true}, {kMulM, false}, {kFrcW, false}})), "two pages");
    const Words3 yx = TFetch(0, kKeep | kKeep << 3 | kKeep << 6 | 0 << 9, 0, 1, 0, 3);
    CHECK(!sw::PatchUcode(Shader({{yx, true}, {kMulM, false}, {kFrcW, false}})), "the read at v / u");
    CHECK(!sw::PatchUcode(std::vector<uint32_t>(4, 0)), "not whole slots");
  }
  // Substitute: only listed hashes and sizes, only with point reads.
  {
    const size_t n = sw::kSpriteShaders[0].dwords;
    const auto in = Shader({{kRead, true}, {kMulM, false}, {kFrcW, false}}, n);
    sw::SetFilter("game");
    const uint32_t* got = sw::Substitute(in, FakeHash);
    CHECK(got && std::equal(got, got + n, sw::PatchUcode(in)->begin()), "a listed shader gets the patched copy");
    CHECK(sw::Substitute(in, FakeHash) == got, "the same copy every time");
    CHECK(!sw::Substitute(in, OtherHash), "another hash");
    CHECK(!sw::Substitute(Shader({{kRead, true}, {kMulM, false}, {kFrcW, false}}, n + 3), FakeHash), "another size");
    sw::SetFilter("bilinear");
    CHECK(!sw::Substitute(in, FakeHash), "the player's bilinear filter: the game's shader");
    sw::SetFilter("point");
    CHECK(sw::Substitute(in, FakeHash) == got, "back with point reads");
  }
  // The game's archive: exactly the listed eight, by hash and size.
  if (argc > 1) {
    std::ifstream f(argv[1], std::ios::binary);
    const std::vector<uint8_t> arc((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    std::set<uint64_t> seen;
    int patched = 0, pixel = 0;
    for (const auto& s : hod::shader_arc::ReadShaders(arc)) {
      if (!s.pixel) continue;
      ++pixel;
      const auto out = sw::PatchUcode(s.ucode);
      const uint64_t h =
          rex::HashXXH3(std::span(reinterpret_cast<const uint8_t*>(s.ucode.data()), s.ucode.size() * 4));
      bool listed = false;
      for (const auto& l : sw::kSpriteShaders) listed |= l.hash == h && l.dwords == s.ucode.size();
      if (!out) {
        CHECK(!listed, "a listed shader patches");
        continue;
      }
      ++patched, seen.insert(h);
      std::printf("    {0x%016llXull, %zu},\n", (unsigned long long)h, s.ucode.size());
      CHECK(listed, "a patched shader is listed");
    }
    CHECK(patched == 8 && seen.size() == 8, "eight sprite shaders in the archive");
    CHECK(std::size(sw::kSpriteShaders) == 8, "eight listed");
    std::printf("test_spriteweight: shader.arc: %d pixel shaders, %d patched\n", pixel, patched);
  }
  if (g_fail) return std::printf("test_spriteweight: %d of %d FAILED\n", g_fail, g_checks), 1;
  std::printf("test_spriteweight: %d checks passed\n", g_checks);
  return 0;
}
