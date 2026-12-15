# R.A.L.F. — Intelligence embarquée à trois repères

Le programme embarqué `intelligence.py`, appelé depuis `code.py`, traite les repères dans l’ordre ouverture, fermeture et arrêt. Dans la configuration livrée, un seul passage sur une bande blanche suffit à confirmer chaque repère optique.

## 1. Séquence de mission

Les LED affichent du jaune au départ, du violet après l’ouverture réussie de la trappe et du blanc après sa fermeture. La fin de mission ramène les LED à l’état d’attente. Un arrêt de sécurité affiche le rouge. Au repos, le cyan indique le mode développement et le bleu la production. Le mode bascule dès que l’appui atteint le seuil configuré et reste actif après une mission réussie. Le relâchement du bouton permet un nouvel appui. Le buzzer joue `BT_CONNECTED` pour le passage en développement et `BT_DISCONNECTED` pour le retour en production. En développement, la boucle transmet les mesures déjà acquises au port série au plus toutes les 0,125 s. Le delta ultrasonique vaut médiane moins seuil et déclenche à zéro ou en dessous. La marge optique indique de combien le signal satisfait ou manque son seuil, en points de luminosité. La fenêtre et le compteur de confirmations indiquent si ce signal peut déclencher le repère.

| Phase interne | Événement attendu | Trappe | Moteur |
|---|---|---|---|
| `ARMING` | Position validée, jusqu’au seuil de fin d’armement | Fermée | `MOTOR_POWER_ARMING` |
| `BEFORE_RELEASE` | Recherche du 1er repère | Fermée | `MOTOR_POWER_BEFORE_RELEASE` |
| `DURING_RELEASE` | 1er détecté, recherche du 2e repère | Ouverte | `MOTOR_POWER_DURING_RELEASE` |
| `AFTER_RELEASE` | 2e détecté, recherche du 3e repère | Fermée | `MOTOR_POWER_AFTER_RELEASE` |
| Fin de mission | 3e repère ou hauteur d'arrêt atteinte | Fermée | `stop()` |

Le **deuxième repère ferme la trappe, mais ne stoppe pas le moteur**. L'arrêt intervient à la troisième étape. Les libellés internes `BEFORE_RELEASE`, `DURING_RELEASE` et `AFTER_RELEASE` correspondent aux trois états de `Intelligence`.

```mermaid
flowchart TD
    A[Appui sur le bouton] --> B[Descente : puissance avant largage]
    B --> C{Premier repère confirmé ou hauteur de secours atteinte ?}
    C -- Non --> B
    C -- Oui --> D[Ouvrir la trappe et passer à la puissance de largage]
    D --> E{Deuxième repère confirmé ou hauteur de secours atteinte ?}
    E -- Non --> D
    E -- Oui --> F[Fermer la trappe et passer à la puissance après largage]
    F --> G{Troisième repère ou hauteur d'arrêt atteinte ?}
    G -- Non --> F
    G -- Oui --> H[Arrêter le moteur : mission terminée]
    B -. Incident / dépassement de durée .-> S[Arrêt de sécurité]
    D -. Incident / dépassement de durée .-> S
    F -. Incident / dépassement de durée .-> S
```

La liaison UART est interrogée au repos, pendant la boucle de mission et pendant la pause de stabilisation de la trappe. Le démarrage distant est mis en attente pour garder le traitement des messages disponible pendant la mission. Le freinage dépend toujours du matériel, et la prise en compte d’une commande dépend du retour des lectures bloquantes. La télémétrie UART se limite à cinq trames par seconde en mode développement. Une commande UART est limitee a 1 024 octets par ligne. Une trame `status` sans mesures signale l’état de la liaison une fois par seconde dans les deux modes. Un arrêt distant verrouille le départ jusqu’à un appui physique continu de la durée `ERROR_RESET_HOLD_S`. Le moteur reste arrêté pendant le réarmement.

Au repos, le tableau de bord peut commander la trappe. Le bouton utilise `TRAPDOOR_OPEN_ANGLE`. Le curseur affiche 0–90° et transmet l’angle du servo après ajout de 90°. Pendant le glissement, le tableau de bord conserve la dernière consigne en attendant la confirmation précédente. Le Pico refuse la commande pendant une mission ou un arrêt d’urgence et ferme la trappe avant le départ.

Sous le résumé, le formulaire des paramètres de mission permet de régler les hauteurs d’ouverture, de fermeture et d’arrêt et les trois puissances PWM. Le Pico charge les valeurs affichées via la trame d’état et valide le lot au repos. Chaque repère peut utiliser les ultrasons, la luminosité ou les deux. Avec « Les deux (premier seuil) », le premier seuil confirmé déclenche la phase. « Validation des deux » exige que les ultrasons et la luminosité confirment le repère au même tour. Si le robot descend sous la fenêtre sans validation optique, la médiane doit aussi avoir atteint le seuil ultrasonique de la phase pour que le secours déclenche l’action. La télémétrie indique alors « secours ultrasons : validation optique absente ». En mode `light`, le Pico ignore les ultrasons pendant la phase et cherche le contraste sur tout le trajet. Le premier repère en mode `light` désactive aussi la vérification de hauteur avant le départ. Les fenêtres, les seuils et le nombre de confirmations se règlent depuis le formulaire. Le tableau de bord affiche la cause de chaque transition dans les deux modes et les deltas de mesure en développement. Les modifications restent en mémoire jusqu’au redémarrage du Pico. Pour rendre une valeur permanente, modifier `settings.toml`.

Avec `ARMING_END_OFFSET_CM = 0` par défaut, le robot applique la puissance d’approche dès la confirmation de la hauteur à l’arrêt. Un décalage positif permet d’utiliser la puissance d’armement jusqu’à la hauteur cible de début augmentée de ce décalage. Au départ confirmé, le Pico communique une copie des réglages à l’ESP, qui conserve les mesures et les transitions de la dernière mission en mémoire vive.

## 2. Détection des repères

En comparaison des capteurs, le choix du pilote s’applique aux trois repères pour la mission lancée depuis le tableau de bord. Le Pico enregistre aussi les lectures de l’autre capteur. Si la luminosité pilote, la hauteur est filtrée pour l’observation et les lectures ultrasoniques invalides ne commandent pas la mission. Si la distance pilote, les erreurs de lecture du LDR sont signalées comme des mesures indisponibles. L’arrêt demandé, la limite de durée et les protections du capteur pilote restent actifs.

Pour chaque repère, le Pico conserve l’instant de la décision réelle, le premier seuil du capteur observé et la première confirmation simultanée dans la fenêtre optique. Le secours ultrasonique sous la fenêtre figure séparément. La comparaison suit le parcours réellement effectué, y compris les détections observées après une transition, jusqu’à l’arrêt. Elle ne prédit pas la trajectoire qu’aurait suivie le robot en mode dual. Une détection absente est affichée comme non observée, notamment si l’arrêt a mis fin aux mesures.

Les hauteurs saisies sont celles du câble au-dessus du sol. Le capteur est placé `SENSOR_BELOW_CABLE_CM` plus bas (23 cm dans la configuration livrée). Le Pico ajoute ce décalage à chaque lecture valide avant le filtrage, au repos comme en mission. Par exemple, une lecture de 157 cm devient une hauteur de câble de 180 cm. La console, le tableau de bord et le TSV utilisent cette même référence. Le décalage est réglable depuis l’ESP et les cibles saisies gardent leur valeur.

Avant de commander le moteur, le Pico exige trois mesures ultrasoniques valides et consécutives au-dessus du bord supérieur de la fenêtre du premier repère. Les mesures sont espacées d’au moins 50 ms et respectent le seuil de cohérence entre lectures. Une mesure basse ou invalide remet cette confirmation à zéro. À l’expiration de `START_VALIDATION_TIMEOUT_S`, le départ est refusé sans LED rouge et nécessite une nouvelle demande.

Avec `START_HEIGHT_CHECK = 0` dans le TOML ou la case **Vérifier la hauteur avant le départ** décochée, le Pico commence directement en approche à `MOTOR_POWER_BEFORE_RELEASE`. Le moteur démarre avant la première lecture de hauteur de la mission. Le filtre, le délai maximal et l’arrêt sur mesures invalides restent actifs dès le départ.

**Ultrasons :** lecture de la distance au sol avec le DFRobot URM09, trois mesures par médiane, vérification de cohérence avec la dernière médiane acceptée. Les mesures `None`, négatives et supérieures à 320 cm sont rejetées. Au bout de `MAX_INVALID_READINGS` rejets consécutifs, le programme s'arrête.

Le saut admissible est :

```python
allowed_change = min(
    MAX_HEIGHT_CHANGE_CM_PER_READING * (consecutive_invalid + 1),
    MAX_MEDIAN_JUMP_CM,
)
```

Le plafond évite une tolérance illimitée après plusieurs erreurs, sans garantir à lui seul une précision absolue. `MAX_MEDIAN_JUMP_CM` devra être confronté au déplacement réel entre lectures.

Par défaut, `TAPE_ORDER = "white_only"` utilise le seuil absolu `BRIGHTNESS_WHITE_MAX_PERCENT` (15 %). Le Pico confirme le repère après `BRIGHTNESS_CONFIRM_SAMPLES` lectures consécutives au seuil ou en dessous (2 par défaut), dès le premier repère. La détection s’effectue sans référence lumineuse calculée. Après une transition optique, le Pico attend autant de lectures consécutives au seuil augmenté de 5 points ou au-dessus pour réarmer l’optique, soit 20 % avec le réglage livré. Il applique aussi cette attente avant toute phase suivante pilotée par la luminosité seule. Les déclenchements ultrasoniques restent disponibles.

Lorsque les ultrasons participent à la décision, les mesures optiques sont confirmées dans la fenêtre `±BRIGHTNESS_DETECTION_WINDOW` autour des deux premières cibles et `±STOP_BRIGHTNESS_DETECTION_WINDOW` autour de la dernière. La luminosité seule utilise le critère optique sans fenêtre de hauteur. En comparaison, le diagnostic de validation des deux capteurs applique la fenêtre, le seuil et le réarmement du mode blanc seul.

Les modes `black_white`, `white_black` et `contrast` utilisent une référence lumineuse moyenne calculée en amont. Pour une séquence à deux bandes, le seuil noir est le plus grand de 50 % et de la référence augmentée de la hausse configurée. Le seuil clair est le plus grand de 15 % et de la référence diminuée de la baisse configurée. Le Pico confirme chaque bande séparément avec `BRIGHTNESS_CONFIRM_SAMPLES` lectures consécutives. Un rejet ultrasonique ou une sortie de fenêtre efface la séquence. Le mode historique `contrast` utilise une hausse aux deux premiers repères et le contraste absolu au dernier.

Les secours pour l’ouverture et la fermeture se déclenchent à la hauteur cible moins `SECURITY_LEEWAY`. Pour l’arrêt, le secours se déclenche dès que la médiane atteint `STOP_PROPAGATION_HEIGHT`. Le réglage historique `DISTANCE_ONLY` désactive la détection optique du troisième repère quand `STOP_TRIGGER_MODE` est absent.

CircuitPython fournit une lecture de 0 à 65 535. Au repos et en mission, le signal affiché vaut `get_value() × 100 / 65535`.

La largeur des rubans se mesure le long du câble. La fenêtre optique s’exprime en hauteur ultrasonique. Le nombre de lectures disponibles sur un repère dépend de sa largeur, de la pente, de la vitesse et de la cadence des capteurs.

Lors de chaque transition de mission, le port série indique si le seuil ultrasonique, la luminosité ou les deux ont déclenché l’action.

## 3. Trois commandes moteur indépendantes

| Réglage dans `settings.toml` | Phase | Défaut |
|---|---|---:|
| `MOTOR_POWER_BEFORE_RELEASE` | Approche | 100 % |
| `MOTOR_POWER_DURING_RELEASE` | Trappe ouverte | 100 % |
| `MOTOR_POWER_AFTER_RELEASE` | Trappe refermée, encore en mouvement | 100 % |

Chaque valeur de mission doit vérifier `0 < puissance <= 100`. Pour la descente, `forward(puissance)` transmet `motor.set_speed(-puissance)` au pilote. Le signe fixe le sens et la valeur absolue fixe le rapport PWM. L’arrêt transmet 0 au pilote. Le freinage mécanique dépend du montage.

## 4. Contraintes et sécurités

Si la validation de la mission échoue, le port série indique le premier réglage invalide, sa valeur et la règle attendue. Pour une incohérence entre réglages, le message indique les paramètres concernés et leurs valeurs.

La trappe se ferme à 90° et s’ouvre à 135° par défaut. Le pilote de la trappe accepte uniquement les commandes de 90° à 180°, bornes incluses.

- Hauteurs obligatoires : `0 < STOP < END < START <= 320` cm.
- Aucune superposition des fenêtres lumineuses entre deux cibles adjacentes.
- `DISTANCE_SAMPLES = 3` obligatoire pour le calcul `sorted(history)[1]`.
- Vérification des capteurs, des puissances, de l’ouverture de la trappe (de 90° à 180°, bornes incluses) et des seuils avant le lancement.
- Intervalle de lecture demandé : `SENSOR_READ_INTERVAL_S = 0.005` s. La fréquence réelle dépend aussi de l'exécution et des accès I²C.
- Durée maximale de 300 s avec le TOML livré et de 120 s si la clé est absente.
- `run_intelligence()` retourne `True` en fin normale, `False` après arrêt de sécurité et `None` si la hauteur de départ reste non confirmée.
- La commande de trappe attend 0,5 s avant le changement de puissance aux deux premiers repères. À l’arrivée, le moteur s’arrête avant la mélodie. En urgence, le moteur s’arrête avant la tentative de fermeture et la signalisation.
- Un `finally` arrête le moteur et tente de fermer la trappe, y compris sur exception.
- Après un arrêt d’urgence, la réinitialisation commence dès qu’un nouvel appui continu atteint le seuil de 2 s. Une pression distincte démarre la mission. Le port série affiche jusqu’à trois couples hauteur brute et luminosité. Pour un saut incohérent, il affiche aussi `100 × (médiane rejetée − dernière médiane valide) / dernière médiane valide`, lorsque la référence est non nulle.

Le TOML livré fixe les cibles à 185 cm pour l’ouverture, 165 cm pour la fermeture et 145 cm pour l’arrêt. En l’absence des clés correspondantes, `settings.py` utilise ces mêmes hauteurs.

### Premier essai sur le robot

L’essai du 3 décembre a suivi les cibles 80, 50 et 30 cm avec une fenêtre optique de ±1 cm aux trois repères. Les ultrasons ont déclenché l’ouverture à 3,238 s, la fermeture à 5,866 s et la commande d’arrêt à 7,071 s après le départ. Aucun arrêt d’urgence n’a été enregistré. La dernière lecture affichée avant l’arrêt donnait une médiane de 32 cm. Le journal ne permet pas de confirmer le contraste au troisième repère, ni de mesurer l’immobilisation réelle. La fenêtre finale de ±2 cm a été ajoutée après cet essai.

## 5. Tester sans le robot

Depuis la racine du dépôt, avec **Python 3.11 ou supérieur** :

```bash
python -m unittest discover -s tests -v
```

Les tests couvrent la détection du blanc seul, les séquences optiques historiques, la calibration du servo et la reproductibilité du simulateur.

Pour l'installation et l'ensemble des paramètres, voir [README.md](../README.md). Les résultats des campagnes à deux et trois repères sont conservés dans [simulations.md](simulations.md).
