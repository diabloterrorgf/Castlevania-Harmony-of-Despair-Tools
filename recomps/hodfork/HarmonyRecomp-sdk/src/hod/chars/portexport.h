// openhod: the mod host's function that a module's port asks, by the name the game program exports it under
// (platform/programexport.h). A port keeps what it gets in a static, so this runs once for each port of a module.
//
// Without the function the port runs as the stock code. Off Windows that is written to the log: there the lookup depends on
// how the system loaded the game. On Windows the program's exports are always found, so nothing is added.
#pragma once

#include "../platform/programexport.h"

#if !defined(_WIN32) && !defined(HOD_PORT_EXPORT_MISSING)  // (the test names its own)
#include <rex/logging/log_category.h>
#define HOD_PORT_EXPORT_MISSING(port, name)                                                                          \
  REXLOG_ERROR("openhod: {}: the game's function {} was not found, so this part runs as in the stock game", port, name)
#endif

namespace openhod {
template <class Fn>
inline Fn PortExport([[maybe_unused]] const char* port, const char* name) {
  const Fn fn = reinterpret_cast<Fn>(ProgramExport(name));
#if !defined(_WIN32)
  if (!fn) HOD_PORT_EXPORT_MISSING(port, name);
#endif
  return fn;
}
}  // namespace openhod
