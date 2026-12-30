// OpenHoD online (F7): little-endian byte writer/reader for the mesh's control and game-lane headers.
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace online::mesh::wire {

class Writer {
 public:
  void U8(uint8_t v) { buf_.push_back(v); }
  void U16(uint16_t v) { Raw(&v, 2); }
  void U32(uint32_t v) { Raw(&v, 4); }
  void U64(uint64_t v) { Raw(&v, 8); }
  void Str(const std::string& s) {
    U16(static_cast<uint16_t>(s.size() > 0xFFFF ? 0xFFFF : s.size()));
    buf_.insert(buf_.end(), s.begin(), s.begin() + (s.size() > 0xFFFF ? 0xFFFF : s.size()));
  }
  // A text of any length (Str's length is 16 bits).
  void Text(const std::string& s) {
    U32(static_cast<uint32_t>(s.size()));
    buf_.insert(buf_.end(), s.begin(), s.end());
  }
  void Bytes(const void* p, size_t n) { Raw(p, n); }
  const std::vector<uint8_t>& data() const { return buf_; }
  std::vector<uint8_t>& data() { return buf_; }

 private:
  // The mesh runs on little-endian hosts only (x86-64, ARM64); the static_assert in mesh.cpp checks it.
  void Raw(const void* p, size_t n) {
    const auto* b = static_cast<const uint8_t*>(p);
    buf_.insert(buf_.end(), b, b + n);
  }
  std::vector<uint8_t> buf_;
};

class Reader {
 public:
  Reader(const uint8_t* p, size_t n) : p_(p), n_(n) {}
  bool ok() const { return ok_; }
  size_t left() const { return n_ - pos_; }
  const uint8_t* rest() const { return p_ + pos_; }
  uint8_t U8() { uint8_t v = 0; Raw(&v, 1); return v; }
  uint16_t U16() { uint16_t v = 0; Raw(&v, 2); return v; }
  uint32_t U32() { uint32_t v = 0; Raw(&v, 4); return v; }
  uint64_t U64() { uint64_t v = 0; Raw(&v, 8); return v; }
  std::string Str() {
    uint16_t n = U16();
    if (!ok_ || n > left()) { ok_ = false; return {}; }
    std::string s(reinterpret_cast<const char*>(p_ + pos_), n);
    pos_ += n;
    return s;
  }
  std::string Text(size_t most) {
    const uint32_t n = U32();
    if (!ok_ || n > left() || n > most) { ok_ = false; return {}; }
    std::string s(reinterpret_cast<const char*>(p_ + pos_), n);
    pos_ += n;
    return s;
  }

 private:
  void Raw(void* out, size_t n) {
    if (!ok_ || n > left()) { ok_ = false; return; }
    std::memcpy(out, p_ + pos_, n);
    pos_ += n;
  }
  const uint8_t* p_;
  size_t n_;
  size_t pos_ = 0;
  bool ok_ = true;
};

}  // namespace online::mesh::wire
