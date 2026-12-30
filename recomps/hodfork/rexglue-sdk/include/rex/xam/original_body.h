/**
 * @file        xam/original_body.h
 * @brief       Finds the SDK's own body of an XAM export, for a program that overrides the export
 *
 * @remarks     OpenHoD fork patch (F7 online): a program that defines an XAM export symbol itself (REX_HOOK on
 *              __imp__XMsgStartIORequest and the like) handles some calls and passes the rest to the SDK's body.
 *
 * @license     BSD 3-Clause License
 */

#pragma once

#include <string_view>

#include <rex/platform.h>
#include <rex/ppc/recompiled_code.h>

namespace rex::xam {

/**
 * Finds the body rexxam registered for an XAM export.
 *
 * @param name The export symbol, such as "__imp__XMsgStartIORequest".
 * @return The body, called as body(ctx, base) with the guest arguments in ctx; nullptr when rexxam has none.
 */
[[nodiscard]] REX_XAM_API PPCFunc* FindOriginalXAMBody(std::string_view name);

}  // namespace rex::xam
