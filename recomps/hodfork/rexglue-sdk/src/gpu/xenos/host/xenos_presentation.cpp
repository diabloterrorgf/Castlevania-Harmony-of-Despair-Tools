#include "gpu/xenos/host/xenos_presentation.h"

#include <utility>

#include "gpu/xenos/host/immediate_drawer.h"

namespace rex::gpu {

XenosPresentation::XenosPresentation(const NativeWindow& window) : surface_(window) {}

std::unique_ptr<XenosPresentation> XenosPresentation::Create(
    const NativeWindow& window, GraphicsProvider& provider, const XenosGraphicsDriverBase& driver,
    Presenter::HostGPULossCallback loss_callback) {
  std::unique_ptr<XenosPresentation> presentation(new XenosPresentation(window));
  presentation->presenter_ = provider.CreatePresenter(driver, std::move(loss_callback));
  if (!presentation->presenter_) {
    return nullptr;
  }
  presentation->drawer_ = provider.CreateImmediateDrawer();
  if (!presentation->drawer_) {
    return nullptr;
  }
  presentation->drawer_->SetPresenter(presentation->presenter_.get());
  presentation->native_ = std::make_unique<NativeOverlayRenderer>(*presentation->drawer_);
  presentation->presenter_->AddOverlayLayer(presentation.get(), 0);
  return presentation;
}

XenosPresentation::~XenosPresentation() {
  if (presenter_) {
    presenter_->RemoveOverlayLayer(this);
    presenter_->Attach(nullptr, nullptr);
  }
  native_.reset();
  if (drawer_) {
    drawer_->SetPresenter(nullptr);
  }
  drawer_.reset();
  presenter_.reset();
}

void XenosPresentation::Resize(u32 width, u32 height) {
  surface_.SetSize(width, height);
  if (attached_) {
    presenter_->OnSurfaceResize();
  }
}

#if REX_PLATFORM_ANDROID
void XenosPresentation::ChangeWindow(const NativeWindow& window) {
  // Our reference is held, so an equal address is the same window.
  if (window.type == surface_.GetWindow().type && window.window == surface_.GetWindow().window) {
    return;
  }
  // The host surface goes first: it was made from the window that SetWindow lets go of.
  presenter_->Attach(nullptr, nullptr);
  attached_ = false;
  surface_.SetWindow(window);
}
#endif

bool XenosPresentation::ConnectToWindow() {
#if REX_PLATFORM_ANDROID
  if (surface_.GetWindow().type == NativeWindow::Type::kNone) {
    return false;
  }
#endif
  u32 width = 0;
  u32 height = 0;
  if (!surface_.GetSize(width, height)) {
    return false;
  }
  if (!attached_) {
    attached_ = presenter_->Attach(this, &surface_);
  }
  return attached_;
}

void XenosPresentation::SetNativeOverlays(const NativeOverlayFrame& frame) {
  native_frame_ = native_->Update(frame) ? &frame : nullptr;
}

void XenosPresentation::Present() {
  presenter_->Paint(true);
  native_frame_ = nullptr;
}

void XenosPresentation::Draw(OverlayDrawContext& context) {
  if (native_frame_ != nullptr) {
    native_->Render(context, *native_frame_);
  }
}

}  // namespace rex::gpu
