// openhod: the character table's builder (sub_8245BFA8) as a copy-port: its generated body (char_table.inc, written by
// gen_copyport.py from the codegen) with one edit at the head of its package loop: BuildPackage below takes a package
// with several .def files and makes a record for every character in it (chars/charpack.h has the rules). A package it
// doesn't take (every official one, and one with a single .def) runs the game's own code, unchanged; so do the base
// game's characters, the sort and the list count. test_char_table.cpp runs it against the generated original.
//
// Not a hook of its own: chars_game.cpp's wrapper runs it in place of the game's function.
#include "../chars/charpack.h"
#include "../ids/registry.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
// (the functions the builder calls: the test defines them)
#define CALLEE(name) extern "C" REX_FUNC(name);
CALLEE(__savegprlr_14) CALLEE(__restgprlr_14) CALLEE(sub_82223348) CALLEE(sub_82249098) CALLEE(sub_822492F8)
CALLEE(sub_8224E350) CALLEE(sub_82371AF8) CALLEE(sub_8245D4A8) CALLEE(sub_8245D8D0) CALLEE(sub_8245F988)
CALLEE(sub_824602B0) CALLEE(sub_8259C750) CALLEE(sub_8259C830) CALLEE(sub_825FC4B0) CALLEE(sub_825FC588)
CALLEE(sub_82656D08) CALLEE(sub_82656D98) CALLEE(sub_82656DF0) CALLEE(sub_82755C60) CALLEE(sub_82755CD0)
CALLEE(sub_82755D90)
#undef CALLEE
#else
#include <rex/logging/log_category.h>

#include "harmonyrecomp_funcs.h"
#endif
#include "port_common.h"

#include <cstring>
#include <string>
#include <vector>

namespace {

using hod::port::L32;
using hod::port::L8;
using hod::port::S32;
namespace pack = hod::chars::pack;

#if !defined(HOD_PORT_TEST)
const bool kLogSet = (pack::SetLog([](const std::string& l) { REXLOG_WARN("openhod: chars: {}", l); }), true);
#endif

// The builder's own search strings (its r20, r15, r16): "data/player/", ".def", ".dll".
constexpr uint32_t kPlayerDir = 0x821E92C8, kDefExt = 0x821E92D8, kDllExt = 0x821E17EC;
// A package entry (36 bytes): +16 the vector of its files' paths (28-byte strings), +32 its number.
constexpr uint32_t kFilesBegin = 20, kFilesEnd = 24, kNumber = 32, kStringBytes = 28;
// A def file: u32 count, then the entries: +104 the module name (16 bytes), +137 n, (n + 35) * 4 bytes in all.
constexpr uint32_t kModule = 104, kModuleBytes = 16, kExtra = 137, kEntryMin = 140;
// The builder's frame: the file loader object's pointer, and the record it fills (then +648 / +664 of it).
constexpr uint32_t kFrameLoader = 80, kFrameRecord = 128, kRecPosition = 648, kRecPackage = 664;

uint32_t TextAt(uint8_t* base, uint32_t str) { return L32(base, str + 24) < 16 ? str + 4 : L32(base, str + 4); }

// True: the package's records are made (ctx: the builder's, in its frame).
bool BuildPackage(PPCContext& ctx, uint8_t* base, uint32_t entry, uint32_t position) {
  const uint32_t number = L32(base, entry + kNumber);
  if (hod::ids::IsOfficial(hod::ids::Kind::Package, number)) return false;
  const auto text = [base](uint32_t at, uint32_t n) { return std::string(reinterpret_cast<char*>(base + at), n); };
  const std::string dir = text(kPlayerDir, 12), def_ext = text(kDefExt, 4), dll_ext = text(kDllExt, 4);
  std::vector<uint32_t> defs, dll_at;  // (the path strings' addresses, in listing order)
  std::vector<std::string> dlls;
  const uint32_t begin = L32(base, entry + kFilesBegin), end = L32(base, entry + kFilesEnd);
  for (uint32_t s = begin; s + kStringBytes <= end; s += kStringBytes) {
    std::string path = text(TextAt(base, s), L32(base, s + 20));
    if (path.find(dir) == std::string::npos) continue;
    if (path.find(def_ext) != std::string::npos) defs.push_back(s);
    if (path.find(dll_ext) != std::string::npos) {
      dll_at.push_back(s);
      dlls.push_back(std::move(path));
    }
  }
  const std::string who = "package " + std::to_string(number) + ": ";
  if (defs.size() < 2 && !pack::AnyLeftOut(number)) {
    if (!defs.empty() && !dlls.empty()) {
      const std::string def = text(TextAt(base, defs[0]), L32(base, defs[0] + 20));
      if (const uint32_t n = pack::DefCount(number, def); n > 1)
        pack::LogOnce(who + def + " holds " + std::to_string(n) +
                      " characters: one is used, the others are left out (each needs a .def file of its own)");
    }
    return false;
  }

  const uint32_t frame = ctx.r1.u32, loader = L32(base, frame + kFrameLoader);
  for (const uint32_t d : defs) {
    const std::string def = text(TextAt(base, d), L32(base, d + 20));
    // (the loader frees the def file before this one; a record keeps nothing of its file)
    ctx.r3.u64 = loader;
    ctx.r4.u64 = TextAt(base, d);
    ctx.lr = 0x8245C458;
    sub_8259C750(ctx, base);
    const uint32_t file = ctx.r3.u32;
    const uint32_t size = file ? L32(base, loader + 4) : 0;
    if (size < 4) {
      pack::LogOnce(who + def + " can't be read: its characters are left out");
      continue;
    }
    const uint32_t count = L32(base, file);
    uint32_t at = 4;
    for (uint32_t i = 0; i < count; ++i) {
      const uint32_t rec = file + at;
      const uint32_t bytes = size - at >= kEntryMin ? (L8(base, rec + kExtra) + 35u) * 4 : 0;
      if (!bytes || bytes > size - at) {
        pack::LogOnce(who + def + " ends inside entry " + std::to_string(i + 1) + ": the rest is left out");
        break;
      }
      at += bytes;
      const char* name = reinterpret_cast<const char*>(base + rec + kModule);
      const std::string module(name, strnlen(name, kModuleBytes));
      bool exact = false;
      const int k = pack::Pick(dlls, module, &exact);
      if (k < 0) {
        pack::LogOnce(who + def + ": no player module for \"" + module + "\": this character is left out");
        continue;
      }
      if (pack::LeftOut(number, dlls[k])) {
        pack::LogOnce(who + def + ": this build can't run " + dlls[k] + ": this character is left out");
        continue;
      }
      if (!exact) pack::LogOnce(who + def + ": no dll" + module + ".dll: it runs on " + dlls[k] + " (the game's rule)");
      ctx.r3.u64 = frame + kFrameRecord;
      ctx.r4.u64 = dll_at[k];
      ctx.r5.u64 = rec;
      ctx.r6.u64 = 1;
      ctx.r7.u64 = entry;
      ctx.lr = 0x8245C5D4;
      sub_8245D4A8(ctx, base);
      if ((ctx.r3.u32 & 0xFF) == 0) {
        pack::LogOnce(who + def + ": the game made no record for \"" + module + "\"");
        continue;
      }
      S32(base, frame + kFrameRecord + kRecPosition, position);
      S32(base, frame + kFrameRecord + kRecPackage, number);
      ctx.r3.u64 = frame + kFrameRecord;
      ctx.lr = 0x8245C620;
      sub_8245F988(ctx, base);
    }
  }
  return true;
}

}  // namespace

extern "C" REX_FUNC(openhod_charpack_sub_8245BFA8) {
#include "char_table.inc"
}
