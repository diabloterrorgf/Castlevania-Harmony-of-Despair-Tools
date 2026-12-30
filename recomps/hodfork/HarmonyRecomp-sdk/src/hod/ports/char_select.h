// openhod: Character Select's ports, the parts that call the game (char_select.cpp; the rest of the select's state is
// src/hod/chars/select.h). Called by the copy-ports' edits (gen_copyport.py CS edits) on the game thread.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "../ids/uuid.h"

namespace hod::chars::select {

// The init's count (sub_82411668's port): the list is built for this object, the view (and the rows' own portrait
// paths) allocated on the game's heap and filled. Returns the row count (the stock case: `stock_count`, GameData+60).
// ctx is left as it came.
uint32_t Begin(PPCContext& ctx, uint8_t* base, uint32_t obj, uint32_t stock_count);
// The top row moved (sub_824132B0's port): rows leaving the resident window have their art freed, rows entering it
// have it loaded. Nothing with at most 16 rows (every row resident, as stock). ctx is left as it came.
void Window(PPCContext& ctx, uint8_t* base, uint32_t obj);
// The dtor (sub_82411840's port, after its art loops): the guest block freed, the session dropped.
void End(PPCContext& ctx, uint8_t* base, uint32_t obj);
// A body sprite as the page makes each row's (sub_82412F38), from a path in guest memory. 0: no memory.
uint32_t MakeBody(PPCContext& ctx, uint8_t* base, uint32_t path);

// The record maker's art sprintf (sub_8245D4A8's port; r3 the buffer, r4 the format, r5 the def id - 1, r30 the def):
// the stock sprintf, then its own art path (select.h OwnArtPath) in the buffer when the record being made has one (SetRecordArt), its package
// has the file and the slot (`slot`: length byte + 63) holds it.
void ArtSprintf(PPCContext& ctx, uint8_t* base, uint32_t slot);
// The character the record maker is making a record for now (the table build's thread; on = false: none).
void SetRecordArt(bool on, const ids::Uuid& u);

}  // namespace hod::chars::select
