#pragma once

#ifndef RALF_USE_RELAY
#include <ArduinoJson.h>
#include <LittleFS.h>

class MissionArchive {
public:
  void begin();
  bool start(uint64_t startedEpochMs);
  bool write(const String &content);
  void finish();
  bool saving() const { return bool(pending); }
  bool available() const { return mounted; }
  void status(JsonObject output) const;
  File openDownload(const String &name) const;

private:
  static constexpr size_t Retained = 5;
  struct Entry {
    uint32_t sequence = 0;
    String name;
  };
  Entry newest[Retained];
  size_t count = 0;
  bool mounted = false;
  File pending;
  String destination, error;
  size_t bytesWritten = 0;
  size_t usedBytes = 0, totalBytes = 0;

  void refresh();
  void fail(const char *message);
};
#endif
