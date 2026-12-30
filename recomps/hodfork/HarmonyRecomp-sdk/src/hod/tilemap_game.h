// openhod: the tile map's guest side (tilemap.h has the format and the host maths; HoD Tools
// LEVEL_EDITOR_FORK_SOURCE.md §2c has the RE).
//
// The stage manager (kStageManager) loads bg into slot 5 and fg into slot 6 (kind 3, arc). When slot 5's request names
// "<drive>:data/arc/<stage>_bg.arc" and "<stage>_bg.tmap" and "<stage>_fg.tmap" lie beside it, the stage is a tile map
// stage (Ensure, once per slot 5 request): the arcs are placeholders, and
// - the stage size getters (copy-ports of sub_82592800 / sub_82592868) return the map's size;
// - the layer draw (copy-port of sub_82593788) draws slots 5 and 6 from the loaded pages (DrawLayer), each a mesh
//   node of its own built and submitted with the game's calls (sub_82473390, sub_82472DC8);
// - the stage manager's state 3 (copy-port of sub_82592B18) runs the page pump (Pump): the pages around the camera
//   are requested through the game's own asynchronous load (sub_82595B40, kind 0 = DDS) from
//   game:\data\openhod_tilemap\<stage>_<layer>_p<col>_<row>.dds (<layer>_l<k>_p... for the pages of lod k,
//   tilemap.h), which a file provider laid over game: composes on read; finished pages get the fetch-constant setup sub_825955B8 gives the layers; pages leaving the ring are freed
//   a few frames later (sub_8222BCC8, sub_82594C30);
// - the zoom goes down to the whole stage in the view (sub_825989E8, no lower limit): the view is drawn from pages of the
//   finest lod that fits kRingCap. The page of the whole level stays loaded, and where a page isn't there yet (a zoom, a
//   fast move) the same spot is drawn from the pages of the next finer lod or a part of a coarser one (Cover);
// - the stage end (copy-port of sub_82594AA8) frees them all and takes the provider away (End).
// Nothing is drawn or loaded differently on a stage without .tmap files.
#pragma once

#include <cstdint>
#include <utility>
#include <vector>

#include <rex/ppc/context.h>

namespace rex::filesystem {
class IFileSystem;
}

namespace hod::tilemap {

inline constexpr uint32_t kStageManager = 0x8291D9C8;  // -> the stage manager
inline constexpr uint32_t kCamera = 0x8291D9B8;        // -> the camera / renderer: +664 zoom, +736 / +740 scroll
inline constexpr uint32_t kBackBufferW = 0x8291CFB8, kBackBufferH = 0x8291CFAC;  // u32 px
inline constexpr uint32_t kResources = 0x8291D9E8;     // -> the resource table: +8 records, 52 bytes each
inline constexpr uint32_t kHeapHolder = 0x828F5778;    // +44: the heap the request entries come from
inline constexpr uint32_t kMgrSlots = 56, kMgrLoaded = 72, kMgrNodeArg = 156;
inline constexpr uint32_t kSlotBg = 5, kSlotFg = 6;
inline constexpr double kMargin = 252;   // px the ring reaches beyond the view (a quarter page)
// Memory: a page is 5.3 MiB of the console's 512. The view of a layer takes at most kRingCap pages (a wider one is drawn
// from a coarser lod, it is never cut), both layers with what they still hold of the views before at most kResident
// (256 MiB; the largest level the stock game loads takes 320).
inline constexpr size_t kRingCap = 16;
inline constexpr size_t kResident = 48;
inline constexpr int kInFlight = 4;      // page loads at a time, both layers
inline constexpr int kLinger = 30;       // frames a page stays after it leaves the ring
inline constexpr int kFreeDelay = 4;     // frames between a page's last draw and its free
inline constexpr int kTries = 3;         // loads a page is asked for before it stays blank
inline constexpr int kRetryAfter = 120;  // frames before a failed page is asked for again

// The game's file system (host.cpp at title launch): where .tmap files are read and the pages' provider is laid. What is
// kept of a stage of the launch before is forgotten.
void SetFileSystem(rex::filesystem::IFileSystem* fs);

// The stage size getters' answer: true with the map's width (height) in px when the stage is a tile map stage.
bool Width(PPCContext& ctx, uint8_t* base, uint32_t* px);
bool Height(PPCContext& ctx, uint8_t* base, uint32_t* px);

// The layer draw of sub_82593788 for slot 5 / 6 at loc_825939F4 (registers as there: r30 the manager, r27 the slot,
// r26 the render list, f26 the depth, f31 / f30 the layer's origin, f25 the zoom, f27 1.0). True when the tile map drew
// the layer (the port then returns); every register is as it was.
bool DrawLayer(PPCContext& ctx, uint8_t* base);

// The page pump, each frame of stage state 3 (mgr: the stage manager). Every register is as it was.
void Pump(PPCContext& ctx, uint8_t* base, uint32_t mgr);

// ---- a script's changed blocks (stageorder/stageorder_game.cpp)
// Whether the running stage is drawn from its tiles, so that its blocks can change
bool Changeable();
// Each cell (y * w + x, ascending) shows another cell of the level as made, or nothing (kNoCell), in both layers. The loaded pages that show
// one are asked for again (Pump); until the new one is there the old one is drawn
void ShowCells(const std::vector<std::pair<uint32_t, uint32_t>>& cells);

// The stage end (the start of sub_82594AA8): frees every page and takes the provider away.
void End(PPCContext& ctx, uint8_t* base, uint32_t mgr);

}  // namespace hod::tilemap
