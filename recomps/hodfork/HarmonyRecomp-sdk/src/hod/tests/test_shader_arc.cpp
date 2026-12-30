// OpenHoD: offline tests of the shader.arc reader (src/hod/shader_arc.h) on a made-up archive (stored, zlib fixed /
// dynamic / stored-block entries; shader_arc_vectors.inc, no game data).
//   test_shader_arc.exe [shader.arc]   (a real archive given: every entry must read and every .gsp give shaders)
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "../shader_arc.h"
#include "../shader_list.h"

using namespace hod::shader_arc;

static int g_failures = 0;
static int g_checks = 0;

#define CHECK(cond, what)                                  \
  do {                                                     \
    ++g_checks;                                            \
    if (!(cond)) {                                         \
      ++g_failures;                                        \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, what); \
    }                                                      \
  } while (0)

#include "shader_arc_vectors.inc"

static std::vector<uint32_t> Words(const uint8_t* bytes, size_t n) {
  std::vector<uint32_t> w(n / 4);
  std::memcpy(w.data(), bytes, n);
  return w;
}

static void Put(std::vector<uint8_t>& out, std::initializer_list<uint32_t> words) {
  for (uint32_t w : words)
    for (int s = 24; s >= 0; s -= 8) out.push_back(uint8_t(w >> s));
}

static std::vector<uint8_t> Bytes(std::initializer_list<uint32_t> words) {
  std::vector<uint8_t> out;
  Put(out, words);
  return out;
}

static std::vector<uint8_t> BytesOf(const Shader& s) {
  std::vector<uint8_t> out(s.ucode.size() * 4);
  std::memcpy(out.data(), s.ucode.data(), out.size());
  return out;
}

// The seed's shader list on a made-up program: an ALU instruction, a vertex fetch, an ALU instruction.
static void TestList() {
  Entry entry;
  entry.name = "data/shader/t.gsp";
  entry.data = {'G', 'S', 'P', 'X'};
  // A pixel blob: 8 bytes of constants, then 12 bytes of code; the record at +28.
  Put(entry.data, {kPixelBlob, 36, 20, 0, 28, 0, 28, 8, 12, 0xAAAA, 0xBBBB, 1, 2, 3});
  Put(entry.data, {kVertexBlob, 36, 36, 0, 28, 0, 28, 0, 36, 0xC80F8001, 0x00A00000, 0xA000FE00, 0x05F82000, 0x00000688,
                   0, 0xC80F8001, 0x00A00000, 0xA000FE00});
  const std::vector<Shader> raw = ReadGsp(entry.data);
  CHECK(raw.size() == 2, "both blobs read");
  if (raw.size() != 2) return;
  CHECK(BytesOf(raw[0]) == Bytes({1, 2, 3}), "the constants before the code are left out");
  CHECK(raw[1].ucode.size() == 9, "a blob without constants is read whole");
  // A record that does not add up is not believed.
  std::vector<uint8_t> odd = entry.data;
  odd[4 + 28 + 3] = 4;
  CHECK(ReadGsp(odd).size() == 2 && ReadGsp(odd)[0].ucode.size() == 5, "a record that doesn't add up: the whole blob");

  const auto game = Bytes({0xC80F8001, 0x00A00000, 0xA000FE00, 0x15F82000, 0x413F3B01, 0x103, 0xC80F8001, 0x00A00000,
                           0xA000FE00});
  const auto exe_code = Bytes({7, 8});
  // The stand-in hash: FNV-1a.
  const auto fnv = [](std::span<const uint8_t> b) {
    uint64_t h = 0xCBF29CE484222325;
    for (uint8_t c : b) h = (h ^ c) * 0x100000001B3;
    return h;
  };
  const auto exe = [&](uint32_t address, uint32_t size) {
    return address == 0x82000008 && size == 8 ? std::span<const uint8_t>(exe_code) : std::span<const uint8_t>();
  };
  char text[512];
  std::snprintf(text, sizeof text,
                "openhod-shader-list 1\r\n# a note\n\narc %016llX data/shader/t.gsp 0 3:2:B01:1:1:3F:1:1:3:1\n"
                "exe %016llX 82000008 8\n",
                (unsigned long long)fnv(game), (unsigned long long)fnv(exe_code));
  std::string error;
  auto list = ReadList(text, &error);
  CHECK(list && list->size() == 2 && error.empty(), "the list reads");
  if (!list || list->size() != 2) return;
  const std::vector<Entry> entries = {entry};
  auto made = MakeListed(*list, entries, exe, fnv);
  CHECK(made.size() == 2 && !made[0].pixel && !made[1].pixel, "both shaders made, as vertex shaders");
  CHECK(made.size() == 2 && BytesOf(made[0]) == game && BytesOf(made[1]) == exe_code, "the layout filled in");

  // Other files, or a list that does not fit them: the shader is left out.
  auto other = entries;
  other[0].data.back() ^= 1;
  CHECK(MakeListed(*list, other, exe, fnv).size() == 1, "another archive's code is not used");
  CHECK(MakeListed(*list, {}, exe, fnv).size() == 1, "no archive: the executable's shader alone");
  CHECK(MakeListed(*list, entries, [](uint32_t, uint32_t) { return std::span<const uint8_t>(); }, fnv).size() == 1,
        "nothing at the executable's address");
  auto wrong = *list;
  wrong[0].number = 1;
  wrong[1].hash ^= 1;
  CHECK(MakeListed(wrong, entries, exe, fnv).empty(), "a missing vertex shader and a wrong hash");
  std::vector<uint32_t> code = raw[1].ucode;
  FetchLayout layout = (*list)[0].layouts[0];
  for (uint32_t dword : {0u, 1u, 9u, 0xFFFFu}) {  // an ALU instruction, between two, past the end
    layout.dword = dword;
    CHECK(!FillLayouts(std::span(&layout, 1), code) && code == raw[1].ucode, "not a vertex fetch: refused, unchanged");
  }

  for (const char* bad : {"", "openhod-shader-list 2\n", "arc 1 a 0\n"}) {
    error.clear();
    const auto r = ReadList(bad, &error);
    CHECK(*bad ? !r && !error.empty() : r && r->empty(), "another version refused, an empty file is an empty list");
  }
  for (const char* line : {"arc", "arc 1", "arc 1 p", "arc 1 p x", "arc 1 p 0 1:2:3", "arc 1 p 0 3:8:0:0:0:0:0:0:0:0",
                           "arc 1 p 0 3:0:0:0:0:0:0:0:0:0:0", "arc 10000000000000000 p 0", "exe 1 82000000",
                           "exe 1 82000000 6", "exe 1 82000000 0", "exe 1 82000000 10004", "exe 1 82000000 8 8", "dll 1 82000000 8"}) {
    error.clear();
    CHECK(!ReadList(std::string("openhod-shader-list 1\n") + line, &error) && error == "line 2 is damaged", line);
  }
}

int main(int argc, char** argv) {
  const std::span<const uint8_t> arc(kArc, sizeof kArc);

  auto entries = ReadArc(arc);
  CHECK(entries.has_value(), "the archive reads");
  if (entries) {
    CHECK(entries->size() == 5, "5 entries");
    CHECK((*entries)[0].name == "data/shader/a.gsp", "first name");
    CHECK((*entries)[3].name == "data/other.bin" && (*entries)[3].data.size() == 3, "plain entry");
    CHECK((*entries)[4].data.size() == kBigSize, "big entry unpacked to its size");
    CHECK((*entries)[0].data == (*entries)[2].data, "zlib stored-block entry equals the stored entry");
    bool big_ok = (*entries)[4].data.size() == kBigSize;
    for (size_t i = 0; big_ok && i < kBigSize; ++i) big_ok = (*entries)[4].data[i] == (*entries)[0].data[i % (*entries)[0].data.size()];
    CHECK(big_ok, "dynamic-Huffman entry unpacks byte for byte");
  }

  uint8_t vs[64];
  for (int i = 0; i < 64; ++i) vs[i] = uint8_t(i);
  uint8_t ps[20];
  for (int i = 0; i < 20; ++i) ps[i] = (i % 2) ? 0xDE : 0xC0;

  std::vector<std::string> log;
  const std::vector<Shader> shaders = ReadShaders(arc, &log);
  CHECK(shaders.size() == 4, "4 shaders (duplicates dropped, kinds kept apart)");
  if (shaders.size() == 4) {
    CHECK(!shaders[0].pixel && shaders[0].ucode == Words(vs, 64), "a: vertex ucode as stored");
    CHECK(shaders[1].pixel && shaders[1].ucode == Words(ps, 20), "a: pixel ucode");
    CHECK(!shaders[2].pixel && shaders[2].ucode == Words(ps, 20), "b: vertex = a's pixel code, kept");
    CHECK(shaders[3].pixel && shaders[3].ucode == Words(vs, 64), "b: pixel = a's vertex code, kept");
  }
  CHECK(log.empty(), "no problems logged");

  // Damage: wrong magic, an entry outside the file, a broken zlib stream, a truncated table.
  std::vector<uint8_t> bad(kArc, kArc + sizeof kArc);
  bad[0] ^= 1;
  CHECK(!ReadArc(bad).has_value(), "wrong magic refused");
  std::vector<std::string> bad_log;
  CHECK(ReadShaders(bad, &bad_log).empty() && bad_log.size() == 1, "wrong magic: no shaders, one log line");
  bad.assign(kArc, kArc + sizeof kArc);
  bad[16 + 16 * 4 + 7] = 0xFF;  // big entry's data offset low byte
  bad[16 + 16 * 4 + 6] = 0xFF;
  CHECK(!ReadArc(bad).has_value(), "entry outside the file refused");
  bad.assign(kArc, kArc + sizeof kArc);
  {
    // the big entry's stream: flip a byte in its middle (the Adler-32 or the codes catch it)
    const size_t at = (size_t(kArc[16 + 64 + 4]) << 24 | size_t(kArc[16 + 64 + 5]) << 16 |
                       size_t(kArc[16 + 64 + 6]) << 8 | kArc[16 + 64 + 7]) + 40;
    bad[at] ^= 0x5A;
  }
  CHECK(!ReadArc(bad).has_value(), "damaged zlib stream refused");
  CHECK(!ReadArc(std::span<const uint8_t>(kArc, 40)).has_value(), "cut table refused");
  CHECK(!Inflate(std::span<const uint8_t>(kArc, 4), 1).has_value(), "short stream refused");

  // A .gsp whose blob points past its end gives nothing.
  std::vector<uint8_t> gsp(32, 0);
  std::memcpy(gsp.data(), "GSPX", 4);
  const uint8_t blob[12] = {0x10, 0x2A, 0x11, 0x01, 0, 0, 0, 0x10, 0, 0, 0x01, 0};
  std::memcpy(gsp.data() + 16, blob, 12);
  CHECK(ReadGsp(gsp).empty(), "blob past the end skipped");

  TestList();

  if (argc > 1) {
    std::ifstream in(argv[1], std::ios::binary);
    std::vector<uint8_t> real((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    auto real_entries = ReadArc(real);
    CHECK(real_entries.has_value(), "the real archive reads");
    std::vector<std::string> real_log;
    const auto real_shaders = ReadShaders(real, &real_log);
    size_t vertex = 0;
    for (const auto& s : real_shaders) vertex += s.pixel ? 0 : 1;
    std::printf("real archive: %zu entries, %zu shaders (%zu vertex), %zu log lines\n",
                real_entries ? real_entries->size() : 0, real_shaders.size(), vertex, real_log.size());
    for (const auto& line : real_log) std::printf("  %s\n", line.c_str());
    CHECK(!real_shaders.empty() && real_log.empty(), "every .gsp gives shaders");
  }

  std::printf("shader_arc: %d checks, %d failures\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
