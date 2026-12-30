// OpenHoD: Discord Rich Presence and Join, the protocol part (discord_rpc.h).

#include "discord_rpc.h"

#include <cstdio>

#include "../mesh/clean.h"
#include "../room/code.h"

namespace online::discord {
namespace {

void PutU32(std::string* out, uint32_t v) {
  for (int i = 0; i < 4; ++i) out->push_back(static_cast<char>((v >> (8 * i)) & 0xFF));
}

uint32_t GetU32(const uint8_t* p) {
  return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8) | (static_cast<uint32_t>(p[2]) << 16) |
         (static_cast<uint32_t>(p[3]) << 24);
}

// Bytes in the UTF-8 sequence that starts at s[i], 0 when it is not a valid one (overlong, surrogate, > U+10FFFF,
// cut short).
size_t Utf8Len(const std::string& s, size_t i) {
  const auto b = [&](size_t k) { return static_cast<uint8_t>(s[k]); };
  const uint8_t c = b(i);
  if (c < 0x80) return 1;
  size_t n;
  uint32_t cp;
  if ((c & 0xE0) == 0xC0) n = 2, cp = c & 0x1F;
  else if ((c & 0xF0) == 0xE0) n = 3, cp = c & 0x0F;
  else if ((c & 0xF8) == 0xF0) n = 4, cp = c & 0x07;
  else return 0;
  if (i + n > s.size()) return 0;
  for (size_t k = 1; k < n; ++k) {
    if ((b(i + k) & 0xC0) != 0x80) return 0;
    cp = (cp << 6) | (b(i + k) & 0x3F);
  }
  if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000)) return 0;
  if (cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return 0;
  return n;
}

// The character of `n` bytes (Utf8Len) at s[i].
uint32_t CharAt(const std::string& s, size_t i, size_t n) {
  uint32_t cp = static_cast<uint8_t>(s[i]);
  if (n > 1) cp &= 0x7Fu >> n;
  for (size_t k = 1; k < n; ++k) cp = (cp << 6) | (static_cast<uint8_t>(s[i + k]) & 0x3Fu);
  return cp;
}

// Belongs to the character before it: joiners, accents of their own, an emoji's skin.
bool Extends(uint32_t cp) {
  return mesh::Joins(cp) || (cp >= 0x300 && cp <= 0x36F) || cp == 0x3099 || cp == 0x309A || (cp >= 0x1F3FB && cp <= 0x1F3FF);
}

// The longest start of `text` of at most `units` that ends between two characters as they are seen, without spaces at its end.
std::string CutUnits(const std::string& text, size_t units) {
  size_t end = 0, used = 0;
  bool joined = false;  // (the character before was a joiner: the next one belongs to it)
  for (size_t i = 0; i < text.size();) {
    const size_t n = Utf8Len(text, i), bytes = n ? n : 1;
    const uint32_t cp = n ? CharAt(text, i, n) : '?';
    if (!joined && !Extends(cp)) end = i;
    used += cp >= 0x10000 ? 2 : 1;
    if (used > units) break;
    joined = cp == 0x200D;
    i += bytes;
    if (i >= text.size()) end = i;
  }
  while (end > 0 && text[end - 1] == ' ') --end;
  return text.substr(0, end);
}

struct NameLine {
  std::string text;
  size_t whole = 0;  // how many names stand in it in full
};

// `intro`, then names[from..] as far as they fit in `units`, and how many more there are. A first name that is too long for
// the line is cut.
NameLine LineOf(const std::string& intro, const std::vector<std::string>& names, size_t from, size_t units) {
  const size_t count = names.size() - from;
  const auto more = [](size_t n) { return n ? " and " + std::to_string(n) + " more" : std::string(); };
  NameLine best;
  std::string line = intro;
  for (size_t k = 1; k <= count; ++k) {
    line += (k > 1 ? ", " : "") + names[from + k - 1];
    if (Utf16Units(line) > units) break;
    // (a line with a name more can be shorter in its end: "and 10 more", "and 9 more", nothing)
    const std::string whole = line + more(count - k);
    if (Utf16Units(whole) <= units) best = {whole, k};
  }
  if (best.whole) return best;
  const std::string end = "\xE2\x80\xA6" + more(count - 1);  // "..." in one character
  const size_t fixed = Utf16Units(intro) + Utf16Units(end);
  return {intro + CutUnits(names[from], units > fixed ? units - fixed : 0) + end, 0};
}

void AppendUtf8(std::string* out, uint32_t cp) {
  if (cp < 0x80) {
    out->push_back(static_cast<char>(cp));
  } else if (cp < 0x800) {
    out->push_back(static_cast<char>(0xC0 | (cp >> 6)));
    out->push_back(static_cast<char>(0x80 | (cp & 0x3F)));
  } else if (cp < 0x10000) {
    out->push_back(static_cast<char>(0xE0 | (cp >> 12)));
    out->push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
    out->push_back(static_cast<char>(0x80 | (cp & 0x3F)));
  } else {
    out->push_back(static_cast<char>(0xF0 | (cp >> 18)));
    out->push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
    out->push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
    out->push_back(static_cast<char>(0x80 | (cp & 0x3F)));
  }
}

// A small JSON reader: just enough to walk Discord's replies and pick out a few string or number fields by path.
class Reader {
 public:
  explicit Reader(const std::string& s) : s_(s) {}

  // Reads one value at the top level; fields at depth 1 ("cmd") or 2 ("data.secret") are handed to `on`.
  bool Document(Incoming* out) {
    out_ = out;
    Ws();
    if (!Peek('{')) return false;
    if (!Value(0, "")) return false;
    Ws();
    return i_ == s_.size();
  }

 private:
  static constexpr int kMaxDepth = 32;

  bool Peek(char c) const { return i_ < s_.size() && s_[i_] == c; }
  void Ws() {
    while (i_ < s_.size() && (s_[i_] == ' ' || s_[i_] == '\t' || s_[i_] == '\n' || s_[i_] == '\r')) ++i_;
  }

  bool Hex4(uint32_t* v) {
    if (i_ + 4 > s_.size()) return false;
    *v = 0;
    for (int k = 0; k < 4; ++k) {
      const char c = s_[i_++];
      *v <<= 4;
      if (c >= '0' && c <= '9') *v |= c - '0';
      else if (c >= 'a' && c <= 'f') *v |= c - 'a' + 10;
      else if (c >= 'A' && c <= 'F') *v |= c - 'A' + 10;
      else return false;
    }
    return true;
  }

  bool String(std::string* out) {
    if (!Peek('"')) return false;
    ++i_;
    out->clear();
    while (i_ < s_.size()) {
      const char c = s_[i_++];
      if (c == '"') return true;
      if (static_cast<uint8_t>(c) < 0x20) return false;
      if (c != '\\') {
        out->push_back(c);
        continue;
      }
      if (i_ >= s_.size()) return false;
      const char e = s_[i_++];
      switch (e) {
        case '"': out->push_back('"'); break;
        case '\\': out->push_back('\\'); break;
        case '/': out->push_back('/'); break;
        case 'b': out->push_back('\b'); break;
        case 'f': out->push_back('\f'); break;
        case 'n': out->push_back('\n'); break;
        case 'r': out->push_back('\r'); break;
        case 't': out->push_back('\t'); break;
        case 'u': {
          uint32_t cp;
          if (!Hex4(&cp)) return false;
          if (cp >= 0xD800 && cp <= 0xDBFF) {
            uint32_t lo;
            if (i_ + 2 > s_.size() || s_[i_] != '\\' || s_[i_ + 1] != 'u') return false;
            i_ += 2;
            if (!Hex4(&lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
          } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
            return false;
          }
          AppendUtf8(out, cp);
          break;
        }
        default:
          return false;
      }
    }
    return false;
  }

  // A number; *as_int is set when it is a whole number that fits.
  bool Number(int64_t* as_int, bool* is_int) {
    const size_t start = i_;
    if (Peek('-')) ++i_;
    if (i_ >= s_.size() || s_[i_] < '0' || s_[i_] > '9') return false;
    while (i_ < s_.size() && s_[i_] >= '0' && s_[i_] <= '9') ++i_;
    bool frac = false;
    if (Peek('.')) {
      frac = true;
      ++i_;
      if (i_ >= s_.size() || s_[i_] < '0' || s_[i_] > '9') return false;
      while (i_ < s_.size() && s_[i_] >= '0' && s_[i_] <= '9') ++i_;
    }
    if (Peek('e') || Peek('E')) {
      frac = true;
      ++i_;
      if (Peek('+') || Peek('-')) ++i_;
      if (i_ >= s_.size() || s_[i_] < '0' || s_[i_] > '9') return false;
      while (i_ < s_.size() && s_[i_] >= '0' && s_[i_] <= '9') ++i_;
    }
    *is_int = false;
    if (!frac && i_ - start <= 18) {
      *as_int = std::stoll(s_.substr(start, i_ - start));
      *is_int = true;
    }
    return true;
  }

  bool Literal(const char* word) {
    for (size_t k = 0; word[k]; ++k, ++i_)
      if (i_ >= s_.size() || s_[i_] != word[k]) return false;
    return true;
  }

  // One value. `path` is the key path that leads here ("" for the document, "cmd", "data", "data.secret").
  bool Value(int depth, const std::string& path) {
    if (depth > kMaxDepth) return false;
    Ws();
    if (i_ >= s_.size()) return false;
    const char c = s_[i_];
    if (c == '{') {
      ++i_;
      Ws();
      if (Peek('}')) return ++i_, true;
      for (;;) {
        Ws();
        std::string key;
        if (!String(&key)) return false;
        Ws();
        if (!Peek(':')) return false;
        ++i_;
        const std::string sub = path.empty() ? key : path + "." + key;
        if (!Value(depth + 1, depth < 2 ? sub : std::string("-"))) return false;
        Ws();
        if (Peek(',')) {
          ++i_;
          continue;
        }
        if (Peek('}')) return ++i_, true;
        return false;
      }
    }
    if (c == '[') {
      ++i_;
      Ws();
      if (Peek(']')) return ++i_, true;
      for (;;) {
        if (!Value(depth + 1, "-")) return false;
        Ws();
        if (Peek(',')) {
          ++i_;
          continue;
        }
        if (Peek(']')) return ++i_, true;
        return false;
      }
    }
    if (c == '"') {
      std::string v;
      if (!String(&v)) return false;
      if (path == "cmd") out_->cmd = v;
      else if (path == "evt") out_->evt = v;
      else if (path == "data.secret") out_->secret = v;
      else if (path == "data.message") out_->message = v;
      else if (path == "message" && out_->message.empty()) out_->message = v;
      return true;
    }
    if (c == 't') return Literal("true");
    if (c == 'f') return Literal("false");
    if (c == 'n') return Literal("null");
    int64_t n = 0;
    bool is_int = false;
    if (!Number(&n, &is_int)) return false;
    if (is_int && (path == "data.code" || (path == "code" && out_->code == 0))) out_->code = n;
    return true;
  }

  const std::string& s_;
  size_t i_ = 0;
  Incoming* out_ = nullptr;
};

bool IsSettingArg(const std::wstring& a, bool* takes_next) {
  *takes_next = false;
  for (const wchar_t* prefix : {L"--hod.", L"--play."}) {
    const std::wstring p(prefix);
    if (a.size() > p.size() && a.compare(0, p.size(), p) == 0) {
      *takes_next = a.find(L'=') == std::wstring::npos;
      return true;
    }
  }
  return false;
}

}  // namespace

std::string EncodeFrame(uint32_t op, const std::string& json) {
  std::string out;
  out.reserve(kHeaderBytes + json.size());
  PutU32(&out, op);
  PutU32(&out, static_cast<uint32_t>(json.size()));
  out += json;
  return out;
}

bool DecodeHeader(const uint8_t* bytes, size_t n, uint32_t* op, uint32_t* length) {
  if (n < kHeaderBytes) return false;
  *op = GetU32(bytes);
  *length = GetU32(bytes + 4);
  return *length <= kMaxFrameBytes;
}

std::string JsonQuote(const std::string& text) {
  std::string out = "\"";
  for (size_t i = 0; i < text.size();) {
    const uint8_t c = static_cast<uint8_t>(text[i]);
    if (c < 0x80) {
      if (c == '"') out += "\\\"";
      else if (c == '\\') out += "\\\\";
      else if (c >= 0x20 && c != 0x7F) out.push_back(static_cast<char>(c));
      ++i;
      continue;
    }
    const size_t n = Utf8Len(text, i);
    if (n == 0) {
      out.push_back('?');
      ++i;
    } else {
      out.append(text, i, n);
      i += n;
    }
  }
  out.push_back('"');
  return out;
}

std::string CutUtf8(const std::string& text, size_t max_bytes) {
  if (text.size() <= max_bytes) return text;
  size_t end = max_bytes;
  while (end > 0 && (static_cast<uint8_t>(text[end]) & 0xC0) == 0x80) --end;
  return text.substr(0, end);
}

size_t Utf16Units(const std::string& text) {
  size_t units = 0;
  for (size_t i = 0; i < text.size();) {
    const size_t n = Utf8Len(text, i);
    units += n == 4 ? 2 : 1;
    i += n ? n : 1;
  }
  return units;
}

std::string PlainTitle(const std::string& title) {
  const std::string text = mesh::CleanText(title, title.size());
  // From s[i] on: a letter, of any alphabet; how many bytes it has.
  const auto letter = [&text](size_t i) -> size_t {
    if (i >= text.size()) return 0;
    const auto c = static_cast<uint8_t>(text[i]);
    if (c >= 0x80) return Utf8Len(text, i);
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ? 1 : 0;
  };
  std::string out;
  for (size_t i = 0; i < text.size(); ++i) {
    if (text[i] == '@') {
      out += "\xEF\xBC\xA0";  // the wide one: no mention, and it still reads as what it is
      continue;
    }
    out.push_back(text[i]);
    // "discord.gg/x", "https://x": a space takes the link out. "Dr.Jekyll" gets one too; "v1.2" and "S.T.A.R.S." don't.
    if (text[i] == '.') {
      const size_t a = letter(i + 1);
      if (a && letter(i + 1 + a)) out.push_back(' ');
    } else if (text[i] == ':' && i + 1 < text.size() && text[i + 1] == '/') {
      out.push_back(' ');
    }
  }
  return out;
}

NeedTexts NeededMods(const std::vector<std::string>& titles, size_t details_units, size_t hover_units) {
  std::vector<std::string> names;
  for (const std::string& t : titles)
    if (std::string name = PlainTitle(t); !name.empty()) names.push_back(std::move(name));
  NeedTexts out;
  if (names.empty()) return out;
  const NameLine first = LineOf("Needs mods: ", names, 0, details_units);
  out.details = first.text;
  if (first.whole < names.size())
    out.hover = LineOf(first.whole ? "Also needed: " : "Needs mods: ", names, first.whole, hover_units).text;
  return out;
}

bool ValidAppId(const std::string& id) {
  if (id.size() < 17 || id.size() > 20) return false;
  for (char c : id)
    if (c < '0' || c > '9') return false;
  return id[0] != '0';
}

std::string JoinSecret(uint64_t lobby) { return "hodsteam:" + std::to_string(lobby); }

bool ParseJoinSecret(const std::string& s, uint64_t* lobby) {
  static const std::string kPrefix = "hodsteam:";
  if (s.size() <= kPrefix.size() || s.compare(0, kPrefix.size(), kPrefix) != 0) return false;
  const std::string digits = s.substr(kPrefix.size());
  if (digits.size() > 20) return false;
  uint64_t v = 0;
  for (char c : digits) {
    if (c < '0' || c > '9') return false;
    const uint64_t d = static_cast<uint64_t>(c - '0');
    if (v > (UINT64_MAX - d) / 10) return false;
    v = v * 10 + d;
  }
  if (v == 0) return false;
  *lobby = v;
  return true;
}

std::string CodeSecret(const std::string& code) { return "hodcode:" + code; }

bool ParseCodeSecret(const std::string& s, std::string* code) {
  static const std::string kPrefix = "hodcode:";
  std::string plain;
  if (s.compare(0, kPrefix.size(), kPrefix) != 0 || !room::ReadCode(s.substr(kPrefix.size()), &plain) || s != kPrefix + plain)
    return false;
  *code = plain;
  return true;
}

std::string PartyId(uint64_t party) {
  char buf[32];
  std::snprintf(buf, sizeof(buf), "hodparty:%016llX", static_cast<unsigned long long>(party));
  return buf;
}

std::string HandshakeJson(const std::string& app_id) {
  return "{\"v\":1,\"client_id\":" + JsonQuote(app_id) + "}";
}

std::string SubscribeJson(const std::string& evt, const std::string& nonce) {
  return "{\"cmd\":\"SUBSCRIBE\",\"evt\":" + JsonQuote(evt) + ",\"args\":{},\"nonce\":" + JsonQuote(nonce) + "}";
}

std::string SetActivityJson(const Presence& p, uint32_t pid, const std::string& nonce) {
  const bool by_code = p.lobby == 0 && !p.code.empty();
  const bool open = p.online && p.joinable && (p.lobby != 0 || by_code);
  const std::string place = p.in_stage ? "In a stage" : "In the menus";
  std::string details = place, picture = "OpenHoD";
  if (open) {
    const std::string before = place + ". ";
    const NeedTexts needs = NeededMods(p.needs, kDetailsUnits, kTextUnits - Utf16Units(before));
    if (!needs.details.empty()) {
      details = needs.details;
      picture = needs.hover.empty() ? place : before + needs.hover;
    }
  }
  std::string state;
  if (!p.online) state = "Playing solo";
  else if (p.host) state = "Hosting online co-op";
  else state = "Online co-op";
  std::string a = "{\"details\":" + JsonQuote(details) + ",\"state\":" + JsonQuote(state);
  if (p.start_unix > 0) a += ",\"timestamps\":{\"start\":" + std::to_string(p.start_unix) + "}";
  a += ",\"assets\":{\"large_image\":\"openhod\",\"large_text\":" + JsonQuote(picture) + "}";
  if (p.online && p.members > 0) {
    const int size = p.members > kMaxMembers ? kMaxMembers : p.members;
    a += ",\"party\":{";
    if (open) a += "\"id\":" + JsonQuote(PartyId(p.party)) + ",";
    a += "\"size\":[" + std::to_string(size) + "," + std::to_string(kMaxMembers) + "]}";
  }
  if (open) a += ",\"secrets\":{\"join\":" + JsonQuote(by_code ? CodeSecret(p.code) : JoinSecret(p.lobby)) + "}";
  a += ",\"instance\":false}";
  return "{\"cmd\":\"SET_ACTIVITY\",\"args\":{\"pid\":" + std::to_string(pid) + ",\"activity\":" + a +
         "},\"nonce\":" + JsonQuote(nonce) + "}";
}

std::string ClearActivityJson(uint32_t pid, const std::string& nonce) {
  return "{\"cmd\":\"SET_ACTIVITY\",\"args\":{\"pid\":" + std::to_string(pid) + "},\"nonce\":" + JsonQuote(nonce) +
         "}";
}

bool ParseIncoming(const std::string& json, Incoming* out) {
  *out = Incoming();
  Reader r(json);
  if (!r.Document(out)) {
    *out = Incoming();
    return false;
  }
  return true;
}

std::wstring QuoteArg(const std::wstring& arg) {
  if (!arg.empty() && arg.find_first_of(L" \t\n\v\"") == std::wstring::npos) return arg;
  std::wstring out = L"\"";
  size_t slashes = 0;
  for (wchar_t c : arg) {
    if (c == L'\\') {
      ++slashes;
      continue;
    }
    if (c == L'"') {
      out.append(slashes * 2 + 1, L'\\');
      out.push_back(L'"');
    } else {
      out.append(slashes, L'\\');
      out.push_back(c);
    }
    slashes = 0;
  }
  out.append(slashes * 2, L'\\');
  out.push_back(L'"');
  return out;
}

std::wstring RelaunchCommandLine(const std::vector<std::wstring>& argv, uint64_t lobby, const std::string& code) {
  std::wstring out;
  for (size_t i = 0; i < argv.size(); ++i) {
    bool takes_next = false;
    if (i > 0 && IsSettingArg(argv[i], &takes_next)) {
      // "--hod.join 123": the value goes too (every hod.* / play.* setting is a string, so one always follows)
      if (takes_next && i + 1 < argv.size() && argv[i + 1].compare(0, 2, L"--") != 0) ++i;
      continue;
    }
    if (!out.empty()) out.push_back(L' ');
    out += QuoteArg(argv[i]);
  }
  if (lobby != 0) {
    out += L" --hod.online=steam-join --hod.join=" + std::to_wstring(lobby);
  } else if (!code.empty()) {
    out += L" --hod.online=code-join --hod.join=" + std::wstring(code.begin(), code.end());
  }
  return out;
}

std::vector<std::wstring> WithSettings(std::vector<std::wstring> argv, const std::vector<std::pair<std::wstring, std::wstring>>& settings) {
  for (const auto& [name, value] : settings) {
    if (value.empty()) continue;
    const std::wstring key = L"--" + name;
    for (size_t i = 1; i < argv.size();) {
      const bool alone = argv[i] == key;
      if (!alone && argv[i].compare(0, key.size() + 1, key + L"=") != 0) {
        ++i;
        continue;
      }
      const size_t n = alone && i + 1 < argv.size() && argv[i + 1].compare(0, 2, L"--") != 0 ? 2 : 1;
      argv.erase(argv.begin() + static_cast<ptrdiff_t>(i), argv.begin() + static_cast<ptrdiff_t>(i + n));
    }
    argv.push_back(key + L"=" + value);
  }
  return argv;
}

}  // namespace online::discord
