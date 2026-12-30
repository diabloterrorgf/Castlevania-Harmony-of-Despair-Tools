// OpenHoD online: where our room server is (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md §3, §4 in the HoD Tools repo).
#pragma once

#include <string>
#include <string_view>

namespace online::room {

// "https://<name>", no slash at the end. HoD Tools has the same address (hodlib/roomserver.py, URL; a test compares them).
// Empty would mean: no server, and room codes can't be chosen.
inline constexpr char kRoomServer[] = "https://openhod-rooms.openhod.workers.dev";

// Whether room codes can be used at all in this build.
inline constexpr bool kRoomCodesReady = kRoomServer[0] != '\0';

// An address to use in place of kRoomServer (--hod.roomserver, HOD_ROOM_SERVER; tests only): https://<name>[:port], or this PC,
// http://127.0.0.1:<port>. Without TLS nothing else is taken: the words we send there let somebody into the room.
inline bool GoodServerAddress(std::string_view a) {
  const auto rest_is = [](std::string_view s, std::string_view signs) {
    return !s.empty() && s.find_first_not_of(signs) == std::string_view::npos;
  };
  constexpr std::string_view kLocal = "http://127.0.0.1:", kTls = "https://";
  if (a.starts_with(kLocal)) return a.size() <= kLocal.size() + 5 && rest_is(a.substr(kLocal.size()), "0123456789");
  return a.starts_with(kTls) && a.size() < 256 &&
         rest_is(a.substr(kTls.size()), "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-:") && a[kTls.size()] != ':';
}

// An address the server names in place of its own ("moved"): https and a name, nothing else.
inline bool GoodNewAddress(std::string_view a) {
  constexpr std::string_view kTls = "https://";
  return a.starts_with(kTls) && a.size() >= kTls.size() + 4 && a.size() <= kTls.size() + 200 &&
         a.substr(kTls.size()).find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789.-") == std::string_view::npos;
}

}  // namespace online::room
