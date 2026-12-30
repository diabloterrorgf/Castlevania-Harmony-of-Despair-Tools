// openhod: every offline reader of data from outside (mod packages, saves, replays, online messages, settings), fed with
// damaged input under libFuzzer, AddressSanitizer and UndefinedBehaviorSanitizer. Build and run: fuzz.py beside this file.
//
// One program holds all targets; the environment's HOD_FUZZ_TARGET names the one to run ("list" prints them). A reader
// with a writer is also asked for a round trip: what it accepts must be written and read again.
#include "fuzz_common.h"

#include <filesystem>
#include <fstream>
#include <map>
#include <optional>
#include <span>

#include "../../api/api_pipe.h"
#include "../../api/json.h"
#include "../../bestiary.h"
#include "../../bossroom/bossroom.h"
#include "../../chars/groups.h"
#include "../../chars/looks.h"
#include "../../chars/looks_net.h"
#include "../../chars/looks_picker.h"
#include "../../chars/palette.h"
#include "../../chars/palette_files.h"
#include "../../chars/rows.h"
#include "../../chars/select.h"
#include "../../chars/sets.h"
#include "../../clones.h"
#include "../../controls.h"
#include "../../dlcvar.h"
#include "../../enemyruns.h"
#include "../../files.h"
#include "../../grab/grab_switch.h"
#include "../../ids/json_min.h"
#include "../../ids/registry.h"
#include "../../ids/uuid.h"
#include "../../items/glyphw.h"
#include "../../items/icons.h"
#include "../../items/items_decl.h"
#include "../../items/items_save.h"
#include "../../items/itemtable.h"
#include "../../items/shotcopies.h"
#include "../../items/wcat.h"
#include "../../modules.h"
#include "../../musiczones.h"
#include "../../play/play.h"
#include "../../play/replay_ids.h"
#include "../../play/scratch.h"
#include "../../ports/chapter_unlocks.h"
#include "../../ports/chapters.h"
#include "../../ports/save_meta.h"
#include "../../ports/savefile.h"
#include "../../quitstage/quitstage.h"
#include "../../shader_arc.h"
#include "../../shader_list.h"
#include "../../spawn/spawn.h"
#include "../../stagetime.h"
#include "../../survivalarena.h"
#include "../../textkeys.h"
#include "../../tilemap.h"
#include "../../wallturn.h"
#include "../../../online/discord/discord_rpc.h"
#include "../../../online/game/chsync.h"
#include "../../../online/game/countsync.h"
#include "../../../online/game/ctl.h"
#include "../../../online/game/desync.h"
#include "../../../online/game/est.h"
#include "../../../online/game/faults.h"
#include "../../../online/game/grabsync.h"
#include "../../../online/game/guard.h"
#include "../../../online/game/idsync.h"
#include "../../../online/game/idsync_chars.h"
#include "../../../online/game/launch.h"
#include "../../../online/game/modsync.h"
#include "../../../online/game/owners.h"
#include "../../../online/game/palsync.h"
#include "../../../online/game/pipe.h"
#include "../../../online/game/reltypes.h"
#include "../../../online/mesh/mesh.h"

// The vendored menu_icons.txt / menu_labels.txt reader, with stand-ins for the hub it sits in (as test_cardicon.cpp)
#include <atomic>
#include <cmath>
#include <cstdarg>
#define HOD_FORK_HOST 1
#define HOD_CTX_F0 0x160
#include "../../behaviour/bh_charuuid.h"
static uint64_t& reg(void* ctx, int n) { return ((uint64_t*)ctx)[n]; }
static void logf(const char*, ...) {}
namespace hub {
using Fn = void (*)(void* ctx, uint8_t* base);
struct Next {
  Fn fn;
  void operator()(void* c, uint8_t* b) const { fn(c, b); }
};
static int kind_text(const char*, std::string&) { return 0; }
static bool named(const char*) { return true; }
static uint32_t block(const char*, uint32_t, void*, uint8_t*) { return 0; }
static bool call(void*, uint8_t*, uint32_t, const uint64_t*, int, uint64_t* = nullptr, const double* = nullptr,
                 double* = nullptr) {
  return false;
}
static std::wstring data_path(const char*) { return L""; }
}  // namespace hub
#include "../../behaviour/proxy/hodproxy/hubcore.h"
#include "../../behaviour/proxy/hodproxy/gamecore.h"
#include "../../behaviour/proxy/hodproxy/cardicon.h"

// The level rules' readers (levelrules.cpp has no header for them)
#include "../../launcher.h"
#include "../../levelrules/paths_core.h"
namespace hod::levelrules {
namespace mirrors {
bool Parse(const std::string& text, char* why, size_t whyn);
}
namespace boss {
bool Parse(const std::string& text, char* why, size_t whyn);
}
}  // namespace hod::levelrules

namespace {

// A guest address space: 4 GiB reserved, the pages asked for committed. An access outside them stops the run.
uint8_t* Guest() {
  static uint8_t* base = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x1'0000'0000ull, MEM_RESERVE, PAGE_READWRITE));
  return base;
}
void Page(uint32_t at, uint32_t size) { CHECK(VirtualAlloc(Guest() + at, size, MEM_COMMIT, PAGE_READWRITE)); }

// A file the reader opens itself, in a folder of this process.
std::filesystem::path File(const char* name, const In& in) {
  static const std::filesystem::path dir = [] {
    const auto d = std::filesystem::path(std::getenv("HOD_FUZZ_TMP")) / ("hod_fuzz_" + std::to_string(GetCurrentProcessId()));
    std::filesystem::create_directories(d / "hodmods");
    return d;
  }();
  std::ofstream(dir / name, std::ios::binary).write(reinterpret_cast<const char*>(in.p), std::streamsize(in.n));
  return dir;
}

const Target kTargets[] = {
    // ---- text files of mod packages and hodmods
    {"api_json", [](In in) {
       hod::api::json::Value v;
       std::string e;
       hod::api::json::Parse(in.View(), &v, &e);
     }},
    {"json_min", [](In in) {
       hod::json::Value v;
       std::string e;
       hod::json::Parse(in.View(), &v, &e);
     }},
    {"api_tokens", [](In in) {
       hod::api::pipe::Tokens t;
       std::string e;
       hod::api::pipe::ParseTokens(in.View(), &t, &e);
     }},
    {"api_hello", [](In in) {
       hod::api::pipe::Hello h;
       hod::api::pipe::ParseHello(in.View(), &h);
     }},
    {"looks", [](In in) {
       std::vector<std::string> log;
       const std::string t = in.Text();
       hod::chars::looks::Read(t, 40, "HoDMod_40", [](const std::string& p) { return p.size() % 7 != 0; }, &log);
     }},
    {"utf8", [](In in) { hod::chars::looks::picker::Decode(in.Text()); }},
    {"layouts_groups", [](In in) {
       std::vector<std::string> log;
       hod::chars::groups::ParseLayouts(in.View(), &log);
     }},
    {"layouts_sets", [](In in) {
       std::vector<std::string> log;
       hod::chars::sets::ParseLayouts(in.View(), &log);
     }},
    {"select_order", [](In in) {
       std::vector<hod::ids::Uuid> o;
       std::string why;
       hod::chars::select::ParseOrder(in.View(), &o, &why);
     }},
    {"clones", [](In in) { hod::clones::ParseSettings(in.Text()); }},
    {"dlcvar", [](In in) { hod::dlcvar::SetText(in.Text()); }},
    {"enemyruns", [](In in) { hod::enemyruns::SetText(in.Text()); }},
    {"wallturn", [](In in) { hod::wallturn::SetText(in.Text()); }},
    {"bossroom", [](In in) {
       char why[64];
       hod::bossroom::ParseForTest(in.Text(), why, sizeof why);
     }},
    {"package", [](In in) {
       const bool ids = in.U8() & 1;
       const std::string a = in.Text(), b = "{}";
       hod::ids::ReadPackage(40, "HoDMod_40", ids ? &b : &a, ids ? &a : &b);
     }},
    {"identity", [](In in) {
       std::vector<std::string> log;
       hod::ids::ParseIdentity(in.Text(), &log);
     }},
    {"uuid", [](In in) {
       hod::ids::Uuid u;
       hod::ids::Parse(in.View(), &u);
     }},
    {"items", [](In in) {
       const std::string t = in.Text();
       hod::items::ReadItems(40, "HoDMod_40", &t);
     }},
    {"items_decl", [](In in) {
       std::vector<hod::items::decl::Decl> d;
       std::vector<std::string> log;
       hod::items::decl::Parse(in.View(), &d, &log);
     }},
    {"glyphw", [](In in) {
       hod::items::glyphw::Data d;
       std::vector<std::string> log;
       hod::items::glyphw::Parse(in.View(), &d, &log);
     }},
    {"wcat", [](In in) {
       hod::items::wcat::Data d;
       std::vector<std::string> log;
       hod::items::wcat::Parse(in.View(), &d, &log);
     }},
    {"shotcopies", [](In in) {
       std::vector<hod::items::shots::Copy> d;
       std::vector<std::string> log;
       hod::items::shots::ParseCopies(in.View(), &d, &log);
     }},
    {"musiczones", [](In in) {
       hod::musiczones::Table t;
       char why[64];
       if (!hod::musiczones::Parse(in.Text(), t, why, sizeof why, [](const char*) {})) return;
       for (const auto& [stage, zones] : t.stages) hod::musiczones::ZoneAt(zones, 1, 1, 20, 20);
     }},
    {"stagetime", [](In in) {
       hod::stagetime::Table t;
       char why[64];
       hod::stagetime::Parse(reinterpret_cast<const char*>(in.p), in.n, t, why, sizeof why);
     }},
    {"survivalarena", [](In in) {
       std::string s;
       char why[64];
       hod::survivalarena::Parse(reinterpret_cast<const char*>(in.p), in.n, &s, why, sizeof why);
     }},
    {"textkeys", [](In in) {
       hod::textkeys::Table t;
       char why[64];
       if (!hod::textkeys::Parse(reinterpret_cast<const char*>(in.p), in.n, t, why, sizeof why)) return;
       for (uint32_t i = 0; i < t.rows.size() && i < 64; ++i)
         for (int l = -1; l <= hod::textkeys::kLangs; ++l) t.text(i, l < 0 ? 0 : l % hod::textkeys::kLangs);
     }},
    {"shader_list", [](In in) {
       std::string e;
       auto l = hod::shader_arc::ReadList(in.View(), &e);
       if (!l) return;
       for (const auto& s : *l) {
         std::vector<uint32_t> code(12);
         hod::shader_arc::FillLayouts(s.layouts, code);
       }
     }},
    {"gimmick_tags", [](In in) {
       char why[64];
       hod::levelrules::mirrors::Parse(in.Text(), why, sizeof why);
     }},
    {"boss_rules", [](In in) {
       char why[64];
       hod::levelrules::boss::Parse(in.Text(), why, sizeof why);
     }},
    {"enemy_grab", [](In in) {
       std::string why;
       hod::grab::sw::Parse(in.Text(), &why, [](const char*) {});
       hod::grab::sw::PlaceOf("stage00_00", 0, "zombi", 100, 100);
     }},
    {"enemy_paths", [](In in) {
       hod::levelrules::paths::Tables t;
       char why[64];
       hod::levelrules::paths::parse(in.Text(), t, why, sizeof why);
     }},
    {"menu_icons", [](In in) {
       std::vector<cardicon::Icon> rows;
       std::string mods;
       char why[64];
       cardicon::parse_icons(in.Text(), rows, mods, why, sizeof why);
     }},
    {"menu_labels", [](In in) {
       std::vector<cardicon::Label> rows;
       std::string mods;
       char why[64];
       cardicon::parse_labels(in.Text(), rows, mods, why, sizeof why);
     }},
    {"tools_stamp", [](In in) { hod::launcher::ToolsDirFromStamp(in.View()); }},
    {"redirects", [](In in) {
       const auto dir = File("redirects.txt", in);
       const hod::files::Table t = hod::files::ReadTable(dir / "redirects.txt", dir / "hodmods");
       if (t.on) hod::files::BuildTree(t, dir / "hodmods");
     }},
    {"modules", [](In in) {
       const auto dir = File("hodmods/modules.txt", in);
       hod::modules::Runtime r;
       r.name = "rexruntime.dll", r.time_stamp = 1, r.image_size = 2;
       hod::modules::Read(dir, r, [](const std::string& g) { return g.size() % 5 == 0; }, [](const auto&) { return true; });
     }},
    // ---- binary files of mod packages
    {"shader_arc", [](In in) {
       std::vector<std::string> log;
       hod::shader_arc::ReadShaders({in.p, in.n}, &log);
     }},
    {"shader_gsp", [](In in) { hod::shader_arc::ReadGsp({in.p, in.n}); }},
    {"inflate", [](In in) {
       const size_t want = in.U16();
       hod::shader_arc::Inflate({in.p, in.n}, want);
     }},
    {"tilemap", [](In in) {  // (the file's length must fit its sizes: the rest is filled here)
       const uint32_t w = in.U8() % 80 + (in.U8() & 1 ? 4000 : 0), h = in.U8() % 80, t = in.U8() % 6;
       Bytes b(24 + size_t(t) * 1024 + size_t(w) * h * 4);
       std::memcpy(b.data(), "OHTM\1\0\0\0", 8);
       for (int i = 0; i < 4; ++i) b[8 + i] = uint8_t(w >> 8 * i), b[12 + i] = uint8_t(h >> 8 * i), b[16 + i] = uint8_t(t >> 8 * i);
       for (size_t i = 0, c = 24 + size_t(t) * 1024; in.n && c + 4 * i < b.size(); ++i) b[c + 4 * i] = in.p[i % in.n] % 7;
       in = {b.data(), b.size()};
       hod::tilemap::Map m;
       std::string why;
       if (!hod::tilemap::Parse(in.p, in.n, m, &why)) return;
       uint8_t px[4];
       for (int64_t v : {int64_t(-1), int64_t(0), int64_t(m.WidthPx()), int64_t(1) << 40}) hod::tilemap::Pixel(m, v, v, px);
       const uint32_t top = m.MaxLod();
       Bytes page;
       hod::tilemap::ComposePage(m, {top, 0, 0}, page);
       hod::tilemap::ComposePage(m, {0, m.PagesX() - 1, m.PagesY() - 1}, page);
     }},
    {"icon_page", [](In in) {
       const uint64_t size = in.U32();
       uint8_t head[128] = {};
       std::memcpy(head, in.p, in.n < sizeof head ? in.n : sizeof head);
       uint32_t cells = 0;
       std::string why;
       hod::items::icons::ReadHeader(head, size, &cells, &why);
     }},
    {"palette_body", [](In in) {
       hod::chars::palette::BodyInfo b;
       hod::chars::palette::ReadBody(in.Vec(), &b);
     }},
    {"palette_row", [](In in) {
       const uint32_t row = in.U32();
       hod::chars::palette::Row r;
       hod::chars::palette::ReadRow(in.Vec(), row, &r);
     }},
    // ---- the save's extension area and its chunks
    {"savefile", [](In in) {
       hod::savefile::Area a, b;
       std::string why;
       if (!hod::savefile::Parse(in.p, in.n, &a, &why)) return;
       const Bytes w = hod::savefile::Serialize(a);
       CHECK(hod::savefile::Parse(w.data(), w.size(), &b, &why));
       CHECK(a.chunks.size() == b.chunks.size());
     }},
    {"save_meta", [](In in) {
       hod::savemeta::Meta m, k;
       std::string why;
       if (!hod::savemeta::Decode(in.p, in.n, &m, &why)) return;
       const Bytes w = hod::savemeta::Encode(m);
       CHECK(hod::savemeta::Decode(w.data(), w.size(), &k, &why));
       CHECK(k.numbers.size() == m.numbers.size() && k.stamp == m.stamp);
     }},
    {"save_looks", [](In in) {
       if (!hod::chars::looks::Decode(in.p, in.n)) return;
       const Bytes w = hod::chars::looks::Encode();
       CHECK(hod::chars::looks::Decode(w.data(), w.size()));
       CHECK(hod::chars::looks::Encode() == w);
     }},
    {"save_groups", [](In in) {
       const uint16_t v = in.U8() % 5;
       if (!hod::chars::groups::Decode(in.p, in.n, v)) return;
       uint16_t nv = 0;
       const Bytes w = hod::chars::groups::Encode(&nv);
       CHECK(hod::chars::groups::Decode(w.data(), w.size(), nv));
     }},
    {"save_sets", [](In in) {
       const uint16_t v = in.U8() % 5;
       if (!hod::chars::sets::Decode(in.p, in.n, v)) return;
       uint16_t nv = 0;
       const Bytes w = hod::chars::sets::Encode(&nv);
       CHECK(hod::chars::sets::Decode(w.data(), w.size(), nv));
     }},
    {"save_rows", [](In in) {
       std::map<hod::ids::Uuid, hod::chars::rows::Entry> m, k;
       std::string why;
       if (!hod::chars::rows::Decode(in.p, in.n, &m, &why)) return;
       const Bytes w = hod::chars::rows::Encode(m);
       CHECK(hod::chars::rows::Decode(w.data(), w.size(), &k, &why));
       CHECK(k.size() == m.size());
     }},
    {"save_palettes", [](In in) {
       hod::chars::palette::Store s, k;
       s.Decode(in.p, in.n);
       const Bytes w = s.Encode();
       k.Decode(w.data(), w.size());
       CHECK(k.Encode() == w);
       CHECK(k.All().size() == s.All().size());
     }},
    {"save_controls", [](In in) {
       if (!hod::controls::Decode(in.p, in.n)) return;
       const Bytes w = hod::controls::Encode();
       CHECK(hod::controls::Decode(w.data(), w.size()));
     }},
    {"save_chapters", [](In in) {
       std::vector<hod::chapters::Entry> e, k;
       if (!hod::chapters::DecodeEntries(in.Vec(), &e)) return;
       CHECK(hod::chapters::DecodeEntries(hod::chapters::EncodeEntries(e), &k));
       CHECK(k.size() == e.size());
     }},
    {"save_bestiary", [](In in) {
       static const bool ready = (Page(0x10000, 0x10000), true);
       (void)ready;
       std::memset(Guest() + 0x10000, 0, 0x1000);
       hod::bestiary::LoadBegin(Guest(), 0x10000);
       if (!hod::bestiary::LoadChunk(in.p, in.n)) return;
       hod::bestiary::LoadEnd(Guest(), 0x10000, true);
       const Bytes w = hod::bestiary::EncodeChunk();
       hod::bestiary::LoadBegin(Guest(), 0x10000);
       CHECK(hod::bestiary::LoadChunk(w.data(), w.size()));
     }},
    {"save_items", [](In in) {
       static const bool ready = (Page(0x82930000, 0x10000), true);
       (void)ready;
       constexpr uint32_t kModel = 0x829345A0;
       const uint8_t how = in.U8();
       std::memset(Guest() + 0x82930000, 0, 0x10000);
       hod::items::save::OnLoaded(true, true, Guest(), kModel);
       if (how & 1 ? !hod::items::save::ReadOheq(in.Vec(), how >> 1 & 3, Guest(), kModel)
                   : !hod::items::save::ReadOhit(in.Vec(), Guest(), kModel)) return;
       hod::items::save::OnFinished(Guest(), kModel);
       const Bytes a = hod::items::save::WriteOhit(Guest(), kModel), b = hod::items::save::WriteOheq(Guest(), kModel);
       hod::items::save::OnLoaded(true, true, Guest(), kModel);
       CHECK(hod::items::save::ReadOhit(a, Guest(), kModel));
       CHECK(hod::items::save::ReadOheq(b, hod::items::save::kOheqVersion, Guest(), kModel));
     }},
    // ---- replays
    {"replay", [](In in) {  // (the head is made here: a random sum is never right)
       Bytes b(16 + in.n);
       std::memcpy(b.data(), "OHRP\0\1", 6);
       Put32(&b[8], uint32_t(in.n));
       Put32(&b[12], Fnv32(in.p, in.n));
       if (in.n) std::memcpy(&b[16], in.p, in.n);
       in = {b.data(), b.size()};
       hod::replayids::Chunk c, k;
       std::string why;
       if (hod::replayids::Decode(in.p, in.n, &c, &why) != hod::replayids::Read::kOk) return;
       const Bytes w = hod::replayids::Encode(c, 1 << 20);
       CHECK(hod::replayids::Decode(w.data(), w.size(), &k, &why) == hod::replayids::Read::kOk);
     }},
    {"replay_header", [](In in) {
       // The header's page, with nothing readable after its room.
       static const bool ready = (Page(0x20000, 0x10000), true);
       (void)ready;
       const uint32_t at = 0x30000 - hod::replayids::kHeaderArea;
       std::memset(Guest() + 0x20000, 0, 0x10000);
       const size_t n = in.n < hod::replayids::kHeaderArea ? in.n : hod::replayids::kHeaderArea;
       // (the blocks stand at the room's end: the input fills it from there)
       std::memcpy(Guest() + 0x30000 - n, in.p, n);
       // A colors block of a length from the input, with its right sum, in front of the look's trailer
       if (in.n > 8 && in.p[0] & 1) {
         uint8_t* end = Guest() + at + hod::replayids::kLookTrailerAt;
         const uint32_t len = (uint32_t(in.p[1]) << 16 | uint32_t(in.p[2]) << 8 | in.p[3]) % 0x6000;
         std::memcpy(end - 4, "OHRC", 4);
         Put32(end - 8, len);
         if (len + 12 <= hod::replayids::kLookTrailerAt) Put32(end - 12, Fnv32(end - 12 - len, len));
       }
       hod::replayids::Chunk c;
       std::string why;
       Bytes colors;
       hod::ids::Uuid look;
       hod::replayids::ReadAt(Guest(), at, &c, &why);
       hod::replayids::ReadLook(Guest(), at, &look);
       hod::replayids::ReadColors(Guest(), at, &colors);
       hod::replayids::ChunkRoom(Guest(), at);
     }},
    {"replay_frames", [](In in) {
       static const bool ready = (Page(0x40000, 0x10000), true);
       (void)ready;
       const uint32_t n = uint32_t(in.n < 0x10000 ? in.n : 0x10000);
       std::memcpy(Guest() + 0x50000 - n, in.p, n);
       hod::replayids::WalkFrames(Guest(), 0x50000 - n, n, [](uint32_t at) { CHECK(at + 4 <= 0x50000); });
     }},
    // ---- settings and the command line
    {"play_args", [](In in) {
       uint32_t n = 0;
       hod::play::ParseCount(in.Text(), &n);
       hod::play::scratch::Mode m{};
       std::string why;
       hod::play::scratch::ParseMode(in.Text(), &m, &why);
     }},
    {"faults", [](In in) {
       online::faults::Config c;
       std::string e;
       online::faults::Parse(in.Text(), &c, &e);
     }},
    {"launch", [](In in) {
       const std::string t = in.Text();
       online::game::LaunchOptions o;
       std::string e;
       int at = 0;
       online::game::ParseLaunch({}, [&](const char*) {
         size_t a = 0;
         for (int i = 0; i < at && a != std::string::npos; ++i) a = t.find('\n', a + (i ? 1 : 0));
         ++at;
         return a == std::string::npos ? std::string() : t.substr(a, t.find('\n', a + 1) - a);
       }, &o, &e);
     }},
    {"join_string", [](In in) {
       std::string a, k;
       online::mesh::ParseJoinString(in.Text(), &a, &k);
       online::mesh::ReadRefusal(in.Text());
     }},
    {"pipe_lines", [](In in) {
       std::string s;
       online::game::pipe::ParseHello(in.Text(), &s);
       online::game::pipe::ParseLeave(in.Text());
       online::game::pipe::ParseStringMember(in.Text(), "key", &s);
       Bytes d;
       online::game::ctl::ParseAddressed(in.Text(), &s, &d);
     }},
    {"discord", [](In in) {
       online::discord::Incoming i;
       online::discord::ParseIncoming(in.Text(), &i);
       uint64_t l = 0;
       online::discord::ParseJoinSecret(in.Text(), &l);
       uint32_t op = 0, len = 0;
       online::discord::DecodeHeader(in.p, in.n, &op, &len);
     }},
    {"fingerprints", [](In in) {
       std::map<online::game::chsync::Uuid, uint64_t> m;
       std::string why;
       online::game::chsync::ParseFingerprints(in.Text(), &m, &why);
     }},
    // ---- online messages
    {"net_chapters", [](In in) {
       namespace c = online::game::chsync;
       std::vector<c::Entry> e, k;
       uint64_t v = 0, v2 = 0;
       if (!c::DecodeTable(in.p, in.n, &e, &v)) return;
       CHECK(c::InOrder(e) == e);
       const Bytes w = c::EncodeTable(e, v);
       CHECK(c::DecodeTable(w.data(), w.size(), &k, &v2) && k == e && v2 == v);
     }},
    {"net_chapter_byte", [](In in) {
       const uint32_t t = in.U8() % 40;
       namespace c = online::game::chsync;
       Bytes b = in.Vec();
       uint32_t n = 0, back = 0;
       if (!c::ReadChapter(t, b.data(), uint32_t(b.size()), &n)) return;
       c::PutChapter(t, b.data(), uint32_t(b.size()), n);
       CHECK(c::ReadChapter(t, b.data(), uint32_t(b.size()), &back) && back == n);
     }},
    {"net_ids", [](In in) {
       namespace s = online::game::idsync;
       s::Part p, k;
       if (!s::DecodePart(in.p, in.n, &p)) return;
       s::Tables t;
       t.Apply(1, p);
       t.Apply(1, p);
       for (const Bytes& w : s::EncodeTable(p.content, p.entries)) CHECK(s::DecodePart(w.data(), w.size(), &k));
     }},
    {"net_mods", [](In in) {
       namespace s = online::game::modsync;
       s::Part p, k;
       if (!s::DecodePart(in.p, in.n, &p)) return;
       s::Tables t;
       t.SetOurs(p.mods);
       t.Apply(1, p);
       t.Apply(1, p);
       for (const Bytes& w : s::EncodeTable(p.mods)) CHECK(s::DecodePart(w.data(), w.size(), &k));
     }},
    // The number fields of a game message, read, mapped and written as idsync_game.cpp does
    {"net_fields", [](In in) {
       namespace s = online::game::idsync;
       static const uint32_t kTypes[] = {2, 5, 14, 0, 4};
       const uint32_t type = kTypes[in.U8() % 5];
       Bytes b = in.Vec();
       const uint32_t n = uint32_t(b.size());
       s::Local l;
       l.number_of = [](const s::Uuid&, uint32_t* o) { return *o = 9000, true; };
       l.uuid_of = [](uint32_t v, s::Uuid* u) { return (*u)[0] = uint8_t(v), v % 3 == 0; };
       l.official_uuid_of = [](uint32_t v, s::Uuid* u) { return (*u)[1] = uint8_t(v), v < 40; };
       l.holds = [](uint32_t v) { return v % 2 == 0; };
       s::Unmappable(type, b.data(), n, l);
       s::Tables t;
       for (const s::Field& f : s::Fields(type, b.data(), n)) {
         CHECK(f.offset >= 0 && uint32_t(f.offset) + f.width <= n);
         s::ReadField(b.data(), f);
         t.MapField(1, f, b.data(), l);
         s::WriteField(b.data(), f, 7);
       }
       s::KeepReceived(nullptr, type, b.data(), n, 0);
     }},
    {"net_guard", [](In in) {
       namespace g = online::game::guard;
       const uint8_t type = in.U8() & 1 ? 3 : 9;
       const size_t cut = in.U8();
       const auto lookup = [](uint16_t id) { return g::Local{id % 3 != 0, id, uint8_t(id)}; };
       Bytes payload(in.p, in.p + std::min(cut, in.n));
       const Bytes sent(in.p + payload.size(), in.p + in.n);
       const Bytes own = g::Trailer(type, payload.data(), payload.size(), lookup);
       if (!own.empty()) CHECK(g::Filter(type, &payload, own, lookup).empty());
       g::Filter(type, &payload, sent, lookup);
     }},
    {"net_counts", [](In in) {
       namespace s = online::game::countsync;
       s::Msg m, k;
       if (!s::Decode(in.p, in.n, &m)) return;
       const Bytes w = s::Encode(m);
       CHECK(s::Decode(w.data(), w.size(), &k));
     }},
    {"net_fingerprint", [](In in) {
       online::game::desync::Fingerprint f, k;
       uint16_t q = 0;
       if (!online::game::desync::Decode(in.p, in.n, &f, &q)) return;
       const Bytes w = online::game::desync::Encode(f, q);
       CHECK(online::game::desync::Decode(w.data(), w.size(), &k, &q));
     }},
    {"net_est", [](In in) {
       namespace s = online::game::est;
       std::vector<s::Est> e, k;
       uint32_t frame = 0;
       if (!s::Decode(in.p, in.n, &e, &frame)) return;
       uint16_t q = 0;
       for (const Bytes& w : s::Encode(e, &q, frame)) CHECK(s::Decode(w.data(), w.size(), &k, &frame));
     }},
    {"net_grab", [](In in) {
       namespace s = online::game::grabsync;
       s::Msg m, k;
       if (!s::Decode(in.p, in.n, &m)) return;
       const Bytes w = s::Encode(m);
       CHECK(s::Decode(w.data(), w.size(), &k));
     }},
    {"net_owner", [](In in) {
       namespace s = online::game::owners;
       s::Own o, k;
       uint32_t f = 0;
       if (!s::Decode(in.p, in.n, &o, &f)) return;
       const Bytes w = s::Encode(o, 1, f);
       CHECK(s::Decode(w.data(), w.size(), &k, &f));
     }},
    {"net_palette", [](In in) {
       hod::chars::palette::Shared s, k;
       if (hod::chars::palette::ReadWire(in.p, in.n, &s)) {
         const Bytes w = hod::chars::palette::WriteWire(s);
         CHECK(hod::chars::palette::ReadWire(w.data(), w.size(), &k));
       }
       hod::chars::palette::Received r;
       r.Put(1, in.p, in.n, 1000);
       r.Tick(5000);
       online::game::palsync::Sync y([](uint32_t, const Bytes&) { return true; });
       std::pair<const uint8_t*, size_t> pal{};
       y.Receive(2, in.p, in.n, 1000, &pal);
     }},
    {"net_reltypes", [](In in) {
       uint8_t t = 0;
       Bytes a, b;
       online::game::reltypes::Decode(in.p, in.n, &t, &a);
       online::game::reltypes::DecodeAnnotated(in.p, in.n, &t, &a, &b);
     }},
    {"net_look", [](In in) {
       const uint32_t member = in.U8(), type = in.U8() % 32;
       const int host = in.U8() % 8 - 1;
       hod::ids::Uuid u;
       hod::chars::looks::Receive(member, type, in.p, uint32_t(in.n), host, &u);
     }},
    {"net_unlocks", [](In in) {
       const uint32_t type = in.U8() % 32;
       Bytes b = in.Vec();
       hod::net::chartail::TableVersion(type, b.data(), uint32_t(b.size()));
       hod::chapters::online::Unlock u;
       u.of[3] = {true, true};
       u.of[300] = {true, false};
       hod::chapters::online::PutStockMask(type, b.data(), uint32_t(b.size()), u);
     }},
    {"net_spawn", [](In in) {
       hod::spawn::Spn s;
       if (!hod::spawn::Decode(in.p, in.n, &s)) return;
       Bytes sent = in.Vec();
       sent[1 + 4 + 4 + 2 + 15] = 0;  // (a name is at most 15 letters)
       CHECK(hod::spawn::Encode(s) == sent);
     }},
    {"net_quit", [](In in) {
       uint32_t r = 0;
       hod::quitstage::PointList points;
       if (hod::quitstage::DecodeEnd(in.p, in.n, &r, &points)) CHECK(hod::quitstage::EncodeEnd(r, points) == in.Vec());
     }},
};

}  // namespace

FUZZ_MAIN
