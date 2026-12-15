# R.A.L.F. — Robot autonome de largage forestier

R.A.L.F. descend le long d’un câble incliné. Trois repères matérialisent l’ouverture de la trappe, sa fermeture et l’arrêt du moteur. Par défaut, chaque repère est une bande blanche détectée sur le câble.

- **Matériel :** Raspberry Pi Pico H + WuKong 2040, moteur CC, servo de trappe, capteur ultrasonique DFRobot URM09, capteur analogique de luminosité, bouton, NeoPixels et buzzer.
- **Logiciel embarqué :** CircuitPython. `code.py` démarre le robot et `intelligence.py` gère les trois phases de déplacement.

## Fonctionnement

| Étape | Repère | Trappe | Commande moteur |
|---|---|---|---|
| Armement après validation du départ | Jusqu’à la hauteur de fin d’armement | Fermée | `MOTOR_POWER_ARMING` |
| Approche | Avant le 1er repère | Fermée | `MOTOR_POWER_BEFORE_RELEASE` |
| Début du largage | 1er repère | Ouverture | `MOTOR_POWER_DURING_RELEASE` |
| Fin du largage | 2e repère | Fermeture | `MOTOR_POWER_AFTER_RELEASE` |
| Fin du parcours | 3e repère | Fermée | Arrêt à 0 % |

Au deuxième repère, le robot ferme la trappe et poursuit sa descente jusqu’au troisième repère ou à la hauteur d’arrêt programmée.

Le mode optique **Blanc seul** (`TAPE_ORDER = "white_only"`) confirme une bande claire lorsque deux lectures consécutives du LDR sont inférieures ou égales à 15 % de sa plage. Le seuil et le nombre de lectures sont réglables dans le tableau de bord. Pour les parcours équipés de deux bandes, le tableau de bord propose aussi **Noir puis blanc** et **Blanc puis noir**. Le contraste simple historique reste disponible. La source de déclenchement est réglable pour chaque repère.

Le signal LDR affiché au repos et en mission vaut `get_value() × 100 / 65535`. Le mode blanc seul s’appuie sur un signal bas sur le repère blanc et un signal plus élevé sur le câble nu.

### Mode développement

Au repos, maintiens le bouton de démarrage environ 2 s pour basculer entre développement et production. La bascule se produit dès que le délai est atteint. Relâche ensuite le bouton avant un nouvel appui. La durée se règle avec `DEVELOPMENT_MODE_HOLD_S`. La LED d’attente est cyan en développement et bleue en production. Le buzzer joue `BT_CONNECTED` en entrant en développement et `BT_DISCONNECTED` en revenant en production. Un appui court demande le départ au relâchement. Le moteur attend trois mesures ultrasoniques cohérentes au-dessus de la fenêtre du premier repère. Si elles ne sont pas confirmées sous `START_VALIDATION_TIMEOUT_S` (1 s), le robot revient en attente.

En développement, le port série affiche la luminosité et la hauteur pendant la mission jusqu’à huit fois par seconde, à partir des lectures déjà utilisées par le robot. Chaque ligne donne le repère en cours, la hauteur du câble et sa médiane sur trois lectures, le seuil de secours, leur écart, la fenêtre optique, la luminosité de référence et la marge par rapport au seuil optique. Une marge optique positive indique que le contraste est suffisant. La fenêtre et le nombre de confirmations restent nécessaires. Les couleurs de phase et le rouge d’erreur restent prioritaires. À la fin d’une mission réussie, le mode sélectionné reste actif.

Lors de chaque transition de mission, le port série indique si le seuil ultrasonique, la luminosité ou les deux ont déclenché l’action.

### Télémétrie et commandes UART

Par défaut, l’ESP32 crée le réseau Wi-Fi **RALF** et sert le tableau de bord à `http://192.168.4.1`. Le téléphone ou l’ordinateur se connecte directement à ce réseau. La variante PlatformIO `esp32-s3-relay` permet l’accès distant via eduroam et le relais Cloudflare. Voir la [documentation de la télémétrie](docs/telemetry.md) pour le câblage, la connexion et les exports.

Le moniteur série à 115200 bauds affiche l’état du réseau et de l’UART. Avec la variante distante, il affiche aussi les délais d’obtention de l’IP, de synchronisation de l’heure et de connexion WSS.

Les commandes de mission sont placées juste sous le résumé, avant les déclenchements et les paramètres de mission. Le journal propose le défilement automatique et un choix de 50, 100, 200 (par défaut), 500 lignes ou toutes les lignes reçues depuis l’ouverture de l’onglet.

Le bloc **Comparaison des capteurs** lance une mission d’essai avec un seul capteur pilote, ultrasons ou luminosité. L’autre reste en observation. Le récapitulatif compare les instants de détection des trois repères et indique si la validation des deux capteurs aurait accepté l’action à cet instant. Ce choix s’applique uniquement à la mission lancée depuis ce bloc.

En développement, le Pico envoie des trames JSON avec la hauteur, la luminosité, la phase et l’état de la trappe, au plus cinq fois par seconde. Relier GP0 (TX) à ESP RX44, GP1 (RX) à ESP TX43 et les masses. La liaison fonctionne à 115200 bauds et les broches sont réglables dans `settings.toml`.

Le Pico publie son état de liaison environ une fois par seconde dans les deux modes. Le tableau de bord peut ainsi détecter le Pico en production avant de demander le passage en développement. Le Pico écoute aussi en production. Le dossier `telemetry_esp32/` se compile séparément avec PlatformIO et reste sur le PC pendant une migration du Pico. Une trame JSON par ligne (1 024 octets maximum pour une commande) avec `type: "command"`, un `id` unique et une `action` permet de demander `start`, `mode` (champ `mode` à `dev` ou `prod`) ou `stop`. La réponse `ack` reprend l’identifiant et indique si la commande a été acceptée. Une mission active bloque le changement de mode. Un arrêt distant coupe le moteur, ferme la trappe et verrouille les départs jusqu’à un appui physique de deux secondes. L’interface indique en haut si les mesures sont actualisées en DEV ou en pause en PROD. `code_demo.py` permet de tester le dialogue avec des états fictifs.

Au repos, le tableau de bord peut commander la trappe. Le bouton utilise `TRAPDOOR_OPEN_ANGLE`. Le curseur affiche 0–90° et transmet l’angle du servo après ajout de 90°. Pendant le glissement, le tableau de bord conserve la dernière consigne en attendant la confirmation précédente. Le Pico refuse la commande pendant une mission ou un arrêt d’urgence et ferme la trappe avant le départ.

En Wi-Fi local, le curseur **Test moteur (PWM)** envoie une impulsion de 500 ms au repos lorsque la valeur est validée. La valeur 0 % coupe le test. Le Pico assure la coupure même si la page se déconnecte. Ce test n’enregistre aucune puissance dans les réglages de mission.

Sous le résumé, le formulaire des paramètres de mission permet de régler les hauteurs d’ouverture, de fermeture et d’arrêt et les trois puissances PWM. Le Pico charge les valeurs affichées via la trame d’état et valide le lot au repos. Chaque repère peut utiliser les ultrasons, la luminosité ou les deux. Avec « Les deux (premier seuil) », le premier seuil confirmé déclenche la phase. « Validation des deux » exige que les ultrasons et la luminosité confirment le repère au même tour. Si le robot descend sous la fenêtre sans validation optique, la médiane doit aussi avoir atteint le seuil ultrasonique de la phase pour que le secours déclenche l’action. La télémétrie indique alors « secours ultrasons : validation optique absente ». En mode `light`, le Pico ignore les ultrasons pendant la phase et cherche le contraste sur tout le trajet. Le premier repère en mode `light` désactive aussi la vérification de hauteur avant le départ. Les fenêtres, les seuils et le nombre de confirmations se règlent depuis le formulaire. Le tableau de bord affiche la cause de chaque transition dans les deux modes et les deltas de mesure en développement. Le journal et son export TXT reprennent les mêmes seuils, deltas et confirmations pour chaque trame de diagnostic. Les modifications restent en mémoire jusqu’au redémarrage du Pico. Pour rendre une valeur permanente, modifier `settings.toml`.

### Armement et enregistrement des missions

La case **Vérifier la hauteur avant le départ** est cochée par défaut. Décochée, elle fait passer directement en approche à la demande de départ. Le filtrage des mesures et les arrêts de sécurité restent actifs pendant la mission. Le Pico émet un bip court lorsqu’il accepte les réglages envoyés par le tableau de bord. Pour choisir le comportement au redémarrage, utiliser `START_HEIGHT_CHECK = 1` ou `0` dans `settings.toml`.

Par défaut, `ARMING_END_OFFSET_CM = 0`. Dès que trois mesures valides et cohérentes confirment que le robot est au-dessus de la fenêtre du premier repère, il passe en approche avec `MOTOR_POWER_BEFORE_RELEASE`. Un décalage positif réactive la descente à `MOTOR_POWER_ARMING` jusqu’à la hauteur du premier repère augmentée de ce décalage. Le formulaire permet de régler ces deux valeurs et le délai de validation initial.

L’ESP32 enregistre jusqu’à 2 048 lignes par mission, en DEV comme en PROD. En Wi-Fi local, les cinq dernières missions restent disponibles après redémarrage sous forme de TSV, de la plus récente à la plus ancienne. Chaque fichier indique les mesures, les transitions, le résultat, les paramètres de départ et les éventuelles lignes excédentaires.

Le tableau de bord peut aussi exporter un `settings.toml` pour Télémétrie ou pour Classic. Il utilise les réglages appliqués et les autres paramètres lus sur le Pico.

## Installation

1. Installer une version de CircuitPython compatible avec le Pico H et la carte WuKong 2040.
2. Placer `code.py`, `intelligence.py`, `telemetry.py`, `settings.py`, `settings.toml`, `utils.py`, `servo.py` et `available_musics.py` à la racine du volume `CIRCUITPY`.
3. Copier les bibliothèques de `lib/`, notamment `wumons`, `wumons_i2c`, `adafruit_motor`, ainsi que les dépendances Adafruit nécessaires (`adafruit_bus_device`, `adafruit_pixelbuf`, etc.).
4. Modifier les hauteurs, les trois puissances moteur et les paramètres optiques dans `settings.toml`, puis démarrer avec le bouton connecté sur GP28.

Sous Windows, `migration.bat` copie les fichiers vers `D:\`. Vérifier que ce lecteur correspond au volume `CIRCUITPY` ou adapter la destination du script. Les bibliothèques de `lib/` sont à copier lors de l’installation initiale. Pour les essais UART sur banc, sauvegarder le programme de mission et copier `code_demo.py` sous le nom `code.py` sur le Pico.

Suivre ensuite le [guide de télémétrie](docs/telemetry.md#câblage-et-installation) pour câbler et flasher l’ESP32-S3, puis accéder au tableau de bord par Wi-Fi.

### Brochage

| Élément | Connexion |
|---|---|
| Moteur CC (`MOTOR_PORT = "M2"`) | GP10, GP11 |
| Servo trappe (`TRAPDOOR_GP`) | GP3 |
| Bouton de départ (`START_BUTTON_GP`) | GP28 |
| Luminosité analogique (`BRIGHTNESS_SENSOR_GP`) | GP26 |
| URM09 en I²C | GP17 (SCL), GP16 (SDA), adresse `0x11` |
| NeoPixels | GP22 |
| Buzzer | GP9 |

## Réglages dans `settings.toml`

Les autres ports moteur sont M1 (GP20/GP21), M3 (GP14/GP15) et M4 (GP12/GP13).

Au démarrage, le signal PWM de la trappe reste à zéro jusqu’à la première commande de fermeture à 90°.

### Les puissances indépendantes

```toml
MOTOR_POWER_ARMING = 40
MOTOR_POWER_BEFORE_RELEASE = 100
MOTOR_POWER_DURING_RELEASE = 100
MOTOR_POWER_AFTER_RELEASE = 100
```

Les puissances de mission sont comprises entre **plus de 0 et 100 %**, et 0 % correspond à l’arrêt. Ce pourcentage représente une commande PWM. Pour la descente, le Pico applique le signe négatif au pilote moteur. Une consigne de 100 % donne donc `-100` au pilote. L’arrêt à 0 % ne garantit pas un freinage mécanique sur un câble incliné.

### Positions et détection

Les hauteurs saisies sont celles du câble au-dessus du sol. Le capteur est placé `SENSOR_BELOW_CABLE_CM` plus bas (23 cm dans la configuration livrée). Le Pico ajoute ce décalage à chaque lecture valide avant le filtrage, au repos comme en mission. Par exemple, une lecture de 157 cm devient une hauteur de câble de 180 cm. La console, le tableau de bord et le TSV utilisent cette même référence. Le décalage est réglable depuis l’ESP et les cibles saisies gardent leur valeur.

| Réglage | Valeur livrée | Rôle |
|---|---:|---|
| `START_PROPAGATION_HEIGHT` | 185 cm | Premier scotch, ouverture |
| `END_PROPAGATION_HEIGHT` | 165 cm | Deuxième scotch, fermeture |
| `STOP_PROPAGATION_HEIGHT` | 145 cm | Troisième repère et hauteur d'arrêt |
| `SECURITY_LEEWAY` | 1 cm | Secours ultrasonique sous les deux premiers repères |
| `BRIGHTNESS_WHITE_MAX_PERCENT` | 15 % | Signal maximal du blanc seul |
| `BRIGHTNESS_DROP_DETECTION` | 30 % | Baisse du signal utilisée avec les séquences à deux bandes |
| `START_TRIGGER_MODE`, `END_TRIGGER_MODE`, `STOP_TRIGGER_MODE` | `"both"` | Source de chaque repère, `distance`, `light`, `both` ou `dual` |
| `STOP_DETECTION_MODE` | `"CONTRAST_OR_DISTANCE"` | Réglage historique utilisé si `STOP_TRIGGER_MODE` est absent |
| `STOP_BRIGHTNESS_CHANGE_PERCENT` | 20 % | Variation relative à l’arrêt pour le mode historique |
| `DISTANCE_SAMPLES` | 3 | Médiane ultrasonique, taille imposée par l'algorithme |
| `MAX_INVALID_READINGS` | 8 | Nombre de rejets successifs avant arrêt |
| `MAX_HEIGHT_CHANGE_CM_PER_READING` | 10 cm | Seuil initial de cohérence |
| `MAX_MEDIAN_JUMP_CM` | 20 cm | Plafond absolu des sauts de médiane |
| `BRIGHTNESS_SAMPLES` | 20 | Historique de calibration optique |
| `MIN_BRIGHTNESS_SAMPLES` | 5 | Minimum pour figer la référence |
| `BRIGHTNESS_CONFIRM_SAMPLES` | 2 | Lectures consécutives pour confirmer et quitter un repère blanc |
| `BRIGHTNESS_DETECTION_WINDOW` | 1 cm | Demi-largeur optique des deux premiers repères |
| `STOP_BRIGHTNESS_DETECTION_WINDOW` | 2 cm | Demi-largeur optique du dernier repère |
| `TRAPDOOR_OPEN_ANGLE` | 135° | Angle d'ouverture de la trappe |
| `SENSOR_READ_INTERVAL_S` | 0,005 s | Pause demandée. Plafond théorique de 200 lectures/s avant le temps de lecture et de traitement |
| `MAX_RUN_TIME_S` | 300 s | Limite temporelle globale de mission |

L’ordre requis est `0 < STOP_PROPAGATION_HEIGHT < END_PROPAGATION_HEIGHT < START_PROPAGATION_HEIGHT <= 320`. Les trois zones de détection lumineuse ne doivent pas se chevaucher. Si les clés de hauteur sont absentes, `settings.py` utilise les mêmes cibles que le TOML livré, soit 185, 165 et 145 cm. La limite de durée de repli est de 120 s.

`settings.py` lit les valeurs de `settings.toml` avec `supervisor.get_setting()`. La logique de validation est dans `Intelligence._configuration_error()`.

## Tests sur ordinateur (Python)

Le dossier `tests/` couvre `intelligence.py`, la configuration matérielle et le simulateur au moyen de doubles. Il n'exige ni carte Pico ni bibliothèques matérielles pour ces tests. **Python 3.11 ou plus récent** est requis (`tomllib`).

Depuis la **racine du projet**, dans le dossier contenant `intelligence.py`, `settings.toml` et `tests/` :

```bash
python -m unittest discover -s tests -v
```

Sous Windows, si `python` ne fonctionne pas :

```powershell
py -m unittest discover -s tests -v
```

Les tests couvrent notamment la détection optique, les commandes UART, la calibration du servo et la reproductibilité du simulateur.

## Simulations à trois repères

Le fichier **`simulation.py` exécute la classe réelle `Intelligence`** de `intelligence.py`,
avec un faux capteur ultrasonique, un faux capteur lumineux, un moteur et une horloge simulés.
Il ne reproduit donc pas manuellement une deuxième version de l'algorithme.

Le simulateur produit un CSV par campagne et un bilan JSON. Voir [les campagnes archivées](docs/simulations.md).

### Paramètres du simulateur

| Option | Valeur par défaut | Rôle |
|---|---:|---|
| `--profile standard` ou `--profile stress` | `standard` | Niveau de bruit et de fausses lectures |
| `--count` | 1 000 | Nombre de descentes |
| `--seed` | 0 | Première seed, rejouable à l'identique |
| `--speed` | 2,0 cm/s | Vitesse **supposée** à 100 % de PWM |
| `--marker-half-width` | 0,6 cm | Demi-largeur simulée des scotchs |
| `--final-marker bright/dark/none` | `bright` | Contraste du dernier repère ou absence de scotch |
| `--initial-height` | 255 cm | Hauteur de départ simulée |
| `--settings` | `settings.toml` avec cibles simulées à 185, 165 et 140 cm | Un chemin explicite conserve les hauteurs du TOML fourni |
| `--output` | `results/...csv` | Emplacement du journal des essais |
| `--show-failures` | 5 | Nombre maximal de seeds non conformes affichées |
| `--verbose` | désactivé | Actions et hauteurs détaillées, pour 1 seed de préférence |

Le simulateur applique les puissances de `settings.toml` à sa vitesse de déplacement **supposée proportionnelle au PWM**.
Le modèle suppose un arrêt instantané et représente chaque repère par un seul ruban, avec un ruban clair par défaut au troisième. Le parcours physique comporte deux bandes par repère.

Les statistiques de 200 000 descentes conservées dans [docs/simulations.md](docs/simulations.md)
concernent **l'ancien simulateur à deux repères** et ne sont pas comparables directement à ces campagnes.


## Sécurité et limites

Si la validation de la mission échoue, le port série indique le premier réglage invalide, sa valeur et la règle attendue. Pour une incohérence entre réglages, le message indique les paramètres concernés et leurs valeurs.

Après un arrêt en erreur (LED rouge), relâcher le bouton de démarrage, puis le maintenir environ 2 s (réglage `ERROR_RESET_HOLD_S`). La réinitialisation commence dès que le seuil est atteint. Relâcher le bouton avant de lancer une mission par un nouvel appui. Le port série affiche les trois derniers couples hauteur/luminosité disponibles. En cas de saut incohérent, il affiche aussi la variation relative à la dernière médiane valide, les deux médianes et le seuil en cm.

Pendant la mission, les LED d’état sont jaunes avant le largage, violettes pendant le largage et blanches après la fermeture de la trappe.

- L'initialisation échoue si l'URM09 ne répond pas ; une configuration invalide empêche le départ.
- Un dépassement de `MAX_RUN_TIME_S`, trop de mesures incohérentes ou une exception interrompt la mission.
- Le programme ordonne un arrêt moteur et une fermeture de la trappe dans son bloc `finally`. Cela n'assure pas le freinage mécanique si le robot descend librement.
- Le filtrage ultrasonique comprend un saut plafonné par `MAX_MEDIAN_JUMP_CM`, à vérifier en fonction de la vitesse réelle.
- Les mesures lumineuses doivent être calibrées avec la distance capteur–câble et l'éclairage effectifs.

## Fichiers

```text
code.py                     Point d'entrée CircuitPython
intelligence.py             Détection et actions des trois repères
settings.py                 Paramètres et périphériques matériels
settings.toml               Configuration réglable
utils.py                    Commandes moteur, capteurs, LED, musique
servo.py                    Adaptation du servo de trappe
available_musics.py         Mélodies du buzzer
lib/wumons/motor.py         Pilote PWM du moteur
simulation.py               Campagnes à trois repères sur la vraie Intelligence (Python PC)
tests/                      Tests unitaires (Python sur PC)
docs/intelligence.md        Description détaillée des trois phases
docs/simulations.md         Résultats historiques et limites de validité
```
