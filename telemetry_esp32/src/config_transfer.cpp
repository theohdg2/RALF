#include "config_transfer.h"

#ifndef RALF_USE_RELAY
bool ConfigTransfer::start(const String &requestId) {
  id = requestId;
  document = "";
  error = "";
  nextIndex = 0;
  startedAt = millis();
  if (!document.reserve(Capacity)) {
    fail("Mémoire insuffisante pour exporter la configuration.");
    return false;
  }
  state = State::Receiving;
  return true;
}

void ConfigTransfer::receive(const JsonDocument &frame) {
  if (!pending() || id != (frame["id"] | "")) return;
  if (frame["error"].is<const char *>()) {
    fail(frame["error"].as<const char *>());
    return;
  }
  if (!frame["index"].is<uint16_t>() || frame["index"].as<uint16_t>() != nextIndex) {
    fail("Trame de configuration manquante ou désordonnée.");
    return;
  }
  if (frame["done"] | false) {
    if (!document.length()) {
      fail("Le Pico a renvoyé un fichier vide.");
    } else {
      state = State::Ready;
    }
    return;
  }
  const char *part = frame["text"] | "";
  const size_t size = strlen(part);
  if (!size || document.length() + size > Capacity || !document.concat(part, size)) {
    fail("Fragment de configuration vide ou capacité d’export dépassée.");
    return;
  }
  ++nextIndex;
}

void ConfigTransfer::tick(bool picoAvailable) {
  if (!pending()) return;
  if (!picoAvailable) {
    fail("Export interrompu. Le Pico n’est plus disponible au repos.");
  } else if (millis() - startedAt >= 15000) {
    fail("Le Pico n’a pas envoyé la configuration complète à temps.");
  }
}

bool ConfigTransfer::pending() const { return state == State::Receiving; }

bool ConfigTransfer::ready(const String &requestId) const {
  return state == State::Ready && id == requestId;
}

void ConfigTransfer::status(JsonObject output) const {
  output["id"] = id;
  output["state"] = state == State::Receiving ? "receiving" :
                    state == State::Ready ? "ready" : state == State::Failed ? "error" : "idle";
  output["error"] = error;
}

void ConfigTransfer::fail(const char *message) {
  document = "";
  error = message;
  state = State::Failed;
}
#endif
