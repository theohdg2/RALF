# R.A.L.F. — Intelligence embarquée à trois repères

Le programme embarqué `intelligence.py`, appelé depuis `code.py`, traite les repères dans l’ordre ouverture, fermeture et arrêt. Sur le câble, les trois repères, y compris celui d’arrêt, mesurent chacun **6 cm dans le sens de la descente**. Le capteur passe sur **3 cm de blanc, puis 3 cm de noir**.

## 1. Séquence de mission

Les LED affichent du jaune au départ, du violet après l’ouverture réussie de la trappe et du blanc après sa fermeture. La fin de mission ramène les LED à l’état d’attente. Un arrêt de sécurité affiche le rouge. Au repos, le cyan indique le mode développement et le bleu la production. Le mode bascule dès que l’appui atteint le seuil configuré et reste actif après une mission réussie. Le relâchement du bouton permet un nouvel appui. Le buzzer joue `BT_CONNECTED` pour le passage en développement et `BT_DISCONNECTED` pour le retour en production. En développement, la boucle transmet les mesures déjà acquises au port série au plus toutes les 0,125 s. Le delta ultrasonique vaut médiane moins seuil et déclenche à zéro ou en dessous. La marge optique indique de combien le signal satisfait ou manque son seuil, en points de luminosité. La fenêtre et le compteur de confirmations indiquent si ce signal peut déclencher le repère.

| Phase interne | Événement attendu | Trappe | Moteur |
|---|---|---|---|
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

## 2. Détection des repères

**Ultrasons :** lecture de la distance au sol avec le DFRobot URM09, trois mesures par médiane, vérification de cohérence avec la dernière médiane acceptée. Les mesures `None`, négatives et supérieures à 320 cm sont rejetées. Au bout de `MAX_INVALID_READINGS` rejets consécutifs, le programme s'arrête.

Le saut admissible est :

```python
allowed_change = min(
    MAX_HEIGHT_CHANGE_CM_PER_READING * (consecutive_invalid + 1),
    MAX_MEDIAN_JUMP_CM,
)
```

Le plafond évite une tolérance illimitée après plusieurs erreurs, sans garantir à lui seul une précision absolue. `MAX_MEDIAN_JUMP_CM` devra être confronté au déplacement réel entre lectures.

Pour chaque phase, le robot collecte des lectures lumineuses en amont et fige leur moyenne lorsque la zone de calibration se termine, si `MIN_BRIGHTNESS_SAMPLES` est atteint. La détection optique s’effectue dans la fenêtre `±BRIGHTNESS_DETECTION_WINDOW` autour des deux premières cibles et `±STOP_BRIGHTNESS_DETECTION_WINDOW` autour de la dernière. La calibration du dernier repère cesse au plus tard à l’entrée dans sa fenêtre, à 32 cm avec les réglages actuels. Le secours ultrasonique reste à 30 cm. Aux deux premiers repères, elle exige une baisse relative d’au moins `BRIGHTNESS_DROP_DETECTION`. Au troisième, `CONTRAST_OR_DISTANCE` exige une variation relative d’au moins `STOP_BRIGHTNESS_CHANGE_PERCENT`, à la hausse ou à la baisse. Le code confirme un contraste sans vérifier la succession blanc puis noir. Chaque contraste doit durer `BRIGHTNESS_CONFIRM_SAMPLES` lectures traitées consécutives. Une lecture hors seuil, une sortie de fenêtre ou un rejet ultrasonique remet le compteur à zéro. Le filtre de distance conserve sa continuité entre les phases.

Les secours pour l’ouverture et la fermeture se déclenchent à la hauteur cible moins `SECURITY_LEEWAY`. Pour l’arrêt, le secours se déclenche dès que la médiane atteint `STOP_PROPAGATION_HEIGHT`. Le mode `DISTANCE_ONLY` désactive la détection optique du troisième repère.

La largeur des rubans se mesure le long du câble. La fenêtre optique s’exprime en hauteur ultrasonique. Le nombre de lectures disponibles sur un repère dépend de sa largeur, de la pente, de la vitesse et de la cadence des capteurs.

Lors de chaque transition de mission, le port série indique si le seuil ultrasonique, la luminosité ou les deux ont déclenché l’action.

## 3. Trois commandes moteur indépendantes

| Réglage dans `settings.toml` | Phase | Défaut |
|---|---|---:|
| `MOTOR_POWER_BEFORE_RELEASE` | Approche et calibration | 100 % |
| `MOTOR_POWER_DURING_RELEASE` | Trappe ouverte | 100 % |
| `MOTOR_POWER_AFTER_RELEASE` | Trappe refermée, encore en mouvement | 100 % |

Chaque valeur doit vérifier `0 < puissance <= 100`. La commande est transmise via `forward(puissance)` puis `motor.set_speed(puissance)` (rapport PWM). **La puissance n'est pas une mesure de vitesse ; l'arrêt à 0 % n'assure pas un freinage mécanique.**

## 4. Contraintes et sécurités

Si la validation de la mission échoue, le port série indique le premier réglage invalide, sa valeur et la règle attendue. Pour une incohérence entre réglages, le message indique les paramètres concernés et leurs valeurs.

La trappe se ferme à 90° et s’ouvre à 135° par défaut. Le pilote de la trappe accepte uniquement les commandes de 90° à 180°, bornes incluses.

- Hauteurs obligatoires : `0 < STOP < END < START <= 320` cm.
- Aucune superposition des fenêtres lumineuses entre deux cibles adjacentes.
- `DISTANCE_SAMPLES = 3` obligatoire pour le calcul `sorted(history)[1]`.
- Vérification des capteurs, des puissances, de l’ouverture de la trappe (de 90° à 180°, bornes incluses) et des seuils avant le lancement.
- Intervalle de lecture demandé : `SENSOR_READ_INTERVAL_S = 0.005` s. La fréquence réelle dépend aussi de l'exécution et des accès I²C.
- Durée maximale de 300 s avec le TOML livré et de 120 s si la clé est absente.
- `run_intelligence()` retourne `True` en fin normale, `False` après arrêt de sécurité.
- La commande de trappe attend 0,5 s avant le changement de puissance aux deux premiers repères. À l’arrivée, le moteur s’arrête avant la mélodie. En urgence, le moteur s’arrête avant la tentative de fermeture et la signalisation.
- Un `finally` arrête le moteur et tente de fermer la trappe, y compris sur exception.
- Après un arrêt d’urgence, la réinitialisation commence dès qu’un nouvel appui continu atteint le seuil de 2 s. Une pression distincte démarre la mission. Le port série affiche jusqu’à trois couples hauteur brute et luminosité. Pour un saut incohérent, il affiche aussi `100 × (médiane rejetée − dernière médiane valide) / dernière médiane valide`, lorsque la référence est non nulle.

Le TOML livré fixe les cibles provisoires à 80, 50 et 30 cm. En l’absence des clés correspondantes, `settings.py` utilise 20, 10 et 5 cm.

### Premier essai sur le robot

L’essai du 3 décembre a suivi les cibles 80, 50 et 30 cm avec une fenêtre optique de ±1 cm aux trois repères. Les ultrasons ont déclenché l’ouverture à 3,238 s, la fermeture à 5,866 s et la commande d’arrêt à 7,071 s après le départ. Aucun arrêt d’urgence n’a été enregistré. La dernière lecture affichée avant l’arrêt donnait une médiane de 32 cm. Le journal ne permet pas de confirmer le contraste au troisième repère, ni de mesurer l’immobilisation réelle. La fenêtre finale de ±2 cm a été ajoutée après cet essai.

## 5. Tester sans le robot

Depuis la racine du dépôt, avec **Python 3.11 ou supérieur** :

```bash
python -m unittest discover -s tests -v
```

La suite compte 28 tests. Les tests de réarmement, de bascule des modes, de diagnostic série et de fenêtre optique d’arrêt passent. Quatre assertions héritées attendent une séquence blanc-noir au troisième repère, alors que le code accepte un contraste dans les deux sens. Une erreur de test concerne l’attribut `_driver`, absent du pilote servo actuel. Les deux autres erreurs viennent de la collecte des hauteurs d’action dans le simulateur.

Pour l'installation et l'ensemble des paramètres, voir [README.md](../README.md). Les résultats des campagnes à deux et trois repères sont conservés dans [simulations.md](simulations.md).
