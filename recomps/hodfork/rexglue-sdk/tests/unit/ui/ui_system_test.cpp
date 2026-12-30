/**
 * @file        tests/unit/ui/ui_system_test.cpp
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <catch2/catch_approx.hpp>

#include <atomic>
#include <chrono>
#include <cstddef>
#include <memory>
#include <new>
#include <stdexcept>
#include <string>
#include <limits>
#include <thread>
#include <vector>

#include <rex/hid/input_system.h>
#include <rex/platform/process.h>
#include <rex/platform/lock_order.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>
#include <rex/logging/logger.h>
#include <rex/ui/ui_system.h>
#include <rex/overlay_renderer.h>
#include <rex/ui/dialog.h>
#include <rex/ui/ui_event.h>

#include "base/driver_context.h"
#include "ui_harness.h"

using rex::test_ui::g_ui;
using rex::test_ui::UIApp;

namespace {

class CountingListener final : public rex::ui::IUIEventListener {
 public:
  void OnUIEvent(const rex::ui::UIEvent&) override {}
  void OnInputEvent(rex::InputEvent& event) override {
    if (event.type == rex::InputEvent::Type::kKeyDown) {
      ++key_downs;
    }
    if (event.type == rex::InputEvent::Type::kWheel) {
      wheel_turns.push_back(event.scroll_y);
    }
  }
  int key_downs = 0;
  std::vector<rex::f32> wheel_turns;
};

class NullRenderer final : public rex::IOverlayRenderer {
 public:
  void RenderNativeOverlays(const rex::NativeOverlayFrame& frame) override {
    ++frames;
    last_width = frame.width;
  }
  int frames = 0;
  rex::f32 last_width = 0.0f;
};

void Frames(UIApp& app, rex::ui::IUISystem& ui, NullRenderer& renderer, int count) {
  for (int i = 0; i < count; ++i) {
    ui.DrawOverlays(renderer);
    app.Pump();
  }
}

void DeliverMotion(rex::i32 x, rex::i32 y, rex::f32 dx, rex::f32 dy) {
  rex::test_ui::Deliver([=](rex::ui::IUIEventListener& listener) {
    rex::InputEvent event{.type = rex::InputEvent::Type::kMotion,
                          .x = static_cast<rex::f32>(x),
                          .y = static_cast<rex::f32>(y),
                          .dx = dx,
                          .dy = dy};
    listener.OnInputEvent(event);
  });
}

}  // namespace

REX_TEST_CASE("API serves the UI system only while the app runs", "[ui]") {
  UIApp app;
  CHECK(REX_INTERFACE(rex::ui::IUISystem) == nullptr);
  REQUIRE(app.Start());
  CHECK(REX_INTERFACE(rex::ui::IUISystem) == &app.GetUI());
  app.Shutdown();
  CHECK(REX_INTERFACE(rex::ui::IUISystem) == nullptr);
}

REX_TEST_CASE("headless loop runs", "[ui]") {
  UIApp app(false);
  app.configure = [](rex::ui::IUISystem& ui) {
    CHECK(ui.GetSettings().video_mode_width.SetText(rex::SettingLayer::kTitle, "1920"));
    CHECK(ui.GetSettings().video_mode_height.SetText(rex::SettingLayer::kTitle, "1080"));
  };
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  CHECK(ui.IsHeadless());
  CHECK_FALSE(ui.HasWindow());
  CHECK_FALSE(ui.GetNativeWindow());
  int ran = 0;
  ui.PostTask([&ran] { ++ran; });
  CHECK(ran == 0);
  CHECK(app.Pump());
  CHECK(ran == 1);
  CHECK(ui.GetVideoMode().width == 1920);
  CHECK(ui.GetVideoMode().height == 1080);
  app.Shutdown();
}

namespace {

std::vector<std::string> g_platform_boxes;

void RecordPlatformBox(rex::MessageType, std::string_view message) {
  g_platform_boxes.emplace_back(message);
}

struct PlatformBoxScope {
  PlatformBoxScope() {
    g_platform_boxes.clear();
    previous = rex::detail::SetMessageBoxForTest(&RecordPlatformBox);
  }
  ~PlatformBoxScope() { rex::detail::SetMessageBoxForTest(previous); }

  rex::detail::MessageBoxFunction previous;
};

}  // namespace

REX_TEST_CASE("message box falls back to the platform box when headless", "[ui]") {
  PlatformBoxScope boxes;
  UIApp app(false);
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  REQUIRE(ui.IsHeadless());
  ui.ShowMessage(rex::MessageType::kError, "Title", "Body");
  CHECK(g_ui.boxes.empty());
  REQUIRE(g_platform_boxes.size() == 1);
  CHECK(g_platform_boxes[0] == "Title\n\nBody");
  rex::ui::ChoiceConfig choice;
  choice.title = "Title";
  choice.body = "Body";
  CHECK_FALSE(ui.ShowChoice(choice));
  CHECK(g_ui.boxes.empty());
  app.Shutdown();
}

REX_TEST_CASE("message box shows nothing when ui.driver is none", "[ui]") {
  PlatformBoxScope boxes;
  UIApp app(false);
  app.configure = [](rex::ui::IUISystem& ui) {
    CHECK(ui.GetSettings().driver.SetText(rex::SettingLayer::kTitle, "none"));
  };
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  REQUIRE(ui.IsHeadless());
  ui.ShowMessage(rex::MessageType::kError, "Title", "Body");
  CHECK(g_ui.boxes.empty());
  CHECK(g_platform_boxes.empty());
  app.Shutdown();
}

REX_TEST_CASE("prompt cancels with no window", "[ui]") {
  UIApp app(false);
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  int calls = 0;
  bool canceled = false;
  ui.ShowPrompt({.title = "Prompt", .body = "Body"}, [&](const rex::ui::PromptResult& result) {
    ++calls;
    canceled = result.canceled;
  });
  app.Pump();
  CHECK(calls == 1);
  CHECK(canceled);
  app.Shutdown();
}

REX_TEST_CASE("window settings apply live", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  REQUIRE(ui.HasWindow());
  CHECK(g_ui.fullscreen);
  const int before = g_ui.set_fullscreen_calls;
  REQUIRE(ui.GetSettings().fullscreen.SetText(rex::SettingLayer::kRuntime, "false"));
  app.Pump();
  CHECK(g_ui.set_fullscreen_calls == before + 1);
  CHECK_FALSE(g_ui.fullscreen);
  CHECK(g_ui.thread_of_last_call == std::this_thread::get_id());
  REQUIRE(ui.GetSettings().title.SetText(rex::SettingLayer::kRuntime, "Renamed"));
  app.Pump();
  CHECK(g_ui.title == "Renamed");
  app.Shutdown();
}

REX_TEST_CASE("the window opens at the window size when a resolution preset is set", "[ui]") {
  UIApp app;
  app.configure = [](rex::ui::IUISystem& ui) {
    CHECK(ui.GetSettings().resolution.SetText(rex::SettingLayer::kTitle, "1080p"));
    CHECK(ui.GetSettings().window_width.SetText(rex::SettingLayer::kTitle, "1600"));
    CHECK(ui.GetSettings().window_height.SetText(rex::SettingLayer::kTitle, "900"));
  };
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  REQUIRE(ui.HasWindow());
  CHECK(g_ui.width == 1600);
  CHECK(g_ui.height == 900);
  CHECK(ui.GetVideoMode().width == 1920);
  CHECK(ui.GetVideoMode().height == 1080);
  app.Shutdown();
}

REX_TEST_CASE("a window size write resizes the window and a resolution preset write does not",
              "[ui]") {
  UIApp app;
  app.configure = [](rex::ui::IUISystem& ui) {
    CHECK(ui.GetSettings().resolution.SetText(rex::SettingLayer::kTitle, "1080p"));
    CHECK(ui.GetSettings().window_width.SetText(rex::SettingLayer::kTitle, "1600"));
    CHECK(ui.GetSettings().window_height.SetText(rex::SettingLayer::kTitle, "900"));
  };
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  REQUIRE(ui.HasWindow());
  REQUIRE(ui.GetSettings().window_width.SetText(rex::SettingLayer::kRuntime, "1280"));
  REQUIRE(ui.GetSettings().window_height.SetText(rex::SettingLayer::kRuntime, "720"));
  app.Pump();
  CHECK(g_ui.width == 1280);
  CHECK(g_ui.height == 720);
  CHECK(ui.GetVideoMode().width == 1920);
  CHECK(ui.GetVideoMode().height == 1080);
  const int calls = g_ui.set_size_calls;
  REQUIRE(ui.GetSettings().resolution.SetText(rex::SettingLayer::kRuntime, "4k"));
  app.Pump();
  CHECK(g_ui.set_size_calls == calls);
  CHECK(g_ui.width == 1280);
  CHECK(g_ui.height == 720);
  CHECK(ui.GetVideoMode().width == 3840);
  CHECK(ui.GetVideoMode().height == 2160);
  app.Shutdown();
}

REX_TEST_CASE("ApplyWindowSize sizes the window from the window size after a user resize", "[ui]") {
  UIApp app;
  app.configure = [](rex::ui::IUISystem& ui) {
    CHECK(ui.GetSettings().resolution.SetText(rex::SettingLayer::kTitle, "1080p"));
    CHECK(ui.GetSettings().window_width.SetText(rex::SettingLayer::kTitle, "1600"));
    CHECK(ui.GetSettings().window_height.SetText(rex::SettingLayer::kTitle, "900"));
  };
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  REQUIRE(ui.HasWindow());
  rex::test_ui::DeliverResize(1000, 600);
  app.Pump();
  const int calls = g_ui.set_size_calls;
  ui.ApplyWindowSize();
  app.Pump();
  CHECK(g_ui.set_size_calls == calls + 1);
  CHECK(g_ui.width == 1600);
  CHECK(g_ui.height == 900);
  ui.ApplyWindowSize();
  app.Pump();
  CHECK(g_ui.set_size_calls == calls + 2);
  app.Shutdown();
}

REX_TEST_CASE("ApplyWindowSize does nothing without a window", "[ui]") {
  UIApp app(false);
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  REQUIRE_FALSE(ui.HasWindow());
  ui.ApplyWindowSize();
  app.Pump();
  CHECK(g_ui.set_size_calls == 0);
  app.Shutdown();
}

REX_TEST_CASE("events reach input and listeners", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  CountingListener listener;
  auto listener_guard = ui.AddEventListener(listener);
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyDown, rex::VirtualKey::kA);
  app.Pump();
  CHECK(app.GetInput().IsKeyDown(rex::VirtualKey::kA));
  CHECK(listener.key_downs == 1);
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyUp, rex::VirtualKey::kA);
  app.Pump();
  CHECK_FALSE(app.GetInput().IsKeyDown(rex::VirtualKey::kA));
  listener_guard.Reset();
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyDown, rex::VirtualKey::kB);
  app.Pump();
  CHECK(listener.key_downs == 1);
  app.Shutdown();
}

REX_TEST_CASE("dropping the guard unsubscribes the event listener", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  CountingListener listener;
  { auto listener_guard = app.GetUI().AddEventListener(listener); }
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyDown, rex::VirtualKey::kA);
  app.Pump();
  CHECK(listener.key_downs == 0);
  app.Shutdown();
}

REX_TEST_CASE("a wheel turn keeps its fraction for listeners and truncates for input", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  CountingListener listener;
  auto listener_guard = ui.AddEventListener(listener);
  rex::test_ui::DeliverWheelTurn(60.0f / 120.0f);
  app.Pump();
  CHECK(app.GetInput().TakeWheel() == 0);
  rex::test_ui::DeliverWheelTurn(1.0f);
  app.Pump();
  CHECK(app.GetInput().TakeWheel() == 1);
  rex::test_ui::DeliverWheelTurn(-60.0f / 120.0f);
  app.Pump();
  CHECK(app.GetInput().TakeWheel() == 0);
  rex::test_ui::DeliverWheelTurn(239.0f / 120.0f);
  app.Pump();
  CHECK(app.GetInput().TakeWheel() == 1);
  rex::test_ui::DeliverWheelTurn(-239.0f / 120.0f);
  app.Pump();
  CHECK(app.GetInput().TakeWheel() == -1);
  listener_guard.Reset();
  REQUIRE(listener.wheel_turns.size() == 5);
  CHECK(listener.wheel_turns[0] == 0.5f);
  CHECK(listener.wheel_turns[1] == 1.0f);
  CHECK(listener.wheel_turns[2] == -0.5f);
  CHECK(listener.wheel_turns[3] == 239.0f / 120.0f);
  CHECK(listener.wheel_turns[4] == -239.0f / 120.0f);
  app.Shutdown();
}

REX_TEST_CASE("a lost focus releases keys", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyDown, rex::VirtualKey::kC);
  app.Pump();
  REQUIRE(app.GetInput().IsKeyDown(rex::VirtualKey::kC));
  rex::test_ui::DeliverFocus(false);
  app.Pump();
  CHECK_FALSE(app.GetUI().IsFocused());
  CHECK_FALSE(app.GetInput().IsKeyDown(rex::VirtualKey::kC));
  rex::test_ui::DeliverFocus(true);
  app.Pump();
  CHECK(app.GetUI().IsFocused());
  app.Shutdown();
}

REX_TEST_CASE("text goes to the host's clipboard from any thread", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::test_ui::g_ui.clipboard.clear();
  std::thread([&] { app.GetUI().SetClipboardText("192.0.2.7:47661#KEY"); }).join();
  app.Pump();
  CHECK(rex::test_ui::g_ui.clipboard == "192.0.2.7:47661#KEY");
  app.Shutdown();
}

REX_TEST_CASE("the window state is current when listeners see an event", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  NullRenderer renderer;
  // A corner line, so DrawOverlays builds a native frame sized to the window.
  ui.SetCornerText([] { return std::string("corner"); });
  struct StateListener final : rex::ui::IUIEventListener {
    void OnUIEvent(const rex::ui::UIEvent& event) override {
      if (event.GetType() == rex::ui::UIEvent::Type::kFocus) {
        focused_in_event = ui->IsFocused();
      } else if (event.GetType() == rex::ui::UIEvent::Type::kResize) {
        ui->DrawOverlays(*renderer);
        display_width = renderer->last_width;
      }
    }
    void OnInputEvent(rex::InputEvent&) override {}
    rex::ui::IUISystem* ui = nullptr;
    NullRenderer* renderer = nullptr;
    bool focused_in_event = true;
    rex::f32 display_width = 0.0f;
  } listener;
  listener.ui = &ui;
  listener.renderer = &renderer;
  auto guard = ui.AddEventListener(listener);

  rex::test_ui::DeliverFocus(false);
  app.Pump();
  CHECK_FALSE(listener.focused_in_event);
  rex::test_ui::DeliverFocus(true);
  app.Pump();
  CHECK(listener.focused_in_event);

  rex::test_ui::DeliverResize(800, 450);
  app.Pump();
  CHECK(listener.display_width == 800.0f);
  app.Shutdown();
}

REX_TEST_CASE("the present thread gets its overlays while the host holds the UI thread", "[ui]") {
  // Dragging the window: Windows keeps the UI thread inside WaitEvents until the player lets go.
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  ui.SetCornerText([] { return std::string("corner"); });
  std::atomic<bool> drawn{false};
  bool drawn_while_held = false;
  std::thread present;
  rex::test_ui::Deliver([&](rex::ui::IUIEventListener& listener) {
    present = std::thread([&] {
      NullRenderer renderer;
      ui.DrawOverlays(renderer);
      drawn = true;
    });
    const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(3);
    while (!drawn && std::chrono::steady_clock::now() < until) {
      listener.OnHostLoop();
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    drawn_while_held = drawn;
  });
  app.Pump();
  while (!drawn) {
    app.Pump();
  }
  present.join();
  CHECK(drawn_while_held);
  app.Shutdown();
}

REX_TEST_CASE("a post from another thread wakes the driver", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  const int before = g_ui.wake_calls;
  std::atomic<bool> posted{false};
  std::thread poster([&] { ui.PostTask([&posted] { posted = true; }); });
  poster.join();
  CHECK(g_ui.wake_calls > before);
  app.Pump();
  CHECK(posted.load());
  app.Shutdown();
}

REX_TEST_CASE("a locked pointer mode reports motion", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  app.GetInput().SetPointerMode(rex::PointerMode::kLocked);
  app.Pump();
  CHECK(g_ui.pointer_mode == rex::PointerMode::kLocked);
  DeliverMotion(100, 100, 5.0f, -3.0f);
  app.Pump();
  const rex::PointerDelta motion = app.GetInput().TakeMotion();
  CHECK(motion.dx == 5.0f);
  CHECK(motion.dy == -3.0f);
  app.GetInput().SetPointerMode(rex::PointerMode::kFree);
  app.Pump();
  CHECK(g_ui.pointer_mode == rex::PointerMode::kFree);
  app.Shutdown();
}

REX_TEST_CASE("an open prompt hides keys from the title and gives them back when it closes", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  CountingListener listener;
  auto listener_guard = ui.AddEventListener(listener);
  NullRenderer renderer;
  ui.ShowPrompt({.title = "Name", .text_input = true}, [](const rex::ui::PromptResult&) {});
  Frames(app, ui, renderer, 3);
  REQUIRE(ui.HasDialogs());
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyDown, rex::VirtualKey::kA);
  app.Pump();
  CHECK(listener.key_downs == 0);
  CHECK_FALSE(app.GetInput().IsKeyDown(rex::VirtualKey::kA));
  ui.CancelPrompts();
  ui.DrawOverlays(renderer);
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyDown, rex::VirtualKey::kB);
  app.Pump();
  CHECK(listener.key_downs == 1);
  CHECK(app.GetInput().IsKeyDown(rex::VirtualKey::kB));
  listener_guard.Reset();
  app.Shutdown();
}

REX_TEST_CASE("an open prompt holds the input block until it closes", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  CHECK_FALSE(ui.IsExclusiveInputActive());
  NullRenderer renderer;
  ui.ShowPrompt({.title = "Prompt", .body = "Body"}, [](const rex::ui::PromptResult&) {});
  Frames(app, ui, renderer, 3);
  CHECK(ui.IsExclusiveInputActive());
  ui.CancelPrompts();
  CHECK_FALSE(ui.IsExclusiveInputActive());
  CHECK_FALSE(ui.HasDialogs());
  app.Shutdown();
}

namespace {
int g_hotkey_runs = 0;
rex::ui::IUISystem* g_hotkey_ui = nullptr;
void CountHotkey(rex::ui::IUISystem& ui) {
  ++g_hotkey_runs;
  g_hotkey_ui = &ui;
}
constexpr rex::ui::HotkeyConfig kTestHotkeys[] = {
    {"test_hotkey", {rex::VirtualKey::kF9}, CountHotkey},
};
}  // namespace

REX_TEST_CASE("a hotkey registers its bind setting and runs its action on its key", "[ui][bind]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  g_hotkey_runs = 0;
  g_hotkey_ui = nullptr;
  REQUIRE(ui.AddHotkeys(kTestHotkeys));
  CHECK(REX_SETTINGS().Find("ui.bind.test_hotkey"));
  CHECK_FALSE(ui.AddHotkeys(kTestHotkeys));  // the name is taken
  CountingListener listener;
  auto listener_guard = ui.AddEventListener(listener);
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyDown, rex::VirtualKey::kF9);
  app.Pump();
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyUp, rex::VirtualKey::kF9);
  app.Pump();
  CHECK(g_hotkey_runs == 1);
  CHECK(g_hotkey_ui == &ui);
  CHECK_FALSE(app.GetInput().IsKeyDown(rex::VirtualKey::kF9));  // a hotkey's key stays from the title
  listener_guard.Reset();
  app.Shutdown();
  CHECK_FALSE(REX_SETTINGS().Find("ui.bind.test_hotkey"));
}

REX_TEST_CASE("a hotkey without a window is refused", "[ui][bind]") {
  UIApp app(false);
  REQUIRE(app.Start());
  CHECK_FALSE(app.GetUI().AddHotkeys(kTestHotkeys));
  app.Shutdown();
}

REX_TEST_CASE("a posted function that throws is logged and later work runs", "[ui]") {
  UIApp app(false);
  REQUIRE(app.Start());
  rex::log::LogCaptureSink sink;
  auto sink_guard = REX_LOGGER().AddSink(sink);
  bool later = false;
  app.GetUI().PostTask([] { throw std::runtime_error("pending function failed"); });
  app.GetUI().PostTask([&later] { later = true; });
  app.Pump();
  sink_guard.Reset();
  std::vector<rex::log::CapturedMessage> messages;
  sink.CopySince(0, messages);
  CHECK(std::ranges::any_of(messages, [](const rex::log::CapturedMessage& message) {
    return message.text.find("posted work failed, pending function failed") != std::string::npos;
  }));
  CHECK(later);
  app.Shutdown();
}

REX_TEST_CASE("a post to the UI thread from a worker returns while the UI thread is busy", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::IUIThread* ui = REX_INTERFACE(rex::IUIThread);
  REQUIRE(ui != nullptr);
  rex::AppDriverContext context(REX_SETTINGS(), REX_LOGGER());
  context.SetUI(ui);
  std::atomic<bool> ran{false};
  std::atomic<bool> returned{false};
  std::thread worker([&] {
    context.PostToUIThread([&ran] { ran = true; });
    returned = true;
  });
  worker.join();
  CHECK(returned.load());
  CHECK_FALSE(ran.load());
  app.Pump();
  CHECK(ran.load());
  context.SetUI(nullptr);
  app.Shutdown();
}

REX_TEST_CASE("RunSynchronous from a worker after Shutdown does not run and does not wait",
              "[ui]") {
  UIApp app(false);
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  app.Shutdown();
  bool ran = false;
  bool accepted = true;
  std::thread worker([&] { accepted = ui.RunSynchronous([&ran] { ran = true; }); });
  worker.join();
  CHECK_FALSE(accepted);
  CHECK_FALSE(ran);
}

REX_TEST_CASE("the preferred locales are empty without a window", "[ui]") {
  UIApp app(false);
  REQUIRE(app.Start());
  g_ui.locales = {{"ja", "JP"}};
  CHECK(app.GetUI().GetPreferredLocales().empty());
  app.Shutdown();
}

REX_TEST_CASE("a message from a worker thread returns without the UI thread running", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  std::thread worker([&] { ui.ShowMessage(rex::MessageType::kInfo, "Title", "Body"); });
  worker.join();
  CHECK(g_ui.boxes.size() == 1);
  app.Shutdown();
}

REX_TEST_CASE("a message from a worker thread without a window returns", "[ui]") {
  UIApp app(false);
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  std::thread worker([&] { ui.ShowMessage(rex::MessageType::kInfo, "Title", "Body"); });
  worker.join();
  CHECK(g_ui.boxes.empty());
  app.Shutdown();
}

REX_TEST_CASE("a prompt on an open window completes cancelled when the prompts are cancelled",
              "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  NullRenderer renderer;
  int calls = 0;
  bool canceled = false;
  ui.ShowPrompt({.title = "Prompt", .body = "Body"}, [&](const rex::ui::PromptResult& result) {
    ++calls;
    canceled = result.canceled;
  });
  Frames(app, ui, renderer, 3);
  CHECK(ui.HasDialogs());
  CHECK(calls == 0);
  ui.CancelPrompts();
  CHECK(calls == 1);
  CHECK(canceled);
  app.Shutdown();
}

REX_TEST_CASE("a prompt pending at Shutdown completes cancelled", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  NullRenderer renderer;
  int calls = 0;
  bool canceled = false;
  ui.ShowPrompt({.title = "Prompt", .body = "Body"}, [&](const rex::ui::PromptResult& result) {
    ++calls;
    canceled = result.canceled;
  });
  Frames(app, ui, renderer, 3);
  app.Shutdown();
  CHECK(calls == 1);
  CHECK(canceled);
}

REX_TEST_CASE("a text prompt returns the accepted text", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  NullRenderer renderer;
  int calls = 0;
  rex::ui::PromptResult answer;
  ui.ShowPrompt({.title = "Name", .text_input = true, .default_text = "abc"},
                [&](rex::ui::PromptResult result) {
                  ++calls;
                  answer = std::move(result);
                });
  Frames(app, ui, renderer, 4);
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyDown, rex::VirtualKey::kReturn);
  app.Pump();
  Frames(app, ui, renderer, 2);
  rex::test_ui::DeliverKey(rex::InputEvent::Type::kKeyUp, rex::VirtualKey::kReturn);
  app.Pump();
  Frames(app, ui, renderer, 2);
  REQUIRE(calls == 1);
  CHECK_FALSE(answer.canceled);
  CHECK(answer.button == 0);
  CHECK(answer.text == "abc");
  app.Shutdown();
}

REX_TEST_CASE("Shutdown joins a worker that waits on the UI thread with a dialog open", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  NullRenderer renderer;
  ui.ShowPrompt({.title = "Prompt", .body = "Body"}, [](const rex::ui::PromptResult&) {});
  Frames(app, ui, renderer, 3);
  REQUIRE(ui.HasDialogs());
  std::atomic<bool> running{true};
  std::atomic<bool> entered{false};
  std::atomic<bool> finished{false};
  std::thread worker([&] {
    NullRenderer worker_renderer;
    while (running.load()) {
      entered = true;
      ui.DrawOverlays(worker_renderer);
    }
    finished = true;
  });
  while (!entered.load()) {
    std::this_thread::yield();
  }
  std::this_thread::sleep_for(std::chrono::milliseconds(50));
  app.on_release = [&] {
    running = false;
    while (!finished.load() && app.GetUIControl()->ServePosts(std::chrono::milliseconds(2))) {}
    worker.join();
  };
  app.Shutdown();
  CHECK_FALSE(worker.joinable());
}

REX_TEST_CASE("DrawOverlays returns while a title unloads and builds frames again after", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  NullRenderer renderer;
  ui.ShowPrompt({.title = "Prompt", .body = "Body"}, [](const rex::ui::PromptResult&) {});
  Frames(app, ui, renderer, 3);
  REQUIRE(ui.HasDialogs());
  app.GetUIControl()->SetTitleStopping(true);
  std::atomic<bool> finished{false};
  std::thread worker([&] {
    NullRenderer worker_renderer;
    ui.DrawOverlays(worker_renderer);
    finished = true;
  });
  const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(5);
  while (!finished.load() && std::chrono::steady_clock::now() < deadline) {
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
  const bool returned = finished.load();
  while (!finished.load() && app.GetUIControl()->ServePosts(std::chrono::milliseconds(2))) {}
  worker.join();
  CHECK(returned);

  app.GetUIControl()->SetTitleStopping(false);
  struct CountingRenderer final : rex::IOverlayRenderer {
    void RenderNativeOverlays(const rex::NativeOverlayFrame& frame) override {
      ++frames;
      inner.RenderNativeOverlays(frame);
    }
    NullRenderer inner;
    int frames = 0;
  } counting;
  ui.DrawOverlays(counting);
  CHECK(counting.frames == 1);
  app.Shutdown();
}

REX_TEST_CASE("SetTitleStopping wakes a waiting DrawOverlays and runs no other post", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  NullRenderer renderer;
  ui.ShowPrompt({.title = "Prompt", .body = "Body"}, [](const rex::ui::PromptResult&) {});
  Frames(app, ui, renderer, 3);
  REQUIRE(ui.HasDialogs());
  bool unrelated_ran = false;
  ui.PostTask([&] { unrelated_ran = true; });
  std::atomic<bool> finished{false};
  std::atomic<int> frames{0};
  std::thread worker([&] {
    struct CountingRenderer final : rex::IOverlayRenderer {
      void RenderNativeOverlays(const rex::NativeOverlayFrame&) override { ++frames; }
      std::atomic<int> frames{0};
    } counting;
    ui.DrawOverlays(counting);
    frames = counting.frames.load();
    finished = true;
  });
  std::this_thread::sleep_for(std::chrono::milliseconds(100));
  REQUIRE_FALSE(finished.load());
  app.GetUIControl()->SetTitleStopping(true);
  const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(5);
  while (!finished.load() && std::chrono::steady_clock::now() < deadline) {
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
  const bool returned = finished.load();
  CHECK_FALSE(unrelated_ran);
  while (!finished.load() && app.GetUIControl()->ServePosts(std::chrono::milliseconds(2))) {}
  worker.join();
  CHECK(returned);
  CHECK(frames == 0);
  app.GetUIControl()->SetTitleStopping(false);
  CHECK_FALSE(unrelated_ran);
  CHECK(app.GetUIControl()->ServePosts(std::chrono::milliseconds(0)));
  CHECK(unrelated_ran);
  app.Shutdown();
}

REX_TEST_CASE("a worker in RunSynchronous runs its work on the UI thread while Shutdown waits",
              "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  const std::thread::id ui_thread = std::this_thread::get_id();
  std::atomic<bool> entered{false};
  std::atomic<bool> finished{false};
  std::atomic<bool> ran{false};
  std::thread::id ran_on;
  bool accepted = false;
  std::thread worker([&] {
    entered = true;
    accepted = ui.RunSynchronous([&] {
      ran_on = std::this_thread::get_id();
      ran = true;
    });
    finished = true;
  });
  while (!entered.load()) {
    std::this_thread::yield();
  }
  std::this_thread::sleep_for(std::chrono::milliseconds(50));
  app.on_release = [&] {
    while (!finished.load() && app.GetUIControl()->ServePosts(std::chrono::milliseconds(2))) {}
    worker.join();
  };
  app.Shutdown();
  CHECK(accepted);
  CHECK(ran.load());
  CHECK(ran_on == ui_thread);
}

REX_TEST_CASE("RunSynchronous after the UI system stopped returns without running", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  app.Shutdown();
  bool ran = false;
  CHECK_FALSE(ui.RunSynchronous([&] { ran = true; }));
  CHECK_FALSE(ran);
  std::thread other([&] { CHECK_FALSE(ui.RunSynchronous([&] { ran = true; })); });
  other.join();
  CHECK_FALSE(ran);
}

REX_TEST_CASE("the UI starts without an input system and shows bindings as text", "[ui][bind]") {
  UIApp app;
  app.without_input = true;
  REQUIRE(app.Start());
  REQUIRE(app.GetUI().AddHotkeys(kTestHotkeys));
  auto found = REX_SETTINGS().Find("ui.bind.test_hotkey");
  REQUIRE(found);
  CHECK((*found)->GetText().empty());
  REQUIRE(REX_SETTINGS().SetText("ui.bind.test_hotkey", "Ctrl+K"));
  CHECK((*found)->GetText() == "Ctrl+K");
  CHECK(app.Pump());
  app.Shutdown();
}

namespace {
std::atomic<int> g_change_violations{0};
void CountChangeViolation(rex::platform::LockRank, rex::platform::LockRank) {
  ++g_change_violations;
}
}  // namespace

REX_TEST_CASE("RunSynchronous inside a setting change function returns without running", "[ui]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  rex::log::LogCaptureSink sink;
  auto sink_guard = REX_LOGGER().AddSink(sink);
  const rex::u64 since = sink.GetLatestSequence();
  g_change_violations = 0;
  auto previous = rex::platform::SetLockOrderHandler(&CountChangeViolation);
  bool armed = false;
  bool ran = false;
  bool accepted = true;
  {
    auto watch = ui.GetSettings().title.Bind([&](const std::string&) {
      if (armed) {
        accepted = ui.RunSynchronous([&] { ran = true; });
      }
    });
    armed = true;
    REQUIRE(ui.GetSettings().title.Set("refused inside a change call"));
  }
  rex::platform::SetLockOrderHandler(previous);
  sink_guard.Reset();
  std::vector<rex::log::CapturedMessage> lines;
  sink.CopySince(since, lines);
  int errors = 0;
  for (const auto& line : lines) {
    errors += line.level == rex::log::Level::kError &&
              line.text.find("setting change function") != std::string::npos;
  }
  CHECK(errors == 1);
  CHECK_FALSE(accepted);
  CHECK_FALSE(ran);
#ifndef REXGLUE_LOCK_RANK_CHECKS
  CHECK(g_change_violations == 0);
#else
  CHECK(g_change_violations == 1);
#endif
  CHECK(ui.RunSynchronous([&] { ran = true; }));
  CHECK(ran);
}

// --- The program's layer (IUISystem v9, OpenHoD fork overlay layer) -----------------------------

namespace {

class LayerRenderer final : public rex::IOverlayRenderer {
 public:
  void RenderNativeOverlays(const rex::NativeOverlayFrame& frame) override {
    ++frames;
    width = frame.width;
    height = frame.height;
    vertices = frame.vertices;
    indices = frame.indices;
    commands = frame.commands;
    layer_atlas = frame.layer_atlas;
  }
  bool GetNativeOverlayPicture(rex::NativeOverlayPicture& out) const override {
    if (!picture_known) {
      return false;
    }
    out = picture;
    return true;
  }
  int frames = 0;
  rex::f32 width = 0.0f;
  rex::f32 height = 0.0f;
  std::vector<rex::NativeOverlayVertex> vertices;
  std::vector<rex::u16> indices;
  std::vector<rex::NativeOverlayCommand> commands;
  std::shared_ptr<const rex::NativeOverlayAtlas> layer_atlas;
  bool picture_known = false;
  rex::NativeOverlayPicture picture;
};

std::shared_ptr<const rex::NativeOverlayAtlas> LayerAtlas(rex::u64 version) {
  auto atlas = std::make_shared<rex::NativeOverlayAtlas>();
  atlas->version = version;
  atlas->width = 4;
  atlas->height = 4;
  atlas->rgba.assign(4 * 4 * 4, 0xFF);
  return atlas;
}

}  // namespace

REX_TEST_CASE("a layer provider's quads land in window pixels with their colors", "[ui][layer]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  rex::test_ui::DeliverResize(1000, 500);
  app.Pump();
  LayerRenderer renderer;
  rex::u32 seen_w = 0;
  rex::u32 seen_h = 0;
  ui.SetLayerProvider([&](rex::ui::LayerFrame& frame) {
    seen_w = frame.window_width;
    seen_h = frame.window_height;
    frame.AddQuad({10.0f, 30.0f, 32.0f, 12.0f}, {20.0f, 21.0f, 41.0f, 40.0f}, 0x80112233u);
  });
  ui.DrawOverlays(renderer);
  CHECK(seen_w == 1000);
  CHECK(seen_h == 500);
  REQUIRE(renderer.frames == 1);
  CHECK(renderer.width == 1000.0f);
  REQUIRE(renderer.vertices.size() == 4);
  CHECK(renderer.vertices[0].x == 10.0f);
  CHECK(renderer.vertices[1].x == 30.0f);
  CHECK(renderer.vertices[2].y == 41.0f);
  CHECK(renderer.vertices[3].y == 40.0f);
  CHECK(renderer.vertices[0].color == 0x80112233u);
  REQUIRE(renderer.commands.size() == 1);
  CHECK(renderer.commands[0].atlas == 0);
  CHECK(renderer.commands[0].index_count == 6);
  CHECK(renderer.indices == std::vector<rex::u16>{0, 1, 2, 0, 2, 3});
  CHECK(renderer.layer_atlas == nullptr);
  ui.SetLayerProvider(nullptr);
  app.Shutdown();
}

REX_TEST_CASE("the layer draws under the corner line", "[ui][layer]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  LayerRenderer renderer;
  ui.SetCornerText([] { return std::string("60 fps"); });
  ui.SetLayerProvider([](rex::ui::LayerFrame& frame) {
    frame.AddRect(500.0f, 300.0f, 520.0f, 310.0f, 0xFF0000FFu);
  });
  ui.DrawOverlays(renderer);
  REQUIRE(renderer.frames == 1);
  REQUIRE(renderer.vertices.size() > 4);
  // The layer's quad comes first: the corner panel and its text are drawn over it.
  CHECK(renderer.vertices[0].x == 500.0f);
  CHECK(renderer.vertices[0].y == 300.0f);
  CHECK(renderer.vertices[0].color == 0xFF0000FFu);
  REQUIRE_FALSE(renderer.commands.empty());
  CHECK(renderer.commands[0].index_offset == 0);
  ui.SetLayerProvider(nullptr);
  ui.SetCornerText(nullptr);
  app.Shutdown();
}

REX_TEST_CASE("a cleared layer provider builds nothing and an empty one draws nothing",
              "[ui][layer]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  LayerRenderer renderer;
  int calls = 0;
  ui.SetLayerProvider([&calls](rex::ui::LayerFrame&) { ++calls; });
  ui.DrawOverlays(renderer);
  CHECK(calls == 1);
  CHECK(renderer.frames == 0);  // nothing added: no frame to draw
  ui.SetLayerProvider(nullptr);
  ui.DrawOverlays(renderer);
  CHECK(calls == 1);
  CHECK(renderer.frames == 0);
  app.Shutdown();
}

REX_TEST_CASE("the layer frame gives the game's picture in window pixels", "[ui][layer]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  rex::test_ui::DeliverResize(1922, 1112);
  app.Pump();
  LayerRenderer renderer;
  rex::ui::LayerFrame seen;
  ui.SetLayerProvider([&seen](rex::ui::LayerFrame& frame) {
    seen.picture_x = frame.picture_x;
    seen.picture_y = frame.picture_y;
    seen.picture_width = frame.picture_width;
    seen.picture_height = frame.picture_height;
    seen.picture_source_width = frame.picture_source_width;
    seen.picture_known = frame.picture_known;
  });
  // No paint yet: the whole window.
  ui.DrawOverlays(renderer);
  CHECK_FALSE(seen.picture_known);
  CHECK(seen.picture_x == 0.0f);
  CHECK(seen.picture_width == 1922.0f);
  CHECK(seen.picture_height == 1112.0f);
  // A 16:9 picture between two bars of 15 pixels.
  renderer.picture_known = true;
  renderer.picture = {.x = 0.0f,
                      .y = 15.0f / 1112.0f,
                      .width = 1.0f,
                      .height = 1081.0f / 1112.0f,
                      .source_width = 1280,
                      .source_height = 720};
  ui.DrawOverlays(renderer);
  CHECK(seen.picture_known);
  CHECK(seen.picture_x == 0.0f);
  CHECK(seen.picture_y == Catch::Approx(15.0f));
  CHECK(seen.picture_width == Catch::Approx(1922.0f));
  CHECK(seen.picture_height == Catch::Approx(1081.0f));
  CHECK(seen.picture_source_width == 1280);
  ui.SetLayerProvider(nullptr);
  app.Shutdown();
}

REX_TEST_CASE("textured layer quads sample the layer atlas and need one", "[ui][layer]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  LayerRenderer renderer;
  const auto atlas = LayerAtlas(7);
  bool give_atlas = true;
  ui.SetLayerProvider([&](rex::ui::LayerFrame& frame) {
    frame.AddRect(1.0f, 1.0f, 5.0f, 5.0f, 0xFFFFFFFFu);
    frame.AddTexturedRect(10.0f, 10.0f, 20.0f, 20.0f, 0.25f, 0.0f, 0.5f, 0.75f, 0xFF00FF00u);
    if (give_atlas) {
      frame.atlas = atlas;
    }
  });
  ui.DrawOverlays(renderer);
  REQUIRE(renderer.frames == 1);
  CHECK(renderer.layer_atlas == atlas);
  REQUIRE(renderer.commands.size() == 2);
  CHECK(renderer.commands[0].atlas == 0);
  CHECK(renderer.commands[1].atlas == 1);
  REQUIRE(renderer.vertices.size() == 8);
  CHECK(renderer.vertices[4].u == 0.25f);
  CHECK(renderer.vertices[5].u == 0.5f);
  CHECK(renderer.vertices[6].v == 0.75f);
  // Without the atlas the textured quad is left out; the solid one stays.
  give_atlas = false;
  ui.DrawOverlays(renderer);
  REQUIRE(renderer.frames == 2);
  CHECK(renderer.layer_atlas == nullptr);
  CHECK(renderer.vertices.size() == 4);
  REQUIRE(renderer.commands.size() == 1);
  CHECK(renderer.commands[0].atlas == 0);
  ui.SetLayerProvider(nullptr);
  app.Shutdown();
}

REX_TEST_CASE("a full layer list stays inside the u16 index range of each command",
              "[ui][layer]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  LayerRenderer renderer;
  constexpr int kQuads = 20000;  // 80000 vertices: more than one command addresses
  ui.SetLayerProvider([](rex::ui::LayerFrame& frame) {
    for (int i = 0; i < kQuads; ++i) {
      const auto x = static_cast<rex::f32>(i % 100);
      frame.AddRect(x, 0.0f, x + 1.0f, 1.0f, 0xFFFFFFFFu);
    }
  });
  ui.DrawOverlays(renderer);
  REQUIRE(renderer.frames == 1);
  CHECK(renderer.vertices.size() == static_cast<size_t>(kQuads) * 4);
  REQUIRE(renderer.commands.size() >= 2);
  size_t indices = 0;
  for (size_t i = 0; i < renderer.commands.size(); ++i) {
    const rex::NativeOverlayCommand& c = renderer.commands[i];
    const size_t end = i + 1 < renderer.commands.size()
                           ? static_cast<size_t>(renderer.commands[i + 1].base_vertex)
                           : renderer.vertices.size();
    CHECK(end - static_cast<size_t>(c.base_vertex) <= 65536);
    indices += c.index_count;
  }
  CHECK(indices == static_cast<size_t>(kQuads) * 6);
  ui.SetLayerProvider(nullptr);
  app.Shutdown();
}

REX_TEST_CASE("a layer corner that is not finite drops only that quad", "[ui][layer]") {
  UIApp app;
  REQUIRE(app.Start());
  rex::ui::IUISystem& ui = app.GetUI();
  LayerRenderer renderer;
  ui.SetLayerProvider([](rex::ui::LayerFrame& frame) {
    const rex::f32 nan = std::numeric_limits<rex::f32>::quiet_NaN();
    frame.AddQuad({0.0f, nan, 1.0f, 0.0f}, {0.0f, 0.0f, 1.0f, 1.0f}, 0xFFFFFFFFu);
    frame.AddRect(2.0f, 2.0f, 3.0f, 3.0f, 0xFFFFFFFFu);
    frame.AddRect(4.0f, 4.0f, 5.0f, 5.0f, 0x00FFFFFFu);  // clear: nothing
  });
  ui.DrawOverlays(renderer);
  REQUIRE(renderer.frames == 1);
  REQUIRE(renderer.vertices.size() == 4);
  CHECK(renderer.vertices[0].x == 2.0f);
  ui.SetLayerProvider(nullptr);
  app.Shutdown();
}
