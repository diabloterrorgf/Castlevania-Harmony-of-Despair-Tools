/**
 * @file        tests/unit/gpu/frame_picture_test.cpp
 * @brief       The request for the title's finished picture (OpenHoD fork)
 */

#include "rex_test.h"

#include <utility>
#include <vector>

#include <rex/gpu/frame_picture.h>

using rex::gpu::DeliverFramePicture;
using rex::gpu::FramePicture;
using rex::gpu::IsFramePictureRequested;
using rex::gpu::RequestFramePicture;

namespace {

FramePicture Picture(rex::u32 value) {
  FramePicture picture;
  picture.width = 2;
  picture.height = 1;
  picture.pixels = {value, value + 1};
  picture.driver = "d3d12";
  return picture;
}

}  // namespace

REX_TEST_CASE("a frame picture is given once to everyone who asked", "[gpu][frame_picture]") {
  REQUIRE_FALSE(IsFramePictureRequested());
  DeliverFramePicture(Picture(1));  // nobody asked: dropped

  std::vector<FramePicture> got;
  RequestFramePicture([&](FramePicture picture) { got.push_back(std::move(picture)); });
  RequestFramePicture([&](FramePicture picture) { got.push_back(std::move(picture)); });
  RequestFramePicture(nullptr);
  REQUIRE(IsFramePictureRequested());
  DeliverFramePicture(Picture(5));
  REQUIRE_FALSE(IsFramePictureRequested());
  REQUIRE(got.size() == 2);
  for (const FramePicture& picture : got) {
    CHECK(picture.width == 2);
    CHECK(picture.pixels == std::vector<rex::u32>{5, 6});
    CHECK(picture.driver == "d3d12");
  }
  DeliverFramePicture(Picture(7));
  CHECK(got.size() == 2);
}

REX_TEST_CASE("a frame picture's receiver may ask for the next one", "[gpu][frame_picture]") {
  std::vector<rex::u32> got;
  RequestFramePicture([&](FramePicture picture) {
    got.push_back(picture.pixels[0]);
    RequestFramePicture([&](FramePicture next) { got.push_back(next.pixels[0]); });
  });
  DeliverFramePicture(Picture(1));
  REQUIRE(IsFramePictureRequested());
  DeliverFramePicture(Picture(2));
  REQUIRE_FALSE(IsFramePictureRequested());
  CHECK(got == std::vector<rex::u32>{1, 2});
}
