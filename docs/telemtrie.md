# Télémétrie R.A.L.F.

Le Raspberry Pi Pico mesure les capteurs, pilote le moteur et la trappe, et valide les commandes. L’ESP32-S3 reçoit les trames UART et héberge le tableau de bord. Le Pico peut lancer une mission au bouton lorsque la liaison UART est indisponible.

## Câblage et installation

| Signal | Pico H | ESP32-S3 |
|---|---|---|
| Mesures et réponses du Pico | GP0 (TX) | GPIO44 (RX) |
| Commandes de l’ESP | GP1 (RX) | GPIO43 (TX) |
| Masse commune | GND | GND |

La liaison utilise 115 200 bauds en 8N1. Le servo de la trappe est sur GP3. Les broches UART sont définies par `TELEMETRY_TX_GP` et `TELEMETRY_RX_GP` dans le TOML.

1. Lancer `migration.bat` pour copier le programme et `telemetry.py` sur le Pico.
2. Compiler et flasher l’ESP32 séparément depuis le projet `telemtry_esp32/`. Ce dossier reste sur le PC pendant la migration.
3. Rejoindre le réseau Wi-Fi local `RALF`, puis ouvrir `http://192.168.4.1/`.

Depuis la racine du dépôt, PlatformIO prend le dossier de l’ESP32 comme projet.

```powershell
pio run -d telemtry_esp32
pio run -d telemtry_esp32 -t upload
```

## Mesures et phases

Le Pico démarre en **PROD**. Le tableau de bord et un appui long au repos permettent de basculer en **DEV**. En DEV, les mesures s’actualisent au repos et pendant la descente, avec au plus une trame de mesure toutes les 200 ms. En PROD, le résumé des mesures reste en pause, tandis que les messages d’état, les commandes, les transitions et l’enregistrement de mission continuent.

- La hauteur affichée est celle du câble au-dessus du sol. Le Pico ajoute `SENSOR_BELOW_CABLE_CM` aux mesures ultrasoniques valides avant de les filtrer. Avec le décalage livré de 16 cm, une lecture ultrasonique de 164 cm est affichée comme 180 cm. Les cibles sont saisies dans cette même référence.
- Pendant la mission, les diagnostics DEV indiquent la médiane des trois mesures, le seuil de distance, le delta signé en cm, la référence lumineuse, la marge au seuil optique, la fenêtre, la bande attendue et le compteur de confirmations.
- Les phases moteur sont armement, approche, largage et descente après fermeture. Avant la commande du moteur, le Pico vérifie trois mesures cohérentes au-dessus de la fenêtre du premier repère. Avec `ARMING_END_OFFSET_CM = 0`, la puissance d’approche s’applique dès cette validation.
- Chaque transition indique sa source. En validation duale, un secours par hauteur après la fenêtre affiche « secours ultrasons : validation optique absente ».

## Commandes et réglages

| Commande UART | Comportement |
|---|---|
| `start` | Demande un départ. Le Pico vérifie ensuite la hauteur initiale. |
| `stop` | Arrête le moteur, commande la fermeture de la trappe et verrouille les départs. Un nouvel appui continu sur le bouton physique réarme le Pico, après 2 s par défaut. |
| `mode` | Change le mode au repos avec le champ `mode` à `dev` ou `prod`. |
| `trapdoor` | Commande la trappe au repos. Sans champ `angle`, le Pico utilise l’ouverture configurée. Le curseur ajoute 90° avant l’envoi. |
| `mission_settings` | Applique les réglages transmis dans `settings` si le lot est valide et que le robot est au repos. |

Le formulaire regroupe les cibles, les quatre puissances PWM, les réglages d’armement, le décalage du capteur et les paramètres optiques. La source est réglable par repère : ultrasons seuls, luminosité seule, premier capteur confirmé ou validation des deux. L’ordre optique est réglé par défaut sur noir puis blanc et peut être inversé depuis le tableau de bord. Le contraste simple historique est aussi disponible. Les changements faits depuis le formulaire restent actifs jusqu’au redémarrage du Pico. Les valeurs permanentes se règlent dans `settings.toml`.

## Protocole UART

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

Le journal de la page affiche les 200 derniers messages conservés par l’ESP, y compris les seuils et deltas disponibles. Le bouton **Exporter en TXT** exporte les messages affichés en texte et en JSON.

L’ESP conserve séparément en **RAM** jusqu’à **2 048 lignes** de la dernière mission en DEV ou PROD. Après la fin de mission, **Télécharger la mission (TSV)** produit un fichier tabulé avec les mesures, les transitions, le résultat, les réglages au départ et le nombre de lignes excédentaires. Le relevé est remplacé au départ suivant et disparaît si l’ESP redémarre.

Pour la logique de décision et le diagnostic des tests, voir [Intelligence embarquée](intelligence.md).
