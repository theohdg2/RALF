#pragma once

#include <IPAddress.h>

namespace eduroam {
// Paramètres du profil eduroam de l'établissement d'origine.
constexpr char identity[] = "";
constexpr char username[] = "";
constexpr char password[] = "";
constexpr char caPem[] = "";

// Laisser false pour utiliser DHCP, y compris avec une réservation.
constexpr bool useStaticIp = false;
const IPAddress localIp(0, 0, 0, 0);
const IPAddress gateway(0, 0, 0, 0);
const IPAddress subnet(0, 0, 0, 0);
}
