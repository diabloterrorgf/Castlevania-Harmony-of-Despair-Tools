/**
 ******************************************************************************
 * Xenia : Xbox 360 Emulator Research Project                                 *
 ******************************************************************************
 * Copyright 2020 Ben Vanik. All rights reserved.                             *
 * Released under the BSD license - see LICENSE in the root for more details. *
 ******************************************************************************
 *
 * @modified    Tom Clay, 2026 - Adapted for ReXGlue runtime
 */

#include "kernel/module_registry.h"

#include <algorithm>
#include <filesystem>
#include <mutex>
#include <ranges>
#include <utility>

#include <rex/ppc/image.h>
#include <rex/logging/log_category.h>
#include <rex/math.h>
#include <rex/platform/file.h>
#include <rex/ppc/call.h>
#include <rex/kernel/title_runtime.h>
#include <rex/kernel/types/status.h>
#include <rex/kernel/function_dispatcher.h>
#include <rex/kernel/object/module_object.h>
#include <rex/kernel/object/kernel_thread.h>
#include <rex/string/text.h>
#include <rex/string/path.h>
#include "kernel/title_state.h"

namespace rex::kernel {

namespace {

constexpr std::string_view kGamePartitionPath = "\\Device\\Harddisk0\\Partition1";

/** Guest addresses a module stores are split in two halves, and moving it changes the high one. */
constexpr u32 kModuleAlignment = 0x10000;

bool SameObject(const ObjectPin& a, const ObjectPin& b) {
  return &a.GetKernelObject() == &b.GetKernelObject();
}

}  // namespace

ModuleRegistry::ModuleRegistry(TitleRuntime& runtime, ObjectTable& table)
    : runtime_(runtime), table_(table) {}

X_HANDLE ModuleRegistry::AddKernel(X_HANDLE handle) {
  Result<X_HANDLE> owned = table_.Duplicate(handle);
  if (!owned) {
    return 0;
  }
  std::lock_guard lock(mutex_);
  kernel_modules_.push_back(*owned);
  return *owned;
}

bool ModuleRegistry::AddUser(X_HANDLE handle) {
  auto module = table_.Get<ModuleObject>(handle);
  if (!module) {
    return false;
  }
  for (X_HANDLE listed : GetUserModules()) {
    if (auto other = table_.Get<ModuleObject>(listed);
        other && rex::string::utf8_equal_case(other->path, module->path)) {
      return false;
    }
  }
  Result<X_HANDLE> owned = table_.Duplicate(handle);
  if (!owned) {
    return false;
  }
  std::lock_guard lock(mutex_);
  user_modules_.push_back(*owned);
  generation_.fetch_add(1, std::memory_order_acq_rel);
  return true;
}

bool ModuleRegistry::RemoveUser(X_HANDLE handle) {
  auto target = table_.Get(handle);
  if (!target) {
    return false;
  }
  X_HANDLE listed = 0;
  for (X_HANDLE candidate : GetUserModules()) {
    if (auto pin = table_.Get(candidate); pin && SameObject(pin, target)) {
      listed = candidate;
      break;
    }
  }
  if (!listed) {
    return false;
  }
  {
    std::lock_guard lock(mutex_);
    if (std::erase(user_modules_, listed) == 0) {
      return false;
    }
    generation_.fetch_add(1, std::memory_order_acq_rel);
  }
  CloseOwned(table_, listed);
  return true;
}

std::optional<X_HANDLE> ModuleRegistry::FindKernelModule(std::string_view name) {
  for (X_HANDLE handle : GetKernelModules()) {
    if (auto module = table_.Get<ModuleObject>(handle); module && module->IsNamed(name)) {
      return handle;
    }
  }
  return std::nullopt;
}

std::optional<X_HANDLE> ModuleRegistry::FindUserModule(std::string_view name) {
  for (X_HANDLE handle : GetUserModules()) {
    if (auto module = table_.Get<ModuleObject>(handle); module && module->IsNamed(name)) {
      return handle;
    }
  }
  return std::nullopt;
}

bool ModuleRegistry::IsKernelModule(std::string_view name) {
  return !name.empty() && FindKernelModule(name).has_value();
}

std::optional<X_HANDLE> ModuleRegistry::GetExecutable() const {
  std::lock_guard lock(mutex_);
  if (!executable_) {
    return std::nullopt;
  }
  return executable_;
}

void ModuleRegistry::SetExecutable(X_HANDLE handle) {
  X_HANDLE owned = 0;
  if (handle) {
    Result<X_HANDLE> duplicate = table_.Duplicate(handle);
    if (!duplicate) {
      return;
    }
    owned = *duplicate;
  }
  X_HANDLE previous = 0;
  {
    std::lock_guard lock(mutex_);
    previous = executable_;
    executable_ = owned;
  }
  if (previous) {
    CloseOwned(table_, previous);
  }
}

std::vector<X_HANDLE> ModuleRegistry::GetKernelModules() {
  std::lock_guard lock(mutex_);
  return kernel_modules_;
}

std::vector<X_HANDLE> ModuleRegistry::GetUserModules() {
  std::lock_guard lock(mutex_);
  return user_modules_;
}

bool ModuleRegistry::BeginLoad(std::string_view path) {
  std::lock_guard lock(mutex_);
  return loading_paths_.emplace(string::StringKeyIgnoreCase::Create(path)).second;
}

void ModuleRegistry::EndLoad(const std::string& path) {
  std::lock_guard lock(mutex_);
  loading_paths_.erase(string::StringKeyIgnoreCase(std::string_view(path)));
}

void ModuleRegistry::Shutdown() {
  std::vector<X_HANDLE> kernel;
  std::vector<X_HANDLE> user;
  X_HANDLE executable = 0;
  {
    std::lock_guard lock(mutex_);
    kernel.swap(kernel_modules_);
    user.swap(user_modules_);
    executable = std::exchange(executable_, 0);
  }
  for (X_HANDLE handle : std::views::reverse(user)) {
    CloseOwned(table_, handle);
  }
  if (executable) {
    CloseOwned(table_, executable);
  }
  for (X_HANDLE handle : std::views::reverse(kernel)) {
    CloseOwned(table_, handle);
  }
}

void ModuleRegistry::UnloadAll() {
  const std::vector<X_HANDLE> loaded = GetUserModules();
  for (X_HANDLE module : std::views::reverse(loaded)) {
    if (table_.Get<ModuleObject>(module)) {
      UnloadUserModule(module, false);
    }
  }
  Shutdown();
  size_t remaining;
  {
    std::lock_guard lock(recompiled_mutex_);
    remaining = module_libraries_.size();
    module_libraries_.clear();
  }
  if (remaining != 0) {
    REXSYS_ERROR("ModuleRegistry: {} recompiled libraries still loaded after module sweep",
                 remaining);
  }
}

void ModuleRegistry::DrainLibraries() {
  std::lock_guard lock(recompiled_mutex_);
  deferred_unload_libraries_.clear();
}

std::optional<X_HANDLE> ModuleRegistry::GetModule(std::string_view name, bool user_only) {
  if (name.empty()) {
    return GetExecutable();
  } else if (rex::string::utf8_equal_case(name, "kernel32.dll")) {
    return std::nullopt;
  }

  if (!user_only) {
    if (auto kernel_module = FindKernelModule(name)) {
      return kernel_module;
    }
  }

  std::string path(name);
  if (auto entry = StateOf(runtime_).GetFileSystem()->Stat(name)) {
    path = entry->absolute_path;
  }

  return FindUserModule(path);
}

Result<X_HANDLE> ModuleRegistry::RegisterKernelModule(X_HANDLE created) {
  const X_HANDLE owned = AddKernel(created);
  if (!owned) {
    return Err<X_HANDLE>(StatusError(X_STATUS_INVALID_HANDLE));
  }
  return owned;
}

Result<X_HANDLE> ModuleRegistry::FindImportLibrary(const ModuleObject& importer,
                                                   std::string_view importer_path,
                                                   const XEXModule::ImportLibrary& library,
                                                   bool call_entry) {
  for (X_HANDLE handle : GetUserModules()) {
    auto module = table_.Get<ModuleObject>(handle);
    if (module &&
        rex::string::utf8_equal_case(rex::string::utf8_find_base_name_from_guest_path(module->path),
                                     library.name)) {
      REXSYS_DEBUG("Import library '{}' of '{}' matched the loaded module '{}'", library.file_name,
                   importer.name, module->path);
      AcquireReference(*module);
      return handle;
    }
  }
  const std::string directory = rex::string::utf8_find_base_guest_path(importer_path);
  for (const std::string& candidate :
       {library.file_name, library.name + ".xex", library.name + ".dll"}) {
    const std::string path = rex::string::utf8_join_guest_paths(directory, candidate);
    if (!StateOf(runtime_).GetFileSystem()->Stat(path)) {
      continue;
    }
    REXSYS_DEBUG("Import library '{}' of '{}' matched the file '{}'", library.file_name,
                 importer.name, path);
    return LoadUserModule(path, call_entry);
  }
  std::vector<std::string> candidates;
  {
    std::lock_guard lock(mutex_);
    candidates = import_candidates_;
  }
  for (const std::string& candidate : candidates) {
    const std::string file_name = rex::string::utf8_find_name_from_guest_path(candidate);
    if (rex::string::utf8_equal_case(file_name, library.file_name) ||
        rex::string::utf8_equal_case(file_name, library.name + ".xex") ||
        rex::string::utf8_equal_case(file_name, library.name + ".dll")) {
      REXSYS_DEBUG("Import library '{}' of '{}' matched the listed file '{}'", library.file_name,
                   importer.name, candidate);
      return LoadUserModule(candidate, call_entry);
    }
  }
  REXSYS_ERROR("Import library '{}' of '{}' matches no loaded module or file", library.file_name,
               importer.name);
  return Err<X_HANDLE>(StatusError(X_STATUS_DLL_NOT_FOUND));
}

void ModuleRegistry::PatchImportSlot(u32 slot, u32 value) {
  auto* memory = StateOf(runtime_).GetAddressSpace();
  auto* heap = memory->LookupHeap(slot);
  const u32 page = slot & ~(heap->GetPageSize() - 1);
  u32 previous = 0;
  const bool unlocked =
      heap->Protect(page, heap->GetPageSize(), kMemoryProtectRead | kMemoryProtectWrite, &previous);
  *memory->TranslateVirtual<be_u32*>(slot) = value;
  if (unlocked) {
    heap->Protect(page, heap->GetPageSize(), previous);
  }
}

void ModuleRegistry::AcquireReference(ModuleObject& module) {
  std::lock_guard lock(load_count_mutex_);
  StateOf(runtime_)
      .GetAddressSpace()
      ->TranslateVirtual<X_LDR_DATA_TABLE_ENTRY*>(module.hmodule_ptr)
      ->load_count++;
}

std::optional<X_HANDLE> ModuleRegistry::AcquireRecompiledUser(const std::string& key) {
  for (X_HANDLE handle : GetUserModules()) {
    auto module = table_.Get<ModuleObject>(handle);
    if (!module || module->user.recompiled_key != key) {
      continue;
    }
    std::lock_guard lock(load_count_mutex_);
    auto* ldr_data = StateOf(runtime_).GetAddressSpace()->TranslateVirtual<X_LDR_DATA_TABLE_ENTRY*>(
        module->hmodule_ptr);
    if (ldr_data->load_count == 0) {
      return std::nullopt;
    }
    ldr_data->load_count++;
    return handle;
  }
  return std::nullopt;
}

void ModuleRegistry::ReleaseReference(X_HANDLE handle, bool call_entry) {
  auto module = table_.Get<ModuleObject>(handle);
  if (!module) {
    return;
  }
  bool last;
  {
    std::lock_guard lock(load_count_mutex_);
    auto* ldr_data = StateOf(runtime_).GetAddressSpace()->TranslateVirtual<X_LDR_DATA_TABLE_ENTRY*>(
        module->hmodule_ptr);
    last = (--ldr_data->load_count == 0);
  }
  if (last) {
    UnloadUserModule(handle, call_entry);
  }
}

void ModuleRegistry::ReleaseDependencies(ModuleObject& module, bool call_entry) {
  const std::vector<X_HANDLE> dependencies = std::move(module.user.dependencies);
  module.user.dependencies.clear();
  for (X_HANDLE dependency : std::views::reverse(dependencies)) {
    ReleaseReference(dependency, call_entry);
  }
}

X_STATUS ModuleRegistry::ResolveImports(ModuleObject& module, std::string_view path,
                                        bool call_entry) {
  const XEXModule* xex = module.GetXEX();
  if (!xex) {
    return X_STATUS_UNSUCCESSFUL;
  }
  for (const XEXModule::ImportLibrary& library : xex->GetImportLibraries()) {
    if (rex::kernel::ModuleFromName(library.name) || IsKernelModule(library.name)) {
      continue;
    }
    const Result<X_HANDLE> handle = FindImportLibrary(module, path, library, call_entry);
    if (!handle) {
      return ToXStatus(handle.error());
    }
    module.user.dependencies.push_back(*handle);
    auto dependency = table_.Get<ModuleObject>(*handle);
    if (!dependency) {
      return X_STATUS_DLL_NOT_FOUND;
    }
    for (const XEXModule::LibraryImport& import : library.imports) {
      const XEXModule* exporter = dependency->GetXEX();
      const u32 address =
          exporter ? exporter->GetExportAddress(static_cast<u16>(import.ordinal)) : 0;
      if (!address) {
        REXSYS_ERROR("Import of ordinal {} from '{}' by '{}' is not exported", import.ordinal,
                     library.file_name, module.name);
        return X_STATUS_DRIVER_ORDINAL_NOT_FOUND;
      }
      if (import.value_address) {
        PatchImportSlot(import.value_address, address);
      }
    }
  }
  return X_STATUS_SUCCESS;
}

PPCFunc* ModuleRegistry::ResolveExport(std::string_view library, u16 ordinal) {
  for (X_HANDLE handle : GetUserModules()) {
    auto module = table_.Get<ModuleObject>(handle);
    if (module && rex::string::utf8_equal_case(
                      rex::string::utf8_find_base_name_from_guest_path(module->path), library)) {
      const XEXModule* xex = module->GetXEX();
      const u32 address = xex ? xex->GetExportAddress(ordinal) : 0;
      return address ? StateOf(runtime_).GetFunctionDispatcher()->GetFunction(address) : nullptr;
    }
  }
  return nullptr;
}

struct ModuleRegistry::Placement {
  ModuleRegistry* registry;
  std::string key{}; /**< Set while placed_images_ or homes_ holds the key for this load. */
  ImageReservation image{};
  u32 table = 0; /**< Set while this load owns the function table's memory. */

  ~Placement() {
    auto* memory = StateOf(registry->runtime_).GetAddressSpace();
    if (image.base && !image.taken) {
      memory->LookupHeap(image.base)->Release(image.base);
    }
    if (table) {
      memory->LookupHeap(table)->Release(table);
    }
    if (!key.empty()) {
      std::lock_guard lock(registry->recompiled_mutex_);
      registry->placed_images_.erase(key);
      registry->homes_.erase(key);
    }
  }
};

bool ModuleRegistry::IsFree(u32 address, u32 size) {
  auto* memory = StateOf(runtime_).GetAddressSpace();
  const auto free_in = [&](u32 at) {
    auto* heap = memory->LookupHeap(at);
    HeapAllocation info{};
    return heap && heap->QueryRegionInfo(at, &info) && info.state == 0 && info.region_size >= size;
  };
  if (!free_in(address)) {
    return false;
  }
  const bool mirrored = address >= kImageRange.low && address <= kImageRange.high;
  return !mirrored || free_in(address + kMirrorOffset);
}

bool ModuleRegistry::PlaceAtHome(const rex::ppc::PPCMovableImage& image,
                                 const rex::ppc::PPCImage& info, const std::string& key,
                                 Placement& placement) {
  const u32 low = image.image_base;
  const u32 high = low + std::max(image.image_bytes, info.image_size) - 1;
  {
    // Another load of a module with this base may be under way that has no memory yet.
    std::lock_guard lock(recompiled_mutex_);
    for (const auto& [other, range] : homes_) {
      if (range.low <= high && low <= range.high) {
        return false;
      }
    }
    homes_.emplace(key, ModuleRange{low, high});
    placement.key = key;
  }
  const u32 table_bytes = (info.code_size + FunctionDispatcher::kThunkReserveSize) * 2;
  if (IsFree(low, high - low + 1) && IsFree(image.table_base, table_bytes) &&
      image.place(low, image.table_base)) {
    return true;
  }
  std::lock_guard lock(recompiled_mutex_);
  homes_.erase(key);
  placement.key.clear();
  return false;
}

u32 ModuleRegistry::AllocateInRange(const ModuleRange& range, u32 size) {
  auto* memory = StateOf(runtime_).GetAddressSpace();
  auto* heap = memory->LookupHeap(range.low);
  if (!heap) {
    return 0;
  }
  // The two image heaps show the same bytes and don't know each other's allocations. Both are asked
  // before anything is allocated, because an allocation may already write to the memory.
  const bool mirrored = range.low >= kImageRange.low && range.high <= kImageRange.high;
  auto* mirror = mirrored ? memory->LookupHeap(range.low + kMirrorOffset) : nullptr;
  // Returns how many bytes to skip from the address on, 0 when the memory is free.
  const auto blocked = [size](BaseHeap* in, u32 address) -> u32 {
    HeapAllocation info{};
    if (!in->QueryRegionInfo(address, &info)) {
      return size;
    }
    return info.state == 0 && info.region_size >= size ? 0 : std::max(info.region_size, 1u);
  };
  u64 address = range.low;
  while (address + size <= static_cast<u64>(range.high) + 1) {
    const u32 at = static_cast<u32>(address);
    u32 skip = blocked(heap, at);
    if (!skip && mirror) {
      skip = blocked(mirror, at + kMirrorOffset);
    }
    if (!skip) {
      // AllocRange takes free pages only, so an allocation another thread makes meanwhile is safe.
      // The high address is the start of a page, and no other block fits below it.
      u32 got = 0;
      if (heap->AllocRange(at, at + size - heap->GetPageSize(), size, kModuleAlignment,
                           kMemoryAllocationReserve | kMemoryAllocationCommit,
                           kMemoryProtectRead | kMemoryProtectWrite, /*top_down=*/false, &got)) {
        return got;
      }
      skip = kModuleAlignment;
    }
    address = rex::RoundUpPow2(address + skip, static_cast<u64>(kModuleAlignment));
  }
  return 0;
}

u32 ModuleRegistry::AllocateModuleMemory(u32 size) {
  auto* memory = StateOf(runtime_).GetAddressSpace();
  std::vector<ModuleRange> ranges;
  {
    std::lock_guard lock(recompiled_mutex_);
    ranges = module_ranges_;
  }
  for (const ModuleRange& range : ranges) {
    if (const u32 address = AllocateInRange(range, size)) {
      memory->Zero(address, size);
      return address;
    }
  }
  // The heap counts in the page that starts at the high address, so it gets the last block's start.
  u32 address = 0;
  if (!memory->LookupHeap(kSharedHeapRange.low)
           ->AllocRange(kSharedHeapRange.low, kSharedHeapRange.high & ~(kModuleAlignment - 1), size,
                        kModuleAlignment, kMemoryAllocationReserve | kMemoryAllocationCommit,
                        kMemoryProtectRead | kMemoryProtectWrite, /*top_down=*/true, &address)) {
    return 0;
  }
  memory->Zero(address, size);
  return address;
}

X_STATUS ModuleRegistry::PlaceModule(const RecompiledLibrary& recomp,
                                     const rex::platform::DynamicLibrary& library,
                                     const Mover& image, Placement& placement) {
  using GetImageInfoFn = const rex::ppc::PPCImage* (*)();
  const auto get_image_info = library.GetSymbol<GetImageInfoFn>("ReXGetModuleImage");
  const rex::ppc::PPCImage* info = get_image_info ? get_image_info() : nullptr;
  if (!image.image || !(image.move_file || image.move_image) || !image.place || !info) {
    REXSYS_FAIL(X_STATUS_UNSUCCESSFUL, "Relocatable library '{}' was built for another SDK",
                recomp.shared_lib_name);
  }
  {
    std::lock_guard lock(recompiled_mutex_);
    for (const auto& [key, placed] : placed_images_) {
      if (placed == image.image) {
        REXSYS_FAIL(X_STATUS_UNSUCCESSFUL,
                    "Library '{}' already serves the loaded module '{}', so '{}' can't load",
                    recomp.shared_lib_name, key, recomp.guest_path);
      }
    }
    placed_images_.emplace(recomp.guest_path, image.image);
    placement.key = recomp.guest_path;
  }

  // The thunk pool follows the code, and its addresses must belong to this module alone.
  constexpr u32 kThunkReserve = FunctionDispatcher::kThunkReserveSize;
  const u32 code_end = info->code_base - info->image_base + info->code_size;
  const u32 image_bytes = std::max(image.image_bytes, code_end + kThunkReserve);
  const u32 table_bytes = (info->code_size + kThunkReserve) * 2;
  if ((placement.image.base = AllocateModuleMemory(image_bytes))) {
    placement.table = AllocateModuleMemory(table_bytes);
  }
  if (!placement.table) {
    REXSYS_FAIL(X_STATUS_NO_MEMORY, "No guest memory left for module '{}' ({:X} + {:X} bytes)",
                recomp.guest_path, image_bytes, table_bytes);
  }
  placement.image.size = image_bytes;
  placement.image.move_file = image.move_file;
  placement.image.move_image = image.move_image;

  if (!image.place(placement.image.base, placement.table) || !(info = get_image_info()) ||
      info->image_base != placement.image.base || info->function_table_base != placement.table) {
    REXSYS_FAIL(X_STATUS_UNSUCCESSFUL, "Library '{}' refused the image base {:08X}",
                recomp.shared_lib_name, placement.image.base);
  }
  REXSYS_DEBUG("Module '{}' placed at {:08X}, function table at {:08X}", recomp.guest_path,
               placement.image.base, placement.table);
  return X_STATUS_SUCCESS;
}

Result<X_HANDLE> ModuleRegistry::LoadUserModule(std::string_view raw_name, bool call_entry) {
  auto name = rex::string::utf8_find_name_from_guest_path(raw_name);
  std::string path(raw_name);
  if (name == raw_name) {
    auto executable_module = table_.Get<ModuleObject>(GetExecutable().value_or(0));
    REX_ASSERT(executable_module);
    path = rex::string::utf8_join_guest_paths(
        rex::string::utf8_find_base_guest_path(executable_module->path), name);
  }

  if (auto existing = FindUserModule(path)) {
    AcquireReference(*table_.Get<ModuleObject>(*existing));
    return *existing;
  }
  if (!BeginLoad(path)) {
    REXSYS_WARN("LoadUserModule: '{}' already being loaded by another thread", path);
    return Err<X_HANDLE>(StatusError(X_STATUS_UNSUCCESSFUL));
  }

  struct LoadingMarkerGuard {
    ModuleRegistry* registry;
    const std::string& key;
    ~LoadingMarkerGuard() { registry->EndLoad(key); }
  } loading_guard{this, path};

  if (auto existing = FindUserModule(path)) {
    AcquireReference(*table_.Get<ModuleObject>(*existing));
    return *existing;
  }

  // A recompiled module is keyed by its guest path without the drive, and one recompiled library
  // serves one guest image. The key is claimed before the image is read, so a load that cannot have
  // the library never writes over the loaded image. When the key is held by a module that is
  // loaded, the same module reached through another drive (an official DLC module from two content
  // packages) is that module: it is handed back with one more load reference.
  auto recomp = FindRecompiledModule(path);
  const bool wires_recomp = recomp && !recomp->shared_lib_name.empty();
  if (wires_recomp) {
    bool inserted;
    {
      std::lock_guard lock(recompiled_mutex_);
      inserted =
          module_libraries_.emplace(recomp->guest_path, rex::platform::DynamicLibrary{}).second;
    }
    if (!inserted) {
      if (auto shared = AcquireRecompiledUser(recomp->guest_path)) {
        REXSYS_INFO("LoadUserModule: '{}' is the loaded recompiled module '{}'", path,
                    recomp->guest_path);
        return *shared;
      }
      REXSYS_ERROR("Recompiled module '{}' already loaded, refusing duplicate load",
                   recomp->guest_path);
      return Err<X_HANDLE>(StatusError(X_STATUS_UNSUCCESSFUL));
    }
  }
  bool wired_recomp = false;
  struct RecompiledKeyGuard {
    ModuleRegistry* registry;
    const std::string* key;
    const bool& wired;
    ~RecompiledKeyGuard() {
      if (key && !wired) {
        std::lock_guard lock(registry->recompiled_mutex_);
        registry->module_libraries_.erase(*key);
      }
    }
  } recomp_key_guard{this, wires_recomp ? &recomp->guest_path : nullptr, wired_recomp};

  // A relocatable library runs wherever guest memory is free, so the memory for its image and its
  // function table is taken before the file is read. What is still missing here is reported below.
  rex::platform::DynamicLibrary library_local;
  if (wires_recomp) {
    library_local.LoadNamed(recomp->shared_lib_name, rex::platform::SymbolResolution::kImmediate);
  }
  Placement placement{.registry = this};
  using GetRelocatableImageFn = const rex::ppc::PPCRelocatableImage* (*)();
  using GetMovableImageFn = const rex::ppc::PPCMovableImage* (*)();
  std::optional<Mover> mover;
  if (auto get_relocatable =
          library_local.GetSymbol<GetRelocatableImageFn>("ReXGetRelocatableImage")) {
    mover.emplace();
    if (const auto* image = get_relocatable();
        image && image->version == rex::ppc::PPCRelocatableImage::kVersion) {
      *mover = {image, image->image_bytes, image->move_file, nullptr, image->place};
    }
  } else if (auto get_movable =
                 library_local.GetSymbol<GetMovableImageFn>("ReXGetMovableImage")) {
    const auto get_info =
        library_local.GetSymbol<const rex::ppc::PPCImage* (*)()>("ReXGetModuleImage");
    const rex::ppc::PPCImage* info = get_info ? get_info() : nullptr;
    const auto* image = get_movable();
    const bool usable = image && image->version == rex::ppc::PPCMovableImage::kVersion &&
                        image->move_image && image->place && info;
    if (!usable || !PlaceAtHome(*image, *info, recomp->guest_path, placement)) {
      mover.emplace();
      if (usable) {
        *mover = {image, image->image_bytes, nullptr, image->move_image, image->place};
      }
    }
  }
  if (mover) {
    if (const X_STATUS placed = PlaceModule(*recomp, library_local, *mover, placement);
        XFAILED(placed)) {
      return Err<X_HANDLE>(StatusError(placed));
    }
  }
  const bool relocatable = placement.image.base != 0;

  const X_HANDLE created = ModuleObject::CreateUserModule(runtime_);
  if (!created) {
    return Err<X_HANDLE>(StatusError(X_STATUS_UNSUCCESSFUL));
  }
  auto module = table_.Get<ModuleObject>(created);
  X_STATUS status = module->LoadFromFile(runtime_, path, relocatable ? &placement.image : nullptr);
  if (XFAILED(status)) {
    CloseOwned(table_, created);
    return Err<X_HANDLE>(StatusError(status));
  }

  if (const X_STATUS imports = ResolveImports(*module, path, call_entry); XFAILED(imports)) {
    ReleaseDependencies(*module, call_entry);
    CloseOwned(table_, created);
    return Err<X_HANDLE>(StatusError(imports));
  }

  if (recomp) {
    module->user.recompiled_key = recomp->guest_path;
  }
  if (wires_recomp) {
    const std::string& lib_key = recomp->guest_path;

    if (!library_local) {
      REXSYS_ERROR("Failed to load shared library for module '{}'", recomp->pe_name);
    } else {
      auto register_func = reinterpret_cast<kernel::FunctionDispatcher::RegisterFn>(
          library_local.GetRawSymbol("ReXRegisterModule"));
      using GetImageInfoFn = const rex::ppc::PPCImage* (*)();
      auto get_image_info =
          reinterpret_cast<GetImageInfoFn>(library_local.GetRawSymbol("ReXGetModuleImage"));
      if (!register_func) {
        REXSYS_ERROR("ReXRegisterModule not found in '{}'", recomp->shared_lib_name);
      } else if (!get_image_info) {
        REXSYS_ERROR("ReXGetModuleImage not found in '{}'", recomp->shared_lib_name);
      } else {
        auto* xex = module->GetXEX();
        const auto* image_info = get_image_info();
        if (!xex) {
          REXSYS_ERROR("Recompiled module '{}' is not an XEX", recomp->pe_name);
        } else if (!image_info) {
          REXSYS_ERROR("ReXGetModuleImage returned null for '{}'", recomp->shared_lib_name);
        } else if (image_info->image_base != xex->GetBaseAddress() ||
                   image_info->image_size != xex->GetImageSize()) {
          REXSYS_ERROR(
              "Recompiled module '{}' layout does not match loaded XEX "
              "(DLL image={:08X}-{:08X}, XEX image={:08X}-{:08X})",
              recomp->pe_name, image_info->image_base,
              image_info->image_base + image_info->image_size, xex->GetBaseAddress(),
              xex->GetBaseAddress() + xex->GetImageSize());
        } else if (std::ranges::any_of(image_info->section_digest,
                                       [](u8 byte) { return byte != 0; }) &&
                   image_info->section_digest != xex->GetSectionDigest()) {
          REXSYS_ERROR(
              "Recompiled module '{}' was built from another executable, section digest {}, "
              "XEX {}",
              recomp->pe_name, ppc::FormatSectionDigest(image_info->section_digest),
              ppc::FormatSectionDigest(xex->GetSectionDigest()));
        } else if (!StateOf(runtime_).GetFunctionDispatcher()->InitializeFunctionTable(
                       image_info->code_base, image_info->code_size, image_info->image_base,
                       image_info->image_size, /*is_entrypoint=*/false,
                       image_info->function_table_base, /*table_allocated=*/relocatable)) {
          REXSYS_ERROR("InitializeFunctionTable failed for module '{}'", recomp->pe_name);
        } else {
          placement.table = 0;
          placement.key.clear();
          StateOf(runtime_).GetFunctionDispatcher()->RegisterModule(
              lib_key, image_info->code_base, register_func,
              image_info->recompiled_code ? image_info->recompiled_code() : std::span<const u8>());
          std::lock_guard lock(recompiled_mutex_);
          auto lib_it = module_libraries_.find(lib_key);
          REX_ASSERT(lib_it != module_libraries_.end());
          lib_it->second = std::move(library_local);
          wired_recomp = true;
        }
      }
    }

    if (!wired_recomp) {
      ReleaseDependencies(*module, call_entry);
      CloseOwned(table_, created);
      return Err<X_HANDLE>(StatusError(X_STATUS_UNSUCCESSFUL));
    }
  }

  if (!AddUser(created)) {
    if (wired_recomp) {
      DetachRecompiled(recomp->guest_path);
    }
    ReleaseDependencies(*module, call_entry);
    CloseOwned(table_, created);
    if (auto existing = FindUserModule(path)) {
      AcquireReference(*table_.Get<ModuleObject>(*existing));
      return *existing;
    }
    return Err<X_HANDLE>(StatusError(X_STATUS_UNSUCCESSFUL));
  }
  const X_HANDLE loaded = FindUserModule(module->path).value_or(0);

  if (module->user.is_dll_module && module->user.entry_point && call_entry) {
    if (!KernelThread::IsInThread()) {
      REXSYS_WARN("DllMain(DLL_PROCESS_ATTACH) skipped for '{}', not on a kernel thread",
                  module->name);
    } else {
      auto* thread = KernelThread::GetCallingThread();
      u64 args[] = {module->hmodule_ptr, 1 /* DLL_PROCESS_ATTACH */, 0};
      u64 dllmain_ret = StateOf(runtime_).GetFunctionDispatcher()->Execute(
          thread->GetThreadState(), module->user.entry_point, args, 3);
      if (static_cast<u32>(dllmain_ret) == 0) {
        REXSYS_ERROR("DllMain(DLL_PROCESS_ATTACH) returned FALSE for '{}', rolling back load",
                     module->name);
        UnloadUserModule(loaded, /*call_entry=*/false);
        return Err<X_HANDLE>(StatusError(X_STATUS_UNSUCCESSFUL));
      }
    }
  }

  return loaded;
}

void ModuleRegistry::DetachRecompiled(const std::string& key) {
  auto cleared_range = StateOf(runtime_).GetFunctionDispatcher()->UnregisterModule(key);
  if (cleared_range) {
    for (const std::vector<X_HANDLE>& handles : {GetKernelModules(), GetUserModules()}) {
      for (X_HANDLE listed : handles) {
        if (auto cached = table_.Get<ModuleObject>(listed)) {
          cached->InvalidateThunkCache(cleared_range->first, cleared_range->second);
        }
      }
    }
  }

  std::lock_guard lock(recompiled_mutex_);
  auto lib_it = module_libraries_.find(key);
  if (lib_it != module_libraries_.end()) {
    deferred_unload_libraries_.push_back(std::move(lib_it->second));
    module_libraries_.erase(lib_it);
  }
  placed_images_.erase(key);
  homes_.erase(key);
}

void ModuleRegistry::UnloadUserModule(X_HANDLE module_handle, bool call_entry) {
  auto module = table_.Get<ModuleObject>(module_handle);
  if (!module) {
    REXSYS_ERROR("UnloadUserModule: invalid module handle {:08X}", module_handle);
    return;
  }

  if (module->user.is_dll_module && module->user.entry_point && call_entry) {
    if (!KernelThread::IsInThread()) {
      REXSYS_WARN("DllMain(DLL_PROCESS_DETACH) skipped for '{}', not on a kernel thread",
                  module->name);
    } else {
      auto* thread = KernelThread::GetCallingThread();
      u64 args[] = {module->hmodule_ptr, 0 /* DLL_PROCESS_DETACH */, 0};
      StateOf(runtime_).GetFunctionDispatcher()->Execute(thread->GetThreadState(),
                                                         module->user.entry_point, args, 3);
    }
  }

  if (const std::string& key = module->user.recompiled_key; !key.empty()) {
    DetachRecompiled(key);
  }

  const bool found_module = RemoveUser(module_handle);
  if (found_module) {
    CloseOwned(table_,
               ModuleObject::HandleFromHModule(
                   StateOf(runtime_).GetAddressSpace()->TranslateVirtual(module->hmodule_ptr)));
  }
  ReleaseDependencies(*module, call_entry);

  if (!found_module) {
    REXSYS_ERROR("UnloadUserModule: module '{}' not found in the module registry", module->path);
  }
}

void ModuleRegistry::RegisterRecompiledModule(const char* pe_name, const char* guest_path,
                                              const char* shared_lib_name) {
  RecompiledLibrary info;
  info.pe_name = pe_name ? pe_name : "";
  info.guest_path = guest_path ? rex::string::NormalizeGuestPath(guest_path) : "";
  info.shared_lib_name = shared_lib_name ? shared_lib_name : "";

  std::optional<RecompiledLibrary> duplicate;
  {
    std::lock_guard lock(recompiled_mutex_);
    for (const auto& existing : recompiled_modules_) {
      if (existing.guest_path == info.guest_path) {
        duplicate = existing;
        break;
      }
    }
    if (!duplicate) {
      recompiled_modules_.push_back(info);
    }
  }

  if (duplicate) {
    REXSYS_ERROR(
        "RegisterRecompiledModule: duplicate guest_path '{}' (existing pe='{}', new pe='{}')",
        info.guest_path, duplicate->pe_name, info.pe_name);
    return;
  }

  REXSYS_DEBUG("Registered recompiled module: pe='{}' path='{}' lib='{}'", info.pe_name,
               info.guest_path, info.shared_lib_name);
}

void ModuleRegistry::AddModuleRange(u32 low, u32 high) {
  // Only whole blocks inside the range are used, because a module takes whole blocks.
  const u64 first = rex::RoundUpPow2(static_cast<u64>(low), static_cast<u64>(kModuleAlignment));
  const u64 end = (static_cast<u64>(high) + 1) & ~static_cast<u64>(kModuleAlignment - 1);
  if (first >= end) {
    REXSYS_WARN("AddModuleRange: {:08X}-{:08X} holds no 64 KiB block", low, high);
    return;
  }
  // From 0x90000000 on every address shows bytes of the image range or of physical memory.
  if (end - 1 > kVirtualEnd && (first < kImageRange.low || end - 1 > kImageRange.high)) {
    REXSYS_ERROR("AddModuleRange: {:08X}-{:08X} refused, its bytes belong to other memory", low,
                 high);
    return;
  }
  std::lock_guard lock(recompiled_mutex_);
  module_ranges_.push_back({static_cast<u32>(first), static_cast<u32>(end - 1)});
}

void ModuleRegistry::AddImportCandidate(std::string_view path) {
  std::lock_guard lock(mutex_);
  import_candidates_.emplace_back(path);
}

std::optional<ModuleRegistry::RecompiledLibrary> ModuleRegistry::FindRecompiledModule(
    std::string_view guest_path) {
  std::lock_guard lock(recompiled_mutex_);
  auto normalized = rex::string::NormalizeGuestPath(guest_path);
  static const std::string kNormalizedPartition =
      rex::string::NormalizeGuestPath(kGamePartitionPath) + "/";
  if (normalized.starts_with(kNormalizedPartition)) {
    normalized.erase(0, kNormalizedPartition.size());
  }
  for (const auto& info : recompiled_modules_) {
    if (info.guest_path == normalized) {
      return info;
    }
  }
  return std::nullopt;
}

}  // namespace rex::kernel
