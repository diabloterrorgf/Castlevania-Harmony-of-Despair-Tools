// OpenHoD started without HoD Tools: the parts without the SDK (launcher.h).
#include "launcher.h"

#include "api/json.h"
#include "platform/platform.h"

namespace hod::launcher {

std::filesystem::path ToolsDirFromStamp(std::string_view stamp_text) {
  api::json::Value stamp;
  std::string error;
  if (!api::json::Parse(stamp_text, &stamp, &error) || !stamp.is_object()) return {};
  const api::json::Value* dir = stamp.Find("tools_dir");
  if (!dir || !dir->is_string() || dir->as_string().empty()) return {};
  // (UTF-8 in the file: the Mod Loader writes it with json.dump, non-ASCII escaped, so the parser gives UTF-8)
  const std::filesystem::path path = platform::Utf8Path(dir->as_string());  // (empty: not UTF-8, edited by hand)
  if (!path.is_absolute()) return {};
  return path.lexically_normal();
}

std::filesystem::path PickLauncher(const std::filesystem::path& dir,
                                   const std::function<bool(const std::filesystem::path&)>& exists) {
  if (dir.empty()) return {};
  for (const char* name : kLaunchers) {
    auto candidate = dir / name;
    if (exists(candidate)) return candidate;
  }
  return {};
}

}  // namespace hod::launcher
