/**
 * @file        tests/unit/gpu/android_surface_test.cpp
 * @brief       The Vulkan driver presents into Android windows that go away and come back
 *
 * The windows are those of image readers, which a program without an app can make too, and a frame
 * can be read back from them.
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <chrono>
#include <memory>
#include <optional>
#include <string>
#include <thread>

#include <android/native_window.h>
#include <dlfcn.h>
#include <media/NdkImageReader.h>

#include <rex/app_info.h>
#include <rex/driver.h>
#include <rex/driver_context.h>
#include <rex/driver_registration.h>
#include <rex/gpu/graphics_driver.h>
#include <rex/overlay_renderer.h>
#include <rex/platform/native_window.h>

#include "base/module_group.h"
#include "base/module_registration.h"
#include "gpu/fake_driver_context.h"

namespace {

/** Opened at run time: a device without one of these libraries still runs the other tests. */
struct MediaFunctions {
  void* media = dlopen("libmediandk.so", RTLD_NOW);
  void* window = dlopen("libnativewindow.so", RTLD_NOW);

#define REX_MEDIA_FUNCTION(library, name) \
  decltype(&::name) name = reinterpret_cast<decltype(&::name)>(library ? dlsym(library, #name) : nullptr)
  REX_MEDIA_FUNCTION(media, AImageReader_newWithUsage);
  REX_MEDIA_FUNCTION(media, AImageReader_getWindow);
  REX_MEDIA_FUNCTION(media, AImageReader_acquireNextImage);
  REX_MEDIA_FUNCTION(media, AImageReader_delete);
  REX_MEDIA_FUNCTION(media, AImage_getPlaneData);
  REX_MEDIA_FUNCTION(media, AImage_getPlaneRowStride);
  REX_MEDIA_FUNCTION(media, AImage_getWidth);
  REX_MEDIA_FUNCTION(media, AImage_getHeight);
  REX_MEDIA_FUNCTION(media, AImage_delete);
  REX_MEDIA_FUNCTION(window, ANativeWindow_acquire);
  REX_MEDIA_FUNCTION(window, ANativeWindow_release);
#undef REX_MEDIA_FUNCTION

  bool Complete() const {
    return AImageReader_newWithUsage && AImageReader_getWindow && AImageReader_acquireNextImage &&
           AImageReader_delete && AImage_getPlaneData && AImage_getPlaneRowStride &&
           AImage_getWidth && AImage_getHeight && AImage_delete && ANativeWindow_acquire &&
           ANativeWindow_release;
  }
};

const MediaFunctions& Media() {
  static const MediaFunctions functions;
  return functions;
}

/** A window without a screen. Deleting it is what Android does to an app's window. */
class ReaderWindow {
 public:
  ReaderWindow(int width, int height) : width_(width), height_(height) {
    status_ = Media().AImageReader_newWithUsage(width, height, AIMAGE_FORMAT_RGBA_8888,
                                                AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN, 4, &reader_);
    if (status_ == AMEDIA_OK) {
      status_ = Media().AImageReader_getWindow(reader_, &window_);
    }
  }
  ~ReaderWindow() { Delete(); }
  ReaderWindow(const ReaderWindow&) = delete;
  ReaderWindow& operator=(const ReaderWindow&) = delete;

  void Delete() {
    if (reader_ != nullptr) {
      Media().AImageReader_delete(reader_);
      reader_ = nullptr;
    }
  }

  media_status_t GetStatus() const { return status_; }
  int GetWidth() const { return width_; }
  int GetHeight() const { return height_; }

  /** The window with a reference, as SDL3UIDriver hands it over. */
  rex::NativeWindow Get() const {
    rex::NativeWindow window;
    window.type = rex::NativeWindow::Type::kAndroid;
    window.window = window_;
    Media().ANativeWindow_acquire(window_);
    window.reference = std::shared_ptr<void>(
        window_, [](void* held) { Media().ANativeWindow_release(static_cast<ANativeWindow*>(held)); });
    return window;
  }

  /** The middle pixel of the next frame as RGBA8, red in the low byte. */
  std::optional<rex::u32> ReadFrame(std::chrono::milliseconds wait) {
    const auto end = std::chrono::steady_clock::now() + wait;
    AImage* image = nullptr;
    while (Media().AImageReader_acquireNextImage(reader_, &image) != AMEDIA_OK || !image) {
      if (std::chrono::steady_clock::now() >= end) {
        return std::nullopt;
      }
      std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    std::optional<rex::u32> pixel;
    uint8_t* data = nullptr;
    int length = 0;
    int32_t stride = 0;
    int32_t width = 0;
    int32_t height = 0;
    Media().AImage_getWidth(image, &width);
    Media().AImage_getHeight(image, &height);
    if (width == width_ && height == height_ &&
        Media().AImage_getPlaneRowStride(image, 0, &stride) == AMEDIA_OK &&
        Media().AImage_getPlaneData(image, 0, &data, &length) == AMEDIA_OK) {
      const uint8_t* at = data + static_cast<ptrdiff_t>(height / 2) * stride + width / 2 * 4;
      pixel = at[0] | at[1] << 8 | at[2] << 16 | static_cast<rex::u32>(at[3]) << 24;
    }
    Media().AImage_delete(image);
    return pixel;
  }

 private:
  int width_;
  int height_;
  media_status_t status_ = AMEDIA_OK;
  AImageReader* reader_ = nullptr;
  ANativeWindow* window_ = nullptr;
};

class SurfaceAppInfo final : public rex::IAppInfo {
 public:
  const rex::AppSysRequirements& GetRequirements() const override { return needs_; }
  std::string_view GetAppName() const override { return "android_surface_test"; }

 private:
  rex::AppSysRequirements needs_;
};

/** The Vulkan driver of its module, with a window. */
struct VulkanDriver {
  rex::test::FakeDriverContext context;
  SurfaceAppInfo info;
  rex::ModuleGroup group;
  std::unique_ptr<rex::IDriver> owner;
  rex::gpu::IGraphicsDriver* driver = nullptr;
  std::shared_ptr<rex::NativeOverlayAtlas> atlas = std::make_shared<rex::NativeOverlayAtlas>();

  VulkanDriver() {
    group.Serve(static_cast<rex::IDriverContext&>(context), rex::IDriverContext::kInterface);
    group.Serve(static_cast<rex::IAppInfo&>(info), rex::IAppInfo::kInterface);
    REQUIRE(group.Load("rexgpu").has_value());
    REQUIRE(group.Load("rexgpu-xenos-vulkan").has_value());
    REQUIRE(group.Connect().has_value());
    for (const rex::DriverRegistration* registration :
         rex::test::GetRegistrations(group, rex::DriverType::kGraphics)) {
      if (registration->name == "vulkan") {
        owner = registration->create();
      }
    }
    REQUIRE(owner != nullptr);
    driver = static_cast<rex::gpu::IGraphicsDriver*>(owner.get());
    REQUIRE(driver->Initialize(context).has_value());
    atlas->version = 1;
    atlas->width = 4;
    atlas->height = 4;
    atlas->rgba.assign(4 * 4 * 4, 0xFF);
  }
  ~VulkanDriver() {
    if (owner) {
      owner->Shutdown();
    }
  }

  /** One present that fills the window with a colour. False when there is nothing to paint into. */
  bool Present(const ReaderWindow& window, rex::u32 color) {
    if (!driver->BeginPresent()) {
      return false;
    }
    const auto right = static_cast<rex::f32>(window.GetWidth());
    const auto bottom = static_cast<rex::f32>(window.GetHeight());
    rex::NativeOverlayFrame frame;
    frame.width = right;
    frame.height = bottom;
    frame.vertices = {{0.0f, 0.0f, 0.5f, 0.5f, color},
                      {right, 0.0f, 0.5f, 0.5f, color},
                      {right, bottom, 0.5f, 0.5f, color},
                      {0.0f, bottom, 0.5f, 0.5f, color}};
    frame.indices = {0, 1, 2, 0, 2, 3};
    frame.commands.resize(1);
    frame.commands[0].index_count = 6;
    frame.atlas = atlas;
    driver->RenderNativeOverlays(frame);
    driver->EndPresent();
    return true;
  }

  /** Presents until the window has shown the colour; a frame may be dropped on the way. */
  bool Shows(ReaderWindow& window, rex::u32 color) {
    for (int attempt = 0; attempt < 10; ++attempt) {
      if (!Present(window, color)) {
        return false;
      }
      const std::optional<rex::u32> pixel = window.ReadFrame(std::chrono::milliseconds(500));
      if (pixel == color) {
        return true;
      }
      UNSCOPED_INFO("attempt " << attempt << ": "
                               << (pixel ? "pixel " + std::to_string(*pixel) : "no frame"));
    }
    return false;
  }
};

constexpr rex::u32 kOrange = 0xFF0080FF;
constexpr rex::u32 kColors[] = {0xFFFF0000, 0xFF00FF00, 0xFF0000FF};

}  // namespace

REX_TEST_CASE("a window that goes away and comes back shows frames again", "[gpu][android_surface]") {
  if (!Media().Complete()) {
    SKIP("no image readers on this device");
  }
  auto first = std::make_unique<ReaderWindow>(320, 180);
  if (first->GetStatus() != AMEDIA_OK) {
    SKIP("no image reader for a program without an app: " << first->GetStatus());
  }
  VulkanDriver vulkan;
  std::weak_ptr<void> reference;
  {
    const rex::NativeWindow window = first->Get();
    reference = window.reference;
    if (auto set = vulkan.driver->SetSurface(window); !set) {
      SKIP("no Vulkan driver: " << set.error().message);
    }
  }
  vulkan.driver->ResizeSurface(320, 180);
  CHECK(vulkan.Shows(*first, kOrange));

  int width = 400;
  for (const rex::u32 color : kColors) {
    CAPTURE(width, color);
    vulkan.driver->ChangeSurface({});
    CHECK(reference.expired());
    CHECK_FALSE(vulkan.driver->BeginPresent());
    first.reset();

    first = std::make_unique<ReaderWindow>(width, 200);
    REQUIRE(first->GetStatus() == AMEDIA_OK);
    {
      const rex::NativeWindow window = first->Get();
      reference = window.reference;
      vulkan.driver->ChangeSurface(window);
    }
    vulkan.driver->ResizeSurface(static_cast<rex::u32>(width), 200);
    CHECK(vulkan.Shows(*first, color));
    CHECK_FALSE(reference.expired());
    width += 40;
  }
  vulkan.driver->ChangeSurface({});
}

REX_TEST_CASE("a window that dies while it is drawn into can be replaced", "[gpu][android_surface]") {
  if (!Media().Complete()) {
    SKIP("no image readers on this device");
  }
  ReaderWindow first(320, 180);
  if (first.GetStatus() != AMEDIA_OK) {
    SKIP("no image reader for a program without an app: " << first.GetStatus());
  }
  VulkanDriver vulkan;
  if (auto set = vulkan.driver->SetSurface(first.Get()); !set) {
    SKIP("no Vulkan driver: " << set.error().message);
  }
  vulkan.driver->ResizeSurface(320, 180);
  CHECK(vulkan.Shows(first, kOrange));
  // Android doesn't wait for the app: the window may be gone before the driver hears of it.
  first.Delete();
  for (int i = 0; i < 5; ++i) {
    vulkan.Present(first, kOrange);
  }
  vulkan.driver->ChangeSurface({});
  CHECK_FALSE(vulkan.driver->BeginPresent());

  ReaderWindow second(400, 200);
  REQUIRE(second.GetStatus() == AMEDIA_OK);
  vulkan.driver->ChangeSurface(second.Get());
  vulkan.driver->ResizeSurface(400, 200);
  CHECK(vulkan.Shows(second, kColors[0]));
  vulkan.driver->ChangeSurface({});
}
