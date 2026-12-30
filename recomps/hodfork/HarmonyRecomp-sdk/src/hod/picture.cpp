// See picture.h.
#include "picture.h"

#include <array>
#include <exception>
#include <fstream>
#include <mutex>
#include <string_view>
#include <system_error>
#include <thread>
#include <utility>

namespace hod::picture {

namespace {

struct Shared {
  std::mutex mutex;
  Source source;
  std::filesystem::path folder;
  State state;
};

// Never destroyed: the thread that writes a file may outlive main().
Shared& S() {
  static Shared* s = new Shared;
  return *s;
}

void Be32(std::string& out, uint32_t v) {
  for (int shift = 24; shift >= 0; shift -= 8) out += static_cast<char>(v >> shift);
}

const std::array<uint32_t, 256>& CrcTable() {
  static const std::array<uint32_t, 256> table = [] {
    std::array<uint32_t, 256> t{};
    for (uint32_t i = 0; i < 256; ++i) {
      uint32_t c = i;
      for (int k = 0; k < 8; ++k) c = c & 1 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
      t[i] = c;
    }
    return t;
  }();
  return table;
}

void Chunk(std::string& out, const char (&type)[5], std::string_view data) {
  Be32(out, static_cast<uint32_t>(data.size()));
  const size_t from = out.size();
  out.append(type, 4).append(data);
  uint32_t crc = 0xFFFFFFFFu;
  for (size_t i = from; i < out.size(); ++i) crc = CrcTable()[(crc ^ static_cast<uint8_t>(out[i])) & 0xFF] ^ (crc >> 8);
  Be32(out, ~crc);
}

// zlib's container with stored blocks: exact and quick, about 5.5 MB for 1280x720.
std::string Stored(const std::string& raw) {
  std::string out = "\x78\x01";
  out.reserve(raw.size() + raw.size() / 65535 * 5 + 16);
  size_t at = 0;
  do {
    const size_t n = raw.size() - at < 65535 ? raw.size() - at : 65535;
    out += static_cast<char>(at + n == raw.size());
    out += static_cast<char>(n), out += static_cast<char>(n >> 8);
    out += static_cast<char>(~n), out += static_cast<char>(~n >> 8);
    out.append(raw, at, n);
    at += n;
  } while (at < raw.size());
  uint32_t a = 1, b = 0;
  for (const char c : raw) {
    a += static_cast<uint8_t>(c);
    if (a >= 65521) a -= 65521;
    b += a;
    if (b >= 65521) b -= 65521;
  }
  Be32(out, b << 16 | a);
  return out;
}

bool GoodName(const std::string& name) {
  if (name.empty() || name.size() > 64) return false;
  for (const char c : name) {
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-')) return false;
  }
  return true;
}

std::string Utf8(const std::filesystem::path& p) {
  const std::u8string t = p.u8string();
  return std::string(t.begin(), t.end());
}

// The file, or why not. Its own thread.
std::string Write(const Picture& p, const std::filesystem::path& folder, const std::filesystem::path& file) {
  if (p.pixels.empty() || p.pixels.size() != static_cast<size_t>(p.width) * p.height)
    return p.error.empty() ? "an empty picture" : p.error;
  std::error_code ec;
  std::filesystem::create_directories(folder, ec);
  if (ec) return "the folder can't be made: " + Utf8(folder);
  std::filesystem::path part = file;
  part += ".part";
  {
    const std::string png = Png(p);
    std::ofstream out(part, std::ios::binary | std::ios::trunc);
    out.write(png.data(), static_cast<std::streamsize>(png.size()));
    out.close();
    if (!out) {
      std::filesystem::remove(part, ec);
      return "the file can't be written: " + Utf8(part);
    }
  }
  std::filesystem::rename(part, file, ec);
  if (ec) {
    std::error_code ignored;
    std::filesystem::remove(part, ignored);
    return "the file can't be replaced: " + Utf8(file);
  }
  return {};
}

// On the graphics driver's thread, which waits: only hands the picture on.
void Arrived(uint32_t id, Picture p) {
  std::thread([id, p = std::move(p)] {
    std::filesystem::path folder, file;
    {
      std::lock_guard lock(S().mutex);
      folder = S().folder;
      file = folder / (S().state.name + ".png");
    }
    std::string why;
    try {
      why = Write(p, folder, file);
    } catch (const std::exception& e) {
      why = e.what();
    }
    std::lock_guard lock(S().mutex);
    State& s = S().state;
    if (s.id != id) return;
    s.width = p.width, s.height = p.height, s.bits = p.is_8bpc ? 8 : 10, s.driver = p.driver;
    s.why = why;
    if (why.empty()) s.file = Utf8(file);
    s.phase = why.empty() ? Phase::kDone : Phase::kFailed;
  }).detach();
}

}  // namespace

void Install(Source source, std::filesystem::path folder) {
  std::lock_guard lock(S().mutex);
  S().source = std::move(source);
  S().folder = std::move(folder);
}

uint32_t Save(const std::string& name, std::string* why) {
  if (!GoodName(name)) return *why = "bad name", 0;
  Source source;
  uint32_t id = 0;
  {
    std::lock_guard lock(S().mutex);
    if (!S().source) return *why = "no source", 0;
    if (S().state.phase == Phase::kBusy) return *why = "busy", 0;
    id = S().state.id + 1;
    S().state = State{};
    S().state.phase = Phase::kBusy, S().state.id = id, S().state.name = name;
    source = S().source;
  }
  source([id](Picture p) { Arrived(id, std::move(p)); });
  return id;
}

State Now() {
  std::lock_guard lock(S().mutex);
  return S().state;
}

std::string Png(const Picture& p) {
  std::string raw;
  raw.reserve((static_cast<size_t>(p.width) * 6 + 1) * p.height);
  for (uint32_t y = 0; y < p.height; ++y) {
    raw += '\0';  // (the row as it is)
    for (uint32_t x = 0; x < p.width; ++x) {
      const uint32_t pixel = p.pixels[static_cast<size_t>(y) * p.width + x];
      for (int shift = 0; shift < 30; shift += 10) {
        const uint32_t v = pixel >> shift & 0x3FF, wide = v << 6 | v >> 4;
        raw += static_cast<char>(wide >> 8), raw += static_cast<char>(wide);
      }
    }
  }
  std::string out("\x89PNG\r\n\x1A\n", 8), head;
  Be32(head, p.width), Be32(head, p.height);
  head.append("\x10\x02\x00\x00\x00", 5);  // 16 bits, RGB
  Chunk(out, "IHDR", head);
  std::string text("openhod");
  text += '\0';
  text += "driver=" + p.driver + " bits=" + (p.is_8bpc ? "8" : "10");
  Chunk(out, "tEXt", text);
  Chunk(out, "IDAT", Stored(raw));
  Chunk(out, "IEND", {});
  return out;
}

}  // namespace hod::picture
