"""Console de BSPBot : choisir la version du jeu, l'ami à encourager et les réglages, puis lancer le bot.

Les choix sont enregistrés dans config.local.json / config.legacy.local.json (jamais partagés sur GitHub).
Tape « aide » pour la liste des commandes.
"""
from __future__ import annotations

import cmd
import ctypes
import json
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


class Console(cmd.Cmd):
    intro = ("\nBSPBot — console de commandes. Tape « aide » pour la liste, « lancer » pour démarrer.\n"
             "Pendant que le bot tourne : F8 = pause / reprise, F9 maintenue = arrêt (retour ici).")

    def __init__(self):
        super().__init__()
        self.version = lire(PREFS).get("version", "unity")
        self._invite()

    # ------------------------------------------------------------------ outils
    def _invite(self):
        self.prompt = f"\nBSPBot [{self.version}] > "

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

    @staticmethod
    def booleen(arg: str):
        a = arg.strip().lower()
        return True if a in OUI else False if a in NON else None

    def default(self, line):
        print(f"Commande inconnue : {line.split()[0]!r}. Tape « aide ».")

    def emptyline(self):
        pass

    # ------------------------------------------------------------------ commandes
    def do_aide(self, arg):
        """aide : liste des commandes"""
        print("""
  config                    affiche les réglages de la version choisie
  version unity|legacy      choisit le jeu (BlockStarPlanet Unity ou BlockStarPlanet Legacy)
  ami <pseudo>              ami à encourager (ex. : ami MonAmi123)
  ami aucun                 n'encourage personne
  encouragements oui|non    active / coupe les encouragements
  recompenses oui|non       Legacy : récupère les récompenses (Plus › Récompenses)
  tours <n>                 tours par monde avant de changer (3 = la règle de trois)
  lancer [minutes]          démarre le bot (sans durée = jusqu'à F9)
  preparer                  ajoute seulement les mondes à « Joués Récemment », puis s'arrête
  quitter                   ferme la console""")

    def do_config(self, arg):
        """config : affiche les réglages"""
        c = self.cfg()
        e, r = c.get("encouragements", {}), c.get("recompenses")
        print(f"  jeu             : {VERSIONS[self.version][0]}")
        print(f"  tours par monde : {c.get('reglages', {}).get('tours_par_monde', 3)}")
        print(f"  mondes          : " + " / ".join(m.get("nom", "?") for m in c.get("mondes", [])))
        ami = e.get("ami") or "(personne)"
        print(f"  encouragements  : {'oui' if e.get('actif') and e.get('ami') else 'non'} — ami : {ami}")
        if r is not None:
            print(f"  récompenses     : {'oui' if r.get('actif') else 'non'} (toutes les {r.get('intervalle_min', 120)} min)")

    def do_version(self, arg):
        """version unity|legacy : choisit le jeu"""
        v = arg.strip().lower()
        if v not in VERSIONS:
            print("Choisis : version unity   ou   version legacy")
            return
        self.version = v
        ecrire(PREFS, fusion(lire(PREFS), {"version": v}))
        self._invite()
        print(f"Jeu : {VERSIONS[v][0]}")

    def complete_version(self, text, *_):
        return [v for v in VERSIONS if v.startswith(text)]

    def do_ami(self, arg):
        """ami <pseudo> | ami aucun : ami à encourager"""
        pseudo = " ".join(arg.split())
        if not pseudo:
            print(f"Ami actuel : {self.cfg().get('encouragements', {}).get('ami') or '(personne)'}")
            return
        if pseudo.lower() == "aucun":
            self.regler(("encouragements", "ami"), "")
            print("Plus personne à encourager.")
            return
        self.regler(("encouragements", "ami"), pseudo)
        self.regler(("encouragements", "actif"), True)
        print(f"Le bot encouragera « {pseudo} » (pseudo exact, majuscules comprises).")

    def do_encouragements(self, arg):
        """encouragements oui|non"""
        b = self.booleen(arg)
        if b is None:
            print("encouragements oui   ou   encouragements non")
            return
        self.regler(("encouragements", "actif"), b)
        if b and not self.cfg().get("encouragements", {}).get("ami"):
            print("Activé, mais aucun ami choisi : tape  ami <pseudo>")
        else:
            print(f"Encouragements {'activés' if b else 'coupés'}.")

    def do_recompenses(self, arg):
        """recompenses oui|non (Legacy)"""
        if "recompenses" not in lire(self.base):
            print("Les récompenses automatiques n'existent que pour Legacy (version legacy).")
            return
        b = self.booleen(arg)
        if b is None:
            print("recompenses oui   ou   recompenses non")
            return
        self.regler(("recompenses", "actif"), b)
        print(f"Récompenses {'activées' if b else 'coupées'}.")

    def do_tours(self, arg):
        """tours <n> : tours par monde"""
        try:
            n = int(arg)
            assert 1 <= n <= 20
        except (ValueError, AssertionError):
            print("Exemple : tours 3   (entre 1 et 20)")
            return
        self.regler(("reglages", "tours_par_monde"), n)
        print(f"{n} tours par monde." + ("  (au-delà de 3, l'XP est divisée par 2)" if n > 3 else ""))

    def _bot(self, extra: list[str]):
        args = [str(ICI / "bsp_bot.py"), "--config", str(self.base)] + extra
        if self.version == "unity" and not est_admin():
            # BSP Unity tourne en administrateur : sans ces droits, Windows bloque les clics du bot
            print("BSP Unity demande les droits administrateur : le bot s'ouvre dans une nouvelle fenêtre.")
            ligne = subprocess.list2cmdline(args)
            ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, ligne, str(ICI), 1)
            return
        print(f"Mets {VERSIONS[self.version][0]} au premier plan. F8 = pause, F9 maintenue = arrêt.\n")
        try:
            subprocess.run([sys.executable] + args, cwd=ICI)
        except KeyboardInterrupt:
            pass
        print("\nBot arrêté.")

    def do_lancer(self, arg):
        """lancer [minutes] : démarre le bot"""
        extra = []
        if arg.strip():
            try:
                extra = ["--minutes", str(float(arg.replace(",", ".")))]
            except ValueError:
                print("Exemple : lancer   ou   lancer 90   (minutes)")
                return
        self._bot(extra)

    def do_preparer(self, arg):
        """preparer : met les mondes dans « Joués Récemment » puis s'arrête"""
        self._bot(["--preparer-seulement"])

    def do_quitter(self, arg):
        """quitter"""
        return True

    do_q = do_exit = do_quit = do_quitter
    do_help = do_aide


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        Console().cmdloop()
    except KeyboardInterrupt:
        print()
