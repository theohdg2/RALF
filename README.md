# R.A.L.F. — Robot autonome de largage forestier

R.A.L.F. descend le long d’un câble incliné. Trois repères matérialisent l’ouverture de la trappe, sa fermeture et l’arrêt du moteur. Dans le sens de la descente, chacun mesure **6 cm le long du câble**, avec **3 cm de noir suivis de 3 cm de blanc**.

- **Logiciel embarqué :** CircuitPython. `code.py` démarre le robot et `intelligence.py` gère les trois phases de déplacement.

## Fonctionnement

Le premier repère sombre ouvre la trappe, le deuxième la referme et le troisième arrête le moteur. Chaque repère demande cinq lectures optiques consécutives strictement supérieures à 28 %. Entre deux bandes, cinq lectures à 23 % ou moins réarment la détection. Les cotes de 185, 165 et 145 cm servent à placer les bandes sur le parcours.

Le délai commence après le mouvement de la trappe et l’application de la puissance suivante. Pendant le délai, les capteurs continuent à être lus et les arrêts de sécurité gardent la priorité.

Appuyer sur le bouton pour lancer la mission. Relâcher le bouton avant un nouvel appui.

## Installation

1. Installer une version de CircuitPython compatible avec le Pico H et la carte WuKong 2040.
2. Placer `code.py`, `intelligence.py`, `settings.py`, `settings.toml`, `utils.py`, `servo.py` et `available_musics.py` à la racine du volume `CIRCUITPY`.
3. Copier les bibliothèques de `lib/`, notamment `wumons`, `adafruit_motor`, ainsi que les dépendances Adafruit nécessaires (`adafruit_bus_device`, `adafruit_pixelbuf`, etc.).
4. Modifier les puissances moteur et les paramètres optiques dans `settings.toml`, puis démarrer avec le bouton connecté sur GP28.

Sous Windows, `migration.bat` copie les fichiers vers `D:\`. Le script vérifie que le lecteur est accessible et que les fichiers sources sont disponibles. Les bibliothèques de `lib/` sont à copier lors de l’installation initiale.

### Brochage

| Élément | Connexion |
|---|---|
| Moteur CC (`MOTOR_PORT = "M2"`) | GP10, GP11 |
| Servo trappe (`TRAPDOOR_GP`) | GP3 |
| Bouton de départ (`START_BUTTON_GP`) | GP28 |
| Luminosité analogique (`BRIGHTNESS_SENSOR_GP`) | GP26 |
| NeoPixels | GP22 |
| Buzzer | GP9 |

## Réglages dans settings.toml

| Réglage | Valeur livrée |
| --- | --- |
| Les trois puissances moteur | 70 % PWM |
| TRAPDOOR_OPEN_ANGLE | 127,5° absolus, soit 37,5° d’ouverture |
| BRIGHTNESS_BLACK_MIN_PERCENT | 28 % |
| BRIGHTNESS_CONFIRM_SAMPLES | 5 |
| MIN_PHASE_INTERVAL_S | 1 s, 0 pour désactiver |
| SENSOR_READ_INTERVAL_S | 0,005 s |

## Vérification sur ordinateur

    python -m unittest discover -s tests -v

Voir [le contrôleur de mission](docs/intelligence.md).
