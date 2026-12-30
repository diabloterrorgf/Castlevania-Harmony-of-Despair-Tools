/**
 * @file        tests/unit/ui/prompt_dialog_test.cpp
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 *
 * @modified    OpenHoD fork F8a, 2026 - the native overlay's prompt (no ImGui): layout, keys,
 *              text input, pad routing, notices and the corner line
 */

#include "rex_test.h"

#include <chrono>
#include <memory>
#include <string>

#include <rex/hid/pad.h>
#include <rex/input_keys.h>
#include <rex/ui/dialog.h>

#include "ui/native/native_draw.h"
#include "ui/native/native_font.h"
#include "ui/native/native_font_data.h"
#include "ui/native/native_overlay.h"
#include "ui/native/native_text.h"
#include "ui/prompt.h"

using rex::InputEvent;
using rex::KeyModifiers;
using rex::VirtualKey;
using rex::ui::PromptConfig;
using rex::ui::PromptDialog;
using rex::ui::PromptDone;
using rex::ui::PromptResult;
using rex::ui::native::NativeOverlay;
using rex::ui::native::NoticeBoard;

namespace {

struct Answers {
  int calls = 0;
  PromptResult last;

  PromptDone Done() {
    return PromptDone([this](PromptResult result) {
      ++calls;
      last = std::move(result);
    });
  }
};

struct Host {
  rex::u16 pad = 0;
  bool text_input = false;
  int text_input_calls = 0;
  std::string clipboard;
  NoticeBoard board;
  std::unique_ptr<NativeOverlay> overlay;

  Host() {
    NativeOverlay::Hooks hooks;
    hooks.read_pad = [this]() -> rex::u16 { return pad; };
    hooks.set_text_input = [this](bool on) {
      text_input = on;
      ++text_input_calls;
    };
    hooks.get_clipboard = [this] { return clipboard; };
    overlay = std::make_unique<NativeOverlay>(std::move(hooks), board);
  }

  const rex::NativeOverlayFrame* Frame(rex::u32 w = 1280, rex::u32 h = 720) {
    return overlay->BuildFrame(w, h, std::chrono::steady_clock::now());
  }

  void Frames(int count) {
    for (int i = 0; i < count; ++i) {
      Frame();
    }
  }

  bool Key(VirtualKey key, KeyModifiers modifiers = KeyModifiers::kNone) {
    InputEvent event{.type = InputEvent::Type::kKeyDown, .key = key, .modifiers = modifiers};
    overlay->HandleInput(event);
    return event.handled;
  }

  bool Char(char32_t c) {
    InputEvent event{.type = InputEvent::Type::kKeyChar, .character = static_cast<rex::u32>(c)};
    overlay->HandleInput(event);
    return event.handled;
  }
};

bool Inside(const rex::ui::native::Rect& inner, const rex::ui::native::Rect& outer) {
  return inner.left >= outer.left && inner.top >= outer.top && inner.right <= outer.right &&
         inner.bottom <= outer.bottom;
}

}  // namespace

// --- Text and font -----------------------------------------------------------------------------

REX_TEST_CASE("native text decodes and encodes UTF-8", "[ui][native]") {
  using rex::ui::native::DecodeUtf8;
  using rex::ui::native::EncodeUtf8;
  const std::string mixed = "A\xC3\xA9\xE3\x81\x82\xF0\x9F\x98\x80";  // A, e acute, hiragana a, emoji
  const std::u32string decoded = DecodeUtf8(mixed);
  REQUIRE(decoded.size() == 4);
  CHECK(decoded[1] == 0xE9);
  CHECK(decoded[2] == 0x3042);
  CHECK(decoded[3] == 0x1F600);
  CHECK(EncodeUtf8(decoded) == mixed);
  // A stray continuation byte and a cut sequence become U+FFFD.
  const std::u32string bad = DecodeUtf8("\x80x\xE3\x81");
  REQUIRE(bad.size() == 4);  // (each byte of the cut sequence is one U+FFFD)
  CHECK(bad[0] == 0xFFFD);
  CHECK(bad[1] == U'x');
  CHECK(bad[2] == 0xFFFD);
  CHECK(bad[3] == 0xFFFD);
}

REX_TEST_CASE("the native font loads the embedded face and measures text", "[ui][native]") {
  const auto embedded = rex::ui::native::EmbeddedFontData();
  CHECK(embedded.size() == 162588);
  REQUIRE(embedded.size() > 4);
  CHECK(embedded[1] == 1);
  rex::ui::native::Font font;
  REQUIRE(font.GetFaceCount() >= 1);
  font.SetPixelSize(20.0f);
  CHECK(font.GetLineHeight() >= 20.0f);
  CHECK(font.GetLineHeight() <= 30.0f);
  const rex::f32 one = font.Measure(U"W");
  const rex::f32 two = font.Measure(U"WW");
  CHECK(one > 5.0f);
  CHECK(two == one * 2.0f);
  CHECK(font.Get(U'A').visible);
  CHECK_FALSE(font.Get(U' ').visible);
  CHECK(font.Get(U' ').advance > 0.0f);
  // Glyphs of a larger size are wider.
  font.SetPixelSize(40.0f);
  CHECK(font.Measure(U"W") > one * 1.5f);
}

REX_TEST_CASE("the native atlas makes a new snapshot only after a glyph is added", "[ui][native]") {
  rex::ui::native::Font font;
  font.SetPixelSize(18.0f);
  (void)font.Get(U'a');
  const auto first = font.GetAtlas();
  REQUIRE(first);
  CHECK(first->rgba.size() == static_cast<size_t>(first->width) * first->height * 4);
  // The white block for solid quads.
  CHECK(first->rgba[3] == 0xFF);
  (void)font.Get(U'a');
  CHECK(font.GetAtlas() == first);
  (void)font.Get(U'b');
  const auto second = font.GetAtlas();
  CHECK(second != first);
  CHECK(second->version > first->version);
}

REX_TEST_CASE("the native atlas grows and keeps the glyphs it holds", "[ui][native]") {
  rex::ui::native::Font font;
  font.SetPixelSize(120.0f);
  const rex::u64 generation = font.GetLayoutGeneration();
  for (char32_t c = U'!'; c <= U'~'; ++c) {
    (void)font.Get(c);
  }
  CHECK(font.GetLayoutGeneration() != generation);
  const auto atlas = font.GetAtlas();
  CHECK(atlas->height > 512);
  const rex::ui::native::Glyph& a = font.Get(U'A');
  CHECK(a.v1 <= 1.0f);
  CHECK(a.u1 <= 1.0f);
  CHECK(a.v1 > a.v0);
}

REX_TEST_CASE("text wraps at spaces, at line breaks and inside long words", "[ui][native]") {
  rex::ui::native::Font font;
  font.SetPixelSize(20.0f);
  const rex::f32 width = font.Measure(U"Unsaved data will") + 1.0f;
  const auto lines = rex::ui::native::WrapText(
      font, U"Unsaved data will be lost. Are you sure?\nSecond line", width);
  REQUIRE(lines.size() >= 3);
  CHECK(lines[0] == U"Unsaved data will");
  for (const auto& line : lines) {
    CHECK(font.Measure(line) <= width);
  }
  CHECK(lines.back() == U"Second line");
  const auto broken = rex::ui::native::WrapText(font, U"WWWWWWWWWWWWWWWWWWWW", font.Measure(U"WWWW"));
  CHECK(broken.size() == 5);
}

// --- The prompt --------------------------------------------------------------------------------

REX_TEST_CASE("a prompt completes once with the pressed button", "[ui][prompt]") {
  Answers answers;
  {
    PromptDialog dialog({.title = "Pick", .buttons = {"No", "Yes"}}, answers.Done());
    dialog.Choose(1);
    CHECK(dialog.IsDone());
    CHECK(answers.calls == 1);
    CHECK_FALSE(answers.last.canceled);
    CHECK(answers.last.button == 1);
    dialog.Choose(0);
  }
  CHECK(answers.calls == 1);
}

REX_TEST_CASE("pad B on a button prompt picks the last button once", "[ui][prompt]") {
  Answers answers;
  PromptDialog dialog({.title = "Exit Game", .buttons = {"Yes", "No"}}, answers.Done());
  dialog.OnPad(rex::hid::kPadB);
  CHECK(answers.calls == 1);
  CHECK_FALSE(answers.last.canceled);
  CHECK(answers.last.button == 1);
  dialog.OnPad(rex::hid::kPadB);
  CHECK(answers.calls == 1);
}

REX_TEST_CASE("the pad moves the focus and A presses the focused button", "[ui][prompt]") {
  Answers answers;
  PromptDialog dialog({.title = "Q", .buttons = {"One", "Two", "Three"}}, answers.Done());
  CHECK(dialog.GetFocus() == 0);
  dialog.OnPad(rex::hid::kPadDPadRight);
  dialog.OnPad(rex::hid::kPadRightShoulder);
  CHECK(dialog.GetFocus() == 2);
  dialog.OnPad(rex::hid::kPadDPadRight);  // wraps
  CHECK(dialog.GetFocus() == 0);
  dialog.OnPad(rex::hid::kPadDPadLeft);
  CHECK(dialog.GetFocus() == 2);
  dialog.OnPad(rex::hid::kPadA);
  CHECK(answers.calls == 1);
  CHECK(answers.last.button == 2);
}

REX_TEST_CASE("keys move the focus; Enter presses it and Escape picks the last", "[ui][prompt]") {
  Answers enter;
  PromptDialog first({.title = "Q", .buttons = {"Yes", "No"}}, enter.Done());
  CHECK(first.OnKey(VirtualKey::kRight, KeyModifiers::kNone));
  CHECK(first.GetFocus() == 1);
  CHECK(first.OnKey(VirtualKey::kTab, KeyModifiers::kShift));
  CHECK(first.GetFocus() == 0);
  CHECK(first.OnKey(VirtualKey::kReturn, KeyModifiers::kNone));
  CHECK(enter.calls == 1);
  CHECK(enter.last.button == 0);

  Answers escape;
  PromptDialog second({.title = "Q", .buttons = {"Yes", "No"}}, escape.Done());
  CHECK(second.OnKey(VirtualKey::kEscape, KeyModifiers::kNone));
  CHECK(escape.calls == 1);
  CHECK_FALSE(escape.last.canceled);
  CHECK(escape.last.button == 1);

  Answers space;
  PromptDialog third({.title = "Q"}, space.Done());
  CHECK(third.GetButtons().size() == 1);
  CHECK_FALSE(third.OnKey(VirtualKey::kA, KeyModifiers::kNone));
  CHECK(third.OnKey(VirtualKey::kSpace, KeyModifiers::kNone));
  CHECK(space.calls == 1);
  CHECK(space.last.button == 0);
}

REX_TEST_CASE("a text prompt edits, pastes and returns its text", "[ui][prompt]") {
  Answers answers;
  PromptDialog dialog({.title = "Name", .text_input = true, .default_text = "abc"},
                      answers.Done());
  CHECK(dialog.GetText() == "abc");
  CHECK(dialog.GetCaret() == 3);
  CHECK(dialog.OnKey(VirtualKey::kBack, KeyModifiers::kNone));
  CHECK(dialog.OnChar(U'Z'));
  CHECK(dialog.GetText() == "abZ");
  CHECK(dialog.OnKey(VirtualKey::kHome, KeyModifiers::kNone));
  CHECK(dialog.OnKey(VirtualKey::kDelete, KeyModifiers::kNone));
  CHECK(dialog.GetText() == "bZ");
  CHECK(dialog.OnKey(VirtualKey::kRight, KeyModifiers::kNone));
  CHECK(dialog.OnChar(0x00E9));  // e acute
  CHECK(dialog.GetText() == "b\xC3\xA9Z");
  CHECK(dialog.OnKey(VirtualKey::kEnd, KeyModifiers::kNone));
  dialog.Paste("x\ny");
  CHECK(dialog.GetText() == "b\xC3\xA9Zx y");
  CHECK_FALSE(dialog.OnChar(0x08));  // control characters are not text
  CHECK(dialog.OnKey(VirtualKey::kReturn, KeyModifiers::kNone));
  CHECK(answers.calls == 1);
  CHECK_FALSE(answers.last.canceled);
  CHECK(answers.last.button == 0);
  CHECK(answers.last.text == "b\xC3\xA9Zx y");
}

REX_TEST_CASE("a text prompt holds max_length characters", "[ui][prompt]") {
  Answers answers;
  PromptDialog dialog(
      {.title = "Name", .text_input = true, .default_text = "abcdef", .max_length = 3},
      answers.Done());
  CHECK(dialog.GetText() == "abc");
  CHECK(dialog.OnKey(VirtualKey::kBack, KeyModifiers::kNone));
  dialog.Paste("XYZ");
  CHECK(dialog.GetText() == "abX");
  CHECK_FALSE(dialog.OnChar(U'Q'));
}

REX_TEST_CASE("Escape and the Cancel button cancel a text prompt; pad B leaves it alone",
              "[ui][prompt]") {
  Answers escape;
  PromptDialog first({.title = "Name", .text_input = true}, escape.Done());
  first.OnPad(rex::hid::kPadB);
  CHECK(escape.calls == 0);
  CHECK(first.OnKey(VirtualKey::kEscape, KeyModifiers::kNone));
  CHECK(escape.calls == 1);
  CHECK(escape.last.canceled);

  Answers cancel;
  PromptDialog second({.title = "Name", .text_input = true, .default_text = "x"}, cancel.Done());
  second.OnPad(rex::hid::kPadDPadRight);
  CHECK(second.GetFocus() == 1);
  second.OnPad(rex::hid::kPadA);
  CHECK(cancel.calls == 1);
  CHECK(cancel.last.canceled);
}

REX_TEST_CASE("a text prompt takes two labels of the program's own", "[ui][prompt]") {
  Answers answers;
  PromptDialog named({.title = "Name", .buttons = {"Ja", "Nein"}, .text_input = true},
                     answers.Done());
  CHECK(named.GetButtons() == std::vector<std::string>{"Ja", "Nein"});
  named.OnPad(rex::hid::kPadDPadRight);
  named.OnPad(rex::hid::kPadA);
  CHECK(answers.last.canceled);
  Answers other;
  PromptDialog one({.title = "Name", .buttons = {"Only"}, .text_input = true}, other.Done());
  CHECK(one.GetButtons() == std::vector<std::string>{"OK", "Cancel"});
}

REX_TEST_CASE("a prompt destroyed without a button completes cancelled", "[ui][prompt]") {
  Answers answers;
  {
    PromptDialog dialog({.title = "Pick"}, answers.Done());
    CHECK(answers.calls == 0);
  }
  CHECK(answers.calls == 1);
  CHECK(answers.last.canceled);
}

REX_TEST_CASE("a prompt lays out inside the window at every size and a click picks a button",
              "[ui][prompt]") {
  const std::pair<rex::u32, rex::u32> sizes[] = {
      {640, 480}, {1280, 720}, {1920, 1080}, {3840, 2160}, {800, 1200}};
  for (const auto& [w, h] : sizes) {
    Answers answers;
    rex::ui::native::Font font;
    const rex::f32 scale = NativeOverlay::ScaleFor(h);
    font.SetPixelSize(18.0f * scale);
    PromptDialog dialog(
        {.title = "Exit Game",
         .body = "Return to the title screen? Unsaved data will be lost. Are you sure?",
         .buttons = {"Yes", "No"}},
        answers.Done());
    dialog.Layout(font, static_cast<rex::f32>(w), static_cast<rex::f32>(h), scale);
    const rex::ui::native::Rect window{0.0f, 0.0f, static_cast<rex::f32>(w),
                                       static_cast<rex::f32>(h)};
    CHECK(Inside(dialog.GetBox(), window));
    REQUIRE(dialog.GetButtonRects().size() == 2);
    for (const auto& r : dialog.GetButtonRects()) {
      CHECK(Inside(r, dialog.GetBox()));
    }
    // Side by side, Yes left of No.
    CHECK(dialog.GetButtonRects()[0].right <= dialog.GetButtonRects()[1].left);
    const auto& no = dialog.GetButtonRects()[1];
    CHECK_FALSE(dialog.OnPointer(no.left - 100000.0f, no.top, true));
    CHECK(dialog.OnPointer((no.left + no.right) * 0.5f, (no.top + no.bottom) * 0.5f, true));
    CHECK(answers.calls == 1);
    CHECK(answers.last.button == 1);
  }
}

REX_TEST_CASE("many buttons stack when they do not fit a row", "[ui][prompt]") {
  Answers answers;
  rex::ui::native::Font font;
  font.SetPixelSize(18.0f);
  PromptDialog dialog({.title = "Pick a slot",
                       .buttons = {"Save slot one (empty)", "Save slot two (empty)",
                                   "Save slot three (empty)", "Cancel"}},
                      answers.Done());
  dialog.Layout(font, 640.0f, 720.0f, 1.0f);
  const auto& rects = dialog.GetButtonRects();
  REQUIRE(rects.size() == 4);
  for (size_t i = 1; i < rects.size(); ++i) {
    CHECK(rects[i].top >= rects[i - 1].bottom);
    CHECK(Inside(rects[i], dialog.GetBox()));
  }
}

// --- The overlay: pad routing, input, frames, notices -----------------------------------------

REX_TEST_CASE("a prompt takes the pad: B held at open is ignored, a new B picks the last button",
              "[ui][prompt][native]") {
  Host host;
  Answers answers;
  host.pad = rex::hid::kPadB;  // (held when the box opens: the press that led to it)
  host.overlay->AddPrompt({.title = "Exit Game", .buttons = {"Yes", "No"}}, answers.Done());
  host.Frames(4);
  CHECK(answers.calls == 0);
  host.pad = 0;
  host.Frames(2);
  CHECK(answers.calls == 0);
  host.pad = rex::hid::kPadB;
  host.Frames(1);
  CHECK(answers.calls == 1);
  CHECK_FALSE(answers.last.canceled);
  CHECK(answers.last.button == 1);
  CHECK_FALSE(host.overlay->HasPrompts());
}

REX_TEST_CASE("pad A presses the focused (first) button: A held at open is ignored",
              "[ui][prompt][native]") {
  Host host;
  Answers answers;
  host.pad = rex::hid::kPadA;  // (held when the box opens: the press that chose Exit Game)
  host.overlay->AddPrompt({.title = "Exit Game", .buttons = {"Yes", "No"}}, answers.Done());
  host.Frames(4);
  CHECK(answers.calls == 0);
  host.pad = 0;
  host.Frames(2);
  host.pad = rex::hid::kPadA;
  host.Frames(1);
  CHECK(answers.calls == 1);
  CHECK_FALSE(answers.last.canceled);
  CHECK(answers.last.button == 0);
}

REX_TEST_CASE("a held pad button fires once, not every frame", "[ui][prompt][native]") {
  Host host;
  Answers answers;
  host.overlay->AddPrompt({.title = "Q", .buttons = {"A", "B", "C", "D"}}, answers.Done());
  host.Frames(1);
  host.pad = rex::hid::kPadDPadRight;
  host.Frames(5);
  REQUIRE(host.overlay->GetTopPrompt() != nullptr);
  CHECK(host.overlay->GetTopPrompt()->GetFocus() == 1);
  host.pad = 0;
  host.Frames(1);
  host.pad = rex::hid::kPadDPadRight;
  host.Frames(1);
  CHECK(host.overlay->GetTopPrompt()->GetFocus() == 2);
}

REX_TEST_CASE("with two prompts open, pad B answers only the top one, then the next takes over",
              "[ui][prompt][native]") {
  Host host;
  Answers lower;
  Answers upper;
  host.overlay->AddPrompt({.title = "Exit Game", .buttons = {"Yes", "No"}}, lower.Done());
  host.Frames(3);
  host.overlay->AddPrompt({.title = "Overwrite?", .buttons = {"Keep", "Overwrite"}},
                          upper.Done());
  host.Frames(3);
  host.pad = rex::hid::kPadB;
  host.Frames(1);
  CHECK(upper.calls == 1);
  CHECK(upper.last.button == 1);
  // The B that answered the upper prompt is still held: the lower one waits for a release.
  CHECK(lower.calls == 0);
  host.Frames(3);
  CHECK(lower.calls == 0);
  host.pad = 0;
  host.Frames(1);
  host.pad = rex::hid::kPadB;
  host.Frames(1);
  CHECK(lower.calls == 1);
  CHECK(lower.last.button == 1);
}

REX_TEST_CASE("the overlay routes keys to the top prompt and keeps typing from the game",
              "[ui][prompt][native]") {
  Host host;
  Answers answers;
  InputEvent idle{.type = InputEvent::Type::kKeyDown, .key = VirtualKey::kA};
  CHECK_FALSE(host.overlay->HandleInput(idle));
  CHECK_FALSE(idle.handled);

  host.overlay->AddPrompt({.title = "Name", .text_input = true}, answers.Done());
  CHECK(host.text_input);
  CHECK(host.Key(VirtualKey::kA));  // a letter is the prompt's (its character comes as KeyChar)
  CHECK_FALSE(host.Key(VirtualKey::kF11));  // F-keys still reach the binds
  CHECK(host.Char(U'h'));
  CHECK(host.Char(U'i'));
  host.clipboard = "!";
  CHECK(host.Key(VirtualKey::kV, KeyModifiers::kCtrl));
  CHECK(host.overlay->GetTopPrompt()->GetText() == "hi!");
  CHECK(host.Key(VirtualKey::kReturn));
  CHECK(answers.calls == 1);
  CHECK(answers.last.text == "hi!");
  CHECK_FALSE(host.text_input);
  CHECK_FALSE(host.overlay->HasPrompts());

  // On a button prompt only the keys it uses are taken.
  Answers box;
  host.overlay->AddPrompt({.title = "Q", .buttons = {"Yes", "No"}}, box.Done());
  CHECK_FALSE(host.text_input);
  CHECK_FALSE(host.Key(VirtualKey::kA));
  CHECK(host.Key(VirtualKey::kRight));
  CHECK(host.Key(VirtualKey::kReturn));
  CHECK(box.last.button == 1);
}

REX_TEST_CASE("CancelPrompts completes every open prompt cancelled", "[ui][prompt][native]") {
  Host host;
  Answers a;
  Answers b;
  host.overlay->AddPrompt({.title = "A"}, a.Done());
  host.overlay->AddPrompt({.title = "B", .text_input = true}, b.Done());
  CHECK(host.overlay->GetPromptCount() == 2);
  host.overlay->CancelPrompts();
  CHECK(a.calls == 1);
  CHECK(a.last.canceled);
  CHECK(b.calls == 1);
  CHECK(b.last.canceled);
  CHECK_FALSE(host.overlay->HasPrompts());
  CHECK_FALSE(host.text_input);
}

REX_TEST_CASE("an overlay frame draws the prompt within the window with the atlas",
              "[ui][native]") {
  Host host;
  CHECK(host.Frame() == nullptr);  // nothing to show
  Answers answers;
  host.overlay->AddPrompt({.title = "Exit Game", .body = "Return to the title screen?",
                           .buttons = {"Yes", "No"}},
                          answers.Done());
  const rex::NativeOverlayFrame* frame = host.Frame(1920, 1080);
  REQUIRE(frame != nullptr);
  CHECK(frame->width == 1920.0f);
  CHECK(frame->height == 1080.0f);
  REQUIRE(frame->atlas);
  CHECK_FALSE(frame->commands.empty());
  CHECK(frame->vertices.size() % 4 == 0);
  CHECK(frame->indices.size() == frame->vertices.size() / 4 * 6);
  rex::u32 indexed = 0;
  for (const auto& command : frame->commands) {
    indexed += command.index_count;
    CHECK(command.index_offset + command.index_count <= frame->indices.size());
  }
  CHECK(indexed == frame->indices.size());
  for (const auto& v : frame->vertices) {
    CHECK(v.x >= 0.0f);
    CHECK(v.x <= 1920.0f);
    CHECK(v.y >= 0.0f);
    CHECK(v.y <= 1080.0f);
    CHECK(v.u >= 0.0f);
    CHECK(v.u <= 1.0f);
    CHECK(v.v >= 0.0f);
    CHECK(v.v <= 1.0f);
  }
}

REX_TEST_CASE("notices show for their time, at most four, and the corner line every frame",
              "[ui][native]") {
  NoticeBoard board;
  CHECK_FALSE(board.HasContent());
  const auto now = std::chrono::steady_clock::now();
  board.Post("Frame rate limit: 30 FPS", 3.0, now);
  CHECK(board.HasContent());
  CHECK(board.TakeLive(now + std::chrono::seconds(1)).size() == 1);
  CHECK(board.TakeLive(now + std::chrono::seconds(4)).empty());
  CHECK_FALSE(board.HasContent());
  for (int i = 0; i < 6; ++i) {
    board.Post("n" + std::to_string(i), 3.0, now);
  }
  const auto live = board.TakeLive(now);
  REQUIRE(live.size() == NoticeBoard::kMaxNotices);
  CHECK(live.front().text == "n2");
  CHECK(live.back().text == "n5");
  board.Clear();
  int calls = 0;
  board.SetCornerText([&calls] {
    ++calls;
    return std::string("60 FPS  16.7 ms");
  });
  CHECK(board.HasContent());
  CHECK(board.CornerText() == "60 FPS  16.7 ms");
  CHECK(calls == 1);
  board.SetCornerText(nullptr);
  CHECK_FALSE(board.HasContent());
  CHECK(board.CornerText().empty());
}

REX_TEST_CASE("an overlay frame shows notices and the corner line without a prompt",
              "[ui][native]") {
  Host host;
  // Posted half a second ago: a notice fades in over its first 0.15 s, so a frame built right
  // after Post draws nothing yet.
  host.board.Post("Frame rate limit: 30 FPS", 3.0,
                  std::chrono::steady_clock::now() - std::chrono::milliseconds(500));
  const rex::NativeOverlayFrame* frame = host.Frame();
  REQUIRE(frame != nullptr);
  const size_t with_notice = frame->vertices.size();
  CHECK(with_notice > 0);
  host.board.SetCornerText([] { return std::string("60 FPS  16.7 ms"); });
  frame = host.Frame();
  REQUIRE(frame != nullptr);
  CHECK(frame->vertices.size() > with_notice);
  host.board.Clear();
  CHECK(host.Frame() == nullptr);
}

REX_TEST_CASE("the corner line and the notices keep clear of what covers the window's sides",
              "[ui][native]") {
  // The box round everything drawn: {left, top, right, bottom}.
  const auto drawn = [](const rex::NativeOverlayFrame* frame) {
    REQUIRE(frame != nullptr);
    rex::ui::native::Rect box{1e9f, 1e9f, -1e9f, -1e9f};
    for (const auto& v : frame->vertices) {
      box.left = std::min(box.left, v.x);
      box.top = std::min(box.top, v.y);
      box.right = std::max(box.right, v.x);
      box.bottom = std::max(box.bottom, v.y);
    }
    return box;
  };
  Host host;
  host.board.SetCornerText([] { return std::string("60 FPS  16.7 ms"); });
  const auto before = drawn(host.Frame());
  CHECK(before.left == 10.0f);
  CHECK(before.top == 10.0f);
  host.overlay->SetMargins(90, 30);
  const auto after = drawn(host.Frame());
  CHECK(after.left == before.left + 90.0f);
  CHECK(after.top == before.top + 30.0f);
  CHECK(after.right == before.right + 90.0f);
  host.board.SetCornerText(nullptr);
  host.board.Post(std::string(400, 'n'), 3.0,
                  std::chrono::steady_clock::now() - std::chrono::milliseconds(500));
  const auto notice = drawn(host.Frame());
  CHECK(notice.left >= 90.0f);
  CHECK(notice.right <= 1280.0f - 90.0f);
  CHECK(notice.bottom <= 720.0f - 30.0f);
}
