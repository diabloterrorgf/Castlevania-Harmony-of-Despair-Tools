// OpenHoD: the color picker with looks, the game's side (chars/looks_picker.h; looks_picker_game.cpp). Called by the edits in
// Character Select's copy-ports (gen_copyport.py _CS_*; char_select.cpp) on the game thread; ctx is left as it came.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "../chars/looks_picker.h"
#include "../chars/palette.h"

namespace hod::chars::looks::picker {

// A on a row, the saved color in obj+328: the picker's entries and its first entry (the chosen saved palette or look, else
// the color).
void Open(uint8_t* base, uint32_t obj);
// Whether this object's picker is open (it is for every character: false only without a row's character, and then the
// game's own code steps and draws it).
bool Active(uint32_t obj);
// State 1, before the game reads A (82411980 at loc_82411D6C): A on Custom, X and Y (looks_picker.h ActOf). True: the
// press was ours, the game reads nothing this frame.
bool Buttons(PPCContext& ctx, uint8_t* base, uint32_t obj);
// Before the update asks the lobby's member panel (sub_82400CF0; B-fork-palette-lobby-start): true when a button it would
// open on belongs to the palette page or the picker now, so the panel isn't asked this frame. Never while the panel is open.
// (Closed, the call only looks at START and Y: the members' coming and going is counted elsewhere.)
bool KeepsPanelShut(PPCContext& ctx, uint8_t* base, uint32_t obj, uint32_t panel);
// Whether the hint "Kick" (Y) above the member cards (sub_82400988) isn't true now, by the same rule: on the palette page or its
// yes/no window, and on an entry whose Y is the picker's (a saved palette). Not while the panel is open (its own hints then)
// and outside the picker.
bool KickNotTrue(uint8_t* base, uint32_t panel);
// The directions in the picker: true when the cursor went to another entry (the caller plays the game's sound).
bool Input(PPCContext& ctx, uint8_t* base, uint32_t obj);
// The commit, with the color written: the look is chosen, or with one of the 8 colors the character's look is dropped.
void Commit(uint8_t* base, uint32_t obj);
// Every tick: the sprites of the looks in and near the view; in the list (any way out of the picker) all are freed.
void Tick(PPCContext& ctx, uint8_t* base, uint32_t obj);
// The picker's draw, in sub_82412880's frame. False: no looks, the game draws.
bool Draw(PPCContext& ctx, uint8_t* base, uint32_t obj);
// The select object goes (its dtor).
void Close(PPCContext& ctx, uint8_t* base, uint32_t obj);
// A new launch: forgotten, nothing freed (the guest memory is gone).
void Reset();

// ---- the palette page (OPENHOD_CUSTOM_PALETTES.md section 3): its hooks, filled in by the page's work ----

struct Request {
  Act act = Act::kNone;  // kNew, kEdit or kDelete (kDelete: the game's yes/no window first)
  Uuid character;
  Entry from;  // kNew: the entry the new palette starts from (A on Custom: the one worn); kEdit, kDelete: the saved palette
};
// Called on the press, in the picker's update (game thread). nullptr (today): A on Custom, X and Y do nothing.
using Opener = void (*)(PPCContext& ctx, uint8_t* base, uint32_t obj, const Request& r);
void SetOpener(Opener fn);

// The page's save and delete (game thread, in Character Select; the one way a saved palette changes, section 2): the set
// changes (palette_game.h), the picker's entries are made anew and the cursor stands on the palette (deleted: on its base
// color). When what this PC's player wears changed (an edit of the palette worn, or its deletion: then OHLK's entry goes and
// the base color is worn), the lobby is told: the sender below first, then this PC's member record (5/0, 8247D6C8) as the
// game's commit sends it. False: not valid, or no such palette; nothing changed.
bool Save(PPCContext& ctx, uint8_t* base, uint32_t obj, palette::Palette p);
bool Delete(PPCContext& ctx, uint8_t* base, uint32_t obj, const Uuid& palette);
// The page itself (palette_page_game.cpp), set once by it; each hook may be null.
struct PageHooks {
  // State 1, before the picker reads a button (Buttons): true while the page or its yes/no window is open, and on the
  // frame it closes: the picker reads nothing then.
  bool (*update)(PPCContext& ctx, uint8_t* base, uint32_t obj) = nullptr;
  bool (*open)(uint32_t obj) = nullptr;  // the page or its yes/no window is open
  bool (*draw)(PPCContext& ctx, uint8_t* base, uint32_t obj) = nullptr;  // true: the page drew instead of the picker
  void (*tick)(PPCContext& ctx, uint8_t* base, uint32_t obj) = nullptr;
  void (*close)(PPCContext& ctx, uint8_t* base, uint32_t obj) = nullptr;  // the picker closes, any way: the page too
  void (*reset)() = nullptr;                                              // a new launch
  // The Custom entry: its picture in the cell whose cursor foot is (x, y), and its name.
  void (*custom_picture)(PPCContext& ctx, uint8_t* base, int x, int y) = nullptr;
  std::string (*custom_name)(PPCContext& ctx, uint8_t* base) = nullptr;
};
void SetPage(const PageHooks& hooks);

// The online work's (kind 11): the colors of `look` (nil: a plain color now) to the others, before the member record.
using WornSender = void (*)(PPCContext& ctx, uint8_t* base, const Uuid& look);
void SetWornSender(WornSender fn);

}  // namespace hod::chars::looks::picker
