# R.A.L.F. — Robot autonome de largage forestier

R.A.L.F. descend le long d’un câble incliné. Trois repères matérialisent l’ouverture de la trappe, sa fermeture et l’arrêt du moteur. Dans le sens de la descente, chacun mesure **6 cm le long du câble**, avec **3 cm de blanc suivis de 3 cm de noir**.

- **Matériel :** Raspberry Pi Pico H + WuKong 2040, moteur CC, servo de trappe, capteur ultrasonique DFRobot URM09, capteur analogique de luminosité, bouton, NeoPixels et buzzer.
- **Logiciel embarqué :** CircuitPython. `code.py` démarre le robot et `intelligence.py` gère les trois phases de déplacement.

## Fonctionnement

| Étape | Repère | Trappe | Commande moteur |
|---|---|---|---|
| Approche et calibration | Avant le 1er repère | Fermée | `MOTOR_POWER_BEFORE_RELEASE` |
| Début du largage | 1er repère | Ouverture | `MOTOR_POWER_DURING_RELEASE` |
| Fin du largage | 2e repère | Fermeture | `MOTOR_POWER_AFTER_RELEASE` |
| Fin du parcours | 3e repère | Fermée | Arrêt à 0 % |

Au deuxième repère, le robot ferme la trappe et poursuit sa descente jusqu’au troisième repère ou à la hauteur d’arrêt programmée.

Aux deux premiers repères, le programme cherche une baisse de luminosité. Au troisième, `CONTRAST_OR_DISTANCE` accepte une hausse ou une baisse près de la cible. `DISTANCE_ONLY` utilise uniquement la hauteur pour l’arrêt. Le capteur mesure la luminosité et le programme traite ces variations sans exiger la succession des deux bandes. Le fonctionnement optique doit être validé sur le scotch réel.

## Installation

1. Installer une version de CircuitPython compatible avec le Pico H et la carte WuKong 2040.
2. Placer `code.py`, `intelligence.py`, `settings.py`, `settings.toml`, `utils.py`, `servo.py` et `available_musics.py` à la racine du volume `CIRCUITPY`.
3. Copier les bibliothèques de `lib/`, notamment `wumons`, `wumons_i2c`, `adafruit_motor`, ainsi que les dépendances Adafruit nécessaires (`adafruit_bus_device`, `adafruit_pixelbuf`, etc.).
4. Modifier les hauteurs, les trois puissances moteur et les paramètres optiques dans `settings.toml`, puis démarrer avec le bouton connecté sur GP28.

Sous Windows, `migration.bat` copie les fichiers vers `D:\`. Vérifier que cette lettre correspond au volume `CIRCUITPY` avant de lancer le script.

### Brochage

| Élément | Connexion |
|---|---|
| Moteur CC (`MOTOR_PORT = "M2"`) | GP10, GP11 |
| Servo trappe (`TRAPDOOR_GP`) | GP1 |
| Bouton de départ (`START_BUTTON_GP`) | GP28 |
| Luminosité analogique (`BRIGHTNESS_SENSOR_GP`) | GP26 |
| URM09 en I²C | GP17 (SCL), GP16 (SDA), adresse `0x11` |
| NeoPixels | GP22 |
| Buzzer | GP9 |

## Réglages dans `settings.toml`

Les autres ports moteur sont M1 (GP20/GP21), M3 (GP14/GP15) et M4 (GP12/GP13).

Au démarrage, le signal PWM de la trappe reste à zéro jusqu’à la première commande de fermeture à 90°.

### Les trois puissances indépendantes

```toml
MOTOR_POWER_BEFORE_RELEASE = 100
MOTOR_POWER_DURING_RELEASE = 100
MOTOR_POWER_AFTER_RELEASE = 100
```

Les valeurs autorisées sont **strictement supérieures à 0 et inférieures ou égales à 100**. Il s'agit de commandes PWM en pourcentage, **pas de vitesses physiques** ; 0 % ne garantit pas un freinage mécanique du robot sur un câble incliné.

### Positions et détection

| Réglage | Valeur livrée | Rôle |
|---|---:|---|
| `START_PROPAGATION_HEIGHT` | 50 cm | Premier scotch, ouverture |
| `END_PROPAGATION_HEIGHT` | 40 cm | Deuxième scotch, fermeture |
| `STOP_PROPAGATION_HEIGHT` | 30 cm | Troisième repère et hauteur d'arrêt |
| `SECURITY_LEEWAY` | 1 cm | Secours ultrasonique sous les deux premiers repères |
| `BRIGHTNESS_DROP_DETECTION` | 30 % | Baisse lumineuse requise aux deux premiers repères |
| `STOP_DETECTION_MODE` | `"CONTRAST_OR_DISTANCE"` | Contraste ou distance, ou `"DISTANCE_ONLY"` |
| `STOP_BRIGHTNESS_CHANGE_PERCENT` | 20 % | Variation lumineuse relative du troisième repère |
| `DISTANCE_SAMPLES` | 3 | Médiane ultrasonique, taille imposée par l'algorithme |
| `MAX_INVALID_READINGS` | 8 | Nombre de rejets successifs avant arrêt |
| `MAX_HEIGHT_CHANGE_CM_PER_READING` | 2 cm | Seuil initial de cohérence |
| `MAX_MEDIAN_JUMP_CM` | 4 cm | Plafond absolu des sauts de médiane |
| `BRIGHTNESS_SAMPLES` | 20 | Historique de calibration optique |
| `MIN_BRIGHTNESS_SAMPLES` | 5 | Minimum pour figer la référence |
| `BRIGHTNESS_CONFIRM_SAMPLES` | 2 | Lectures consécutives pour confirmer un contraste |
| `BRIGHTNESS_DETECTION_WINDOW` | 1 cm | Demi-largeur de la zone de détection optique |
| `TRAPDOOR_OPEN_ANGLE` | 135° | Angle d'ouverture de la trappe |
| `SENSOR_READ_INTERVAL_S` | 0,05 s | Pause demandée entre lectures |
| `MAX_RUN_TIME_S` | 300 s | Limite temporelle globale de mission |

**Ordre obligatoire :** `0 < STOP_PROPAGATION_HEIGHT < END_PROPAGATION_HEIGHT < START_PROPAGATION_HEIGHT <= 320`. Les trois zones de détection lumineuse ne doivent pas se chevaucher. Les hauteurs livrées sont provisoires. Si les clés sont absentes, `settings.py` utilise 20, 10 et 5 cm, ainsi qu’une limite de 120 s.

`settings.py` lit les valeurs de `settings.toml` avec `supervisor.get_setting()`. La logique de validation est dans `Intelligence.test_values()`.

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

La suite compte 20 tests et signale quatre échecs d’assertion et cinq erreurs. Voir [le diagnostic des tests](docs/intelligence.md#5-tester-sans-le-robot).

## Simulations à trois repères

Le fichier **`simulation.py` exécute la classe réelle `Intelligence`** de `intelligence.py`,
avec un faux capteur ultrasonique, un faux capteur lumineux, un moteur et une horloge simulés.
Il ne reproduit donc pas manuellement une deuxième version de l'algorithme.

Le simulateur prévoit un CSV par campagne, avec une ligne par seed, et un fichier `*.summary.json`. La collecte des hauteurs d’action présente une erreur qui peut interrompre l’exécution avant l’écriture de ces fichiers. Voir [l’état du simulateur et les campagnes archivées](docs/simulations.md).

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
