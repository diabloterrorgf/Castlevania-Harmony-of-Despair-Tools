// openhod: opening another program, where the system has such a thing (a desktop). Apart from platform.h for
// shellapi.h alone.
#pragma once

#include <filesystem>
#include <string>

#include "platform.h"

#if defined(_WIN32)
#include <shellapi.h>
#elif defined(__linux__) && !defined(__ANDROID__)
#include <cerrno>
#include <fcntl.h>
#include <sys/wait.h>
#endif

namespace hod::platform {

// Where HoD Tools has a launcher to open (launcher.h kLaunchers): Windows and desktop Linux. No button anywhere else.
#if defined(_WIN32) || (defined(__linux__) && !defined(__ANDROID__))
inline constexpr bool kOpensPrograms = true;
#else
inline constexpr bool kOpensPrograms = false;
#endif

// Opens `file` as the file manager would: an .exe runs, a .cmd runs in its own console window. Normal priority (the
// shell's default class), its own folder as the working folder, no handle kept: it outlives the game. On Linux `file` is
// a shell script, run by /bin/sh in a session of its own. False with the reason in *why.
inline bool OpenProgram(const std::filesystem::path& file, std::string* why) {
#if defined(_WIN32)
  const std::wstring name = file.wstring();
  const std::wstring dir = file.parent_path().wstring();
  SHELLEXECUTEINFOW info{};
  info.cbSize = sizeof(info);
  info.fMask = SEE_MASK_NOASYNC | SEE_MASK_FLAG_NO_UI;
  info.lpVerb = L"open";
  info.lpFile = name.c_str();
  info.lpDirectory = dir.c_str();
  info.nShow = SW_SHOWNORMAL;
  if (ShellExecuteExW(&info)) return true;
  *why = "error " + std::to_string(GetLastError());
  return false;
#elif defined(__linux__) && !defined(__ANDROID__)
  const std::string name = file.string();
  const std::string dir = file.parent_path().string();
  if (access(name.c_str(), R_OK) != 0) {
    *why = "error " + std::to_string(errno);
    return false;
  }
  const long open_max = sysconf(_SC_OPEN_MAX);
  const int last_fd = open_max > 0 && open_max < 65536 ? static_cast<int>(open_max) : 65536;
  // (two forks: the script belongs to init, so the game neither waits for it nor leaves a zombie. Between fork and
  // exec only calls that are safe in a program with threads)
  const pid_t child = fork();
  if (child < 0) {
    *why = "error " + std::to_string(errno);
    return false;
  }
  if (child == 0) {
    setsid();
    const pid_t script = fork();
    if (script != 0) _exit(script < 0 ? 1 : 0);
    if (chdir(dir.c_str()) != 0) _exit(127);
    const int null = open("/dev/null", O_RDWR);
    for (int fd = 0; null >= 0 && fd < 3; fd++) dup2(null, fd);
    for (int fd = 3; fd < last_fd; fd++) close(fd);
    execl("/bin/sh", "sh", name.c_str(), static_cast<char*>(nullptr));
    _exit(127);
  }
  int status = 0;
  while (waitpid(child, &status, 0) < 0) {
    if (errno == EINTR) continue;
    return true;  // (someone else took its status: SIGCHLD ignored)
  }
  if (WIFEXITED(status) && WEXITSTATUS(status) == 0) return true;
  *why = "no new process";
  return false;
#else
  (void)file;
  *why = "not on this system";
  return false;
#endif
}

}  // namespace hod::platform
