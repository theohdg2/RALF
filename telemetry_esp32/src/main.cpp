#include <Arduino.h>
#include "robot_dashboard.h"
#include <ArduinoJson.h>
#include <esp_system.h>
#include "page.h"
#include <WiFi.h>
#include <esp_wpa2.h>
#include <esp_websocket_client.h>
#include <time.h>
#include <atomic>
#include <stdarg.h>

#if __has_include("relay_config.h")
#include "relay_config.h"
#else
#include "relay_config.example.h"
#endif

#if __has_include("eduroam_config.h")
#include "eduroam_config.h"
#else
#include "eduroam_config.example.h"
#endif

namespace {
HardwareSerial robotUART(1);
constexpr int RX_PIN = 44, TX_PIN = 43;
std::atomic<int> wifiDisconnectReason{0};

// The USB-UART bridge also listens on GPIO43. Write each line in one call
// so diagnostics and Pico commands cannot interleave.
void connectionLog(const char *format, ...) {
  char line[192];
  va_list args;
  va_start(args, format);
  vsnprintf(line, sizeof(line) - 2, format, args);
  va_end(args);
  const size_t length = strlen(line);
  line[length] = '\r';
  line[length + 1] = '\n';
  robotUART.write(reinterpret_cast<const uint8_t *>(line), length + 2);
  Serial.write(reinterpret_cast<const uint8_t *>(line), length + 2);
}

bool wifiConfigured = false;
bool networkReady = false;
bool wifiWaitReported = false;
bool relayClockWaitReported = false;
bool relayStartupFailed = false;
uint32_t wifiStarted = 0, firstWifiReady = 0;
uint32_t clockSyncStarted = 0;
std::atomic<uint32_t> firstRelayReady{0};
esp_websocket_client_handle_t relayClient = nullptr;
String relayHeaders;
QueueHandle_t requests = nullptr;
constexpr size_t MaxRequest = 4096;
constexpr uint32_t ConnectionWarningMs = 30000;
constexpr uint32_t PicoPresenceTimeoutMs = 5000;
constexpr uint32_t LiveMeasurementTimeoutMs = 2000;

bool sendFrame(const String &id, char kind, const String &body = "") {
  String frame;
  if (!frame.reserve(id.length() + 1 + body.length())) return false;
  frame += id;
  frame += kind;
  frame += body;
  return esp_websocket_client_send_text(relayClient, frame.c_str(), frame.length(),
                                         pdMS_TO_TICKS(700)) == static_cast<int>(frame.length());
}

void onRelayEvent(void *, esp_event_base_t, int32_t eventId, void *eventData) {
  static char incoming[MaxRequest + 1];
  static size_t received = 0;
  static size_t expected = 0;
  static bool wasConnected = false;
  static bool failureReported = false;
  if (eventId == WEBSOCKET_EVENT_CONNECTED) {
    received = expected = 0;
    wasConnected = true;
    failureReported = false;
    const uint32_t now = millis();
    uint32_t zero = 0;
    firstRelayReady.compare_exchange_strong(zero, now);
    connectionLog("[WSS] Connecte au Worker a %lu ms depuis le demarrage.",
                  static_cast<unsigned long>(now));
  } else if (eventId == WEBSOCKET_EVENT_DISCONNECTED || eventId == WEBSOCKET_EVENT_CLOSED) {
    if (wasConnected) {
      connectionLog("[WSS] Deconnecte. Reconnexion automatique.");
    } else if (!failureReported) {
      connectionLog("[WSS] Echec de connexion au Worker. Reconnexion automatique.");
    }
    wasConnected = false;
    failureReported = true;
  } else if (eventId == WEBSOCKET_EVENT_ERROR && !failureReported) {
    connectionLog("[WSS] Echec de communication avec le Worker.");
    failureReported = true;
  } else if (eventId == WEBSOCKET_EVENT_DATA) {
    const auto *event = static_cast<const esp_websocket_event_data_t *>(eventData);
    if (event->op_code != 1 || event->data_len <= 0) return;
    if (event->payload_offset == 0) {
      received = 0;
      expected = event->payload_len > 0 && event->payload_len <= MaxRequest
                     ? event->payload_len : 0;
    }
    if (event->payload_offset != received || received + event->data_len > expected) {
      received = expected = 0;
      return;
    }
    memcpy(incoming + received, event->data_ptr, event->data_len);
    received += event->data_len;
    if (received != expected) return;
    incoming[received] = '\0';
    char *message = strdup(incoming);
    received = expected = 0;
    if (message && xQueueSend(requests, &message, 0) != pdTRUE) free(message);
  }
}

void startRelay() {
  if (relayClient || relayStartupFailed) return;
  if (!relay::url[0] || !relay::token[0] || !relay::caPem[0] ||
      strncmp(relay::url, "wss://", 6) != 0) {
    connectionLog("[WSS] Echec : configuration du relais absente ou URL WSS invalide.");
    relayStartupFailed = true;
    return;
  }
  if (time(nullptr) < 1704067200) {
    if (!relayClockWaitReported && millis() - clockSyncStarted >= ConnectionWarningMs) {
      connectionLog("[WSS] Echec apres 30 s : horloge non synchronisee. Attente NTP maintenue.");
      relayClockWaitReported = true;
    }
    return;
  }

  connectionLog("[WSS] Tentative de connexion au Worker Cloudflare.");
  relayHeaders = String("Authorization: Bearer ") + relay::token + "\r\n";
  esp_websocket_client_config_t config = {};
  config.uri = relay::url;
  config.cert_pem = relay::caPem;
  config.headers = relayHeaders.c_str();
  config.buffer_size = MaxRequest;
  config.task_stack = 16 * 1024;
  config.ping_interval_sec = 10;
  config.pingpong_timeout_sec = 15;
  relayClient = esp_websocket_client_init(&config);
  if (!relayClient) {
    connectionLog("[WSS] Echec d'initialisation du client.");
    relayStartupFailed = true;
    return;
  }
  esp_err_t result = esp_websocket_register_events(
      relayClient, WEBSOCKET_EVENT_ANY, onRelayEvent, nullptr);
  if (result == ESP_OK) result = esp_websocket_client_start(relayClient);
  if (result != ESP_OK) {
    connectionLog("[WSS] Echec de demarrage du client : %s.", esp_err_to_name(result));
    esp_websocket_client_destroy(relayClient);
    relayClient = nullptr;
    relayStartupFailed = true;
  }
}

bool checkEsp(esp_err_t result, const char *operation) {
  if (result == ESP_OK) {
    return true;
  }
  connectionLog("%s : %s", operation, esp_err_to_name(result));
  return false;
}

bool configureWifi() {
  if (!eduroam::username[0] || !eduroam::password[0] || !eduroam::caPem[0]) {
    connectionLog("Renseignez include/eduroam_config.h avant de vous connecter.");
    return false;
  }

  WiFi.persistent(false);
  if (!WiFi.mode(WIFI_STA)) {
    connectionLog("Impossible d'activer le mode station Wi-Fi.");
    return false;
  }
  connectionLog("MAC Wi-Fi : %s", WiFi.macAddress().c_str());

  if (eduroam::useStaticIp &&
      (!eduroam::localIp || !eduroam::gateway || !eduroam::subnet ||
       !WiFi.config(eduroam::localIp, eduroam::gateway, eduroam::subnet))) {
    connectionLog("Configuration IPv4 statique invalide.");
    return false;
  }

  return checkEsp(esp_wifi_sta_wpa2_ent_set_identity(
                      reinterpret_cast<const uint8_t *>(eduroam::identity),
                      strlen(eduroam::identity)), "Identite externe EAP") &&
         checkEsp(esp_wifi_sta_wpa2_ent_set_username(
                      reinterpret_cast<const uint8_t *>(eduroam::username),
                      strlen(eduroam::username)), "Identifiant EAP") &&
         checkEsp(esp_wifi_sta_wpa2_ent_set_password(
                      reinterpret_cast<const uint8_t *>(eduroam::password),
                      strlen(eduroam::password)), "Mot de passe EAP") &&
         checkEsp(esp_wifi_sta_wpa2_ent_set_ca_cert(
                      reinterpret_cast<const uint8_t *>(eduroam::caPem),
                      sizeof(eduroam::caPem)), "Certificat CA") &&
         checkEsp(esp_wifi_sta_wpa2_ent_enable(), "WPA2-Enterprise");
}
}

DashboardResponse server;

uint32_t wifiReadyMs() { return firstWifiReady; }
uint32_t relayReadyMs() { return firstRelayReady.load(); }

void DashboardResponse::begin(const JsonDocument &input) {
  request = &input;
  id = input["id"] | "";
  disposition = "";
  writable = true;
}

void DashboardResponse::end() {
  if (writable) sendFrame(id, 'E');
  request = nullptr;
}

String DashboardResponse::arg(const char *name) const {
  return (*request)["args"][name] | "";
}

bool DashboardResponse::hasArg(const char *name) const {
  return !(*request)["args"][name].isNull();
}

String DashboardResponse::header(const char *name) const {
  return strcmp(name, "X-RALF-Token") == 0 ? String((*request)["token"] | "") : String();
}

void DashboardResponse::sendHeader(const char *name, const String &value) {
  if (strcmp(name, "Content-Disposition") == 0) disposition = value;
}

void DashboardResponse::send(int status, const char *type, const String &body) {
  JsonDocument metadata;
  metadata["status"] = status;
  metadata["type"] = type;
  if (disposition.length()) metadata["disposition"] = disposition;
  String header;
  serializeJson(metadata, header);
  writable = sendFrame(id, 'H', header);
  if (body.length()) sendContent(body);
}

void DashboardResponse::sendContent(const String &body) {
  for (size_t start = 0; writable && start < body.length();) {
    size_t end = min(start + 1024, static_cast<size_t>(body.length()));
    while (end < body.length() && (static_cast<uint8_t>(body[end]) & 0xC0) == 0x80) {
      ++end;
    }
    writable = sendFrame(id, 'D', body.substring(start, end));
    start = end;
  }
}

constexpr size_t LIMIT = 200;
struct Entry { uint32_t id, ms; String json; };
Entry journal[LIMIT];
size_t head = 0, count = 0;
uint32_t sequence = 0, lastRobotMessageMs = 0, lastMeasurementMs = 0, commandNumber = 0;
String bootId, latest = "null", appliedMode = "inconnu";
String missionSettings = "null", commandSettings, lastTransition = "null";
bool hasRobotMessage = false, active = false, emergency = false;
bool picoOnline = false;
uint32_t uartBytes = 0, uartFrames = 0, uartJsonErrors = 0, uartOverflows = 0;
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
String startRefusal = "null";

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
      startRefusal = "null";
      missionCount = missionDropped = 0;
      missionStart = millis();
      missionNumber++;
      recordedSettings = "";
      serializeJson(doc["settings"], recordedSettings);
      missionMode = doc["mode"] | "";
      missionResult = "en_cours";
      recording = true;
      active = true;
    } else if (!strcmp(event, "start_refused")) {
      startRefusal = "";
      serializeJson(doc, startRefusal);
      active = false;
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
  packet += "\r\n";
  robotUART.write(reinterpret_cast<const uint8_t *>(packet.c_str()), packet.length());
  lastTry = millis();
  attempts++;
}
void receiveData() {
  int budget = 2048;
  while (robotUART.available() && budget-- > 0) {
    char c = (char)robotUART.read();
    ++uartBytes;
    if (c == '\n') {
      line[used] = 0;
      if (overflow) ++uartOverflows;
      if (!overflow && used) {
        JsonDocument doc;
        if (deserializeJson(doc, line) || !doc.is<JsonObject>()) {
          ++uartJsonErrors;
        } else {
          const char *type = doc["type"] | "";
          const bool telemetry = !strcmp(type, "telemetry");
          const bool status = !strcmp(type, "status");
          const bool ack = !strcmp(type, "ack");
          const bool transition = !strcmp(type, "transition");
          recordMission(doc, type);
          if (telemetry || status || ack || transition || !strcmp(type, "mission_sample") || !strcmp(type, "mission")) {
            if (!hasRobotMessage) {
              connectionLog("[Pico] Premiere trame UART JSON recue : %s.", type);
            } else if (!picoOnline) {
              connectionLog("[Pico] Liaison UART retablie : %s.", type);
            }
            picoOnline = true;
            ++uartFrames;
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
    if (!picoOnline) {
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
  if (action == "start") startRefusal = "null";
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
  doc["wifi_ready_ms"] = wifiReadyMs();
  doc["wss_ready_ms"] = relayReadyMs();
  JsonObject uart = doc["uart"].to<JsonObject>();
  uart["bytes"] = uartBytes;
  uart["frames"] = uartFrames;
  uart["json_errors"] = uartJsonErrors;
  uart["overflows"] = uartOverflows;
  doc["sequence"] = sequence;
  doc["oldest"] = count ? journal[(head + LIMIT - count) % LIMIT].id : sequence + 1;
  doc["age_ms"] = hasRobotMessage ? millis() - lastRobotMessageMs : 0;
  doc["connected"] = picoOnline;
  doc["measures_live"] = picoOnline && appliedMode == "dev" && latest != "null" &&
                         millis() - lastMeasurementMs <= LiveMeasurementTimeoutMs;
  doc["mode"] = appliedMode;
  doc["active"] = active;
  doc["emergency"] = emergency;
  doc["data"] = serialized(latest);
  doc["mission_settings"] = serialized(missionSettings);
  doc["last_transition"] = serialized(lastTransition);
  doc["mission_recording"] = recording;
  doc["start_refusal"] = serialized(startRefusal);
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
void setupRobot() {
  bootId = String(esp_random(), HEX) + String(esp_random(), HEX);
  robotUART.setRxBufferSize(4096);
  robotUART.begin(115200, SERIAL_8N1, RX_PIN, TX_PIN);
}

void serviceRobot() {
  receiveData();
  retryCommand();
}

void dashboardRequest(const JsonDocument &request) {
  const char *path = request["path"] | "";
  // The Worker validates HTTP methods before relaying requests by path.
  if (!strcmp(path, "/data")) dataRequest();
  else if (!strcmp(path, "/mission.tsv")) downloadMission();
  else if (!strcmp(path, "/action")) actionRequest();
  else if (!strcmp(path, "/clear")) clearRequest();
  else sendError(404, "Route inconnue");
}

void setup() {
  Serial.begin(115200);
  setupRobot();
  WiFi.onEvent([](arduino_event_id_t, arduino_event_info_t info) {
    wifiDisconnectReason.store(info.wifi_sta_disconnected.reason);
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  requests = xQueueCreate(4, sizeof(char *));
  connectionLog("[Wi-Fi] Tentative de connexion a eduroam.");
  wifiConfigured = requests && configureWifi();
  if (wifiConfigured) {
    WiFi.setAutoReconnect(true);
    wifiStarted = millis();
    if (WiFi.begin("eduroam") == WL_CONNECT_FAILED) {
      connectionLog("[Wi-Fi] Impossible de lancer la connexion a eduroam.");
    }
  } else {
    connectionLog("[Wi-Fi] Echec de l'initialisation. WSS indisponible.");
  }
}

void loop() {
  if (picoOnline && millis() - lastRobotMessageMs > PicoPresenceTimeoutMs) {
    picoOnline = false;
    connectionLog("[Pico] Liaison UART perdue : aucune trame valide depuis 5 s.");
  }
  serviceRobot();
  static bool uartWarningReported = false;
  if (!hasRobotMessage && !uartWarningReported && millis() >= 5000) {
    uartWarningReported = true;
    connectionLog("[Pico] Aucune trame valide apres 5 s : %lu octets, %lu JSON invalides, %lu lignes trop longues.",
                  static_cast<unsigned long>(uartBytes), static_cast<unsigned long>(uartJsonErrors),
                  static_cast<unsigned long>(uartOverflows));
  }
  const bool connected = wifiConfigured && WiFi.status() == WL_CONNECTED && WiFi.localIP();
  if (connected && !networkReady) {
    if (!firstWifiReady) firstWifiReady = millis();
    connectionLog("[Wi-Fi] Connecte a eduroam a %lu ms depuis le demarrage (%lu ms d'attente).",
                  static_cast<unsigned long>(millis()),
                  static_cast<unsigned long>(millis() - wifiStarted));
    connectionLog("[WSS] Synchronisation NTP avant la connexion TLS.");
    clockSyncStarted = millis();
    relayClockWaitReported = false;
    configTime(0, 0, "time.cloudflare.com", "pool.ntp.org");
  } else if (!connected && networkReady) {
    connectionLog("[Wi-Fi] Deconnecte (motif ESP-IDF : %d). Reconnexion automatique.",
                  wifiDisconnectReason.load());
    wifiStarted = millis();
    wifiWaitReported = false;
  } else if (wifiConfigured && !connected && !wifiWaitReported &&
             millis() - wifiStarted >= ConnectionWarningMs) {
    connectionLog("[Wi-Fi] Echec apres 30 s sans adresse IP (dernier motif ESP-IDF : %d).",
                  wifiDisconnectReason.load());
    wifiWaitReported = true;
  }
  networkReady = connected;
  if (connected) startRelay();

  char *message = nullptr;
  if (requests && xQueueReceive(requests, &message, 0) == pdTRUE) {
    static bool firstRequestReported = false;
    JsonDocument request;
    const auto jsonError = deserializeJson(request, message);
    const bool validId = strlen(request["id"] | "") == 36;
    const bool fresh = time(nullptr) < (request["expires"] | 0LL);
    if (!firstRequestReported) {
      firstRequestReported = true;
      connectionLog("[WSS] Premiere requete du Worker : JSON %s, identifiant %s, expiration %s.",
                    jsonError ? "invalide" : "valide", validId ? "valide" : "invalide",
                    fresh ? "valide" : "depassee ou absente");
    }
    if (connected && relayClient && esp_websocket_client_is_connected(relayClient) &&
        !jsonError && validId && fresh) {
      server.begin(request);
      dashboardRequest(request);
      server.end();
    }
    free(message);
  }
  delay(2);
}
