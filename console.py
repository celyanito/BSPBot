"""Console de BSPBot : choisir la version du jeu, l'ami à encourager et les réglages, puis lancer le bot.

Les choix sont enregistrés dans config.local.json / config.legacy.local.json (jamais partagés sur GitHub).
Pendant la frappe : la commande s'écrit en vert, le choix en bleu. Tab complète, ↑/↓ rappellent l'historique.
"""
from __future__ import annotations

import cmd
import ctypes
import json
import os
import subprocess
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
PREFS = ICI / "console.local.json"
VERSIONS = {
    "unity": ("BlockStarPlanet (Unity)", ICI / "config.json"),
    "legacy": ("BlockStarPlanet Legacy", ICI / "config.legacy.json"),
}
OUI = ("oui", "o", "on", "1", "vrai", "actif")
NON = ("non", "n", "off", "0", "faux", "inactif")

# couleurs ANSI (activées pour la console Windows dans activer_couleurs)
VERT, BLEU, GRIS, ROUGE, JAUNE, GRAS, FIN = ("\x1b[92m", "\x1b[94m", "\x1b[90m", "\x1b[91m", "\x1b[93m",
                                            "\x1b[1m", "\x1b[0m")


def activer_couleurs():
    """Mode « terminal virtuel » de la console Windows : interprète les codes de couleur ANSI."""
    try:
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if k.GetConsoleMode(h, ctypes.byref(mode)):
            k.SetConsoleMode(h, mode.value | 0x0004)
    except Exception:
        pass


def lire(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def ecrire(p: Path, d: dict):
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fusion(base: dict, ajout: dict) -> dict:
    for k, v in ajout.items():
        base[k] = fusion(base.get(k, {}), v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return base


def est_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def choix(options: list[str], actuel: str) -> str:
    """Options côte à côte, l'option actuelle en vert, les autres en gris."""
    return "  ".join(f"{VERT}{GRAS}{o}{FIN}" if o == actuel else f"{GRIS}{o}{FIN}" for o in options)


class Console(cmd.Cmd):
    def __init__(self):
        super().__init__()
        self.version = lire(PREFS).get("version", "unity")
        self.historique: list[str] = []
        self.message = ""

    # ------------------------------------------------------------------ réglages
    @property
    def base(self) -> Path:
        return VERSIONS[self.version][1]

    @property
    def local(self) -> Path:
        return self.base.with_name(self.base.stem + ".local.json")

    def cfg(self) -> dict:
        return fusion(lire(self.base), lire(self.local))

    def regler(self, chemin: tuple, valeur):
        """Enregistre une valeur dans le fichier .local.json de la version choisie."""
        d = lire(self.local)
        noeud = d
        for k in chemin[:-1]:
            noeud = noeud.setdefault(k, {})
        noeud[chemin[-1]] = valeur
        ecrire(self.local, d)

    def change(self, texte: str):
        """Un réglage a changé : on réaffiche l'écran avec le message de confirmation."""
        self.message = f"{VERT}✓{FIN} {texte}"
        self.ecran()

    @staticmethod
    def booleen(arg: str):
        a = arg.strip().lower()
        return True if a in OUI else False if a in NON else None

    # ------------------------------------------------------------------ affichage
    def tableau(self):
        c = self.cfg()
        e, r = c.get("encouragements", {}), c.get("recompenses")
        enc = "oui" if e.get("actif") and e.get("ami") else "non"
        ami = e.get("ami")
        print(f"  {'jeu':<16}{choix(list(VERSIONS), self.version)}")
        print(f"  {'ami':<16}{VERT + GRAS + ami + FIN if ami else GRIS + '(personne)' + FIN}")
        print(f"  {'encouragements':<16}{choix(['oui', 'non'], enc)}")
        if r is not None:
            print(f"  {'récompenses':<16}{choix(['oui', 'non'], 'oui' if r.get('actif') else 'non')}"
                  f"{GRIS}   toutes les {r.get('intervalle_min', 120)} min{FIN}")
        else:
            print(f"  {'récompenses':<16}{GRIS}(Legacy seulement){FIN}")
        tours = c.get("reglages", {}).get("tours_par_monde", 3)
        print(f"  {'tours par monde':<16}{VERT}{GRAS}{tours}{FIN}")
        mondes = " / ".join(m.get("nom", "?") for m in c.get("mondes", []))
        print(f"  {'mondes':<16}{GRIS}{mondes}{FIN}")

    def ecran(self):
        os.system("cls")
        print(f"{GRAS}BSPBot{FIN} — console de commandes   {GRIS}(aide = liste des commandes){FIN}\n")
        self.tableau()
        print(f"\n  {VERT}lancer{FIN} {BLEU}[niveau] [minutes]{FIN}   "
              f"{GRIS}pendant le bot : F8 = pause / reprise, F9 maintenue = arrêt{FIN}")
        if self.message:
            print(f"\n  {self.message}")
            self.message = ""

    @property
    def invite(self) -> str:
        return f"\n{GRAS}BSPBot{FIN} [{BLEU}{self.version}{FIN}] > "

    # ------------------------------------------------------------------ saisie colorée
    def commandes(self) -> list[str]:
        return sorted(n[3:] for n in self.get_names() if n.startswith("do_"))

    def colorer(self, ligne: str) -> str:
        """Commande en vert (rouge si aucune ne commence ainsi), choix en bleu."""
        debut = len(ligne) - len(ligne.lstrip())
        reste = ligne[debut:]
        mot, sep, args = reste.partition(" ")
        if not mot:
            return ligne
        connue = any(c.startswith(mot.lower()) for c in self.commandes())
        couleur = VERT if connue else ROUGE
        return ligne[:debut] + couleur + mot + FIN + (sep + BLEU + args + FIN if sep else "")

    def completer(self, buf: str) -> str:
        mot, sep, args = buf.lstrip().partition(" ")
        if not sep:
            cands = [c for c in self.commandes() if c.startswith(mot.lower())]
            if len(cands) == 1:
                return cands[0] + " "
            if cands:
                print("\n  " + "  ".join(f"{VERT}{c}{FIN}" for c in cands))
            return buf
        fn = getattr(self, "complete_" + mot.lower(), None)
        if not fn:
            return buf
        dernier = args.split(" ")[-1] if args else ""
        cands = fn(dernier, buf, 0, 0)
        if len(cands) == 1:
            return buf[: len(buf) - len(dernier)] + cands[0] + " "
        if cands:
            print("\n  " + "  ".join(f"{BLEU}{c}{FIN}" for c in cands))
        return buf

    def lire_ligne(self) -> str:
        if not sys.stdin.isatty():
            ligne = sys.stdin.readline()
            if not ligne:
                raise EOFError
            print(self.invite + self.colorer(ligne.rstrip("\n")))
            return ligne.rstrip("\n")
        import msvcrt
        buf, pos, h = "", 0, len(self.historique)
        sys.stdout.write(self.invite)

        def dessiner():
            sys.stdout.write("\r" + self.invite.lstrip("\n") + self.colorer(buf) + "\x1b[K")
            if pos < len(buf):
                sys.stdout.write(f"\x1b[{len(buf) - pos}D")
            sys.stdout.flush()

        dessiner()
        while True:
            ch = msvcrt.getwch()
            if ch in ("\r", "\n"):
                sys.stdout.write("\n")
                if buf.strip():
                    self.historique.append(buf)
                return buf
            if ch == "\x03":
                raise KeyboardInterrupt
            if ch in ("\x00", "\xe0"):
                code = msvcrt.getwch()
                if code == "K":
                    pos = max(0, pos - 1)
                elif code == "M":
                    pos = min(len(buf), pos + 1)
                elif code == "G":
                    pos = 0
                elif code == "O":
                    pos = len(buf)
                elif code == "S" and pos < len(buf):
                    buf = buf[:pos] + buf[pos + 1:]
                elif code in ("H", "P") and self.historique:
                    h = max(0, h - 1) if code == "H" else min(len(self.historique), h + 1)
                    buf = self.historique[h] if h < len(self.historique) else ""
                    pos = len(buf)
            elif ch == "\x08":
                if pos:
                    buf, pos = buf[:pos - 1] + buf[pos:], pos - 1
            elif ch == "\x1b":
                buf, pos = "", 0
            elif ch == "\t":
                avant = buf
                buf = self.completer(buf)
                pos = len(buf)
                if buf == avant:
                    sys.stdout.write("\n" + self.invite.lstrip("\n"))
            elif ch.isprintable():
                buf, pos = buf[:pos] + ch + buf[pos:], pos + 1
            dessiner()

    def cmdloop(self, intro=None):
        self.ecran()
        while True:
            try:
                ligne = self.lire_ligne()
            except EOFError:
                break
            except KeyboardInterrupt:
                print()
                continue
            if self.onecmd(ligne):
                break

    def default(self, line):
        print(f"  {ROUGE}Commande inconnue : {line.split()[0]!r}.{FIN} Tape {VERT}aide{FIN}.")

    def emptyline(self):
        pass

    # ------------------------------------------------------------------ commandes
    def do_aide(self, arg):
        """aide : liste des commandes"""
        lignes = [
            ("config", "", "réaffiche les réglages"),
            ("version", "unity|legacy", "choisit le jeu"),
            ("ami", "<pseudo>", "ami à encourager (pseudo exact)"),
            ("ami", "aucun", "n'encourage personne"),
            ("encouragements", "oui|non", "active / coupe les encouragements"),
            ("recompenses", "oui|non", "Legacy : récupère les récompenses (Plus › Récompenses)"),
            ("tours", "<n>", "tours par monde avant de changer (3 = règle de trois)"),
            ("lancer", "[niveau] [minutes]", "démarre le bot ; niveau = s'arrête au niveau suivant"),
            ("preparer", "", "met seulement les mondes dans « Joués Récemment »"),
            ("quitter", "", "ferme la console"),
        ]
        for c, a, t in lignes:
            gauche = f"{VERT}{c}{FIN} {BLEU}{a}{FIN}"
            print(f"  {gauche}{' ' * (34 - len(c) - len(a))}{GRIS}{t}{FIN}")

    def do_config(self, arg):
        """config : réaffiche les réglages"""
        self.ecran()

    def do_version(self, arg):
        """version unity|legacy : choisit le jeu"""
        v = arg.strip().lower()
        if v not in VERSIONS:
            print(f"  Choisis : {VERT}version{FIN} {BLEU}unity{FIN}   ou   {VERT}version{FIN} {BLEU}legacy{FIN}")
            return
        self.version = v
        ecrire(PREFS, fusion(lire(PREFS), {"version": v}))
        self.change(f"jeu : {BLEU}{VERSIONS[v][0]}{FIN}")

    def complete_version(self, text, *_):
        return [v for v in VERSIONS if v.startswith(text.lower())]

    def do_ami(self, arg):
        """ami <pseudo> | ami aucun : ami à encourager"""
        pseudo = " ".join(arg.split())
        if not pseudo:
            print(f"  Exemple : {VERT}ami{FIN} {BLEU}MonAmi123{FIN}   ou   {VERT}ami{FIN} {BLEU}aucun{FIN}")
            return
        if pseudo.lower() == "aucun":
            self.regler(("encouragements", "ami"), "")
            self.change("plus personne à encourager")
            return
        self.regler(("encouragements", "ami"), pseudo)
        self.regler(("encouragements", "actif"), True)
        self.change(f"ami à encourager : {BLEU}{pseudo}{FIN} {GRIS}(pseudo exact, majuscules comprises){FIN}")

    def complete_ami(self, text, *_):
        return [a for a in ("aucun",) if a.startswith(text.lower())]

    def do_encouragements(self, arg):
        """encouragements oui|non"""
        b = self.booleen(arg)
        if b is None:
            print(f"  {VERT}encouragements{FIN} {BLEU}oui{FIN}   ou   {VERT}encouragements{FIN} {BLEU}non{FIN}")
            return
        self.regler(("encouragements", "actif"), b)
        if b and not self.cfg().get("encouragements", {}).get("ami"):
            self.change(f"encouragements activés — choisis l'ami : {VERT}ami{FIN} {BLEU}<pseudo>{FIN}")
        else:
            self.change(f"encouragements {BLEU}{'activés' if b else 'coupés'}{FIN}")

    def complete_encouragements(self, text, *_):
        return [o for o in ("oui", "non") if o.startswith(text.lower())]

    def do_recompenses(self, arg):
        """recompenses oui|non (Legacy)"""
        if "recompenses" not in lire(self.base):
            print(f"  Les récompenses automatiques n'existent que pour Legacy ({VERT}version{FIN} {BLEU}legacy{FIN}).")
            return
        b = self.booleen(arg)
        if b is None:
            print(f"  {VERT}recompenses{FIN} {BLEU}oui{FIN}   ou   {VERT}recompenses{FIN} {BLEU}non{FIN}")
            return
        self.regler(("recompenses", "actif"), b)
        self.change(f"récompenses {BLEU}{'activées' if b else 'coupées'}{FIN}")

    complete_recompenses = complete_encouragements

    def do_tours(self, arg):
        """tours <n> : tours par monde"""
        try:
            n = int(arg)
            assert 1 <= n <= 20
        except (ValueError, AssertionError):
            print(f"  Exemple : {VERT}tours{FIN} {BLEU}3{FIN}   (entre 1 et 20)")
            return
        self.regler(("reglages", "tours_par_monde"), n)
        self.change(f"{BLEU}{n}{FIN} tours par monde" + (f"  {JAUNE}au-delà de 3, l'XP est divisée par 2{FIN}" if n > 3 else ""))

    def _bot(self, extra: list[str]):
        args = [str(ICI / "bsp_bot.py"), "--config", str(self.base)] + extra
        if self.version == "unity" and not est_admin():
            # BSP Unity tourne en administrateur : sans ces droits, Windows bloque les clics du bot
            print("  BSP Unity demande les droits administrateur : le bot s'ouvre dans une nouvelle fenêtre.")
            ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, subprocess.list2cmdline(args), str(ICI), 1)
            return
        print(f"\n  Mets {VERSIONS[self.version][0]} au premier plan.  F8 = pause / reprise, F9 maintenue = arrêt.\n")
        try:
            subprocess.run([sys.executable] + args, cwd=ICI)
        except KeyboardInterrupt:
            pass
        print(f"\n  {JAUNE}Bot arrêté.{FIN} Tape {VERT}lancer{FIN} pour repartir, {VERT}config{FIN} pour les réglages.")

    def do_lancer(self, arg):
        """lancer [niveau] [minutes] : démarre le bot"""
        extra = []
        for mot in arg.split():
            if mot.lower() == "niveau":
                extra.append("--niveau")
                continue
            try:
                extra += ["--minutes", str(float(mot.replace(",", ".")))]
            except ValueError:
                print(f"  Exemples : {VERT}lancer{FIN}   {VERT}lancer{FIN} {BLEU}niveau{FIN}   {VERT}lancer{FIN} {BLEU}90{FIN} "
                      f"{GRIS}(minutes){FIN}   {VERT}lancer{FIN} {BLEU}niveau 120{FIN}")
                return
        if "--niveau" in extra:
            print(f"  {GRIS}Le bot s'arrêtera dès que l'étoile du niveau actuel change sur « Tu reçois ».{FIN}")
        self._bot(extra)

    def complete_lancer(self, text, *_):
        return [o for o in ("niveau",) if o.startswith(text.lower())]

    def do_preparer(self, arg):
        """preparer : met les mondes dans « Joués Récemment » puis s'arrête"""
        self._bot(["--preparer-seulement"])

    def do_quitter(self, arg):
        """quitter"""
        return True

    do_q = do_exit = do_quit = do_quitter

    def do_help(self, arg):
        self.do_aide(arg)

    def get_names(self):
        # les alias (q, exit, quit, help) restent utilisables mais ne sont pas proposés
        return [n for n in super().get_names() if n not in ("do_q", "do_exit", "do_quit", "do_help")]

    def onecmd(self, line):
        mot, sep, reste = line.strip().partition(" ")
        return super().onecmd(mot.lower() + sep + reste)  # « Lancer », « AMI »… marchent aussi


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    activer_couleurs()
    try:
        Console().cmdloop()
    except KeyboardInterrupt:
        print()
