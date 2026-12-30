// OpenHoD: the shipped list of the game's vertex shaders for the shader pre-compile. See shader_list.h.
#include "shader_list.h"

#include <algorithm>
#include <charconv>
#include <cstring>
#include <format>
#include <utility>

namespace hod::shader_arc {

namespace {

constexpr std::string_view kHead = "openhod-shader-list 1";

// The bits of each word of a vertex fetch instruction a layout sets: prefetch count; swizzle, signed, integer, format,
// exponent, mini fetch; stride and offset.
constexpr uint32_t kMasks[3] = {0x38000000, 0x7F3F3FFF, 0x7FFFFFFF};

std::string_view Cut(std::string_view& rest, char at) {
  const size_t end = rest.find(at);
  const std::string_view part = rest.substr(0, end);
  rest = end == std::string_view::npos ? std::string_view() : rest.substr(end + 1);
  return part;
}

template <typename T>
bool Number(std::string_view text, T& out, int base = 16) {
  const auto r = std::from_chars(text.data(), text.data() + text.size(), out, base);
  return r.ec == std::errc() && r.ptr == text.data() + text.size() && !text.empty();
}

bool ReadLayout(std::string_view text, FetchLayout& out) {
  // dword : prefetch : swizzle : signed : integer : format : exponent : mini : stride : offset
  constexpr uint32_t kMax[10] = {0xFFFF, 7, 0xFFF, 1, 1, 63, 63, 1, 0xFF, 0x7FFFFF};
  uint32_t v[10];
  for (int i = 0; i < 10; ++i) {
    if (!Number(Cut(text, ':'), v[i]) || v[i] > kMax[i]) return false;
  }
  if (!text.empty()) return false;
  out.dword = v[0];
  out.words[0] = v[1] << 27;
  out.words[1] = v[2] | v[3] << 12 | v[4] << 13 | v[5] << 16 | v[6] << 24 | v[7] << 30;
  out.words[2] = v[8] | v[9] << 8;
  return true;
}

bool ReadLine(std::string_view line, ListedShader& out) {
  const std::string_view kind = Cut(line, ' ');
  if (!Number(Cut(line, ' '), out.hash)) return false;
  if (kind == "exe") {
    return Number(Cut(line, ' '), out.address) && Number(Cut(line, ' '), out.size) && line.empty() && out.size &&
           out.size <= 0x10000 && out.size % 4 == 0 && out.address % 4 == 0;
  }
  if (kind != "arc") return false;
  out.program = Cut(line, ' ');
  if (out.program.empty() || !Number(Cut(line, ' '), out.number, 10)) return false;
  while (!line.empty()) {
    if (!ReadLayout(Cut(line, ' '), out.layouts.emplace_back())) return false;
  }
  return true;
}

uint32_t Swap(uint32_t v) { return v >> 24 | (v >> 8 & 0xFF00) | (v << 8 & 0xFF0000) | v << 24; }

}  // namespace

std::optional<std::vector<ListedShader>> ReadList(std::string_view text, std::string* error) {
  std::vector<ListedShader> list;
  for (int number = 1; !text.empty(); ++number) {
    std::string_view line = Cut(text, '\n');
    if (line.ends_with('\r')) line.remove_suffix(1);
    if (number == 1) {
      if (line == kHead) continue;
      if (error) *error = "made for another version of the game";
      return std::nullopt;
    }
    if (line.empty() || line[0] == '#') continue;
    if (!ReadLine(line, list.emplace_back())) {
      if (error) *error = std::format("line {} is damaged", number);
      return std::nullopt;
    }
  }
  return list;
}

bool FillLayouts(std::span<const FetchLayout> layouts, std::vector<uint32_t>& ucode) {
  std::vector<uint32_t> filled = ucode;
  for (const FetchLayout& layout : layouts) {
    if (layout.dword % 3 || layout.dword + 3 > filled.size()) return false;
    uint32_t* at = filled.data() + layout.dword;
    const uint32_t first = Swap(at[0]);
    if ((first & 0x1F) != 0 || !(first & 1u << 19)) return false;  // not a vertex fetch
    for (int i = 0; i < 3; ++i) at[i] = Swap((Swap(at[i]) & ~kMasks[i]) | (layout.words[i] & kMasks[i]));
  }
  ucode = std::move(filled);
  return true;
}

std::vector<Shader> MakeListed(std::span<const ListedShader> list, std::span<const Entry> entries, const ReadExe& exe,
                               const HashCode& hash) {
  std::vector<Shader> made;
  for (const ListedShader& listed : list) {
    Shader shader;
    if (listed.program.empty()) {
      const std::span<const uint8_t> code = exe(listed.address, listed.size);
      if (code.size() != listed.size) continue;
      shader.ucode.resize(listed.size / 4);
      std::memcpy(shader.ucode.data(), code.data(), code.size());
    } else {
      const auto entry = std::ranges::find(entries, listed.program, &Entry::name);
      if (entry == entries.end()) continue;
      std::vector<Shader> vertex = ReadGsp(entry->data);
      std::erase_if(vertex, [](const Shader& s) { return s.pixel; });
      if (listed.number >= vertex.size()) continue;
      shader = std::move(vertex[listed.number]);
      if (!FillLayouts(listed.layouts, shader.ucode)) continue;
    }
    const auto* bytes = reinterpret_cast<const uint8_t*>(shader.ucode.data());
    if (hash({bytes, shader.ucode.size() * 4}) == listed.hash) made.push_back(std::move(shader));
  }
  return made;
}

}  // namespace hod::shader_arc
