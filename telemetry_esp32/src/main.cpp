#include <Arduino.h>
#include "robot_dashboard.h"
#include <ArduinoJson.h>
#include <esp_system.h>
#include "page.h"
#include <WiFi.h>
#include <stdarg.h>

#ifdef RALF_USE_RELAY
#include <esp_wpa2.h>
#include <esp_websocket_client.h>
#include <time.h>
#include <atomic>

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
#else
#include "config_transfer.h"
#include "mission_archive.h"
#include <Preferences.h>
#include <WebServer.h>
#include <esp_timer.h>
#if __has_include("ap_config.h")
#include "ap_config.h"
#else
#include "ap_config.example.h"
#endif
#endif

namespace {
HardwareSerial robotUART(1);
constexpr int RX_PIN = 44, TX_PIN = 43;
constexpr uint32_t PicoPresenceTimeoutMs = 5000;
constexpr uint32_t LiveMeasurementTimeoutMs = 2000;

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

#ifdef RALF_USE_RELAY
std::atomic<int> wifiDisconnectReason{0};
bool wifiConfigured = false;
bool networkReady = false;
bool wifiWaitReported = false;
bool relayClockWaitReported = false;
bool relayConfigInvalid = false;
uint32_t wifiStarted = 0, firstWifiReady = 0;
uint32_t clockSyncStarted = 0;
uint32_t relayAttemptStarted = 0;
uint32_t relayRetryStarted = 0;
bool relayRetryPending = false;
std::atomic<uint32_t> firstRelayReady{0};
std::atomic<bool> relayEnded{false};
std::atomic<bool> relayCleanupRunning{false};
esp_websocket_client_handle_t relayClient = nullptr;
String relayHeaders;
QueueHandle_t requests = nullptr;
constexpr size_t MaxRequest = 4096;
constexpr uint32_t ConnectionWarningMs = 30000;
constexpr uint32_t RelayRetryMs = 2000;

bool sendFrame(const String &id, char kind, const String &body = "") {
  String frame;
  if (!frame.reserve(id.length() + 1 + body.length())) return false;
  frame += id;
  frame += kind;
  frame += body;
  const int written = esp_websocket_client_send_text(relayClient, frame.c_str(), frame.length(),
                                                    pdMS_TO_TICKS(700));
  if (written == static_cast<int>(frame.length())) return true;
  connectionLog("[WSS] Envoi de la trame %c incomplet : %d/%u octets.",
                kind, written, static_cast<unsigned>(frame.length()));
  return false;
}

void onRelayEvent(void *, esp_event_base_t, int32_t eventId, void *eventData) {
  static char incoming[MaxRequest + 1];
  static size_t received = 0;
  static size_t expected = 0;
  if (eventId == WEBSOCKET_EVENT_CONNECTED) {
    received = expected = 0;
    const uint32_t now = millis();
    uint32_t zero = 0;
    firstRelayReady.compare_exchange_strong(zero, now);
    connectionLog("[WSS] Connecte au Worker a %lu ms depuis le demarrage (WSS : %lu ms).",
                  static_cast<unsigned long>(now),
                  static_cast<unsigned long>(now - relayAttemptStarted));
  } else if (eventId == WEBSOCKET_EVENT_DISCONNECTED || eventId == WEBSOCKET_EVENT_CLOSED) {
    connectionLog("[WSS] %s. Nouvelle tentative apres %lu ms.",
                  eventId == WEBSOCKET_EVENT_CLOSED ? "Connexion fermee" : "Liaison interrompue",
                  static_cast<unsigned long>(RelayRetryMs));
    relayEnded.store(true);
  } else if (eventId == WEBSOCKET_EVENT_ERROR) {
    connectionLog("[WSS] Echec de communication avec le Worker.");
  } else if (eventId == WEBSOCKET_EVENT_DATA) {
    const auto *event = static_cast<const esp_websocket_event_data_t *>(eventData);
    if (event->op_code == 8 && event->data_len >= 2 && event->payload_offset == 0) {
      const auto *bytes = reinterpret_cast<const uint8_t *>(event->data_ptr);
      connectionLog("[WSS] Fermeture demandee par le relais (code %u).",
                    static_cast<unsigned>((bytes[0] << 8) | bytes[1]));
    }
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

void scheduleRelayRetry() {
  relayRetryStarted = millis();
  relayRetryPending = true;
}

void cleanUpRelay(void *client) {
  // Give the SDK event callback time to return before destroying its client.
  vTaskDelay(pdMS_TO_TICKS(20));
  esp_websocket_client_destroy(static_cast<esp_websocket_client_handle_t>(client));
  relayCleanupRunning.store(false);
  vTaskDelete(nullptr);
}

void stopRelay() {
  // Destroy can wait on the network task. Leave the loop free to service UART.
  relayCleanupRunning.store(true);
  if (xTaskCreate(cleanUpRelay, "relay_cleanup", 4096, relayClient, 1, nullptr) != pdPASS) {
    relayCleanupRunning.store(false);
    return;
  }
  relayClient = nullptr;
  scheduleRelayRetry();
}

void discardRelayRequests() {
  char *message;
  while (xQueueReceive(requests, &message, 0) == pdTRUE) free(message);
}

void startRelay() {
  if (relayClient || relayCleanupRunning.load() || relayConfigInvalid ||
      (relayRetryPending && millis() - relayRetryStarted < RelayRetryMs)) return;
  if (!relay::url[0] || !relay::token[0] || !relay::caPem[0] ||
      strncmp(relay::url, "wss://", 6) != 0) {
    connectionLog("[WSS] Echec : configuration du relais absente ou URL WSS invalide.");
    relayConfigInvalid = true;
    return;
  }
  if (time(nullptr) < 1704067200) {
    if (!relayClockWaitReported && millis() - clockSyncStarted >= ConnectionWarningMs) {
      connectionLog("[WSS] Echec apres 30 s : horloge non synchronisee. Attente NTP maintenue.");
      relayClockWaitReported = true;
    }
    return;
  }

  if (!relayRetryPending) {
    connectionLog("[WSS] Horloge disponible %lu ms apres l'obtention de l'IP.",
                  static_cast<unsigned long>(millis() - clockSyncStarted));
  }
  relayAttemptStarted = millis();
  discardRelayRequests();
  relayEnded.store(false);
  connectionLog("[WSS] Tentative de connexion au Worker Cloudflare.");
  relayHeaders = String("Authorization: Bearer ") + relay::token + "\r\n";
  esp_websocket_client_config_t config = {};
  config.uri = relay::url;
  config.cert_pem = relay::caPem;
  config.headers = relayHeaders.c_str();
  config.buffer_size = MaxRequest;
  config.task_stack = 16 * 1024;
  config.disable_auto_reconnect = true;
  config.ping_interval_sec = 10;
  config.pingpong_timeout_sec = 15;
  relayClient = esp_websocket_client_init(&config);
  if (!relayClient) {
    connectionLog("[WSS] Echec d'initialisation du client.");
    scheduleRelayRetry();
    return;
  }
  esp_err_t result = esp_websocket_register_events(
      relayClient, WEBSOCKET_EVENT_ANY, onRelayEvent, nullptr);
  if (result == ESP_OK) result = esp_websocket_client_start(relayClient);
  if (result != ESP_OK) {
    connectionLog("[WSS] Echec de demarrage du client : %s.", esp_err_to_name(result));
    esp_websocket_client_destroy(relayClient);
    relayClient = nullptr;
    scheduleRelayRetry();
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
#else
WebServer localHttp(80);
const IPAddress localAddress(192, 168, 4, 1);
uint32_t firstWifiReady = 0;
bool localHttpReady = false;

String accessPointPassword() {
  if (localWifi::password[0]) return localWifi::password;
  Preferences settings;
  if (!settings.begin("ralf-wifi")) return "";
  String password = settings.getString("password", "");
  if (!password.length()) {
    char generated[17];
    snprintf(generated, sizeof(generated), "%08lx%08lx",
             static_cast<unsigned long>(esp_random()), static_cast<unsigned long>(esp_random()));
    if (settings.putString("password", generated) == strlen(generated)) password = generated;
  }
  return password;
}
#endif
}

DashboardResponse server;

uint32_t wifiReadyMs() { return firstWifiReady; }
#ifdef RALF_USE_RELAY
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
#else
uint32_t relayReadyMs() { return 0; }

String DashboardResponse::arg(const char *name) const { return localHttp.arg(name); }
bool DashboardResponse::hasArg(const char *name) const { return localHttp.hasArg(name); }
String DashboardResponse::header(const char *name) const { return localHttp.header(name); }
void DashboardResponse::sendHeader(const char *name, const String &value) {
  localHttp.sendHeader(name, value);
}
void DashboardResponse::send(int status, const char *type, const String &body) {
  if (!body.length()) localHttp.setContentLength(CONTENT_LENGTH_UNKNOWN);
  localHttp.send(status, type, body);
}
void DashboardResponse::sendContent(const String &body) {
  if (body.length()) localHttp.sendContent(body);
}
#endif

constexpr size_t LIMIT = 200;
struct Entry { uint32_t id, ms; String json; };
Entry journal[LIMIT];
size_t head = 0, count = 0;
uint32_t sequence = 0, lastRobotMessageMs = 0, lastMeasurementMs = 0, commandNumber = 0;
String bootId, latest = "null", appliedMode = "inconnu";
String missionSettings = "null", commandSettings, lastTransition = "null";
bool hasRobotMessage = false, active = false, emergency = false;
bool picoOnline = false;
bool comparisonAvailable = false;
bool motorTestAvailable = false;
uint32_t uartBytes = 0, uartFrames = 0, uartJsonErrors = 0, uartOverflows = 0;
char line[1536];
size_t used = 0;
bool overflow = false;
String commandId, commandAction, commandMode, commandStatus = "aucune", commandDetail;
String commandComparison;
uint32_t commandSent = 0, lastTry = 0;
int attempts = 0, commandAngle = 0, appliedAngle = -1;
int commandMotorPower = 0;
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
String missionComparison, recordedComparison = "null", lastComparison = "null";
float comparisonObserved = NAN;
uint32_t comparisonObservedAt = 0;

#ifndef RALF_USE_RELAY
MissionArchive missionArchive;
ConfigTransfer configTransfer;
uint32_t configRequestNumber = 0;
uint64_t clockEpochMs = 0, clockSampleMs = 0, missionStartedMs = 0, missionStartedEpochMs = 0;
size_t archiveRow = 0;
void serviceMissionArchive();
void saveMission();

uint64_t monotonicMs() { return esp_timer_get_time() / 1000; }

bool setMissionClock(const String &rawEpoch) {
  if (rawEpoch.length() != 13) return false;
  for (size_t index = 0; index < rawEpoch.length(); ++index) {
    if (rawEpoch[index] < '0' || rawEpoch[index] > '9') return false;
  }
  const uint64_t epoch = strtoull(rawEpoch.c_str(), nullptr, 10);
  if (epoch < 1577836800000ULL || epoch >= 4102444800000ULL) return false;
  clockEpochMs = epoch;
  clockSampleMs = monotonicMs();
  return true;
}

uint64_t missionEpochAt(uint64_t uptime) {
  if (!clockEpochMs) return 0;
  const int64_t epoch = int64_t(clockEpochMs) + int64_t(uptime) - int64_t(clockSampleMs);
  return epoch > 0 ? uint64_t(epoch) : 0;
}
#endif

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
#ifndef RALF_USE_RELAY
      // Un départ physique immédiat ne doit pas écraser le tampon d'une mission terminée.
      while (missionArchive.saving()) {
        serviceMissionArchive();
        yield();
      }
      missionStartedMs = monotonicMs();
      missionStartedEpochMs = missionEpochAt(missionStartedMs);
#endif
      startRefusal = "null";
      missionCount = missionDropped = 0;
      missionStart = millis();
      missionNumber++;
      recordedSettings = "";
      serializeJson(doc["settings"], recordedSettings);
      missionMode = doc["mode"] | "";
      missionComparison = doc["comparison"] | "";
      recordedComparison = "null";
      comparisonObserved = NAN;
      missionResult = "en_cours";
      recording = true;
      active = true;
    } else if (!strcmp(event, "start_refused")) {
      startRefusal = "";
      serializeJson(doc, startRefusal);
      active = false;
    } else if (recording && !strcmp(event, "end")) {
      missionResult = doc["result"] | "interrupted";
      if (doc["comparison"].is<JsonObject>()) {
        recordedComparison = "";
        serializeJson(doc["comparison"], recordedComparison);
        lastComparison = recordedComparison;
      }
      recording = false;
      active = false;
#ifndef RALF_USE_RELAY
      saveMission();
#endif
    }
    return;
  }
  if (!recording) return;
  bool transition = !strcmp(type, "transition");
  if (!transition && strcmp(type, "telemetry") && strcmp(type, "mission_sample")) return;
  JsonObject d = doc["diagnostics"].as<JsonObject>();
  if (!transition && missionComparison.length()) {
    comparisonObserved = missionComparison == "distance" ? (doc["luminosite_pct"] | NAN)
                         : (d["median_cm"] | (doc["distance_cm"] | NAN));
    comparisonObservedAt = millis();
  }
  if (missionCount == MISSION_CAPACITY) {
    missionDropped++;
    return;
  }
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
void sendRobotJson(const JsonDocument &doc) {
  String packet;
  serializeJson(doc, packet);
  packet += "\r\n";
  robotUART.write(reinterpret_cast<const uint8_t *>(packet.c_str()), packet.length());
}

void transmitCommand() {
  JsonDocument doc;
  doc["type"] = "command";
  doc["id"] = commandId;
  doc["action"] = commandAction;
  if (commandAction == "mode") doc["mode"] = commandMode;
  if (commandAction == "start" && commandComparison.length()) doc["comparison"] = commandComparison;
  if (commandAction == "trapdoor" && commandAngle) doc["angle"] = commandAngle;
  if (commandAction == "motor_test") doc["power"] = commandMotorPower;
  if (commandAction == "mission_settings") doc["settings"] = serialized(commandSettings);
  sendRobotJson(doc);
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
#ifndef RALF_USE_RELAY
          if (!strcmp(type, "config_export")) configTransfer.receive(doc);
#endif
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
          if (status) {
            comparisonAvailable = doc["comparison_available"] | false;
            motorTestAvailable = doc["motor_test_available"] | false;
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
            if (commandAction == "mission_settings") {
              connectionLog("[Pico] Reglages %s apres %lu ms : %s.", commandStatus.c_str(),
                            static_cast<unsigned long>(millis() - commandSent), commandDetail.c_str());
            }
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
constexpr char MissionColumns[] =
    "temps_ms\ttype\tphase\thauteur_cable_cm\tluminosite_pct\tmediane_cm\tseuil_cm\tdelta_cm\t"
    "ref_pct\tseuil_optique\tmarge_optique\tfenetre_min_cm\tfenetre_max_cm\tconfirmations\trequises\n";

String missionMetadata() {
  String metadata = "# resultat: " + missionResult + "\n# mode: " + missionMode +
         "\n# lignes non conservees: " + String(missionDropped) +
         "\n# parametres JSON: " + recordedSettings + "\n";
  if (recordedComparison != "null") metadata += "# comparaison JSON: " + recordedComparison + "\n";
  return metadata;
}

void appendMissionRow(String &chunk, const MissionRecord &record) {
  const char *phases[] = {"arming", "before_release", "during_release", "after_release", "inconnue"};
  const char *kinds[] = {"mesure", "ultrasons", "luminosite", "deux capteurs", "fin armement",
                         "secours ultrasons : validation optique absente"};
  char row[256];
  snprintf(row, sizeof(row), "%lu\t%s\t%s\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f\t%u\t%u\n",
           static_cast<unsigned long>(record.ms), kinds[record.kind], phases[min(record.phase, uint8_t(4))],
           record.height, record.brightness, record.median, record.distanceThreshold, record.distanceDelta,
           record.lightReference, record.lightThreshold, record.lightMargin, record.windowLow, record.windowHigh,
           record.confirmations, record.required);
  chunk += row;
}

#ifndef RALF_USE_RELAY
void saveMission() {
  const uint64_t started = missionStartedEpochMs ? missionStartedEpochMs : missionEpochAt(missionStartedMs);
  if (!missionArchive.start(started)) return;
  archiveRow = 0;
  if (missionArchive.write(missionMetadata())) missionArchive.write(MissionColumns);
}

void serviceMissionArchive() {
  if (!missionArchive.saving()) return;
  String chunk;
  chunk.reserve(1600);
  while (archiveRow < missionCount && chunk.length() < 1200) {
    appendMissionRow(chunk, missionRecords[archiveRow++]);
  }
  if (chunk.length() && !missionArchive.write(chunk)) return;
  if (archiveRow == missionCount) missionArchive.finish();
}

void missionClockRequest() {
  if (server.header("X-RALF-Token") != bootId) {
    sendError(403, "Session invalide");
    return;
  }
  if (!setMissionClock(server.arg("epoch_ms"))) {
    sendError(400, "Horloge du navigateur invalide");
    return;
  }
  server.send(200, "application/json", "{}");
}

void configExportRequest() {
  if (server.header("X-RALF-Token") != bootId) {
    sendError(403, "Session invalide");
    return;
  }
  if (!picoOnline || active || recording || waiting || emergency || configTransfer.pending()) {
    sendError(409, "Export disponible lorsque le Pico est au repos et sans commande en attente");
    return;
  }
  const String profile = server.arg("profile");
  if (profile != "telemetry" && profile != "classic") {
    sendError(400, "Profil de configuration inconnu");
    return;
  }
  const String id = bootId + "-config-" + String(++configRequestNumber);
  if (!configTransfer.start(id)) {
    sendError(503, "Memoire insuffisante pour exporter la configuration");
    return;
  }
  JsonDocument request;
  request["type"] = "config_request";
  request["id"] = id;
  request["profile"] = profile;
  sendRobotJson(request);
  JsonDocument response;
  response["id"] = id;
  String body;
  serializeJson(response, body);
  server.send(202, "application/json", body);
}

void downloadConfiguration() {
  if (server.header("X-RALF-Token") != bootId) {
    sendError(403, "Session invalide");
    return;
  }
  if (!configTransfer.ready(server.arg("id"))) {
    sendError(404, "Export de configuration indisponible");
    return;
  }
  server.sendHeader("Cache-Control", "no-store");
  server.sendHeader("Content-Disposition", "attachment; filename=settings.toml");
  server.send(200, "application/toml; charset=utf-8", configTransfer.content());
}
#endif

void downloadMission() {
  if (active || recording) {
    sendError(409, "Telechargement indisponible pendant une mission");
    return;
  }
#ifndef RALF_USE_RELAY
  if (server.hasArg("file")) {
    const String name = server.arg("file");
    File file = missionArchive.openDownload(name);
    if (!file) {
      sendError(404, "Archive de mission introuvable");
      return;
    }
    server.sendHeader("Cache-Control", "no-store");
    server.sendHeader("Content-Disposition", "attachment; filename=" + name);
    localHttp.streamFile(file, "text/tab-separated-values; charset=utf-8");
    return;
  }
#endif
  if (!missionNumber) {
    sendError(409, "Aucune mission terminee disponible");
    return;
  }
  server.sendHeader("Content-Disposition", "attachment; filename=RALF-" + bootId +
                    "-mission-" + String(missionNumber) + ".tsv");
  server.send(200, "text/tab-separated-values; charset=utf-8", "");
  server.sendContent(missionMetadata());
  server.sendContent(MissionColumns);
  String chunk;
  chunk.reserve(1600);
  for (size_t index = 0; index < missionCount; ++index) {
    appendMissionRow(chunk, missionRecords[index]);
    if (chunk.length() >= 1200) {
      server.sendContent(chunk);
      chunk = "";
    }
  }
  if (chunk.length()) server.sendContent(chunk);
}

void actionRequest() {
  if (server.header("X-RALF-Token") != bootId) {
    sendError(403, "Session invalide, recharger la page"); return;
  }
  String action = server.arg("action");
  String mode = server.arg("mode");
  const String comparison = server.arg("comparison");
  if (action != "start" && action != "stop" && action != "mode" && action != "trapdoor" &&
      action != "mission_settings" && action != "motor_test") {
    sendError(400, "Action inconnue"); return;
  }
  if (action == "mode" && mode != "prod" && mode != "dev") {
    sendError(400, "Mode invalide"); return;
  }
  if (comparison.length()) {
    if (action != "start" || (comparison != "distance" && comparison != "light")) {
      sendError(400, "Capteur pilote de comparaison invalide");
      return;
    }
    if (!picoOnline || !comparisonAvailable) {
      sendError(409, "Mode comparaison indisponible sur le Pico");
      return;
    }
  }
  int motorPower = 0;
  if (action == "motor_test") {
#ifdef RALF_USE_RELAY
    sendError(403, "Le test moteur est disponible en Wi-Fi local");
    return;
#else
    if (!picoOnline || !motorTestAvailable) {
      sendError(409, "Test moteur indisponible sur le Pico");
      return;
    }
    const String rawPower = server.arg("power");
    if (!rawPower.length() || rawPower.length() > 3) {
      sendError(400, "Puissance PWM entiere attendue entre 0 et 100");
      return;
    }
    for (size_t index = 0; index < rawPower.length(); ++index) {
      if (rawPower[index] < '0' || rawPower[index] > '9') {
        sendError(400, "Puissance PWM entiere attendue entre 0 et 100");
        return;
      }
    }
    motorPower = rawPower.toInt();
    if (motorPower > 100) {
      sendError(400, "Puissance PWM entiere attendue entre 0 et 100");
      return;
    }
#endif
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
#ifndef RALF_USE_RELAY
    if (configTransfer.pending()) {
      sendError(409, "Export de configuration en cours");
      return;
    }
#endif
    if (!picoOnline) {
      sendError(409, "Aucun message recent du Pico"); return;
    }
    const bool cancelsMotorTest = action == "motor_test" && motorPower == 0 &&
                                  commandAction == "motor_test";
    if ((waiting && !cancelsMotorTest) || active || emergency) {
      sendError(409, "Action refusee dans l'etat actuel du robot"); return;
    }
    if (appliedMode != "dev" && appliedMode != "prod") {
      sendError(409, "Mettre a jour telemetry.py sur le Pico"); return;
    }
  }
  // Un stop remplace immediatement toute commande en attente.
  commandId = bootId + "-" + String(++commandNumber);
  commandAction = action; commandMode = mode; commandAngle = angle;
  commandMotorPower = motorPower;
  commandComparison = comparison;
  if (action == "start") {
    startRefusal = "null";
#ifndef RALF_USE_RELAY
    setMissionClock(server.arg("epoch_ms"));
#endif
  }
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
  } else if (!(commandAction == "motor_test" && commandMotorPower > 0) &&
             millis() - lastTry >= 300 && attempts < 8) {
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
  doc["comparison_available"] = picoOnline && comparisonAvailable;
  doc["comparison_driver"] = recording ? missionComparison : "";
  if (recording && missionComparison.length() && millis() - comparisonObservedAt <= LiveMeasurementTimeoutMs &&
      !isnan(comparisonObserved)) {
    doc["comparison_observed"] = comparisonObserved;
  } else {
    doc["comparison_observed"] = nullptr;
  }
  doc["last_comparison"] = serialized(lastComparison);
  doc["start_refusal"] = serialized(startRefusal);
  doc["mission_download"] = missionNumber > 0 && !recording && !active;
#ifndef RALF_USE_RELAY
  missionArchive.status(doc["mission_archive"].to<JsonObject>());
  configTransfer.status(doc["config_export"].to<JsonObject>());
  doc["motor_test_available"] = picoOnline && motorTestAvailable;
#endif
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
#ifdef RALF_USE_RELAY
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
#else
  WiFi.persistent(false);
  // Enable the radio before generating a password with esp_random().
  if (!WiFi.mode(WIFI_AP)) {
    connectionLog("[Wi-Fi] Impossible d'activer le point d'acces.");
    return;
  }
  const String password = accessPointPassword();
  if (password.length() < 8 || password.length() > 63 ||
      !WiFi.softAPConfig(localAddress, localAddress, IPAddress(255, 255, 255, 0)) ||
      !WiFi.softAP(localWifi::ssid, password.c_str())) {
    WiFi.mode(WIFI_OFF);
    connectionLog("[Wi-Fi] Echec du point d'acces. Verifier SSID et mot de passe.");
    return;
  }
  const char *headers[] = {"Origin", "X-RALF-Token"};
  localHttp.collectHeaders(headers, 2);
  const auto serve = [](void (*handler)()) {
    return [handler]() {
      if (localHttp.hostHeader() != "192.168.4.1" &&
          localHttp.hostHeader() != "192.168.4.1:80") {
        sendError(403, "Adresse du tableau de bord invalide");
        return;
      }
      if (localHttp.method() == HTTP_POST &&
          localHttp.header("Origin") != "http://192.168.4.1") {
        sendError(403, "Origine invalide");
        return;
      }
      handler();
    };
  };
  localHttp.on("/", HTTP_GET, serve([]() {
    localHttp.sendHeader("Cache-Control", "no-store");
    localHttp.send_P(200, "text/html; charset=utf-8", PAGE);
  }));
  localHttp.on("/data", HTTP_GET, serve(dataRequest));
  localHttp.on("/mission.tsv", HTTP_GET, serve(downloadMission));
  localHttp.on("/mission-clock", HTTP_POST, serve(missionClockRequest));
  localHttp.on("/config-export", HTTP_POST, serve(configExportRequest));
  localHttp.on("/settings.toml", HTTP_GET, serve(downloadConfiguration));
  localHttp.on("/action", HTTP_POST, serve(actionRequest));
  localHttp.on("/clear", HTTP_POST, serve(clearRequest));
  localHttp.onNotFound([]() { sendError(404, "Route inconnue"); });
  missionArchive.begin();
  connectionLog(missionArchive.available() ? "[Missions] Stockage LittleFS monte."
                                           : "[Missions] Stockage LittleFS indisponible.");
  localHttp.begin();
  firstWifiReady = millis();
  localHttpReady = true;
  connectionLog("[Wi-Fi] Point d'acces %s pret : http://192.168.4.1", localWifi::ssid);
#endif
}

void loop() {
  serviceRobot();
  if (picoOnline && millis() - lastRobotMessageMs > PicoPresenceTimeoutMs) {
    picoOnline = false;
    connectionLog("[Pico] Liaison UART perdue : aucune trame valide depuis 5 s.");
  }
  static bool uartWarningReported = false;
  if (!hasRobotMessage && !uartWarningReported && millis() >= 5000) {
    uartWarningReported = true;
    connectionLog("[Pico] Aucune trame valide apres 5 s : %lu octets, %lu JSON invalides, %lu lignes trop longues.",
                  static_cast<unsigned long>(uartBytes), static_cast<unsigned long>(uartJsonErrors),
                  static_cast<unsigned long>(uartOverflows));
  }
#ifdef RALF_USE_RELAY
  const bool connected = wifiConfigured && WiFi.status() == WL_CONNECTED && WiFi.localIP();
  if (connected && !networkReady) {
    if (!firstWifiReady) firstWifiReady = millis();
    connectionLog("[Wi-Fi] Connecte a eduroam a %lu ms depuis le demarrage (%lu ms d'attente).",
                  static_cast<unsigned long>(millis()),
                  static_cast<unsigned long>(millis() - wifiStarted));
    connectionLog("[WSS] Synchronisation NTP avant la connexion TLS.");
    clockSyncStarted = millis();
    relayClockWaitReported = false;
    relayRetryPending = false;
    if (time(nullptr) < 1704067200) configTime(0, 0, "time.cloudflare.com", "pool.ntp.org");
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
  if (relayClient && (!connected || relayEnded.load())) stopRelay();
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
    if (connected && relayClient && !relayEnded.load() &&
        esp_websocket_client_is_connected(relayClient) &&
        !jsonError && validId && fresh) {
      server.begin(request);
      dashboardRequest(request);
      server.end();
    }
    free(message);
  }
#else
  configTransfer.tick(picoOnline && !active && !recording && !emergency);
  if (localHttpReady) localHttp.handleClient();
  if (!active && !recording) serviceMissionArchive();
  static bool passwordReported = false;
  if (localHttpReady && !passwordReported && Serial && !localWifi::password[0]) {
    // Keep credentials on native USB only, off the Pico UART and Wi-Fi.
    Serial.printf("[Wi-Fi] Mot de passe local : %s\n", accessPointPassword().c_str());
    passwordReported = true;
  }
#endif
  delay(2);
}
