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

### Déployer le relais Cloudflare pour l’accès distant

Avec Node.js et un compte Cloudflare Workers, exécuter ces commandes depuis la racine du dépôt. Le fichier `wrangler.toml` déclare le Durable Object qui gère la connexion de l’ESP32.

```powershell
Push-Location telemetry_esp32/lib/relais
npx wrangler login
npx wrangler deploy
npx wrangler secret put DEVICE_TOKEN
npx wrangler secret put OPERATOR_PASSWORD
Pop-Location
```

Saisir les secrets aux invites de Wrangler. Utiliser un jeton généré pour l’ESP32 et un mot de passe distinct pour l’opérateur. Copier l’adresse HTTPS affichée au déploiement. Le tableau de bord s’ouvre à cette adresse avec l’identifiant `ralf` et le mot de passe opérateur.

### Configurer et flasher la variante distante

Depuis la racine du dépôt, créer les deux fichiers privés à partir des modèles lors de la première installation.

```powershell
Copy-Item telemetry_esp32/include/eduroam_config.example.h telemetry_esp32/include/eduroam_config.h
Copy-Item telemetry_esp32/include/relay_config.example.h telemetry_esp32/include/relay_config.h
```

- Renseigner `identity`, `username`, `password` et `caPem` selon le profil eduroam fourni par l’établissement. Le DHCP est activé par défaut.
- Dans le fichier du relais, renseigner `url` avec l’adresse du Worker en `wss://` suivie de `/device`, `token` avec la valeur de `DEVICE_TOKEN` et `caPem` avec le certificat d’autorité PEM qui permet de vérifier le certificat TLS du Worker.

Les deux fichiers privés sont ignorés par Git. Les modèles à champs vides permettent de compiler le firmware sans identifiants.

L’ESP32 rejoint **eduroam** en mode station, attend une adresse IP puis synchronise son horloge avant la connexion TLS au Worker. Les durées depuis le démarrage figurent dans `/data` (`wifi_ready_ms` et `wss_ready_ms`) et sur le port USB natif de l’ESP. La connexion Wi-Fi et WSS est dans 	elemtry_esp32/src/main.cpp. Le port UART du robot reste réservé à la liaison Pico.

Depuis la racine du dépôt, PlatformIO prend le dossier de l’ESP32 comme projet.

```powershell
pio run -d telemetry_esp32 -e esp32-s3-relay
pio run -d telemetry_esp32 -e esp32-s3-relay -t upload
pio device monitor -d telemetry_esp32 -b 115200
```

Une fois la connexion WSS établie, ouvrir le tableau de bord et vérifier que le Pico est détecté. Basculer en DEV pour voir les mesures en direct.

Pour mesurer le délai de connexion, ouvrir le moniteur série avant de redémarrer l’ESP32. La ligne `[Wi-Fi] Connecte` indique le délai d’obtention de l’IP. La ligne `[WSS] Horloge disponible` indique le temps écoulé depuis l’obtention de l’IP jusqu’à la disponibilité de l’heure. La ligne `[WSS] Connecte` donne le temps total et la durée de la tentative WSS réussie, qui comprend la résolution réseau, TLS et l’ouverture du WebSocket.

Après une fermeture WSS ou une interruption de la liaison, l’ESP32 recrée le client après deux secondes si le Wi-Fi est disponible. Les requêtes encore en file côté ESP32 sont abandonnées. Le Worker libère les requêtes en attente dès qu’il constate la perte ou le remplacement de la connexion. Le tableau de bord reprend ses lectures au retour de l’ESP32. Si une commande a été interrompue, vérifier l’état du robot avant de la renvoyer.

L’ESP32 continue à lire l’UART pendant le nettoyage d’une connexion WSS perdue. Pour une modification des paramètres, la ligne `[Pico] Reglages` donne le résultat confirmé par le Pico et le délai écoulé depuis l’envoi. Les messages `[WSS]` signalent aussi un envoi incomplet ou le code d’une fermeture reçue du relais, lorsqu’il est disponible.

## Mesures et phases

Le Pico démarre en **PROD**. Le tableau de bord et un appui long au repos permettent de basculer en **DEV**. En DEV, les mesures s’actualisent au repos et pendant la descente, avec au plus une trame de mesure toutes les 200 ms. En PROD, le résumé des mesures reste en pause, tandis que les messages d’état, les commandes, les transitions et l’enregistrement de mission continuent.

- La hauteur affichée est celle du câble au-dessus du sol. Le Pico ajoute `SENSOR_BELOW_CABLE_CM` aux mesures ultrasoniques valides avant de les filtrer. Avec le décalage livré de 23 cm, une lecture ultrasonique de 157 cm est affichée comme 180 cm. Les cibles sont saisies dans cette même référence.
- Pendant la mission, les diagnostics DEV indiquent la médiane des trois mesures, le seuil de distance, le delta signé en cm, la référence lumineuse, la marge au seuil optique, la fenêtre, la bande attendue et le compteur de confirmations.
- Les phases moteur sont armement, approche, largage et descente après fermeture. Avant la commande du moteur, le Pico vérifie trois mesures cohérentes au-dessus de la fenêtre du premier repère. Avec `ARMING_END_OFFSET_CM = 0`, la puissance d’approche s’applique dès cette validation.
- Chaque transition indique sa source. En validation duale, un secours par hauteur après la fenêtre affiche « secours ultrasons : validation optique absente ».

### Comparer les capteurs

Dans **Comparaison des capteurs**, choisir **Ultrasons** ou **Luminosité** comme capteur pilote, puis utiliser **Lancer une comparaison**. Le capteur observé est déterminé automatiquement et sa mesure reste visible en lecture seule pendant l’essai. Seul le capteur pilote déclenche l’ouverture, la fermeture et l’arrêt. Cette sélection s’applique à cet essai uniquement. Le bouton **Lancer une mission** utilise les réglages de mission habituels.

Le récapitulatif indique pour chaque repère le temps écoulé avant l’action et la détection du capteur observé. L’écart vaut **temps de détection observée − temps de l’action**. Un écart positif indique un retard du capteur observé. Une mesure ou une action absente ne donne aucun écart. Un écart absolu de 250 ms ou moins est affiché comme **quasi simultané**. La validation duale exige que les deux capteurs valident le même tour de mesure. Le récapitulatif indique si ce critère aurait été satisfait lors de l’action et quand il a été satisfait pour la première fois. Si une lecture ou une référence manque au moment de l’action, le résultat dual à cet instant est indiqué comme indéterminé. Le secours ultrasonique sous la fenêtre figure séparément. Le TSV de la mission contient le même rapport en JSON.

La commande `start` d’une comparaison envoie `comparison: "distance"` ou `comparison: "light"`. Le bouton est disponible lorsque le Pico signale qu’il prend en charge ce mode. Le compte rendu final provient du Pico et n’est pas calculé à partir du rythme de rafraîchissement de la page.

## Commandes et réglages

La case **Vérifier la hauteur avant le départ** est active par défaut. Lorsqu’elle est décochée, un départ passe directement en approche. Le Pico joue un bip bref à chaque lot de réglages accepté. Un refus ou une retransmission du même identifiant reste silencieux.

En mission ordinaire, pour chaque repère configuré en **Luminosité uniquement**, le Pico confirme le contraste sans lire l’URM09. Le tableau de bord et le relevé ne reçoivent alors aucune mesure de hauteur pour cette phase. Si le premier repère utilise ce mode, le départ ne dépend pas de la case de vérification de hauteur. En l’absence de repère optique, la limite `MAX_RUN_TIME_S` reste active.

| Commande UART | Comportement |
|---|---|
| `start` | Demande un départ. Le Pico vérifie ensuite la hauteur initiale. |
| `stop` | Arrête le moteur, commande la fermeture de la trappe et verrouille les départs. Un nouvel appui continu sur le bouton physique réarme le Pico, après 2 s par défaut. |
| `mode` | Change le mode au repos avec le champ `mode` à `dev` ou `prod`. |
| `trapdoor` | Commande la trappe au repos. Sans champ `angle`, le Pico utilise l’ouverture configurée. Le curseur ajoute 90° avant l’envoi. |
| `motor_test` | Teste le moteur au repos en Wi-Fi local. Le champ entier `power` va de 0 à 100 % PWM. |
| `mission_settings` | Applique les réglages transmis dans `settings` si le lot est valide et que le robot est au repos. |

Le formulaire regroupe les cibles, les quatre puissances PWM, les réglages d’armement, le décalage du capteur et les paramètres optiques. Pour chaque repère, on peut choisir les ultrasons seuls, la luminosité seule, le premier capteur confirmé ou la validation des deux. Le réglage optique livré est **Blanc seul**, avec un signal maximal de 15 % réglable dans le formulaire. Le menu propose aussi les deux ordres de bandes et le contraste simple historique. Les changements faits depuis le formulaire restent actifs jusqu’au redémarrage du Pico. Pour les conserver, télécharger l’export télémétrie et le copier comme `settings.toml` sur le Pico.

Le curseur **Test moteur (PWM)** se trouve près de la commande de trappe. Le relâchement du curseur ou la validation au clavier demande une impulsion de 500 ms. La coupure est pilotée par le Pico, même si le navigateur ou la liaison se déconnecte. La commande à 0 % coupe seulement le test. Un départ ou un arrêt d’urgence coupe l’impulsion en priorité. Une impulsion active ne se renouvelle pas et les nouvelles commandes motrices ne sont pas retransmises automatiquement. Les puissances de mission restent indépendantes du curseur.

## Protocole UART

Si le Pico ne confirme pas une hauteur de départ au-dessus de la fenêtre du premier repère, le tableau de bord affiche le seuil requis et la dernière mesure disponible. Le tableau de bord indique aussi le code HTTP et le message en cas d’erreur de requête.

Les diagnostics série utilisent les fins de ligne CRLF. Le tableau de bord signale le Pico hors ligne après cinq secondes sans trame valide. Les mesures en direct restent considérées comme récentes pendant deux secondes. L’ESP32 envoie un ping WSS toutes les dix secondes pour maintenir la connexion au Worker au repos.

L’ESP32 attend un objet JSON par ligne, terminé par LF. Le Pico envoie aussi des trames `status` en mode production. Sur le moniteur série, un message `[Pico]` confirme le premier JSON reconnu ou indique le nombre d’octets, d’erreurs JSON et de lignes trop longues après cinq secondes sans trame valide. Les compteurs figurent aussi dans `/data`, sous `uart`.

La page récupère son jeton de session dans le champ `boot` de `/data` avant d’envoyer des commandes. En Wi-Fi local, les requêtes HTTP vont directement à l’ESP32. Dans la variante distante, le Worker valide la méthode HTTP et transmet la requête à l’ESP32, qui répond avec les trames WSS `H`, `D` et `E`.

Les messages sont des objets JSON encodés en UTF-8 et terminés par un saut de ligne. Une commande doit tenir dans 1 024 octets avant le saut de ligne. Elle contient `type: "command"`, un `id` unique et une `action`. Exemple de demande de mode :

```json
{"type":"command","id":"station-1","action":"mode","mode":"dev"}
```

| Trame Pico → ESP | Contenu et rôle |
|---|---|
| `status` | Environ une fois par seconde lorsque la boucle est disponible. Mode, mission active, verrou d’urgence et réglages courants. |
| `telemetry` | Mesures DEV et diagnostics éventuels. Le champ historique `distance_cm` contient la hauteur du câble. |
| `mission_sample` | Mesures de mission en PROD, destinées à l’enregistrement. |
| `transition` | Numéro de repère, source du déclenchement et deltas disponibles. Le repère 0 indique la fin de l’armement motorisé. |
| `mission` | Événement `start` avec les paramètres utilisés ou `end` avec le résultat. |
| `ack` | Identifiant, action, acceptation ou refus, détail et état du robot. Une demande de départ acceptée reste soumise au contrôle initial de hauteur. |

L’ESP peut renvoyer une commande avec le même identifiant s’il attend sa réponse. Le Pico renvoie alors l’accusé mémorisé pour les identifiants encore présents dans son cache. Quand plusieurs trames arrivent dans le même lot, une commande d’arrêt est traitée avant les autres.

## Journal et relevé de mission

Le journal affiche les 200 derniers messages par défaut, y compris les seuils et deltas disponibles. Le menu **Lignes affichées** permet de choisir 50, 100, 200, 500 ou **Infini**. L’ESP32 conserve les 200 derniers messages. Un onglet peut afficher davantage de lignes en gardant les messages reçus pendant son ouverture. Recharger la page, redémarrer l’ESP32 ou effacer le journal réinitialise cet historique local. Le **Défilement automatique** rejoint les derniers messages et le bouton **Exporter en TXT** exporte les lignes affichées en texte et en JSON.

L’ESP32 collecte jusqu’à **2 048 lignes** en RAM pendant chaque mission en DEV ou PROD. En Wi-Fi local, il archive le TSV en mémoire flash à la fin de la mission. La liste présente les **cinq dernières missions**, de la plus récente à la plus ancienne. Une fois le nouveau fichier écrit et vérifié, l’ESP32 supprime le plus ancien. Le bouton de dernière mission reste utilisable au repos, y compris si l’archivage échoue.

Le nom du fichier contient l’heure de départ en UTC et un numéro de mission. La liste convertit l’heure dans le fuseau du navigateur. Le tableau de bord transmet son horloge à l’ESP32 sans connexion Internet. Une mission sans heure disponible reçoit un nom `sans-date`. L’ordre repose sur le numéro de mission et reste cohérent si l’horloge change. Le stockage est initialisé automatiquement sur une partition vierge. Un échec de stockage s’affiche dans le tableau de bord.

Près du bouton **Appliquer les réglages**, **Exporter pour Télémétrie** et **Exporter pour Classic** téléchargent chacun un `settings.toml` destiné à la version indiquée. L’export utilise le fichier du Pico et ses réglages de mission actuellement appliqués. La version Classic conserve les broches et les paramètres communs et retire les options propres à la télémétrie. Le Pico doit disposer de la version de `telemetry.py` qui gère ces demandes. L’export se fait au repos et laisse le fichier du Pico en place.

Pour la logique de décision et le diagnostic des tests, voir [Intelligence embarquée](intelligence.md).
