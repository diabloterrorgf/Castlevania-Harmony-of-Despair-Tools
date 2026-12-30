// openhod: the chapter's title under its number on Host Lobby's form (T-recomp-fork-lobby-form-title; the user, 27 Dec 2026: "can we
// add the Chapter's title name below the number so the host doesnt have to guess?").
//
// The title is the stage list's own (an entry's text at +12, which the game made for its language when it read the stage): what the
// team's page and Select a Chapter show, for the game's chapters, a DLC's and a level from HoD Tools alike. One line, or two of the
// same size: broken where the title's own line break is when that fits, else where the two come out most alike; then narrower, down to
// kNarrowest, then cut with "...". Letters the font hasn't got are left out. No title, or a title with no letter left: nothing.
//
// Two text widgets of ours, kept here with the page they belong to, look like the row's value and stand under it, wherever that is.
//   sub_824031D8  the page is made      -> ours too
//   sub_82403AF8  the draw (make_ports.py) -> the title of the chapter the form stands on now; hidden with the row
//   sub_824032C0  the page ends         -> ours first
#pragma once

#include <algorithm>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include <rex/ppc/context.h>

namespace hod::formtitle {

inline constexpr float kNarrowest = 0.7f;

struct Lines {
  std::string first, second;  // UTF-8; second empty: one line
  float narrow = 1;           // times the width a letter has otherwise
  bool operator==(const Lines&) const = default;
};
// `width`: a letter's width in the font, negative: it has none. `room`: a line's, in the same units.
Lines Lay(const std::string& title, const std::function<int(uint32_t)>& width, float room);

// The page's draw, each frame (`data`: the page's data block).
void Draw(PPCContext& ctx, uint8_t* base, uint32_t data);
// A new launch: its guest memory has none of the last one's widgets.
void NewLaunch();

}  // namespace hod::formtitle
