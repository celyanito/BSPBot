# BSPBot

Bot de farm d'XP en parcours pour **BlockStarPlanet** (Windows) : la version actuelle (Unity) et **BlockStarPlanet Legacy** (l'ancienne version Flash, sur Adobe AIR).

Le bot joue tout seul un parcours en boucle : il regarde l'écran, appuie sur les touches au bon moment, enchaîne les tours et se débrouille avec les imprévus (mort, « Tu es toujours là ? », écran inconnu). Il alterne entre deux mondes : 3 tours dans l'un, puis 3 dans l'autre, parce qu'enchaîner plus de 3 tours d'affilée donne moins d'XP.

> [!WARNING]
> Utiliser un bot va contre les règles de BlockStarPlanet. Ton compte peut être suspendu ou banni. Tu l'utilises à tes risques.

## 1. Ce qu'il faut

- Windows 10 ou 11.
- [Python](https://www.python.org/downloads/) 3.10 ou plus récent. Pendant l'installation, coche **« Add python.exe to PATH »**.  `lancer.bat` installe tout seul Pillow, le module dont le bot a besoin pour reconnaître les mondes.
- Pour Legacy : le jeu **BlockStarPlanet Legacy** installé (même compte que BlockStarPlanet).
- Les **deux mondes de parcours** prévus pour le bot :
  - **Ile razy miałeś Vip'a**, par *arita1* ;
  - **dokoncz MIKUS UWU!**, par *Mikalo26*.

  Le mouvement est réglé pour ces parcours précis : sur un autre parcours, il ne marchera pas tel quel.

## 2. Installer

Clique sur **Code → Download ZIP** en haut de cette page, puis décompresse le dossier où tu veux.

## 3. Préparer le jeu

1. Mets le jeu en **plein écran** sur l'écran principal. Pendant que le bot tourne, n'appuie jamais sur Échap (ça quitte le plein écran ; sur Legacy, Échap bascule entre plein écran et fenêtre).
2. Laisse le jeu sur l'écran d'accueil ou sur la liste des mondes : depuis l'accueil, le bot clique tout seul sur **Parcours**.

Tu n'as pas besoin de chercher les deux mondes toi-même. Au démarrage, le bot regarde les deux premières cartes de **« Joués Récemment »** (onglet **À Moi**) et reconnaît les mondes à leur vignette. S'il en manque un ou deux, il les cherche dans l'onglet **Rechercher**, entre dedans puis ressort, pour qu'ils apparaissent en tête de la liste. Ensuite, il entre toujours dans la 2e carte de cette liste, ce qui le fait alterner tout seul entre les deux mondes.

**Sur Legacy**, « Joués Récemment » ne se réordonne pas après une partie : le bot reconnaît les deux mondes à leur vignette et entre à chaque fois dans celui qu'il n'a pas joué juste avant.

- `preparer` dans la console (ou `python bsp_bot.py --preparer-seulement`) fait seulement cette préparation, puis s'arrête.
- `python bsp_bot.py --sans-preparation` saute cette étape.

Si la préparation échoue (monde introuvable, écran inattendu), le bot s'arrête avec un long bip grave plutôt que de farmer les mauvais mondes. Une capture est enregistrée dans `runs\…\captures\`.

## 4. Lancer

Double-clique sur **`lancer.bat`** et accepte la demande « administrateur » (BlockStarPlanet tourne en administrateur : sans ces droits, Windows bloque les clics du bot). Pour avoir un raccourci **BSPBot** sur le Bureau, lance une fois `creer_raccourci.ps1` (clic droit → *Exécuter avec PowerShell*).

Une console de commandes s'ouvre. Son écran liste les commandes avec **les réglages actuels en vert**, et se réaffiche après chaque changement. Pendant la frappe, la commande s'écrit en vert, les choix en bleu et les nombres en bleu clair ; Tab complète, ↑/↓ rappellent les commandes précédentes, Échap efface la ligne.

| Commande | Effet |
|---|---|
| `version unity` / `version legacy` | choisit le jeu : BlockStarPlanet ou BlockStarPlanet Legacy (retenu pour la fois suivante) |
| `ami <pseudo>` / `ami aucun` | ami à encourager (pseudo exact, majuscules et espaces compris) |
| `encouragements oui` / `non` | active ou coupe les encouragements |
| `recompenses oui` / `non` | Legacy : récupère les récompenses |
| `tours <n>` | tours par monde (3 = règle de trois : au-delà, l'XP est divisée par 2) |
| `lancer` | démarre le farm, jusqu'à F9 |
| `lancer <minutes>` | farm pendant cette durée |
| `lancer niveau` | farm jusqu'au **niveau suivant**, puis s'arrête (se combine avec une durée : `lancer niveau 120`) |
| `lancer encouragements` | **aucun parcours** : le bot reste sur la liste des mondes et envoie seulement les encouragements |
| `lancer encouragements <nombre>` | pareil, puis s'arrête après ce nombre d'envois |
| `preparer` | met seulement les deux mondes dans « Joués Récemment » |
| `config` | réaffiche l'écran |
| `quitter` | ferme la console |

Les choix sont enregistrés dans `config.local.json` (BlockStarPlanet) et `config.legacy.local.json` (Legacy), jamais partagés sur GitHub.

Après `lancer`, remets la fenêtre du jeu au premier plan : le bot attend tant que le jeu n'est pas la fenêtre active (tu peux donc aller sur une autre fenêtre pour le mettre en pause). Quand le bot s'arrête, tu reviens à la console.

| Touche | Effet |
|---|---|
| **F8** | pause, prise à la fin des 3 tours, sur la liste des mondes (bip grave) |
| **F8** à nouveau | reprise (bip aigu) |
| **F9** maintenue | arrêt immédiat (deux bips), retour à la console |

> [!NOTE]
> BlockStarPlanet et BlockStarPlanet Legacy utilisent le même compte : se connecter sur l'un déconnecte l'autre. Le bot ne peut donc farmer que sur un des deux à la fois.

### Arrêt au niveau suivant

Avec `lancer niveau`, le bot mémorise le numéro de l'étoile de gauche (ton niveau actuel) sur l'écran « Tu reçois » et s'arrête dès qu'il change. Il le vérifie sur deux écrans d'affilée pour ne pas se tromper à cause des confettis : il fait donc 1 tour de plus que nécessaire.

### Retour automatique au parcours

Où que le jeu se trouve, le bot revient tout seul au farm :

- **pas en plein écran** : il clique sur la barre de titre de la fenêtre et appuie sur Échap (seulement dans ce cas) ;
- **place 3D** → icône **Joue** → tuile **Parcours** → **Choisir** → liste des mondes ;
- **panneaux Conversations / Amis**, **tiroir du sac à dos** : il clique sur leur croix ;
- **sous-menus Rapide / Choisir** ouverts par erreur (Bataille, Tchat, Trésor), **menus en tuiles** (Construire, Acheter, Explorer, Moi, Plus), **Quêtes**, **Nouveautés**, fiches de joueur ou de monde : il clique à côté pour les fermer ;
- **pages avec une flèche rouge** en haut à gauche (boutique Promo…) : il clique sur la flèche.

Il ne clique jamais dans les boutiques, ni sur « Rapide », ni sur les croix des quêtes (elles les abandonnent), ni sur « Se déconnecter ». S'il enchaîne plus de 25 actions de navigation sans retrouver la liste des mondes, il s'arrête avec un long bip grave et une capture, plutôt que de tourner en rond.

### Encouragements automatiques

Le bot peut **encourager un ami** tout seul (bouton *Encourage* de sa fiche, qui lui offre de l'XP). Choisis l'ami dans la console avec `ami <pseudo>`. Entre deux séries de tours, il ouvre le panneau **Amis** › **recherche d'utilisateur**, tape le pseudo, ouvre la fiche et clique sur *Encourage* **seulement si le bouton est disponible**. Il referme ensuite tout et reprend le farm (environ 10 secondes).

Le jeu impose un délai entre deux encouragements : **2 minutes pour un compte STAR VIP, 1 heure sinon**. Le bouton paraît disponible même pendant ce délai, c'est donc l'horloge du bot qui décide. S'il essaie trop tôt, le jeu affiche une fenêtre « Oups ! » (« Devenez VIP » pour un compte non VIP, avec un gros bouton **« Achat VIP ! »**) : le bot la ferme en cliquant **à côté**, jamais sur ses boutons, et espace ses essais suivants (2, 4, 8 minutes… jusqu'au délai du compte). Le bot reconnaît ton compte VIP grâce au badge sur ton avatar, en haut à gauche. Il ne clique jamais sur un bouton grisé : le jeu ouvrirait alors une fenêtre qui propose d'acheter le VIP.

Avec `lancer encouragements`, le bot ne fait **aucun parcours** : il reste sur la liste des mondes (il sort d'un parcours par le menu s'il démarre dedans) et envoie les encouragements au même rythme. Avec un nombre (`lancer encouragements 10`), il s'arrête après ce nombre d'envois.

Sur Legacy, les encouragements sont nouveaux et encore peu testés.

Réglages avancés dans `config.json` (ou `config.legacy.json`), section `"encouragements"` :

| Réglage | Rôle |
|---|---|
| `"actif"` | `true` / `false` pour activer ou couper la fonction |
| `"ami"` | pseudo exact de l'ami, majuscules et espaces compris (vide = fonction coupée) |
| `"attente_apres_envoi_min"` | minutes d'attente après un envoi : `"vip"` (2) pour un compte VIP, `"non_vip"` (60) sinon |
| `"reessai_s"` | écart minimum entre deux vérifications, en secondes (120 par défaut) |

La console écrit tes réglages personnels, comme le pseudo, dans **`config.local.json`** (ou `config.legacy.local.json`), par exemple `{"encouragements": {"ami": "Pseudo"}}`. Ses valeurs remplacent celles de `config.json` et il n'est pas partagé sur GitHub.

Si le jeu change ces délais, le journal note `encouragement_trop_tot` (avec une capture de la fenêtre « Oups ! »). L'heure du dernier envoi est gardée dans `etat_encouragements.json`, donc le délai est respecté même si tu relances le bot.

### Récompenses (Legacy)

Avec `recompenses oui`, le bot va toutes les 2 heures dans **Plus › Récompenses** et clique sur **« Tout obtenir ! »**. Le bonus VIP hebdomadaire de Legacy reste affiché « Déjà réclamé ! » et répond « Oh nooon… ! » (bug du jeu) : le bot ferme ce message et continue. Le badge rouge de Récompenses peut donc rester affiché. Cette fonction est nouvelle et encore peu testée.

### Relance automatique du jeu

BlockStarPlanet consomme de plus en plus de mémoire avec le temps, et le bot ralentit. Redémarre le jeu toutes les quelques heures, ou laisse une tâche planifiée le faire.

`installer_relance.ps1` crée une tâche planifiée Windows qui lance `relancer_jeu.ps1` toutes les 2 heures. Lance-le une fois, dans un PowerShell ouvert en administrateur :

```powershell
powershell -ExecutionPolicy Bypass -File .\installer_relance.ps1             # toutes les 2 h
powershell -ExecutionPolicy Bypass -File .\installer_relance.ps1 -Heures 3   # autre intervalle
powershell -ExecutionPolicy Bypass -File .\installer_relance.ps1 -Supprimer  # enlever la tâche
```

À chaque relance, le script arrête le bot (fichier STOP), ferme le jeu, le rouvre par son lanceur, attend le chargement, puis lance un nouveau bot caché (journaux dans `runs\auto_…`). Le jeu doit garder ta connexion pour que ça marche. Le nouveau bot garde le mode de l'ancien (`niveau`, `encouragements`, et le nombre d'encouragements qu'il reste à envoyer).

Cette relance ne concerne que BlockStarPlanet : elle ne ferme jamais Legacy et ignore les bots Legacy.

La relance est reportée si :
- le bot ne tourne pas ;
- il est en pause F8 (tu joues) ;
- il est en pause parce qu'une autre fenêtre est devant **et** que le PC a servi dans les 5 dernières minutes.

Chaque passage est noté dans `runs\relance.log`.


Options en ligne de commande (la console les passe pour toi) : `python bsp_bot.py --minutes 120` (durée max), `--tours 3`, `--config config.legacy.json`, `--out dossier`, `--preparer-seulement`, `--sans-preparation`, `--niveau`, `--encouragements-seulement`, `--encouragements-max 10`, `--trace` (note chaque écran reconnu, pour mesurer la navigation).

## 5. Si ça ne marche pas chez toi

Les réglages sont dans **`config.json`** (et `config.legacy.json` pour Legacy), qui s'ouvrent avec le Bloc-notes.

- **Clavier QWERTY** : dans `"mouvement"`, remplace `"Z"` par `"W"`. Les touches Z/Q/S/D d'un clavier AZERTY se trouvent aux mêmes places que W/A/S/D en QWERTY.
- **Écran qui n'est pas en 1920x1080** : les points sont mis à l'échelle tout seuls. Ça marche le mieux avec un écran 16:9 (1280x720, 2560x1440, 3840x2160…). Les autres formats demandent sans doute un calibrage.
- **Le bot ne reconnaît pas un écran du jeu** : il faut corriger des points.
  1. Ouvre un terminal dans le dossier du bot (clic droit dans le dossier → *Ouvrir dans le terminal*).
  2. Va sur l'écran concerné dans le jeu et lance `python calibrer.py --verifier`. Le script indique quels points de `config.json` correspondent à l'écran actuel.
  3. Pour relever un nouveau point, lance `python calibrer.py`, mets la souris sur l'endroit voulu et appuie sur **F7**. La position et la couleur sont notées dans `calibrage.txt`. Recopie-les dans `config.json`, au point concerné. **F9** pour quitter.

  Les points qui détectent du texte (`partez`, `marques`) dépendent de la langue du jeu : en anglais, il faut les relever à nouveau.
- **Le personnage rate le parcours** : ajuste les durées dans `"mouvement"` (`"attendre_ms"` = attente en millisecondes).

## 6. Journaux

Chaque lancement crée un dossier `runs\<date_heure>\` avec :

- `events.csv` : tout ce que le bot a fait ;
- `stats.json` : tours, morts, tours par heure… ;
- `captures\` : images des anomalies et, de temps en temps, de l'écran d'XP.

Suivi en direct dans un autre terminal : `python watch.py` (ajoute `nuit` pour ne voir que les vrais problèmes).

## Fichiers

| Fichier | Rôle |
|---|---|
| `bsp_bot.py` | le bot |
| `config.json` | points de l'écran, couleurs, mouvement, les deux mondes, encouragements |
| `config.legacy.json` | la même chose pour BlockStarPlanet Legacy (Adobe AIR) |
| `console.py` | console de commandes (version, ami, réglages, lancement) |
| `mondes/` | vignettes de référence des deux mondes (`legacy_…` pour Legacy) |
| `ressources/badge_vip.png`, `badge_vip_legacy.png` | badge VIP de référence (détection du compte VIP) |
| `calibrer.py` | relever et vérifier les points |
| `lancer.bat`, `creer_raccourci.ps1` | lancement en un double-clic, raccourci sur le Bureau |
| `relancer_jeu.ps1`, `installer_relance.ps1` | relance automatique du jeu et du bot (tâche planifiée) |
| `watch.py` | suivi en direct d'une session |
