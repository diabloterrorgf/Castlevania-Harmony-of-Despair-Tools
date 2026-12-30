// Tests of the overlay layer's present-time copy (ovl_d3d12.h; B-api-screen-text-zoom, 2026-12-12) on a WARP D3D12
// device and a hidden window: the factory made through the wrapped CreateDXGIFactory2, the swap chain through the
// patched CreateSwapChainForHwnd (the hook sees the queue), Present and Present1 through the patched vtable; the back
// buffer read back after each Present and the panel's pixels checked (place, whole-number scale, colours); nothing
// drawn when the source says no; a D3D11-style device (not a queue) left alone.
// Build: build_ovl.cmd; run from tools\hodproxy\tests\harness.
#include <cstdio>
#include <cmath>
#include <cstdlib>
#include <vector>
#include "../../ovl_d3d12.h"

static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static void* g_p0;
static void* g_p1;
static void* g_p2;
static bool g_show = true;
static int g_source_calls;
static bool source(ovl::Text* t) {
  g_source_calls++;
  if (!g_show) return false;
  memset(t, 0, sizeof *t);
  snprintf(t->line[0], sizeof t->line[0], "LUA");
  t->color[0] = 0xFFFF5050u;
  snprintf(t->line[1], sizeof t->line[1], "T");
  t->color[1] = 0xFFFFFFFFu;
  t->n = 2;
  return true;
}
static void logline(const char* fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  printf("  log: ");
  vprintf(fmt, ap);
  printf("\n");
  va_end(ap);
}

struct Gpu {
  ID3D12Device* dev;
  ID3D12CommandQueue* q;
  ID3D12CommandAllocator* alloc;
  ID3D12GraphicsCommandList* list;
  ID3D12Fence* fence;
  uint64_t fv;
  HANDLE ev;
};
static void gpu_wait(Gpu& g) {
  g.q->Signal(g.fence, ++g.fv);
  g.fence->SetEventOnCompletion(g.fv, g.ev);
  WaitForSingleObject(g.ev, 5000);
}
// Back buffer i of sc into a CPU image (BGRA8: one u32 a pixel), via a readback buffer
static std::vector<uint32_t> read_back(Gpu& g, IDXGISwapChain3* sc, UINT i, int* w, int* h) {
  std::vector<uint32_t> out;
  ID3D12Resource* bb = nullptr;
  if (FAILED(sc->GetBuffer(i, __uuidof(ID3D12Resource), (void**)&bb))) return out;
  D3D12_RESOURCE_DESC bd = bb->GetDesc();
  D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp;
  UINT64 total = 0;
  g.dev->GetCopyableFootprints(&bd, 0, 1, 0, &fp, nullptr, nullptr, &total);
  D3D12_HEAP_PROPERTIES hp = {};
  hp.Type = D3D12_HEAP_TYPE_READBACK;
  D3D12_RESOURCE_DESC rd = {};
  rd.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
  rd.Width = total, rd.Height = 1, rd.DepthOrArraySize = 1, rd.MipLevels = 1, rd.SampleDesc.Count = 1;
  rd.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
  ID3D12Resource* rb = nullptr;
  if (FAILED(g.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &rd, D3D12_RESOURCE_STATE_COPY_DEST, nullptr,
                                            __uuidof(ID3D12Resource), (void**)&rb))) {
    bb->Release();
    return out;
  }
  g.alloc->Reset();
  g.list->Reset(g.alloc, nullptr);
  ovl::barrier(g.list, bb, D3D12_RESOURCE_STATE_PRESENT, D3D12_RESOURCE_STATE_COPY_SOURCE);
  D3D12_TEXTURE_COPY_LOCATION src = {}, dst = {};
  src.pResource = bb, src.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX, src.SubresourceIndex = 0;
  dst.pResource = rb, dst.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT, dst.PlacedFootprint = fp;
  g.list->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
  ovl::barrier(g.list, bb, D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_PRESENT);
  g.list->Close();
  ID3D12CommandList* l[1] = {g.list};
  g.q->ExecuteCommandLists(1, l);
  gpu_wait(g);
  uint8_t* map = nullptr;
  if (SUCCEEDED(rb->Map(0, nullptr, (void**)&map))) {
    *w = (int)bd.Width, *h = (int)bd.Height;
    out.resize((size_t)bd.Width * bd.Height);
    for (UINT y = 0; y < bd.Height; y++) memcpy(&out[(size_t)y * bd.Width], map + fp.Offset + (size_t)y * fp.Footprint.RowPitch, bd.Width * 4);
    rb->Unmap(0, nullptr);
  }
  rb->Release();
  bb->Release();
  return out;
}
// Fill back buffer i with a known colour (a copy from an upload buffer)
static void fill(Gpu& g, IDXGISwapChain3* sc, UINT i, uint32_t argb) {
  ID3D12Resource* bb = nullptr;
  if (FAILED(sc->GetBuffer(i, __uuidof(ID3D12Resource), (void**)&bb))) return;
  D3D12_RESOURCE_DESC bd = bb->GetDesc();
  D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp;
  UINT64 total = 0;
  g.dev->GetCopyableFootprints(&bd, 0, 1, 0, &fp, nullptr, nullptr, &total);
  D3D12_HEAP_PROPERTIES hp = {};
  hp.Type = D3D12_HEAP_TYPE_UPLOAD;
  D3D12_RESOURCE_DESC rd = {};
  rd.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
  rd.Width = total, rd.Height = 1, rd.DepthOrArraySize = 1, rd.MipLevels = 1, rd.SampleDesc.Count = 1;
  rd.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
  ID3D12Resource* up = nullptr;
  g.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &rd, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr,
                                 __uuidof(ID3D12Resource), (void**)&up);
  uint8_t* map = nullptr;
  up->Map(0, nullptr, (void**)&map);
  for (UINT y = 0; y < bd.Height; y++) {
    uint32_t* row = (uint32_t*)(map + fp.Offset + (size_t)y * fp.Footprint.RowPitch);
    for (UINT x = 0; x < bd.Width; x++) row[x] = argb;
  }
  up->Unmap(0, nullptr);
  g.alloc->Reset();
  g.list->Reset(g.alloc, nullptr);
  ovl::barrier(g.list, bb, D3D12_RESOURCE_STATE_PRESENT, D3D12_RESOURCE_STATE_COPY_DEST);
  D3D12_TEXTURE_COPY_LOCATION src = {}, dst = {};
  src.pResource = up, src.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT, src.PlacedFootprint = fp;
  dst.pResource = bb, dst.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX, dst.SubresourceIndex = 0;
  g.list->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
  ovl::barrier(g.list, bb, D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PRESENT);
  g.list->Close();
  ID3D12CommandList* l[1] = {g.list};
  g.q->ExecuteCommandLists(1, l);
  gpu_wait(g);
  up->Release();
  bb->Release();
}

// The panel in image img (w x h): its expected pixels at the layout ovl_raster gives for this size
static bool panel_ok(const std::vector<uint32_t>& img, int w, int h, const char* what) {
  ovl::Text t;
  source(&t);
  ovl::Layout L;
  if (!ovl::layout(t, w, h, &L)) return false;
  std::vector<uint8_t> ref((size_t)L.w * 4 * L.h);
  ovl::raster(t, L, ovl::FMT_BGRA8, ref.data(), (uint32_t)L.w * 4);
  int bad = 0;
  for (int y = 0; y < L.h; y++)
    for (int x = 0; x < L.w; x++)
      if (img[(size_t)(L.y + y) * w + L.x + x] != ((uint32_t*)ref.data())[(size_t)y * L.w + x]) bad++;
  // just outside: the fill colour
  bool outside = img[(size_t)L.y * w + L.x - 1] == 0xFF2040A0u && img[(size_t)(L.y + L.h) * w + L.x] == 0xFF2040A0u &&
                 img[(size_t)L.y * w + L.x + L.w] == 0xFF2040A0u;
  if (bad || !outside) printf("  %s: %d pixels differ, outside %s (scale %d at %d,%d %dx%d)\n", what, bad,
                              outside ? "ok" : "touched", L.s, L.x, L.y, L.w, L.h);
  return !bad && outside;
}

static bool run_size(Gpu& g, IDXGIFactory2* f, HWND wnd, int w, int h) {
  DXGI_SWAP_CHAIN_DESC1 d = {};
  d.Width = (UINT)w, d.Height = (UINT)h, d.Format = DXGI_FORMAT_B8G8R8A8_UNORM, d.SampleDesc.Count = 1;
  d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT, d.BufferCount = 2;
  d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;   // (contents kept after Present: read back)
  IDXGISwapChain1* sc1 = nullptr;
  int before = ovl::g_hooked_chains.load();
  HRESULT hr = f->CreateSwapChainForHwnd(g.q, wnd, &d, nullptr, nullptr, &sc1);
  char what[96];
  snprintf(what, sizeof what, "%dx%d: swap chain made through the hook, its queue seen", w, h);
  CHECK(SUCCEEDED(hr) && sc1 && ovl::g_hooked_chains.load() == before + 1, what);
  if (!sc1) return false;
  IDXGISwapChain3* sc = nullptr;
  sc1->QueryInterface(__uuidof(IDXGISwapChain3), (void**)&sc);
  void** vt = *(void***)sc;
  snprintf(what, sizeof what, "%dx%d: Present / Present1 slots patched", w, h);
  CHECK(vt[ovl::kSlotPresent] == (void*)&ovl::hk_present && vt[ovl::kSlotPresent1] == (void*)&ovl::hk_present1, what);
  // Present (slot 8)
  UINT i = sc->GetCurrentBackBufferIndex();
  fill(g, sc, i, 0xFF2040A0u);
  int was = ovl::g_composed.load();
  g_show = true;
  hr = sc->Present(0, 0);
  gpu_wait(g);
  int iw = 0, ih = 0;
  std::vector<uint32_t> img = read_back(g, sc, i, &iw, &ih);
  snprintf(what, sizeof what, "%dx%d: Present composed once, S_OK", w, h);
  CHECK(SUCCEEDED(hr) && ovl::g_composed.load() == was + 1, what);
  snprintf(what, sizeof what, "%dx%d Present: the panel's pixels exact (whole-number scale)", w, h);
  CHECK(iw == w && ih == h && panel_ok(img, w, h, what), what);
  // Present1 (slot 22)
  i = sc->GetCurrentBackBufferIndex();
  fill(g, sc, i, 0xFF2040A0u);
  DXGI_PRESENT_PARAMETERS pp = {};
  was = ovl::g_composed.load();
  hr = sc->Present1(0, 0, &pp);
  gpu_wait(g);
  img = read_back(g, sc, i, &iw, &ih);
  snprintf(what, sizeof what, "%dx%d Present1: composed once, the panel's pixels exact", w, h);
  CHECK(SUCCEEDED(hr) && ovl::g_composed.load() == was + 1 && panel_ok(img, w, h, what), what);
  // the source says no: nothing drawn
  i = sc->GetCurrentBackBufferIndex();
  fill(g, sc, i, 0xFF2040A0u);
  g_show = false;
  was = ovl::g_composed.load();
  int calls = g_source_calls;
  hr = sc->Present(0, 0);
  gpu_wait(g);
  img = read_back(g, sc, i, &iw, &ih);
  bool clean = !img.empty();
  for (uint32_t p : img) clean = clean && p == 0xFF2040A0u;
  snprintf(what, sizeof what, "%dx%d: closed panel: asked once, nothing drawn", w, h);
  CHECK(SUCCEEDED(hr) && ovl::g_composed.load() == was && g_source_calls == calls + 1 && clean, what);
  // ResizeBuffers works (no references kept to the back buffers), and the next Present draws at the new size
  g_show = true;
  hr = sc->ResizeBuffers(2, (UINT)(w / 2), (UINT)(h / 2), DXGI_FORMAT_B8G8R8A8_UNORM, 0);
  snprintf(what, sizeof what, "%dx%d: ResizeBuffers after composes: S_OK", w, h);
  CHECK(SUCCEEDED(hr), what);
  i = sc->GetCurrentBackBufferIndex();
  fill(g, sc, i, 0xFF2040A0u);
  hr = sc->Present(0, 0);
  gpu_wait(g);
  img = read_back(g, sc, i, &iw, &ih);
  snprintf(what, sizeof what, "%dx%d -> %dx%d: drawn at the new size", w, h, w / 2, h / 2);
  CHECK(SUCCEEDED(hr) && iw == w / 2 && panel_ok(img, w / 2, h / 2, what), what);
  gpu_wait(g);
  sc->Release();
  sc1->Release();
  return true;
}

// ---- the script layer (ovl_list.h through ovl_d3d12.h's draw): quads, texts, the camera, the panel on top, a stale list
static uint32_t g_frame = 100;
static void list_clear() {
  g_frame += 5;
  ovl::publish(g_frame);   // (a frame without a list, 5 later: the old list goes)
}
static void list_set(const std::vector<ovl::LQuad>& q, const std::vector<ovl::LText>& t) {
  g_frame++;
  if (!q.empty()) ovl::add_quads(g_frame, q.data(), (int)q.size());
  for (const ovl::LText& x : t) ovl::add_text(g_frame, x);
  ovl::publish(g_frame);
}
static ovl::LQuad mkq(bool screen, float x0, float y0, float x1, float y1, uint32_t col) {
  ovl::LQuad q = {};
  q.x[0] = x0, q.y[0] = y0, q.x[1] = x1, q.y[1] = y0, q.x[2] = x1, q.y[2] = y1, q.x[3] = x0, q.y[3] = y1;
  q.col = col, q.screen = screen ? 1 : 0;
  return q;
}
static ovl::LText mkt(bool screen, float x, float y, float size, const char* s, uint32_t col, int style, int ring) {
  ovl::LText t = {};
  t.x = x, t.y = y, t.size = size, t.col = col, t.style = (uint8_t)style, t.ring = (uint8_t)ring, t.screen = screen ? 1 : 0;
  t.n = (uint8_t)strlen(s);
  memcpy(t.s, s, t.n);
  return t;
}
static bool near_px(uint32_t a, uint32_t b, int tol) {
  for (int sh = 0; sh <= 16; sh += 8)
    if (std::abs((int)((a >> sh) & 0xFF) - (int)((b >> sh) & 0xFF)) > tol) return false;
  return true;
}
static std::vector<uint32_t> present_fill(Gpu& g, IDXGISwapChain3* sc, uint32_t bg, int* w, int* h) {
  UINT i = sc->GetCurrentBackBufferIndex();
  fill(g, sc, i, bg);
  sc->Present(0, 0);
  gpu_wait(g);
  return read_back(g, sc, i, w, h);
}
static bool g_cam_ok = true;
static ovl::Cam g_cam_val = {2.0, 10.0, 20.0, 5.0, 7.0, 1280.0, 720.0, true};
static bool cam_src(ovl::Cam* c) {
  if (!g_cam_ok) return false;
  *c = g_cam_val;
  return true;
}

static void run_layer(Gpu& g, IDXGIFactory2* f, HWND wnd, int w, int h) {
  DXGI_SWAP_CHAIN_DESC1 d = {};
  d.Width = (UINT)w, d.Height = (UINT)h, d.Format = DXGI_FORMAT_B8G8R8A8_UNORM, d.SampleDesc.Count = 1;
  d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT, d.BufferCount = 2, d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;
  IDXGISwapChain1* sc1 = nullptr;
  f->CreateSwapChainForHwnd(g.q, wnd, &d, nullptr, nullptr, &sc1);
  char what[128];
  if (!sc1) {
    CHECK(false, "layer: swap chain made");
    return;
  }
  IDXGISwapChain3* sc = nullptr;
  sc1->QueryInterface(__uuidof(IDXGISwapChain3), (void**)&sc);
  const uint32_t bg = 0xFF2040A0u;
  const double k = w / 1280.0;
  int iw = 0, ih = 0;
  auto at = [&](const std::vector<uint32_t>& im, double x, double y) { return im[(size_t)std::floor(y) * w + (size_t)std::floor(x)]; };
  int bad = 0;
  ovl::set_styles("panel=5x7@100;collision=5x7@100", &bad);
  g_show = false;   // (the panel's source says no: only the layer)
  ovl::g_cam_source.store(&cam_src);
  g_cam_ok = true;

  // 1. an opaque screen quad: exact colour inside, the clear colour outside
  int drawn = ovl::g_drawn.load(), comp = ovl::g_composed.load();
  list_set({mkq(true, 100, 100, 300, 200, 0xFF00FF00u)}, {});
  std::vector<uint32_t> im = present_fill(g, sc, bg, &iw, &ih);
  snprintf(what, sizeof what, "layer %dx%d: opaque screen quad: composed and drawn once", w, h);
  CHECK(iw == w && ih == h && ovl::g_composed.load() == comp + 1 && ovl::g_drawn.load() == drawn + 1, what);
  snprintf(what, sizeof what, "layer %dx%d: opaque screen quad: exact colour inside (centre, near both corners)", w, h);
  CHECK(!im.empty() && at(im, 200 * k, 150 * k) == 0xFF00FF00u && at(im, 100 * k + 1, 100 * k + 1) == 0xFF00FF00u &&
            at(im, 300 * k - 2, 200 * k - 2) == 0xFF00FF00u,
        what);
  snprintf(what, sizeof what, "layer %dx%d: opaque screen quad: the clear colour just outside, and far away", w, h);
  CHECK(!im.empty() && at(im, 100 * k - 2, 150 * k) == bg && at(im, 300 * k + 2, 150 * k) == bg && at(im, 200 * k, 100 * k - 2) == bg &&
            at(im, 200 * k, 200 * k + 2) == bg && at(im, 5, 5) == bg && at(im, w - 5, h - 5) == bg,
        what);

  // 2. a half-alpha quad over the clear colour (the next frame's list replaces the first: the green is gone)
  list_set({mkq(true, 100, 100, 300, 200, 0x80FF0000u)}, {});
  im = present_fill(g, sc, bg, &iw, &ih);
  {
    double a = 128 / 255.0;
    int er = (int)std::lround(255 * a + 0x20 * (1 - a)), eg = (int)std::lround(0x40 * (1 - a)), eb = (int)std::lround(0xA0 * (1 - a));
    uint32_t want = 0xFF000000u | (er << 16) | (eg << 8) | eb;
    uint32_t got = im.empty() ? 0 : at(im, 200 * k, 150 * k);
    snprintf(what, sizeof what, "layer %dx%d: half-alpha quad blends over the clear colour (got %08X want %08X)", w, h, got, want);
    CHECK(near_px(got, want, 2), what);
  }
  // 3. a world quad through the camera source (zoom 2, scroll 10/20, shake 5/7) lands where to_bb says
  list_set({mkq(false, 100, 100, 110, 110, 0xFFFF0000u)}, {});
  im = present_fill(g, sc, bg, &iw, &ih);
  {
    double cx, cy, ox, oy, ex, ey;
    ovl::Cam c = g_cam_val;
    bool ok = ovl::to_bb(false, 105, 105, &c, w, h, &cx, &cy) && ovl::to_bb(false, 95, 105, &c, w, h, &ox, &oy) &&
              ovl::to_bb(false, 125, 105, &c, w, h, &ex, &ey);
    snprintf(what, sizeof what, "layer %dx%d: world quad through the camera source: its pixel colour at to_bb's centre", w, h);
    CHECK(ok && !im.empty() && at(im, cx, cy) == 0xFFFF0000u, what);
    snprintf(what, sizeof what, "layer %dx%d: world quad: the clear colour left and right of it", w, h);
    CHECK(ok && !im.empty() && at(im, ox, oy) == bg && at(im, ex, ey) == bg, what);
    // (hand-computed for 1280x720: x 195..215, y 227..247)
    if (w == 1280) CHECK(!im.empty() && at(im, 197, 230) == 0xFFFF0000u && at(im, 213, 245) == 0xFFFF0000u && at(im, 192, 230) == bg &&
                             at(im, 218, 230) == bg && at(im, 205, 222) == bg && at(im, 205, 250) == bg,
                         "layer 1280x720: world quad at x 195..215, y 227..247");
  }
  // 3b. no camera: a world quad is left out, a screen one still drawn
  g_cam_ok = false;
  list_set({mkq(false, 100, 100, 110, 110, 0xFFFF0000u), mkq(true, 600, 600, 640, 640, 0xFF00FF00u)}, {});
  im = present_fill(g, sc, bg, &iw, &ih);
  snprintf(what, sizeof what, "layer %dx%d: no camera: the world quad is not drawn, the screen quad is", w, h);
  CHECK(!im.empty() && at(im, 205 * k, 237 * k) == bg && at(im, 620 * k, 620 * k) == 0xFF00FF00u, what);
  g_cam_ok = true;

  // 4. texts: 5x7 size 1, in the panel and collision styles, with and without the ring
  {
    const ovl::Style* st = ovl::styles();
    double dev = ovl::dev_scale(1, 100, h);
    int px = ovl::font_px(ovl::FK_5X7, dev);
    (void)st;
    const uint32_t yel = 0xFFFFFF00u;
    list_set({}, {mkt(true, 200, 300, 1, "T", yel, ovl::ST_COLLISION, 0), mkt(true, 400, 300, 1, "T", 0xFF00FFFFu, ovl::ST_PANEL, 0),
                  mkt(true, 600, 300, 1, "T", yel, ovl::ST_COLLISION, 1)});
    im = present_fill(g, sc, bg, &iw, &ih);
    double xs[3] = {200, 400, 600};
    bool lit = !im.empty(), unlit = !im.empty(), ring_ok = !im.empty();
    for (int i = 0; i < 3 && !im.empty(); i++) {
      int x0 = (int)std::floor(xs[i] * k + 0.5), y0 = (int)std::floor(300 * k + 0.5);
      uint32_t col = i == 1 ? 0xFF00FFFFu : yel;
      // T: top bar all 5 columns, then the stem in column 2
      lit = lit && im[(size_t)y0 * w + x0] == col && im[(size_t)y0 * w + x0 + 5 * px - 1] == col &&
            im[(size_t)(y0 + 6 * px + px - 1) * w + x0 + 2 * px] == col && im[(size_t)(y0 + 3 * px) * w + x0 + 2 * px + px - 1] == col;
      unlit = unlit && (i == 2 ? true : im[(size_t)(y0 + 3 * px) * w + x0] == bg && im[(size_t)y0 * w + x0 + 5 * px + 1] == bg &&
                                            im[(size_t)(y0 - 1) * w + x0] == bg);
      if (i == 2) ring_ok = near_px(im[(size_t)(y0 - 1) * w + x0 - 1], 0xFF000000u, 2) && near_px(im[(size_t)(y0 + 3 * px) * w + x0 + px], 0xFF000000u, 2) &&
                            im[(size_t)y0 * w + x0] == yel;
    }
    snprintf(what, sizeof what, "layer %dx%d: 5x7 texts (collision, panel styles) light the T's pixels (px %d)", w, h, px);
    CHECK(lit, what);
    snprintf(what, sizeof what, "layer %dx%d: 5x7 texts: pixels beside the T's strokes stay the clear colour", w, h);
    CHECK(unlit, what);
    snprintf(what, sizeof what, "layer %dx%d: 5x7 text with ring: black ring beside the letter, letter on top", w, h);
    CHECK(ring_ok, what);
  }
  // 4b. a text with a world position through the camera, and a half-alpha text colour
  {
    double cx, cy;
    ovl::to_bb(false, 300, 200, &g_cam_val, w, h, &cx, &cy);
    list_set({}, {mkt(false, 300, 200, 1, "T", 0xFFFFFFFFu, ovl::ST_PANEL, 0)});
    im = present_fill(g, sc, bg, &iw, &ih);
    int x0 = (int)std::floor(cx + 0.5), y0 = (int)std::floor(cy + 0.5);
    snprintf(what, sizeof what, "layer %dx%d: world text placed by the camera", w, h);
    CHECK(!im.empty() && im[(size_t)y0 * w + x0] == 0xFFFFFFFFu && im[(size_t)y0 * w + x0 - 1] == bg, what);
  }

  // 5. the panel is drawn over the layer: where they overlap the panel's pixels win
  g_show = true;
  list_set({mkq(true, 0, 0, 1280, 720, 0xFF00FF00u)}, {});
  im = present_fill(g, sc, bg, &iw, &ih);
  {
    ovl::Text t;
    source(&t);
    ovl::Layout L;
    bool have = ovl::layout(t, w, h, &L);
    std::vector<uint8_t> ref((size_t)L.w * 4 * L.h);
    if (have) ovl::raster(t, L, ovl::FMT_BGRA8, ref.data(), (uint32_t)L.w * 4);
    int diff = 0;
    for (int y = 0; have && !im.empty() && y < L.h; y++)
      for (int x = 0; x < L.w; x++)
        if (im[(size_t)(L.y + y) * w + L.x + x] != ((uint32_t*)ref.data())[(size_t)y * L.w + x]) diff++;
    snprintf(what, sizeof what, "layer %dx%d: panel over a full-screen layer quad: panel pixels exact (%d differ)", w, h, diff);
    CHECK(have && !im.empty() && diff == 0, what);
    snprintf(what, sizeof what, "layer %dx%d: panel over the layer: the layer's colour all around it", w, h);
    CHECK(!im.empty() && at(im, L.x - 2, L.y + 2) == 0xFF00FF00u && at(im, L.x + L.w + 0, L.y + 2) == 0xFF00FF00u && at(im, 5, 5) == 0xFF00FF00u &&
              at(im, L.x + 2, L.y + L.h + 1) == 0xFF00FF00u,
          what);
  }
  // 5b. a screen quad where the panel goes (the Hitbox overlay's legend, user 2026-12-12: "move the probe overlay to
  //     the left of the legend"): the panel moves left of it, the quad all seen; the panel's pixels exact there
  auto panel_at = [&](const std::vector<uint32_t>& img, const ovl::Text& t, const ovl::Layout& P) {
    std::vector<uint8_t> ref((size_t)P.w * 4 * P.h);
    ovl::raster(t, P, ovl::FMT_BGRA8, ref.data(), (uint32_t)P.w * 4);
    int diff = 0;
    for (int y = 0; !img.empty() && y < P.h; y++)
      for (int x = 0; x < P.w; x++)
        if (img[(size_t)(P.y + y) * w + P.x + x] != ((uint32_t*)ref.data())[(size_t)y * P.w + x]) diff++;
    return img.empty() ? -1 : diff;
  };
  list_set({mkq(true, 820, 6, 1280, 110, 0xFFFF0000u)}, {});
  im = present_fill(g, sc, bg, &iw, &ih);
  {
    ovl::Text t;
    source(&t);
    ovl::Layout L0, L;
    int qr = (int)std::floor(820.0 * w / 1280), qb = (int)std::ceil(110.0 * h / 720);
    bool have = ovl::layout(t, w, h, &L0) && ovl::layout(t, w, h, &L, nullptr, 0, qr - 2 * L0.s);
    ovl::List* lp = new ovl::List();
    bh::array_room(lp->q, lp->qcap, 2);
    lp->nq = 1, lp->q[0] = mkq(true, 820, 6, 1280, 110, 0xFFFF0000u);
    snprintf(what, sizeof what, "layer %dx%d: panel_left: the panel's right edge a gap left of the quad (%d)", w, h, qr);
    CHECK(have && L0.y < qb && ovl::panel_left(*lp, nullptr, w, h, L0) == qr - 2 * L0.s && L.x + L.w == qr - 2 * L0.s && L.y == L0.y, what);
    snprintf(what, sizeof what, "layer %dx%d: panel_below: the panel's top a gap under the quad's bottom (%d)", w, h, qb);
    CHECK(ovl::panel_below(*lp, nullptr, w, h, L0) == qb + 2 * L0.s, what);
    lp->q[0] = mkq(true, 0, 0, 1280, 720, 0xFFFF0000u);
    snprintf(what, sizeof what, "layer %dx%d: a full-screen quad doesn't move it", w, h);
    CHECK(ovl::panel_left(*lp, nullptr, w, h, L0) == 0 && ovl::panel_below(*lp, nullptr, w, h, L0) == 0, what);
    lp->q[0] = mkq(true, 300, 6, 1280, 400, 0xFFFF0000u);   // (a big legend: over half the buffer both ways)
    snprintf(what, sizeof what, "layer %dx%d: a big legend quad (77%% x 55%%) still moves it", w, h);
    CHECK(ovl::panel_left(*lp, nullptr, w, h, L0) == (int)std::floor(300.0 * w / 1280) - 2 * L0.s &&
              ovl::panel_below(*lp, nullptr, w, h, L0) == (int)std::ceil(400.0 * h / 720) + 2 * L0.s, what);
    lp->q[0] = mkq(true, 100, 6, 300, 110, 0xFFFF0000u);
    snprintf(what, sizeof what, "layer %dx%d: a quad beside it doesn't move it", w, h);
    CHECK(ovl::panel_left(*lp, nullptr, w, h, L0) == 0 && ovl::panel_below(*lp, nullptr, w, h, L0) == 0, what);
    lp->nq = 2, lp->q[0] = mkq(true, 820, 6, 1280, 110, 0xFFFF0000u), lp->q[1] = mkq(true, 700, 50, 810, 100, 0xFFFF0000u);
    snprintf(what, sizeof what, "layer %dx%d: panel_left: moved again left of a second quad it then covers", w, h);
    CHECK(ovl::panel_left(*lp, nullptr, w, h, L0) == (int)std::floor(700.0 * w / 1280) - 2 * L0.s, what);
    lp->q[1] = mkq(true, 1100, 120, 1270, 200, 0xFFFF0000u);
    snprintf(what, sizeof what, "layer %dx%d: panel_below: moved again below a second quad it then covers", w, h);
    CHECK(ovl::panel_below(*lp, nullptr, w, h, L0) == (int)std::ceil(200.0 * h / 720) + 2 * L0.s, what);
    lp->nq = 1, lp->q[0] = mkq(true, 0, 6, 1280, 110, 0xFFFF0000u);
    snprintf(what, sizeof what, "layer %dx%d: panel_left: a quad the buffer's whole width: no room (-1)", w, h);
    CHECK(ovl::panel_left(*lp, nullptr, w, h, L0) == -1, what);
    delete lp;
    int diff = have ? panel_at(im, t, L) : -1;
    snprintf(what, sizeof what, "layer %dx%d: panel moved left of a screen quad: drawn there exactly (%d differ), the quad whole", w, h, diff);
    CHECK(have && diff == 0 && at(im, (int)(1150.0 * w / 1280), L0.y + 2) == 0xFFFF0000u &&
              at(im, qr + 1, qb - 2) == 0xFFFF0000u && at(im, (int)(1275.0 * w / 1280), qb - 2) == 0xFFFF0000u,
          what);
  }
  // 5d. a legend so wide the panel left of it reaches the game's HUD (top left, to 364 x 128 of the 1280x720 view):
  //     still left of the legend, its top under the HUD
  list_set({mkq(true, 380, 6, 1280, 300, 0xFFFF0000u)}, {});
  im = present_fill(g, sc, bg, &iw, &ih);
  {
    ovl::Text t;
    source(&t);
    ovl::Layout L0, L;
    int qr = (int)std::floor(380.0 * w / 1280), hb = (int)std::ceil(128.0 * h / 720);
    bool have = ovl::layout(t, w, h, &L0) && ovl::layout(t, w, h, &L, nullptr, hb + 2 * L0.s, qr - 2 * L0.s);
    int diff = have ? panel_at(im, t, L) : -1;
    snprintf(what, sizeof what, "layer %dx%d: panel left of a wide legend, under the HUD (top %d): exact (%d differ)", w, h, L.y, diff);
    CHECK(have && L.x < (int)std::ceil(364.0 * w / 1280) && L.y == hb + 2 * L0.s && diff == 0, what);
  }
  // 5c. no room on the left (a quad the buffer's whole width): the panel goes below it instead
  list_set({mkq(true, 0, 6, 1280, 110, 0xFFFF0000u)}, {});
  im = present_fill(g, sc, bg, &iw, &ih);
  {
    ovl::Text t;
    source(&t);
    ovl::Layout L0, L;
    int qb = (int)std::ceil(110.0 * h / 720);
    bool have = ovl::layout(t, w, h, &L0) && ovl::layout(t, w, h, &L, nullptr, qb + 2 * L0.s);
    int diff = have ? panel_at(im, t, L) : -1;
    snprintf(what, sizeof what, "layer %dx%d: no room left of a full-width quad: the panel below it, exact (%d differ)", w, h, diff);
    CHECK(have && diff == 0 && L.x == L0.x && at(im, L0.x + 2, L0.y + 2) == 0xFFFF0000u, what);
  }
  g_show = false;

  // 6. a stale list is not drawn; a fresh one is again
  list_set({mkq(true, 100, 100, 300, 200, 0xFF00FF00u)}, {});
  Sleep((DWORD)ovl::kStaleMs + 100);
  drawn = ovl::g_drawn.load();
  comp = ovl::g_composed.load();
  im = present_fill(g, sc, bg, &iw, &ih);
  bool clean = !im.empty();
  for (uint32_t p : im) clean = clean && p == bg;
  snprintf(what, sizeof what, "layer %dx%d: a list older than kStaleMs: nothing drawn, nothing composed", w, h);
  CHECK(clean && ovl::g_drawn.load() == drawn && ovl::g_composed.load() == comp, what);
  list_set({mkq(true, 100, 100, 300, 200, 0xFF00FF00u)}, {});
  im = present_fill(g, sc, bg, &iw, &ih);
  snprintf(what, sizeof what, "layer %dx%d: republished: drawn again", w, h);
  CHECK(!im.empty() && at(im, 200 * k, 150 * k) == 0xFF00FF00u, what);
  // 6b. a frame without a list far enough on: the layer is gone
  list_clear();
  drawn = ovl::g_drawn.load();
  im = present_fill(g, sc, bg, &iw, &ih);
  clean = !im.empty();
  for (uint32_t p : im) clean = clean && p == bg;
  snprintf(what, sizeof what, "layer %dx%d: an empty publish ends the layer: nothing drawn", w, h);
  CHECK(clean && ovl::g_drawn.load() == drawn, what);

  // 7. the owner draw's camera (cam_capture) wins over the source for 200 ms
  {
    ovl::Cam c = {1.0, 0, 0, 0, 0, 1280.0, 720.0, true};
    ovl::cam_capture(c);
    list_set({mkq(false, 100, 100, 110, 110, 0xFFFF0000u)}, {});
    im = present_fill(g, sc, bg, &iw, &ih);
    snprintf(what, sizeof what, "layer %dx%d: cam_capture's camera is used over the source's", w, h);
    CHECK(!im.empty() && at(im, 105 * k, 105 * k) == 0xFFFF0000u && at(im, 205 * k, 237 * k) == bg, what);
    Sleep(260);   // (its 200 ms are over: the source's camera again)
  }
  list_clear();
  gpu_wait(g);
  g_show = true;
  sc->Release();
  sc1->Release();
}

// A Windows font the PC lacks: its fallback set is found again by the px asked for (not rebuilt every text)
static void test_set_cache_fallback() {
  for (ovl::SetEntry& e : ovl::g_sets)
    if (e.used) ovl::free_set(e.gs), e.used = false;
  ovl::SetEntry* a = ovl::set_add("NoSuchFontXYZ", 20);
  CHECK(a && a->gs.kind == ovl::FK_5X7 && a->key == 20, "set cache: a missing face's fallback is keyed by the px asked for");
  CHECK(a && ovl::set_find("NoSuchFontXYZ", 20) == a, "set cache: the fallback set is found again");
  CHECK(!ovl::set_find("NoSuchFontXYZ", 30), "set cache: another px is another set");
  for (ovl::SetEntry& e : ovl::g_sets)
    if (e.used) ovl::free_set(e.gs), e.used = false;
}

// to_bb's world points in a buffer of another shape than the game's picture (game run 2026-12-12: the 16:9 picture
// letterboxed in a 1922x1112 window; stretched, the cells were drawn a tile below the floor)
static void test_to_bb_fit() {
  ovl::Cam c = {1.0, 0.0, 0.0, 0.0, 0.0, 1280.0, 720.0, true};
  double x, y;
  ovl::to_bb(false, 0, 720, &c, 1922, 1112, &x, &y);
  double k = 1922.0 / 1280, off = (1112 - 720 * k) / 2;
  CHECK(std::fabs(x) < 1e-9 && std::fabs(y - (off + 720 * k)) < 1e-9 && off > 15 && off < 16,
        "to_bb: 1280x720 picture in 1922x1112: width-fitted, bars of 15.5 above and below (bottom left at the lower bar)");
  ovl::to_bb(false, 640, 360, &c, 1922, 1112, &x, &y);
  CHECK(std::fabs(x - 961) < 1e-9 && std::fabs(y - 556) < 1e-9, "to_bb: the picture's centre at the buffer's centre");
  ovl::to_bb(false, 1280, 0, &c, 2560, 1080, &x, &y);
  CHECK(std::fabs(x - (2560 - (2560 - 1920) / 2.0)) < 1e-9 && std::fabs(y) < 1e-9, "to_bb: 2560x1080: height-fitted, centred (pillarbox)");
  c.zoom = 2, c.sx = 100, c.sy = 50, c.shx = 3, c.shy = -4;
  ovl::to_bb(false, 300, 200, &c, 1920, 1080, &x, &y);
  CHECK(std::fabs(x - (600 - 100 + 3) * 1.5) < 1e-9 && std::fabs(y - (400 + 50 - 4) * 1.5) < 1e-9, "to_bb: same shape: as before (zoom, scroll, shake, scale)");
  ovl::to_bb(true, 1280, 720, nullptr, 1922, 1112, &x, &y);
  CHECK(std::fabs(x - 1922) < 1e-9 && std::fabs(y - (off + 720 * k)) < 1e-9,
        "to_bb: no camera: screen points on the buffer's 16:9 area in the middle (B-fork-overlay-screen-ultrawide)");
  ovl::Cam cw = {1.0, 0.0, 0.0, 0.0, 0.0, 1706.0, 720.0, true};   // (a wide game picture fills a wide buffer)
  ovl::to_bb(true, 0, 0, &cw, 1706, 720, &x, &y);
  CHECK(std::fabs(x - 213) < 1e-9 && std::fabs(y) < 1e-9, "to_bb: a wide picture: screen 0, 0 at the 16:9 area's corner");
  ovl::Cam c2 = {1.0, 0.0, 0.0, 0.0, 0.0, 1280.0, 720.0, true};
  double sx0, sy0, wx0, wy0;
  ovl::to_bb(true, 0, 720, &c2, 1922, 1112, &sx0, &sy0);
  ovl::to_bb(false, 0, 720, &c2, 1922, 1112, &wx0, &wy0);
  CHECK(std::fabs(sx0 - wx0) < 1e-9 && std::fabs(sy0 - wy0) < 1e-9 && std::fabs(sy0 - (off + 720 * k)) < 1e-9,
        "to_bb: a camera: screen space a 1280x720 view of the game picture (at zoom 1, unscrolled, the same point as the world's)");
}

int main() {
  test_set_cache_fallback();
  test_to_bb_fit();
  {   // (the panel cases compare with ovl_raster's 5x7 pixels: the old default, no longer the proxy's)
    int bad = 0;
    ovl::set_styles("panel=5x7@100", &bad);
  }
  HMODULE dxgi = LoadLibraryW(L"dxgi.dll");
  HMODULE d3d12 = LoadLibraryW(L"d3d12.dll");
  if (!dxgi || !d3d12) {
    printf("ovl_d3d12: SKIPPED (no dxgi / d3d12)\n");
    return 1;
  }
  g_p0 = (void*)GetProcAddress(dxgi, "CreateDXGIFactory");
  g_p1 = (void*)GetProcAddress(dxgi, "CreateDXGIFactory1");
  g_p2 = (void*)GetProcAddress(dxgi, "CreateDXGIFactory2");
  void* real2 = g_p2;
  ovl::set_source(&source);
  ovl::wrap(&g_p0, &g_p1, &g_p2, &logline);
  CHECK(g_p2 == (void*)&ovl::wrap_factory2 && ovl::g_real_factory[2] == real2, "wrap: the pointer swapped, the real kept");
  IDXGIFactory4* f = nullptr;
  HRESULT hr = ((ovl::CreateFactory2Fn)g_p2)(0, __uuidof(IDXGIFactory4), (void**)&f);
  CHECK(SUCCEEDED(hr) && f, "factory: made through the wrapper");
  if (!f) return 1;
  void** fvt = *(void***)f;
  CHECK(fvt[ovl::kSlotCreateSwapChainForHwnd] == (void*)&ovl::hk_create_sc_hwnd &&
            fvt[ovl::kSlotCreateSwapChain] == (void*)&ovl::hk_create_sc,
        "factory: its vtable's swap chain slots patched");
  IDXGIFactory* f0 = nullptr;
  ((ovl::CreateFactoryFn)g_p0)(__uuidof(IDXGIFactory), (void**)&f0);
  CHECK(f0 && ovl::g_nfvt == 1, "factory: a second one shares the patched vtable (one row)");
  if (f0) f0->Release();
  IDXGIAdapter* warp = nullptr;
  f->EnumWarpAdapter(__uuidof(IDXGIAdapter), (void**)&warp);
  auto create = (PFN_D3D12_CREATE_DEVICE)GetProcAddress(d3d12, "D3D12CreateDevice");
  Gpu g = {};
  if (!warp || !create || FAILED(create(warp, D3D_FEATURE_LEVEL_11_0, __uuidof(ID3D12Device), (void**)&g.dev))) {
    printf("ovl_d3d12: %d ok, %d failed before the GPU part\n", g_ok, g_fail);
    printf("ovl_d3d12: SKIPPED the GPU part (no WARP D3D12 device)\n");   // (last line: run_all counts it as not passed)
    return 1;
  }
  D3D12_COMMAND_QUEUE_DESC qd = {};
  qd.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
  g.dev->CreateCommandQueue(&qd, __uuidof(ID3D12CommandQueue), (void**)&g.q);
  g.dev->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, __uuidof(ID3D12CommandAllocator), (void**)&g.alloc);
  g.dev->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, g.alloc, nullptr, __uuidof(ID3D12GraphicsCommandList),
                           (void**)&g.list);
  g.list->Close();
  g.dev->CreateFence(0, D3D12_FENCE_FLAG_NONE, __uuidof(ID3D12Fence), (void**)&g.fence);
  g.ev = CreateEventW(nullptr, FALSE, FALSE, nullptr);
  WNDCLASSW wc = {};
  wc.lpfnWndProc = DefWindowProcW, wc.hInstance = GetModuleHandleW(nullptr), wc.lpszClassName = L"ovl_test";
  RegisterClassW(&wc);
  HWND wnd = CreateWindowExW(0, L"ovl_test", L"ovl_test", WS_OVERLAPPEDWINDOW, 0, 0, 640, 360, nullptr, nullptr,
                             wc.hInstance, nullptr);   // (never shown)
  // a device that is no queue (the D3D12 device itself, as a D3D11 app would pass its device): not hooked
  {
    DXGI_SWAP_CHAIN_DESC1 d = {};
    d.Width = 64, d.Height = 64, d.Format = DXGI_FORMAT_B8G8R8A8_UNORM, d.SampleDesc.Count = 1;
    d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT, d.BufferCount = 2, d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
    IDXGISwapChain1* sc = nullptr;
    int before = ovl::g_hooked_chains.load();
    hr = f->CreateSwapChainForHwnd(g.dev, wnd, &d, nullptr, nullptr, &sc);   // (fails: a D3D12 device is no queue)
    CHECK(FAILED(hr) && ovl::g_hooked_chains.load() == before, "not a queue: the call's own result, nothing hooked");
    if (sc) sc->Release();
  }
  run_size(g, f, wnd, 1280, 720);
  run_size(g, f, wnd, 1920, 1080);
  run_size(g, f, wnd, 2560, 1440);
  run_layer(g, f, wnd, 1280, 720);
  run_layer(g, f, wnd, 1920, 1080);
  DestroyWindow(wnd);
  printf("ovl_d3d12: %d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
