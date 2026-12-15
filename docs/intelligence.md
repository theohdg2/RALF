# Contrôleur de mission R.A.L.F.

## Fonctionnement

Le premier repère sombre ouvre la trappe, le deuxième la referme et le troisième arrête le moteur. Chaque repère demande cinq lectures optiques consécutives strictement supérieures à 28 %. Entre deux bandes, cinq lectures à 23 % ou moins réarment la détection. Les cotes de 185, 165 et 145 cm servent à placer les bandes sur le parcours.

Le délai commence après le mouvement de la trappe et l’application de la puissance suivante. Pendant le délai, les capteurs continuent à être lus et les arrêts de sécurité gardent la priorité.

## Réglages dans settings.toml

| Réglage | Valeur livrée |
| --- | --- |
| Les trois puissances moteur | 70 % PWM |
| TRAPDOOR_OPEN_ANGLE | 127,5° absolus, soit 37,5° d’ouverture |
| BRIGHTNESS_BLACK_MIN_PERCENT | 28 % |
| BRIGHTNESS_CONFIRM_SAMPLES | 5 |
| MIN_PHASE_INTERVAL_S | 1 s, 0 pour désactiver |
| SENSOR_READ_INTERVAL_S | 0,005 s |
| MAX_RUN_TIME_S | 300 s |

## Arrêt et remise en service

Une erreur de lecture ou un dépassement de la durée maximale arrête le moteur et lance la fermeture de sécurité. Après une erreur, relâcher le bouton avant de le maintenir deux secondes pour réinitialiser. Faire ensuite un nouvel appui pour démarrer une mission.

Une bande passée avant la fin du délai doit toujours satisfaire les critères quand une action redevient possible.

L’arrêt d’urgence envoyé par le tableau de bord reste prioritaire pendant la mission et pendant le mouvement de la trappe.
