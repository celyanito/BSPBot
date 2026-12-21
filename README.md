# BSPBot

Bot de farm d'XP en parcours pour **BlockStarPlanet** et **BlockStarPlanet Legacy** (Windows). Il joue un parcours en boucle en regardant l'écran, et alterne entre deux mondes, 3 tours chacun (au-delà, l'XP baisse).

> [!WARNING]
> Utiliser un bot va contre les règles de BlockStarPlanet : ton compte peut être suspendu ou banni.

## Installer

1. [Python](https://www.python.org/downloads/) 3.10 ou plus, avec **« Add python.exe to PATH »** coché.
2. **Code → Download ZIP** sur cette page, puis décompresse.
3. Optionnel : `creer_raccourci.ps1` (clic droit → *Exécuter avec PowerShell*) crée un raccourci **BSPBot** sur le Bureau.

Mondes prévus (le mouvement est réglé pour eux) : **Ile razy miałeś Vip'a** (*arita1*) et **dokoncz MIKUS UWU!** (*Mikalo26*). Le bot les retrouve tout seul dans « Joués Récemment ».

## Lancer

Mets le jeu en **plein écran**, puis double-clique sur **`lancer.bat`** (accepte la demande administrateur). Une console s'ouvre avec les réglages actuels en vert :

| Commande | Effet |
|---|---|
| `version unity` / `legacy` | choix du jeu |
| `ami <pseudo>` / `aucun` | ami à encourager |
| `encouragements oui` / `non` | encouragements automatiques |
| `recompenses oui` / `non` | Legacy : récupère les récompenses |
| `prive oui` / `non` | partie Privée ou Ouverte (Unity, compte VIP) |
| `tours <n>` | tours par monde |
| `lancer [minutes]` | farm (sans limite ou pendant une durée) |
| `lancer niveau` | farm jusqu'au niveau suivant |
| `lancer encouragements [nombre]` | aucun parcours, seulement les encouragements |
| `preparer` | met seulement les deux mondes dans « Joués Récemment » |
| `config` / `quitter` | réaffiche l'écran / ferme |

Remets ensuite le jeu au premier plan : le bot attend tant qu'il n'est pas la fenêtre active. **F8** met en pause et reprend, **F9** maintenue arrête.

Les deux jeux partagent le même compte : un seul à la fois.

## Ce que fait le bot

- **Navigation** : il revient seul au farm depuis la place, les menus, les panneaux et les popups, sans jamais cliquer dans une boutique.
- **Encouragements** : il encourage ton ami entre deux séries, toutes les 2 min si ton compte est VIP (1 h sinon), et ne clique jamais sur un bouton d'achat VIP.
- **Récompenses (Legacy)** : toutes les 2 h, il clique sur « Tout obtenir ! » (le bonus VIP hebdomadaire bugue côté jeu).
- **Relance du jeu** : `installer_relance.ps1` (en administrateur) crée une tâche qui redémarre BlockStarPlanet et le bot toutes les 2 h, car le jeu ralentit avec le temps (`-Heures 3` pour changer l'intervalle, `-Supprimer` pour l'enlever). Elle ne touche pas à Legacy.

## Si ça ne marche pas

Les réglages sont dans `config.json` (Legacy : `config.legacy.json`) ; tes choix personnels vont dans `*.local.json`, jamais partagés.

- **Clavier QWERTY** : dans `"mouvement"`, remplace `"Z"` par `"W"`.
- **Écran non 16:9** : il faudra sans doute recalibrer.
- **Écran du jeu pas reconnu** : `python calibrer.py --verifier` sur l'écran concerné, puis `python calibrer.py` (F7 relève un point dans `calibrage.txt`, F9 quitte).
- **Le personnage rate le parcours** : ajuste `"attendre_ms"` dans `"mouvement"`.

Chaque session crée `runs\<date_heure>\` (`events.csv`, `stats.json`, `captures\`). Suivi en direct : `python watch.py`.
