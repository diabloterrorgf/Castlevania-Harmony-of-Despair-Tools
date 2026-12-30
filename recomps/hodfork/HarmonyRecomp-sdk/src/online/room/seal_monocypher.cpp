// OpenHoD online: seal.h over Monocypher 4.0.2 (monocypher/, one C file, public domain or BSD-2; OPENHOD_ROOM_CODE_INTERFACE.md §5 in the HoD Tools
// repo). Nothing else in the game uses that library.
#include "seal.h"

#include "monocypher/monocypher.h"

namespace online::room::seal {

Key Hash(const Bytes& text) {
  Key out;
  crypto_blake2b(out.data(), out.size(), text.data(), text.size());
  return out;
}

Key KeyedHash(const Key& key, const Bytes& text) {
  Key out;
  crypto_blake2b_keyed(out.data(), out.size(), key.data(), key.size(), text.data(), text.size());
  return out;
}

Key PointOf(const Key& hash) {
  Key out;
  crypto_elligator_map(out.data(), hash.data());
  return out;
}

bool Exchange(const Key& scalar, const Key& point, Key* out) {
  crypto_x25519(out->data(), scalar.data(), point.data());
  static constexpr Key kZero{};
  return !Same(out->data(), kZero.data(), kZero.size());
}

Bytes Seal(const Key& key, const Bytes& beside, const Bytes& plain) {
  Bytes out(24 + plain.size() + 16);
  Random(out.data(), 24);
  crypto_aead_lock(out.data() + 24, out.data() + 24 + plain.size(), key.data(), out.data(), beside.data(), beside.size(), plain.data(), plain.size());
  return out;
}

bool Unseal(const Key& key, const Bytes& beside, const uint8_t* sealed, size_t size, Bytes* plain) {
  if (size < kSealExtra) return false;
  plain->assign(size - kSealExtra, 0);
  return crypto_aead_unlock(plain->data(), sealed + size - 16, key.data(), sealed, beside.data(), beside.size(), sealed + 24, plain->size()) == 0;
}

}  // namespace online::room::seal
