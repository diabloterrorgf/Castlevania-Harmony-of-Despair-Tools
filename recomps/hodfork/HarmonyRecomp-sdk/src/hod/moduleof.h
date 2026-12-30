// OpenHoD: the module of a guest module handle (T-recomp-fork-enemy-slots step 6).
//
// The game keeps the handle that loading a DLC module gave in the object it made from it: an enemy stand-in at +62416
// (sub_82250B78), a shot wrapper at +376 (sub_8248DB90, sub_8248E1C8). A module built to run at any address lies
// elsewhere at each load, so the handle, never the object's address, says which module an object is of. The handle
// holds the module: while the object lives, the answer stays true.
#pragma once

#include <cstdint>
#include <string>

namespace hod::moduleof {

struct Module {
  std::string path;    // the guest path its line in modules.txt registered, lower case ("dll/enemy/dll_exbat.dll")
  uint32_t base = 0;   // where its image is now
  uint32_t size = 0;
  bool fixed = false;  // built for one clone slot: FixedAt
};

// Whether the module of `path` was built for the clone slot at `base`: it claimed that slot at launch. A module that
// runs at any address may be given an unclaimed slot's memory (slots::FreeRanges): not fixed there.
bool FixedAt(uint32_t base, const std::string& path);

// The module of a handle: `entry` is the host pointer of the loader entry the handle points to (readable; the caller
// checks). False: no loaded module with an image of its own (a kernel module, a stale or foreign pointer), or no title.
// Takes the object table's lock.
bool OfHandle(void* entry, Module* out);

}  // namespace hod::moduleof
