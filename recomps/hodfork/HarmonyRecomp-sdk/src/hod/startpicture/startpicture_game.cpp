// OpenHoD: the phone's start picture, the game's side (startpicture.h).
#include <algorithm>
#include <atomic>

#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>

#include "../levelrules/lr_mem.h"
#include "../ports/loading_page.h"
#include "startpicture.h"

#if defined(__ANDROID__)
#include <jni.h>
#endif

namespace hod::startpicture {
namespace {
std::atomic<bool> g_drew{false};
}  // namespace

void Drew() {
  if (!g_drew.exchange(true)) REXLOG_INFO("openhod: start: the game draws its first picture");
}

}  // namespace hod::startpicture

// The logos' draw (scene 0, vt 0x821E9E88 +28), the first thing the game draws. +84: the picture, 0 until its files are read.
REX_EXTERN(__imp__sub_8247E250);
REX_HOOK_RAW(sub_8247E250) {
  const uint32_t scene = ctx.r3.u32;
  __imp__sub_8247E250(ctx, base);
  if (hod::levelrules::mem::L32(base, scene + 84)) hod::startpicture::Drew();
}

// The title's draw (scene 1, vt 0x821E9FE4 +28): a start with a launch request has no logos (../play). +104: its picture.
REX_EXTERN(__imp__sub_82480F70);
REX_HOOK_RAW(sub_82480F70) {
  const uint32_t scene = ctx.r3.u32;
  __imp__sub_82480F70(ctx, base);
  if (hod::levelrules::mem::L32(base, scene + 104)) hod::startpicture::Drew();
}

#if defined(__ANDROID__)
// HoD Tools' tools/recompfork/android/java/dev/openhod/app/StartPicture.java, on the app's own thread only.
extern "C" JNIEXPORT jint JNICALL Java_dev_openhod_app_StartPicture_nativeStart(JNIEnv*, jclass) {
  namespace sp = hod::startpicture;
  // (the time counts while the app asks: not in the background)
  static int64_t ready_ms = 0, asked = 0;
  if (hod::loadingpage::Playing()) sp::Drew();   // (a start straight into a stage has no logos)
  const auto progress = rex::gpu::GetStartProgress();
  const int64_t now = hod::loadingpage::NowMs();
  if (progress.finished && asked) ready_ms += std::min<int64_t>(now - asked, 1000);
  asked = now;
  return sp::Answer(progress, sp::g_drew.load(), ready_ms);
}
#endif
