// openhod: whether the game still has memory for a mod's next sprite draw (T-recomp-fork-draws-memory).
//
// The game's sprite draw 823D2648 takes 720 bytes for each picture from the renderer's allocator (826151C0: the title's
// process heap) and writes through the result without a look; the frame's command lists take up to 370 more. A mod may draw
// any number a frame, so the memory left is looked at before its draws, once every kEvery of them, and counted down between.
// There is no count: a list that draws without end stops where kKeep is left, and goes on in the next frame when some is
// back. A list's first kShare pictures a pass may use of what is kept, down to kFloor: one mod's flood takes no other
// mod's draws.
//
// A picture that has its memory must also find room in the frame when it is recorded, else the game leaves it out without
// a word, and which one is chance (B-fork-draw-flood-drops-others): 80 bytes of the frame's vertex buffers, and command
// lists (listchain.h), which come from free pages only, not from what the title's heap holds. FramePictures says how many
// pictures that is. What one list draws past its share ends where the game's own and the other lists' shares begin: as many
// as those asked for in the last frame, at least an eighth, at most half of the frame. The share is kFrameShare here.
#pragma once

#include <algorithm>
#include <cstdint>

namespace bhfork {

struct FrameRoom {
  uint64_t bytes = 0;            // for the pictures themselves
  uint64_t pictures = ~0ull;     // what one frame can show in all
  uint64_t asked = 0;            // the vertex bytes the last recorded frame asked for, the mods' pictures among them
};

struct DrawRoom {
  static constexpr uint32_t kEvery = 4096, kShare = 4096, kFrameShare = 8192;
  static constexpr uint64_t kPicture = 720, kCommands = 370, kVertices = 80;
  static constexpr uint64_t kKeep = 64u << 20, kFloor = 16u << 20;
  uint32_t frame = 0xFFFFFFFF, left = 0;  // left: draws until the next look
  uint64_t have = 0, drawn = 0;           // bytes at the last look, less what was drawn since; this frame's pictures
  uint64_t most = 0, own = 0;             // FrameRoom::pictures at the last look; the pictures of a frame that are not mods'
  uint64_t shares = 0, shares_before = 0;  // the lists' first kFrameShare, asked for in this frame and in the last
  uint64_t before = 0;                    // the last frame's drawn
  bool full = false, was_full = false;    // the last no: the frame's room, not the memory; one in this frame was

  // vertices: the bytes of a frame's vertex buffers (0: not known). ready: command bytes the lists of a frame hold already.
  // pages: free bytes for more lists; leave: what must stay of them. Two sets of lists take turns, and a list keeps
  // a part of itself back (an eighth of the game's size)
  static uint64_t FramePictures(uint64_t vertices, uint64_t ready, uint64_t pages, uint64_t leave) {
    constexpr uint64_t kOthers = 4u << 20;   // (what the other recorders may take: listchain.cpp FrameBegin)
    const uint64_t more = pages > leave ? (pages - leave) / 2 / 8 * 7 : 0;
    const uint64_t lists = (ready + (more > kOthers ? more - kOthers : 0)) / kCommands;
    return vertices ? std::min(vertices / kVertices, lists) : lists;
  }

  // at: the pictures this list has drawn in this pass. measure(): the FrameRoom now.
  template <class Measure>
  bool Ask(uint32_t now, uint32_t at, Measure measure) {
    if (now != frame) {
      before = now == frame + 1 ? drawn : 0, shares_before = shares;
      if (have < 2 * kKeep || before > kEvery || was_full) left = 0;  // (near an end: once more each frame)
      frame = now, drawn = 0, shares = 0, was_full = false;
    }
    if (left == 0) {
      const FrameRoom r = measure();
      have = r.bytes, most = r.pictures, left = kEvery;
      own = r.asked / kVertices > before ? r.asked / kVertices - before : 0;
    }
    if (at < kFrameShare) ++shares;
    full = false;
    if (at < kShare ? have < kFloor : have < kKeep + drawn * kCommands) return false;
    if (drawn + own + Kept(at) >= most) {
      if (at < kFrameShare) shares += kFrameShare - at - 1;  // (how many more it wanted nobody knows)
      return full = was_full = true, false;
    }
    --left, ++drawn;
    have -= std::min(have, kPicture);
    return true;
  }

 private:
  // The room the other lists' shares still need in this frame, for a list past its own
  uint64_t Kept(uint32_t at) const {
    if (at < kFrameShare) return 0;
    const uint64_t others = shares - std::min<uint64_t>(shares, kFrameShare);  // (asked for already, not by this list)
    const uint64_t keep = std::min(std::max(most / 8, shares_before), most / 2);
    return keep - std::min(keep, others);
  }
};

// The game's own (bh_host.cpp). One caller at a time (features.h: g_bh_art_lk).
bool draw_room(uint8_t* base, uint32_t at);
inline bool draw_room(uint8_t* base, uint32_t /*g_frame_no*/, uint32_t at) { return draw_room(base, at); }  // (features.h)

}  // namespace bhfork
