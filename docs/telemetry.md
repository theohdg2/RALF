# Télémétrie R.A.L.F.

Le Raspberry Pi Pico mesure les capteurs, pilote le moteur et la trappe, et valide les commandes. L’ESP32-S3 échange les trames UART avec le Pico et héberge le tableau de bord sur son propre réseau Wi-Fi. Le Pico peut lancer une mission au bouton lorsque la liaison UART est indisponible.

Sur le port **USB natif** ou sur le port **USB–UART** de téléversement, le moniteur série à **115200 bauds** affiche les tentatives, connexions, échecs et déconnexions de l’ESP32 avec les préfixes `[Wi-Fi]` et `[WSS]`. Le Pico ignore ces lignes sur sa liaison UART et continue à traiter les commandes JSON. Après 30 secondes sans adresse IP ou sans synchronisation NTP, l’ESP32 signale le délai et poursuit l’attente. Ouvrir le moniteur puis redémarrer l’ESP32 pour voir les premiers messages.

## Câblage et installation

| Signal | Pico H | ESP32-S3 |
|---|---|---|
| Mesures et réponses du Pico | GP0 (TX) | GPIO44 (RX) |
| Commandes de l’ESP | GP1 (RX) | GPIO43 (TX) |
| Masse commune | GND | GND |

La liaison utilise 115 200 bauds en 8N1. Le servo de la trappe est sur GP3. Les broches UART sont définies par `TELEMETRY_TX_GP` et `TELEMETRY_RX_GP` dans le TOML.

### Installer le Pico

Suivre l’[installation CircuitPython](../README.md#installation), puis connecter les deux cartes selon le tableau.

### Accéder au tableau de bord en Wi-Fi local

Installer PlatformIO puis flasher la variante par défaut depuis la racine du dépôt.

```powershell
pio run -d telemetry_esp32 -t upload
```

Au premier démarrage, l’ESP32 crée le réseau **RALF** et génère un mot de passe conservé en mémoire non volatile. Ouvrir le moniteur série à 115200 bauds sur le port **USB natif** de l’ESP32 pour lire le mot de passe. Pour définir ses propres identifiants avant compilation, copier `ap_config.example.h` vers `ap_config.h` dans `telemetry_esp32/include/` et saisir un mot de passe de 8 à 63 caractères. Git ignore ce fichier privé.

Connecter le téléphone ou l’ordinateur au réseau **RALF**, rester connecté si le système détecte l’absence d’Internet, puis ouvrir `http://192.168.4.1`. Le Pico, le tableau de bord, les commandes et les exports fonctionnent avec cette liaison locale.

## Mesures, commandes et réglages

Le tableau affiche la luminosité, la phase et l’état de la trappe. Le compte à rebours entre repères est visible en DEV et en PROD. Après un appui bref relâché, le bouton physique déclenche un bip, puis le robot attend trois secondes avant de démarrer. Un appui long au repos bascule le mode. L’arrêt d’urgence reçu par UART annule aussi le départ pendant ces trois secondes.

Le champ d’ouverture des paramètres de mission accepte de 0 à 90°. L’ouverture livrée de 37,5° correspond à 127,5° absolus dans les exports TOML. Sous le bouton d’ouverture, le site affiche la valeur confirmée par le Pico. Le bouton utilise cette consigne et le curseur commande immédiatement l’angle manuel.

Pour rendre les réglages permanents, exporter le profil correspondant et copier le fichier sous le nom settings.toml sur le Pico.

## Protocole et archives

Le Pico envoie les trames JSON de statut, d’acquittement et de transition. Les trames telemetry en DEV et mission_sample en PROD contiennent la phase, le signal optique, le seuil, la marge, les confirmations et le délai restant. L’ESP32 archive les trames de mission dans un TSV avec les réglages appliqués. Les anciennes archives restent téléchargeables.
