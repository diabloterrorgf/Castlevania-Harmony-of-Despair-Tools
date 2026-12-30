// bcxkeep.h: which base-game copies keep their hodmods\baseclones.txt settings (hodproxy.cpp bcx_read_settings).
// A copy is kept when it has anything of its own: an AI (mode 1 or 2), sprites, a gravity, a boss poke, Gergoth's
// "keeps the floor", its own sounds (a "sound" line: its bank is loaded only by our think, so a dropped copy would get
// the stock factory and never load it, B-em-copy-sound-only-dropped), or it is a Dracula copy (its forms' net ids at
// our factory). Anything else is data only: the stock factory, as before these lines existed.
// Kept with nothing but sounds (mode 0), the copy runs as the stock enemy: our think runs the class's own think and,
// before it, the bank load (bcx_snd_think); nothing else of it changes. Its cues are played only by an AI script
// (`sound "NAME"`, own_sound), so without an AI its bank is loaded and nothing plays it.
// Test: tests/harness/test_bcxkeep.cpp (build_bcxkeep.cmd).
#pragma once

namespace bcxkeep {
template <class Cfg>
inline bool kept(const Cfg& cf, bool dracula) {
  return cf.mode || cf.sprites || cf.gravity != 1.0f || cf.boss >= 0 || cf.fall_done || cf.snd_n > 0 || dracula;
}
}  // namespace bcxkeep
