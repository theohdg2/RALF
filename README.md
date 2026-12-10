# R.A.L.F. — Robot autonome de largage forestier

R.A.L.F. est un projet de BA1 ingénieur civil à l’UMONS. Le robot descend un câble incliné et utilise trois repères pour ouvrir la trappe, la fermer, puis s’arrêter.

## Choisir une version

| Branche | Fonctionnalités | Installation |
| --- | --- | --- |
| [`classic_ralf`](https://github.com/theohdg2/RALF/tree/classic_ralf) | Robot autonome sur Pico H et WuKong 2040. Départ au bouton et diagnostics USB. | [Installer la version autonome](https://github.com/theohdg2/RALF/tree/classic_ralf#installation) |
| [`telemetry_ralf`](https://github.com/theohdg2/RALF/tree/telemetry_ralf) | Robot autonome avec tableau de bord, commandes à distance et export des missions. Cette version utilise un ESP32-S3, eduroam et un relais Cloudflare. | [Installer la version avec télémétrie](https://github.com/theohdg2/RALF/tree/telemetry_ralf#installation) |

Pour récupérer le code, cloner directement la branche choisie.

```bash
git clone --branch classic_ralf https://github.com/theohdg2/RALF.git
```

Pour la version avec télémétrie, remplacer `classic_ralf` par `telemetry_ralf` dans la commande. Les modifications du firmware se font sur la branche de la version concernée.
