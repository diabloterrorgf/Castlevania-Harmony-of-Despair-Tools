// openhod: the tile map's guest side (tilemap_game.h).
//
// Everything here runs on the game's main thread (the stage manager's state machine, its layer draw and the size
// getters' callers); the lock only keeps a getter called from another thread safe. The page provider's reads come
// from the file system's threads and touch only the maps: of these, only the cells change while it is laid (atomic words,
// Map::Show; a page composed in the middle of a change is asked for again after it).
#include "tilemap_game.h"
#include "guestaddr.h"

#include <algorithm>
#include <cctype>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <span>
#include <string>
#include <string_view>
#include <vector>

#include <rex/filesystem/file.h>
#include <rex/filesystem/file_open.h>
#include <rex/filesystem/file_stat.h>
#include <rex/filesystem/file_system.h>
#include <rex/filesystem/file_system_error.h>
#include <rex/filesystem/file_system_provider.h>
#include <rex/filesystem/mount.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/recompiled_code.h>
#include <rex/result.h>

#ifdef HOD_PORT_TEST  // (tests/test_tilemap_draw.cpp includes this file and defines the game's functions)
REX_EXTERN(sub_825FC4B0);
REX_EXTERN(sub_82249098);
REX_EXTERN(sub_82595B40);
REX_EXTERN(sub_82594C30);
REX_EXTERN(sub_825B7BF8);
REX_EXTERN(sub_826166D8);
REX_EXTERN(sub_82616180);
REX_EXTERN(sub_82473390);
REX_EXTERN(sub_82472DC8);
REX_EXTERN(sub_8222BCC8);
#else
#include "harmonyrecomp_funcs.h"
#endif
#include "tilemap.h"

namespace hod::tilemap {

namespace rfs = rex::filesystem;

namespace {

// ---- guest memory and calls ----

uint32_t L32(uint8_t* b, uint32_t a) { return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a))); }
void S32(uint8_t* b, uint32_t a, uint32_t v) { *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a)) = __builtin_bswap32(v); }
float F32(uint8_t* b, uint32_t a) {
  const uint32_t v = L32(b, a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
void SF32(uint8_t* b, uint32_t a, float f) {
  uint32_t v;
  std::memcpy(&v, &f, 4);
  S32(b, a, v);
}
// (from 16 MiB: a mod chapter's objects also live below 0x40000000, guestroom.h)
bool Plausible(uint32_t a) { return a >= 0x01000000u && a < 0xFFFF0000u; }

using GuestFn = void (*)(PPCContext&, uint8_t*);

// A frame of our own below the caller's r1 (nothing below r1 is in use where these run: a function's entry, or a
// copy-port's body between calls). [sp + 0x100, sp + kFrame) is scratch for the call's data (Scratch).
constexpr uint32_t kFrame = 0x400, kScratch = 0x200;

struct Frame {
  PPCContext& ctx;
  uint8_t* base;
  uint32_t sp;
  Frame(PPCContext& c, uint8_t* b) : ctx(c), base(b), sp((c.r1.u32 - kFrame) & ~15u) {}
  uint32_t Scratch(uint32_t off) const { return sp + kScratch + off; }
  // Calls fn with r3.. = args (f1 when given); the caller's registers are all put back (as rex::ppc::Call), but the FP
  // status. Returns r3.
  uint64_t Call(GuestFn fn, std::initializer_list<uint64_t> args, const double* f1 = nullptr) {
    const PPCContext saved = ctx;
    S32(base, sp, ctx.r1.u32);  // (back chain)
    std::memset(base + sp + 4, 0, 0xFC);
    ctx.r1.u64 = sp;
    ctx.lr = rex::ppc::kHostReturnAddress;
    PPCRegister* const regs[8] = {&ctx.r3, &ctx.r4, &ctx.r5, &ctx.r6, &ctx.r7, &ctx.r8, &ctx.r9, &ctx.r10};
    int i = 0;
    for (uint64_t a : args) regs[i++]->u64 = a;
    if (f1) ctx.f1.f64 = *f1;
    fn(ctx, base);
    const uint64_t r3 = ctx.r3.u64;
    const PPCFPSCRRegister fpscr = ctx.fpscr;
    ctx = saved;
    ctx.fpscr = fpscr;
    return r3;
  }
};

// The game's calls (LEVEL_EDITOR_FORK_SOURCE.md §2c)
void Alloc(PPCContext& c, uint8_t* b) { sub_825FC4B0(c, b); }        // (heap, bytes, 0) -> block
void StrInit(PPCContext& c, uint8_t* b) { sub_82249098(c, b); }      // (std::string*, const char*)
void LoadStart(PPCContext& c, uint8_t* b) { sub_82595B40(c, b); }    // (request entry): async load, +8 / +0xC
void LoadFree(PPCContext& c, uint8_t* b) { sub_82594C30(c, b); }     // (request entry): resource, string, entry
void TexFind(PPCContext& c, uint8_t* b) { sub_825B7BF8(c, b); }      // (resource id) -> texture object
void Fetch(PPCContext& c, uint8_t* b) { sub_826166D8(c, b); }        // (GPU handle) -> fetch-constant object
void FetchCommit(PPCContext& c, uint8_t* b) { sub_82616180(c, b); }  // (fetch object +0)
void NodeBuild(PPCContext& c, uint8_t* b) { sub_82473390(c, b); }    // (tex, &tl, &br, list, gx, gy, -, arg, f1 depth)
void NodeSubmit(PPCContext& c, uint8_t* b) { sub_82472DC8(c, b); }   // (node, list, 0)
void NodeFree(PPCContext& c, uint8_t* b) { sub_8222BCC8(c, b); }     // (node)

// The request entry's path (std::string at +0x10: text inline at +0x14 under 16 bytes of capacity, else a pointer there)
std::string EntryPath(uint8_t* base, uint32_t e) {
  const uint32_t cap = L32(base, e + 40);
  const uint32_t at = cap >= 16 ? L32(base, e + 20) : e + 20;
  if (!Plausible(at)) return {};
  std::string s;
  for (uint32_t i = 0; i < 260; ++i) {
    const char ch = char(*::hod::GuestAt(base, at + i));
    if (!ch) return s;
    s.push_back(ch);
  }
  return {};
}

// ---- the stage ----

struct Page {
  uint32_t entry = 0;   // the request entry (0: none)
  uint32_t tex = 0;     // the texture object once loaded
  uint32_t node = 0;    // the mesh node once built
  bool failed = false;
  int tries = 0;        // loads asked for
  int64_t retry_at = 0; // a failed page asks again from this frame (at most kTries loads)
  int64_t wanted = 0;   // the last frame the ring held it or it was drawn
  bool stale = false;   // a cell it shows has changed since it was asked for
  uint32_t next = 0;    // the request entry of the page as it is now (0: none): takes this one's place when it is there
  std::string name, next_name;   // the files the two were asked for by (PageName)
};

// A part of a coarser page, drawn in the place of a page that isn't loaded
struct Patch {
  uint32_t node = 0;
  PageKey from;         // the page whose texture it shows
  int64_t drawn = 0;    // the last frame it was drawn
};

struct Layer {
  std::shared_ptr<Map> map;
  std::string stem;                                  // <stage>_bg / _fg
  std::map<PageKey, Page> pages;
  std::map<PageKey, Patch> patches;                  // by the page they stand for
};

struct Doomed {
  uint32_t node, entry;
  int64_t at;    // the frame from which it may be freed
  bool loading;  // its load hasn't finished: the IO may still write the record, entry and texture (held, and still
                 // counted in in_flight, until LoadDone)
  std::string name = {};  // the entry's file: not asked for again before it is freed (Busy)
};

struct Stage {
  uint32_t key = 0;     // slot 5's request entry when checked (0: not yet)
  uint32_t key_id = 0;  // and its resource id
  bool on = false;
  Layer layers[2];      // bg, fg
  std::vector<Doomed> doomed;
  int64_t frame = 0;
  int in_flight = 0;
  std::string drive = "game:";  // slot 5's drive, as the host's file system names it: the pages are laid over it
  rfs::MountSource overlay;
};

std::mutex g_lock;
Stage g_stage;
// Entries whose load was still running at a stage's end: freed once it finishes (next stage's pump or end)
std::vector<std::pair<uint32_t, std::string>> g_orphans;
// Files whose entry is freed but which the game still has: sub_82594C30 only puts the resource's record on a list, and the game lets
// go of it later in the frame (sub_825B4FC0). Until then the same name gives what was loaded by it (sub_825B53A0)
struct Leaving {
  uint32_t record, hash;  // the record's number and its name's hash (+0), as it was
  std::string name;
};
std::vector<Leaving> g_leaving;
rfs::IFileSystem* g_fs = nullptr;
uint32_t g_overlays = 0;

constexpr char kPageFolder[] = "openhod_tilemap";

// A page's file. The game keeps what it has loaded by name, so a page whose blocks have changed is asked for by its other name
// (side 1), then by the first again, once that one is freed. The file system reads the provider's list once, as it is
// laid: both names stand there from the start.
std::string PageName(const std::string& stem, const PageKey& k, int side = 0) {
  return stem + (k.lod ? "_l" + std::to_string(k.lod) : "") + "_p" + std::to_string(k.c) + "_" + std::to_string(k.r) +
         (side ? "_b" : "") + ".dds";
}

// ---- the pages' provider: data\openhod_tilemap\<stem>[_l<lod>]_p<c>_<r>.dds, composed on open ----

class MemReader final : public rfs::IFileReader {
 public:
  explicit MemReader(std::vector<uint8_t> d) : d_(std::move(d)) {}
  uint64_t GetSize() const override { return d_.size(); }
  rex::Result<size_t> Read(std::span<uint8_t> buf, uint64_t off) override {
    if (off >= d_.size()) return size_t(0);
    const size_t n = std::min<size_t>(buf.size(), d_.size() - size_t(off));
    std::memcpy(buf.data(), d_.data() + off, n);
    return n;
  }

 private:
  std::vector<uint8_t> d_;
};

struct PageRef {
  std::shared_ptr<const Map> map;
  PageKey page;
};

bool SameText(std::string_view a, std::string_view b) {
  if (a.size() != b.size()) return false;
  for (size_t i = 0; i < a.size(); ++i)
    if (std::tolower(uint8_t(a[i])) != std::tolower(uint8_t(b[i]))) return false;
  return true;
}

class PageProvider final : public rfs::IFileSystemProvider {
 public:
  explicit PageProvider(const Layer (&layers)[2]) {
    for (const auto& l : layers) {
      for (PageKey k; k.lod <= l.map->MaxLod(); ++k.lod)
        for (k.r = 0; k.r < l.map->PagesY(k.lod); ++k.r)
          for (k.c = 0; k.c < l.map->PagesX(k.lod); ++k.c)
            for (int side = 0; side < 2; ++side) files_.emplace_back(PageName(l.stem, k, side), PageRef{l.map, k});
    }
  }

  rex::Result<rfs::FileStat> Stat(std::string_view path) override {
    const int k = Kind(path);
    if (k < 0) return rex::Err<rfs::FileStat>(NotFound(path));
    return StatOf(k, path);
  }

  rex::Result<std::vector<rfs::FileStat>> List(std::string_view path) override {
    const int k = Kind(path);
    if (k < 0) return rex::Err<std::vector<rfs::FileStat>>(NotFound(path));
    std::vector<rfs::FileStat> out;
    if (k == 0) out.push_back(Dir("data", "data"));
    else if (k == 1) out.push_back(Dir(kPageFolder, std::string("data\\") + kPageFolder));
    else if (k == 2)
      for (const auto& f : files_) out.push_back(File(f.first));
    else
      return rex::Err<std::vector<rfs::FileStat>>(
          rfs::BuildError(rfs::FileSystemError::kNotDirectory, "not a folder: " + std::string(path)));
    return out;
  }

  rex::Result<std::unique_ptr<rfs::IFileReader>> Open(std::string_view path) override {
    const int k = Kind(path);
    if (k < 3) {
      return rex::Err<std::unique_ptr<rfs::IFileReader>>(
          k < 0 ? NotFound(path) : rfs::BuildError(rfs::FileSystemError::kIsDirectory, "a folder: " + std::string(path)));
    }
    const PageRef& p = files_[size_t(k - 3)].second;
    return std::unique_ptr<rfs::IFileReader>(std::make_unique<MemReader>(PageDds(*p.map, p.page)));
  }

 private:
  // -1 none, 0 the root, 1 data, 2 data\openhod_tilemap, 3 + i the page file i
  int Kind(std::string_view path) const {
    std::vector<std::string_view> parts;
    size_t i = 0;
    while (i <= path.size()) {
      size_t j = path.find_first_of("\\/", i);
      if (j == std::string_view::npos) j = path.size();
      if (j > i) parts.push_back(path.substr(i, j - i));
      i = j + 1;
    }
    if (parts.empty()) return 0;
    if (!SameText(parts[0], "data")) return -1;
    if (parts.size() == 1) return 1;
    if (!SameText(parts[1], kPageFolder)) return -1;
    if (parts.size() == 2) return 2;
    if (parts.size() != 3) return -1;
    for (size_t f = 0; f < files_.size(); ++f)
      if (SameText(parts[2], files_[f].first)) return int(3 + f);
    return -1;
  }
  rfs::FileStat StatOf(int k, std::string_view path) const {
    if (k == 0) return Dir("", "");
    if (k == 1) return Dir("data", "data");
    if (k == 2) return Dir(kPageFolder, std::string("data\\") + kPageFolder);
    (void)path;
    return File(files_[size_t(k - 3)].first);
  }
  static rfs::FileStat Dir(const std::string& name, const std::string& path) {
    rfs::FileStat s;
    s.name = name;
    s.path = path;
    s.attributes = rfs::FileAttributes::kDirectory;
    return s;
  }
  static rfs::FileStat File(const std::string& name) {
    rfs::FileStat s;
    s.name = name;
    s.path = std::string("data\\") + kPageFolder + "\\" + name;
    s.attributes = rfs::FileAttributes::kNormal | rfs::FileAttributes::kReadOnly;
    s.size = kPageDdsBytes;
    return s;
  }
  static rex::Error NotFound(std::string_view path) {
    return rfs::BuildError(rfs::FileSystemError::kNotFound, "not a tile map page: " + std::string(path));
  }

  std::vector<std::pair<std::string, PageRef>> files_;
};

// ---- stage check ----

// "<drive>:data/arc/<stage>_bg.arc" -> host path stem "<drive>:\data\arc\<stage>" and the stage name; false when the
// path isn't a bg arc.
bool SplitBgPath(const std::string& path, std::string* fs_stem, std::string* stage, std::string* drive_out) {
  constexpr std::string_view kTail = "_bg.arc";
  if (path.size() <= kTail.size() || !SameText(std::string_view(path).substr(path.size() - kTail.size()), kTail))
    return false;
  std::string p = path.substr(0, path.size() - kTail.size());
  for (char& ch : p)
    if (ch == '/') ch = '\\';
  const size_t colon = p.find(':');
  std::string drive = "game:", rest = p;
  if (colon != std::string::npos) {
    drive = p.substr(0, colon + 1);
    rest = p.substr(colon + 1);
  }
  while (!rest.empty() && rest[0] == '\\') rest.erase(0, 1);
  const size_t slash = rest.find_last_of('\\');
  *stage = slash == std::string::npos ? rest : rest.substr(slash + 1);
  *fs_stem = drive + "\\" + rest;
  *drive_out = drive;
  return !stage->empty();
}

// The file's bytes through the game's file system; empty when it isn't there.
bool ReadGameFile(const std::string& path, std::vector<uint8_t>* out, bool* present) {
  *present = false;
  if (!g_fs) return false;
  auto st = g_fs->Stat(path);
  if (!st) return true;  // (no such file: not a tile map stage)
  *present = true;
  auto opened = g_fs->Open(path, rfs::OpenOptions{});
  if (!opened || !opened->file) return false;
  const uint64_t size = opened->file->GetInfo().size;
  if (size > (uint64_t(1) << 30)) return false;
  out->resize(size_t(size));
  size_t done = 0;
  while (done < out->size()) {
    auto r = opened->file->Read(std::span<uint8_t>(out->data() + done, out->size() - done), done);
    if (!r || *r == 0) return false;
    done += *r;
  }
  return true;
}

void RemoveOverlay() {
  if (g_stage.overlay.provider && g_fs) {
    if (auto r = g_fs->RemoveVFSOverlay(g_stage.drive, g_stage.overlay); !r)
      REXLOG_WARN("openhod: tilemap: the pages' provider could not be taken away ({})", r.error().message);
  }
  g_stage.overlay = rfs::MountSource{};
}

// Checks slot 5's request once: is this stage a tile map stage? (g_lock held)
Stage& Ensure(uint8_t* base, uint32_t mgr) {
  if (!Plausible(mgr) || !(L32(base, mgr + kMgrLoaded) & (1u << kSlotBg))) return g_stage;
  const uint32_t slots = L32(base, mgr + kMgrSlots);
  if (!Plausible(slots)) return g_stage;
  const uint32_t e = L32(base, slots + kSlotBg * 4);
  if (!Plausible(e)) return g_stage;
  const uint32_t id = L32(base, e + 12);
  if (e == g_stage.key && id == g_stage.key_id) return g_stage;
  if (g_stage.key) {
    // (a new stage without End: should not happen; the old pages' guest objects went with the old stage)
    REXLOG_WARN("openhod: tilemap: a new stage began without the last one's end; its pages are dropped");
    RemoveOverlay();
  }
  g_stage = Stage{};
  g_stage.key = e;
  g_stage.key_id = id;
  std::string stem, stage, drive;
  if (!SplitBgPath(EntryPath(base, e), &stem, &stage, &drive)) return g_stage;
  const char* const names[2] = {"_bg", "_fg"};
  std::shared_ptr<Map> maps[2];
  int present = 0;
  for (int i = 0; i < 2; ++i) {
    const std::string path = stem + names[i] + ".tmap";
    std::vector<uint8_t> bytes;
    bool here = false;
    const bool ok = ReadGameFile(path, &bytes, &here);
    if (!here) continue;
    ++present;
    if (!ok) {
      REXLOG_ERROR("openhod: tilemap: {} could not be read: the stage draws its placeholder layers", path);
      return g_stage;
    }
    auto m = std::make_shared<Map>();
    std::string why;
    if (!Parse(bytes.data(), bytes.size(), *m, &why)) {
      REXLOG_ERROR("openhod: tilemap: {}: {}: the stage draws its placeholder layers", path, why);
      return g_stage;
    }
    maps[i] = std::move(m);
  }
  if (present == 0) return g_stage;
  if (present != 2 || maps[0]->w != maps[1]->w || maps[0]->h != maps[1]->h) {
    REXLOG_ERROR("openhod: tilemap: {} needs both layers' .tmap files, the same size: the stage draws its placeholder "
                 "layers", stage);
    return g_stage;
  }
  for (int i = 0; i < 2; ++i) {
    g_stage.layers[i].map = maps[i];
    g_stage.layers[i].stem = stage + names[i];
  }
  if (!g_fs) {
    REXLOG_ERROR("openhod: tilemap: no file system for the pages: the stage draws its placeholder layers");
    return g_stage;
  }
  g_stage.drive = drive;
  g_stage.overlay.path = "openhod-tilemap-" + std::to_string(++g_overlays);
  g_stage.overlay.provider = std::make_shared<PageProvider>(g_stage.layers);
  if (auto r = g_fs->AddVFSOverlay(g_stage.drive, g_stage.overlay); !r) {
    REXLOG_ERROR("openhod: tilemap: the pages' provider could not be laid ({}): the stage draws its placeholder layers",
                 r.error().message);
    g_stage.overlay = rfs::MountSource{};
    return g_stage;
  }
  g_stage.on = true;
  REXLOG_INFO("openhod: tilemap: {} is drawn from tiles: {} x {} cells, {} x {} pages a layer", stage, maps[0]->w,
              maps[0]->h, maps[0]->PagesX(), maps[0]->PagesY());
  return g_stage;
}

// ---- pages ----

bool LoadDone(uint8_t* base, uint32_t e) {
  const int32_t idx = int32_t(L32(base, e + 8));
  if (idx == -1) return true;  // (no record: the load failed at once)
  const uint32_t res = L32(base, kResources);
  if (!Plausible(res)) return false;
  const uint32_t state = L32(base, L32(base, res + 8) + uint32_t(idx) * 52 + 24);
  return state == 0 || state == 5 || state == 7;  // (as the stock pump sub_825935E8)
}

// A page's path as the game asks for it, in the form of slot 5's own request: "<drv>:data/arc/..." for a package, no drive
// for the game's own folder. "game:" is the host's link only: the game's file manager knows no such drive, finds no device
// and reads through null (sub_825B3FD8). Without a drive it opens D:, the same mount as game:, so the provider is seen.
std::string GuestPagePath(const std::string& drive, const std::string& name) {
  return (drive == "game:" ? std::string() : drive) + "data/" + kPageFolder + "/" + name;
}

// Starts the load of a page (as sub_82594990 builds an entry, then sub_82595B40 at once)
uint32_t Request(Frame& f, const std::string& drive, const std::string& name, uint32_t slot) {
  const uint32_t heap = L32(f.base, kHeapHolder + 44);
  if (!Plausible(heap)) return 0;
  const uint32_t e = uint32_t(f.Call(Alloc, {heap, 44, 0}));
  if (!Plausible(e)) return 0;
  S32(f.base, e + 0, slot);
  S32(f.base, e + 4, 0);  // (kind 0: a DDS)
  S32(f.base, e + 8, 0xFFFFFFFFu);
  S32(f.base, e + 12, 0);
  const std::string path = GuestPagePath(drive, name);
  const uint32_t text = f.Scratch(0);
  std::memcpy(f.base + text, path.c_str(), path.size() + 1);
  f.Call(StrInit, {e + 16, text});
  f.Call(LoadStart, {e});
  return e;
}

// A loaded page's texture gets the layers' fetch-constant setup (sub_825955B8)
void SetupFetch(Frame& f, uint32_t tex) {
  const uint32_t obj = uint32_t(f.Call(Fetch, {L32(f.base, tex + 4)}));
  if (!Plausible(obj)) return;
  const uint32_t w = L32(f.base, obj + 28);
  S32(f.base, w + 40, (L32(f.base, w + 40) & ~0x01800000u) | 0x00800000u);
  S32(f.base, w + 28, (L32(f.base, w + 28) & ~0x00001C00u) | 0x00000800u);
  S32(f.base, w + 28, (L32(f.base, w + 28) & ~0x0000E000u) | 0x00004000u);
  f.Call(FetchCommit, {L32(f.base, obj + 0)});
}

// Takes a page (and the patches that show its texture, whose meshes go first) out of the layer; freed from frame at
std::map<PageKey, Page>::iterator Doom(Stage& s, Layer& l, std::map<PageKey, Page>::iterator it, int64_t at) {
  for (auto p = l.patches.begin(); p != l.patches.end();) {
    if (p->second.from != it->first) {
      ++p;
      continue;
    }
    if (p->second.node) s.doomed.push_back({p->second.node, 0, at, false});
    p = l.patches.erase(p);
  }
  const Page& p = it->second;
  if (p.node || p.entry) s.doomed.push_back({p.node, p.entry, at, p.entry && !p.tex && !p.failed, p.name});
  if (p.next) s.doomed.push_back({0, p.next, at, true, p.next_name});
  return l.pages.erase(it);
}

// The view in level px (the camera; hodsense.py Camera)
Rect CameraView(uint8_t* base) {
  const uint32_t cam = L32(base, kCamera);
  const double w = double(L32(base, kBackBufferW)), h = double(L32(base, kBackBufferH));
  if (!Plausible(cam)) return {0, 0, w, h};
  return View(F32(base, cam + 664), F32(base, cam + 736), F32(base, cam + 740), w, h);
}

// What is drawn in the place of page k of the ring: draw(the page drawn, the page whose texture it shows)
template <class Draw>
void Cover(const Layer& l, const PageKey& k, const Rect& view, Draw&& draw) {
  auto loaded = [&](const PageKey& a) {
    const auto it = l.pages.find(a);
    return it != l.pages.end() && it->second.tex;
  };
  if (loaded(k)) return draw(k, k);
  // the four finer pages (zooming out), when none that the view shows is missing
  PageKey fine[4];
  int n = 0, missing = 0;
  if (k.lod) {
    for (uint32_t i = 0; i < 4; ++i) {
      const PageKey a{k.lod - 1, k.c * 2 + (i & 1), k.r * 2 + (i >> 1)};
      if (a.c >= l.map->PagesX(a.lod) || a.r >= l.map->PagesY(a.lod)) continue;
      if (loaded(a)) fine[n++] = a;
      else missing += Touch(PageRect(*l.map, a), view);
    }
  }
  if (!n || missing) {
    // the part of the nearest coarser page (zooming in, a fast move)
    for (PageKey a = k; a.lod < l.map->MaxLod();) {
      a = {a.lod + 1, a.c / 2, a.r / 2};
      if (loaded(a)) return draw(k, a);
    }
  }
  for (int i = 0; i < n; ++i) draw(fine[i], fine[i]);
}

// Frees a request entry (its load is over): its file's name is taken until the game has let go of what it loaded
void FreeEntry(Frame& f, uint32_t e, const std::string& name) {
  const uint32_t idx = L32(f.base, e + 8), res = L32(f.base, kResources);
  if (idx != 0xFFFFFFFFu && Plausible(res)) g_leaving.push_back({idx, L32(f.base, L32(f.base, res + 8) + idx * 52), name});
  f.Call(LoadFree, {e});
}
// Whether the game still finds a file by this name (sub_825B53A0: a record of its hash whose state isn't 0, 6 or 7)
bool StillThere(uint8_t* base, const Leaving& l) {
  const uint32_t res = L32(base, kResources);
  if (!Plausible(res)) return false;
  const uint32_t rec = L32(base, res + 8) + l.record * 52, state = L32(base, rec + 24);
  return L32(base, rec) == l.hash && state != 0 && state != 6 && state != 7;
}

// The name to ask for a page by now: one that no page still holds (the game would give what it has loaded by it, the blocks as they
// were). Empty: none before one is freed, a few frames
std::string FreeName(uint8_t* base, const Stage& s, const Layer& l, const PageKey& k, const Page& p) {
  std::erase_if(g_leaving, [&](const Leaving& x) { return !StillThere(base, x); });
  for (int side = 0; side < 2; ++side) {
    std::string name = PageName(l.stem, k, side);
    if ((p.entry && p.name == name) || (p.next && p.next_name == name)) continue;
    if (std::any_of(s.doomed.begin(), s.doomed.end(), [&](const Doomed& d) { return d.entry && d.name == name; })) continue;
    if (std::any_of(g_orphans.begin(), g_orphans.end(), [&](const auto& o) { return o.second == name; })) continue;
    if (std::any_of(g_leaving.begin(), g_leaving.end(), [&](const Leaving& x) { return x.name == name; })) continue;
    return name;
  }
  return {};
}

// Frees the doomed pages whose time has come (all: every one, at the stage's end); a load still running is held
// until it finishes (at the end it goes to g_orphans with its node freed).
void FreeDoomed(Frame& f, Stage& s, bool all) {
  for (size_t i = 0; i < s.doomed.size();) {
    Doomed& d = s.doomed[i];
    if (d.loading && LoadDone(f.base, d.entry)) {
      d.loading = false;
      --s.in_flight;
    }
    if (!all && (d.loading || d.at > s.frame)) {
      ++i;
      continue;
    }
    if (d.node) f.Call(NodeFree, {d.node});
    if (d.entry && d.loading) g_orphans.emplace_back(d.entry, d.name);
    else if (d.entry) FreeEntry(f, d.entry, d.name);
    s.doomed.erase(s.doomed.begin() + ptrdiff_t(i));
  }
}

void FreeOrphans(Frame& f) {
  for (size_t i = 0; i < g_orphans.size();) {
    if (!LoadDone(f.base, g_orphans[i].first)) {
      ++i;
      continue;
    }
    FreeEntry(f, g_orphans[i].first, g_orphans[i].second);
    g_orphans.erase(g_orphans.begin() + ptrdiff_t(i));
  }
}

}  // namespace

void SetFileSystem(rfs::IFileSystem* fs) {
  std::lock_guard<std::mutex> g(g_lock);
  // (a launch after the first, the SDK's "Restart": the last one's entries are gone with its guest memory, and the
  // overlay with its file system: nothing is freed or taken away)
  g_stage = Stage{};
  g_orphans.clear();
  g_leaving.clear();
  g_fs = fs;
}

bool Width(PPCContext& ctx, uint8_t* base, uint32_t* px) {
  (void)ctx;
  std::lock_guard<std::mutex> g(g_lock);
  Stage& s = Ensure(base, L32(base, kStageManager));
  if (!s.on) return false;
  *px = std::min<uint32_t>(s.layers[0].map->WidthPx(), 0xFFFF);
  return true;
}

bool Height(PPCContext& ctx, uint8_t* base, uint32_t* px) {
  (void)ctx;
  std::lock_guard<std::mutex> g(g_lock);
  Stage& s = Ensure(base, L32(base, kStageManager));
  if (!s.on) return false;
  *px = std::min<uint32_t>(s.layers[0].map->HeightPx(), 0xFFFF);
  return true;
}

void Pump(PPCContext& ctx, uint8_t* base, uint32_t mgr) {
  std::lock_guard<std::mutex> g(g_lock);
  Stage& s = Ensure(base, mgr);
  if (!s.on) return;
  Frame f(ctx, base);
  ++s.frame;
  FreeOrphans(f);
  FreeDoomed(f, s, false);
  // The ring around the view, and first the page of the whole level (what Cover falls back to)
  const Map& map = *s.layers[0].map;
  const Rect view = CameraView(base);
  auto ring = Ring(map, Lod(map, view, kRingCap), view, kMargin, kRingCap);
  const PageKey all{map.MaxLod(), 0, 0};
  std::erase(ring, all);
  ring.insert(ring.begin(), all);
  for (auto& l : s.layers) {
    for (const auto& key : ring) l.pages[key].wanted = s.frame;
    for (auto it = l.patches.begin(); it != l.patches.end();) {
      if (s.frame - it->second.drawn <= kFreeDelay) {
        ++it;
        continue;
      }
      if (it->second.node) s.doomed.push_back({it->second.node, 0, s.frame + kFreeDelay, false});
      it = l.patches.erase(it);
    }
    for (auto it = l.pages.begin(); it != l.pages.end();) {
      Page& p = it->second;
      // a finished load: its texture, set up as the layers' are
      if (p.entry && !p.tex && !p.failed && LoadDone(base, p.entry)) {
        --s.in_flight;
        const uint32_t id = L32(base, p.entry + 12);
        const uint32_t tex = id ? uint32_t(f.Call(TexFind, {id})) : 0;
        if (Plausible(tex) && L32(base, tex + 4)) {
          p.tex = tex;
          SetupFetch(f, tex);
        } else {
          p.failed = true;
          p.retry_at = s.frame + kRetryAfter;
          REXLOG_ERROR("openhod: tilemap: page {} did not load (load {} of {})", PageName(l.stem, it->first), p.tries,
                       kTries);
        }
      }
      // the page as it is now is there: the old one and what shows its texture go a few frames later
      if (p.next && LoadDone(base, p.next)) {
        --s.in_flight;
        const uint32_t id = L32(base, p.next + 12);
        const uint32_t tex = id ? uint32_t(f.Call(TexFind, {id})) : 0;
        if (Plausible(tex) && L32(base, tex + 4)) {
          for (auto q = l.patches.begin(); q != l.patches.end();) {
            if (q->second.from != it->first) {
              ++q;
              continue;
            }
            if (q->second.node) s.doomed.push_back({q->second.node, 0, s.frame + kFreeDelay, false});
            q = l.patches.erase(q);
          }
          s.doomed.push_back({p.node, p.entry, s.frame + kFreeDelay, false, p.name});
          p.entry = p.next, p.name = p.next_name, p.tex = tex, p.node = 0;
          SetupFetch(f, tex);
        } else {   // (the old one stays; asked again with the next change)
          s.doomed.push_back({0, p.next, s.frame, false, p.next_name});
          REXLOG_ERROR("openhod: tilemap: page {} did not load after a change", PageName(l.stem, it->first));
        }
        p.next = 0;
      }
      // out of the ring and not drawn for a while (or not as it is now): freed a few frames after its last draw
      if (s.frame - p.wanted > kLinger || (p.stale && s.frame - p.wanted > 1)) it = Doom(s, l, it, s.frame + kFreeDelay);
      else ++it;
    }
  }
  // The memory: pages out of the ring make room for the loads to come, those longest not wanted first
  auto due = [&](const Page& p) { return p.failed ? p.tries < kTries && s.frame >= p.retry_at : !p.entry; };
  size_t held = 0, loads = 0, leaving = 0;  // (leaving: doomed, not freed yet)
  for (const auto& l : s.layers)
    for (const auto& [key, p] : l.pages) held += (p.entry != 0) + (p.next != 0), loads += due(p) || (p.stale && p.tex && !p.next);
  for (const auto& d : s.doomed) leaving += d.entry != 0;
  loads = std::min<size_t>(loads, size_t(std::max(kInFlight - s.in_flight, 0)));
  while (held + loads > kResident) {
    Layer* from = nullptr;
    std::map<PageKey, Page>::iterator oldest;
    for (auto& l : s.layers)
      for (auto it = l.pages.begin(); it != l.pages.end(); ++it)
        if (it->second.entry && it->second.wanted < s.frame && (!from || it->second.wanted < oldest->second.wanted))
          from = &l, oldest = it;
    if (!from) break;
    Doom(s, *from, oldest, s.frame + kFreeDelay);
    --held, ++leaving;
  }
  // new loads, nearest first, alternating the layers
  for (const auto& key : ring) {
    for (int li = 0; li < 2 && s.in_flight < kInFlight; ++li) {
      Page& p = s.layers[li].pages[key];
      if (p.stale && p.tex && !p.next && held + leaving < kResident) {   // (one that loads is asked for again when it is there)
        p.next_name = FreeName(base, s, s.layers[li], key, p);
        if (p.next_name.empty()) continue;
        p.next = Request(f, s.drive, p.next_name, li ? kSlotFg : kSlotBg);
        p.stale = false;   // (without an entry: as after a load that failed)
        if (p.next) ++s.in_flight, ++held;
        continue;
      }
      if (!due(p)) continue;
      if (p.failed) {   // (asks again a while later, a few times: the failed load's entry is freed first)
        if (p.entry) s.doomed.push_back({0, p.entry, s.frame, false, p.name}), --held, ++leaving;
        p.entry = 0;
        p.failed = false;
      }
      if (held + leaving >= kResident) continue;  // (a few frames, until the doomed are freed)
      std::string name = FreeName(base, s, s.layers[li], key, p);
      if (name.empty()) continue;
      ++p.tries;
      p.stale = false;
      p.name = std::move(name);
      p.entry = Request(f, s.drive, p.name, li ? kSlotFg : kSlotBg);
      if (p.entry) {
        ++s.in_flight;
        ++held;
      } else {
        p.failed = true;
        p.retry_at = s.frame + kRetryAfter;
      }
    }
  }
}

bool DrawLayer(PPCContext& ctx, uint8_t* base) {
  const uint32_t slot = ctx.r27.u32;
  if (slot != kSlotBg && slot != kSlotFg) return false;
  std::lock_guard<std::mutex> g(g_lock);
  Stage& s = Ensure(base, ctx.r30.u32);
  if (!s.on) return false;
  Layer& l = s.layers[slot == kSlotBg ? 0 : 1];
  Frame f(ctx, base);
  const uint32_t list = ctx.r26.u32;
  const double depth = ctx.f26.f64, ox = ctx.f31.f64, oy = ctx.f30.f64;
  const bool small = ctx.f25.f64 < ctx.f27.f64;  // (zoomed out: the stock 1 x 1 variant's filter bit)
  // The mesh world's y runs UP: the origin (ox, oy) is the layer's top left, and sub_82473390 puts a mesh's vertices at
  // y 0 (its top, v 0) down to -(br.y - tl.y) under its place. So level pixel y lies at oy - y, a page's place is
  // oy - r.y, and br.y - tl.y stays the page's height (tests/test_tilemap_draw.cpp runs the game's own code for it).
  const Rect view = CameraView(base);
  auto draw = [&](const PageKey& at, const PageKey& from) {
    Page& p = l.pages.find(from)->second;
    p.wanted = s.frame;
    const Rect r = PageRect(*l.map, at), of = PageRect(*l.map, from);
    const double x = ox + r.x, y = oy - r.y;
    uint32_t* mesh = &p.node;
    if (at != from) {
      Patch& patch = l.patches[at];
      if (patch.node && patch.from != from) {
        s.doomed.push_back({patch.node, 0, s.frame + kFreeDelay, false});
        patch.node = 0;
      }
      patch.from = from;
      patch.drawn = s.frame;
      mesh = &patch.node;
    }
    const uint32_t obj = uint32_t(f.Call(Fetch, {L32(base, p.tex + 4)}));
    if (Plausible(obj)) {
      const uint32_t w = L32(base, obj + 28);
      S32(base, w + 44, (L32(base, w + 44) & ~0x3Cu) | (small ? 0x4u : 0u));
    }
    if (!*mesh) {
      // a mesh node of the area's size at its place, a 1 x 1 grid, its UVs the area's part of the page (inset by the
      // gutter); the builder submits it, from the next call on it is submitted here
      const uint32_t tl = f.Scratch(0), br = f.Scratch(16);
      SF32(base, tl, float(x));
      SF32(base, tl + 4, float(y));
      SF32(base, br, float(x + r.w));
      SF32(base, br + 4, float(y + r.h));
      const uint32_t node =
          uint32_t(f.Call(NodeBuild, {p.tex, tl, br, list, 1, 1, 0, L32(base, ctx.r30.u32 + kMgrNodeArg)}, &depth));
      if (!Plausible(node)) return;
      *mesh = node;
      const uint32_t v = L32(base, node + 424);  // (2 records of 80 bytes: two vertices of 40, uv at +32)
      if (Plausible(v)) {
        const double texel = double(1u << from.lod);
        auto uv = [&](double level, double page) { return float((kGutter + (level - page) / texel) / kPageTex); };
        const float u0 = uv(r.x, of.x), u1 = uv(r.x + r.w, of.x);
        const float v0 = uv(r.y, of.y), v1 = uv(r.y + r.h, of.y);
        for (uint32_t k = 0; k < 2; ++k) {
          const uint32_t rec = v + k * 80;
          SF32(base, rec + 32, k ? u1 : u0);
          SF32(base, rec + 36, v0);
          SF32(base, rec + 72, k ? u1 : u0);
          SF32(base, rec + 76, v1);
        }
      }
    } else {
      // the node's place this frame (as the stock update: identity with the translation in the last row)
      static const float kIdentity[12] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0};
      for (int i = 0; i < 12; ++i) SF32(base, *mesh + uint32_t(i) * 4, kIdentity[i]);
      SF32(base, *mesh + 48, float(x));
      SF32(base, *mesh + 52, float(y));
      SF32(base, *mesh + 56, 0.0f);
      SF32(base, *mesh + 60, 1.0f);
      f.Call(NodeSubmit, {*mesh, list, 0});
    }
    if (Plausible(obj)) f.Call(FetchCommit, {L32(base, obj + 0)});
  };
  for (const PageKey& k : Ring(*l.map, Lod(*l.map, view, kRingCap), view, kMargin, SIZE_MAX)) Cover(l, k, view, draw);
  return true;
}

bool Changeable() {
  std::lock_guard<std::mutex> g(g_lock);
  return g_stage.on;
}

void ShowCells(const std::vector<std::pair<uint32_t, uint32_t>>& cells) {
  std::lock_guard<std::mutex> g(g_lock);
  Stage& s = g_stage;
  if (!s.on || cells.empty()) return;
  const Map& map = *s.layers[0].map;
  const uint32_t w = map.w, lods = map.MaxLod() + 1;
  // the pages that show one, by lod, column and row
  std::vector<std::vector<bool>> hit(lods);
  for (uint32_t k = 0; k < lods; ++k) hit[k].assign(size_t(map.PagesX(k)) * map.PagesY(k), false);
  for (size_t i = 0; i < cells.size();) {
    size_t n = 1;   // (the cells come in order: a run in one row at a time)
    while (i + n < cells.size() && cells[i + n].first == cells[i].first + n && (cells[i].first + n) % w) ++n;
    const uint32_t x = cells[i].first % w, y = cells[i].first / w;
    for (uint32_t k = 0; k < lods; ++k) {
      const PageSpan p = PagesOf(map, k, x, x + uint32_t(n), y);
      for (uint32_t r = p.r0; r <= p.r1; ++r)
        for (uint32_t c = p.c0; c <= p.c1; ++c) hit[k][size_t(r) * map.PagesX(k) + c] = true;
    }
    i += n;
  }
  for (auto& l : s.layers) {
    for (const auto& [cell, from] : cells) l.map->Show(cell, from);
    for (auto& [key, p] : l.pages)
      if (p.entry && hit[key.lod][size_t(key.r) * map.PagesX(key.lod) + key.c]) p.stale = true;
  }
}

void End(PPCContext& ctx, uint8_t* base, uint32_t mgr) {
  (void)mgr;
  std::lock_guard<std::mutex> g(g_lock);
  if (!g_stage.key) return;
  Frame f(ctx, base);
  for (auto& l : g_stage.layers) {
    for (auto it = l.pages.begin(); it != l.pages.end();) it = Doom(g_stage, l, it, 0);
  }
  FreeDoomed(f, g_stage, true);
  FreeOrphans(f);
  RemoveOverlay();
  g_stage = Stage{};
}

}  // namespace hod::tilemap
