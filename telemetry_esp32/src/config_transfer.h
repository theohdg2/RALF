#pragma once

#ifndef RALF_USE_RELAY
#include <Arduino.h>
#include <ArduinoJson.h>

class ConfigTransfer {
public:
  bool start(const String &requestId);
  void receive(const JsonDocument &frame);
  void tick(bool picoAvailable);
  bool pending() const;
  bool ready(const String &requestId) const;
  const String &content() const { return document; }
  void status(JsonObject output) const;

private:
  static constexpr size_t Capacity = 8192;
  enum class State { Idle, Receiving, Ready, Failed };
  State state = State::Idle;
  String id, document, error;
  uint16_t nextIndex = 0;
  uint32_t startedAt = 0;

  void fail(const char *message);
};
#endif
