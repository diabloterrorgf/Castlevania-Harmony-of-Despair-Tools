/**
 * @file        tests/unit/codegen/call_redirect_test.cpp
 *
 * @brief       [[call_redirect]]: a listed (function, callee) pair calls a named host function.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "code_image.h"
#include "rex_test.h"
#include "temp_folder.h"

#include <format>
#include <string>
#include <string_view>
#include <vector>

namespace {

using rex::i32;
using rex::u32;

constexpr u32 kBlr = 0x4E800020;
constexpr u32 kNop = 0x60000000;
constexpr u32 kMflrR12 = 0x7D8802A6;
constexpr u32 kMtlrR12 = 0x7D8803A6;

// Layout: caller A at 0 (4 words), caller B at 4 (3 words), callee at 7 (1 word).
constexpr u32 kCallerB = 4;
constexpr u32 kCallee = 7;

constexpr u32 Address(u32 index) {
  return rex::test::kCodeImageBase + rex::test::kCodeImageCodeOffset + index * 4;
}

constexpr u32 Offset(u32 from_index, u32 to_index) {
  return (static_cast<i32>(to_index) - static_cast<i32>(from_index)) * 4 & 0x03FFFFFC;
}

constexpr u32 Branch(u32 from_index, u32 to_index) {
  return 0x48000000 | Offset(from_index, to_index);
}

constexpr u32 BranchLink(u32 from_index, u32 to_index) {
  return 0x48000001 | Offset(from_index, to_index);
}

std::string CalleeName() {
  return std::format("sub_{:08X}", Address(kCallee));
}

std::string Redirect(u32 function, std::string_view target) {
  return std::format(
      "[[entrypoint.call_redirect]]\nfunction = 0x{:X}\ncallee = 0x{:X}\ntarget = \"{}\"\n",
      Address(function), Address(kCallee), target);
}

/** Caller A calls the callee with bl; caller B reaches it through a tail branch. */
std::vector<u32> Image() {
  return {kMflrR12,         BranchLink(1, kCallee), kMtlrR12, kBlr,  // A
          kNop,             kNop,                   Branch(6, kCallee),  // B
          kBlr};                                                         // callee
}

rex::Result<void> Run(rex::test::TempFolder& folder, std::string_view manifest) {
  const rex::test::PDataEntry pdata[] = {
      {Address(0), 4}, {Address(kCallerB), 3}, {Address(kCallee), 1}};
  return rex::test::GenerateFromImage(folder, rex::test::BuildCodeImage(Image(), pdata), manifest);
}

/** The body of the function at index, from its DEFINE line to its closing brace. */
std::string Body(const std::string& tree, u32 index) {
  const std::string name = index == 0 ? "xstart" : std::format("sub_{:08X}", Address(index));
  const auto begin = tree.find(std::format("DEFINE_REX_FUNC({})", name));
  REQUIRE(begin != std::string::npos);
  return tree.substr(begin, tree.find("\n}\n", begin) - begin);
}

std::string Generate(std::string_view manifest) {
  rex::test::TempFolder folder;
  const auto result = Run(folder, manifest);
  INFO((result ? std::string() : result.error().message));
  REQUIRE(result);
  return rex::test::ReadGeneratedTree(folder.path / "generated" / "entry");
}

bool Has(const std::string& text, std::string_view part) {
  return text.find(part) != std::string::npos;
}

}  // namespace

REX_TEST_CASE("Without a redirect both callers call the callee", "[codegen][call_redirect]") {
  const auto tree = Generate({});
  CHECK(Has(Body(tree, 0), std::format("{}(ctx, base);", CalleeName())));
  CHECK(Has(Body(tree, kCallerB), std::format("REX_MUSTTAIL return {}(ctx, base);", CalleeName())));
}

REX_TEST_CASE("A redirect replaces a bl call in its function only", "[codegen][call_redirect]") {
  const auto tree = Generate(Redirect(0, "HostCellRead"));
  const auto a = Body(tree, 0);
  CHECK(Has(a, "HostCellRead(ctx, base);"));
  CHECK_FALSE(Has(a, CalleeName()));
  CHECK(Has(Body(tree, kCallerB), std::format("REX_MUSTTAIL return {}(ctx, base);", CalleeName())));
  CHECK(Has(tree, "DECLARE_REX_FUNC(HostCellRead);"));
}

REX_TEST_CASE("A redirect replaces a tail branch", "[codegen][call_redirect]") {
  const auto tree = Generate(Redirect(kCallerB, "HostCellReadEnemy"));
  CHECK(Has(Body(tree, kCallerB), "REX_MUSTTAIL return HostCellReadEnemy(ctx, base);"));
  CHECK(Has(Body(tree, 0), std::format("{}(ctx, base);", CalleeName())));
}

REX_TEST_CASE("A redirect that matches no call fails codegen", "[codegen][call_redirect]") {
  rex::test::TempFolder folder;
  // The callee itself calls nothing, so (callee, callee) matches no call.
  const auto manifest = std::format(
      "[[entrypoint.call_redirect]]\nfunction = 0x{:X}\ncallee = 0x{:X}\ntarget = \"Nowhere\"\n",
      Address(kCallee), Address(kCallee));
  CHECK_FALSE(Run(folder, manifest));
}

REX_TEST_CASE("A redirect target must be a C identifier", "[codegen][call_redirect]") {
  rex::test::TempFolder folder;
  CHECK_FALSE(Run(folder, Redirect(0, "not an identifier")));
}
