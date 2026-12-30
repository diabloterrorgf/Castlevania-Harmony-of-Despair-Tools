#include "xam/xam_bodies.h"

#include <rex/xam/original_body.h>

#include <vector>

namespace rex::xam {

namespace {

XAMBodyRegistrar* g_first = nullptr;
XAMBodyRegistrar* g_last = nullptr;

}  // namespace

std::span<const XAMBody> XAMExports::GetBodies() const {
  static const std::vector<XAMBody> kBodies = [] {
    std::vector<XAMBody> collected;
    for (const XAMBodyRegistrar* registrar = g_first; registrar; registrar = registrar->next_) {
      collected.push_back(registrar->body_);
    }
    return collected;
  }();
  return kBodies;
}

PPCFunc* FindOriginalXAMBody(std::string_view name) {
  for (const XAMBody& body : XAMExports{}.GetBodies()) {
    if (body.name == name) return body.function;
  }
  return nullptr;
}

XAMBodyRegistrar::XAMBodyRegistrar(std::string_view name, PPCFunc* function) noexcept
    : body_{name, function} {
  (g_last ? g_last->next_ : g_first) = this;
  g_last = this;
}

}  // namespace rex::xam
