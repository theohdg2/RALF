#pragma once
#include <Arduino.h>
#include <ArduinoJson.h>

class DashboardResponse {
public:
  void begin(const JsonDocument &input);
  void end();
  String arg(const char *name) const;
  bool hasArg(const char *name) const;
  String header(const char *name) const;
  void sendHeader(const char *name, const String &value);
  void send(int status, const char *type, const String &body);
  void sendContent(const String &body);

private:
  const JsonDocument *request = nullptr;
  String id, disposition;
  bool writable = false;
};

extern DashboardResponse server;
void setupRobot();
void serviceRobot();
void dashboardRequest(const JsonDocument &request);
uint32_t wifiReadyMs();
uint32_t relayReadyMs();
