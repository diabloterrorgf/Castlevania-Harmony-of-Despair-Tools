// OpenHoD online (F7.2): Xbox Live sessions (XGI app 0xFB) without a server. Ported from HarmonyRecomp's
// src/netplay/sessions.h (Wrexxial and contributors, BSD-3-Clause; notice in OPENHOD.md).

#pragma once

#include <cstdint>
#include <functional>

namespace online::game::sessions {

// XamSessionCreateHandle / XamSessionRefObjByHandle replacements.
uint32_t CreateHandle();
uint32_t ObjectForHandle(uint32_t handle);

// Handles an XGI message for a session or the local user's matchmaking
// contexts/properties. Returns false when the message should go to the SDK's
// XGI app instead (contexts/properties are recorded here and still forwarded).
bool HandleXgi(uint32_t message, uint32_t buffer_ptr, uint32_t buffer_length,
               uint32_t overlapped_ptr, uint32_t* result);

// Session id the local player is currently in (0 = none), for XNKID outputs.
uint64_t CurrentSessionId();

// Completes an XAM request: inline without an overlapped, otherwise
// immediately. Returns what the XMsg call itself should return.
uint32_t RunRequest(uint32_t overlapped_ptr, std::function<uint32_t()> work);

// The same for work that may wait for members, on a thread of ours: `wait` touches no guest memory and gives the work
// that writes the answer. That one never runs once the game cancelled the request or the title ended (guestjobs.h).
using Answer = std::function<uint32_t()>;
uint32_t RunSearch(uint32_t overlapped_ptr, std::function<Answer()> wait);

// XMsgCancelIORequest: the game gives a request up and may free its memory next. A search still under way is answered
// "cancelled" here; nothing writes to the request afterwards.
void CancelRequest(uint32_t overlapped_ptr);

// The title ended (its guest memory is about to go): searches under way write nothing more, and this PC's rooms and
// everything kept by guest address are forgotten. TitleLaunches: requests are taken again.
void TitleEnded();
void TitleLaunches();

}  // namespace online::game::sessions
