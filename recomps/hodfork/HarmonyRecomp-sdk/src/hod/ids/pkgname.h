// OpenHoD: a package's number from its file's name, for any number (T-recomp-fork-nolimit-chapters step 5; HoD Tools
// docs/research/OPENHOD_NOLIMIT_CHAPTERS.md sections 6 and 9).
//
// A package is a content folder with 000info\package<number>.dat. The game writes such numbers with "%02d", so a number
// has one spelling: two digits below 100, no leading zero from 100 on. The game itself reads exactly two digits. Every
// reader in the source uses this one: a name with another spelling is no package, for all of them alike.
#pragma once

#include <cstdint>
#include <string_view>

namespace hod::ids {

// The number "%02d" writes as `digits`; 0: none (not digits, another spelling, zero, or above 2^31 - 1: the game keeps
// the number in a signed word).
constexpr uint32_t NumberOfDigits(std::string_view digits) {
  if (digits.size() < 2 || digits.size() > 10 || (digits.size() > 2 && digits[0] == '0')) return 0;
  uint64_t n = 0;
  for (const char c : digits) {
    if (c < '0' || c > '9') return 0;
    n = n * 10 + static_cast<uint64_t>(c - '0');
  }
  return n <= 0x7FFFFFFFu ? static_cast<uint32_t>(n) : 0;
}

// a == b, letters in any case (`b` is given in lower case).
constexpr bool SameLetters(std::string_view a, std::string_view b) {
  if (a.size() != b.size()) return false;
  for (size_t i = 0; i < a.size(); ++i) {
    const char c = a[i] >= 'A' && a[i] <= 'Z' ? static_cast<char>(a[i] + 32) : a[i];
    if (c != b[i]) return false;
  }
  return true;
}

// The number in the file name "package<number>.dat" (any case, as Windows names are); 0: not such a name.
constexpr uint32_t PackageOfFileName(std::string_view name) {
  constexpr std::string_view kHead = "package", kTail = ".dat";
  if (name.size() <= kHead.size() + kTail.size() || !SameLetters(name.substr(0, kHead.size()), kHead) ||
      !SameLetters(name.substr(name.size() - kTail.size()), kTail))
    return 0;
  return NumberOfDigits(name.substr(kHead.size(), name.size() - kHead.size() - kTail.size()));
}

}  // namespace hod::ids
