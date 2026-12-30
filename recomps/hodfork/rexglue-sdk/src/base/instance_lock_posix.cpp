/**
 * @file        base/instance_lock_posix.cpp
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include <rex/platform/process.h>

#include <rex/platform/file.h>

#include <cerrno>
#include <format>
#include <string>
#include <string_view>

#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>

namespace rex::platform {

struct detail::LockHandle {
  i32 fd = -1;
  ~LockHandle() {
    if (fd >= 0) {
      flock(fd, LOCK_UN);
      close(fd);
    }
  }
};

Result<InstanceLock> InstanceLock::Acquire(std::string_view name) {
  const std::string runtime_dir = GetEnvironmentValue("XDG_RUNTIME_DIR").value_or("");
#if REX_PLATFORM_ANDROID
  // There is no /tmp. An app locks in its own folder (SetAppFolder), a shell in /data/local/tmp.
  std::error_code error;
  const std::string temp_dir = IsPackagedApp()
                                   ? GetUserFolder().string()
                                   : std::filesystem::temp_directory_path(error).string();
  const std::string_view directory = runtime_dir.empty() ? temp_dir : runtime_dir;
#else
  const std::string_view directory = runtime_dir.empty() ? std::string_view("/tmp") : runtime_dir;
#endif
  const std::string path = std::format("{}/rex-{}.lock", directory, name);
  const i32 fd = open(path.c_str(), O_RDWR | O_CREAT | O_CLOEXEC, 0600);
  if (fd < 0) {
    return Err<InstanceLock>(ErrorCategory::kPlatform, std::format("cannot open {}", path));
  }
  if (flock(fd, LOCK_EX | LOCK_NB) != 0) {
    close(fd);
    return Err<InstanceLock>(ErrorCategory::kPlatform,
                             std::format("another instance holds '{}'", name), EWOULDBLOCK);
  }
  auto handle = std::make_unique<detail::LockHandle>();
  handle->fd = fd;
  return InstanceLock(std::move(handle));
}

InstanceLock::InstanceLock(std::unique_ptr<detail::LockHandle> handle)
    : handle_(std::move(handle)) {}
InstanceLock::InstanceLock(InstanceLock&&) noexcept = default;
InstanceLock& InstanceLock::operator=(InstanceLock&&) noexcept = default;
InstanceLock::~InstanceLock() = default;

}  // namespace rex::platform
