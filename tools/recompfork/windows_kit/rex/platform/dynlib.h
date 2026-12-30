#pragma once
#include <rex/types.h>
#include <span>
#include <string_view>
namespace rex::platform { REX_API std::span<const u8> FindImageSection(const void* image, std::string_view name); }
