// OpenHoD: game windows the fork's own code records for the game API (HoD Tools row T-sense-fork-char-select-menu;
// API 9 menu.screen). No SDK headers.
//
// The START system menu of a stage is a window object (vtable 0x821F4470, ctor sub_825AB0B0) that the stage manager's
// state machine (sub_82592B18) makes when a stage starts and registers with the window manager (sub_825A6818: the
// handle goes to stage manager +184). No global points to the object itself (Game-sense found it by a heap scan on
// the older PC build), so the state machine's copy-port (ports/stage_start.cpp, gen_copyport.py edit _STAGE_STARTWIN) notes it
// here. The object lives while its stage does: a reader checks a stage is on and the object's vtable word first.
#pragma once
#include <atomic>
#include <cstdint>

namespace hod::uiwin {

inline constexpr uint32_t kStartWindowVtable = 0x821F4470;

inline std::atomic<uint32_t> g_start_window{0};

// (the copy-port, right after sub_825AB0B0 returns: 0 when its allocation failed)
inline void NoteStartWindow(uint32_t obj) { g_start_window.store(obj, std::memory_order_relaxed); }

// The last START window noted (0: none yet). May be a freed object after its stage ended: check before reading.
inline uint32_t StartWindow() { return g_start_window.load(std::memory_order_relaxed); }

}  // namespace hod::uiwin
