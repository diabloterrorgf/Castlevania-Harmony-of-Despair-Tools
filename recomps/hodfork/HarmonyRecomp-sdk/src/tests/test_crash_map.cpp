// Tests for crash_map (T-recomp-fork-crash-names): a made-up linker map in the layout lld-link /MAP writes,
// frames named from it, guest functions read from sub_XXXXXXXX names. Optional argument: a real
// harmonyrecomp.map, which must parse and name an offset inside a recompiled function.

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#include "crash_map.h"

using namespace harmony::crashmap;

namespace {

int g_fail = 0;

#define CHECK(cond)                                                    \
  do {                                                                 \
    if (!(cond)) {                                                     \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);      \
      ++g_fail;                                                        \
    }                                                                  \
  } while (0)

std::FILE* MapOf(const std::string& text) {
  std::FILE* f = std::tmpfile();
  if (!f) return nullptr;
  std::fwrite(text.data(), 1, text.size(), f);
  std::rewind(f);
  return f;
}

const char* kFakeMap =
    " harmonyrecomp\r\n"
    "\r\n"
    " Timestamp is 6b1ee00c (Mon Dec 14 03:12:28 2026)\r\n"
    "\r\n"
    " Preferred load address is 0000000140000000\r\n"
    "\r\n"
    " Start         Length     Name                   Class\r\n"
    " 0001:00000000 007bb6f0H .text                   CODE\r\n"
    "\r\n"
    "  Address         Publics by Value              Rva+Base               Lib:Object\r\n"
    "\r\n"
    " 0000:00000000       __guard_fids_table         0000000000000000     <absolute>\r\n"
    " 0000:00000003       @vol.md                    0000000000000003     <absolute>\r\n"
    " 0001:00000040       ?harmonyrecomp_RegisterFunctions@@YAXPEAVIFunctionRegistrar@kernel@rex@@@Z 0000000140001040 f   harmonyrecomp_register.cpp.obj\r\n"
    " 0001:0019f760       sub_823313E0               00000001401a0760     bh_host.cpp.obj\r\n"
    " 0001:0019f8c0       sub_82332338               00000001401a08c0     bh_host.cpp.obj\r\n"
    " 0006:00000000       __imp__sub_82220000        0000000141245000     harmonyrecomp_recomp.0.cpp.obj\r\n"
    " 0006:000000c0       __imp__sub_822290B0        00000001412450c0     harmonyrecomp_recomp.0.cpp.obj\r\n"
    "\r\n"
    " entry point at         0001:007c0a04\r\n"
    "\r\n"
    " Static symbols\r\n"
    "\r\n"
    " 0001:00100000       ?Helper@?A0x1234@harmony@@YAXXZ 0000000140101000 f   crash_log.cpp.obj\r\n";

void TestParse() {
  uint64_t base = 0;
  CHECK(ParsePreferredBase(" Preferred load address is 0000000140000000", &base));
  CHECK(base == 0x140000000ull);
  CHECK(!ParsePreferredBase(" Timestamp is 6b1ee00c", &base));
  uint32_t stamp = 0;
  CHECK(ParseTimestamp(" Timestamp is 6b1f46a1 (Mon Dec 14 10:30:09 2026)\r\n", &stamp));
  CHECK(stamp == 0x6b1f46a1u);
  CHECK(ParseTimestamp(" Timestamp is 0000abcd", &stamp) && stamp == 0xabcdu);
  CHECK(!ParseTimestamp(" Timestamp is 6b1f46a1x", &stamp));
  CHECK(!ParseTimestamp(" Timestamp is ", &stamp));
  CHECK(!ParseTimestamp(" Preferred load address is 0000000140000000", &stamp));

  const char* name = nullptr;
  const char* obj = nullptr;
  size_t nl = 0, ol = 0;
  uint64_t v = 0;
  CHECK(ParseSymbolLine(" 0001:0019f760       sub_823313E0               00000001401a0760     bh_host.cpp.obj",
                        &name, &nl, &v, &obj, &ol));
  CHECK(std::string(name, nl) == "sub_823313E0");
  CHECK(v == 0x1401a0760ull);
  CHECK(std::string(obj, ol) == "bh_host.cpp.obj");
  // flags before the object
  CHECK(ParseSymbolLine(" 0001:00000040       ?F@@YAXXZ 0000000140001040 f   a.cpp.obj\r", &name, &nl, &v, &obj, &ol));
  CHECK(std::string(name, nl) == "?F@@YAXXZ" && v == 0x140001040ull && std::string(obj, ol) == "a.cpp.obj");
  // no object
  CHECK(ParseSymbolLine(" 0001:00000040 F 0000000140001040", &name, &nl, &v, &obj, &ol));
  CHECK(ol == 0);
  // not symbol lines
  CHECK(!ParseSymbolLine(" 0001:00000000 007bb6f0H .text                   CODE", &name, &nl, &v, &obj, &ol));
  CHECK(!ParseSymbolLine(" entry point at         0001:007c0a04", &name, &nl, &v, &obj, &ol));
  CHECK(!ParseSymbolLine("", &name, &nl, &v, &obj, &ol));
  CHECK(!ParseSymbolLine(" 0001:0019f760       sub_823313E0               00000001401a07     x.obj", &name, &nl, &v,
                         &obj, &ol));
}

void TestGuest() {
  uint32_t g = 0;
  CHECK(GuestFunctionOf("sub_823313E0", &g) && g == 0x823313E0u);
  CHECK(GuestFunctionOf("__imp__sub_82220000", &g) && g == 0x82220000u);
  CHECK(GuestFunctionOf("sub_8222abcd", &g) && g == 0x8222ABCDu);
  CHECK(!GuestFunctionOf("sub_8233", &g));
  CHECK(!GuestFunctionOf("sub_823313E0X", &g));
  CHECK(!GuestFunctionOf("sub_823313E01", &g));
  CHECK(!GuestFunctionOf("?Helper@@YAXXZ", &g));
  CHECK(!GuestFunctionOf("__imp__XamUserGetName", &g));
  CHECK(!GuestFunctionOf(nullptr, &g));
  CHECK(IsRecompiledObject("harmonyrecomp_recomp.0.cpp.obj"));
  CHECK(IsRecompiledObject("harmonyrecomp_recomp.17.cpp.obj"));
  CHECK(!IsRecompiledObject("bh_host.cpp.obj"));
  CHECK(!IsRecompiledObject(""));
}

void TestResolve() {
  std::FILE* f = MapOf(kFakeMap);
  CHECK(f != nullptr);
  if (!f) return;
  const uint64_t offsets[] = {
      0x1a0760 + 0x10,   // in sub_823313E0 (a port)
      0x1a08c0,          // exactly sub_82332338
      0x1245000 + 0x24,  // in the recompiled body of sub_82220000
      0x12450c0 + 0x400, // past the last symbol of section 6: still the nearest below
      0x101000 + 8,      // a static symbol, listed after the publics
      0x500,             // below every symbol but the register function? 0x1040 > 0x500: none
      0x1040 + 4,        // the mangled public with a flag
  };
  constexpr size_t n = sizeof(offsets) / sizeof(offsets[0]);
  FrameName out[n];
  const size_t named = Resolve(f, offsets, n, out);
  std::fclose(f);
  CHECK(named == n - 1);
  CHECK(out[0].found && std::strcmp(out[0].name, "sub_823313E0") == 0 && out[0].symbol_rva == 0x1a0760);
  CHECK(std::strcmp(out[0].object, "bh_host.cpp.obj") == 0);
  CHECK(out[1].found && std::strcmp(out[1].name, "sub_82332338") == 0);
  CHECK(out[2].found && std::strcmp(out[2].name, "__imp__sub_82220000") == 0);
  CHECK(IsRecompiledObject(out[2].object));
  CHECK(out[3].found && std::strcmp(out[3].name, "__imp__sub_822290B0") == 0);
  CHECK(out[4].found && std::strcmp(out[4].name, "?Helper@?A0x1234@harmony@@YAXXZ") == 0);
  CHECK(std::strcmp(out[4].object, "crash_log.cpp.obj") == 0);
  CHECK(!out[5].found);
  CHECK(out[6].found && out[6].symbol_rva == 0x1040);
  CHECK(std::strcmp(out[6].object, "harmonyrecomp_register.cpp.obj") == 0);
  uint32_t g = 0;
  CHECK(GuestFunctionOf(out[2].name, &g) && g == 0x82220000u);
}

void TestOtherBaseAndLongLines() {
  // A DLL map with another preferred base, a name longer than the line buffer and LF endings.
  std::string text = " Preferred load address is 0000000180000000\n";
  text += " 0001:00000000       ?" + std::string(5000, 'x') + "@@YAXXZ 0000000180001000     long.obj\n";
  text += " 0001:00001000       sub_82000000               0000000180002000     dll_recomp.0.cpp.obj\n";
  std::FILE* f = MapOf(text);
  CHECK(f != nullptr);
  if (!f) return;
  const uint64_t offsets[] = {0x2000 + 0x30, 0x1800};
  FrameName out[2];
  Resolve(f, offsets, 2, out);
  std::fclose(f);
  CHECK(out[0].found && std::strcmp(out[0].name, "sub_82000000") == 0 && out[0].symbol_rva == 0x2000);
  // The cut line lost its address column: no symbol at 0x1000, so 0x1800 stays unnamed.
  CHECK(!out[1].found);
}

void TestNoMap() {
  FrameName out[1];
  const uint64_t off = 0x10;
  CHECK(Resolve(nullptr, &off, 1, out) == 0 && !out[0].found);
  std::FILE* f = MapOf("not a map\r\n");
  CHECK(Resolve(f, &off, 1, out) == 0);
  if (f) std::fclose(f);
}

void TestRealMap(const char* path) {
  std::FILE* f = nullptr;
  CHECK(fopen_s(&f, path, "rb") == 0 && f != nullptr);
  if (!f) return;
  // Find one recompiled function's address in the file, then name an offset inside it.
  char line[4096];
  uint64_t base = kDefaultPreferredBase, target = 0;
  std::string want;
  while (std::fgets(line, sizeof(line), f)) {
    ParsePreferredBase(line, &base);
    const char* name = nullptr;
    const char* obj = nullptr;
    size_t nl = 0, ol = 0;
    uint64_t v = 0;
    if (ParseSymbolLine(line, &name, &nl, &v, &obj, &ol) && nl == 19 &&
        std::strncmp(name, "__imp__sub_", 11) == 0 && v > base) {
      target = v - base;
      want.assign(name, nl);
      break;
    }
  }
  std::rewind(f);
  CHECK(target != 0);
  FrameName out[1];
  Resolve(f, &target, 1, out);
  std::fclose(f);
  // sub_X and __imp__sub_X can share an address (an alias): either names the same guest function.
  uint32_t want_guest = 0, got_guest = 0;
  CHECK(GuestFunctionOf(want.c_str(), &want_guest));
  CHECK(out[0].found && out[0].symbol_rva == target && GuestFunctionOf(out[0].name, &got_guest) &&
        got_guest == want_guest);
  std::printf("real map: offset 0x%llX -> %s (%s)\n", static_cast<unsigned long long>(target), out[0].name,
              out[0].object);
}

}  // namespace

int main(int argc, char** argv) {
  TestParse();
  TestGuest();
  TestResolve();
  TestOtherBaseAndLongLines();
  TestNoMap();
  if (argc > 1) TestRealMap(argv[1]);
  if (g_fail) {
    std::printf("test_crash_map: %d failure(s)\n", g_fail);
    return 1;
  }
  std::printf("test_crash_map: OK\n");
  return 0;
}
