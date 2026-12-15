#include "mission_archive.h"

#ifndef RALF_USE_RELAY
#include <esp_partition.h>
#include <limits>
#include <time.h>

namespace {
constexpr char Directory[] = "/missions";
constexpr char Temporary[] = "/missions/current.part";
constexpr char Partition[] = "spiffs";

bool partitionIsErased() {
  const esp_partition_t *partition = esp_partition_find_first(
      ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_SPIFFS, Partition);
  if (!partition) return false;
  uint8_t bytes[512];
  for (size_t offset = 0; offset < partition->size; offset += sizeof(bytes)) {
    const size_t length = min(sizeof(bytes), size_t(partition->size) - offset);
    if (esp_partition_read(partition, offset, bytes, length) != ESP_OK) return false;
    for (size_t index = 0; index < length; ++index) {
      if (bytes[index] != 0xff) return false;
    }
    if (offset % 4096 == 0) yield();
  }
  return true;
}

String filename(uint64_t epochMs, uint32_t sequence) {
  char timestamp[32] = "sans-date";
  const uint64_t seconds = epochMs / 1000;
  if (epochMs && seconds <= uint64_t(std::numeric_limits<time_t>::max())) {
    const time_t time = time_t(seconds);
    struct tm utc;
    char date[24];
    if (gmtime_r(&time, &utc) && strftime(date, sizeof(date), "%Y-%m-%dT%H-%M-%S", &utc)) {
      snprintf(timestamp, sizeof(timestamp), "%s.%03uZ", date, unsigned(epochMs % 1000));
    }
  }
  char suffix[16];
  snprintf(suffix, sizeof(suffix), "-%010lu.tsv", static_cast<unsigned long>(sequence));
  return String("RALF-") + timestamp + suffix;
}

uint32_t sequenceFromFilename(const String &name) {
  constexpr char DatedPattern[] = "RALF-0000-00-00T00-00-00.000Z-";
  constexpr char UndatedPrefix[] = "RALF-sans-date-";
  size_t prefixLength = sizeof(UndatedPrefix) - 1;
  if (!name.startsWith(UndatedPrefix)) {
    prefixLength = sizeof(DatedPattern) - 1;
    if (name.length() != prefixLength + 14) return 0;
    for (size_t index = 0; index < prefixLength; ++index) {
      const char value = name[index];
      if (DatedPattern[index] == '0' ? value < '0' || value > '9' : value != DatedPattern[index]) {
        return 0;
      }
    }
  }
  if (name.length() != prefixLength + 14 || !name.endsWith(".tsv")) return 0;
  uint64_t sequence = 0;
  for (size_t index = prefixLength; index < prefixLength + 10; ++index) {
    const char digit = name[index];
    if (digit < '0' || digit > '9') return 0;
    sequence = sequence * 10 + digit - '0';
  }
  return sequence <= UINT32_MAX ? uint32_t(sequence) : 0;
}

String archivePath(const String &name) { return String(Directory) + '/' + name; }
}

void MissionArchive::begin() {
  mounted = LittleFS.begin(false, "/littlefs", 4, Partition);
  if (!mounted && partitionIsErased()) {
    mounted = LittleFS.format() && LittleFS.begin(false, "/littlefs", 4, Partition);
  }
  if (!mounted) {
    error = "Stockage LittleFS indisponible. Aucune partition existante n’a été formatée.";
    return;
  }
  if (!LittleFS.exists(Directory) && !LittleFS.mkdir(Directory)) {
    mounted = false;
    error = "Impossible de créer le dossier des missions.";
    return;
  }
  if (LittleFS.exists(Temporary) && !LittleFS.remove(Temporary)) {
    error = "Impossible de supprimer un fichier de mission incomplet.";
  }
  refresh();
}

bool MissionArchive::start(uint64_t startedEpochMs) {
  if (!mounted) return false;
  error = "";
  const uint32_t lastSequence = count ? newest[0].sequence : 0;
  if (lastSequence == UINT32_MAX) {
    error = "Compteur des archives de mission épuisé.";
    return false;
  }
  destination = archivePath(filename(startedEpochMs, lastSequence + 1));
  if (LittleFS.exists(destination) || LittleFS.exists(Temporary)) {
    error = "Un fichier de mission existe déjà. Aucun fichier n’a été écrasé.";
    return false;
  }
  pending = LittleFS.open(Temporary, FILE_WRITE);
  bytesWritten = 0;
  if (pending) return true;
  fail("Impossible de créer le fichier de mission. Vérifie le stockage disponible.");
  return false;
}

bool MissionArchive::write(const String &content) {
  if (!pending) return false;
  if (pending.print(content) != content.length()) {
    fail("Écriture de la mission incomplète. Le stockage est peut-être plein.");
    return false;
  }
  bytesWritten += content.length();
  return true;
}

void MissionArchive::finish() {
  if (!pending) return;
  pending.flush();
  pending.close();
  File written = LittleFS.open(Temporary, FILE_READ);
  const bool complete = written && written.size() == bytesWritten;
  written.close();
  if (!complete || LittleFS.exists(destination) || !LittleFS.rename(Temporary, destination)) {
    fail("Impossible de finaliser la mission. Les archives précédentes sont conservées.");
    return;
  }
  refresh();
}

void MissionArchive::fail(const char *message) {
  pending.close();
  if (LittleFS.exists(Temporary)) LittleFS.remove(Temporary);
  error = message;
  usedBytes = LittleFS.usedBytes();
}

void MissionArchive::refresh() {
  File directory = LittleFS.open(Directory);
  if (!directory || !directory.isDirectory()) {
    error = "Impossible de lister les archives de mission.";
    return;
  }
  count = 0;
  size_t files = 0;
  for (File file = directory.openNextFile(); file; file = directory.openNextFile()) {
    if (file.isDirectory()) continue;
    const String name = file.name();
    const uint32_t sequence = sequenceFromFilename(name);
    if (!sequence) continue;
    ++files;
    size_t index = 0;
    while (index < count && newest[index].sequence > sequence) ++index;
    if (index >= Retained) continue;
    if (count < Retained) ++count;
    for (size_t next = count - 1; next > index; --next) newest[next] = newest[next - 1];
    newest[index].sequence = sequence;
    newest[index].name = name;
  }
  directory.close();

  // La nouvelle archive est déjà vérifiée et publiée avant toute suppression.
  while (files > Retained) {
    directory = LittleFS.open(Directory);
    String oldest;
    uint32_t oldestSequence = UINT32_MAX;
    for (File file = directory.openNextFile(); file; file = directory.openNextFile()) {
      if (file.isDirectory()) continue;
      const uint32_t sequence = sequenceFromFilename(file.name());
      if (sequence && sequence < oldestSequence) {
        oldestSequence = sequence;
        oldest = file.name();
      }
    }
    directory.close();
    if (!oldest.length() || oldestSequence >= newest[Retained - 1].sequence ||
        !LittleFS.remove(archivePath(oldest))) {
      error = "Impossible de supprimer la plus ancienne archive.";
      break;
    }
    --files;
    yield();
  }
  totalBytes = LittleFS.totalBytes();
  usedBytes = LittleFS.usedBytes();
}

void MissionArchive::status(JsonObject output) const {
  output["available"] = mounted;
  output["saving"] = saving();
  output["error"] = error;
  output["used_bytes"] = usedBytes;
  output["total_bytes"] = totalBytes;
  const JsonArray files = output["files"].to<JsonArray>();
  for (size_t index = 0; index < count; ++index) files.add(newest[index].name);
}

File MissionArchive::openDownload(const String &name) const {
  if (!mounted || !sequenceFromFilename(name)) return {};
  for (size_t index = 0; index < count; ++index) {
    if (newest[index].name == name) return LittleFS.open(archivePath(name), FILE_READ);
  }
  return {};
}
#endif
