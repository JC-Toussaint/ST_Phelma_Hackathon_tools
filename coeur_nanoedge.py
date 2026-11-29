#!/usr/bin/env python3
"""
coeur_nanoedge.py - Cœur de l'outil générique NanoEdge AI du hackathon ST × Phelma (sans interface).

Collecte : en mode collecte, les cartes envoient toutes le même genre de texte sur la liaison série :
    # message pour l'humain
    v0,v1,...,vN-1          un signal = une ligne CSV d'entiers (une ligne = un exemple NanoEdge)
NanoEdge AI Studio (classification N classes) attend UN FICHIER PAR CLASSE, une ligne par signal :
c'est ce que produit ce module, quel que soit le projet.

Reconnaissance : en mode reconnaissance, chaque carte écrit le résultat à sa façon (« TAPE zone3 95% »,
« @GESTE,droite,93,… »). Le profil décrit ces lignes par des expressions régulières (Recognizer).

Ce qui change d'un projet à l'autre (classes, longueur du signal, affichage, lignes de résultat) est décrit
dans un PROFIL (fichier JSON), voir README.md.

Contenu : Profile (chargement et vérification du profil), parse_line, Recognizer (lignes de résultat),
ClassFiles (fichiers CSV par classe : comptage, ajout, annulation de la dernière passe), SerialSource et
DemoSource (fils d'exécution qui envoient ("connected" | "line" | "error" | "disconnected", texte) dans
une file ; SerialSource.send() écrit vers la carte).
"""
import json
import math
import os
import random
import re
import threading
import time

try:
    import serial
except ImportError:          # la démo et les tests fonctionnent sans pyserial
    serial = None

DISPLAY_TYPES = ("grille", "courbes", "trajectoire", "brut")
PROFILE_KEYS = {"nom", "classes", "longueur", "affichage", "valeur_max", "par_passe", "bauds", "dossier",
                "conseil", "attente", "demo_signaux_par_s", "import", "reconnaissance"}
RECO_KEYS = {"motif", "classe", "complement", "regles", "rejet", "probas", "demo_ligne", "touches", "astuce"}
RULE_KEYS = {"motif", "classe", "complement"}
BAUD_RATES = (9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600)
DEFAULT_BAUD = 115200
DISPLAY_KEYS = {"grille": {"type", "taille", "trames", "min", "miroir_gauche_droite", "miroir_haut_bas",
                           "proche", "fond", "mm_par_unite", "ecart_min"},
                "courbes": {"type", "axes", "instants", "ordre"},
                "trajectoire": {"type", "axes", "instants", "ordre", "taille", "proche",
                                "miroir_gauche_droite", "miroir_haut_bas"},
                "brut": {"type"}}


class ProfileError(ValueError):
    pass


class Profile:
    """Profil de collecte d'un projet (fichier JSON). Champs :
        nom          nom du projet (titre de la fenêtre)
        classes      liste des classes = noms des fichiers CSV (pierre -> pierre.csv)
        longueur     nombre de valeurs par signal (0 = ne pas vérifier)
        affichage    {"type": "grille", "taille": 8, "trames": 8, "min": 20}  (+ options, voir README)
                     {"type": "courbes", "axes": ["x", "y", ...], "instants": 32, "ordre": "entrelace"|"par_axe"}
                     {"type": "trajectoire", "taille": 8, "axes": ["x", "y", "distance", "surface"], "instants": 32}
                         chemin d'un objet sur une grille : axes 1 et 2 = position (0..valeur_max),
                         axe 3 facultatif = distance (couleur), axe 4 facultatif = taille (cercles)
                     {"type": "brut"}
        valeur_max   valeur maximale d'une mesure (100 par défaut) : échelle des couleurs et des courbes
        par_passe    signaux enregistrés par passe (300 par défaut)
        bauds        débit de la liaison série (115200 par défaut)
        dossier      dossier des CSV, relatif au fichier de profil ("." par défaut)
        conseil      texte affiché pendant la collecte (facultatif) ; ou {"classe": "texte", ...}
        import       comment importer les CSV dans NanoEdge AI Studio (facultatif, affiché à la fin)
        attente      début des messages de la carte qui se répètent sans rien apprendre ("En attente") ;
                     "" = la carte envoie des signaux en continu (la démo n'a pas de phase d'attente)
        demo_signaux_par_s   rythme des signaux simulés (--demo), 5 par défaut
        reconnaissance       lignes de résultat de la carte en mode reconnaissance (facultatif) :
                     {"motif": "^TAPE\\s+(?P<classe>\\S+)\\s+(?P<confiance>\\d+)%", "rejet": ["-", "?"]}
                     voir Recognizer et README.md
    """

    def __init__(self, data, base_dir="."):
        if not isinstance(data, dict):
            raise ProfileError("le profil doit être un objet JSON")
        self.raw = data
        self.base_dir = os.path.abspath(base_dir)
        # Clés inconnues (faute de frappe, ou profil plus récent que l'outil) : signalées, pas ignorées en silence
        self.warnings = [f"clé inconnue « {k} » ignorée (clés possibles : {', '.join(sorted(PROFILE_KEYS))})"
                         for k in data if k not in PROFILE_KEYS]
        self.name = str(data.get("nom", "Collecte NanoEdge"))
        classes = data.get("classes")
        if not isinstance(classes, list) or not classes or not all(isinstance(c, str) and c for c in classes):
            raise ProfileError("« classes » : liste non vide de noms (ex. [\"pierre\", \"feuille\", \"ciseaux\"])")
        bad = [c for c in classes if any(ch in c for ch in '/\\:*?"<>|') or c.strip() != c]
        if bad:
            raise ProfileError(f"« classes » : noms inutilisables comme noms de fichiers : {bad}")
        if len(set(classes)) != len(classes):
            raise ProfileError("« classes » : un nom apparaît deux fois")
        self.classes = classes
        self.length = int(data.get("longueur", 0))
        if self.length < 0:
            raise ProfileError("« longueur » doit être positive (0 = ne pas vérifier)")
        self.value_max = float(data.get("valeur_max", 100))
        self.per_pass = int(data.get("par_passe", 300))
        self.baud = int(data.get("bauds", DEFAULT_BAUD))
        if self.baud <= 0:
            raise ProfileError("« bauds » doit être un débit positif (115200 par défaut)")
        self.out_dir = os.path.normpath(os.path.join(self.base_dir, str(data.get("dossier", "."))))
        advice = data.get("conseil", "")
        if isinstance(advice, dict):
            self.advice_by_class = {str(k): str(v) for k, v in advice.items()}
            self.advice = ""
            self.warnings += [f"« conseil » : classe inconnue « {k} »" for k in advice if k not in classes]
        else:
            self.advice_by_class = {}
            self.advice = str(advice)
        self.import_hint = str(data.get("import", ""))
        self.waiting_prefix = str(data.get("attente", "En attente"))
        self.demo_rate = float(data.get("demo_signaux_par_s", 5))
        reco = data.get("reconnaissance")
        self.recognizer = Recognizer(reco, self.classes, self.warnings) if reco is not None else None
        disp = data.get("affichage", {"type": "brut"})
        if not isinstance(disp, dict) or disp.get("type") not in DISPLAY_TYPES:
            raise ProfileError(f"« affichage.type » : un de {DISPLAY_TYPES}")
        self.display = disp["type"]
        self.warnings += [f"« affichage » : clé inconnue « {k} » ignorée pour le type {self.display} "
                          f"(clés possibles : {', '.join(sorted(DISPLAY_KEYS[self.display]))})"
                          for k in disp if k not in DISPLAY_KEYS[self.display]]
        if self.display == "grille":
            self.grid = int(disp.get("taille", 8))
            self.frames = int(disp.get("trames", 1))
            self.grid_min = float(disp.get("min", 0))
            # Miroirs d'AFFICHAGE seulement (les signaux enregistrés ne changent pas) : le capteur voit la
            # main par en dessous, et l'image brute paraît inversée à qui regarde la carte par au-dessus.
            # gauche_droite = symétrie par rapport à l'axe vertical (colonne x -> taille-1-x) ;
            # haut_bas      = symétrie par rapport à l'axe horizontal (ligne y -> taille-1-y).
            self.flip_x = bool(disp.get("miroir_gauche_droite", False))
            self.flip_y = bool(disp.get("miroir_haut_bas", False))
            # Sens des valeurs : « grand » = une grande valeur est proche (PFC : 100 = sommet de la main) ;
            # « petit » = une petite valeur est proche (Sentinelle : valeur = distance). Le proche est clair.
            self.near = disp.get("proche", "grand")
            if self.near not in ("grand", "petit"):
                raise ProfileError("grille : « proche » = \"grand\" (grande valeur = proche) ou \"petit\" (valeur = distance)")
            # Valeur « rien » (case vide) : 0 par défaut si proche = grand, valeur_max si proche = petit.
            self.background = float(disp.get("fond", 0 if self.near == "grand" else self.value_max))
            mm = disp.get("mm_par_unite")
            self.mm_per_unit = float(mm) if mm else None          # distances en cm affichables
            em = disp.get("ecart_min")
            self.diff_min = float(em) if em else None             # scène de référence + vue des écarts
            if self.length and self.length != self.grid * self.grid * self.frames:
                raise ProfileError(f"grille : {self.frames} trames de {self.grid}x{self.grid} = "
                                   f"{self.grid * self.grid * self.frames} valeurs, mais « longueur » = {self.length}")
        elif self.display in ("courbes", "trajectoire"):
            kind = self.display
            axes = disp.get("axes")
            if not isinstance(axes, list) or not axes:
                raise ProfileError(f"{kind} : « axes » = liste des noms des axes")
            if kind == "trajectoire" and not 2 <= len(axes) <= 4:
                raise ProfileError("trajectoire : « axes » = 2 à 4 noms : x, y, puis distance et taille (facultatifs)")
            self.axes = [str(a) for a in axes]
            self.samples = int(disp.get("instants", 0))
            self.order = disp.get("ordre", "entrelace")
            if self.order not in ("entrelace", "par_axe"):
                raise ProfileError(f"{kind} : « ordre » = \"entrelace\" (x0,y0,x1,y1...) ou \"par_axe\" (x0,x1...,y0,y1...)")
            if self.samples < 2:
                raise ProfileError(f"{kind} : « instants » = nombre d'instants par axe (au moins 2)")
            if self.length and self.length != self.samples * len(self.axes):
                raise ProfileError(f"{kind} : {self.samples} instants x {len(self.axes)} axes = "
                                   f"{self.samples * len(self.axes)} valeurs, mais « longueur » = {self.length}")

            if kind == "trajectoire":
                # Grille de fond (taille x taille cases) ; les positions 0..valeur_max couvrent toute la grille.
                self.grid = int(disp.get("taille", 8))
                if self.grid < 1:
                    raise ProfileError("trajectoire : « taille » = nombre de cases par côté de la grille")
                self.flip_x = bool(disp.get("miroir_gauche_droite", False))
                self.flip_y = bool(disp.get("miroir_haut_bas", False))
                # Axe 3 (distance) : « petit » = une petite valeur est proche (défaut), « grand » = l'inverse.
                self.near = disp.get("proche", "petit")
                if self.near not in ("grand", "petit"):
                    raise ProfileError("trajectoire : « proche » = \"petit\" (petite valeur = proche) ou \"grand\"")

    @classmethod
    def load(cls, path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except OSError as e:
            raise ProfileError(f"profil illisible : {e}") from e
        except json.JSONDecodeError as e:
            raise ProfileError(f"{path} : JSON invalide (ligne {e.lineno}) : {e.msg}") from e
        return cls(data, os.path.dirname(os.path.abspath(path)))

    # ---- découpage d'un signal pour l'affichage ----
    def display_order(self, flip_x=None, flip_y=None):
        """Indices des zones dans l'ordre d'affichage (ligne par ligne), miroirs appliqués."""
        fx = self.flip_x if flip_x is None else flip_x
        fy = self.flip_y if flip_y is None else flip_y
        g = self.grid
        return [(g - 1 - y if fy else y) * g + (g - 1 - x if fx else x) for y in range(g) for x in range(g)]

    def grid_frames(self, values):
        """Liste des trames (listes de taille*taille valeurs), de la plus ancienne à la plus récente."""
        n = self.grid * self.grid
        return [values[i:i + n] for i in range(0, len(values) - n + 1, n)]

    def curves(self, values):
        """Liste des courbes, une par axe (listes de valeurs dans l'ordre du temps)."""
        k = len(self.axes)
        if self.order == "entrelace":
            return [values[a::k] for a in range(k)]
        t = len(values) // k
        return [values[a * t:(a + 1) * t] for a in range(k)]

    def trajectory(self, values, flip_x=None, flip_y=None):
        """Trajectoire : liste de points (x, y, proche, taille) dans l'ordre du temps. x et y vont de 0 à 1
        (miroirs d'affichage appliqués) ; proche va de 0 (loin) à 1 (proche) et taille de 0 à 1, ou None si
        le profil n'a pas ces axes."""
        fx = self.flip_x if flip_x is None else flip_x
        fy = self.flip_y if flip_y is None else flip_y
        c = self.curves(values)
        vmax = max(1e-9, self.value_max)

        def unit(v):
            return max(0.0, min(1.0, v / vmax))
        pts = []
        for i in range(min(len(cur) for cur in c)):
            x, y = unit(c[0][i]), unit(c[1][i])
            near = None
            if len(c) > 2:
                near = unit(c[2][i]) if self.near == "grand" else 1.0 - unit(c[2][i])
            size = unit(c[3][i]) if len(c) > 3 else None
            pts.append((1.0 - x if fx else x, 1.0 - y if fy else y, near, size))
        return pts

    def is_background(self, v):
        """Grille : la zone ne voit rien (case vide) ?"""
        return v <= self.background if self.near == "grand" else v >= self.background

    def closeness(self, v):
        """Grille : 0 (loin) .. 1 (proche), pour les couleurs ; None pour une case vide."""
        if self.is_background(v):
            return None
        span = max(1e-9, self.value_max - self.grid_min)
        t = (v - self.grid_min) / span
        return max(0.0, min(1.0, t if self.near == "grand" else 1.0 - t))

    def active_count(self, values):
        """Grille : nombre de zones actives dans la trame la plus récente (pas vides, et au-dessus de « min »
        si proche = grand)."""
        if self.display != "grille":
            return None
        last = values[-self.grid * self.grid:]
        if self.near == "petit":
            return sum(1 for v in last if not self.is_background(v))
        return sum(1 for v in last if not self.is_background(v) and v >= self.grid_min)

    def mean_frame(self, values):
        """Grille : moyenne des trames du signal, zone par zone (moins de bruit qu'une seule trame)."""
        frames = self.grid_frames(values)
        return [sum(f[i] for f in frames) / len(frames) for i in range(self.grid * self.grid)]

    def diff_zones(self, cur, ref):
        """Grille : écart de chaque zone par rapport à une scène de référence (deux trames moyennes).
        +1 = plus proche qu'avant (quelque chose est apparu), -1 = plus loin (disparu), 0 = sous ecart_min."""
        out = []
        for v, r in zip(cur, ref):
            d = (v - r) if self.near == "grand" else (r - v)      # > 0 : plus proche
            out.append(1 if d > self.diff_min else -1 if d < -self.diff_min else 0)
        return out

    def advice_for(self, cls):
        return self.advice_by_class.get(cls, self.advice)


def parse_line(line, expected_len=0):
    """('msg', texte) pour une ligne « # ... », ('signal', [nombres]) pour une ligne CSV de la bonne
    longueur, ('bad', raison) pour une ligne CSV de mauvaise longueur, None sinon."""
    line = line.strip()
    if not line:
        return None
    if line.startswith("#"):
        return ("msg", line.lstrip("#").strip())
    parts = line.split(",")
    try:
        values = [int(v) for v in parts]
    except ValueError:
        try:
            values = [float(v) for v in parts]
        except ValueError:
            return None
    if expected_len and len(values) != expected_len:
        return ("bad", f"{len(values)} valeurs au lieu de {expected_len}")
    return ("signal", values)


class Recognizer:
    r"""Lignes de résultat d'une carte en mode reconnaissance, décrites dans le profil (« reconnaissance ») :

        motif       expression régulière cherchée dans la ligne ; groupe (?P<classe>…) = classe reconnue,
                    groupe (?P<confiance>…) facultatif = confiance en %
        classe      classe fixe quand le motif n'a pas de groupe « classe » (ex. une ligne « ALARME »)
        complement  true : la confiance vaut 100 − le nombre lu (la carte donne la probabilité de l'autre classe)
        regles      plusieurs règles {"motif", "classe", "complement"}, essayées dans l'ordre (la 1re gagne)
        rejet       classes qui veulent dire « rien de reconnu » (affichées en gris), ["-", "?"] par défaut
        probas      motif des couples « classe pourcentage » de la ligne, (\w[\w-]*) (\d+)% par défaut
        demo_ligne  modèle de ligne pour --demo : {classe}, {confiance}, {probas}, {p_<classe>} ;
                    ou un modèle par classe {"normal": "…", "anomalie": "…"}
        touches     touches utiles à envoyer à la carte, {"d": "affichage en direct"} : un bouton chacune
        astuce      texte affiché dans l'onglet (mode de la carte à choisir, touche à taper…)
    """

    DEFAULT_PROBAS = r"([A-Za-z_][\w-]*) (\d+(?:\.\d+)?)%"

    def __init__(self, data, classes, warnings=None):
        warnings = warnings if warnings is not None else []
        if not isinstance(data, dict):
            raise ProfileError("« reconnaissance » doit être un objet JSON")
        warnings += [f"« reconnaissance » : clé inconnue « {k} » ignorée (clés possibles : "
                     f"{', '.join(sorted(RECO_KEYS))})" for k in data if k not in RECO_KEYS]
        self.classes = list(classes)
        rules = data.get("regles")
        if rules is None:
            if "motif" not in data:
                raise ProfileError("« reconnaissance » : « motif » (ou « regles ») est obligatoire")
            rules = [{k: data[k] for k in RULE_KEYS if k in data}]
        elif not isinstance(rules, list) or not rules:
            raise ProfileError("« reconnaissance.regles » : liste non vide de {\"motif\": …}")
        self.rules = []
        for i, r in enumerate(rules):
            where = f"« reconnaissance », règle {i + 1}"
            if not isinstance(r, dict) or "motif" not in r:
                raise ProfileError(f"{where} : « motif » obligatoire")
            warnings += [f"{where} : clé inconnue « {k} » ignorée" for k in r if k not in RULE_KEYS]
            try:
                rx = re.compile(r["motif"])
            except re.error as e:
                raise ProfileError(f"{where} : motif invalide ({e})") from e
            fixed = r.get("classe")
            if fixed is None and "classe" not in rx.groupindex:
                raise ProfileError(f"{where} : le motif doit avoir un groupe (?P<classe>…), ou la règle une "
                                   "« classe » fixe")
            self.rules.append((rx, fixed, bool(r.get("complement", False))))
        self.reject = [str(x) for x in data.get("rejet", ["-", "?"])]
        try:
            self.probas_rx = re.compile(data.get("probas", self.DEFAULT_PROBAS))
        except re.error as e:
            raise ProfileError(f"« reconnaissance.probas » : motif invalide ({e})") from e
        if self.probas_rx.groups != 2:
            raise ProfileError("« reconnaissance.probas » : le motif doit avoir 2 groupes (classe, pourcentage)")
        self.demo_line = data.get("demo_ligne", "{classe} {confiance}%   ({probas})")
        self.keys = {str(k): str(v) for k, v in (data.get("touches") or {}).items()}
        self.hint = str(data.get("astuce", ""))

    def parse(self, line):
        """Résultat {"classe", "confiance" (int ou None), "probas" {classe: %}, "rejet", "ligne"} ou None."""
        line = line.strip()
        if not line:
            return None
        for rx, fixed, complement in self.rules:
            m = rx.search(line)
            if not m:
                continue
            cls = fixed if fixed is not None else m.group("classe")
            conf = None
            if "confiance" in rx.groupindex and m.group("confiance") is not None:
                conf = int(round(float(m.group("confiance"))))
                if complement:
                    conf = 100 - conf
            probas = {}
            for name, pct in self.probas_rx.findall(line):
                if name in self.classes:
                    probas[name] = int(round(float(pct)))
            return {"classe": cls, "confiance": conf, "probas": probas, "rejet": cls in self.reject, "ligne": line}
        return None

    def demo(self, rng=random):
        """Une ligne de résultat simulée au format de la carte (pour --demo)."""
        cls = rng.choice(self.classes)
        conf = rng.randint(60, 99)
        rest = [rng.random() for _ in self.classes]
        others = sum(r for c, r in zip(self.classes, rest) if c != cls) or 1.0
        probas = {c: conf if c == cls else int((100 - conf) * r / others) for c, r in zip(self.classes, rest)}
        tpl = self.demo_line.get(cls, next(iter(self.demo_line.values()))) if isinstance(self.demo_line, dict) \
            else self.demo_line
        fields = {"classe": cls, "confiance": conf, "probas": " ".join(f"{c} {p}%" for c, p in probas.items())}
        fields.update({f"p_{c}": p for c, p in probas.items()})
        try:
            return tpl.format(**fields)
        except (KeyError, IndexError, ValueError) as e:
            raise ProfileError(f"« reconnaissance.demo_ligne » : champ inconnu {e} "
                               f"(possibles : {', '.join(sorted(fields))})") from e


class ClassFiles:
    """Un fichier CSV par classe dans un dossier : comptage, ajout par passe, annulation de la dernière passe,
    suppression du dernier signal (pendant ou après la passe). L'annulation et la suppression tronquent le
    fichier à une taille mémorisée (début de la passe ou du signal) : rien d'autre n'est touché."""

    def __init__(self, out_dir, classes):
        self.out_dir = out_dir
        self.classes = list(classes)
        self.current = None          # (classe, fichier ouvert, taille avant la passe, nb ajoutés)
        self.undo_info = None        # (chemin, taille avant la passe, nb)
        self.starts = []             # position de début de chaque signal de la passe en cours ou de la dernière

    def path(self, cls):
        return os.path.join(self.out_dir, f"{cls}.csv")

    def count(self, cls):
        p = self.path(cls)
        if not os.path.exists(p):
            return 0
        with open(p, "rb") as f:
            return sum(1 for line in f if line.strip())

    def counts(self):
        return {c: self.count(c) for c in self.classes}

    def start_pass(self, cls):
        if cls not in self.classes:
            raise ValueError(f"classe inconnue : {cls}")
        self.end_pass()
        os.makedirs(self.out_dir, exist_ok=True)
        p = self.path(cls)
        size = os.path.getsize(p) if os.path.exists(p) else 0
        if size:                                     # fichier sans fin de ligne finale : on la rajoute
            with open(p, "rb") as f:
                f.seek(-1, os.SEEK_END)
                if f.read(1) not in (b"\n", b"\r"):
                    with open(p, "ab") as g:
                        g.write(b"\n")
                    size += 1
        self.current = [cls, open(p, "a", newline="\n", encoding="ascii"), size, 0]
        self.starts = []
        self._end = size                             # taille du fichier, suivie à chaque ajout ou retrait

    def add(self, values):
        if not self.current:
            raise RuntimeError("aucune passe en cours")
        line = ",".join(str(v) for v in values) + "\n"
        self.starts.append(self._end)
        self._end += len(line)                       # ascii, fin de ligne "\n" : 1 caractère = 1 octet
        self.current[1].write(line)
        self.current[3] += 1
        return self.current[3]

    def end_pass(self):
        """Termine la passe en cours ; retourne (classe, nb ajoutés) ou None."""
        if not self.current:
            return None
        cls, f, size, n = self.current
        f.close()
        self.current = None
        self.undo_info = (self.path(cls), size, n) if n else None
        return cls, n

    def remove_last(self):
        """Retire le dernier signal de la passe en cours ou, sinon, de la dernière passe terminée (sans
        remonter avant son début) ; retourne (classe, nb restant dans la passe) ou None."""
        if not self.starts or not (self.current or self.undo_info):
            return None
        pos = self._end = self.starts.pop()
        if self.current:
            f = self.current[1]
            f.flush()
            f.truncate(pos)                          # ouvert en ajout : l'écriture suivante repart de la fin
            self.current[3] -= 1
            return self.current[0], self.current[3]
        p, size, n = self.undo_info
        with open(p, "r+b") as f:
            f.truncate(pos)
        self.undo_info = (p, size, n - 1) if n > 1 else None
        return os.path.splitext(os.path.basename(p))[0], n - 1

    def undo(self):
        """Retire la dernière passe terminée ; retourne (nom du fichier, nb retirés) ou None."""
        if not self.undo_info or self.current:
            return None
        p, size, n = self.undo_info
        with open(p, "r+b") as f:
            f.truncate(size)
        self.undo_info = None
        self.starts = []
        return os.path.basename(p), n


# --------------------------------------------------------------------------- #
# Sources                                                                      #
# --------------------------------------------------------------------------- #
class SerialSource(threading.Thread):
    def __init__(self, port, baud, out_q):
        super().__init__(daemon=True)
        self.port, self.baud, self.q = port, baud, out_q
        self.stop_evt = threading.Event()
        self.ser = None
        self.lock = threading.Lock()

    def send(self, text):
        """Écrit du texte vers la carte (une touche du menu de la carte, par ex. « d ») ; False si fermé."""
        with self.lock:
            if self.ser is None:
                return False
            try:
                self.ser.write(text.encode("ascii", errors="replace"))
                return True
            except Exception as e:  # noqa: BLE001
                self.q.put(("error", f"Envoi vers la carte impossible : {e}"))
                return False

    def run(self):
        if serial is None:
            self.q.put(("error", "Module « pyserial » manquant : pip install pyserial"))
            return
        ser = None
        # Windows : « Accès refusé » tant qu'un programme garde le port ouvert ; on réessaie ~2 s.
        for attempt in range(10):
            try:
                ser = serial.Serial(self.port, self.baud, timeout=0.2)
                break
            except serial.SerialException as e:
                text = str(e)
                busy = any(s in text for s in ("PermissionError", "Acc", "denied", "busy"))
                if not busy or attempt == 9 or self.stop_evt.is_set():
                    msg = f"Ouverture de {self.port} impossible : {e}"
                    if busy:
                        msg += ("\n→ Le port est déjà utilisé par un autre programme : ferme Tera Term, une autre "
                                "fenêtre de collecte ou la console série de STM32CubeIDE, puis reconnecte.")
                    self.q.put(("error", msg))
                    return
                time.sleep(0.2)
        with self.lock:
            self.ser = ser
        self.q.put(("connected", f"{self.port} @ {self.baud} bauds"))
        try:
            while not self.stop_evt.is_set():
                raw = ser.readline()
                if raw:
                    self.q.put(("line", raw.decode("ascii", errors="ignore")))
        except Exception as e:  # noqa: BLE001
            self.q.put(("error", f"Liaison série perdue : {e}"))
        finally:
            with self.lock:
                self.ser = None
            ser.close()
            self.q.put(("disconnected", ""))

    def stop(self):
        self.stop_evt.set()


def demo_signal(profile, cls_index, t, rng=random):
    """Signal simulé, de forme différente pour chaque classe, adapté au type d'affichage du profil."""
    vmax = profile.value_max
    if profile.display == "grille":
        g = profile.grid
        frames = []
        for k in range(profile.frames):
            tk = t + k * 0.07
            cx = g / 2 - 0.5 + math.sin(tk * 1.3) * g / 8
            cy = g / 2 - 0.5 + math.cos(tk * 0.9) * g / 10
            rx = 1.0 + 0.9 * cls_index                    # chaque classe : une tache de forme différente
            ry = 1.0 + 0.9 * ((cls_index * 2) % 3)
            img = []
            for y in range(g):
                for x in range(g):
                    d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                    v = 0.0
                    if d <= 1.0:
                        lo = max(profile.grid_min, 0.2 * vmax)
                        v = lo + (vmax - lo) * (1.0 - d) + rng.uniform(-0.06, 0.06) * vmax
                    if profile.near == "petit":               # valeur = distance : décor fixe, objet devant
                        wall = vmax * (0.5 if y < g * 3 // 4 else 0.3 + 0.03 * (g - 1 - y))
                        v = wall * (1 - min(1.0, v / vmax) * 0.7) + rng.uniform(-0.01, 0.01) * vmax
                    img.append(int(max(0, min(vmax, v))))
            frames.append(img)
        return [v for fr in frames for v in fr]
    if profile.display == "trajectoire":
        # Un passage par classe : balayage vers la gauche, la droite, le haut, le bas, ou plongée sur place
        n, k = profile.samples, cls_index % 5
        dx, dy = [(-1, 0), (1, 0), (0, -1), (0, 1), (0, 0)][k]
        off = rng.uniform(-0.12, 0.12)
        cols = []
        for i in range(n):
            u = i / (n - 1)
            x = 0.5 + dx * (u - 0.5) * 0.85 + (off if dx == 0 else 0) + rng.uniform(-0.02, 0.02)
            y = 0.5 + dy * (u - 0.5) * 0.85 + (off if dy == 0 else 0) + rng.uniform(-0.02, 0.02)
            dip = math.sin(math.pi * u) if k == 4 else 0.0
            dist = 0.6 - 0.45 * dip + rng.uniform(-0.02, 0.02)        # 0 = proche
            size = 0.15 + 0.2 * dip
            row = [x, y, dist if profile.near == "petit" else 1 - dist, size][:len(profile.axes)]
            cols.append([int(max(0, min(vmax, v * vmax))) for v in row])
        if profile.order == "entrelace":
            return [v for row in cols for v in row]
        return [cols[i][a] for a in range(len(profile.axes)) for i in range(n)]
    if profile.display == "courbes":
        n_axes, n = len(profile.axes), profile.samples
        curves = []
        for a in range(n_axes):
            phase = cls_index * 1.7 + a * 0.9
            freq = 1 + (cls_index + a) % 3
            curves.append([int(max(0, min(vmax, vmax / 2 + vmax / 2.5 * math.sin(2 * math.pi * freq * i / n + phase)
                                          + rng.uniform(-0.04, 0.04) * vmax))) for i in range(n)])
        if profile.order == "entrelace":
            return [curves[a][i] for i in range(n) for a in range(n_axes)]
        return [v for c in curves for v in c]
    n = profile.length or 64
    return [int(max(0, min(vmax, vmax / 2 + vmax / 3 * math.sin(i * (cls_index + 1) * 2 * math.pi / n + t)
                           + rng.uniform(-0.05, 0.05) * vmax))) for i in range(n)]


class DemoSource(threading.Thread):
    """Simule une carte. Mode « collecte » : alternance « rien devant le capteur » (messages d'attente) et
    signaux de chaque classe, au rythme du profil. Mode « reconnaissance » : lignes de résultat au format
    du profil (« reconnaissance.demo_ligne »). Le mode peut changer en cours (attribut mode)."""

    def __init__(self, profile, out_q, rate=None, phase_s=4.0, idle_s=2.0, seed=None, mode="collecte"):
        super().__init__(daemon=True)
        self.p, self.q = profile, out_q
        self.rate = rate or profile.demo_rate
        self.phase_s, self.idle_s = phase_s, idle_s
        self.rng = random.Random(seed)
        self.stop_evt = threading.Event()
        self.mode = mode
        self.sent = []                               # ce que l'interface a « envoyé à la carte »

    def send(self, text):
        self.sent.append(text)
        self.q.put(("line", f"# demo : reçu « {text} »\n"))
        return True

    def _reco(self):
        while self.mode == "reconnaissance" and not self.stop_evt.is_set():
            self.q.put(("line", self.p.recognizer.demo(self.rng) + "\n"))
            t_end = time.monotonic() + max(0.3, 1.0 / max(self.rate, 0.1))
            while time.monotonic() < t_end and not self.stop_evt.is_set() and self.mode == "reconnaissance":
                time.sleep(0.05)

    def run(self):
        self.q.put(("connected", "DÉMO (données simulées)"))
        self.q.put(("line", f"# {self.p.name} : mode COLLECTE (demo)\n"))
        while not self.stop_evt.is_set():
            if self.mode == "reconnaissance" and self.p.recognizer:
                self.q.put(("line", f"# {self.p.name} : mode RECONNAISSANCE (demo)\n"))
                self._reco()
                if self.mode != "reconnaissance" and not self.stop_evt.is_set():
                    self.q.put(("line", f"# {self.p.name} : mode COLLECTE (demo)\n"))
                continue
            order = list(range(len(self.p.classes)))
            self.rng.shuffle(order)
            for k in ([None] if self.p.waiting_prefix else []) + order:
                if self.mode == "reconnaissance" and self.p.recognizer:
                    break
                t_end = time.monotonic() + (self.idle_s if k is None else self.phase_s)
                last_msg = 0.0
                while time.monotonic() < t_end and not self.stop_evt.is_set() and self.mode != "reconnaissance":
                    now = time.monotonic()
                    if k is None:
                        if now - last_msg >= 1.0:
                            self.q.put(("line", f"# {self.p.waiting_prefix} (demo : rien devant le capteur)\n"))
                            last_msg = now
                        time.sleep(0.05)
                    else:
                        sig = demo_signal(self.p, k, now, self.rng)
                        self.q.put(("line", ",".join(str(v) for v in sig) + "\n"))
                        time.sleep(1.0 / self.rate)
                if self.stop_evt.is_set():
                    break
        self.q.put(("disconnected", ""))

    def stop(self):
        self.stop_evt.set()
