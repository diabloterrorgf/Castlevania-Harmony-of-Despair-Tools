// openhod: where a tile map stage's pages are drawn (tilemap_game.cpp DrawLayer), against the game's own code
// (gen/layer_mesh.inc: the layer draw sub_82593788, the mesh builder sub_82473390 and the view height sub_82472EC0).
//
// The original draws a layer as one mesh with the whole level as its texture; the port of it draws the same layer from
// pages. Both run here on the same camera. Every mesh handed to the render lists is read back (vertices, texture
// coordinates, matrix): each of its corners names a level pixel, and that pixel must lie at the same place of the world
// in both. Checked for the frame that builds a mesh and for the frames after it, both of fg's lists, several views and
// zooms, and a zoom that changes between the two. (B-fork-tilemap-page-rows-up: page rows drawn upwards.)
//
// The second half plays a camera over whole levels (Play): the page pump and the layer draw run frame by frame against
// a loader that takes a few frames a page. Every frame the view must be covered, each spot once, at the original's
// place, also while the game zooms between the whole stage and a player (B-fork-tilemap-whole-stage-zoom: 16 pages of
// 36, 81 or more were drawn), within the memory the pages may take.
#include <random>
#include <set>

#include "gen_harness.h"

#include "../tilemap_game.cpp"
#include "../../widescreen.h"

#define X(f) REX_EXTERN(f);
X(__savegprlr_17) X(__savegprlr_21) X(__restgprlr_17) X(__restgprlr_21) X(__savefpr_22) X(__savefpr_25)
X(__restfpr_22) X(__restfpr_25) X(rexshim_memcpy) X(sub_824739E8) X(sub_826151C0) X(sub_82615010) X(sub_82615080)
X(sub_824732E0) X(sub_82472EC0)
#undef X
using rex::ppc::simd::kVectorMaskL;
#include "gen/layer_mesh.inc"

static void port_layer_draw(PPCContext& __restrict ctx, u8* base) {
#include "../ports/layer_draw.inc"
}

namespace tmap = hod::tilemap;

namespace {
constexpr u32 kMgr = 0x40000000, kSlots = 0x40001000, kEntries = 0x40002000, kCam = 0x40003000, kTex = 0x40004000,
              kRes = 0x40005000, kRecords = 0x40006000, kFetch = 0x40010000, kHeap = 0x41000000, kHeapSize = 0x2000000, kStack = 0x7000F000;
constexpr u32 kWholeId = 7;
u32 g_heap = kHeap;
u32 g_level_w = 0, g_level_h = 0;

struct Corner {
  double px, py;  // the level pixel its texture coordinates name
  double x, y;    // its place in the world
};
struct Mesh {
  u32 list;
  std::vector<Corner> corners;
  double scale = 1;  // level px a texel
};
std::vector<Mesh> g_drawn;
std::map<u32, u32> g_vertices;  // node -> vertices
std::vector<PPCContext> g_saved;

float LF(u8* b, u32 a) { return tmap::F32(b, a); }
// The texture of page (col, row): its object's address says which page it is
u32 PageTexture(u32 col, u32 row) { return kTex + 0x100 + (row * 16 + col) * 16; }

// ---- Play's loader: a page takes g_load_frames frames, its name says what it holds
int g_load_frames = 3, g_load_extra = 0;  // (and up to that many more, by chance)
std::mt19937 g_rng;
constexpr u32 kRecordCount = 0x9000 / 52;
struct Loaded {
  u32 entry = 0, tex = 0, record = 0;
  int left = 0;
  double x0 = 0, y0 = 0, scale = 1;  // the level pixel at its texel (0, 0), level px a texel
  bool freed = false;
  bool leaving = false;              // its entry is freed, the game lets go of it in the next frame (sub_825B4FC0)
  std::string name;                  // the file it was asked for by
  tmap::PageKey key;
  int born = 0;                      // the changes there had been then
};
std::vector<Loaded> g_loads;
std::set<std::string> g_listed;      // the files of the provider's list, which the file system reads once, as it is laid
int g_changes = 0;                   // a script's changes of the blocks so far
std::map<tmap::PageKey, int> g_last; // the last one that a page shows
std::set<size_t> g_seen;             // the loads whose texture the last Read found drawn
std::map<u32, size_t> g_by_tex;
std::set<u32> g_nodes;  // the meshes alive (the texture: at +208)
size_t g_live = 0, g_live_peak = 0;

bool PageNumbers(const char* s, u32* c, u32* r) {  // "<c>_<r>.dds"
  char* end = nullptr;
  *c = u32(std::strtoul(s, &end, 10));
  if (end == s || *end != '_') return false;
  s = end + 1;
  *r = u32(std::strtoul(s, &end, 10));
  return end != s && (!std::strcmp(end, ".dds") || !std::strcmp(end, "_b.dds"));
}

void Restore(PPCContext& ctx) {
  const PPCContext s = g_saved.back();
  g_saved.pop_back();
  PPCRegister* const to[] = {&ctx.r14, &ctx.r15, &ctx.r16, &ctx.r17, &ctx.r18, &ctx.r19, &ctx.r20, &ctx.r21, &ctx.r22,
                             &ctx.r23, &ctx.r24, &ctx.r25, &ctx.r26, &ctx.r27, &ctx.r28, &ctx.r29, &ctx.r30, &ctx.r31,
                             &ctx.f22, &ctx.f23, &ctx.f24, &ctx.f25, &ctx.f26, &ctx.f27, &ctx.f28, &ctx.f29, &ctx.f30,
                             &ctx.f31};
  const PPCRegister* const from[] = {&s.r14, &s.r15, &s.r16, &s.r17, &s.r18, &s.r19, &s.r20, &s.r21, &s.r22,
                                     &s.r23, &s.r24, &s.r25, &s.r26, &s.r27, &s.r28, &s.r29, &s.r30, &s.r31,
                                     &s.f22, &s.f23, &s.f24, &s.f25, &s.f26, &s.f27, &s.f28, &s.f29, &s.f30,
                                     &s.f31};
  for (size_t i = 0; i < std::size(to); ++i) *to[i] = *from[i];
}
}  // namespace

// The register saves: all of them at the function's entry (the fpr half has nothing left to do)
extern "C" REX_FUNC(__savegprlr_17) { g_saved.push_back(ctx); }
extern "C" REX_FUNC(__savegprlr_21) { g_saved.push_back(ctx); }
extern "C" REX_FUNC(__restgprlr_17) { Restore(ctx); }
extern "C" REX_FUNC(__restgprlr_21) { Restore(ctx); }
extern "C" REX_FUNC(__savefpr_22) {}
extern "C" REX_FUNC(__savefpr_25) {}
extern "C" REX_FUNC(__restfpr_22) {}
extern "C" REX_FUNC(__restfpr_25) {}
extern "C" REX_FUNC(rexshim_memcpy) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }

extern "C" REX_FUNC(sub_826151C0) {  // (bytes, align) -> a mesh node
  ctx.r3.u64 = g_heap;
  g_nodes.insert(g_heap);
  g_heap += 0x200;
}
extern "C" REX_FUNC(sub_82615010) {}
extern "C" REX_FUNC(sub_82615080) {  // (node, -, vertices): the node's vertex memory, 40 bytes each
  g_vertices[ctx.r3.u32] = ctx.r5.u32;
  tmap::S32(base, ctx.r3.u32 + 424, g_heap);
  g_heap += (ctx.r5.u32 * 40 + 63) & ~63u;
}
extern "C" REX_FUNC(sub_824732E0) { ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_824739E8) { EXPECT(false, "the far background's mesh was asked for"); }
extern "C" REX_FUNC(sub_825B7BF8) {  // (id) -> texture object
  const u32 id = ctx.r3.u32;
  ctx.r3.u64 = id == kWholeId ? kTex : id >= 100 && id - 100 < g_loads.size() ? g_loads[id - 100].tex : 0;
}
extern "C" REX_FUNC(sub_826166D8) { ctx.r3.u64 = kFetch; }
extern "C" REX_FUNC(sub_82616180) {}
extern "C" REX_FUNC(sub_82473390) { gen_sub_82473390(ctx, base); }
extern "C" REX_FUNC(sub_82472EC0) { gen_sub_82472EC0(ctx, base); }
extern "C" REX_FUNC(sub_825FC4B0) {  // (heap, bytes, 0) -> block
  const u32 n = ctx.r4.u32;
  ctx.r3.u64 = g_heap;
  g_heap += (n + 63) & ~63u;
}
extern "C" REX_FUNC(sub_82249098) {  // (std::string*, text)
  const u32 to = ctx.r3.u32, n = u32(std::strlen(reinterpret_cast<char*>(base + ctx.r4.u32)));
  std::memcpy(base + g_heap, base + ctx.r4.u32, n + 1);
  tmap::S32(base, to + 4, g_heap), tmap::S32(base, to + 24, 255);
  g_heap += (n + 64) & ~63u;
}
extern "C" REX_FUNC(sub_82595B40) {  // (entry): the load starts
  const u32 e = ctx.r3.u32;
  const std::string path = tmap::EntryPath(base, e);
  Loaded l;
  u32 lod = 0, c = 0, r = 0;
  const size_t at = path.rfind("_p"), lat = path.rfind("_l");
  EXPECT(at != std::string::npos && PageNumbers(path.c_str() + at + 2, &c, &r), "a page's name: %s", path.c_str());
  if (lat != std::string::npos) lod = u32(std::strtoul(path.c_str() + lat + 2, nullptr, 10));
  l.scale = double(1u << lod);
  l.name = path.substr(path.find_last_of('/') + 1), l.key = {lod, c, r}, l.born = g_changes;
  EXPECT(g_listed.empty() || g_listed.count(l.name), "%s stands in the provider's list", l.name.c_str());
  for (const auto& o : g_loads) EXPECT(o.freed || o.name != l.name, "%s is asked for while the game still holds it", l.name.c_str());
  l.x0 = (double(c) * tmap::kPagePx - tmap::kGutter) * l.scale, l.y0 = (double(r) * tmap::kPagePx - tmap::kGutter) * l.scale;
  l.entry = e, l.left = g_load_frames + int(g_rng() % u32(g_load_extra + 1)), l.record = u32(g_loads.size()) % kRecordCount;
  l.tex = g_heap, g_heap += 64;
  tmap::S32(base, l.tex + 4, 1);
  tmap::S32(base, l.tex + 8, tmap::kPageTex << 16 | tmap::kPageTex);
  tmap::S32(base, kRecords + l.record * 52 + 24, 1);  // (still loading)
  tmap::S32(base, kRecords + l.record * 52, u32(std::hash<std::string>{}(l.name)));
  tmap::S32(base, e + 8, l.record), tmap::S32(base, e + 12, 100 + u32(g_loads.size()));
  g_by_tex[l.tex] = g_loads.size();
  g_loads.push_back(l);
  g_live_peak = std::max(g_live_peak, ++g_live);
}
extern "C" REX_FUNC(sub_82594C30) {  // (entry): freed
  for (auto& l : g_loads) {
    if (l.entry != ctx.r3.u32) continue;
    EXPECT(!l.freed && !l.leaving && !l.left, "a page is freed once, and not while it loads");
    for (const u32 node : g_nodes) EXPECT(tmap::L32(base, node + 208) != l.tex, "a page's texture is freed while a mesh still uses it");
    l.leaving = true, --g_live;
    return;
  }
  EXPECT(false, "a free of something that was never loaded");
}
extern "C" REX_FUNC(sub_8222BCC8) {  // (node)
  EXPECT(g_nodes.erase(ctx.r3.u32) == 1, "a mesh is freed once");
}

// The submit to a render list (the matrix is read when the list is drawn, after the frame's calls: Read does that)
static std::vector<std::pair<u32, u32>> g_submitted;
extern "C" REX_FUNC(sub_82472DC8) { g_submitted.push_back({ctx.r3.u32, ctx.r4.u32}); }

namespace {
void Read(u8* b) {
  g_drawn.clear();
  g_seen.clear();
  for (const auto& [node, list] : g_submitted) {
    Mesh m{list, {}};
    float mat[16];
    for (u32 i = 0; i < 16; ++i) mat[i] = LF(b, node + i * 4);
    const u32 tex = tmap::L32(b, node + 208), v = tmap::L32(b, node + 424);
    // the texture's size and the level pixel at its (0, 0)
    double w = g_level_w, h = g_level_h, x0 = 0, y0 = 0;
    EXPECT(g_nodes.count(node), "a mesh that was freed is drawn");
    if (const auto it = g_by_tex.find(tex); it != g_by_tex.end()) {
      const Loaded& p = g_loads[it->second];
      EXPECT(!p.freed && !p.leaving, "a page that was freed is drawn");
      g_seen.insert(it->second);
      w = h = tmap::kPageTex * p.scale, x0 = p.x0, y0 = p.y0;
      m.scale = p.scale;
    } else if (tex != kTex) {
      const u32 k = (tex - kTex - 0x100) / 16;
      w = h = tmap::kPageTex;
      x0 = double(k % 16) * tmap::kPagePx - tmap::kGutter, y0 = double(k / 16) * tmap::kPagePx - tmap::kGutter;
    }
    for (u32 i = 0; i < g_vertices[node]; ++i) {
      const u32 a = v + i * 40;
      const float p[4] = {LF(b, a), LF(b, a + 4), LF(b, a + 8), LF(b, a + 12)};
      float out[2] = {0, 0};
      for (int c = 0; c < 2; ++c)
        for (int r = 0; r < 4; ++r) out[c] += p[r] * mat[r * 4 + c];
      m.corners.push_back({x0 + LF(b, a + 32) * w, y0 + LF(b, a + 36) * h, out[0], out[1]});
    }
    g_drawn.push_back(std::move(m));
  }
  g_submitted.clear();
}

void Draw(u8* b, PPCFunc* fn, u32 slot, u32 list) {
  PPCContext c = gen_harness::NewContext(kStack);
  c.r3.u64 = kMgr, c.r4.u64 = slot, c.r5.u64 = list, c.f1.f64 = 0.5;
  fn(c, b);
  EXPECT(c.r1.u32 == kStack && g_saved.empty(), "the caller's stack");
}

struct CameraAt {
  float zoom;
  u32 w, h;  // the back buffer
  float sx = 0, sy = 0;  // the scroll
};
void Set(u8* b, const CameraAt& c) {
  tmap::SF32(b, kCam + 664, c.zoom), tmap::SF32(b, kCam + 736, c.sx), tmap::SF32(b, kCam + 740, c.sy);
  tmap::S32(b, tmap::kBackBufferW, c.w), tmap::S32(b, tmap::kBackBufferH, c.h);
}

// The original's answer: level pixel (0, 0)'s place, the rest from its vertices (world y = y0 - pixel y)
struct World {
  double x0, y0;
};
World Original(u8* b, u32 slot, u32 list, const char* what) {
  World w{0, 0};
  Read(b);
  EXPECT(g_drawn.size() == 1 && g_drawn[0].list == list, "%s: the original draws one mesh", what);
  if (g_drawn.size() != 1) return w;
  bool top = false, bottom = false;
  for (const auto& c : g_drawn[0].corners)
    if (c.px == 0 && c.py == 0) w = {c.x, c.y}, top = true;
  for (const auto& c : g_drawn[0].corners) {
    EXPECT(std::abs(c.x - (w.x0 + c.px)) < 0.02 && std::abs(c.y - (w.y0 - c.py)) < 0.02,
           "%s slot %u: the original puts level pixel %g, %g at %g, %g", what, slot, c.px, c.py, c.x, c.y);
    bottom |= std::abs(c.py - g_level_h) < 0.01;
  }
  EXPECT(top && bottom, "%s: the original's mesh covers the level", what);
  return w;
}

struct Seen {
  bool full = true;    // every spot of the view is drawn
  double scale = 0;    // the coarsest picture drawn in the view: level px a texel
  size_t meshes = 0;
};
// Every mesh drawn lies where the original has its level pixels, and no spot of the view is drawn twice
Seen Pages(u8* b, u32 slot, u32 list, const World& want, const CameraAt& cam, const char* what) {
  Read(b);
  Seen seen;
  seen.meshes = g_drawn.size();
  struct Box {
    double x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, scale = 1;
  };
  std::vector<Box> boxes;
  int bad = 0;
  for (const auto& m : g_drawn) {
    EXPECT(m.list == list && m.corners.size() == 4, "%s: a page's mesh", what);
    Box q;
    q.scale = m.scale;
    for (const auto& c : m.corners) {
      q.x0 = std::min(q.x0, c.px), q.y0 = std::min(q.y0, c.py), q.x1 = std::max(q.x1, c.px), q.y1 = std::max(q.y1, c.py);
      if ((std::abs(c.x - (want.x0 + c.px)) > 0.05 || std::abs(c.y - (want.y0 - c.py)) > 0.05) && !bad++)
        EXPECT(false, "%s slot %u list %u: level pixel %g, %g is drawn at %g, %g, the original has it at %g, %g", what,
               slot, list, c.px, c.py, c.x, c.y, want.x0 + c.px, want.y0 - c.py);
    }
    boxes.push_back(q);
  }
  EXPECT(!bad, "%s: %d corners misplaced", what, bad);
  // a grid of spots over the part of the level in view
  const tmap::Rect v = tmap::View(cam.zoom, cam.sx, cam.sy, cam.w, cam.h);
  const double x0 = std::max(v.x, 0.0), y0 = std::max(v.y, 0.0);
  const double x1 = std::min<double>(v.x + v.w, g_level_w), y1 = std::min<double>(v.y + v.h, g_level_h);
  constexpr int kSpots = 97;
  bool twice = false;
  for (int j = 0; j < kSpots && x1 > x0 && y1 > y0; ++j)
    for (int i = 0; i < kSpots; ++i) {
      const double x = x0 + (x1 - x0) * (i + 0.5) / kSpots, y = y0 + (y1 - y0) * (j + 0.5) / kSpots;
      int n = 0;
      for (const auto& q : boxes) {
        if (x < q.x0 || x >= q.x1 || y < q.y0 || y >= q.y1) continue;
        ++n;
        seen.scale = std::max(seen.scale, q.scale);
      }
      seen.full &= n > 0;
      twice |= n > 1;
    }
  EXPECT(!twice, "%s: a spot of the view is drawn twice", what);
  return seen;
}

// The guest memory both halves use, with the constants (read from the exe) and the stage's objects
void SetUp(gen_harness::GuestMem& mem) {
  mem.Map(0x40000000, 0x20000);
  mem.Map(kHeap, kHeapSize);
  mem.Map(0x70000000, 0x10000);
  mem.Map(0x82102000, 0x2000);
  mem.Map(0x821D8000, 0x7000);  // (and the builder's jump table: read, not used by the copy)
  mem.Map(0x828F5000, 0x1000);
  mem.Map(0x8291C000, 0x2000);
  u8* b = mem.base();
  tmap::SF32(b, 0x82102FDC, 1.0f), tmap::SF32(b, 0x821030C4, 0.0f), tmap::SF32(b, 0x82103838, 0.5f);
  tmap::SF32(b, 0x821D89E8, -0.5f);
  g_heap = kHeap;
  g_loads.clear(), g_by_tex.clear(), g_nodes.clear();
  g_listed.clear(), g_last.clear(), g_changes = 0;
  g_live = g_live_peak = 0;
  tmap::S32(b, tmap::kCamera, kCam);
  tmap::S32(b, tmap::kStageManager, kMgr);
  tmap::S32(b, tmap::kResources, kRes), tmap::S32(b, kRes + 8, kRecords);
  tmap::S32(b, tmap::kHeapHolder + 44, kHeap);
  tmap::S32(b, kMgr + tmap::kMgrSlots, kSlots);
  tmap::S32(b, kMgr + tmap::kMgrLoaded, 0x7F);
  tmap::S32(b, kMgr + tmap::kMgrNodeArg, 0x1234);
  for (u32 s = 4; s < 7; ++s) tmap::S32(b, kSlots + s * 4, kEntries + s * 64), tmap::S32(b, kEntries + s * 64 + 12, kWholeId);
  tmap::S32(b, kTex + 4, 1);
  tmap::S32(b, kTex + 8, g_level_w << 16 | g_level_h);
  tmap::S32(b, kFetch + 28, kFetch + 0x100);
}

// A camera over a level of w x h cells on a back buffer of bw x bh: the whole stage as a stage starts, in to a player,
// a walk, and out again. Or (wild) a camera that jumps about at any zoom while the loads take long.
// changes: a script changes blocks every few frames meanwhile, and what is drawn once it rests is what the blocks are.
void Play(u32 w, u32 h, u32 bw, u32 bh, bool wild = false, bool changes = false) {
  char name[64];
  std::snprintf(name, sizeof name, "%u x %u cells at %u x %u%s", w, h, bw, bh, wild ? ", jumping" : changes ? ", blocks changing" : "");
  auto map = std::make_shared<tmap::Map>();
  map->w = w, map->h = h;
  g_level_w = map->WidthPx(), g_level_h = map->HeightPx();
  gen_harness::GuestMem mem;
  SetUp(mem);
  u8* b = mem.base();
  tmap::g_stage = tmap::Stage{};
  tmap::g_stage.key = kEntries + 5 * 64, tmap::g_stage.key_id = kWholeId;
  tmap::g_stage.layers[0].map = tmap::g_stage.layers[1].map = map;
  tmap::g_stage.layers[0].stem = "zz_bg", tmap::g_stage.layers[1].stem = "zz_fg";
  if (changes) {
    map->cells.assign(size_t(w) * h, 0);
    auto other = std::make_shared<tmap::Map>(*map);
    tmap::g_stage.layers[1].map = other;
    tmap::PageProvider provider(tmap::g_stage.layers);
    auto listed = provider.List("data\\openhod_tilemap");
    EXPECT(bool(listed), "%s: the provider lists its pages", name);
    if (listed)
      for (const auto& f : *listed) {
        g_listed.insert(f.name);
        EXPECT(bool(provider.Stat("data\\openhod_tilemap\\" + f.name)), "and finds %s", f.name.c_str());
      }
  }
  auto change = [&] {   // (an area anywhere, or just where the player is)
    const u32 cw = 1 + g_rng() % 40, ch = 1 + g_rng() % 12;
    const bool near_by = g_rng() % 2;
    const u32 x0 = near_by ? std::min<u32>(w - cw, w / 5 + g_rng() % 80) : g_rng() % (w - cw + 1), y0 = near_by ? std::min(h - ch, h * 4 / 5) : g_rng() % (h - ch + 1);
    std::vector<std::pair<u32, u32>> cells;
    ++g_changes;
    for (u32 y = y0; y < y0 + ch; ++y) {
      for (u32 x = x0; x < x0 + cw; ++x) cells.emplace_back(y * w + x, tmap::kNoCell);
      for (u32 k = 0; k <= map->MaxLod(); ++k) {
        const auto q = tmap::PagesOf(*map, k, x0, x0 + cw, y);
        for (u32 r = q.r0; r <= q.r1; ++r)
          for (u32 c = q.c0; c <= q.c1; ++c) g_last[{k, c, r}] = g_changes;
      }
    }
    tmap::ShowCells(cells);
  };

  // the game's widest zoom (sub_825989E8): the whole stage in the view; its scroll (sub_82598600, sub_82598780):
  // the place in the middle, held inside the level
  const float whole = std::min(float(bw) / float(g_level_w), float(bh) / float(g_level_h));
  auto look = [&](double zoom, double x, double y) {
    auto scroll = [zoom](double p, double level, double view) {
      const double most = level * zoom - view;
      return most < 0 ? most / 2 : std::clamp(p * zoom - view / 2, 0.0, most);
    };
    return CameraAt{float(zoom), bw, bh, float(scroll(x, g_level_w, bw)), float(-scroll(y, g_level_h, bh))};
  };
  int holes = 0, first_hole = -1, frame = 0;
  bool resting = false;
  double coarse = 0;
  auto step = [&](const CameraAt& cam, bool may_miss) {
    ++frame;
    if (changes && !resting && frame > 10 && g_rng() % 3 == 0) change();
    Set(b, cam);
    World want[2];
    for (u32 slot = tmap::kSlotBg; slot <= tmap::kSlotFg; ++slot) {
      tmap::g_stage.on = false;
      for (u32 a = 160; a < 176; a += 4) tmap::S32(b, kMgr + a, 0);
      const u32 heap = g_heap;
      Draw(b, gen_sub_82593788, slot, 2);
      want[slot - tmap::kSlotBg] = Original(b, slot, 2, name);
      g_nodes.erase(g_nodes.lower_bound(heap), g_nodes.end());
      std::memset(b + heap, 0, g_heap - heap);
      g_heap = heap;
    }
    tmap::g_stage.on = true;
    for (auto& l : g_loads)
      if (l.leaving && !l.freed) l.freed = true, tmap::S32(b, kRecords + l.record * 52 + 24, 0);
    for (auto& l : g_loads)
      if (l.left && !--l.left) tmap::S32(b, kRecords + l.record * 52 + 24, 5);
    PPCContext c = gen_harness::NewContext(kStack);
    tmap::Pump(c, b, kMgr);
    coarse = 0;
    for (const auto& [slot, list] : {std::pair<u32, u32>{5, 2}, {6, 2}, {6, 5}}) {
      Draw(b, port_layer_draw, slot, list);
      const Seen seen = Pages(b, slot, list, want[slot - tmap::kSlotBg], cam, name);
      coarse = std::max(coarse, seen.scale);
      if (!seen.full && !may_miss && !holes++) first_hole = frame;
    }
  };
  auto settled = [&](const CameraAt& cam, const char* what) {
    if (changes) {
      resting = true;
      for (int i = 0; i < 60; ++i) step(cam, false);
      resting = false;
      for (const size_t i : g_seen)
        EXPECT(g_loads[i].born >= g_last[g_loads[i].key], "%s, %s: %s is drawn as it was before change %d", name, what, g_loads[i].name.c_str(), g_last[g_loads[i].key]);
    }
    // a picture never coarser than the screen; the level's own pixels at a player's zoom
    EXPECT(coarse * cam.zoom <= 1.0 + 1e-6 || coarse == 1, "%s, %s: %g level px a texel at zoom %g", name, what, coarse, cam.zoom);
  };
  const double mx = g_level_w / 2.0, my = g_level_h / 2.0, px = g_level_w * 0.2, py = g_level_h * 0.8;
  g_rng.seed(w * 7 + h);
  g_load_extra = wild ? 25 : 0;
  CameraAt cam = look(whole, mx, my);
  for (int i = 0; i < (wild ? 400 : 60); ++i) step(cam, i < (wild ? 40 : 8));  // (a stage starts with nothing loaded)
  EXPECT(!holes, "%s: the whole-stage view has holes", name);
  settled(cam, "the whole stage");
  auto chance = [&] { return (g_rng() % 10000) / 10000.0; };
  for (int i = 0; wild && i < 400; ++i) {
    const double zoom = std::pow(whole, chance() * 1.1), x = chance() * g_level_w, y = chance() * g_level_h;
    const double to = chance() < 0.5 ? zoom : std::pow(whole, chance()), dx = chance() * 60 - 30;
    const int frames = 1 + int(g_rng() % 40);
    for (int k = 0; k < frames; ++k)
      step(cam = look(zoom * std::pow(to / zoom, double(k) / frames), x + dx * k, y), false);
  }
  for (int round = 0; round < 2 && !wild; ++round) {
    const int frames = round ? 6 : 40;  // (a slow and a fast zoom)
    for (int i = 1; i <= frames; ++i) step(cam = look(whole * std::pow(1.0 / whole, double(i) / frames), px, py), false);
    for (int i = 0; i < 30; ++i) step(cam, false);
    settled(cam, "a player's view");
    for (int i = 1; i <= 60; ++i) step(cam = look(1.0, px + i * 24, py), false);
    for (int i = 0; i < 20; ++i) step(cam, false);
    settled(cam, "after a walk");
    for (int i = 1; i <= frames; ++i) step(cam = look(std::pow(whole, double(i) / frames), px + 1440, py), false);
    for (int i = 0; i < 60; ++i) step(cam, false);
    settled(cam, "the whole stage again");
  }
  EXPECT(!holes, "%s: %d draws with holes in the view, the first in frame %d", name, holes, first_hole);
  std::printf("%s: zoom %.3f, %zu pages loaded, %zu at once at most\n", name, whole, g_loads.size(), g_live_peak);
  EXPECT(g_live_peak <= tmap::kResident, "%s: the pages' memory", name);
  for (auto& l : g_loads) l.left = 0, tmap::S32(b, kRecords + l.record * 52 + 24, 5);
  PPCContext c = gen_harness::NewContext(kStack);
  tmap::End(c, b, kMgr);
  EXPECT(g_live == 0 && g_nodes.empty(), "%s: the stage's end frees every page and mesh (%zu, %zu left)", name, g_live,
         g_nodes.size());
}
}  // namespace

// slot 5's request -> the host's drive, and the page's path as the game asks for it (never "game:", which the game's file
// manager doesn't know: B-fork-tilemap-game-drive)
void TestPagePaths() {
  std::string stem, stage, drive;
  EXPECT(tmap::SplitBgPath("data/arc/stage12_00_bg.arc", &stem, &stage, &drive) && drive == "game:" &&
             stem == "game:\\data\\arc\\stage12_00" && stage == "stage12_00",
         "a path without a drive is the game's own folder");
  EXPECT(tmap::GuestPagePath(drive, "p.dds") == "data/openhod_tilemap/p.dds", "its pages are asked for without a drive");
  EXPECT(tmap::SplitBgPath("DLC21:data/arc/zzoatm_bg.arc", &stem, &stage, &drive) && drive == "DLC21:",
         "a package's path keeps its drive");
  EXPECT(tmap::GuestPagePath(drive, "p.dds") == "DLC21:data/openhod_tilemap/p.dds", "and so do its pages");
}

int main() {
  TestPagePaths();
  // 352 x 200 cells: 6 x 4 pages, the last column and row cut
  auto map = std::make_shared<tmap::Map>();
  map->w = 352, map->h = 200;
  g_level_w = map->WidthPx(), g_level_h = map->HeightPx();
  EXPECT(map->PagesX() == 6 && map->PagesY() == 4 && g_level_h % tmap::kPagePx != 0, "the level's pages");

  const CameraAt cams[] = {{1.0f, 1280, 720}, {1.0f, 1720, 720}, {0.5f, 1280, 720}, {2.0f, 1280, 720}, {0.625f, 1920, 1080}};
  for (const CameraAt& first : cams)
    for (const CameraAt& later : cams) {
      gen_harness::GuestMem mem;
      SetUp(mem);
      u8* b = mem.base();

      for (int tiles = 0; tiles < 2; ++tiles) {
        // the original first, then the port with the pages: the same frames
        static World want[2][2];  // [slot][frame]
        tmap::g_stage = tmap::Stage{};
        tmap::g_stage.key = kEntries + 5 * 64, tmap::g_stage.key_id = kWholeId, tmap::g_stage.on = tiles != 0;
        for (auto& l : tmap::g_stage.layers) {
          l.map = map;
          for (u32 r = 0; r < map->PagesY(); ++r)
            for (u32 c = 0; c < map->PagesX(); ++c) {
              l.pages[{0, c, r}].tex = PageTexture(c, r);
              tmap::S32(b, PageTexture(c, r) + 4, 1);
            }
        }
        for (u32 slot = tmap::kSlotBg; slot <= tmap::kSlotFg; ++slot) {
          for (u32 a = 160; a < 176; a += 4) tmap::S32(b, kMgr + a, 0);  // (the original's meshes: none yet)
          for (int frame = 0; frame < 2; ++frame) {
            Set(b, frame ? later : first);
            World& w = want[slot - tmap::kSlotBg][frame];
            const char* what = frame ? "a later frame" : "the frame that builds it";
            // (the game's calls: bg on list 2, fg on lists 2 and 5)
            const u32 list = frame && slot == tmap::kSlotFg ? 5 : 2;
            if (!tiles) {
              Draw(b, gen_sub_82593788, slot, list);
              // the 1 x 1 variant and the 64 x 64 one are two meshes: a change of variant builds the other
              w = Original(b, slot, list, what);
              EXPECT(std::abs(w.y0 - (frame ? later : first).h * 0.5 / (frame ? later : first).zoom) < 1, "half the view above");
            } else {
              Draw(b, port_layer_draw, slot, list);
              const Seen seen = Pages(b, slot, list, w, frame ? later : first, what);
              EXPECT(seen.full && seen.meshes, "%s slot %u: a hole in the view", what, slot);
            }
          }
        }
      }
      tmap::g_stage = tmap::Stage{};
      if (g_fail) return std::printf("test_tilemap_draw: %d FAILED\n", g_fail), 1;
    }

  // the levels the editor and the reader allow, at the window shapes of widescreen.h
  Play(352, 352, 1280, 720);
  Play(512, 512, 1920, 1080);
  Play(512, 257, 3840, 1080);
  Play(60, 2000, 1280, 720);
  Play(tmap::kMaxCells, tmap::kMaxCells, 1280, 720);
  Play(352, 352, 1920, 1080, true);
  Play(512, 512, 1280, 720, true);
  Play(1500, 900, 1280, 720, true);
  Play(60, 40, 1280, 720, false, true);
  Play(270, 152, 1920, 1080, false, true);
  Play(600, 300, 1280, 720, false, true);
  Play(2048, 512, 1920, 1080, false, true);
  if (g_fail) return std::printf("test_tilemap_draw: %d FAILED\n", g_fail), 1;
  std::printf("test_tilemap_draw: all passed\n");
  return 0;
}
