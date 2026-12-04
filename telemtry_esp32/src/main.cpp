#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ArduinoJson.h>
#include <esp_system.h>
#include "page.h"

HardwareSerial robotUART(1);
WebServer server(80);
constexpr int RX_PIN = 44, TX_PIN = 43;
constexpr size_t LIMIT = 200;
struct Entry { uint32_t id, ms; String json; };
Entry journal[LIMIT];
size_t head = 0, count = 0;
uint32_t sequence = 0, lastRobotMessageMs = 0, lastMeasurementMs = 0, commandNumber = 0;
String bootId, latest = "null", appliedMode = "inconnu";
String missionSettings = "null", commandSettings, lastTransition = "null";
bool hasRobotMessage = false, active = false, emergency = false;
char line[1536];
size_t used = 0;
bool overflow = false;
String commandId, commandAction, commandMode, commandStatus = "aucune", commandDetail;
uint32_t commandSent = 0, lastTry = 0;
int attempts = 0, commandAngle = 0, appliedAngle = -1;
bool waiting = false;

constexpr size_t MISSION_CAPACITY = 2048;
struct MissionRecord {
  uint32_t ms;
  float height, brightness, median, distanceThreshold, distanceDelta;
  float lightReference, lightThreshold, lightMargin, windowLow, windowHigh;
  uint16_t confirmations, required;
  uint8_t phase, kind;
};
MissionRecord missionRecords[MISSION_CAPACITY];
size_t missionCount = 0, missionDropped = 0;
uint32_t missionStart = 0, missionNumber = 0;
bool recording = false;
String recordedSettings, missionResult, missionMode;

uint8_t missionPhase(const char *phase) {
  if (!strcmp(phase, "arming")) return 0;
  if (!strcmp(phase, "before_release")) return 1;
  if (!strcmp(phase, "during_release")) return 2;
  if (!strcmp(phase, "after_release")) return 3;
  return 4;
}

void recordMission(JsonDocument &doc, const char *type) {
  if (!strcmp(type, "mission")) {
    const char *event = doc["event"] | "";
    if (!strcmp(event, "start")) {
      missionCount = missionDropped = 0;
      missionStart = millis();
      missionNumber++;
      recordedSettings = "";
      serializeJson(doc["settings"], recordedSettings);
      missionMode = doc["mode"] | "";
      missionResult = "en_cours";
      recording = true;
      active = true;
    } else if (recording && !strcmp(event, "end")) {
      missionResult = doc["result"] | "interrupted";
      recording = false;
      active = false;
    }
    return;
  }
  if (!recording) return;
  bool transition = !strcmp(type, "transition");
  if (!transition && strcmp(type, "telemetry") && strcmp(type, "mission_sample")) return;
  if (missionCount == MISSION_CAPACITY) {
    missionDropped++;
    return;
  }
  JsonObject d = doc["diagnostics"].as<JsonObject>();
  uint8_t kind = 0;
  if (transition) {
    const char *source = doc["source"] | "";
    kind = !strcmp(source, "ultrasons uniquement") ? 1 :
           !strcmp(source, "luminosite uniquement") ? 2 :
           !strcmp(source, "ultrasons et luminosite") ? 3 :
           !strcmp(source, "secours ultrasons : validation optique absente") ? 5 : 4;
  }
  missionRecords[missionCount++] = {
    millis() - missionStart,
    doc["distance_cm"] | NAN, doc["luminosite_pct"] | NAN,
    d["median_cm"] | NAN, d["distance_threshold_cm"] | NAN,
    transition ? (doc["distance_delta_cm"] | NAN) : (d["distance_delta_cm"] | NAN),
    d["brightness_reference_pct"] | NAN, d["optical_threshold_pct"] | NAN,
    transition ? (doc["optical_margin_pct"] | NAN) : (d["optical_margin_pct"] | NAN),
    d["window_low_cm"] | NAN, d["window_high_cm"] | NAN,
    d["confirmations"] | uint16_t(0), d["required"] | uint16_t(0),
    transition ? (doc["marker"] | uint8_t(4)) : missionPhase(doc["phase"] | ""),
    kind
  };
}

void addEntry(const String &raw) {
  journal[head] = {++sequence, millis(), raw};
  head = (head + 1) % LIMIT;
  if (count < LIMIT) count++;
}
void transmitCommand() {
  JsonDocument doc;
  doc["type"] = "command";
  doc["id"] = commandId;
  doc["action"] = commandAction;
  if (commandAction == "mode") doc["mode"] = commandMode;
  if (commandAction == "trapdoor" && commandAngle) doc["angle"] = commandAngle;
  if (commandAction == "mission_settings") doc["settings"] = serialized(commandSettings);
  String packet;
  serializeJson(doc, packet);
  robotUART.print(packet);
  robotUART.print('\n');
  lastTry = millis();
  attempts++;
}
void receiveData() {
  int budget = 2048;
  while (robotUART.available() && budget-- > 0) {
    char c = (char)robotUART.read();
    if (c == '\n') {
      line[used] = 0;
      if (!overflow && used) {
        JsonDocument doc;
        if (!deserializeJson(doc, line) && doc.is<JsonObject>()) {
          const char *type = doc["type"] | "";
          const bool telemetry = !strcmp(type, "telemetry");
          const bool status = !strcmp(type, "status");
          const bool ack = !strcmp(type, "ack");
          const bool transition = !strcmp(type, "transition");
          recordMission(doc, type);
          if (telemetry || status || ack || transition || !strcmp(type, "mission_sample") || !strcmp(type, "mission")) {
            lastRobotMessageMs = millis();
            hasRobotMessage = true;
            if (doc["mode"].is<const char*>()) appliedMode = doc["mode"].as<String>();
            active = doc["mission_active"] | active;
            emergency = doc["emergency"] | emergency;
          }
          if (status && doc["mission_settings"].is<JsonObject>()) {
            missionSettings = "";
            serializeJson(doc["mission_settings"], missionSettings);
          }
          if (telemetry || ack || transition) {
            String clean;
            serializeJson(doc, clean);
            addEntry(clean);
            if (transition) lastTransition = clean;
            if (telemetry) {
              latest = clean;
              lastMeasurementMs = millis();
            }
          }
          if (ack && doc["id"].as<String>() == commandId) {
            waiting = false;
            commandStatus = (doc["ok"] | false) ? "confirmee" : "refusee";
            commandDetail = doc["detail"] | "";
            if (commandAction == "trapdoor") appliedAngle = doc["angle"] | -1;
          }
        }
      }
      used = 0; overflow = false;
    } else if (c != '\r' && !overflow) {
      if (used < sizeof(line) - 1) line[used++] = c;
      else overflow = true;
    }
  }
}
void sendError(int status, const char *detail) {
  JsonDocument doc;
  doc["error"] = detail;
  String body; serializeJson(doc, body);
  server.send(status, "application/json", body);
}
void downloadMission() {
  if (!missionNumber || active || recording) {
    sendError(409, "Aucune mission terminee disponible"); return;
  }
  server.sendHeader("Content-Disposition", "attachment; filename=RALF-" + bootId +
                    "-mission-" + String(missionNumber) + ".tsv");
  server.setContentLength(CONTENT_LENGTH_UNKNOWN);
  server.send(200, "text/tab-separated-values; charset=utf-8", "");
  server.sendContent("# resultat: " + missionResult + "\n# mode: " + missionMode +
                     "\n# lignes non conservees: " + String(missionDropped) +
                     "\n# parametres JSON: " + recordedSettings + "\n");
  server.sendContent("temps_ms\ttype\tphase\thauteur_cable_cm\tluminosite_pct\tmediane_cm\tseuil_cm\tdelta_cm\tref_pct\tseuil_optique\tmarge_optique\tfenetre_min_cm\tfenetre_max_cm\tconfirmations\trequises\n");
  const char *phases[] = {"arming", "before_release", "during_release", "after_release", "inconnue"};
  const char *kinds[] = {"mesure", "ultrasons", "luminosite", "deux capteurs", "fin armement", "secours ultrasons : validation optique absente"};
  String chunk;
  chunk.reserve(1600);
  for (size_t i = 0; i < missionCount; ++i) {
    const MissionRecord &r = missionRecords[i];
    char row[256];
    snprintf(row, sizeof(row), "%lu\t%s\t%s\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%u\t%u\n",
             static_cast<unsigned long>(r.ms), kinds[r.kind], phases[min(r.phase, uint8_t(4))],
             r.height, r.brightness, r.median, r.distanceThreshold, r.distanceDelta,
             r.lightReference, r.lightThreshold, r.lightMargin, r.windowLow, r.windowHigh,
             r.confirmations, r.required);
    chunk += row;
    if (chunk.length() >= 1200) {
      server.sendContent(chunk);
      chunk = "";
    }
  }
  if (chunk.length()) server.sendContent(chunk);
  server.sendContent("");
}

void actionRequest() {
  if (server.header("X-RALF-Token") != bootId) {
    sendError(403, "Session invalide, recharger la page"); return;
  }
  String action = server.arg("action");
  String mode = server.arg("mode");
  if (action != "start" && action != "stop" && action != "mode" && action != "trapdoor" && action != "mission_settings") {
    sendError(400, "Action inconnue"); return;
  }
  if (action == "mode" && mode != "prod" && mode != "dev") {
    sendError(400, "Mode invalide"); return;
  }
  String requestedSettings;
  if (action == "mission_settings") {
    const String raw = server.arg("settings");
    JsonDocument values;
    if (raw.length() > 900 || deserializeJson(values, raw) || !values.is<JsonObject>()) {
      sendError(400, "Reglages de mission invalides"); return;
    }
    serializeJson(values, requestedSettings);
    if (requestedSettings.length() > 900) {
      sendError(400, "Reglages de mission trop longs"); return;
    }
  }
  int angle = 0;
  if (action == "trapdoor" && server.hasArg("angle") && server.arg("angle").length()) {
    const String rawAngle = server.arg("angle");
    if (rawAngle.length() < 2 || rawAngle.length() > 3) {
      sendError(400, "Angle attendu entre 90 et 180 degres"); return;
    }
    for (size_t i = 0; i < rawAngle.length(); i++) {
      if (rawAngle[i] < '0' || rawAngle[i] > '9') {
        sendError(400, "Angle entier attendu"); return;
      }
    }
    angle = rawAngle.toInt();
    if (angle < 90 || angle > 180) {
      sendError(400, "Angle attendu entre 90 et 180 degres"); return;
    }
  }
  if (action != "stop") {
    if (!hasRobotMessage || millis() - lastRobotMessageMs > 2000) {
      sendError(409, "Aucun message recent du Pico"); return;
    }
    if (waiting || active || emergency) {
      sendError(409, "Action refusee dans l'etat actuel du robot"); return;
    }
    if (appliedMode != "dev" && appliedMode != "prod") {
      sendError(409, "Mettre a jour telemetry.py sur le Pico"); return;
    }
  }
  // Un stop remplace immediatement toute commande en attente.
  commandId = bootId + "-" + String(++commandNumber);
  commandAction = action; commandMode = mode; commandAngle = angle;
  commandSettings = requestedSettings;
  appliedAngle = -1;
  commandStatus = "envoyee";
  commandDetail = "En attente de confirmation du Pico";
  commandSent = millis(); attempts = 0; waiting = true;
  transmitCommand(); // Envoi UART dans la requete du bouton, sans attendre le polling web.
  JsonDocument doc;
  doc["id"] = commandId;
  doc["status"] = commandStatus;
  String body; serializeJson(doc, body);
  server.send(202, "application/json", body);
}
void retryCommand() {
  if (!waiting) return;
  if (millis() - commandSent >= 2500) {
    waiting = false; commandStatus = "non_confirmee";
    commandDetail = "Aucune confirmation du Pico, execution inconnue";
  } else if (millis() - lastTry >= 300 && attempts < 8) {
    transmitCommand(); // Meme identifiant : le Pico ne rejoue pas l'action.
  }
}
void dataRequest() {
  uint32_t after = strtoul(server.arg("after").c_str(), nullptr, 10);
  if (after > sequence) after = 0;
  JsonDocument doc;
  doc["boot"] = bootId;
  doc["uptime_ms"] = millis();
  doc["sequence"] = sequence;
  doc["oldest"] = count ? journal[(head + LIMIT - count) % LIMIT].id : sequence + 1;
  doc["age_ms"] = hasRobotMessage ? millis() - lastRobotMessageMs : 0;
  doc["connected"] = hasRobotMessage && millis() - lastRobotMessageMs <= 2000;
  doc["measures_live"] = appliedMode == "dev" && latest != "null" && millis() - lastMeasurementMs <= 2000;
  doc["mode"] = appliedMode;
  doc["active"] = active;
  doc["emergency"] = emergency;
  doc["data"] = serialized(latest);
  doc["mission_settings"] = serialized(missionSettings);
  doc["last_transition"] = serialized(lastTransition);
  doc["mission_recording"] = recording;
  doc["mission_download"] = missionNumber > 0 && !recording && !active;
  JsonObject cmd = doc["command"].to<JsonObject>();
  cmd["id"] = commandId; cmd["action"] = commandAction;
  cmd["status"] = commandStatus; cmd["detail"] = commandDetail;
  if (appliedAngle >= 90) cmd["angle"] = appliedAngle;
  JsonArray entries = doc["messages"].to<JsonArray>();
  size_t oldest = (head + LIMIT - count) % LIMIT;
  size_t sent = 0;
  for (size_t i = 0; i < count && sent < 30; i++) {
    Entry &e = journal[(oldest + i) % LIMIT];
    if (e.id <= after) continue;
    JsonObject item = entries.add<JsonObject>();
    item["id"] = e.id; item["ms"] = e.ms;
    item["data"] = serialized(e.json);
    sent++;
  }
  String body; serializeJson(doc, body);
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json", body);
}
void clearRequest() {
  if (server.header("X-RALF-Token") != bootId) {
    sendError(403, "Session invalide"); return;
  }
  for (size_t i = 0; i < LIMIT; i++) journal[i].json = "";
  count = head = 0;
  // L'effacement du journal ne modifie ni la mission ni la commande en cours.
  server.send(200, "application/json", "{\"sequence\":" + String(sequence) + "}");
}
void setup() {
  // GP43/GP44 sont reserves a robotUART. Ne pas initialiser Serial0.
  bootId = String(esp_random(), HEX) + String(esp_random(), HEX);
  robotUART.setRxBufferSize(4096);
  robotUART.begin(115200, SERIAL_8N1, RX_PIN, TX_PIN);
  WiFi.mode(WIFI_AP);
  WiFi.softAPConfig(IPAddress(192,168,4,1), IPAddress(192,168,4,1), IPAddress(255,255,255,0));
  WiFi.softAP("RALF", "ralf2026");
  const char *headers[] = {"X-RALF-Token"};
  server.collectHeaders(headers, 1);
  server.on("/", HTTP_GET, [] {
    String page = FPSTR(PAGE);
    page.replace("__TOKEN__", bootId);
    server.sendHeader("Cache-Control", "no-store");
    server.send(200, "text/html; charset=utf-8", page);
  });
  server.on("/data", HTTP_GET, dataRequest);
  server.on("/mission.tsv", HTTP_GET, downloadMission);
  server.on("/action", HTTP_POST, actionRequest);
  server.on("/clear", HTTP_POST, clearRequest);
  server.begin();
}
void loop() {
  receiveData();
  retryCommand();
  server.handleClient();
}
