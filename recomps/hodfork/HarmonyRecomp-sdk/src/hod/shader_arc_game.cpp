// OpenHoD: hands the game's shader set and the shipped pipeline seed to the SDK's shader pre-compile
// (rex/gpu/shader_precompile.h). See shader_arc.h.
#include "shader_arc_game.h"

#include <format>
#include <fstream>
#include <iterator>
#include <span>
#include <string>
#include <utility>
#include <vector>

#include <rex/filesystem/file.h>
#include <rex/filesystem/file_open.h>
#include <rex/filesystem/file_system.h>
#include <rex/gpu/shader_precompile.h>
#include <rex/hash.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "shader_arc.h"
#include "shader_list.h"

namespace hod::shader_arc {

namespace {

void Add(rex::gpu::PrecompileSource& source, std::vector<Shader> shaders) {
  for (Shader& shader : shaders) {
    rex::gpu::PrecompileShader& out = source.shaders.emplace_back();
    out.type = shader.pixel ? rex::xenos::ShaderType::kPixel : rex::xenos::ShaderType::kVertex;
    out.ucode = std::move(shader.ucode);
  }
}

// The vertex shaders the seed's pipelines name (shader_list.h), from shader.arc's entries and the loaded executable.
void AddListed(rex::gpu::PrecompileSource& source, const std::filesystem::path& file,
               const std::vector<Entry>& entries, rex::kernel::TitleRuntime& title) {
  std::ifstream in(file, std::ios::binary);
  if (!in) return;  // no seed shipped
  const std::string text((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
  std::string error;
  const auto list = ReadList(text, &error);
  if (!list) {
    REXLOG_WARN("openhod: shader seed: the shader list is {}, not used", error);
    return;
  }
  // (the title's GuestAddressSpace, as in game_fixes.cpp InstallGameFixes)
  const auto& memory = static_cast<const rex::kernel::GuestAddressSpace&>(title.GetGuestHeap());
  const auto exe = [&memory](uint32_t address, uint32_t size) -> std::span<const uint8_t> {
    if (address + size < address) return {};
    const auto* first = memory.TryTranslateVirtual<const uint8_t*>(address);
    const auto* last = memory.TryTranslateVirtual<const uint8_t*>(address + size - 1);
    return first && last ? std::span(first, size) : std::span<const uint8_t>();
  };
  std::vector<Shader> made = MakeListed(*list, entries, exe, [](std::span<const uint8_t> b) { return rex::HashXXH3(b); });
  REXLOG_INFO("openhod: shader seed: {} of {} vertex shaders made from the game's files", made.size(), list->size());
  Add(source, std::move(made));
}

}  // namespace

void AddToPrecompile(rex::kernel::TitleRuntime& title, const std::filesystem::path& exe_dir) {
  rex::gpu::SetPrecompileLabel("OpenHoD");
  rex::gpu::PrecompileSource source;
  source.name = "shader.arc";
  std::vector<Entry> entries;
  // Through the title's file system, so a mod's replacement archive is the one read.
  if (auto opened = title.GetFileSystem().Open("game:\\data\\arc\\shader.arc", rex::filesystem::OpenOptions{})) {
    const uint64_t size = opened->file->GetInfo().size;
    std::vector<uint8_t> bytes(static_cast<size_t>(size));
    auto read = opened->file->Read(bytes, 0);
    if (read && *read == bytes.size()) {
      std::vector<std::string> log;
      Add(source, ReadShaders(bytes, &log));
      if (auto read_entries = ReadArc(bytes)) entries = std::move(*read_entries);
      for (const auto& line : log) REXLOG_WARN("openhod: shader.arc: {}", line);
    } else {
      REXLOG_WARN("openhod: shader.arc: could not be read, the pre-compile builds only recorded pipelines");
    }
  } else {
    REXLOG_WARN("openhod: shader.arc: not found, the pre-compile builds only recorded pipelines");
  }
  // The shipped seed (tools/recompfork/shader_seed.py in HoD Tools; scripts/build.py copies shader_seed/ beside the
  // exe): pipeline descriptions and where the game's files hold their shaders, no game data. The SDK takes the file of its
  // graphics API and render path, skips the others, and skips one recorded with another version of its storage.
  const auto seed_dir = exe_dir / "shader_seed";
  source.pipeline_seeds = {seed_dir / "58410A7A.rtv.d3d12.xpso", seed_dir / "58410A7A.rov.d3d12.xpso",
                           seed_dir / "58410A7A.fbo.vk.xpso"};
  REXLOG_INFO("openhod: shader pre-compile: {} shaders from shader.arc", source.shaders.size());
  AddListed(source, seed_dir / "58410A7A.shaders.txt", entries, title);
  rex::gpu::AddPrecompileSource(std::move(source));
}

}  // namespace hod::shader_arc
