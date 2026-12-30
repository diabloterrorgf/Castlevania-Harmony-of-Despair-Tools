// OpenHoD: the game's own finished picture as a file, on request (T-recomp-fork-vulkan-picture; HoD Map Editor
// docs/research/OPENHOD_VULKAN_PLAN.md A.5 step A2, A.8). The picture is the one the graphics driver hands to the
// window code: before it is scaled to the window, filtered for it, or drawn over by the overlay (notices, FPS line).
// So the same still screen gives the same file whatever the window's size, and the two graphics drivers can be compared
// pixel by pixel (HoD Map Editor tools/hodsense/hs_pictures.py).
//
// The game API's test command picture.save asks (api_commands.cpp), picture.state answers how it went. One picture at a
// time. File: <folder>\<name>.png, 16 bits a channel: the driver's 10 bits v as v << 6 | v >> 4, so nothing is
// rounded and v is the value >> 6. It is written under another name first: a file with its own name is whole.
//
// Game-free: the SDK's side (rex::gpu::RequestFramePicture) is handed in by harmonyrecomp_app.h, a fake one by the test.
#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <string>
#include <vector>

namespace hod::picture {

struct Picture {
  uint32_t width = 0, height = 0;
  std::vector<uint32_t> pixels;  // rows from the top; red in bits 0-9, green 10-19, blue 20-29
  bool is_8bpc = false;          // the driver finished it with 8 bits a channel
  std::string driver;            // "d3d12", "vulkan"
  std::string error;             // why there is none (pixels empty)
};

// Calls the given function once with the next finished picture, from any thread.
using Source = std::function<void(std::function<void(Picture)>)>;

// At boot: where pictures come from and the folder they go to (made with the first picture).
void Install(Source source, std::filesystem::path folder);

enum class Phase { kNone, kBusy, kDone, kFailed };

struct State {
  Phase phase = Phase::kNone;
  uint32_t id = 0;    // the request it belongs to (1, 2, ...)
  std::string name;   // as asked
  std::string file;   // the full path (UTF-8), kDone only
  uint32_t width = 0, height = 0;
  int bits = 0;       // 8 or 10, what the driver finished it with
  std::string driver;
  std::string why;    // kFailed only
};

// Asks for the next finished picture as <name>.png (an older file of that name is replaced). The request's id, or 0 with
// *why: "bad name" (1-64 of A-Z a-z 0-9 _ -), "busy" (one is on its way), "no source".
uint32_t Save(const std::string& name, std::string* why);
State Now();

// The PNG file's bytes (tests).
std::string Png(const Picture& p);

}  // namespace hod::picture
