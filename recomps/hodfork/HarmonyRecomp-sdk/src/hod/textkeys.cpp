// openhod: mod text by name, and a log of text ids with no string (textkeys.h). Game-free: the lookup's port is in
// textkeys_game.cpp; the offline test (tests/test_textkeys.cpp) builds this file alone.
#include "textkeys.h"

#include <cctype>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <unordered_map>

#include "platform/platform.h"
#include "ports/port_common.h"

namespace hod::textkeys {

namespace {

const char* const kLangNames[kLangs] = {"en", "ja", "de", "fr", "es", "it"};

std::mutex g_mu;
bool g_read = false;  // (the file was looked at this process)
Table g_table;
const Table* g_test = nullptr;

std::mutex g_miss_mu;
std::vector<Miss> g_miss;
std::unordered_map<uint32_t, size_t> g_miss_at;
size_t g_miss_logged = 0;
uint64_t g_miss_dropped = 0;

bool Fail(char* why, size_t n, const char* f, size_t line) {
  std::snprintf(why, n, f, line);
  return false;
}

bool HexRow(const std::string& s, uint32_t* n) {
  if (s.size() != 4) return false;
  uint32_t v = 0;
  for (char c : s) {
    int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
    if (d < 0) return false;
    v = v << 4 | uint32_t(d);
  }
  *n = v;
  return true;
}

bool UuidOk(const std::string& s) {
  if (s.size() != 36) return false;
  for (size_t i = 0; i < s.size(); i++) {
    const char c = s[i];
    if (i == 8 || i == 13 || i == 18 || i == 23) {
      if (c != '-') return false;
    } else if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) {
      return false;
    }
  }
  return true;
}

bool KeyOk(const std::string& s) {
  if (s.empty() || s.size() > kMaxKey) return false;
  for (char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' ||
          c == '.'))
      return false;
  return true;
}

// \n -> newline, \\ -> backslash; false on any other escape, a control byte or a result outside 1-kMaxText bytes
bool Unescape(const std::string& in, std::string* out) {
  out->clear();
  for (size_t i = 0; i < in.size(); i++) {
    const unsigned char c = static_cast<unsigned char>(in[i]);
    if (c < 0x20 || c == 0x7F) return false;
    if (c != '\\') {
      out->push_back(static_cast<char>(c));
      continue;
    }
    if (++i >= in.size()) return false;
    if (in[i] == 'n') out->push_back('\n');
    else if (in[i] == '\\') out->push_back('\\');
    else return false;
  }
  return !out->empty() && out->size() <= kMaxText;
}

// Whole UTF-8 characters only (no overlong or surrogate checks: the Mod Loader writes text Python encoded)
bool Utf8Ok(const std::string& s) {
  for (size_t i = 0; i < s.size();) {
    const unsigned char c = static_cast<unsigned char>(s[i]);
    const size_t len = c < 0x80 ? 1 : (c >> 5) == 6 ? 2 : (c >> 4) == 14 ? 3 : (c >> 3) == 30 ? 4 : 0;
    if (!len || i + len > s.size()) return false;
    for (size_t k = 1; k < len; k++)
      if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
    i += len;
  }
  return true;
}

std::string Lower(std::string s) {
  for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return s;
}

void ReadLocked() {
  g_read = true;
  g_table = Table{};
  std::string text;
  const platform::FileRead read = platform::ReadWholeFile(platform::KindFile("text_keys.txt"), kMaxFileBytes, &text);
  if (read == platform::FileRead::kMissing) {
    PORT_LOG("openhod: textkeys: no kinds\\text_keys.txt (no mod text by name)");
    return;
  }
  if (read == platform::FileRead::kUnreadable) {
    PORT_LOG("openhod: textkeys: off (text_keys.txt can't be read or is over 8 MB): no mod text by name");
    return;
  }
  if (read != platform::FileRead::kOk) {
    PORT_LOG("openhod: textkeys: off (text_keys.txt can't be read): no mod text by name");
    return;
  }
  char why[200];
  if (!Parse(text.data(), text.size(), g_table, why, sizeof why)) {
    PORT_LOG("openhod: textkeys: off (text_keys.txt %s): no mod text by name", why);
    return;
  }
  PORT_LOG("openhod: textkeys: on (%zu keys)", g_table.count);
}

}  // namespace

const char* LangName(int lang) { return lang >= 0 && lang < kLangs ? kLangNames[lang] : "?"; }

int LangOf(const std::string& name) {
  for (int i = 0; i < kLangs; i++)
    if (name == kLangNames[i]) return i;
  return -1;
}

int LangOfXLanguage(uint32_t x) {
  switch (x) {  // (XLanguage: 1 English, 2 Japanese, 3 German, 4 French, 5 Spanish, 6 Italian)
    case 2: return kJa;
    case 3: return kDe;
    case 4: return kFr;
    case 5: return kEs;
    case 6: return kIt;
    default: return kEn;
  }
}

int Table::find(const std::string& mod, const std::string& key) const {
  const std::string m = Lower(mod);
  for (size_t i = 0; i < rows.size(); i++)
    if (rows[i].used && rows[i].mod == m && rows[i].key == key) return static_cast<int>(i);
  return -1;
}

const std::string* Table::text(uint32_t n, int lang) const {
  const Row* r = at(n);
  if (!r) return nullptr;
  if (lang >= 0 && lang < kLangs && !r->text[lang].empty()) return &r->text[lang];
  if (!r->text[kEn].empty()) return &r->text[kEn];
  for (const auto& t : r->text)
    if (!t.empty()) return &t;
  return nullptr;
}

bool Parse(const char* text, size_t n, Table& out, char* why, size_t why_n) {
  out = Table{};
  size_t pos = 0, line = 0;
  bool head = false;
  Table t;
  while (pos < n) {
    size_t e = pos;
    while (e < n && text[e] != '\n') ++e;
    std::string ln(text + pos, e - pos);
    pos = e + 1;
    ++line;
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    if (ln.empty()) continue;
    if (!head) {
      if (ln != "textkeys 1") return Fail(why, why_n, "line %zu: the file does not start with \"textkeys 1\"", line);
      head = true;
      continue;
    }
    // "key <n> <uuid> <key>" or "text <n> <lang> <text>" (the text may hold spaces)
    const size_t s1 = ln.find(' '), s2 = s1 == std::string::npos ? s1 : ln.find(' ', s1 + 1),
                 s3 = s2 == std::string::npos ? s2 : ln.find(' ', s2 + 1);
    if (s3 == std::string::npos) return Fail(why, why_n, "line %zu: not \"key|text <n> ...\"", line);
    const std::string kind = ln.substr(0, s1), row = ln.substr(s1 + 1, s2 - s1 - 1),
                      third = ln.substr(s2 + 1, s3 - s2 - 1), rest = ln.substr(s3 + 1);
    uint32_t r = 0;
    if (!HexRow(row, &r)) return Fail(why, why_n, "line %zu: the row is not 4 lowercase hex digits", line);
    if (kind == "key") {
      if (!UuidOk(third)) return Fail(why, why_n, "line %zu: not a lowercase mod UUID", line);
      if (!KeyOk(rest)) return Fail(why, why_n, "line %zu: a key of letters, digits, _ - . (1-64)", line);
      if (t.at(r)) return Fail(why, why_n, "line %zu: a row given twice", line);
      if (t.find(third, rest) >= 0) return Fail(why, why_n, "line %zu: a mod's key given twice", line);
      if (t.rows.size() <= r) t.rows.resize(r + 1);
      t.rows[r].used = true;
      t.rows[r].mod = third;
      t.rows[r].key = rest;
      ++t.count;
    } else if (kind == "text") {
      const int lang = LangOf(third);
      if (lang < 0) return Fail(why, why_n, "line %zu: a language other than en ja de fr es it", line);
      if (!t.at(r)) return Fail(why, why_n, "line %zu: a text before its row's key line", line);
      std::string s;
      if (!Unescape(rest, &s) || !Utf8Ok(s))
        return Fail(why, why_n, "line %zu: a text of 1-1023 UTF-8 bytes, escapes \\n and \\\\ only", line);
      if (!t.rows[r].text[lang].empty()) return Fail(why, why_n, "line %zu: a row's language given twice", line);
      t.rows[r].text[lang] = std::move(s);
    } else {
      return Fail(why, why_n, "line %zu: not \"key|text <n> ...\"", line);
    }
  }
  if (!head) return Fail(why, why_n, "line %zu: the file does not start with \"textkeys 1\"", line ? line : 1);
  for (const auto& row : t.rows) {
    if (!row.used) continue;
    bool any = false;
    for (const auto& s : row.text) any = any || !s.empty();
    if (!any) return Fail(why, why_n, "line %zu: a key with no text", line);
  }
  out = std::move(t);
  return true;
}

const Table& Current() {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_test) return *g_test;
  if (!g_read) ReadLocked();
  return g_table;  // (immutable once read: readers keep the reference)
}

void SetTableForTest(const Table* t) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_test = t;
  if (!t) g_read = false;
}

uint32_t IdOf(const std::string& mod, const std::string& key) {
  const int r = Current().find(mod, key);
  return r < 0 ? 0 : kBase | static_cast<uint32_t>(r);
}

bool IsOf(const std::string& mod, uint32_t id) {
  const Table& t = Current();
  const uint32_t r = id & ~kBase;
  return (id & kBase) == kBase && r < t.rows.size() && t.rows[r].used && t.rows[r].mod == mod;
}

std::string TextOfKey(const std::string& key, int lang) {
  const Table& t = Current();
  for (size_t i = 0; i < t.rows.size(); i++)
    if (t.rows[i].used && t.rows[i].key == key) {
      const std::string* s = t.text(static_cast<uint32_t>(i), lang);
      return s ? *s : std::string();
    }
  return std::string();
}

namespace {
// (en ja de fr es it; the words the game's own texts use, every character in that language's text file)
const std::string kForkTexts[static_cast<size_t>(ForkText::kCount)][kLangs] = {
    {"Return to Titlescreen", "タイトル画面に戻る", "Zurück zum Titelbildschirm", "Retourner à l'écran titre",
     "Volver a la pantalla del título", "Torna al menu del titolo"},
    {"Quit Stage", "ステージをあきらめる", "Stage aufgeben", "Quitter le niveau", "Abandonar la fase",
     "Abbandona il livello"},
    // the custom palette page (letters the game's font lacks: the page draws the English one, palette_page_game.cpp)
    {"Custom palette", "カスタムパレット", "Eigene Palette", "Palette perso", "Paleta propia", "Tavolozza propria"},
    {"Custom", "カスタム", "Eigene", "Perso", "Propia", "Propria"},
    {"Colors", "カラー", "Farben", "Couleurs", "Colores", "Colori"},
    {"Hue", "色合い", "Farbton", "Teinte", "Tono", "Tonalità"},
    {"Saturation", "鮮やかさ", "Sättigung", "Saturation", "Saturación", "Saturazione"},
    {"Brightness", "明るさ", "Helligkeit", "Luminosité", "Brillo", "Luminosità"},
    {"Before / now", "前 / 今", "Vorher / jetzt", "Avant / après", "Antes / ahora", "Prima / ora"},
    {"Start from", "元の色", "Ausgangsfarbe", "Partir de", "Partir de", "Parti da"},
    {"Color", "カラー", "Farbe", "Couleur", "Color", "Colore"},
    {"Name", "名前", "Name", "Nom", "Nombre", "Nome"},
    {"Right stick: point at a color in the sprite", "右スティック：キャラクターの色を選ぶ", "Rechter Stick: Farbe am Charakter wählen",
     "Stick droit : choisir une couleur du personnage", "Stick derecho: elegir un color del personaje",
     "Stick destro: scegli un colore del personaggio"},
    {"Change", "変更", "Ändern", "Modifier", "Cambiar", "Modifica"},
    {"Back", "戻る", "Zurück", "Retour", "Atrás", "Indietro"},
    {"Undo", "元に戻す", "Rückgängig", "Annuler", "Deshacer", "Annulla"},
    {"Reset color", "色を戻す", "Zurücksetzen", "Réinitialiser", "Restablecer", "Ripristina"},
    {"Show color", "色を表示", "Farbe zeigen", "Voir couleur", "Ver color", "Mostra"},
    {"Save", "保存", "Speichern", "Sauvegarder", "Guardar", "Salva"},
    {"Delete this palette?", "このパレットを削除しますか？", "Diese Palette löschen?", "Supprimer cette palette ?",
     "¿Eliminar esta paleta?", "Cancellare questa tavolozza?"},
    {"Leave without saving?", "保存せずに戻りますか？", "Ohne Speichern verlassen?", "Quitter sans sauvegarder ?",
     "¿Salir sin guardar?", "Uscire senza salvare?"},
    // its letter grid
    {"Enter", "入力", "Eingeben", "Entrer", "Escribir", "Inserisci"},
    {"Delete", "削除", "Löschen", "Supprimer", "Eliminar", "Cancella"},
    {"Space", "スペース", "Leerzeichen", "Espace", "Espacio", "Spazio"},
    {"Other letters", "文字切替", "Buchstaben", "Lettres", "Otras letras", "Altre lettere"},
    {"Done", "決定", "Fertig", "Terminer", "Listo", "Fatto"},
    // the lobby's invite entries: at most four lines, as the game's own (test_texts.cpp)
    {"The room code is copied.\nPaste it in a message to your friend.",
     "ルームコードをコピーしました。\nフレンドへのメッセージに\n貼り付けてください。",
     "Der Raumcode ist kopiert.\nFüge ihn in eine Nachricht\nan deinen Freund ein.",
     "Le code du salon est copié.\nCollez-le dans un message\nà votre ami.",
     "El código de la sala está copiado.\nPégalo en un mensaje a tu amigo.",
     "Il codice della stanza è copiato.\nIncollalo in un messaggio\nal tuo amico."},
    {"The room number is copied.\nPaste it in a message to your friend.",
     "ルーム番号をコピーしました。\n友達へのメッセージに貼り付けてください",
     "Die Raumnummer ist kopiert.\nFüge sie in eine Nachricht\nan deinen Freund ein.",
     "Le numéro du salon est copié.\nCollez-le dans un message\nà votre ami.",
     "El número de la sala está copiado.\nPégalo en un mensaje\na tu amigo.",
     "Il numero della stanza è copiato.\nIncollalo in un messaggio\nal tuo amico."},
    {"The room number is copied.\nPaste it in a message to your friend.\nYour direct code is in the Settings,\nunder Online.",
     "ルーム番号をコピーしました。\n友達へのメッセージに貼り付けてください。\n直通コードは設定の「オンライン」にあります",
     "Die Raumnummer ist kopiert.\nSchick sie deinem Freund.\nDein direkter Code steht in den\nEinstellungen unter Online.",
     "Le numéro du salon est copié.\nEnvoyez-le à votre ami.\nVotre code direct est dans\nles paramètres, sous En ligne.",
     "El número de la sala está copiado.\nEnvíalo a tu amigo.\nTu código directo está en\nlos ajustes, en En línea.",
     "Il numero della stanza è copiato.\nInvialo al tuo amico.\nIl tuo codice diretto è nelle\nimpostazioni, sotto Online."},
    {"Your direct code is copied.\nIt holds your internet address:\nsend it only to friends.",
     "直通コードをコピーしました。\n住所(IP)を含むため友達だけに\n送ってください",
     "Dein direkter Code ist kopiert.\nEr enthält deine Internetadresse:\nSchick ihn nur Freunden.",
     "Votre code direct est copié.\nIl contient votre adresse Internet :\nenvoyez-le seulement à des amis.",
     "Tu código directo está copiado.\nContiene tu dirección de Internet:\nenvíalo solo a amigos.",
     "Il tuo codice diretto è copiato.\nContiene il tuo indirizzo Internet:\ninvialo solo ad amici."},
    {"Your direct code is copied.\nIt only works for players\nin your home network.",
     "直通コードをコピーしました。\n同じ家のネットワークの人だけが\n使えます",
     "Dein direkter Code ist kopiert.\nEr gilt nur für Spieler\nin deinem Heimnetz.",
     "Votre code direct est copié.\nIl marche seulement pour les joueurs\nde votre réseau à la maison.",
     "Tu código directo está copiado.\nSolo sirve a jugadores\nde la red de tu casa.",
     "Il tuo codice diretto è copiato.\nVale solo per i giocatori\nnella tua rete di casa."},
    {"Nothing is copied:\nthe room isn't open yet.\nTry again in a moment.",
     "コピーしていません。\nまだルームが開いていません。\n少し待ってもう一度選んでください",
     "Nichts kopiert:\nDer Raum ist noch nicht offen.\nVersuch es gleich noch einmal.",
     "Rien n'est copié :\nle salon n'est pas encore ouvert.\nRéessayez dans un moment.",
     "No se ha copiado nada:\nla sala aún no está abierta.\nPrueba otra vez en un momento.",
     "Non è stato copiato nulla:\nla stanza non è ancora aperta.\nRiprova tra un momento."},
    {"Nothing is copied:\nonly the player who opened\nthis room has its code.",
     "コピーするものがありません。\nコードはルームを開いた人だけが\n持っています",
     "Nichts kopiert:\nNur wer diesen Raum geöffnet hat,\nhat seinen Code.",
     "Rien n'est copié :\nseul le joueur qui a ouvert\nce salon a son code.",
     "No se ha copiado nada:\nsolo quien abrió esta sala\ntiene su código.",
     "Non è stato copiato nulla:\nsolo chi ha aperto questa stanza\nha il suo codice."},
    {"Nothing is copied:\nyou aren't playing online.",
     "オンラインではないため、\nコピーするものがありません",
     "Nichts kopiert:\nDu spielst nicht online.",
     "Rien n'est copié :\nvous ne jouez pas en ligne.",
     "No se ha copiado nada:\nno estás jugando en línea.",
     "Non è stato copiato nulla:\nnon stai giocando online."},
    {"Pick up", "持ち上げる", "Aufheben", "Ramasser", "Recoger", "Raccogli"},
    // Quick Match and Create a Team by their new names, and their help lines
    {"Join Lobby", "ロビーに参加", "Lobby beitreten", "Rejoindre un salon", "Unirse a una sala", "Entra in una lobby"},
    {"Host Lobby", "ロビーを作成", "Lobby erstellen", "Créer un salon", "Crear una sala", "Crea una lobby"},
    {"Join the lobby of the room you are in.", "参加中のルームのロビーに入ります", "Der Lobby deines Raums beitreten.", "Rejoindre le salon de votre groupe.",
     "Unirse a la sala de tu grupo.", "Entra nella lobby della tua stanza."},
    {"Make a lobby that others can join.", "他の人が参加できるロビーを作成します", "Eine Lobby erstellen, der andere beitreten können.",
     "Créer un salon que d'autres peuvent rejoindre.", "Crear una sala a la que otros pueden unirse.", "Crea una lobby in cui altri possono entrare."},
    // the button under Host Lobby's form, and its help line
    {"Open Lobby", "ロビーを開く", "Lobby öffnen", "Ouvrir le salon", "Abrir la sala", "Apri la lobby"},
    {"Open a lobby with these settings.", "この条件でロビーを開きます", "Eine Lobby mit diesen Einstellungen öffnen.", "Ouvrir un salon avec ces paramètres.",
     "Abrir una sala con estos ajustes.", "Apri una lobby con queste impostazioni."},
};

const std::string* ForkTextOf(uint32_t n, int lang) {
  if (n >= static_cast<uint32_t>(ForkText::kCount)) return nullptr;
  return &kForkTexts[n][lang >= 0 && lang < kLangs ? lang : kEn];
}
}  // namespace

const std::string& ForkString(ForkText t, int lang) {
  static const std::string kNone;
  const std::string* s = ForkTextOf(static_cast<uint32_t>(t), lang);
  return s ? *s : kNone;
}

int Answer(uint32_t id, int lang, char* out, size_t size) {
  if (!out || !size) return -1;
  const std::string* s = nullptr;
  if ((id & 0xFFFF0000u) == kBase) s = Current().text(id & 0xFFFFu, lang);
  else if ((id & 0xFFFF0000u) == kForkBase) s = ForkTextOf(id & 0xFFFFu, lang);
  if (!s) return -1;
  size_t n = s->size();
  int code = 0;
  if (n > size - 1) {  // cut at a whole character
    n = size - 1;
    while (n && (static_cast<unsigned char>((*s)[n]) & 0xC0) == 0x80) --n;
    code = 1;
  }
  std::memcpy(out, s->data(), n);
  out[n] = '\0';
  return code;
}

bool NoteMiss(uint32_t id, uint32_t code, uint32_t caller, uint32_t caller2, bool* log_it) {
  std::lock_guard<std::mutex> lock(g_miss_mu);
  *log_it = false;
  auto it = g_miss_at.find(id);
  if (it != g_miss_at.end()) {
    ++g_miss[it->second].count;
    return false;
  }
  if (g_miss.size() >= kMaxMissKept) {
    ++g_miss_dropped;
    return false;
  }
  g_miss_at.emplace(id, g_miss.size());
  g_miss.push_back(Miss{id, code, caller, caller2, 1});
  *log_it = g_miss_logged < kMaxMissLogged;
  if (*log_it) ++g_miss_logged;
  return true;
}

std::vector<Miss> Misses() {
  std::lock_guard<std::mutex> lock(g_miss_mu);
  return g_miss;
}

uint64_t MissesDropped() {
  std::lock_guard<std::mutex> lock(g_miss_mu);
  return g_miss_dropped;
}

void ResetMissesForTest() {
  std::lock_guard<std::mutex> lock(g_miss_mu);
  g_miss.clear();
  g_miss_at.clear();
  g_miss_logged = 0;
  g_miss_dropped = 0;
}

}  // namespace hod::textkeys
