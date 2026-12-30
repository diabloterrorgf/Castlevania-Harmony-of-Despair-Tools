// openhod: a chapter that leads straight into another when it is cleared (nextchapter.h).
#include "nextchapter.h"

#include <mutex>
#include <optional>
#include <utility>

#include "../stagetime.h"

namespace hod::nextchapter {

namespace {

struct State {
  std::mutex mu;
  std::optional<Next> follows;
  std::optional<ids::Uuid> own;
  bool asks = false;      // a stage runs in which a script may choose
  bool cleared = false;
};
State& S() {
  static State s;
  return s;
}

bool NameOk(std::string_view s) {
  if (s.empty() || s.size() > stagetime::kMaxName) return false;
  for (const char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.'))
      return false;
  return true;
}

}  // namespace

bool Parse(std::string_view text, Table* out, std::string* why) {
  out->clear();
  Table t;
  size_t line = 0;
  bool head = false;
  while (!text.empty()) {
    const size_t e = text.find('\n');
    std::string_view ln = text.substr(0, e);
    text.remove_prefix(e == std::string_view::npos ? text.size() : e + 1);
    ++line;
    if (!ln.empty() && ln.back() == '\r') ln.remove_suffix(1);
    if (ln.empty()) continue;
    if (!head) {
      if (ln != "next_chapter 1") break;
      head = true;
      continue;
    }
    const size_t gap = ln.find(' ');
    Next next;
    next.again = ln.ends_with(" self");
    const bool own = ln.ends_with(" own");
    ln.remove_suffix(next.again ? 5 : own ? 4 : 0);
    if (gap == std::string_view::npos || gap >= ln.size() || !NameOk(ln.substr(0, gap)) || !ids::Parse(ln.substr(gap + 1), &next.chapter) ||
        next.chapter.IsNil()) {
      *why = "line " + std::to_string(line) + ": a stage name and a chapter UUID";
      return false;
    }
    Level& level = t[std::string(ln.substr(0, gap))];
    if (own ? level.own.has_value() : level.next.has_value()) {
      *why = "line " + std::to_string(line) + ": this stage has a line already";
      return false;
    }
    if (own) level.own = next.chapter;
    else level.next = next;
  }
  if (!head) {
    *why = "it does not start with \"next_chapter 1\"";
    return false;
  }
  *out = std::move(t);
  return true;
}

void StageStart(const Level* level, bool asks) {
  State& s = S();
  std::lock_guard lock(s.mu);
  s.follows = level && asks ? level->next : std::nullopt;
  s.own = level ? level->own : std::nullopt;
  s.asks = asks;
  s.cleared = false;
}

void Cleared() {
  State& s = S();
  std::lock_guard lock(s.mu);
  s.cleared = true;
}

void StageEnd() {
  State& s = S();
  std::lock_guard lock(s.mu);
  s.asks = false;
}

bool Ask(const ids::Uuid* follows) {
  State& s = S();
  std::lock_guard lock(s.mu);
  if (!s.asks) return false;
  s.follows = follows ? std::optional(Next{*follows, s.own == *follows}) : std::nullopt;
  return true;
}

bool Leads() {
  State& s = S();
  std::lock_guard lock(s.mu);
  return s.follows && s.cleared;
}

void Stay() {
  State& s = S();
  std::lock_guard lock(s.mu);
  s.follows.reset();
}

bool Take(Next* follows) {
  State& s = S();
  std::lock_guard lock(s.mu);
  const std::optional<Next> to = std::exchange(s.follows, std::nullopt);
  const bool cleared = std::exchange(s.cleared, false);
  if (!to || !cleared) return false;
  *follows = *to;
  return true;
}

}  // namespace hod::nextchapter
