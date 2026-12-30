#pragma once
#include <string_view>
#include <rex/ppc/image.h>
namespace rex::kernel {
class RecompiledModule {  // (the finished program has the real one)
 public:
  constexpr RecompiledModule(std::string_view, const ppc::PPCImage&) {}
};
class IFunctionRegistrar;
}  // namespace rex::kernel
