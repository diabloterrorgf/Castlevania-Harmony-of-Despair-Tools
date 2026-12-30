// Runs on an Android device against an installed SDK package: the shared and static libraries link and
// load, and the parts written for Android work. Prints one line per check, and "all passed" at the end.
// Arguments: the folder the libraries are in, as a full path; then recompiled modules to load (CheckModule).

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include <rex/kernel/export.h>
#include <rex/kernel/function_dispatcher.h>
#include <rex/kernel/heap.h>
#include <rex/memory/virtual_memory.h>
#include <rex/platform/dynlib.h>
#include <rex/platform/thread.h>
#include <rex/ppc/context.h>
#include <rex/ppc/image.h>
#include <rex/version.h>

// The package has the static library, not its header.
extern "C" void* tlsf_create_with_pool(void* memory, size_t bytes);
extern "C" void* tlsf_malloc(void* heap, size_t bytes);

namespace {

int g_failed = 0;

void Check(bool ok, const char* what) {
  std::printf("%s  %s\n", ok ? "ok    " : "FAILED", what);
  g_failed += ok ? 0 : 1;
}

rex::platform::Fiber* g_main = nullptr;
int g_caught = 0;

void ThrowingFiber(void* argument) {
  try {
    throw *static_cast<int*>(argument);
  } catch (int value) {
    g_caught = value;
  }
  rex::platform::Fiber::SwitchTo(g_main);
}

/** Counts what a module registers and keeps two of its functions. */
class Registrar final : public rex::kernel::IFunctionRegistrar {
 public:
  Registrar(rex::u32 store, rex::u32 load) : store_(store), load_(load) {}

  bool SetFunction(rex::u32 address, PPCFunc* function) override {
    ++count;
    lowest = std::min(lowest, address);
    highest = std::max(highest, address);
    store = address == store_ ? function : store;
    load = address == load_ ? function : load;
    return true;
  }

  int count = 0;
  rex::u32 lowest = ~rex::u32{0};
  rex::u32 highest = 0;
  PPCFunc* store = nullptr;
  PPCFunc* load = nullptr;

 private:
  rex::u32 store_;
  rex::u32 load_;
};

/**
 * Loads a recompiled module, moves it when it can run anywhere, and takes its functions.
 *
 * @param argument "library", or "library,store,load" with the guest addresses of 2 functions: the
 *     first stores the low byte of r4 in an object at r3, the second returns that byte.
 */
void CheckModule(const std::string& argument) {
  const size_t comma = argument.find(',');
  const std::string path = argument.substr(0, comma);
  std::printf("module %s\n", path.substr(path.rfind('/') + 1).c_str());
  unsigned store = 0;
  unsigned load = 0;
  if (comma != std::string::npos) {
    Check(std::sscanf(argument.c_str() + comma, ",%x,%x", &store, &load) == 2, "two addresses");
  }
  rex::platform::DynamicLibrary library;
  if (!library.Load(path, rex::platform::SymbolResolution::kImmediate)) {
    Check(false, library.GetLastError().c_str());
    return;
  }
  const auto get_image =
      library.GetSymbol<const rex::ppc::PPCImage* (*)()>("ReXGetModuleImage");
  const auto register_functions =
      library.GetSymbol<void (*)(rex::kernel::IFunctionRegistrar*)>("ReXRegisterModule");
  Check(get_image && register_functions, "it is loaded and has both entry points");
  if (!get_image || !register_functions) {
    return;
  }
  if (const auto get_relocatable =
          library.GetSymbol<const rex::ppc::PPCRelocatableImage* (*)()>("ReXGetRelocatableImage")) {
    constexpr rex::u32 kBase = 0x8A120000;
    constexpr rex::u32 kTable = 0x8B000000;
    const auto* moved = get_relocatable();
    Check(moved && moved->version == rex::ppc::PPCRelocatableImage::kVersion &&
              moved->place(kBase, kTable) && get_image()->image_base == kBase &&
              get_image()->function_table_base == kTable,
          "it runs at an address of our choice");
  }
  const rex::ppc::PPCImage& image = *get_image();
  Registrar functions(store, load);
  register_functions(&functions);
  std::printf("        %d functions, 0x%08X to 0x%08X\n", functions.count, functions.lowest,
              functions.highest);
  Check(functions.count > 0 && functions.lowest >= image.code_base &&
            functions.highest < image.code_base + image.code_size,
        "its functions lie in its image");
  if (!store || !load) {
    return;
  }
  Check(functions.store && functions.load, "it registers the two functions");
  if (!functions.store || !functions.load) {
    return;
  }
  rex::kernel::GuestAddressSpace guest;
  Check(guest.Initialize(), "guest memory is mapped");
  const rex::u32 object = guest.SystemHeapAlloc(0x10000);
  auto run = [&](PPCFunc* function, rex::u32 value) {
    PPCContext context{};
    context.r3.u64 = object;
    context.r4.u64 = value;
    function(context, guest.GetVirtualMembase());
    return context.r3.u32;
  };
  run(functions.store, 0x5A);
  const rex::u32 first = run(functions.load, 0);
  run(functions.store, 0xC3);
  Check(object && first == 0x5A && run(functions.load, 0) == 0xC3,
        "recompiled functions of the module store and load a byte of guest memory");
}

}  // namespace

int main(int argc, char** argv) {
  using rex::memory::PageAccess;
  namespace memory = rex::memory;

  std::printf("ReXGlue %s, built %s, pages of %zu bytes\n", REXGLUE_VERSION_STRING,
              rex::GetBuildStamp(), memory::GetPageSize());

  // Two views of one shared memory object, which is how guest memory is mapped.
  const size_t size = size_t{1} << 20;
  const auto name = memory::CreateFileMappingName("rexpackage_");
  const auto handle = memory::CreateFileMappingHandle(name, size, PageAccess::kReadWrite, true);
  Check(handle != memory::kFileMappingHandleInvalid, "shared memory is created");
  auto* first = static_cast<char*>(
      memory::MapFileView(handle, nullptr, size, PageAccess::kReadWrite, 0));
  auto* second = static_cast<char*>(
      memory::MapFileView(handle, nullptr, size, PageAccess::kReadWrite, 0));
  Check(first && second && first != second, "it is mapped twice");
  if (first && second) {
    std::strcpy(first + 12345, "guest");
    Check(std::strcmp(second + 12345, "guest") == 0, "both views show the same bytes");
    memory::UnmapFileView(handle, first, size);
    memory::UnmapFileView(handle, second, size);
  }
  memory::CloseFileMappingHandle(handle, name);

  g_main = rex::platform::Fiber::ConvertCurrentThread();
  int thrown = 360;
  auto* fiber = rex::platform::Fiber::Create(size_t{256} * 1024, ThrowingFiber, &thrown);
  Check(fiber != nullptr, "a fiber is created");
  if (fiber) {
    rex::platform::Fiber::SwitchTo(fiber);
    Check(g_caught == 360, "an exception is thrown and caught on a fiber's stack");
    fiber->Destroy();
  }
  g_main->Destroy();

  Check(rex::kernel::ModuleFromName("xboxkrnl.exe").has_value(), "librexkernel answers");

  std::vector<char> pool(65536);
  void* heap = tlsf_create_with_pool(pool.data(), pool.size());
  Check(heap && tlsf_malloc(heap, 100), "the static library tlsf answers");

  if (argc > 1) {
    rex::platform::DynamicLibrary library;
    const std::string path = std::string(argv[1]) + "/rexxam";
    const bool loaded = library.LoadNamed(path, rex::platform::SymbolResolution::kImmediate);
    Check(loaded, "librexxam is loaded by its full path");
    if (!loaded) {
      std::printf("        %s\n", library.GetLastError().c_str());
    }
  }

  for (int i = 2; i < argc; ++i) {
    CheckModule(argv[i]);
  }

  std::printf(g_failed ? "%d failed\n" : "all passed\n", g_failed);
  return g_failed ? 1 : 0;
}
