// OpenHoD: the save's page byte of the equipment menu (model +9528 + (c - 1) * 15 + slot) and the mods' weapon category
// pages past it (wcat.h; row T-recomp-fork-nolimit-weapon-categories).
//
// [code] The popup's choice sub_823EB730 stores the page there (its one writer), and the row build sub_823EAC40 opens the
// row on it: at the menu's start, and again whenever the row changes. The menu itself keeps the page in a word. A mod
// page past 255 doesn't fit the byte, so the byte gets 0, the first page ("All"), and the page is kept here until the
// equipment page is opened again (sub_823EF520, wcat_game.cpp): it comes back while the menu is in use, and the
// next time the row opens on the first page. A page that fits is stored as the game stores it.
// The key is the byte's address as the stock code computes it (before rowblocks.h RowEA): one per character and slot.
//
// Header only, no SDK headers: chars_wide_gen.cpp (wide_sites.py VALUE_SITES) includes it, also in the tests.
#pragma once

#include <atomic>
#include <cstdint>
#include <map>
#include <mutex>

namespace hod::items::wcat {

namespace page_detail {
inline std::atomic<uint32_t> g_mod_end{0};  // one past the last mod page (Set, wcat.cpp); 0: no mod pages
inline std::mutex g_mu;
inline std::map<uint32_t, uint32_t> g_open;  // the byte's address -> the page it can't hold
}  // namespace page_detail

// The byte to store at `ea` for the chosen page.
inline uint8_t PageByte(uint32_t ea, uint32_t page) {
  using namespace page_detail;
  const uint32_t end = g_mod_end.load(std::memory_order_relaxed);
  if (!end) return static_cast<uint8_t>(page);  // (as the game)
  std::lock_guard lock(g_mu);
  g_open.erase(ea);
  if (page <= 0xFF || page >= end) return static_cast<uint8_t>(page);
  g_open[ea] = page;
  return 0;
}

// The page the row opens on: the byte `byte` at `ea`, or the page kept for it since the menu was opened.
inline uint32_t PageOf(uint32_t ea, uint8_t byte) {
  using namespace page_detail;
  if (byte) return byte;
  std::lock_guard lock(g_mu);
  const auto it = g_open.find(ea);
  return it == g_open.end() ? 0 : it->second;
}

// The equipment page is opened: only the bytes count.
inline void ForgetOpenPages() {
  std::lock_guard lock(page_detail::g_mu);
  page_detail::g_open.clear();
}

}  // namespace hod::items::wcat
