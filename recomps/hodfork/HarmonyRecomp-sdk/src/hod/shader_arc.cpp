// OpenHoD: the game's own shader set (data/arc/shader.arc) for the shader pre-compile. See shader_arc.h.
#include "shader_arc.h"

#include <algorithm>
#include <array>
#include <cstring>
#include <format>
#include <set>
#include <utility>

namespace hod::shader_arc {

namespace {

uint32_t BE32(std::span<const uint8_t> b, size_t at) {
  return (uint32_t(b[at]) << 24) | (uint32_t(b[at + 1]) << 16) | (uint32_t(b[at + 2]) << 8) | uint32_t(b[at + 3]);
}

// ---- DEFLATE (RFC 1951), a small canonical-Huffman decoder after zlib's puff.c

struct Bits {
  std::span<const uint8_t> in;
  size_t pos = 0;
  uint32_t buf = 0;
  int count = 0;
  bool bad = false;

  uint32_t Get(int need) {
    uint32_t value = buf;
    while (count < need) {
      if (pos >= in.size()) {
        bad = true;
        return 0;
      }
      value |= uint32_t(in[pos++]) << count;
      count += 8;
    }
    buf = value >> need;
    count -= need;
    return value & ((1u << need) - 1);
  }
};

struct Huffman {
  std::array<uint16_t, 16> count{};  // codes per length
  std::array<uint16_t, 288> symbol{};
};

// Builds the table; false when the lengths over-subscribe a length (an incomplete code is allowed, as in puff).
bool Build(Huffman& h, const uint8_t* lengths, int n) {
  h.count.fill(0);
  for (int s = 0; s < n; ++s) ++h.count[lengths[s]];
  if (h.count[0] == n) return true;  // no codes: allowed, any use of it fails to decode
  int left = 1;
  for (int len = 1; len < 16; ++len) {
    left <<= 1;
    left -= h.count[len];
    if (left < 0) return false;
  }
  std::array<uint16_t, 16> offs{};
  for (int len = 1; len < 15; ++len) offs[len + 1] = offs[len] + h.count[len];
  for (int s = 0; s < n; ++s)
    if (lengths[s]) h.symbol[offs[lengths[s]]++] = uint16_t(s);
  return true;
}

int Decode(Bits& bits, const Huffman& h) {
  int code = 0, first = 0, index = 0;
  for (int len = 1; len < 16; ++len) {
    code |= int(bits.Get(1));
    if (bits.bad) return -1;
    const int count = h.count[len];
    if (code - count < first) return h.symbol[index + (code - first)];
    index += count;
    first += count;
    first <<= 1;
    code <<= 1;
  }
  return -1;
}

constexpr uint16_t kLenBase[29] = {3,  4,  5,  6,  7,  8,  9,  10, 11,  13,  15,  17,  19,  23, 27,
                                   31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
constexpr uint8_t kLenExtra[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
constexpr uint16_t kDistBase[30] = {1,   2,   3,   4,   5,   7,    9,    13,   17,   25,   33,   49,   65,    97,    129,
                                    193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
constexpr uint8_t kDistExtra[30] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};

bool Codes(Bits& bits, std::vector<uint8_t>& out, const Huffman& lit, const Huffman& dist, size_t limit) {
  for (;;) {
    const int symbol = Decode(bits, lit);
    if (symbol < 0) return false;
    if (symbol < 256) {
      if (out.size() >= limit) return false;
      out.push_back(uint8_t(symbol));
    } else if (symbol == 256) {
      return true;
    } else {
      const int l = symbol - 257;
      if (l >= 29) return false;
      const size_t length = kLenBase[l] + bits.Get(kLenExtra[l]);
      const int d = Decode(bits, dist);
      if (d < 0 || d >= 30 || bits.bad) return false;
      const size_t distance = kDistBase[d] + bits.Get(kDistExtra[d]);
      if (bits.bad || distance > out.size() || out.size() + length > limit) return false;
      for (size_t i = 0; i < length; ++i) out.push_back(out[out.size() - distance]);
    }
  }
}

bool InflateRaw(Bits& bits, std::vector<uint8_t>& out, size_t limit) {
  int last;
  do {
    last = int(bits.Get(1));
    const uint32_t type = bits.Get(2);
    if (bits.bad) return false;
    if (type == 0) {  // stored
      bits.buf = 0;
      bits.count = 0;
      if (bits.pos + 4 > bits.in.size()) return false;
      const size_t len = bits.in[bits.pos] | (size_t(bits.in[bits.pos + 1]) << 8);
      const size_t nlen = bits.in[bits.pos + 2] | (size_t(bits.in[bits.pos + 3]) << 8);
      bits.pos += 4;
      if (len != (~nlen & 0xFFFF) || bits.pos + len > bits.in.size() || out.size() + len > limit) return false;
      out.insert(out.end(), bits.in.begin() + bits.pos, bits.in.begin() + bits.pos + len);
      bits.pos += len;
    } else if (type == 1) {  // fixed codes
      static const auto fixed = [] {
        std::pair<Huffman, Huffman> t;
        uint8_t lengths[288];
        int s = 0;
        for (; s < 144; ++s) lengths[s] = 8;
        for (; s < 256; ++s) lengths[s] = 9;
        for (; s < 280; ++s) lengths[s] = 7;
        for (; s < 288; ++s) lengths[s] = 8;
        Build(t.first, lengths, 288);
        for (s = 0; s < 30; ++s) lengths[s] = 5;
        Build(t.second, lengths, 30);
        return t;
      }();
      if (!Codes(bits, out, fixed.first, fixed.second, limit)) return false;
    } else if (type == 2) {  // dynamic codes
      const int nlen = int(bits.Get(5)) + 257;
      const int ndist = int(bits.Get(5)) + 1;
      const int ncode = int(bits.Get(4)) + 4;
      if (bits.bad || nlen > 286 || ndist > 30) return false;
      static constexpr uint8_t kOrder[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
      uint8_t lengths[320] = {};
      for (int i = 0; i < ncode; ++i) lengths[kOrder[i]] = uint8_t(bits.Get(3));
      if (bits.bad) return false;
      Huffman lencode;
      if (!Build(lencode, lengths, 19)) return false;
      int index = 0;
      while (index < nlen + ndist) {
        int symbol = Decode(bits, lencode);
        if (symbol < 0) return false;
        if (symbol < 16) {
          lengths[index++] = uint8_t(symbol);
          continue;
        }
        uint8_t len = 0;
        int repeat;
        if (symbol == 16) {
          if (index == 0) return false;
          len = lengths[index - 1];
          repeat = 3 + int(bits.Get(2));
        } else if (symbol == 17) {
          repeat = 3 + int(bits.Get(3));
        } else {
          repeat = 11 + int(bits.Get(7));
        }
        if (bits.bad || index + repeat > nlen + ndist) return false;
        while (repeat--) lengths[index++] = len;
      }
      if (lengths[256] == 0) return false;  // no end-of-block code
      Huffman lit, dist;
      if (!Build(lit, lengths, nlen) || !Build(dist, lengths + nlen, ndist)) return false;
      if (!Codes(bits, out, lit, dist, limit)) return false;
    } else {
      return false;
    }
  } while (!last);
  return true;
}

uint32_t Adler32(std::span<const uint8_t> data) {
  uint32_t a = 1, b = 0;
  for (uint8_t byte : data) {
    a = (a + byte) % 65521;
    b = (b + a) % 65521;
  }
  return (b << 16) | a;
}

}  // namespace

std::optional<std::vector<uint8_t>> Inflate(std::span<const uint8_t> zlib_stream, size_t expected_size) {
  if (zlib_stream.size() < 6) return std::nullopt;
  const uint8_t cmf = zlib_stream[0], flg = zlib_stream[1];
  if ((cmf & 0x0F) != 8 || (cmf >> 4) > 7 || ((cmf << 8) | flg) % 31 != 0 || (flg & 0x20)) return std::nullopt;
  // Deflate expands at most 1032:1, so a damaged size field can't make the reserve below ask for gigabytes.
  if (expected_size / 1032 > zlib_stream.size()) return std::nullopt;
  Bits bits{zlib_stream.subspan(2)};
  std::vector<uint8_t> out;
  out.reserve(expected_size);
  if (!InflateRaw(bits, out, expected_size) || out.size() != expected_size) return std::nullopt;
  const size_t end = 2 + bits.pos;  // the bits left in `buf` are the last byte's padding
  if (end + 4 > zlib_stream.size() || BE32(zlib_stream, end) != Adler32(out)) return std::nullopt;
  return out;
}

std::optional<std::vector<Entry>> ReadArc(std::span<const uint8_t> arc) {
  if (arc.size() < 16 || BE32(arc, 0) != kArcMagic) return std::nullopt;
  const uint32_t count = BE32(arc, 8);
  if (count > (arc.size() - 16) / 16) return std::nullopt;
  std::vector<Entry> entries;
  entries.reserve(count);
  for (uint32_t i = 0; i < count; ++i) {
    const size_t at = 16 + size_t(i) * 16;
    const uint32_t name_off = BE32(arc, at), data_off = BE32(arc, at + 4);
    const uint32_t size = BE32(arc, at + 8), stored = BE32(arc, at + 12);
    if (name_off >= arc.size() || data_off > arc.size() || stored > arc.size() - data_off) {
      return std::nullopt;
    }
    const auto name_end = std::find(arc.begin() + name_off, arc.end(), uint8_t(0));
    if (name_end == arc.end()) return std::nullopt;
    Entry& entry = entries.emplace_back();
    entry.name.assign(arc.begin() + name_off, name_end);
    const auto raw = arc.subspan(data_off, stored);
    if (stored == size) {
      entry.data.assign(raw.begin(), raw.end());
    } else {
      auto data = Inflate(raw, size);
      if (!data) return std::nullopt;
      entry.data = std::move(*data);
    }
  }
  return entries;
}

std::vector<Shader> ReadGsp(std::span<const uint8_t> gsp) {
  std::vector<Shader> shaders;
  if (gsp.size() < 16 || std::memcmp(gsp.data(), "GSPX", 4) != 0) return shaders;
  for (size_t at = 4; at + 12 <= gsp.size(); at += 4) {
    const uint32_t word = BE32(gsp, at);
    if (word != kVertexBlob && word != kPixelBlob) continue;
    uint32_t offset = BE32(gsp, at + 4), size = BE32(gsp, at + 8);
    if (size == 0 || size % 4 != 0 || offset % 4 != 0 || offset > gsp.size() - at ||
        size > gsp.size() - at - offset) {
      continue;
    }
    // The blob's shader record (its offset at +24): where the microcode starts past the constants, and its size.
    const uint32_t record = at + 28 <= gsp.size() ? BE32(gsp, at + 24) : 0;
    if (offset >= 8 && record != 0 && record <= offset - 8) {
      const uint32_t constants = BE32(gsp, at + record), code = BE32(gsp, at + record + 4);
      if (code != 0 && constants % 4 == 0 && constants < size && code == size - constants) {
        offset += constants;
        size = code;
      }
    }
    Shader& shader = shaders.emplace_back();
    shader.pixel = word == kPixelBlob;
    shader.ucode.resize(size / 4);
    std::memcpy(shader.ucode.data(), gsp.data() + at + offset, size);
  }
  return shaders;
}

std::vector<Shader> ReadShaders(std::span<const uint8_t> arc, std::vector<std::string>* log) {
  std::vector<Shader> shaders;
  auto entries = ReadArc(arc);
  if (!entries) {
    if (log) log->push_back("not a shader archive, or damaged");
    return shaders;
  }
  std::set<std::pair<bool, std::vector<uint32_t>>> seen;
  for (const Entry& entry : *entries) {
    if (entry.name.size() < 4 || entry.name.compare(entry.name.size() - 4, 4, ".gsp") != 0) continue;
    std::vector<Shader> found = ReadGsp(entry.data);
    if (found.empty() && log) log->push_back(std::format("{}: no shaders found", entry.name));
    for (Shader& shader : found) {
      if (seen.emplace(shader.pixel, shader.ucode).second) shaders.push_back(std::move(shader));
    }
  }
  return shaders;
}

}  // namespace hod::shader_arc
