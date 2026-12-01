# ST_Phelma_Hackathon_tools : l'outil NanoEdge AI du hackathon ST × Phelma

Un seul programme Python pour les gabarits et les parcours du dépôt
[ST_Phelma_Hackathon_etudiants](https://github.com/JC-Toussaint/ST_Phelma_Hackathon_etudiants) (carte NUCLEO-L476RG et
NanoEdge AI), et pour les vôtres :

- **Collecte** : la carte, en mode collecte, envoie une ligne CSV par signal ; l'outil les range dans
  **un fichier CSV par classe**, le format qu'attend NanoEdge AI Studio (classification N classes).
- **Reconnaissance** : la carte, avec sa librairie NanoEdge, écrit une ligne par résultat ; l'outil affiche
  la **classe reconnue**, sa confiance, la **probabilité de chaque classe**, l'historique et les compteurs.
- **Débit série au choix**, **115200 bauds par défaut** ; envoi de touches à la carte (menus des firmwares).

Ce qui est propre à un projet (classes, signal, affichage, lignes de résultat) est décrit dans un
**profil** JSON. Les profils des cinq projets du hackathon sont fournis dans `profils/`.

![Onglet Reconnaissance en mode --demo](img/reconnaissance.png)

```
ST_Phelma_Hackathon_tools/
├── outil_nanoedge.py      le programme : interface graphique (défaut) ou ligne de commande
├── coeur_nanoedge.py      cœur sans interface : profil, lignes, reconnaissance, fichiers par classe, sources
├── profils/               un profil par projet : pierre_feuille_ciseaux, sentinelle, gestes, baguette, table
├── img/                   captures d'écran
└── tests/                 make test : sans carte (fausse carte, profils, reconnaissance, interface)
```

## Installation

Python 3 (avec tkinter, fourni sous Windows) et pyserial :

```bash
pip install pyserial
git clone https://github.com/JC-Toussaint/ST_Phelma_Hackathon_tools.git
```

## Utilisation

```bash
python outil_nanoedge.py --profil profils/table.json                 # interface graphique
python outil_nanoedge.py --profil profils/table.json --demo          # sans carte : données simulées
python outil_nanoedge.py --profil profils/table.json --baud 230400   # autre débit (défaut : 115200)
python outil_nanoedge.py --profil profils/table.json --cli --port COM5    # collecte guidée dans le terminal
python outil_nanoedge.py --profil profils/table.json --view --port COM5   # visualiser les signaux
python outil_nanoedge.py --profil profils/table.json --reco --port COM5   # résultats dans le terminal
```

Options : `--out DOSSIER` (dossier des CSV, relatif au dossier du profil), `--classes a b` (une partie des
classes), `--count N` (signaux par passe), `--len N` (longueur attendue, 0 = ne pas vérifier), `--baud N`.

**Un seul programme à la fois sur le port série** : fermer Tera Term (ou la console série de CubeIDE)
avant de connecter l'outil.

### La fenêtre

- **En haut** : le port (le ST-LINK est proposé en premier), le **débit** (liste déroulante, 115200 par
  défaut, ou une valeur tapée ; il se règle avant de connecter), *Connecter*.
- **Onglet Collecte** : signal en direct, une classe par touche (1 à 9), passe avec compte à rebours
  (Espace), progression, nombre de signaux par fichier, **suppression du dernier signal** (*Suppr. dernier*,
  Retour arrière, pendant ou juste après la passe), **annulation de la dernière passe**. Les lignes de
  mauvaise longueur sont signalées : le profil ou le mode de la carte est alors incorrect.
- **Onglet Reconnaissance** : la classe reconnue en grand (en gris quand la carte ne reconnaît rien), sa
  confiance, une barre par classe, l'historique, les compteurs, *Remettre à zéro*, et une astuce sur le mode
  de la carte. Espace et les touches 1 à 9 n'y lancent rien.
- **Envoyer à la carte** : un champ de texte, et un bouton par touche utile du firmware (`touches` du
  profil), par exemple « d : affichage en direct » pour Pierre-Feuille-Ciseaux.
- **Messages de la carte** : tout ce que la carte écrit (`# …`) ; le message d'attente qui se répète
  remplace la ligne précédente.

**Fichiers** : `<classe>.csv` dans le dossier du profil (`donnees/<projet>/` pour les profils fournis),
complétés passe après passe, importables directement dans le Studio (*Import from file*, séparateur
virgule).

**Démo** (`--demo`) : une fausse carte. Dans l'onglet Collecte, elle alterne 2 s « rien devant le
capteur » (pas de pause si `attente` est vide) et 4 s de signaux de chaque classe ; dans l'onglet
Reconnaissance, elle écrit des lignes de résultat au format de la carte (`demo_ligne`). Ce ne sont pas de
vraies mesures. **Sans `--out`, les CSV de la démo vont dans un sous-dossier `demo/`**, jamais avec les
vraies données.

## Les profils fournis

| Profil | Projet | Carte | Résultat lu en reconnaissance |
|---|---|---|---|
| `profils/pierre_feuille_ciseaux.json` | Pierre-Feuille-Ciseaux | X-NUCLEO-53L5A1 | `[direct] pierre 87%  (…)` : envoyer `d` à la carte |
| `profils/sentinelle.json` | Sentinelle | X-NUCLEO-53L5A1 | `proba normal 97%`, `ALARME` : envoyer `v` à la carte |
| `profils/gestes.json` | Gestes sans contact | X-NUCLEO-53L5A1 | `@GESTE,droite,93,…` |
| `profils/baguette.json` | Baguette magique | X-NUCLEO-IKS01A2 ou IKS01A3 | `GESTE cercle 95%   (…)` |
| `profils/table.json` | La table qui écoute | X-NUCLEO-IKS01A3 | `TAPE zone3 95%   (…)` |

La partie collecte de ces profils est celle des parcours (`exemples/<parcours>/profil_collecte.json` des
gabarits, dans ST_Phelma_Hackathon_etudiants) ; seul le dossier des CSV change.

## Le profil

Exemple : la partie collecte du profil de Pierre-Feuille-Ciseaux (`profils/pierre_feuille_ciseaux.json`) :

```json
{
  "nom": "Pierre-Feuille-Ciseaux",
  "classes": ["pierre", "feuille", "ciseaux"],
  "longueur": 512,
  "affichage": {"type": "grille", "taille": 8, "trames": 8, "min": 20, "miroir_gauche_droite": true, "miroir_haut_bas": false},
  "valeur_max": 100,
  "par_passe": 300,
  "bauds": 115200,
  "dossier": ".",
  "attente": "En attente",
  "conseil": "pendant une passe, varie la hauteur (10–20 cm), la position...",
  "demo_signaux_par_s": 5
}
```

| Champ | Rôle | Défaut |
|---|---|---|
| `nom` | titre de la fenêtre | « Collecte NanoEdge » |
| `classes` | noms des classes, qui sont aussi les noms des fichiers CSV | obligatoire |
| `longueur` | valeurs par signal ; les autres lignes sont ignorées et signalées | 0 (pas de vérification) |
| `affichage` | voir ci-dessous | `{"type": "brut"}` |
| `valeur_max` | plus grande valeur d'une mesure (échelle des couleurs et des courbes) | 100 |
| `par_passe` | signaux enregistrés par passe | 300 |
| `bauds` | débit de la liaison série proposé à l'ouverture (modifiable dans la fenêtre ou avec `--baud`) | 115200 |
| `dossier` | dossier des CSV, relatif au fichier de profil (les profils fournis : `../donnees/<projet>`) | `.` |
| `attente` | début du message que la carte répète quand il n'y a rien à mesurer ; `""` si la carte envoie des signaux en continu | « En attente » |
| `conseil` | texte affiché pendant la collecte ; ou un texte par classe : `{"normal": "…", "anomalie": "…"}` | aucun |
| `import` | comment importer les CSV dans NanoEdge AI Studio (affiché au lancement et à la fin) | « une classe par fichier » |
| `demo_signaux_par_s` | rythme des signaux simulés (`--demo`), et des résultats simulés en reconnaissance | 5 |
| `reconnaissance` | lignes de résultat de la carte en mode reconnaissance : voir « La reconnaissance » | aucune (onglet inactif) |

**Quatre types d'affichage :**

| `affichage` | Pour | Signal attendu |
|---|---|---|
| `{"type": "grille", "taille": 8, "trames": 8, "min": 20, "miroir_gauche_droite": true}` | capteur matriciel (ToF 8×8) | `trames` × `taille`² valeurs, trame après trame. `min` : plus petite valeur d'une zone active (0 = fond). `miroir_gauche_droite` / `miroir_haut_bas` : retournent l'**affichage** seulement (voir ci-dessous) |
| `{"type": "courbes", "axes": ["x", "y", "d", "s"], "instants": 32, "ordre": "entrelace"}` | grandeurs suivies dans le temps (baguette, table) | `instants` × nombre d'axes ; `entrelace` = x0,y0,d0,s0,x1… ; `par_axe` = x0…x31,y0… |
| `{"type": "trajectoire", "taille": 8, "axes": ["x", "y", "distance", "surface"], "instants": 32}` | chemin d'un objet sur une grille (la main des Gestes) | comme `courbes`, avec 2 à 4 axes (voir ci-dessous). Cercle blanc = début, flèche = fin ; les courbes des axes s'affichent en dessous |
| `{"type": "brut"}` | tout le reste | une courbe des valeurs |

**Options de la grille :**

| Option | Rôle | Défaut |
|---|---|---|
| `taille`, `trames` | grille `taille`×`taille`, `trames` trames par signal | 8, 1 |
| `min` | plus petite valeur d'une zone active (avec `proche` = `grand`) | 0 |
| `proche` | `"grand"` : une grande valeur est proche (PFC : 100 = sommet de la main) ; `"petit"` : la valeur est une distance (Sentinelle). Le proche est toujours affiché clair | `"grand"` |
| `fond` | valeur d'une zone qui ne voit rien, affichée vide | 0 si `proche` = `grand`, `valeur_max` sinon |
| `mm_par_unite` | millimètres par unité : ajoute la case **Distances** (D, distances en cm) et « objet le plus proche » | aucun |
| `ecart_min` | ajoute **Mémoriser la référence** (R) et la vue **Écarts** (E) : zones qui ont changé de plus de `ecart_min` unités par rapport à la scène mémorisée, `+` rouge plus proche (apparu), `−` bleu plus loin (disparu). Calculé sur la trame moyenne du signal | aucun |
| `miroir_gauche_droite`, `miroir_haut_bas` | miroirs d'affichage, voir ci-dessous | `false` |

Exemple, la Sentinelle (valeur = 100 × distance / 2000 mm, 100 = pas de cible, changement à partir de
120 mm comme dans le firmware) :

```json
"affichage": {"type": "grille", "taille": 8, "trames": 8, "proche": "petit", "fond": 100,
              "mm_par_unite": 20, "ecart_min": 6}
```

**Options des courbes et de la trajectoire :**

| Option | Rôle | Défaut |
|---|---|---|
| `type` | `"courbes"` ou `"trajectoire"` (pour tous les affichages : `"grille"`, `"courbes"`, `"trajectoire"`, `"brut"`) | obligatoire |
| `axes` | noms des axes, dans l'ordre du signal ; ils servent de légende. Trajectoire : 2 à 4 axes, toujours dans cet ordre : position x, position y, puis distance et taille, facultatives | obligatoire |
| `instants` | nombre de valeurs par axe : `longueur` = `instants` × nombre d'axes | obligatoire |
| `ordre` | `"entrelace"` : x0, y0, d0, s0, x1… (un instant après l'autre) ; `"par_axe"` : x0…x31, puis y0…y31… | `"entrelace"` |
| `taille` | *trajectoire* : nombre de cases par côté de la grille de fond ; une position de 0 à `valeur_max` couvre toute la grille | 8 |
| `proche` | *trajectoire* : sens du 3e axe (distance), affiché par la couleur, clair = proche. `"petit"` : une petite valeur est proche (distance) ; `"grand"` : une grande valeur est proche | `"petit"` |
| `miroir_gauche_droite`, `miroir_haut_bas` | *trajectoire* : miroirs d'affichage, comme pour la grille (voir ci-dessous) | `false` |

**Lire une trajectoire.** La grille montre le chemin de l'objet pendant le signal :

- **cercle blanc épais** : la position au premier instant ; **flèche blanche** : la position au dernier ;
- **couleur du trait** : le 3e axe (distance). Chaque segment prend la couleur de son point de départ, du
  sombre (loin) au clair (proche) : violet foncé, bleu, bleu-vert, vert, jaune. Le sens de l'axe se règle
  avec `proche` ;
- **cercles fins** : le 4e axe (taille), un cercle tous les 4 instants (8 pour 32 instants), d'autant plus
  grand que la valeur est grande, de la même couleur que le trait à cet endroit ;
- avec 2 axes seulement (x, y), le trait est bleu uni et il n'y a pas de cercles ; avec 3 axes, pas de
  cercles ;
- sous la grille, les courbes de tous les axes dans le temps, avec la même légende.

Exemple, les Gestes (x, y, distance et surface de la main, de 0 à 100, sur 32 instants) :

```json
"affichage": {"type": "trajectoire", "taille": 8, "axes": ["x", "y", "distance", "surface"],
              "instants": 32, "ordre": "entrelace"}
```

La cohérence entre `longueur` et l'affichage est vérifiée au chargement, avec un message clair. Une clé
inconnue, par exemple une faute de frappe comme `mirroir_gauche_droite`, est **signalée** au lancement, dans le
terminal et dans les messages de la fenêtre, avec la liste des clés possibles : elle n'est jamais ignorée
en silence.

**Miroirs d'affichage (grille et trajectoire).** Un capteur tourné vers le haut voit la main **par en dessous** : son
image brute paraît inversée à qui regarde la carte par au-dessus, comme si la main était derrière la carte.
`miroir_gauche_droite` échange la gauche et la droite (symétrie par rapport à l'axe **vertical** de la
grille : la colonne x s'affiche en 7 − x) ; `miroir_haut_bas` échange le haut et le bas (symétrie par
rapport à l'axe **horizontal** : la ligne y s'affiche en 7 − y) ; les deux ensemble font un demi-tour. Les deux cases « miroir ↔ » et
« miroir ↕ » sous la grille font la même chose en direct. Pour une trajectoire, la position x s'affiche en
`valeur_max` − x, et y en `valeur_max` − y. **Seul l'affichage change** : les signaux
enregistrés restent exactement ceux de la carte, et NanoEdge n'y voit aucune différence. Pour trouver le
bon réglage : déplacer la main vers sa droite, puis vers l'avant, et cocher ce qu'il faut pour que l'écran
suive ; reporter ensuite le résultat dans le profil.


## La reconnaissance

En mode reconnaissance, chaque firmware écrit le résultat à sa façon. La section `reconnaissance` du profil
décrit ces lignes par une **expression régulière** (syntaxe Python) : le groupe `(?P<classe>…)` donne la
classe reconnue, le groupe facultatif `(?P<confiance>…)` sa confiance en %. Exemple, la table qui écoute :

```json
"reconnaissance": {
  "motif": "^TAPE\\s+(?P<classe>\\S+)(?:\\s+(?P<confiance>\\d+)%)?",
  "rejet": ["-", "?", "autre"],
  "demo_ligne": "TAPE {classe} {confiance}%   ({probas})",
  "touches": {"h": "menu", "r": "cadence mesurée"},
  "astuce": "firmware en APP_MODE 1 : une ligne TAPE par tape."
}
```

Dans un fichier JSON, chaque `\` d'une expression régulière s'écrit `\\`.

| Clé | Rôle | Défaut |
|---|---|---|
| `motif` | expression régulière cherchée dans chaque ligne ; groupe `classe` (obligatoire, sauf `classe` fixe), groupe `confiance` (facultatif) | obligatoire (ou `regles`) |
| `classe` | classe fixe, quand le motif n'a pas de groupe `classe` (une ligne « ALARME ») | aucune |
| `complement` | `true` : la confiance vaut 100 − le nombre lu (la carte donne la probabilité de l'autre classe) | `false` |
| `regles` | plusieurs règles `{"motif", "classe", "complement"}`, essayées dans l'ordre ; la première qui trouve gagne | une seule : `motif` |
| `rejet` | classes qui veulent dire « rien de reconnu » : affichées en gris | `["-", "?"]` |
| `probas` | motif des couples « classe pourcentage » de la ligne (2 groupes) ; seules les classes du profil sont gardées | `([A-Za-z_][\w-]*) (\d+)%` |
| `demo_ligne` | modèle d'une ligne simulée pour `--demo` : `{classe}`, `{confiance}`, `{probas}`, `{p_<classe>}` ; ou un modèle par classe `{"normal": "…", "anomalie": "…"}` | `{classe} {confiance}%   ({probas})` |
| `touches` | touches utiles du firmware, `{"d": "affichage en direct"}` : un bouton chacune (`" "` = Espace) | aucune |
| `astuce` | texte affiché dans l'onglet : mode de la carte, touche à envoyer… | aucun |

Exemple à plusieurs règles, la Sentinelle : la carte affiche la probabilité de la classe *normal* et ajoute
`ALARME` quand la scène change ; la règle la plus précise vient en premier.

```json
"regles": [
  {"motif": "!!! ALARME.*?(?:proba normal|similarite)\\s+(?P<confiance>\\d+)%", "classe": "anomalie", "complement": true},
  {"motif": "(?:proba normal|similarite)\\s+(?P<confiance>\\d+)%.*ALARME", "classe": "anomalie", "complement": true},
  {"motif": "(?:proba normal|similarite)\\s+(?P<confiance>\\d+)%", "classe": "normal"}
]
```

Une ligne qui ne correspond à aucune règle est traitée comme en collecte : message de la carte (`# …`),
signal CSV, ou ignorée. Les fautes de frappe dans les clés sont signalées au lancement.

## Ajouter un projet

1. Copier le profil le plus proche dans `profils/`, puis adapter les classes, la longueur du signal et
   l'affichage au firmware.
2. Écrire la section `reconnaissance` d'après une ligne de résultat réelle de la carte (Tera Term).
3. Essayer avec `--demo` (les lignes simulées doivent être reconnues), puis avec la carte.

## Tests

```bash
cd tests && make test
```

Sans carte : profils, lignes de résultat réelles des cinq firmwares, démo, collecte en ligne de commande
avec une fausse carte, débit série et, avec un affichage, l'interface graphique (quatre types d'affichage,
onglet Reconnaissance). Fonctionne sous Linux, WSL2 et Windows (MSYS2 UCRT64 :
`pacman -S make mingw-w64-ucrt-x86_64-python mingw-w64-ucrt-x86_64-tk`).

## Licence

MIT (voir [`LICENSE`](LICENSE)).
