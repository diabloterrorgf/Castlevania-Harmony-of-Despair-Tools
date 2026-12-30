// ovl_d3d12.h: the proxy's own overlay layer (B-api-screen-text-zoom, 2026-12-12). The script debug panel is copied
// into the swap chain's back buffer just before Present, at a whole-number scale of the back buffer's real size
// (ovl_raster.h), so it is never sampled through the game's zoomed sprite route. D3D12 only (the recomp's presenter).
// No shaders, no pipeline state: a CPU image in an upload buffer and one CopyTextureRegion on the swap chain's queue.
//   - wrap(p0, p1, p2): the three CreateDXGIFactory* forwarding pointers wrapped (whatever they hold now: another
//     wrapper chains). A factory made through them gets its CreateSwapChain / CreateSwapChainForHwnd vtable slots
//     patched (the vtable is in dxgi.dll's memory, never the exe's); a swap chain made on a D3D12 command queue is
//     remembered and its Present / Present1 slots patched the same way.
//   - set_source(fn): fn(Text*) fills the text and says whether there is anything to draw; called once a Present of a
//     known swap chain, nothing done while it says no (one call, no GPU work).
//   - Present hook: text -> layout from the back buffer's size -> image -> upload buffer (a ring of 4, each with its
//     own fence value; one still on the GPU is never waited on: that frame has no panel) -> PRESENT -> COPY_DEST, copy, -> PRESENT, on the
//     swap chain's own queue -> the real Present. Any failure: the frame is presented as it was.
// Nothing here runs from DllMain except wrap() (three pointer swaps). Plain statics, no thread_local.
// The scripts' layer (ovl_list.h, 2026-12-12: the Hitbox overlay's collision and AI layers): the last published list
// drawn before the panel, with the proxy's own small pipeline (ovl_shaders.hlsl: point-sampled glyph atlas, straight
// alpha blending) straight into the back buffer as a render target: PRESENT -> RENDER_TARGET, the quads and texts,
// then the panel's copy as above. Its glyph atlas (R8G8: letter, ring) holds the glyph sets the frame's texts ask for
// (ovl_font.h; at most kSets, rebuilt when a new one is needed). A failure in this part turns only it off (gpu_failed:
// the panel keeps drawing).
#pragma once
#include <windows.h>
#include <d3d12.h>
#include <dxgi1_4.h>
#include <atomic>
#include <cstdint>
#include <cstring>
#include "ovl_raster.h"
#include "ovl_list.h"
#include "ovl_shaders.h"

namespace ovl {

typedef bool (*SourceFn)(Text* out);
typedef void (*LogFn)(const char* fmt, ...);
static std::atomic<SourceFn> g_source{nullptr};
static LogFn g_log = nullptr;
static void set_source(SourceFn f) { g_source.store(f); }

// ---- vtable slots (IUnknown 0-2, IDXGIObject 3-6, IDXGIFactory 7-11, IDXGIFactory1 12-13, IDXGIFactory2 14-...)
static const int kSlotCreateSwapChain = 10, kSlotCreateSwapChainForHwnd = 15;
// (IDXGIDeviceSubObject 7, IDXGISwapChain 8-17, IDXGISwapChain1 18-22)
static const int kSlotPresent = 8, kSlotPresent1 = 22;

typedef HRESULT(WINAPI* CreateFactoryFn)(REFIID, void**);
typedef HRESULT(WINAPI* CreateFactory2Fn)(UINT, REFIID, void**);
typedef HRESULT(STDMETHODCALLTYPE* CreateSwapChainFn)(IDXGIFactory*, IUnknown*, DXGI_SWAP_CHAIN_DESC*, IDXGISwapChain**);
typedef HRESULT(STDMETHODCALLTYPE* CreateSwapChainForHwndFn)(IDXGIFactory2*, IUnknown*, HWND, const DXGI_SWAP_CHAIN_DESC1*,
                                                            const DXGI_SWAP_CHAIN_FULLSCREEN_DESC*, IDXGIOutput*,
                                                            IDXGISwapChain1**);
typedef HRESULT(STDMETHODCALLTYPE* PresentFn)(IDXGISwapChain*, UINT, UINT);
typedef HRESULT(STDMETHODCALLTYPE* Present1Fn)(IDXGISwapChain1*, UINT, UINT, const DXGI_PRESENT_PARAMETERS*);

static void* g_real_factory[3];
static SRWLOCK g_lk = SRWLOCK_INIT;   // (the tables below: writers under it exclusive, the hooks shared)

// One patched vtable: its address and the slots' originals (a second class with its own vtable gets its own row)
struct VtRow {
  void** vt;
  void* orig_a;   // (factory: CreateSwapChain; swap chain: Present)
  void* orig_b;   // (factory: CreateSwapChainForHwnd; swap chain: Present1)
};
static const int kVtRows = 8;
static VtRow g_fvt[kVtRows], g_svt[kVtRows];
static int g_nfvt, g_nsvt;

// ---- one swap chain on a D3D12 queue, and its copy ring
static const int kRing = 4;   // (one more than the presenter's own 3 frames in flight)
struct Slot {
  ID3D12CommandAllocator* alloc;
  ID3D12GraphicsCommandList* list;
  ID3D12Resource* upload;
  uint64_t cap;   // (the upload buffer's size)
  uint64_t fence_at;
  ID3D12Resource* vb;   // (the layer's vertices: an upload buffer)
  uint64_t vcap;
};
// The layer's pipeline on one chain's device (made on first use; gpu_failed: never again on this chain)
static const int kOld = 8, kGpuFailsOff = 120;
struct Gpu {
  ID3D12RootSignature* rs;
  ID3D12PipelineState* pso[2];
  DXGI_FORMAT pso_fmt[2];
  ID3D12DescriptorHeap* rtv;   // (one render target view a ring slot)
  ID3D12DescriptorHeap* srv;   // (shader visible: the atlas, one view a ring slot, written when the slot is free)
  UINT rtv_step, srv_step;
  ID3D12Resource* atlas;
  int aw, ah;
  uint32_t atlas_ver;          // (the atlas image's version it holds)
  IUnknown* old[kOld];         // (atlases, their upload buffers and replaced PSOs released once old_at[i] is done on the GPU)
  uint64_t old_at[kOld];
};
struct Chain {
  void* sc;                  // (the swap chain's IDXGISwapChain pointer: the key; not a reference)
  ID3D12CommandQueue* queue; // (a reference)
  ID3D12Device* dev;         // (a reference)
  ID3D12Fence* fence;
  HANDLE ev;
  uint64_t fence_next;
  Slot slot[kRing];
  int next;
  volatile LONG busy;        // (one compose at a time: a Present calling Present1 inside composes once)
  bool failed;               // (a setup failure: this chain only calls through from then on)
  bool fmt_logged;
  bool gpu_failed;           // (the layer's pipeline failed on this chain: the panel only)
  int gpu_fails;             // (layer draws failed in a row: kGpuFailsOff of them turn it off, gpu_failed)
  Gpu gpu;
};
static const int kChains = 8;
static Chain g_chain[kChains];
static std::atomic<int> g_composed{0};   // (frames that got the panel or the layer: the tests read it)
static std::atomic<int> g_drawn{0};      // (frames that got the layer's draw)
static std::atomic<int> g_hooked_chains{0};

// Patch slot i of vt to fn (the page made writable for the write only); true when written
static bool patch_slot(void** vt, int i, void* fn) {
  DWORD old;
  if (!VirtualProtect(&vt[i], sizeof(void*), PAGE_READWRITE, &old)) return false;
  vt[i] = fn;
  DWORD x;
  VirtualProtect(&vt[i], sizeof(void*), old, &x);
  FlushInstructionCache(GetCurrentProcess(), &vt[i], sizeof(void*));
  return true;
}
static VtRow* row_of(VtRow* rows, int n, void** vt) {
  for (int i = 0; i < n; i++)
    if (rows[i].vt == vt) return &rows[i];
  return nullptr;
}

static HRESULT STDMETHODCALLTYPE hk_present(IDXGISwapChain* sc, UINT sync, UINT flags);
static HRESULT STDMETHODCALLTYPE hk_present1(IDXGISwapChain1* sc, UINT sync, UINT flags, const DXGI_PRESENT_PARAMETERS* p);
static HRESULT STDMETHODCALLTYPE hk_create_sc(IDXGIFactory* f, IUnknown* dev, DXGI_SWAP_CHAIN_DESC* d, IDXGISwapChain** out);
static HRESULT STDMETHODCALLTYPE hk_create_sc_hwnd(IDXGIFactory2* f, IUnknown* dev, HWND w, const DXGI_SWAP_CHAIN_DESC1* d,
                                                   const DXGI_SWAP_CHAIN_FULLSCREEN_DESC* fs, IDXGIOutput* o,
                                                   IDXGISwapChain1** out);

static void chain_release(Chain& c) {
  if (c.fence && c.ev && c.fence->GetCompletedValue() + 1 < c.fence_next) {   // (its last copies done first)
    ResetEvent(c.ev);
    c.fence->SetEventOnCompletion(c.fence_next - 1, c.ev);
    WaitForSingleObject(c.ev, 500);
  }
  for (Slot& s : c.slot) {
    if (s.list) s.list->Release();
    if (s.alloc) s.alloc->Release();
    if (s.upload) s.upload->Release();
    if (s.vb) s.vb->Release();
  }
  Gpu& g = c.gpu;
  for (IUnknown* r : g.old)
    if (r) r->Release();
  for (ID3D12PipelineState* p : g.pso)
    if (p) p->Release();
  if (g.atlas) g.atlas->Release();
  if (g.srv) g.srv->Release();
  if (g.rtv) g.rtv->Release();
  if (g.rs) g.rs->Release();
  if (c.fence) c.fence->Release();
  if (c.ev) CloseHandle(c.ev);
  if (c.dev) c.dev->Release();
  if (c.queue) c.queue->Release();
  memset(&c, 0, sizeof c);
}

// A swap chain just made on dev: remembered when dev is a D3D12 direct queue, and its vtable's Present slots patched
static void forget_chain(void* sc) {   // (a new swap chain at a dead one's address: the old entry goes; g_lk held)
  for (Chain& x : g_chain)
    if (x.sc == sc) chain_release(x);
}
static void remember_chain(IUnknown* dev, IUnknown* sc) {
  if (!dev || !sc) return;
  IDXGISwapChain* key = nullptr;   // (the key is the IDXGISwapChain pointer the Present hooks get)
  if (FAILED(sc->QueryInterface(__uuidof(IDXGISwapChain), (void**)&key)) || !key) return;
  key->Release();   // (no reference kept: the game owns the swap chain)
  AcquireSRWLockExclusive(&g_lk);
  forget_chain(key);
  ReleaseSRWLockExclusive(&g_lk);
  ID3D12CommandQueue* q = nullptr;
  if (FAILED(dev->QueryInterface(__uuidof(ID3D12CommandQueue), (void**)&q)) || !q) return;   // (D3D11 etc.: left)
  D3D12_COMMAND_QUEUE_DESC qd = q->GetDesc();
  ID3D12Device* d = nullptr;
  if (qd.Type != D3D12_COMMAND_LIST_TYPE_DIRECT || FAILED(q->GetDevice(__uuidof(ID3D12Device), (void**)&d)) || !d) {
    q->Release();
    return;
  }
  IDXGISwapChain* base = key;
  AcquireSRWLockExclusive(&g_lk);
  forget_chain(base);
  Chain* c = nullptr;
  for (Chain& x : g_chain)
    if (!c && !x.sc) c = &x;
  if (!c) {   // (all eight in use: the oldest one goes)
    c = &g_chain[0];
    chain_release(*c);
  }
  c->sc = base, c->queue = q, c->dev = d;
  void** vt = *(void***)base;
  if (!row_of(g_svt, g_nsvt, vt) && g_nsvt < kVtRows) {
    VtRow r = {vt, vt[kSlotPresent], vt[kSlotPresent1]};
    if (r.orig_a != (void*)&hk_present) {
      g_svt[g_nsvt++] = r;   // (the row first: a hook already in the slot finds its original)
      if (!patch_slot(vt, kSlotPresent, (void*)&hk_present)) g_nsvt--;
      else if (!patch_slot(vt, kSlotPresent1, (void*)&hk_present1)) patch_slot(vt, kSlotPresent, r.orig_a), g_nsvt--;
    }
  }
  ReleaseSRWLockExclusive(&g_lk);
  g_hooked_chains.fetch_add(1);
  if (g_log) g_log("overlay: a D3D12 swap chain hooked (the debug panel is drawn at present time)");
}

static void patch_factory(IUnknown* f) {
  if (!f) return;
  IDXGIFactory2* f2 = nullptr;
  if (FAILED(f->QueryInterface(__uuidof(IDXGIFactory2), (void**)&f2)) || !f2) return;
  void** vt = *(void***)f2;
  AcquireSRWLockExclusive(&g_lk);
  if (!row_of(g_fvt, g_nfvt, vt) && g_nfvt < kVtRows && vt[kSlotCreateSwapChain] != (void*)&hk_create_sc) {
    VtRow r = {vt, vt[kSlotCreateSwapChain], vt[kSlotCreateSwapChainForHwnd]};
    g_fvt[g_nfvt++] = r;   // (the row first: a hook already in the slot finds its original)
    if (!patch_slot(vt, kSlotCreateSwapChain, (void*)&hk_create_sc)) g_nfvt--;
    else if (!patch_slot(vt, kSlotCreateSwapChainForHwnd, (void*)&hk_create_sc_hwnd))
      patch_slot(vt, kSlotCreateSwapChain, r.orig_a), g_nfvt--;
  }
  ReleaseSRWLockExclusive(&g_lk);
  f2->Release();
}

// The original of a patched slot, from the object's vtable (shared lock)
static void* orig_of(bool swapchain, void* obj, bool b) {
  void** vt = *(void***)obj;
  AcquireSRWLockShared(&g_lk);   // (the row count read under the lock too: rows are only added)
  VtRow* r = swapchain ? row_of(g_svt, g_nsvt, vt) : row_of(g_fvt, g_nfvt, vt);
  void* p = r ? (b ? r->orig_b : r->orig_a) : nullptr;
  ReleaseSRWLockShared(&g_lk);
  return p;
}

static HRESULT STDMETHODCALLTYPE hk_create_sc(IDXGIFactory* f, IUnknown* dev, DXGI_SWAP_CHAIN_DESC* d, IDXGISwapChain** out) {
  auto real = (CreateSwapChainFn)orig_of(false, f, false);
  if (!real) return E_FAIL;
  HRESULT hr = real(f, dev, d, out);
  if (SUCCEEDED(hr) && out && *out) remember_chain(dev, *out);
  return hr;
}
static HRESULT STDMETHODCALLTYPE hk_create_sc_hwnd(IDXGIFactory2* f, IUnknown* dev, HWND w, const DXGI_SWAP_CHAIN_DESC1* d,
                                                   const DXGI_SWAP_CHAIN_FULLSCREEN_DESC* fs, IDXGIOutput* o,
                                                   IDXGISwapChain1** out) {
  auto real = (CreateSwapChainForHwndFn)orig_of(false, f, true);
  if (!real) return E_FAIL;
  HRESULT hr = real(f, dev, w, d, fs, o, out);
  if (SUCCEEDED(hr) && out && *out) remember_chain(dev, *out);
  return hr;
}

static HRESULT WINAPI wrap_factory(REFIID riid, void** out) {
  auto f = (CreateFactoryFn)g_real_factory[0];
  if (!f) return E_NOTIMPL;
  HRESULT hr = f(riid, out);
  if (SUCCEEDED(hr) && out && *out) patch_factory((IUnknown*)*out);
  return hr;
}
static HRESULT WINAPI wrap_factory1(REFIID riid, void** out) {
  auto f = (CreateFactoryFn)g_real_factory[1];
  if (!f) return E_NOTIMPL;
  HRESULT hr = f(riid, out);
  if (SUCCEEDED(hr) && out && *out) patch_factory((IUnknown*)*out);
  return hr;
}
static HRESULT WINAPI wrap_factory2(UINT flags, REFIID riid, void** out) {
  auto f = (CreateFactory2Fn)g_real_factory[2];
  if (!f) return E_NOTIMPL;
  HRESULT hr = f(flags, riid, out);
  if (SUCCEEDED(hr) && out && *out) patch_factory((IUnknown*)*out);
  return hr;
}
// The three forwarding pointers wrapped (DllMain-safe: pointer swaps only)
static void wrap(void** p0, void** p1, void** p2, LogFn log) {
  g_log = log;
  g_real_factory[0] = *p0, *p0 = (void*)&wrap_factory;
  g_real_factory[1] = *p1, *p1 = (void*)&wrap_factory1;
  g_real_factory[2] = *p2, *p2 = (void*)&wrap_factory2;
}

// ---- the compose
static Chain* chain_of(void* sc) {
  for (Chain& c : g_chain)
    if (c.sc == sc) return &c;
  return nullptr;
}
// The chain's fence, event and slot s's allocator / list (made on first use)
static bool chain_ready(Chain& c) {
  if (!c.fence) {
    if (FAILED(c.dev->CreateFence(0, D3D12_FENCE_FLAG_NONE, __uuidof(ID3D12Fence), (void**)&c.fence))) return false;
    c.fence_next = 1;
  }
  if (!c.ev && !(c.ev = CreateEventW(nullptr, FALSE, FALSE, nullptr))) return false;
  return true;
}
static bool slot_ready(Chain& c, Slot& s, uint64_t need) {
  if (!s.alloc && FAILED(c.dev->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, __uuidof(ID3D12CommandAllocator),
                                                      (void**)&s.alloc)))
    return false;
  if (!s.list) {
    if (FAILED(c.dev->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, s.alloc, nullptr,
                                        __uuidof(ID3D12GraphicsCommandList), (void**)&s.list)))
      return false;
    s.list->Close();
  }
  if (s.cap < need) {
    if (s.upload) s.upload->Release(), s.upload = nullptr, s.cap = 0;
    uint64_t cap = (need + 0xFFFF) & ~0xFFFFull;
    D3D12_HEAP_PROPERTIES hp = {};
    hp.Type = D3D12_HEAP_TYPE_UPLOAD;
    D3D12_RESOURCE_DESC rd = {};
    rd.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
    rd.Width = cap, rd.Height = 1, rd.DepthOrArraySize = 1, rd.MipLevels = 1;
    rd.Format = DXGI_FORMAT_UNKNOWN, rd.SampleDesc.Count = 1, rd.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    if (FAILED(c.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &rd, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr,
                                              __uuidof(ID3D12Resource), (void**)&s.upload)))
      return false;
    s.cap = cap;
  }
  return true;
}
static void barrier(ID3D12GraphicsCommandList* l, ID3D12Resource* r, D3D12_RESOURCE_STATES a, D3D12_RESOURCE_STATES b) {
  D3D12_RESOURCE_BARRIER br = {};
  br.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
  br.Transition.pResource = r;
  br.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
  br.Transition.StateBefore = a, br.Transition.StateAfter = b;
  l->ResourceBarrier(1, &br);
}

// ---- the layer's glyph sets and atlas (present thread only: one compose at a time, before_present's flags)
static const int kSets = 8, kAtlasW = 1024, kAtlasMaxH = 4096;
struct SetEntry {
  GlyphSet gs;
  int key;                   // (the px asked for: a Windows font's fallback set has the 5x7 scale in gs.px)
  bool used;
  uint16_t ax[95], ay[95];   // (each glyph's top-left in the atlas)
};
static SetEntry g_sets[kSets];
static uint8_t* g_atlas_img;   // (kAtlasW x g_atlas_h, 2 bytes a texel; texels (0, 0)-(1, 1) white: the solid quads')
static int g_atlas_h;
static uint32_t g_atlas_ver;   // (0: never built)
static std::atomic<int> g_font_fallbacks{0};
// The cache's entry for (face, px), built when missing (false: not buildable now)
static SetEntry* set_find(const char* face, int px) {
  FontKind k = font_kind(face);
  for (SetEntry& e : g_sets)
    if (e.used && e.key == px && ((k != FK_GDI && e.gs.kind == k && !e.gs.face[0]) || (k == FK_GDI && !strcmp(e.gs.face, face))))
      return &e;
  return nullptr;
}
static SetEntry* set_add(const char* face, int px) {
  SetEntry* e = nullptr;
  for (SetEntry& x : g_sets)
    if (!e && !x.used) e = &x;
  if (!e) return nullptr;
  bool fell = false;
  if (!build_set(e->gs, face, px, &fell)) return nullptr;
  if (font_kind(face) == FK_GDI) strncpy(e->gs.face, face, kFaceMax - 1);   // (the key, also for a fallback)
  else e->gs.face[0] = 0;
  e->used = true, e->key = px;
  if (fell && g_font_fallbacks.fetch_add(1) < 4 && g_log)
    g_log("overlay: no Windows font \"%s\": its texts are drawn in the 5x7 font", face);
  return e;
}
// The atlas image from every set in the cache (shelf packing, kAtlasW wide); false: they don't fit
static bool atlas_pack() {
  int x = 2, y = 0, shelf = 2;   // (the white texels first)
  for (SetEntry& e : g_sets) {
    if (!e.used) continue;
    for (int c = 0; c < 95; c++) {
      const Glyph& g = e.gs.g[c];
      if (!g.w || !g.h) {
        e.ax[c] = e.ay[c] = 0;
        continue;
      }
      if (g.w > kAtlasW) return false;
      if (x + g.w > kAtlasW) x = 0, y += shelf, shelf = 0;
      e.ax[c] = (uint16_t)x, e.ay[c] = (uint16_t)y;
      x += g.w + 1;
      if (g.h + 1 > shelf) shelf = g.h + 1;
    }
  }
  int h = y + shelf;
  if (h > kAtlasMaxH) return false;
  h = (h + 63) & ~63;
  if (h < 64) h = 64;
  uint8_t* img = (uint8_t*)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, (size_t)kAtlasW * h * 2);
  if (!img) return false;
  img[0] = img[2] = 255, img[kAtlasW * 2] = img[kAtlasW * 2 + 2] = 255;
  for (SetEntry& e : g_sets) {
    if (!e.used) continue;
    for (int c = 0; c < 95; c++) {
      const Glyph& g = e.gs.g[c];
      if (!g.w || !g.h) continue;
      for (int r = 0; r < g.h; r++)
        memcpy(img + ((size_t)(e.ay[c] + r) * kAtlasW + e.ax[c]) * 2, e.gs.cells + ((size_t)g.at + (size_t)r * g.w) * 2,
               (size_t)g.w * 2);
    }
  }
  if (g_atlas_img) HeapFree(GetProcessHeap(), 0, g_atlas_img);
  g_atlas_img = img, g_atlas_h = h, g_atlas_ver++;
  return true;
}
// Each text's set for this back buffer height (sets[i]; null: not drawn): missing ones built, the atlas packed again
// when the cache changed (a full cache: emptied and refilled with this frame's)
static uint64_t g_pack_failed_at;   // (the last time the frame's sets didn't fit: none built again for 2 s)
static void sets_for(const List& l, int bh, SetEntry** sets) {
  if (g_pack_failed_at && GetTickCount64() - g_pack_failed_at < 2000) {
    for (int i = 0; i < l.nt; i++) sets[i] = nullptr;
    if (!g_atlas_ver) atlas_pack();
    return;
  }
  g_pack_failed_at = 0;
  const Style* st = styles();
  bool changed = false;
  for (int pass = 0; pass < 2; pass++) {
    bool full = false;
    for (int i = 0; i < l.nt; i++) {
      const LText& t = l.t[i];
      const Style& s = st[t.style < ST_COUNT ? t.style : ST_COLLISION];
      int px = font_px(font_kind(s.face), dev_scale(t.size, s.pct, bh));
      SetEntry* e = set_find(s.face, px);
      if (!e && (e = set_add(s.face, px)) != nullptr) changed = true;
      if (!e) full = true;
      sets[i] = e;
    }
    if (!full || pass) break;
    for (SetEntry& e : g_sets)   // (a full cache: start again with only this frame's)
      if (e.used) free_set(e.gs), e.used = false;
    changed = true;
  }
  if (changed && !atlas_pack()) {   // (too many glyphs for the atlas: the texts aren't drawn this frame)
    for (SetEntry& e : g_sets)
      if (e.used) free_set(e.gs), e.used = false;
    for (int i = 0; i < l.nt; i++) sets[i] = nullptr;
    atlas_pack();
    g_pack_failed_at = GetTickCount64();
    if (g_log) g_log("overlay: this frame's texts need more glyphs than the layer's atlas holds: not drawn (sizes too big?)");
  }
  if (!g_atlas_ver) atlas_pack();
}

// ---- the layer's vertices
struct Vtx {
  float x, y, u, v, ring;
  uint32_t col;   // (RGBA8 in memory: r first)
};
static uint32_t rgba_of(uint32_t argb) {
  return (argb & 0xFF00FF00u) | ((argb >> 16) & 0xFF) | ((argb & 0xFF) << 16);
}
static Vtx* g_vtx;
static size_t g_vtx_cap, g_nvtx;
static bool vtx_room(size_t n) {
  if (g_nvtx + n <= g_vtx_cap) return true;
  size_t cap = g_vtx_cap ? g_vtx_cap * 2 : 6 * 4096;
  while (cap < g_nvtx + n) cap *= 2;
  Vtx* v = (Vtx*)HeapAlloc(GetProcessHeap(), 0, cap * sizeof(Vtx));
  if (!v) return false;
  if (g_vtx) memcpy(v, g_vtx, g_nvtx * sizeof(Vtx)), HeapFree(GetProcessHeap(), 0, g_vtx);
  g_vtx = v, g_vtx_cap = cap;
  return true;
}
// One quad as two triangles (corners in order around it)
static void vtx_quad(const double* x, const double* y, const float* u, const float* v, float ring, uint32_t col) {
  if (!vtx_room(6)) return;
  static const int kIdx[6] = {0, 1, 2, 0, 2, 3};
  for (int k : kIdx) g_vtx[g_nvtx++] = {(float)x[k], (float)y[k], u[k], v[k], ring, col};
}
// The list's quads and texts as triangles in back buffer pixels (bw x bh); cam: null when there is none (world draws
// then left out)
static size_t build_vertices(const List& l, int bw, int bh, const Cam* cam) {
  g_nvtx = 0;
  static SetEntry* sets[kListTexts];
  double pic_x, pic_y, pic_w, pic_h;   // (texts sized by the game picture's height: screen space is a view of it)
  picture(cam, bw, bh, &pic_x, &pic_y, &pic_w, &pic_h);
  sets_for(l, (int)std::lround(screen_area_h(pic_w, pic_h)), sets);   // (first: it may make the atlas, which the solid quads' white texels are in)
  const float wu = 1.0f / kAtlasW, wv = g_atlas_h ? 1.0f / g_atlas_h : 0;
  const float su[4] = {0.5f * wu, 1.5f * wu, 1.5f * wu, 0.5f * wu}, sv[4] = {0.5f * wv, 0.5f * wv, 1.5f * wv, 1.5f * wv};
  for (int i = 0; i < l.nq; i++) {
    const LQuad& q = l.q[i];
    double x[4], y[4];
    bool ok = true;
    for (int k = 0; k < 4 && ok; k++) ok = to_bb(q.screen, q.x[k], q.y[k], cam, bw, bh, &x[k], &y[k]);
    if (!ok) continue;
    if ((x[0] < 0 && x[1] < 0 && x[2] < 0 && x[3] < 0) || (y[0] < 0 && y[1] < 0 && y[2] < 0 && y[3] < 0) ||
        (x[0] > bw && x[1] > bw && x[2] > bw && x[3] > bw) || (y[0] > bh && y[1] > bh && y[2] > bh && y[3] > bh))
      continue;
    vtx_quad(x, y, su, sv, 0, rgba_of(q.col));
  }
  for (int i = 0; i < l.nt; i++) {
    const LText& t = l.t[i];
    SetEntry* e = sets[i];
    double px, py;
    if (!e || !to_bb(t.screen, t.x, t.y, cam, bw, bh, &px, &py)) continue;
    px = std::floor(px + 0.5), py = std::floor(py + 0.5);   // (whole pixels: the letters keep their shape)
    if (px > bw || py > bh) continue;
    float ring = (t.ring || e->gs.kind == FK_OUTLINED) ? 1.0f : 0.0f;
    uint32_t col = rgba_of(t.col);
    double pen = px;
    for (int k = 0; k < t.n && k < kTextMax; k++) {
      unsigned c = (unsigned char)t.s[k];
      if (c < 32 || c > 126) continue;
      const Glyph& g = e->gs.g[c - 32];
      if (g.w && g.h && pen + g.ox < bw) {
        double x0 = pen + g.ox, y0 = py + g.oy, x1 = x0 + g.w, y1 = y0 + g.h;
        double x[4] = {x0, x1, x1, x0}, y[4] = {y0, y0, y1, y1};
        float u0 = e->ax[c - 32] * wu, v0 = e->ay[c - 32] * wv, u1 = (e->ax[c - 32] + g.w) * wu,
              v1 = (e->ay[c - 32] + g.h) * wv;
        float u[4] = {u0, u1, u1, u0}, v[4] = {v0, v0, v1, v1};
        if (x1 > 0 && y1 > 0 && y0 < bh) vtx_quad(x, y, u, v, ring, col);
      }
      pen += g.adv;
    }
  }
  return g_nvtx;
}

// ---- the layer's pipeline
static void gpu_reap(Chain& c) {
  Gpu& g = c.gpu;
  uint64_t done = c.fence->GetCompletedValue();
  for (int i = 0; i < kOld; i++)
    if (g.old[i] && done >= g.old_at[i]) g.old[i]->Release(), g.old[i] = nullptr;
}
// r released once the GPU is past the frame being recorded (fence_next: the open list may still use r). All slots
// waiting (atlases changing frame after frame): wait for the frames already queued and reap; still none free (only
// this frame's): r is kept alive (leaked) rather than released under the open list
static void gpu_retire(Chain& c, IUnknown* r) {
  if (!r) return;
  Gpu& g = c.gpu;
  for (int pass = 0; pass < 2; pass++) {
    for (int i = 0; i < kOld; i++)
      if (!g.old[i]) {
        g.old[i] = r, g.old_at[i] = c.fence_next;
        return;
      }
    if (pass == 0 && c.fence_next > 1 && c.fence->GetCompletedValue() < c.fence_next - 1) {
      ResetEvent(c.ev);
      if (SUCCEEDED(c.fence->SetEventOnCompletion(c.fence_next - 1, c.ev))) WaitForSingleObject(c.ev, 500);
    }
    gpu_reap(c);
  }
}
static ID3D12PipelineState* gpu_pso(Chain& c, DXGI_FORMAT f) {
  Gpu& g = c.gpu;
  for (int i = 0; i < 2; i++)
    if (g.pso[i] && g.pso_fmt[i] == f) return g.pso[i];
  static const D3D12_INPUT_ELEMENT_DESC kIn[] = {
      {"POSITION", 0, DXGI_FORMAT_R32G32_FLOAT, 0, 0, D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0},
      {"TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT, 0, 8, D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0},
      {"TEXCOORD", 1, DXGI_FORMAT_R32_FLOAT, 0, 16, D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0},
      {"COLOR", 0, DXGI_FORMAT_R8G8B8A8_UNORM, 0, 20, D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0}};
  D3D12_GRAPHICS_PIPELINE_STATE_DESC d = {};
  d.pRootSignature = g.rs;
  d.VS = {kOvlVs, sizeof kOvlVs}, d.PS = {kOvlPs, sizeof kOvlPs};
  D3D12_RENDER_TARGET_BLEND_DESC& b = d.BlendState.RenderTarget[0];
  b.BlendEnable = TRUE;
  b.SrcBlend = D3D12_BLEND_SRC_ALPHA, b.DestBlend = D3D12_BLEND_INV_SRC_ALPHA, b.BlendOp = D3D12_BLEND_OP_ADD;
  b.SrcBlendAlpha = D3D12_BLEND_ONE, b.DestBlendAlpha = D3D12_BLEND_INV_SRC_ALPHA, b.BlendOpAlpha = D3D12_BLEND_OP_ADD;
  b.LogicOp = D3D12_LOGIC_OP_NOOP, b.RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;
  d.SampleMask = 0xFFFFFFFFu;
  d.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID, d.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
  d.RasterizerState.DepthClipEnable = TRUE;
  d.DepthStencilState.DepthEnable = FALSE, d.DepthStencilState.StencilEnable = FALSE;
  d.InputLayout = {kIn, 4};
  d.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
  d.NumRenderTargets = 1, d.RTVFormats[0] = f, d.SampleDesc.Count = 1;
  ID3D12PipelineState* p = nullptr;
  if (FAILED(c.dev->CreateGraphicsPipelineState(&d, __uuidof(ID3D12PipelineState), (void**)&p)) || !p) return nullptr;
  int i = g.pso[0] ? 1 : 0;
  gpu_retire(c, g.pso[i]);   // (a third format: the old PSO kept until the GPU is past it)
  g.pso[i] = p, g.pso_fmt[i] = f;
  return p;
}
static bool gpu_ready(Chain& c) {
  Gpu& g = c.gpu;
  if (g.rs) return true;
  if (FAILED(c.dev->CreateRootSignature(0, kOvlVs, sizeof kOvlVs, __uuidof(ID3D12RootSignature), (void**)&g.rs))) return false;
  D3D12_DESCRIPTOR_HEAP_DESC hd = {};
  hd.Type = D3D12_DESCRIPTOR_HEAP_TYPE_RTV, hd.NumDescriptors = kRing;
  if (FAILED(c.dev->CreateDescriptorHeap(&hd, __uuidof(ID3D12DescriptorHeap), (void**)&g.rtv))) return false;
  g.rtv_step = c.dev->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_RTV);
  hd.Type = D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, hd.NumDescriptors = kRing, hd.Flags = D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
  if (FAILED(c.dev->CreateDescriptorHeap(&hd, __uuidof(ID3D12DescriptorHeap), (void**)&g.srv))) return false;
  g.srv_step = c.dev->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
  return true;
}
static ID3D12Resource* make_buffer(ID3D12Device* dev, uint64_t size) {
  D3D12_HEAP_PROPERTIES hp = {};
  hp.Type = D3D12_HEAP_TYPE_UPLOAD;
  D3D12_RESOURCE_DESC rd = {};
  rd.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
  rd.Width = size, rd.Height = 1, rd.DepthOrArraySize = 1, rd.MipLevels = 1;
  rd.Format = DXGI_FORMAT_UNKNOWN, rd.SampleDesc.Count = 1, rd.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
  ID3D12Resource* r = nullptr;
  if (FAILED(dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &rd, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr,
                                          __uuidof(ID3D12Resource), (void**)&r)))
    return nullptr;
  return r;
}
// The atlas texture up to date (a new image: a new texture, its upload recorded on l; the old one retired)
static bool gpu_atlas(Chain& c, ID3D12GraphicsCommandList* l) {
  Gpu& g = c.gpu;
  if (g.atlas && g.atlas_ver == g_atlas_ver) return true;
  if (!g_atlas_img) return false;
  D3D12_HEAP_PROPERTIES hp = {};
  hp.Type = D3D12_HEAP_TYPE_DEFAULT;
  D3D12_RESOURCE_DESC rd = {};
  rd.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
  rd.Width = kAtlasW, rd.Height = (UINT)g_atlas_h, rd.DepthOrArraySize = 1, rd.MipLevels = 1;
  rd.Format = DXGI_FORMAT_R8G8_UNORM, rd.SampleDesc.Count = 1;
  ID3D12Resource* tex = nullptr;
  if (FAILED(c.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &rd, D3D12_RESOURCE_STATE_COPY_DEST, nullptr,
                                            __uuidof(ID3D12Resource), (void**)&tex)))
    return false;
  uint32_t pitch = kAtlasW * 2;   // (2048: a multiple of 256)
  ID3D12Resource* up = make_buffer(c.dev, (uint64_t)pitch * g_atlas_h);
  uint8_t* map = nullptr;
  D3D12_RANGE none = {0, 0};
  if (!up || FAILED(up->Map(0, &none, (void**)&map)) || !map) {
    if (up) up->Release();
    tex->Release();
    return false;
  }
  memcpy(map, g_atlas_img, (size_t)pitch * g_atlas_h);
  up->Unmap(0, nullptr);
  D3D12_TEXTURE_COPY_LOCATION src = {}, dst = {};
  src.pResource = up, src.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
  src.PlacedFootprint.Footprint = {DXGI_FORMAT_R8G8_UNORM, (UINT)kAtlasW, (UINT)g_atlas_h, 1, pitch};
  dst.pResource = tex, dst.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
  l->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
  barrier(l, tex, D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
  gpu_retire(c, up);
  gpu_retire(c, g.atlas);
  g.atlas = tex, g.aw = kAtlasW, g.ah = g_atlas_h, g.atlas_ver = g_atlas_ver;
  return true;   // (its view: gpu_draw writes the slot's own descriptor each draw, never one a queued frame reads)
}
// The layer's draw recorded on s's list into bb (in PRESENT state on entry and on return); false: nothing recorded
static bool gpu_draw(Chain& c, Slot& s, int slot_i, ID3D12Resource* bb, const D3D12_RESOURCE_DESC& bd, const List& l,
                     const Cam* cam) {
  if (c.gpu_failed) return false;
  int bw = (int)bd.Width, bh = (int)bd.Height;
  size_t n = build_vertices(l, bw, bh, cam);
  if (!n) return false;
  if (++c.gpu_fails > kGpuFailsOff) {   // (every draw since the last good one failed: off, so scripts draw with sprites)
    if (g_log) g_log("overlay: the layer's draw failed %d frames in a row: scripts' overlay draws turned off", kGpuFailsOff);
    c.gpu_failed = true;
    return false;
  }
  ID3D12PipelineState* pso = nullptr;
  if (!gpu_ready(c) || !(pso = gpu_pso(c, bd.Format))) {
    if (g_log) g_log("overlay: the layer's pipeline can't be made for back buffer format %d (scripts' overlay draws not shown)", (int)bd.Format);
    c.gpu_failed = true;
    return false;
  }
  gpu_reap(c);
  uint64_t need = n * sizeof(Vtx);
  if (s.vcap < need) {
    if (s.vb) s.vb->Release(), s.vb = nullptr, s.vcap = 0;
    uint64_t cap = (need + 0xFFFF) & ~0xFFFFull;
    if (!(s.vb = make_buffer(c.dev, cap))) return false;
    s.vcap = cap;
  }
  uint8_t* map = nullptr;
  D3D12_RANGE none = {0, 0};
  if (FAILED(s.vb->Map(0, &none, (void**)&map)) || !map) return false;
  memcpy(map, g_vtx, (size_t)need);
  D3D12_RANGE wr = {0, (SIZE_T)need};
  s.vb->Unmap(0, &wr);
  Gpu& g = c.gpu;
  if (!gpu_atlas(c, s.list)) return false;
  D3D12_CPU_DESCRIPTOR_HANDLE rtv = g.rtv->GetCPUDescriptorHandleForHeapStart();
  rtv.ptr += (SIZE_T)slot_i * g.rtv_step;
  c.dev->CreateRenderTargetView(bb, nullptr, rtv);
  barrier(s.list, bb, D3D12_RESOURCE_STATE_PRESENT, D3D12_RESOURCE_STATE_RENDER_TARGET);
  s.list->SetGraphicsRootSignature(g.rs);
  s.list->SetPipelineState(pso);
  ID3D12DescriptorHeap* heaps[1] = {g.srv};
  s.list->SetDescriptorHeaps(1, heaps);
  D3D12_SHADER_RESOURCE_VIEW_DESC sd = {};
  sd.Format = DXGI_FORMAT_R8G8_UNORM, sd.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
  sd.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING, sd.Texture2D.MipLevels = 1;
  D3D12_CPU_DESCRIPTOR_HANDLE scpu = g.srv->GetCPUDescriptorHandleForHeapStart();
  D3D12_GPU_DESCRIPTOR_HANDLE sgpu = g.srv->GetGPUDescriptorHandleForHeapStart();
  scpu.ptr += (SIZE_T)slot_i * g.srv_step, sgpu.ptr += (UINT64)slot_i * g.srv_step;
  c.dev->CreateShaderResourceView(g.atlas, &sd, scpu);   // (this slot is free: no queued frame reads its view)
  float k[4] = {2.0f / bw, 2.0f / bh, 0, 0};
  s.list->SetGraphicsRoot32BitConstants(0, 4, k, 0);
  s.list->SetGraphicsRootDescriptorTable(1, sgpu);
  D3D12_VIEWPORT vp = {0, 0, (float)bw, (float)bh, 0, 1};
  D3D12_RECT sc = {0, 0, bw, bh};
  s.list->RSSetViewports(1, &vp);
  s.list->RSSetScissorRects(1, &sc);
  s.list->OMSetRenderTargets(1, &rtv, FALSE, nullptr);
  s.list->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
  D3D12_VERTEX_BUFFER_VIEW vv = {s.vb->GetGPUVirtualAddress(), (UINT)need, (UINT)sizeof(Vtx)};
  s.list->IASetVertexBuffers(0, 1, &vv);
  s.list->DrawInstanced((UINT)n, 1, 0, 0);
  barrier(s.list, bb, D3D12_RESOURCE_STATE_RENDER_TARGET, D3D12_RESOURCE_STATE_PRESENT);
  g_drawn.fetch_add(1, std::memory_order_relaxed);
  c.gpu_fails = 0;
  return true;
}

// The panel's glyph set for this back buffer (the panel style: default 5x7 at 100 %: null, ovl_raster's own)
static const GlyphSet* panel_set(int bw, int bh) {
  const Style& st = styles()[ST_PANEL];
  FontKind k = font_kind(st.face);
  if (k == FK_5X7 && st.pct == 100) return nullptr;
  int s0 = scale_for(bw, bh);
  if (s0 <= 0) return nullptr;
  int px = font_px(k, s0 * st.pct / 100.0);
  static GlyphSet gs;
  static int built_px = -1;
  if (!gs.cells || built_px != px) {
    free_set(gs);
    built_px = px;
    bool fell = false;
    if (!build_set(gs, st.face, px, &fell)) return nullptr;
    if (fell && g_log) g_log("overlay: no Windows font \"%s\": the debug panel is drawn in the 5x7 font", st.face);
  }
  return &gs;
}

// A screen quad of the layer as a box in back buffer pixels; false for a world quad or one over nearly the whole buffer
// (a backdrop, a tint: no place beside or below it). A legend may be large (a big size, a narrow window): any smaller
// box counts.
static bool screen_box(const LQuad& q, const Cam* cam, int bw, int bh, double* x0, double* y0, double* x1, double* y1) {
  if (!q.screen) return false;
  *x0 = *y0 = 1e30, *x1 = *y1 = -1e30;
  for (int k = 0; k < 4; k++) {
    double x, y;
    to_bb(true, q.x[k], q.y[k], cam, bw, bh, &x, &y);
    *x0 = x < *x0 ? x : *x0, *x1 = x > *x1 ? x : *x1, *y0 = y < *y0 ? y : *y0, *y1 = y > *y1 ? y : *y1;
  }
  return !(*x1 - *x0 >= bw * 0.9 && *y1 - *y0 >= bh * 0.9);
}
// Where the panel at L must end to be clear of the layer's screen boxes, left of them (user 2026-12-12: the debug
// panel covered the Hitbox overlay's legend in a 1922x1112 window, "move the probe overlay to the left of the
// legend"): its right edge a gap left of the boxes it would cover, again from the new place until nothing is covered.
// 0: none covered; -1: no room on the left (compose then puts it below them, panel_below). Texts without a quad
// under them aren't seen. In back buffer pixels.
static const double kHudRight = 364, kHudBottom = 128;   // (the game's player 1 HUD in its picture's 1280x720 view)
static int panel_left(const List& l, const Cam* cam, int bw, int bh, const Layout& L) {
  int fw = L.w + L.sx, right = L.x + L.w, gap = 2 * (L.s > 0 ? L.s : 1), moved = 0;
  for (int pass = 0; pass < 8; pass++) {
    int edge = right;
    for (int i = 0; i < l.nq; i++) {
      double x0, y0, x1, y1;
      if (!screen_box(l.q[i], cam, bw, bh, &x0, &y0, &x1, &y1)) continue;
      if (x1 <= right - fw || x0 >= right || y1 <= L.y || y0 >= L.y + L.h) continue;   // (not under the panel)
      int e = (int)std::floor(x0) - gap;
      if (e < edge) edge = e;
    }
    if (edge == right) break;
    if (edge - fw < 0) return -1;
    right = moved = edge;
  }
  return moved;
}
// Where the panel at L must start to be clear of the layer's screen boxes, below them (when there's no room left of
// them): the lowest bottom, plus a gap, of the boxes it would cover, again from the new place until nothing is covered
// (0: none covered). Pushed past the bottom: compose keeps the old place; partly past it: cut there.
static int panel_below(const List& l, const Cam* cam, int bw, int bh, const Layout& L) {
  int top = L.y, gap = 2 * (L.s > 0 ? L.s : 1), moved = 0;
  for (int pass = 0; pass < 8; pass++) {
    int low = top;
    for (int i = 0; i < l.nq; i++) {
      double x0, y0, x1, y1;
      if (!screen_box(l.q[i], cam, bw, bh, &x0, &y0, &x1, &y1)) continue;
      if (x1 <= L.x || x0 >= L.x + L.w || y1 <= top || y0 >= top + L.h) continue;   // (not under the panel)
      int b = (int)std::ceil(y1) + gap;
      if (b > low) low = b;
    }
    if (low == top) break;
    top = moved = low;
  }
  return moved;
}

// The layer (l, null: none) and the panel (t, null: none) into sc's current back buffer (the chain known; lock held
// shared). True when something was queued.
static bool compose(Chain& c, IDXGISwapChain* sc, const Text* t, const List* l) {
  if (c.failed) return false;
  if (!chain_ready(c)) return c.failed = true, false;
  IDXGISwapChain3* sc3 = nullptr;
  if (FAILED(sc->QueryInterface(__uuidof(IDXGISwapChain3), (void**)&sc3)) || !sc3) return c.failed = true, false;
  UINT bi = sc3->GetCurrentBackBufferIndex();
  sc3->Release();
  ID3D12Resource* bb = nullptr;
  if (FAILED(sc->GetBuffer(bi, __uuidof(ID3D12Resource), (void**)&bb)) || !bb) return false;
  D3D12_RESOURCE_DESC bd = bb->GetDesc();
  Fmt fmt = fmt_of_dxgi((uint32_t)bd.Format);
  Cam cam;   // (the camera the layer's points are drawn with; also places the game picture, screen space's frame)
  bool have_cam = l && present_cam(&cam);
  {
    double px, py, pw, ph;   // (hod.overlay.text_width's sizes: the picture the texts are sized by)
    picture(have_cam ? &cam : nullptr, (int)bd.Width, (int)bd.Height, &px, &py, &pw, &ph);
    g_bb_w.store((int)std::lround(pw)), g_bb_h.store((int)std::lround(ph));
  }
  Layout L;
  bool ok = false, plain = bd.Dimension == D3D12_RESOURCE_DIMENSION_TEXTURE2D && bd.SampleDesc.Count == 1;
  bool panel = false;
  if (t && fmt == FMT_NONE) {
    if (!c.fmt_logged && g_log) g_log("overlay: back buffer format %d not drawn on (the panel is not shown)", (int)bd.Format);
    c.fmt_logged = true;
  } else if (t && plain) {
    const GlyphSet* gs = panel_set((int)bd.Width, (int)bd.Height);
    panel = layout(*t, (int)bd.Width, (int)bd.Height, &L, gs);
    int bw = (int)bd.Width, bh = (int)bd.Height;
    const Cam* pc = have_cam ? &cam : nullptr;
    int right = panel && l ? panel_left(*l, pc, bw, bh, L) : 0;   // (0: nothing of the layer's under it)
    if (right) {
      Layout M;
      bool placed = false;
      if (right > 0 && layout(*t, bw, bh, &M, gs, 0, right) && !M.sx) {   // (left of the legend)
        // ...and under the game's own HUD if it reaches it (player 1's portrait, bars and wings, top left of the
        // picture: about (0, 0)-(364, 128) of its 1280x720 view; game run 2026-12-12, 1922x1112: the panel moved left
        // covered the HP bar), still left of the legend
        double hx, hy;
        to_bb(true, kHudRight, kHudBottom, pc, bw, bh, &hx, &hy);
        if (M.x < hx && M.y < hy) {
          Layout H;
          if (layout(*t, bw, bh, &H, gs, (int)std::ceil(hy) + 2 * M.s, right) && !H.sx && !panel_left(*l, pc, bw, bh, H))
            L = H, placed = true;
        } else {
          L = M, placed = true;
        }
      }
      if (!placed) {   // (no room on the left: below the legend; pushed off the bottom: where it was, over it)
        int below = panel_below(*l, pc, bw, bh, L);
        if (below > 0 && layout(*t, bw, bh, &M, gs, below)) L = M;
      }
    }
  }
  bool layer = l && plain && !c.gpu_failed;
  if (panel || layer) {
    uint32_t pitch = panel ? ((uint32_t)L.w * 4 + D3D12_TEXTURE_DATA_PITCH_ALIGNMENT - 1) & ~(D3D12_TEXTURE_DATA_PITCH_ALIGNMENT - 1) : 0;
    uint64_t need = panel ? (uint64_t)pitch * (uint64_t)L.h : 256;
    int si = c.next;
    Slot& s = c.slot[si];
    // (this slot's last work still on the GPU: no wait, this frame has no overlay; the slot is not touched)
    bool free = !s.fence_at || c.fence->GetCompletedValue() >= s.fence_at;
    if (free && slot_ready(c, s, need) && SUCCEEDED(s.alloc->Reset()) && SUCCEEDED(s.list->Reset(s.alloc, nullptr))) {
      bool any = false;
      if (layer) {
        static int seen_gw, seen_gh, seen_bw, seen_bh;   // (the game picture's size and place, logged when it changes)
        if (have_cam && g_log && ((int)cam.gw != seen_gw || (int)cam.gh != seen_gh || (int)bd.Width != seen_bw ||
                                  (int)bd.Height != seen_bh)) {
          seen_gw = (int)cam.gw, seen_gh = (int)cam.gh, seen_bw = (int)bd.Width, seen_bh = (int)bd.Height;
          double ox, oy, ex, ey;
          Cam z = {1, 0, 0, 0, 0, cam.gw, cam.gh, true};
          to_bb(false, 0, 0, &z, seen_bw, seen_bh, &ox, &oy);
          to_bb(false, cam.gw, cam.gh, &z, seen_bw, seen_bh, &ex, &ey);
          g_log("overlay: game picture %dx%d drawn at %.1f,%.1f %.1fx%.1f in the %dx%d back buffer", seen_gw, seen_gh, ox, oy,
                ex - ox, ey - oy, seen_bw, seen_bh);
        }
        any = gpu_draw(c, s, si, bb, bd, *l, have_cam ? &cam : nullptr);
      }
      uint8_t* map = nullptr;
      D3D12_RANGE none = {0, 0};
      if (panel && SUCCEEDED(s.upload->Map(0, &none, (void**)&map)) && map) {
        static uint8_t* scratch;   // (the image drawn in plain memory, then copied whole rows: the upload heap
        static size_t scratch_cap;  //  is write-combined; one compose at a time, before_present's busy flags)
        size_t row = (size_t)L.w * 4;
        if (scratch_cap < row * L.h) {
          if (scratch) HeapFree(GetProcessHeap(), 0, scratch);
          scratch = (uint8_t*)HeapAlloc(GetProcessHeap(), 0, row * L.h);
          scratch_cap = scratch ? row * L.h : 0;
        }
        if (scratch) {
          raster(*t, L, fmt, scratch, (uint32_t)row);
          for (int y = 0; y < L.h; y++) memcpy(map + (size_t)y * pitch, scratch + (size_t)y * row, row);
        } else {
          raster(*t, L, fmt, map, pitch);
        }
        D3D12_RANGE wr = {0, (SIZE_T)need};
        s.upload->Unmap(0, &wr);
        D3D12_TEXTURE_COPY_LOCATION src = {}, dst = {};
        src.pResource = s.upload;
        src.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        src.PlacedFootprint.Offset = 0;
        src.PlacedFootprint.Footprint.Format = bd.Format;
        src.PlacedFootprint.Footprint.Width = (UINT)L.w;
        src.PlacedFootprint.Footprint.Height = (UINT)L.h;
        src.PlacedFootprint.Footprint.Depth = 1;
        src.PlacedFootprint.Footprint.RowPitch = pitch;
        dst.pResource = bb;
        dst.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        dst.SubresourceIndex = 0;
        barrier(s.list, bb, D3D12_RESOURCE_STATE_PRESENT, D3D12_RESOURCE_STATE_COPY_DEST);
        s.list->CopyTextureRegion(&dst, (UINT)L.x, (UINT)L.y, 0, &src, nullptr);
        barrier(s.list, bb, D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_PRESENT);
        any = true;
      }
      if (any && SUCCEEDED(s.list->Close())) {
        ID3D12CommandList* lists[1] = {s.list};
        c.queue->ExecuteCommandLists(1, lists);
        s.fence_at = c.fence_next++;
        c.queue->Signal(c.fence, s.fence_at);
        c.next = (c.next + 1) % kRing;
        ok = true;
      } else if (any) {
        c.failed = true;   // (a list that won't close: this chain only calls through from now on)
      } else {
        s.list->Close();
      }
    }
  }
  bb->Release();   // (no reference kept: ResizeBuffers needs none outstanding)
  return ok;
}
// The compose step of a Present hook: the panel's text and the layer's list, the chain, one compose at a time per chain
static void before_present(IDXGISwapChain* sc) {
  SourceFn src = g_source.load(std::memory_order_relaxed);
  static Text t;    // (one Present at a time draws: the busy flags below; plain statics, no thread_local)
  static List l;
  AcquireSRWLockShared(&g_lk);
  Chain* c = chain_of(sc);
  if (c && InterlockedCompareExchange(&c->busy, 1, 0) == 0) {
    static volatile LONG text_busy;
    if (InterlockedCompareExchange(&text_busy, 1, 0) == 0) {
      if (!c->failed && !c->gpu_failed) {   // (the scripts may draw on the layer: hod.overlay.ready)
        DXGI_SWAP_CHAIN_DESC d = {};
        if (SUCCEEDED(sc->GetDesc(&d)) && !g_bb_w.load())   // (until a compose places the game picture: the buffer)
          g_bb_w.store((int)d.BufferDesc.Width), g_bb_h.store((int)d.BufferDesc.Height);
        g_layer_live.store(GetTickCount64(), std::memory_order_relaxed);
      }
      bool panel = src && src(&t);
      bool layer = snapshot(&l);
      if ((panel || layer) && compose(*c, sc, panel ? &t : nullptr, layer ? &l : nullptr))
        g_composed.fetch_add(1, std::memory_order_relaxed);
      InterlockedExchange(&text_busy, 0);
    }
    InterlockedExchange(&c->busy, 0);
  }
  ReleaseSRWLockShared(&g_lk);
}
static HRESULT STDMETHODCALLTYPE hk_present(IDXGISwapChain* sc, UINT sync, UINT flags) {
  auto real = (PresentFn)orig_of(true, sc, false);
  if (!real) return E_FAIL;
  if (!(flags & DXGI_PRESENT_TEST)) before_present(sc);
  return real(sc, sync, flags);
}
static HRESULT STDMETHODCALLTYPE hk_present1(IDXGISwapChain1* sc, UINT sync, UINT flags, const DXGI_PRESENT_PARAMETERS* p) {
  auto real = (Present1Fn)orig_of(true, sc, true);
  if (!real) return E_FAIL;
  if (!(flags & DXGI_PRESENT_TEST)) {
    IDXGISwapChain* base = nullptr;   // (the chains are keyed by the IDXGISwapChain pointer)
    if (SUCCEEDED(sc->QueryInterface(__uuidof(IDXGISwapChain), (void**)&base)) && base) {
      base->Release();
      before_present(base);
    }
  }
  return real(sc, sync, flags, p);
}

}  // namespace ovl
