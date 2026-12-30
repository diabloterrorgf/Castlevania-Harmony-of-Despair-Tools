#pragma once
#include <rex/ppc/recompiled_code.h>
namespace rex::kernel {
class IFunctionRegistrar {  // (as the SDK's: a destructor, then this)
 public:
  virtual ~IFunctionRegistrar() = default;
  virtual bool SetFunction(u32 guest_address, ::PPCFunc* func) = 0;
};
}  // namespace rex::kernel
