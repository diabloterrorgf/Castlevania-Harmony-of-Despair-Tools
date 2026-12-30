// harmonyrecomp - what the game was doing, for the crash log (T-recomp-fork-crash-context).
//
// Two things a crash report (crash_log.cpp) lists beside the frames:
// - the mods of this start: hodmods\active_mods.txt beside the exe (the Mod Loader writes it at each start of an
//   OpenHoD build) and the behaviour engine's and feature hub's lists (HOD_BEHAVIOUR, HOD_FEATURES), copied into
//   fixed buffers once at boot (Snapshot);
// - the last calls into mod code and the game API: a ring of kSlots fixed-size records. The behaviour engine notes
//   each outermost entry into a mod's Lua or WebAssembly code (bh_dbgstats.h EntryNotes, set by bh_host.cpp) and
//   the game API each command it runs (api.cpp RunCall). Begin gives a token, End marks the record finished: a
//   record still open at the crash is a call that was running then.
//
// Begin/End never allocate or lock (an atomic counter picks the slot; a per-slot sequence number says when the
// record is whole), so they are safe on any thread at any time. Write runs inside the crash handler: it only reads
// the fixed buffers and prints with fprintf.

#pragma once

#include <cstddef>
#include <cstdint>
#include <cstdio>

namespace harmony::crashctx {

inline constexpr int kSlots = 64;           ///< calls kept (a power of two)
inline constexpr int kModLen = 48;          ///< a mod id, cut to fit
inline constexpr int kLabelLen = 48;        ///< an entry's label (event, export or API function name), cut to fit

/** Where a noted call went. */
enum Source : char {
  kApi = 'A',   ///< a game API function (mod = "api")
  kLua = 'L',   ///< a Lua mod's entry (handler, timer, load, ...)
  kWasm = 'W',  ///< a WebAssembly mod's entry (an export)
};

/**
 * Notes a call starting on this thread. mod and label are copied (null reads as ""). A call the same thread just
 * finished with the same source, mod and label is counted on that record instead of taking a new one, so a
 * per-frame poll does not push the rest out. Returns the token for End (never 0).
 */
uint32_t Begin(char source, const char* mod, const char* label);

/** Marks the call finished. A token whose record was reused since is ignored. 0 is ignored. */
void End(uint32_t token);

/** A list written longer than this before the game started is likely an earlier start's (another launcher). */
inline constexpr int64_t kStaleModsSeconds = 600;

/**
 * Copies this start's mod lists, of any length: the text of active_mods (len bytes; null = no file) and the two
 * environment lists (null = not set). age_seconds: how long before the game started the file was written (the report warns past
 * kStaleModsSeconds). Called once at boot before any crash can be reported; a later call replaces them.
 */
void SetMods(const char* active_mods, size_t len, const char* behaviour_env, const char* features_env,
             int64_t age_seconds = 0);

/**
 * Writes the "mods:" and "last calls:" sections. crash_thread: the faulting thread's id (its open calls are marked
 * as the ones the crash came from). At most `max_calls` of the newest records, oldest first.
 */
void Write(std::FILE* f, uint32_t crash_thread, int max_calls = kSlots);

/** Tests: forget every record and list. */
void ResetForTest();

}  // namespace harmony::crashctx
