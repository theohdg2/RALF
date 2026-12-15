# R.A.L.F. — Robot autonome de largage forestier

R.A.L.F. descend le long d’un câble incliné. Trois repères matérialisent l’ouverture de la trappe, sa fermeture et l’arrêt du moteur. Dans le sens de la descente, chacun mesure **6 cm le long du câble**, avec **3 cm de noir suivis de 3 cm de blanc**.

- **Matériel :** Raspberry Pi Pico H + WuKong 2040, moteur CC, servo de trappe, capteur ultrasonique DFRobot URM09, capteur analogique de luminosité, bouton, NeoPixels et buzzer.
- **Logiciel embarqué :** CircuitPython. `code.py` démarre le robot et `intelligence.py` gère les trois phases de déplacement.

## Fonctionnement

| Étape | Repère | Trappe | Commande moteur |
|---|---|---|---|
| Approche | Avant le 1er repère | Fermée | `MOTOR_POWER_BEFORE_RELEASE` |
| Début du largage | 1er repère | Ouverture | `MOTOR_POWER_DURING_RELEASE` |
| Fin du largage | 2e repère | Fermeture | `MOTOR_POWER_AFTER_RELEASE` |
| Fin du parcours | 3e repère | Fermée | Arrêt à 0 % |

Au deuxième repère, le robot ferme la trappe et poursuit sa descente jusqu’au troisième repère ou à la hauteur d’arrêt programmée.

Dans la fenêtre de chaque repère, le robot exige la confirmation de la **bande blanche** et le seuil ultrasonique au même tour. Le noir n’est plus nécessaire à la confirmation. Après une validation optique, le signal doit remonter de cinq points au-dessus du seuil du blanc pour réarmer cette détection. Sous la fenêtre optique, le seuil ultrasonique peut déclencher le secours.

### Départ

La LED bleue indique que le robot attend. Appuie sur le bouton pour lancer directement la descente à la puissance d’approche. Le port série affiche les mesures au repos et la cause des transitions pendant la mission.

## Installation

1. Installer une version de CircuitPython compatible avec le Pico H et la carte WuKong 2040.
2. Placer `code.py`, `intelligence.py`, `settings.py`, `settings.toml`, `utils.py`, `servo.py` et `available_musics.py` à la racine du volume `CIRCUITPY`.
3. Copier les bibliothèques de `lib/`, notamment `wumons`, `wumons_i2c`, `adafruit_motor`, ainsi que les dépendances Adafruit nécessaires (`adafruit_bus_device`, `adafruit_pixelbuf`, etc.).
4. Modifier les hauteurs, les trois puissances moteur et les paramètres optiques dans `settings.toml`, puis démarrer avec le bouton connecté sur GP28.

Sous Windows, `migration.bat` copie les fichiers vers `D:\`. Le script vérifie que le lecteur est accessible et que les fichiers sources sont disponibles. Les bibliothèques de `lib/` sont à copier lors de l’installation initiale.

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
MOTOR_POWER_BEFORE_RELEASE = 100
MOTOR_POWER_DURING_RELEASE = 100
MOTOR_POWER_AFTER_RELEASE = 100
```

Les valeurs autorisées sont **strictement supérieures à 0 et inférieures ou égales à 100**. Il s'agit de commandes PWM en pourcentage, **pas de vitesses physiques** ; 0 % ne garantit pas un freinage mécanique du robot sur un câble incliné.

### Positions et détection

Les hauteurs saisies sont celles du câble au-dessus du sol. Le capteur est placé `SENSOR_BELOW_CABLE_CM` plus bas (16 cm dans la configuration livrée). Le Pico ajoute ce décalage à chaque lecture valide avant le filtrage, au repos comme en mission. Par exemple, une lecture de 164 cm devient une hauteur de câble de 180 cm. La console utilise cette référence. Le décalage se règle dans `settings.toml`.

Le signal LDR affiché au repos et en mission vaut `get_value() × 100 / 65535`. Le noir donne une valeur haute et le blanc ou l’acier une valeur basse.

| Réglage | Valeur livrée | Rôle |
|---|---:|---|
| `START_PROPAGATION_HEIGHT` | 185 cm | Premier scotch, ouverture |
| `END_PROPAGATION_HEIGHT` | 165 cm | Deuxième scotch, fermeture |
| `STOP_PROPAGATION_HEIGHT` | 145 cm | Troisième repère et hauteur d'arrêt |
| `SECURITY_LEEWAY` | 1 cm | Secours ultrasonique sous les deux premiers repères |
| `BRIGHTNESS_WHITE_MAX_PERCENT` | 15 % | Valeur maximale du signal pour retenir le blanc, réglable de 0 à 95 % |
| `DISTANCE_SAMPLES` | 3 | Médiane ultrasonique, taille imposée par l'algorithme |
| `MAX_INVALID_READINGS` | 8 | Nombre de rejets successifs avant arrêt |
| `MAX_HEIGHT_CHANGE_CM_PER_READING` | 10 cm | Seuil initial de cohérence |
| `MAX_MEDIAN_JUMP_CM` | 20 cm | Plafond absolu des sauts de médiane |
| `BRIGHTNESS_CONFIRM_SAMPLES` | 2 | Lectures consécutives pour confirmer le blanc et pour réarmer |
| `BRIGHTNESS_DETECTION_WINDOW` | 1 cm | Demi-largeur optique des deux premiers repères |
| `STOP_BRIGHTNESS_DETECTION_WINDOW` | 2 cm | Demi-largeur optique du dernier repère |
| `TRAPDOOR_OPEN_ANGLE` | 135° | Angle d'ouverture de la trappe |
| `SENSOR_READ_INTERVAL_S` | 0,005 s | Pause demandée. Plafond théorique de 200 lectures/s avant le temps de lecture et de traitement |
| `MAX_RUN_TIME_S` | 300 s | Limite temporelle globale de mission |

L’ordre obligatoire est `0 < STOP_PROPAGATION_HEIGHT < END_PROPAGATION_HEIGHT < START_PROPAGATION_HEIGHT <= 320`. Les trois zones de détection lumineuse ne doivent pas se chevaucher. Si les clés sont absentes, `settings.py` utilise les mêmes hauteurs par défaut et une durée maximale de 120 s.

`settings.py` lit les valeurs de `settings.toml` avec `supervisor.get_setting()`. La logique de validation est dans `Intelligence._configuration_error()`.

## Tests sur ordinateur (Python)

Le dossier `tests/` couvre `intelligence.py` et la configuration matérielle au moyen de doublures. Il n'exige ni carte Pico ni bibliothèques matérielles pour ces tests. **Python 3.11 ou plus récent** est requis (`tomllib`).

Depuis la **racine du projet**, dans le dossier contenant `intelligence.py`, `settings.toml` et `tests/` :

```bash
python -m unittest discover -s tests -v
```

Sous Windows, si `python` ne fonctionne pas :

```powershell
py -m unittest discover -s tests -v
```

Les 33 tests couvrent notamment la détection optique, les arrêts de sécurité et la calibration du servo.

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
tests/                      Tests unitaires (Python sur PC)
docs/intelligence.md        Description détaillée des trois phases
```
