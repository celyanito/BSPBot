"""BSPBot : boucle de parcours BlockStarPlanet (remplace autopknew1 / autopk_v2 de MacroTool).

Fonctionnement : une machine à états qui regarde l'écran (signatures de 1 ou 2 pixels), agit,
et recommence. Elle :
  - fait 3 tours d'un monde puis Maison, et entre dans la 2e carte de « Joués Récemment »
    (= l'autre monde : alternance voulue, plus de 3 tours d'affilée donne moins d'XP) ;
  - part au moment exact où le socle redevient rouge foncé (chrono lancé) ;
  - en cas de mort (pas de TERMINÉ 2,5 s après le mouvement) : flèche rouge → Recommencer ;
  - ferme le message « Tu es toujours là ? » où qu'il apparaisse ;
  - se sort des écrans inconnus (secours dans le parcours, clic dans le vide ailleurs) ;
  - écrit un journal (events.csv), des stats (stats.json) et des captures des anomalies.

F8 : pause demandée (bip grave) — prise à la fin du cycle de 3 tours, sur la liste des mondes
     (long bip grave) ; F8 à nouveau = reprise (bip aigu).
F9 maintenue ~0,5 s : arrêt immédiat (deux bips). Aussi : fichier STOP dans le dossier, ou --minutes.
Le jeu doit être en plein écran sur l'écran principal. Ne jamais envoyer Échap
(ça bascule le plein écran).

Tous les réglages (points à l'écran, couleurs, enchaînement des touches, titre de la fenêtre)
sont dans config.json ; calibrer.py aide à relever et vérifier les points sur un autre PC.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------- Win32
user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
winmm = ctypes.WinDLL("winmm")
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PerMonitorV2 : pixels physiques
winmm.timeBeginPeriod(1)

user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
gdi32.GetPixel.restype = wt.DWORD
gdi32.GetPixel.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
user32.GetForegroundWindow.restype = wt.HWND
user32.FindWindowW.restype = wt.HWND
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
user32.MapVirtualKeyW.restype = wt.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
CLR_INVALID = 0xFFFFFFFF

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _U)]


user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
KEYUP = 0x0002
MOUSE_LEFTDOWN, MOUSE_LEFTUP = 0x0002, 0x0004
VK: dict[str, int] = {}  # rempli par appliquer_config() avec les touches du mouvement
VK_SPECIALES = {"ESPACE": 0x20, "SPACE": 0x20, "MAJ": 0x10, "SHIFT": 0x10, "CTRL": 0x11,
                "GAUCHE": 0x25, "HAUT": 0x26, "DROITE": 0x27, "BAS": 0x28,
                "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28}
VK_F8 = 0x77  # pause / reprise
VK_F9 = 0x78  # arrêt (maintenu ~0,5 s)
kernel32 = ctypes.WinDLL("kernel32")


class Interruption(Exception):
    """Levée dans les attentes quand on demande pause ou arrêt (F8 / F9)."""


class Raccourcis:
    """Surveille F8/F9 dans un fil à part, pour réagir même au milieu d'un tour."""

    def __init__(self):
        import threading
        self.pause = False
        self.stop = False
        threading.Thread(target=self._boucle, daemon=True).start()

    def _boucle(self):
        f8_avant, f9_depuis = False, None
        while not self.stop:
            f8 = bool(user32.GetAsyncKeyState(VK_F8) & 0x8000)
            if f8 and not f8_avant:
                # self.pause = « pause voulue » : le bot la prend à la fin du cycle de 3 tours
                self.pause = not self.pause
                kernel32.Beep(500 if self.pause else 900, 150)  # grave = pause demandée, aigu = reprise
            f8_avant = f8
            if user32.GetAsyncKeyState(VK_F9) & 0x8000:
                f9_depuis = f9_depuis or time.time()
                if time.time() - f9_depuis > 0.5:
                    self.stop = True
                    bip_fin()
            else:
                f9_depuis = None
            time.sleep(0.03)

_dc = user32.GetDC(None)


def px(x: int, y: int) -> tuple[int, int, int]:
    c = gdi32.GetPixel(_dc, x, y)
    if c == CLR_INVALID:  # lecture impossible : ne doit jamais passer pour du blanc
        return -999, -999, -999
    return c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF


TOL_PLUS = 0  # marge ajoutée à toutes les tolérances (config « tolerance_plus », ex. couleurs relevées sur des JPEG)


def bip_fin():
    """Son de fin (le même que F9) : préparation finie, durée écoulée, arrêt demandé."""
    kernel32.Beep(700, 120); kernel32.Beep(400, 300)


def match(p, tol: int) -> bool:
    x, y, rgb = p
    tol += TOL_PLUS
    r, g, b = px(x, y)
    return (abs(r - (rgb >> 16 & 0xFF)) <= tol and abs(g - (rgb >> 8 & 0xFF)) <= tol
            and abs(b - (rgb & 0xFF)) <= tol)


def hexpx(x, y) -> str:
    r, g, b = px(x, y)
    return f"#{r:02X}{g:02X}{b:02X}"


def _send(inp: INPUT):
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


held: set[str] = set()


def key(name: str, down: bool):
    vk = VK[name]
    inp = INPUT(type=1)
    inp.u.ki = KEYBDINPUT(vk, user32.MapVirtualKeyW(vk, 0), 0 if down else KEYUP, 0, 0)
    _send(inp)
    (held.add if down else held.discard)(name)


def release_all():
    for k in list(VK):
        try:
            key(k, False)
        except Exception:
            pass


def click(x: int, y: int):
    user32.SetCursorPos(x, y)
    time.sleep(0.03)
    for flag in (MOUSE_LEFTDOWN, MOUSE_LEFTUP):
        inp = INPUT(type=0)
        inp.u.mi = MOUSEINPUT(0, 0, 0, flag, 0, 0)
        _send(inp)
        time.sleep(0.01)


def taper(texte: str):
    """Tape du texte caractère par caractère (Unicode : marche quel que soit le clavier)."""
    for ch in texte:
        for flag in (0x0004, 0x0004 | KEYUP):  # KEYEVENTF_UNICODE
            inp = INPUT(type=1)
            inp.u.ki = KEYBDINPUT(0, ord(ch), flag, 0, 0)
            _send(inp)
            time.sleep(0.02)


def precise_sleep(seconds: float):
    end = time.perf_counter() + seconds
    if seconds > 0.02:
        time.sleep(seconds - 0.015)
    while time.perf_counter() < end:
        pass


VK_ECHAP = 0x1B
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]


def fenetre_jeu():
    # classe_fenetre (config) : distingue BSP (UnityWndClass) de BSP Legacy (ApolloRuntimeContentWindow),
    # qui ont le même titre « BlockStarPlanet » et peuvent être ouverts en même temps
    return user32.FindWindowW(CLASSE or None, TITRE)


def jeu_devant() -> bool:
    if CLASSE:
        h = fenetre_jeu()
        return bool(h) and user32.GetForegroundWindow() == h
    return foreground_title() == TITRE


def etat_fenetre(h) -> tuple[bool, tuple[int, int, int, int], bool]:
    """(plein écran sur l'écran principal ?, rectangle, barre de titre ?)"""
    r = wt.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    rect = (r.left, r.top, r.right, r.bottom)
    titre = (user32.GetWindowLongW(h, -16) & 0x00C00000) == 0x00C00000  # WS_CAPTION
    return (rect == (0, 0, ECRAN_W, ECRAN_H) and not titre), rect, titre


def effacer_champ(n: int = 40):
    """Retour arrière n fois (vide un champ texte, quel que soit son contenu)."""
    for _ in range(n):
        for up in (0, KEYUP):
            inp = INPUT(type=1)
            inp.u.ki = KEYBDINPUT(0x08, user32.MapVirtualKeyW(0x08, 0), up, 0, 0)
            _send(inp)
        time.sleep(0.015)


def appuyer_echap():
    for up in (0, KEYUP):
        inp = INPUT(type=1)
        inp.u.ki = KEYBDINPUT(VK_ECHAP, user32.MapVirtualKeyW(VK_ECHAP, 0), up, 0, 0)
        _send(inp)
        time.sleep(0.05)


def foreground_title() -> str:
    h = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(h, buf, 256)
    return buf.value


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def inactivite_s() -> float:
    """Secondes depuis la dernière action clavier/souris de quelqu'un sur le PC."""
    i = _LASTINPUTINFO(ctypes.sizeof(_LASTINPUTINFO), 0)
    user32.GetLastInputInfo(ctypes.byref(i))
    return ((ctypes.windll.kernel32.GetTickCount() - i.dwTime) & 0xFFFFFFFF) / 1000.0


def mettre_jeu_devant() -> bool:
    """Met la fenêtre du jeu au premier plan, même si une autre fenêtre (console, navigateur…) est devant.
    Windows refuse SetForegroundWindow à un programme qui n'est pas au premier plan, sauf juste après
    une touche : on envoie Alt (appui + relâche, sans effet dans le jeu) avant."""
    h = fenetre_jeu()
    if not h:
        return False
    if user32.IsIconic(h):
        user32.ShowWindow(h, 9)  # SW_RESTORE
    user32.keybd_event(0x12, 0, 0, 0)  # Alt appuyé
    user32.keybd_event(0x12, 0, 2, 0)  # Alt relâché
    user32.SetForegroundWindow(h)
    time.sleep(0.6)
    return jeu_devant()


# ---------------------------------------------------------------- écran (réglages dans config.json)
ECRAN_W, ECRAN_H = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)  # écran principal, pixels physiques
CONFIG_DEFAUT = Path(__file__).with_name("config.json")
CLASSE = ""         # classe de la fenêtre du jeu (vide = titre seul)
ECHAP_PLEIN_ECRAN = True
ALTERNER_VIGNETTES = False
TRACE = False  # --trace : journalise chaque changement d'écran (mesure de la navigation)
REC: dict = {}      # récompenses automatiques (vide = désactivé)
CHOIX_JEU = None     # ([points], clic Parcours) de l'écran « À quoi veux-tu jouer ? » après Joue (partie privée)
LISTE_RETOUR = None  # (point du fond, clic) de la flèche de retour de la liste des mondes
PARTIE: dict = {}   # mode de la partie Ouverte / Privée (vide = pas géré, ex. Legacy)
VIP_BADGE: tuple = ("", (0, 0, 0, 0))  # image du badge VIP, zone de l'avatar où le chercher
ENC: dict = {}      # encouragements automatiques (vide = désactivé)
ETAT_ENC = Path(__file__).with_name("etat_encouragements.json")
NAV: dict = {}      # écrans hors parcours : nom → (signature, clic de sortie), dans l'ordre de priorité
DEHORS: list = []   # clics « à côté » pour fermer un menu inconnu, essayés à tour de rôle


def code_touche(nom: str) -> int:
    nom = nom.strip().upper()
    if len(nom) == 1 and ("A" <= nom <= "Z" or "0" <= nom <= "9"):
        return ord(nom)
    if nom in VK_SPECIALES:
        return VK_SPECIALES[nom]
    raise ValueError(f"touche inconnue dans config.json : {nom!r}")


def appliquer_config(path: Path = CONFIG_DEFAUT) -> dict:
    """Lit config.json et remplit les constantes d'écran (mises à l'échelle de l'écran réel)."""
    global POPUP, AMOI, AMOI_CLIC, CARTE2, JOUE, PARTEZ, MARQUES, SOCLE, SUIVANT, SUIVANT_PANNEAU
    global SUIVANT_PANNEAU_CLIC, REJOUER, MAISON, FLECHE, FLECHE_FOND, ENGRENAGE, RECOMMENCER
    global MENU_FOND, MENU_MAISON, MENU_MAISON_CLIC, VIDE, ECHECS_AVANT_SORTIE, TITRE, MOUVEMENT
    global CONNEXION, CONNEXION_CLIC, CLASSE, ECHAP_PLEIN_ECRAN, TOL_PLUS, ALTERNER_VIGNETTES
    global MONDES, GRILLE, RECHERCHER_CLIC, CHAMP_CLIC, LOUPE_CLIC, EFFACER, EFFACER_CLIC
    global ACCUEIL, ACCUEIL_CLIC
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    # réglages personnels (non partagés sur GitHub) : config.local.json remplace les valeurs de config.json
    local = Path(path).with_name(Path(path).stem + ".local.json")
    if local.exists():
        def fusion(base, ajout):
            for k, v in ajout.items():
                base[k] = fusion(base.get(k, {}), v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
            return base
        fusion(cfg, json.loads(local.read_text(encoding="utf-8")))
    ref_w, ref_h = cfg.get("resolution_reference", [1920, 1080])
    sx, sy = ECRAN_W / ref_w, ECRAN_H / ref_h
    pts = cfg["points"]

    def pt(nom):  # point de détection : (x, y, 0xRRGGBB)
        p = pts[nom]
        return round(p["x"] * sx), round(p["y"] * sy), int(p["couleur"].lstrip("#"), 16)

    def clic(nom):  # point de clic : (x, y)
        p = pts[nom]
        return round(p["x"] * sx), round(p["y"] * sy)

    POPUP, AMOI, AMOI_CLIC = pt("popup"), pt("onglet_a_moi"), clic("onglet_a_moi_clic")
    CARTE2, JOUE, PARTEZ, MARQUES = pt("carte2"), pt("joue"), pt("partez"), pt("marques")
    # socle : absent sur BSP Legacy, où le chrono part en même temps que « Partez ! »
    SOCLE = pt("socle") if "socle" in pts else None
    SUIVANT, SUIVANT_PANNEAU = pt("suivant"), pt("suivant_panneau")
    SUIVANT_PANNEAU_CLIC = clic("suivant_panneau_clic")
    REJOUER, MAISON = pt("rejouer"), pt("maison")
    FLECHE, FLECHE_FOND, ENGRENAGE = clic("fleche_clic"), pt("fleche_fond"), pt("engrenage")
    RECOMMENCER, MENU_FOND, MENU_MAISON = pt("recommencer"), pt("menu_fond"), pt("menu_maison")
    MENU_MAISON_CLIC, VIDE = clic("menu_maison_clic"), clic("vide_clic")
    # flèche de retour de la liste des mondes (Legacy : plus bas que celle d'un monde, sous la barre du haut)
    global LISTE_RETOUR
    LISTE_RETOUR = (pt("liste_retour_fond"), clic("liste_retour_clic")) if "liste_retour_clic" in pts else None
    # écran « Connexion » après une déconnexion (vu la nuit du 20 au 21/12 : bot bloqué 5 h dessus)
    CONNEXION = [pt(n) for n in ("connexion_haut_gauche", "connexion_haut_droite", "connexion_bas_gauche",
                                 "connexion_bas_droite", "connexion_compte1") if n in pts]
    CONNEXION_CLIC = clic("connexion_compte1_clic") if "connexion_compte1_clic" in pts else None
    # navigation hors du parcours (facultatif : chaque écran n'est géré que si ses points existent)
    def groupe(signature, clic_nom):
        if all(n in pts for n in signature) and clic_nom in pts:
            return [pt(n) for n in signature], clic(clic_nom)
        return [], None
    ACCUEIL, ACCUEIL_CLIC = groupe(("accueil_bataille", "accueil_parcours", "accueil_tresor"), "accueil_parcours_clic")
    NAV.clear()
    NAV["PLACE"] = groupe(("place_joue_icone", "place_joue_icone2", "place_plus_icone"), "place_joue_clic")
    NAV["OUPS"] = groupe(("oups_titre_gauche", "oups_titre_droite"), "dehors_1_clic")  # « encouragement trop tôt »
    NAV["PANNEAU"] = groupe(("panneau_x_haut", "panneau_x_bas"), "panneau_x_clic")
    NAV["TIROIR"] = groupe(("tiroir_x_fond", "tiroir_barre"), "tiroir_x_clic")
    NAV["SOUS_MENU"] = groupe(("sous_menu2_gauche", "sous_menu2_droite", "sous_menu2_triangle"), "dehors_1_clic")
    NAV["SOUS_MENU1"] = groupe(("sous_menu1_gauche", "sous_menu1_droite", "sous_menu1_triangle"), "dehors_1_clic")
    # menu « Parcours » réduit à la seule tuile Choisir, au centre (vu sur Legacy le 21/12) : toujours la bonne
    NAV["CHOISIR_SEUL"] = groupe(("choisir_seul_haut_gauche", "choisir_seul_haut_droite", "choisir_seul_bas_gauche",
                                  "choisir_seul_bas_droite"), "choisir_seul_clic")
    DEHORS[:] = [clic(n) for n in ("dehors_1_clic", "dehors_2_clic") if n in pts] + [VIDE]
    global CHOISIR_CLIC
    CHOISIR_CLIC = clic("sous_menu_choisir_clic") if "sous_menu_choisir_clic" in pts else None
    # partie Privée (Legacy) : après Joue sur la fiche d'un monde, le jeu demande Parcours / Tchat / Bataille
    global CHOIX_JEU
    noms = ("choix_jeu_gauche_haut", "choix_jeu_droite_haut", "choix_jeu_gauche_bas", "choix_jeu_droite_bas")
    CHOIX_JEU = ([pt(n) for n in noms], clic("choix_jeu_parcours_clic")) if all(n in pts for n in noms) else None

    # mode de la partie (Unity) : Ouverte / Privée, sur l'écran « À quoi veux-tu jouer ? »
    global PARTIE, VIP_BADGE
    m = cfg.get("partie", {})
    PARTIE = {}
    if m:
        sc = lambda xy: (round(xy[0] * sx), round(xy[1] * sy))
        act, inact = (int(m[k].lstrip("#"), 16) for k in ("carte_active", "carte_inactive"))
        PARTIE = dict(privee=bool(m.get("privee")), bouton=sc(m["bouton_clic"]),
                      cartes={"privee": sc(m["carte_privee"]), "ouverte": sc(m["carte_ouverte"])},
                      active=act, inactive=inact, clics={"privee": sc(m["privee_clic"]), "ouverte": sc(m["ouverte_clic"])})
    e = cfg.get("encouragements", {})
    bx0, by0, bx1, by1 = e.get("badge_boite", [8, 12, 40, 34])  # zone du badge VIP (plus grand sur Legacy)
    VIP_BADGE = (str((Path(path).parent / e.get("badge_vip", "ressources/badge_vip.png")).resolve()),
                 (round(bx0 * sx), round(by0 * sy), round(bx1 * sx), round(by1 * sy)))

    # encouragements automatiques à un ami
    global ENC
    ENC = {}
    if e.get("actif") and e.get("ami", "").strip():
        bt = e["bouton"]
        coul = lambda h: int(h.lstrip("#"), 16)
        att = e.get("attente_apres_envoi_min", {})
        x0, y0, c0 = pt("amis_resultat_vide")
        ENC = dict(
            ami=e["ami"].strip(),
            attente_vip=float(att.get("vip", 0)) * 60, attente_non_vip=float(att.get("non_vip", 0)) * 60,
            reessai=max(30.0, float(e.get("reessai_s", 120))),
            icone=clic("amis_icone_clic"), onglet=clic("amis_recherche_clic"), champ=clic("amis_champ_clic"),
            champ_blanc=pt("amis_champ_blanc"), loupe=clic("amis_loupe_clic"), resultat=clic("amis_resultat_clic"),
            resultat_vide=[(x0 + round(dx * sx), y0 + round(dy * sy), c0)
                           for dx, dy in ((0, 0), (0, 50), (-45, 50), (45, 50))],
            fermer_fiche=clic("fiche_fermer_clic"),
            oups=[pt("oups_titre_gauche"), pt("oups_titre_droite")],
            oups_ok=clic("oups_ok_clic") if "oups_ok_clic" in pts else None,  # Legacy : pas d'achat VIP, Ok sûr
            centres=[round(x * sx) for x in bt["centres_x"]], clic_y=round(bt["clic_y"] * sy),
            # rayure : une couleur, ou une liste (Legacy : fond du bouton disponible OU grisé)
            rayure=(round(bt["rayure_dx"] * sx), round(bt["rayure_y"] * sy),
                    [coul(c) for c in (bt["rayure"] if isinstance(bt["rayure"], list) else [bt["rayure"]])]),
            fond_actif=(round(bt["fond_dx"] * sx), round(bt["fond_y"] * sy), coul(bt["fond_actif"])),
        )
    # récompenses (BSP Legacy) : place › Plus › Récompenses › « Tout obtenir ! », de temps en temps
    global REC
    r = cfg.get("recompenses", {})
    REC = {}
    if r.get("actif"):
        REC = dict(intervalle=max(10.0, float(r.get("intervalle_min", 120))) * 60,
                   plus=clic("plus_icone_clic"), menu=[pt("plus_trophee"), pt("plus_flacon")],
                   tuile=clic("recompenses_clic"), news=[pt("news_tout"), pt("news_fond")], tout=clic("news_tout_clic"),
                   erreur=pt("erreur_rouge"), erreur_ok=clic("erreur_ok_clic"), fermer=clic("news_fermer_clic"))
    ECHECS_AVANT_SORTIE = int(cfg.get("reglages", {}).get("echecs_avant_sortie", 2))
    TITRE = cfg.get("titre_fenetre", "BlockStarPlanet")
    CLASSE = cfg.get("classe_fenetre", "")
    TOL_PLUS = int(cfg.get("tolerance_plus", 0))
    ALTERNER_VIGNETTES = bool(cfg.get("alterner_par_vignette", False))
    # BSP Legacy (Adobe AIR) : Échap ne bascule pas le plein écran comme sur Unity
    ECHAP_PLEIN_ECRAN = bool(cfg.get("echap_plein_ecran", True))

    MOUVEMENT = []
    for etape in cfg["mouvement"]:
        if "attendre_ms" in etape:
            MOUVEMENT.append(("attendre", float(etape["attendre_ms"]) / 1000))
        elif "appuyer" in etape or "relacher" in etape:
            bas = "appuyer" in etape
            for nom in etape["appuyer" if bas else "relacher"]:
                nom = nom.strip().upper()
                VK[nom] = code_touche(nom)
                MOUVEMENT.append(("touche", nom, bas))
        else:
            raise ValueError(f"étape de mouvement inconnue dans config.json : {etape}")

    # préparation : les deux mondes en tête de « Joués Récemment »
    MONDES = []
    for m in cfg.get("mondes", []):
        m = dict(m)
        m["vignette"] = str((Path(path).parent / m["vignette"]).resolve())
        MONDES.append(m)
    g = cfg.get("grille", {})
    GRILLE = dict(x0=g.get("x0", 16) * sx, pas_x=g.get("pas_x", 318) * sx, larg=302 * sx, haut=295 * sy,
                  y_a_moi=g.get("y_a_moi", 307) * sy, y_recherche=g.get("y_recherche", 311) * sy,
                  colonnes=int(g.get("colonnes", 6)), seuil=float(g.get("seuil", 25)), sx=sx, sy=sy,
                  titre_boite=g.get("titre_boite"), seuil_titre=float(g.get("seuil_titre", 0.3)))
    if MONDES:
        RECHERCHER_CLIC, CHAMP_CLIC = clic("onglet_rechercher_clic"), clic("champ_recherche_clic")
        LOUPE_CLIC, EFFACER, EFFACER_CLIC = clic("bouton_recherche_clic"), pt("bouton_effacer"), clic("bouton_effacer_clic")
    return cfg


def detect() -> str:
    if match(POPUP, 12):
        return "POPUP"
    if match(REJOUER, 6) and match(MAISON, 8):
        return "RECOIS"
    if match(SUIVANT, 6) or match(SUIVANT_PANNEAU, 6):
        return "TERMINE"
    if match(RECOMMENCER, 6) and match(MENU_FOND, 10):
        return "MENU"
    if match(AMOI, 6):
        return "LISTE"
    if match(FLECHE_FOND, 8) and match(ENGRENAGE, 8):
        if match(PARTEZ, 3) or match(MARQUES, 3):
            return "COMPTE"
        return "PARCOURS"
    if ACCUEIL and all(match(p, 10) for p in ACCUEIL):
        return "ACCUEIL"
    for nom, (sig, _) in NAV.items():  # PANNEAU et TIROIR avant PLACE : ils s'ouvrent par-dessus la place
        if nom != "PLACE" and sig and all(match(p, 10) for p in sig):
            return nom
    sig = NAV.get("PLACE", ([], None))[0]
    if sig and all(match(p, 10) for p in sig):
        return "PLACE"
    return "INCONNU"


# ---------------------------------------------------------------- bot
class Bot:
    def __init__(self, folder: Path, tours_par_monde: int, preparer: bool = True):
        self.a_preparer = preparer and bool(MONDES)
        self.rec_prochain = 0.0  # prochaine visite des récompenses (0 = dès que possible)
        self.etat_trace = None
        self.jusqu_niveau = False  # --niveau : s'arrête au passage du niveau suivant
        self.ref_niveau, self.niveau_change = None, 0
        self.dernier_monde = None  # index dans MONDES du dernier monde où on est entré (alternance par vignette)
        self.seulement_preparer = False
        self.seulement_encourager = False  # --encouragements-seulement : aucun parcours, juste les encouragements
        self.attente_annoncee = 0.0
        self.enc_max = 0  # --encouragements-max : arrêt après ce nombre d'envois (0 = sans limite)
        self.fin_apres_serie = False  # --minutes écoulé : arrêt au prochain passage sur la liste des mondes
        self.mode_ok = False      # mode de la partie vérifié (accueil ou liste des mondes)
        self.partie_privee = False  # partie Privée en cours : Joue demande ensuite Parcours / Tchat / Bataille
        self.prep = dict(corrections=0, rejoint=False, actualise=False)
        self.dernier_essai_plein_ecran = 0.0
        self.n_dehors = 0
        self.parcours_clique = 0.0  # moment de notre dernier clic sur la tuile Parcours
        self.nav_count = 0
        self.derniere_reconnexion = 0.0
        self.enc_prochain = 0.0          # pas d'essai d'encouragement avant ce moment
        self.enc_vip = None              # VIP ou non (badge), noté au premier contrôle
        self.enc_attente_notee = False
        self.enc_trop_tot = 0            # « Oups ! » d'affilée : on espace les essais
        self.dernier_controle_fenetre = 0.0
        self.folder = folder
        self.shots = folder / "captures"
        self.shots.mkdir(parents=True, exist_ok=True)
        self.tours_par_monde = tours_par_monde
        self.tours_monde = 0
        self.stats = dict(debut=datetime.now().isoformat(timespec="seconds"), tours=0, morts=0,
                          entrees=0, popups=0, secours=0, hors_parcours=0, inconnu_long=0,
                          pause_focus_s=0, delai_partez_socle_ms=[])
        self.events = open(folder / "events.csv", "a", newline="", encoding="utf-8")
        self.csv = csv.writer(self.events)
        self.t0 = time.time()
        self.last_stats = 0.0
        self.unknown_since: float | None = None
        self.n_shots = 0
        self.echecs = 0  # départs ratés d'affilée (mort ou socle jamais foncé)
        self.keys = Raccourcis()

    # -- journal
    def log(self, event: str, detail: str = ""):
        now = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.csv.writerow([now, event, self.tours_monde, detail])
        self.events.flush()
        print(f"{now} {event:<14} m{self.tours_monde} {detail}", flush=True)

    def rotate_log(self):
        """events.csv au-delà de 20 Mo → events.old.csv (une seule archive)."""
        if self.events.tell() < 20_000_000:
            return
        self.events.close()
        path = self.folder / "events.csv"
        path.replace(self.folder / "events.old.csv")
        self.events = open(path, "a", newline="", encoding="utf-8")
        self.csv = csv.writer(self.events)
        self.log("journal_tourne")

    def shot(self, tag: str):
        if self.n_shots >= 400:
            return
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab(bbox=(0, 0, ECRAN_W, ECRAN_H))
            img = img.resize((ECRAN_W // 2, ECRAN_H // 2))
            name = f"{datetime.now():%H%M%S}_{tag}.jpg"
            img.save(self.shots / name, quality=70)
            self.n_shots += 1
        except Exception as e:  # capture = bonus, jamais bloquant
            self.log("capture_err", repr(e))

    def save_stats(self, force=False):
        if not force and time.time() - self.last_stats < 30:
            return
        self.last_stats = time.time()
        s = dict(self.stats)
        d = s.pop("delai_partez_socle_ms")
        s["duree_min"] = round((time.time() - self.t0) / 60, 1)
        s["tours_par_heure"] = round(s["tours"] / max(s["duree_min"], 0.1) * 60)
        if d:
            s["delai_partez_socle_ms_moy"] = round(sum(d[-200:]) / len(d[-200:]))
        s["maj"] = datetime.now().isoformat(timespec="seconds")
        (self.folder / "stats.json").write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")

    # -- attentes
    def wait_for(self, cond, timeout: float, step: float = 0.01) -> bool:
        end = time.perf_counter() + timeout
        while time.perf_counter() < end:
            if self.keys.stop:  # F9 : arrêt immédiat (la pause F8, elle, attend la fin du cycle)
                raise Interruption()
            if cond():
                return True
            time.sleep(step)
        return False

    # -- actions
    def click_until(self, xy, cond, what: str, tries: int = 4, wait: float = 1.5) -> bool:
        """Clique puis attend que l'écran change ; recommence si le clic a été ignoré."""
        for i in range(tries):
            time.sleep(0.12)  # laisse le bouton finir d'apparaître
            click(*xy)
            if self.wait_for(cond, wait):
                if i:
                    self.log("clic_repete", f"{what} x{i + 1}")
                return True
        self.log("clic_sans_effet", what)
        return False

    def is_recois(self) -> bool:
        return match(REJOUER, 6) and match(MAISON, 8)

    def press_suivant(self) -> bool:
        """TERMINÉ → Tu reçois, que le panneau Commentaires soit ouvert ou non."""
        for _ in range(4):
            if match(SUIVANT_PANNEAU, 6) and not match(SUIVANT, 6):
                xy = SUIVANT_PANNEAU_CLIC
            else:
                xy = SUIVANT[:2]
            if self.click_until(xy, self.is_recois, "suivant", tries=1, wait=2):
                return True
        return False

    def echec(self, why: str):
        """Départ raté. Après plusieurs d'affilée, le jeu bloque souvent le départ avant le message
        « Tu es toujours là ? » : on sort du parcours (flèche → Maison) pour qu'il s'affiche."""
        self.echecs += 1
        if self.echecs < ECHECS_AVANT_SORTIE:
            if why == "mort":
                self.restart("mort")
            return
        self.echecs = 0
        self.stats["sorties"] = self.stats.get("sorties", 0) + 1
        if not (match(FLECHE_FOND, 8) and match(ENGRENAGE, 8)):
            return
        click(*FLECHE)
        if self.wait_for(lambda: match(MENU_MAISON, 8) and match(RECOMMENCER, 6), 3):
            self.click_until(MENU_MAISON_CLIC, lambda: not match(RECOMMENCER, 6), "menu_maison")
            self.log("sortie_maison", why)
            time.sleep(1.5)
        else:
            self.log("sortie_echec", why)

    def restart(self, why: str) -> bool:
        if not (match(FLECHE_FOND, 8) and match(ENGRENAGE, 8)):
            self.log("restart_refus", f"{why} : pas dans un parcours")
            return False
        click(*FLECHE)
        if not self.wait_for(lambda: match(RECOMMENCER, 6), 3):
            self.log("restart_echec", why)
            return False
        # le menu s'ouvre avec une animation : un clic trop tôt est parfois ignoré (vu sur Legacy le 21/12)
        if not self.click_until(RECOMMENCER[:2], lambda: not match(RECOMMENCER, 6), "recommencer", tries=3, wait=1.5):
            self.log("restart_echec", f"{why} : clic Recommencer sans effet")
            return False
        self.log("recommencer", why)
        return True

    def tour(self):
        """Depuis le parcours ou le compte à rebours : un tour complet."""
        if not self.wait_for(lambda: match(PARTEZ, 3) or match(POPUP, 12), 30):
            self.log("pas_de_partez")
            return
        if match(POPUP, 12):
            return
        t_partez = time.perf_counter()
        if SOCLE and not self.wait_for(lambda: match(SOCLE, 15), 4, step=0.002):
            self.log("pas_de_socle")
            self.echec("socle")
            return
        self.stats["delai_partez_socle_ms"].append(round((time.perf_counter() - t_partez) * 1000))
        # mouvement de config.json, minuté depuis le vrai départ
        for etape in MOUVEMENT:
            if etape[0] == "attendre":
                precise_sleep(etape[1])
            else:
                key(etape[1], etape[2])
        if self.wait_for(lambda: match(SUIVANT, 6) or match(SUIVANT_PANNEAU, 6), 2.5):
            self.stats["tours"] += 1
            self.tours_monde += 1
            self.echecs = 0
            self.log("tour_ok", f"total {self.stats['tours']}")
            if not self.press_suivant():
                self.log("pas_de_recois")
                return
            self.after_recois()
        else:
            self.stats["morts"] += 1
            self.log("mort", f"total {self.stats['morts']}")
            self.shot(f"mort{self.stats['morts']}")
            self.echec("mort")

    def _masque_niveau(self):
        """Pixels blancs du nombre de l'étoile de gauche (niveau actuel) sur « Tu reçois », à mi-résolution."""
        from PIL import ImageGrab
        x0, y0, x1, y1 = (round(380 * ECRAN_W / 1920), round(640 * ECRAN_H / 1080),
                          round(500 * ECRAN_W / 1920), round(750 * ECRAN_H / 1080))
        im = ImageGrab.grab(bbox=(x0, y0, x1, y1)).convert("RGB").resize((60, 55))
        return {(x, y) for x in range(60) for y in range(55) if min(im.getpixel((x, y))) > 225}

    def niveau_atteint(self) -> bool:
        """--niveau : vrai quand le nombre du niveau actuel a changé sur deux « Tu reçois » d'affilée.
        Mesuré sur 382 captures : écart ≤ 0,15 sans changement (confettis), ≥ 0,36 au passage de niveau."""
        if not self.jusqu_niveau:
            return False
        try:
            m = self._masque_niveau()
        except Exception as e:
            self.log("niveau_err", repr(e))
            return False
        if self.ref_niveau is None:
            self.ref_niveau = m
            self.log("niveau_reference", f"{len(m)} pixels")
            return False
        ecart = len(m ^ self.ref_niveau) / max(len(self.ref_niveau), 1)
        self.niveau_change = self.niveau_change + 1 if ecart > 0.25 else 0
        if self.niveau_change:
            self.log("niveau_change", f"écart {ecart:.2f} ({self.niveau_change}/2)")
        return self.niveau_change >= 2

    @staticmethod
    def _choix_jeu() -> bool:
        """« À quoi veux-tu jouer ? » après Joue (Parcours / Tchat / Bataille). Le menu Entraînement / Rapide /
        Choisir a les mêmes tuiles aux mêmes places : on l'écarte grâce au triangle vert de Rapide."""
        if not CHOIX_JEU or not all(match(q, 12) for q in CHOIX_JEU[0]):
            return False
        sig = NAV.get("SOUS_MENU", ([], None))[0]
        return not (len(sig) > 2 and match(sig[2], 20))

    def cliquer_joue(self) -> bool:
        """Clic sur Joue (fiche du monde). En partie Privée, le jeu demande ensuite Parcours / Tchat / Bataille :
        on choisit Parcours. Le voile sombre de cet écran change la couleur de Joue avant que les tuiles aient
        fini d'apparaître : on attend donc l'écran de choix (jusqu'à 4 s) au lieu de conclure tout de suite."""
        if not (CHOIX_JEU and self.partie_privee):
            if self._choix_jeu():  # déjà dessus
                return self._choisir_parcours()
            return self.click_until(JOUE[:2], lambda: not match(JOUE, 6), "joue", tries=3, wait=2)
        self.wait_for(lambda: match(JOUE, 6), 3)
        time.sleep(0.5)  # la fiche finit de s'ouvrir : un clic pendant l'animation est ignoré
        for essai in range(3):
            if self._choix_jeu():
                return self._choisir_parcours()
            click(*JOUE[:2])
            if self.wait_for(self._choix_jeu, 4):
                time.sleep(0.4)  # fin de l'animation des tuiles
                return self._choisir_parcours()
            if not match(JOUE, 6):
                return True  # fiche partie sans choix demandé : le monde charge
            self.log("clic_repete", f"joue x{essai + 2}")
        self.log("clic_sans_effet", "joue")
        return False

    def _choisir_parcours(self) -> bool:
        self.log("navigation", "partie privée : choix Parcours")
        return self.click_until(CHOIX_JEU[1], lambda: not self._choix_jeu(), "choix_parcours", tries=3, wait=3)

    def _mode_actif(self):
        """Liste des modes ouverte : 'privee' / 'ouverte' selon la carte sur fond bleu vif ; None si fermée."""
        c = PARTIE["cartes"]
        for nom, autre in (("privee", "ouverte"), ("ouverte", "privee")):
            if match((*c[nom], PARTIE["active"]), 15) and match((*c[autre], PARTIE["inactive"]), 15):
                return nom
        return None

    def regler_mode(self):
        """Accueil ou liste des mondes : met la partie en Ouverte ou Privée (Privée seulement avec un compte VIP)."""
        self.mode_ok = True
        voulu = "privee" if PARTIE["privee"] else "ouverte"
        if voulu == "privee" and not self.est_vip():
            self.log("partie_privee_impossible", "pas de badge VIP : la partie reste Ouverte")
            voulu = "ouverte"
        self.partie_privee = voulu == "privee"
        click(*PARTIE["bouton"])
        if not self.wait_for(lambda: self._mode_actif() is not None, 3):
            self.log("partie_echec", "liste des modes pas reconnue")
            self.shot("partie_echec")
            click(*PARTIE["bouton"])  # referme la liste si elle s'est ouverte ailleurs
            time.sleep(0.8)
            return
        actif = self._mode_actif()
        # cliquer sur un mode le choisit et referme la liste (sur le mode déjà actif : referme seulement)
        self.click_until(PARTIE["clics"][voulu], lambda: self._mode_actif() is None, "mode_" + voulu, tries=3, wait=1.5)
        self.log("partie", f"{'Privée' if voulu == 'privee' else 'Ouverte'}" + ("" if actif == voulu else
                 f" (était {'Privée' if actif == 'privee' else 'Ouverte'})"))
        time.sleep(0.5)

    def sortir_du_parcours(self, why: str):
        """Flèche → menu → Maison : retour à la liste des mondes."""
        click(*FLECHE)
        if self.wait_for(lambda: match(MENU_MAISON, 8) and match(RECOMMENCER, 6), 3):
            self.click_until(MENU_MAISON_CLIC, lambda: not match(RECOMMENCER, 6), "menu_maison")
            self.log("sortie_maison", why)
            time.sleep(1.5)

    def attendre_encouragement(self):
        """Mode encouragements seulement : on reste sur la liste des mondes jusqu'au prochain envoi."""
        reste = self.enc_prochain - time.time()
        if time.time() - self.attente_annoncee > 600:  # rappel toutes les 10 min dans le journal
            self.attente_annoncee = time.time()
            self.log("attente_encouragement", f"prochain essai dans {max(0, reste) / 60:.1f} min")
        time.sleep(min(5.0, max(0.5, reste)))

    def after_recois(self):
        if self.seulement_encourager:
            self.click_until(MAISON[:2], lambda: not self.is_recois(), "maison")
            self.log("maison", "mode encouragements seulement")
            time.sleep(1.5)
            return
        if self.niveau_atteint():
            self.log("niveau_atteint", f"après {self.stats['tours']} tours : arrêt demandé (--niveau)")
            self.shot("niveau_atteint")
            kernel32.Beep(900, 150); kernel32.Beep(1200, 300)
            self.keys.stop = True
            return
        if self.tours_monde >= self.tours_par_monde:
            if self.stats["tours"] % 30 < self.tours_par_monde:
                self.shot(f"xp_{self.stats['tours']}")  # trace de l'XP de temps en temps
            self.click_until(MAISON[:2], lambda: not self.is_recois(), "maison")
            self.log("maison", f"{self.tours_monde} tours faits")
            time.sleep(1.5)
        else:
            self.click_until(REJOUER[:2], lambda: not self.is_recois(), "rejouer")
            self.log("rejouer")

    def wait_resume(self):
        """Pause prise à la fin d'un cycle (on est sur la liste des mondes) : on ne touche plus à rien."""
        release_all()
        self.log("pause_F8", f"après {self.stats['tours']} tours")
        kernel32.Beep(400, 600)  # long bip grave = le bot est maintenant en pause
        t = time.time()
        while self.keys.pause and not self.keys.stop:
            if (self.folder / "STOP").exists():  # le fichier STOP marche aussi pendant la pause
                self.keys.stop = True
                break
            time.sleep(0.1)
        self.stats["pause_f8_s"] = self.stats.get("pause_f8_s", 0) + round(time.time() - t)
        if not self.keys.stop:
            self.log("reprise_F8")

    def enter_world(self):
        click(*AMOI_CLIC)
        if TRACE:
            self.log("jalon", "clic À moi")
        if not self.wait_for(lambda: match(CARTE2, 6), 8):
            self.log("pas_de_carte2")
            return
        if TRACE:
            self.log("jalon", "carte2 visible")
        if not ALTERNER_VIGNETTES:
            time.sleep(0.3)  # les vignettes finissent de se placer (l'alternance par vignette réessaie d'elle-même)
        xy, monde = CARTE2[:2], ""
        if ALTERNER_VIGNETTES and MONDES:
            # BSP Legacy : « Joués Récemment » ne se réordonne pas après une partie, la 2e carte serait
            # toujours le même monde (XP divisée par 2 après 3 tours) → on vise l'autre monde par sa vignette
            for _ in range(4):  # vignettes parfois lentes à charger
                res = self._reconnaitre(self._vignettes(GRILLE["y_a_moi"]))
                cibles = [j for j in range(len(MONDES)) if j in res and j != self.dernier_monde]
                if cibles:
                    break
                time.sleep(0.8)
            if cibles:
                g, i = GRILLE, res.index(cibles[0])
                xy = (round(g["x0"] + g["pas_x"] * i + g["larg"] / 2), round(g["y_a_moi"] + g["haut"] / 2))
                self.dernier_monde, monde = cibles[0], MONDES[cibles[0]]["nom"]
            else:
                self.log("alternance_inconnue", f"vignettes reconnues : {res}")
                self.shot("alternance_inconnue")
        if TRACE:
            self.log("jalon", "vignettes reconnues, clic carte")
        if not self.click_until(xy, lambda: match(JOUE, 6), "carte", tries=3, wait=3):
            self.log("pas_de_joue")
            return
        if TRACE:
            self.log("jalon", "fiche ouverte, clic Joue")
        if not self.cliquer_joue():
            return
        self.tours_monde = 0
        self.stats["entrees"] += 1
        self.log("entree", f"monde n°{self.stats['entrees']}" + (f" : {monde}" if monde else ""))

    # -- plein écran
    def assurer_plein_ecran(self, prendre_focus: bool) -> bool:
        """Remet le jeu en plein écran sur l'écran principal (Échap bascule plein écran / fenêtre).
        N'appuie sur Échap que si le jeu n'est PAS en plein écran. prendre_focus : cliquer sur la
        barre de titre même si le jeu n'est pas la fenêtre active (seulement au démarrage)."""
        h = fenetre_jeu()
        if not h:
            return False
        plein, rect, titre = etat_fenetre(h)
        if plein:
            return True
        if time.time() - self.dernier_essai_plein_ecran < 60:  # pas de bascule en boucle
            return False
        if not prendre_focus and not jeu_devant():
            return False
        self.dernier_essai_plein_ecran = time.time()
        self.log("pas_plein_ecran", f"fenêtre {rect}, barre de titre={titre}")
        if not ECHAP_PLEIN_ECRAN:
            return False
        release_all()
        l, t, r, b = rect
        if r <= 0 or b <= 0 or l >= ECRAN_W or t >= ECRAN_H or l < -8 or t < -8:
            # fenêtre (en partie) hors de l'écran principal : on la ramène dessus
            user32.SetWindowPos(h, None, 40, 40, 0, 0, 0x0001 | 0x0004)  # SWP_NOSIZE | SWP_NOZORDER
            time.sleep(0.5)
            plein, rect, titre = etat_fenetre(h)
            l, t, r, b = rect
        if titre:
            click((l + r) // 2, t + 12)  # barre de titre : donne le focus sans cliquer dans le jeu
        else:
            user32.SetForegroundWindow(h)
        time.sleep(0.6)
        if not jeu_devant():
            self.log("plein_ecran_echec", "impossible de mettre le jeu au premier plan")
            return False
        appuyer_echap()
        if self.wait_for(lambda: etat_fenetre(h)[0], 5):
            self.log("plein_ecran_ok")
            time.sleep(1.5)  # le jeu se réaffiche
            return True
        self.log("plein_ecran_echec", f"toujours {etat_fenetre(h)[1]} après Échap")
        self.shot("plein_ecran_echec")
        return False

    # -- encouragements automatiques
    def _etat_enc(self) -> dict:
        """Dernier envoi, gardé entre deux lancements du bot (pour respecter le délai du jeu)."""
        try:
            etat = json.loads(ETAT_ENC.read_text(encoding="utf-8"))
        except Exception:
            etat = {}
        return etat if etat.get("ami") == ENC["ami"] else {"ami": ENC["ami"]}

    def est_vip(self) -> bool:
        """Badge « VIP » sur l'avatar du joueur, en haut à gauche."""
        try:
            from PIL import Image, ImageChops, ImageGrab, ImageStat
            ref = Image.open(VIP_BADGE[0]).convert("RGB")
            vu = ImageGrab.grab(bbox=VIP_BADGE[1]).convert("RGB").resize(ref.size)
            return sum(ImageStat.Stat(ImageChops.difference(vu, ref)).mean) / 3 <= 30
        except Exception as e:
            self.log("vip_inconnu", repr(e)[:120])
            return False

    def _attente_apres_envoi(self) -> float:
        vip = self.est_vip()
        if vip != self.enc_vip:
            self.enc_vip = vip
            a = ENC["attente_vip"] if vip else ENC["attente_non_vip"]
            self.log("encouragements", f"ami « {ENC['ami']} », compte {'VIP' if vip else 'non VIP'}, "
                                       f"attente après envoi {a / 60:g} min, vérification toutes les {ENC['reessai']:g} s mini")
        return ENC["attente_vip"] if vip else ENC["attente_non_vip"]

    def encouragement_du(self) -> bool:
        """Faut-il aller voir la fiche de l'ami maintenant ? (appelé sur la liste des mondes, entre deux séries)"""
        if not ENC or time.time() < self.enc_prochain:
            return False
        if self.enc_prochain == 0.0:  # premier passage : attente depuis le dernier envoi connu (lancement précédent)
            pret = self._etat_enc().get("dernier_envoi", 0) + self._attente_apres_envoi()
            if time.time() < pret:
                self.enc_prochain = pret
                return False
        return True

    @staticmethod
    def _panneau_ouvert() -> bool:
        """Panneau Amis / Conversations ouvert (sa croix rouge), même par-dessus la liste des mondes."""
        sig = NAV["PANNEAU"][0]
        return bool(sig) and all(match(p, 10) for p in sig)

    @staticmethod
    def _oups_ouvert() -> bool:
        """Fenêtre « Oups ! » du jeu : encouragement demandé avant la fin du délai."""
        return all(match(p, 25) for p in ENC["oups"])

    def _fermer_oups(self):
        for endroit in ([ENC["oups_ok"]] if ENC.get("oups_ok") else []) + DEHORS[:2]:  # à côté de la fenêtre, jamais sur ses boutons (« Devenir VIP »)
            if not self._oups_ouvert():
                return
            click(*endroit)
            self.wait_for(lambda: not self._oups_ouvert(), 2.5)

    def _bouton_encourage(self):
        """Centre x du bouton Encourage sur la fiche ouverte, ou None."""
        dx, y, couleurs = ENC["rayure"]
        for cx in ENC["centres"]:
            if any(match((cx + dx, y, rgb), 30) for rgb in couleurs):
                return cx
        return None

    def encourager(self):
        """Panneau Amis › recherche › fiche de l'ami › Encourage (seulement s'il est disponible), puis tout refermer."""
        ami = ENC["ami"]
        resultat = "echec"
        try:
            click(*ENC["icone"])
            if not self.wait_for(self._panneau_ouvert, 5):
                self.log("encouragement_echec", "panneau Amis pas ouvert")
                return
            time.sleep(0.8)  # le panneau finit de glisser
            click(*ENC["onglet"])
            if not self.wait_for(lambda: match(ENC["champ_blanc"], 12), 3):
                self.log("encouragement_echec", "onglet de recherche d'utilisateur pas affiché")
                self.shot("amis_sans_recherche")
                return
            click(*ENC["champ"]); time.sleep(0.3)
            effacer_champ()
            taper(ami); time.sleep(0.3)
            click(*ENC["loupe"])
            if not self.wait_for(lambda: not all(match(p, 10) for p in ENC["resultat_vide"]), 6):
                self.log("encouragement_echec", f"« {ami} » introuvable")
                self.shot("ami_introuvable")
                return
            time.sleep(1.0)
            click(*ENC["resultat"])
            if not self.wait_for(lambda: self._bouton_encourage() is not None, 6):
                self.log("encouragement_echec", "fiche du joueur sans bouton Encourage")
                self.shot("fiche_sans_encourage")
                return
            time.sleep(0.5)
            cx = self._bouton_encourage()
            dx, y, rgb = ENC["fond_actif"]
            if not match((cx + dx, y, rgb), 12):
                resultat = "indisponible"  # grisé : surtout ne pas cliquer (fenêtre « devenir VIP »)
                if not self.enc_attente_notee:
                    self.log("encouragement_indisponible", "bouton grisé, on revérifiera")
                    self.enc_attente_notee = True
                return
            self.enc_attente_notee = False
            click(cx, ENC["clic_y"])
            # envoyé = le bouton est toujours là mais n'est plus bleu vif (grisé semi-transparent : nuance variable)
            grise = lambda: self._bouton_encourage() == cx and not match((cx + dx, y, rgb), 30)
            # l'animation d'étoiles de l'encouragement cache le bouton (rayure rouge invisible) : souvent quelques
            # secondes, mais parfois plus de 8 s (vu le 20/12 : envoi réussi compté comme un échec)
            self.wait_for(lambda: grise() or self._oups_ouvert(), 20)
            # bouton bleu cliqué sans « Oups ! » = envoyé, même si le bouton n'a pas l'air grisé : les étoiles
            # le recouvrent parfois encore (et leur bleu clair ressemble au bouton actif, vu le 20/12 à 14:23)
            # lu UNE seule fois : relire grise() plus bas pouvait donner l'inverse (étoiles qui bougent), et un
            # envoi réussi finissait en « le bouton n'a pas réagi » (vu le 20/12 à 23:17)
            oups = self._oups_ouvert()
            if oups:
                time.sleep(0.5)
                oups = self._oups_ouvert()  # vraie fenêtre « Oups ! », pas un reflet des étoiles
            etoiles = not oups and not grise()
            if oups:
                resultat = "trop_tot"
                etat = self._etat_enc()
                depuis = f", {(time.time() - etat['dernier_envoi']) / 60:.1f} min après le dernier envoi" if etat.get("dernier_envoi") else ""
                self.log("encouragement_trop_tot", f"fenêtre « Oups ! » du jeu{depuis}")
                self.shot("encouragement_trop_tot")
                self._fermer_oups()
            else:  # bouton bleu cliqué sans « Oups ! » = envoyé (gris ou étoiles encore là)
                if etoiles:
                    self.shot("encourage_etoiles")
                etat = self._etat_enc()
                resultat = "envoye"
                etat["dernier_envoi"] = time.time()
                etat["envoyes"] = etat.get("envoyes", 0) + 1
                ETAT_ENC.write_text(json.dumps(etat, ensure_ascii=False), encoding="utf-8")
                self.stats["encouragements"] = self.stats.get("encouragements", 0) + 1
                self.log("encouragement_envoye", f"à {ami} ({self.stats['encouragements']} cette session)")
        finally:
            # fermeture : fiche (clic à côté) puis panneau (croix) ; la navigation rattrape le reste
            time.sleep(2.5)  # laisse finir l'animation des confettis : un clic pendant celle-ci est ignoré
            self._fermer_oups()
            for endroit in (ENC["fermer_fiche"], *DEHORS[:2], ENC["fermer_fiche"]):  # endroits vérifiés en jeu
                if self._bouton_encourage() is None:
                    break
                click(*endroit)
                self.wait_for(lambda: self._bouton_encourage() is None, 2.5)
            if self.wait_for(self._panneau_ouvert, 1.5):
                click(*NAV["PANNEAU"][1])
                self.wait_for(lambda: not self._panneau_ouvert(), 2.5)
            if resultat == "envoye":
                self.enc_trop_tot = 0
                attente = max(ENC["reessai"], self._attente_apres_envoi() + 5)  # 5 s de marge sur le délai du jeu
            elif resultat == "trop_tot":  # 2, 4, 8 min… jusqu'au délai du compte : pas une fenêtre « Oups ! » à chaque série
                attente = min(ENC["reessai"] * 2 ** self.enc_trop_tot, max(ENC["reessai"], self._attente_apres_envoi()))
                self.enc_trop_tot += 1
            elif resultat == "indisponible":
                attente = ENC["reessai"]
            else:  # échec : on laisse plus de temps avant de réessayer
                attente = max(ENC["reessai"], 600)
            self.enc_prochain = time.time() + attente

    # -- récompenses (BSP Legacy)
    def recuperer_recompenses(self):
        """Liste des mondes → place › Plus › Récompenses › « Tout obtenir ! ». Le bonus VIP hebdomadaire reste
        affiché « Déjà réclamé ! » et donne « Oh nooon…! » (bug du jeu) : on ferme, sans s'occuper du badge rouge
        de la tuile (il reste affiché). La navigation habituelle ramène ensuite à la liste des mondes."""
        ouvert = lambda pts: all(match(q, 12) for q in pts)
        resultat = "echec"
        try:
            if not LISTE_RETOUR or not match(LISTE_RETOUR[0], 12):
                self.log("recompenses_echec", "flèche de retour de la liste pas trouvée")
                return
            click(*LISTE_RETOUR[1])  # liste des mondes → place
            if not self.wait_for(lambda: detect() == "PLACE", 15):
                self.log("recompenses_echec", "place pas atteinte")
                return
            time.sleep(1.0)
            if not self.click_until(REC["plus"], lambda: ouvert(REC["menu"]), "plus", tries=3, wait=3):
                self.log("recompenses_echec", "menu Plus pas ouvert")
                return
            time.sleep(0.5)
            if not self.click_until(REC["tuile"], lambda: ouvert(REC["news"]), "recompenses", tries=3, wait=5):
                self.log("recompenses_echec", "« Tes news » pas ouvert")
                self.shot("recompenses_echec")
                return
            time.sleep(1.5)  # la liste des récompenses se remplit
            self.shot("recompenses")
            click(*REC["tout"])
            if self.wait_for(lambda: match(REC["erreur"], 12), 5):
                resultat = "rien"  # « Oh nooon…! » : rien de nouveau (bonus hebdomadaire déjà réclamé)
                time.sleep(1.0)
                self.click_until(REC["erreur_ok"], lambda: not match(REC["erreur"], 12), "oh_nooon", tries=3, wait=2)
            else:
                resultat = "recupere"
                self.stats["recompenses"] = self.stats.get("recompenses", 0) + 1
                self.shot("recompenses_recuperees")
            time.sleep(1.5)
        finally:
            for _ in range(3):  # fermer « Tes news » (clic à côté) ; la navigation rattrape le reste
                if not ouvert(REC["news"]) and not match(REC["erreur"], 12):
                    break
                click(*(REC["erreur_ok"] if match(REC["erreur"], 12) else REC["fermer"]))
                time.sleep(1.5)
            self.log("recompenses", {"rien": "rien de nouveau (« Oh nooon »)", "recupere": "« Tout obtenir ! » accepté",
                                     "echec": "abandon"}[resultat])
            self.rec_prochain = time.time() + (REC["intervalle"] if resultat != "echec" else 1800)

    # -- préparation : les deux mondes en tête de « Joués Récemment »
    def _vignettes(self, y_haut: float) -> list:
        """Vignettes de la 1re rangée de cartes (zone centrale, réduite) ; chaque carte → liste de décalages."""
        from PIL import ImageGrab
        g = GRILLE
        ecran = ImageGrab.grab(bbox=(0, 0, ECRAN_W, ECRAN_H)).convert("RGB")
        self._ecran_rangee = (ecran, y_haut)  # gardé pour lire les titres si une vignette ne charge pas
        cartes = []
        for i in range(g["colonnes"]):
            x = g["x0"] + g["pas_x"] * i
            essais = []
            for dx in (-6, -3, 0, 3, 6):
                for dy in (-6, -3, 0, 3, 6):
                    boite = (round(x + (40 + dx) * g["sx"]), round(y_haut + (50 + dy) * g["sy"]),
                             round(x + (260 + dx) * g["sx"]), round(y_haut + (240 + dy) * g["sy"]))
                    essais.append(ecran.crop(boite).resize((44, 38)))
            cartes.append(essais)
        return cartes

    def _reconnaitre(self, cartes: list) -> list:
        """Pour chaque carte : index du monde reconnu dans MONDES, ou None."""
        from PIL import Image, ImageChops, ImageStat
        refs = [Image.open(m["vignette"]).convert("RGB").resize((44, 38)) for m in MONDES]
        res = []
        for essais in cartes:
            ecarts = [min(sum(ImageStat.Stat(ImageChops.difference(e, r)).mean) / 3 for e in essais) for r in refs]
            j = min(range(len(refs)), key=lambda k: ecarts[k])
            res.append(j if ecarts[j] <= GRILLE["seuil"] else None)
        if None in res and GRILLE["titre_boite"] and all(m.get("titre") for m in MONDES):
            # vignette pas chargée (fond bleu vide ou gros « ? ») : on lit le titre de la carte
            par_titre = self._reconnaitre_titres(*self._ecran_rangee)
            res = [r if r is not None else par_titre[i] for i, r in enumerate(res)]
        return res

    @staticmethod
    def _masque_titre(img) -> set:
        """Pixels blancs du texte, à demi-résolution (tolère les petites différences de rendu)."""
        from PIL import Image
        c = img.convert("RGB").resize((max(1, img.width // 2), max(1, img.height // 2)), Image.BILINEAR)
        return {(i, j) for i in range(c.width) for j in range(c.height) if min(c.getpixel((i, j))) > 200}

    def _reconnaitre_titres(self, ecran, y_haut: float) -> list:
        """Pour chaque carte de la rangée : index du monde dont le titre correspond, ou None."""
        from PIL import Image
        g = GRILLE
        bx0, by0, bx1, by1 = g["titre_boite"]
        refs = []
        for m in MONDES:
            r = Image.open(m["titre"]).convert("L")
            refs.append({(i, j) for i in range(r.width) for j in range(r.height) if r.getpixel((i, j)) > 127})
        res = []
        for k in range(g["colonnes"]):
            x = g["x0"] + g["pas_x"] * k
            # la boîte est en pixels 1920x1080 : ramenée à l'écran puis à la taille 1920x1080 avant le masque
            boite = (round(x + bx0 * g["sx"]), round(y_haut + by0 * g["sy"]),
                     round(x + bx1 * g["sx"]), round(y_haut + by1 * g["sy"]))
            vu = self._masque_titre(ecran.crop(boite).resize((bx1 - bx0, by1 - by0)))
            meilleur, j_meilleur = 1.0, None
            for j, ref in enumerate(refs):
                for dx in range(-3, 4):
                    for dy in range(-2, 3):
                        rr = {(i + dx, jj + dy) for i, jj in ref}
                        u = len(vu | rr)
                        e = len(vu ^ rr) / u if u else 1.0
                        if e < meilleur:
                            meilleur, j_meilleur = e, j
            res.append(j_meilleur if meilleur <= g["seuil_titre"] else None)
        return res

    def _cliquer_carte(self, i: int, y_haut: float):
        g = GRILLE
        click(round(g["x0"] + g["pas_x"] * i + g["larg"] / 2), round(y_haut + g["haut"] / 2))

    def _ouvrir_a_moi(self) -> list:
        """Onglet À Moi → mondes reconnus sur la 1re rangée de « Joués Récemment »."""
        click(*AMOI_CLIC)
        self.wait_for(lambda: match(CARTE2, 6), 8)
        time.sleep(1.5)
        # à la 1re ouverture (après l'accueil), les vignettes mettent quelques secondes à charger :
        # on réessaie avant de conclure qu'un monde manque
        for _ in range(6):
            res = self._reconnaitre(self._vignettes(GRILLE["y_a_moi"]))
            if set(res[:2]) == set(range(len(MONDES))):
                break
            time.sleep(1)
        return res

    def rejoindre(self, m: dict) -> bool:
        """Cherche le monde, entre dedans puis ressort : il passe en 1re place de « Joués Récemment »."""
        click(*RECHERCHER_CLIC)
        time.sleep(1.5)
        if match(EFFACER, 10):  # une ancienne recherche est restée dans le champ
            click(*EFFACER_CLIC)
            time.sleep(0.8)
        click(*CHAMP_CLIC)
        time.sleep(0.4)
        taper(m["recherche"])
        time.sleep(0.4)
        click(*LOUPE_CLIC)
        if not self.wait_for(lambda: match(EFFACER, 10), 6):
            self.log("recherche_echec", m["nom"])
            return False
        time.sleep(2.5)  # résultats et vignettes
        idx = MONDES.index(m)
        for _ in range(5):  # vignettes parfois lentes à charger
            trouves = self._reconnaitre(self._vignettes(GRILLE["y_recherche"]))
            if idx in trouves:
                break
            time.sleep(1)
        if idx not in trouves:
            self.log("monde_introuvable", f"{m['nom']} : pas dans la 1re rangée des résultats")
            self.shot("recherche_" + m["recherche"].replace(" ", "_"))
            return False
        self._cliquer_carte(trouves.index(idx), GRILLE["y_recherche"])
        if not self.wait_for(lambda: match(JOUE, 6), 6):
            self.log("pas_de_joue", m["nom"])
            return False
        if not self.cliquer_joue():
            return False
        if not self.wait_for(lambda: match(FLECHE_FOND, 8) and match(ENGRENAGE, 8), 45):
            self.log("pas_dans_le_monde", m["nom"])
            self.shot("entree_" + m["recherche"].replace(" ", "_"))
            return False
        time.sleep(2)
        click(*FLECHE)  # flèche rouge → menu « Et maintenant ?! » → Maison
        if not self.wait_for(lambda: match(MENU_MAISON, 8) and match(RECOMMENCER, 6), 4):
            self.log("sortie_echec", m["nom"])
            return False
        self.click_until(MENU_MAISON_CLIC, lambda: match(AMOI, 6), "menu_maison", wait=8)
        self.log("monde_rejoint", m["nom"])
        time.sleep(1.5)
        return True

    def preparer_mondes(self):
        """Vérifie que les 2 mondes sont les 2 premiers de « Joués Récemment », sinon les y remet.
        True = prêt, False = échec, None = retour en arrière en cours : sur Legacy, la liste ne se met à jour
        qu'après avoir quitté la navigation Parcours ; la boucle y revient puis rappelle cette méthode."""
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.log("preparation_sautee", "Pillow absent (pip install pillow)")
            return True
        pr = self.prep
        while True:
            tete = self._ouvrir_a_moi()[:2]
            noms = [MONDES[j]["nom"] if j is not None else "?" for j in tete]
            if set(tete) == set(range(len(MONDES))):
                self.log("preparation_ok", " / ".join(noms))
                return True
            self.log("preparation", f"en tête : {' / '.join(noms)}")
            if pr["rejoint"] and not pr["actualise"] and LISTE_RETOUR:
                # mondes rejoints mais liste pas à jour : on sort de la navigation Parcours et on y revient
                pr["actualise"] = True
                self.log("navigation", "retour en arrière pour actualiser « Joués Récemment »")
                click(*LISTE_RETOUR[1])
                time.sleep(1.5)
                return None
            if pr["corrections"] >= 2:
                break
            pr["corrections"] += 1
            pr["rejoint"], pr["actualise"] = False, False
            # 1er déjà bon → on ajoute seulement l'autre ; sinon les deux (le dernier rejoint passe 1er)
            if tete[0] is not None:
                a_faire = [m for k, m in enumerate(MONDES) if k != tete[0]]
            else:
                a_faire = list(MONDES)
            for m in a_faire:
                if not self.rejoindre(m):
                    break
                pr["rejoint"] = True  # entré puis ressorti : il doit apparaître dans « Joués Récemment »
        self.log("preparation_echec", "les mondes ne sont pas en tête de « Joués Récemment »")
        self.shot("preparation_echec")
        return False

    # -- boucle
    def step(self):
        st = detect()
        if TRACE and st != self.etat_trace:
            self.log("etat", st)
            self.etat_trace = st
        if st != "INCONNU":
            self.unknown_since = None
        # garde-fou : trop de navigation sans revoir la liste des mondes ni un parcours = boucle
        if st in ("LISTE", "COMPTE", "PARCOURS", "TERMINE", "RECOIS", "MENU"):
            self.nav_count = 0
        elif st == "ACCUEIL" or st in NAV:
            self.nav_count += 1
            if self.nav_count > 25:
                self.log("navigation_bloquee", f"25 actions sans retrouver la liste (écran {st})")
                self.shot("navigation_bloquee")
                kernel32.Beep(300, 800)
                self.keys.stop = True
                return
        if st == "POPUP":
            self.stats["popups"] += 1
            self.log("popup_ok")
            click(POPUP[0], POPUP[1]); time.sleep(1.5)
        elif st == "RECOIS":
            self.log("recois_trouve")
            self.after_recois()
        elif st == "TERMINE":
            self.log("termine_trouve")
            if self.press_suivant():
                self.after_recois()
        elif st == "MENU" and self.seulement_encourager:
            self.click_until(MENU_MAISON_CLIC, lambda: not match(RECOMMENCER, 6), "menu_maison")
            self.log("sortie_maison", "mode encouragements seulement")
        elif st == "MENU":
            self.log("menu_trouve")
            click(RECOMMENCER[0], RECOMMENCER[1])
        elif st == "LISTE":
            if self.fin_apres_serie:
                self.log("fin_duree", f"série terminée ({self.stats['tours']} tours) : arrêt")
                bip_fin()
                self.keys.stop = True
            elif self.keys.pause:
                self.wait_resume()
            elif self._panneau_ouvert():  # panneau Amis resté ouvert par-dessus la liste
                self.log("navigation", "panneau sur la liste")
                click(*NAV["PANNEAU"][1]); time.sleep(1.2)
            elif PARTIE and not self.mode_ok and not self.seulement_encourager:
                self.regler_mode()  # le sélecteur Ouverte / Privée est aussi en bas à gauche de la liste
            elif self.a_preparer:
                self.a_preparer = False
                ok = self.preparer_mondes()
                if ok is None:
                    self.a_preparer = True  # la navigation ramène à la liste, puis on revérifie
                elif not ok:
                    kernel32.Beep(300, 800)
                    self.log("arret", "préparation ratée : mieux vaut s'arrêter que farmer les mauvais mondes")
                    self.keys.stop = True
                elif self.seulement_preparer:
                    self.log("arret", "--preparer-seulement : terminé")
                    bip_fin()
                    self.keys.stop = True
            elif self.encouragement_du():
                self.encourager()  # entre deux séries de tours, sur la liste des mondes
                if self.enc_max and self.stats.get("encouragements", 0) >= self.enc_max:
                    # arrêt seulement maintenant : la fiche de l'ami est refermée
                    self.log("encouragements_termines", f"{self.enc_max} envoyés : arrêt")
                    kernel32.Beep(900, 150); kernel32.Beep(1200, 300)
                    self.keys.stop = True
            elif REC and time.time() >= self.rec_prochain:
                self.recuperer_recompenses()
            elif self.seulement_encourager:
                self.attendre_encouragement()
            else:
                self.enter_world()
        elif st in ("COMPTE", "PARCOURS") and self.seulement_encourager:
            self.sortir_du_parcours("mode encouragements seulement")
        elif st in ("COMPTE", "PARCOURS"):
            self.tour()
        elif st == "ACCUEIL":
            if PARTIE and not self.mode_ok:
                self.regler_mode()
            self.log("accueil", "clic sur Parcours")
            self.parcours_clique = time.time()
            self.click_until(ACCUEIL_CLIC, lambda: detect() != "ACCUEIL", "parcours_accueil", tries=3, wait=4)
        elif st == "SOUS_MENU" and CHOISIR_CLIC and time.time() - self.parcours_clique < 6:
            # sous-menu Rapide / Choisir ouvert par NOTRE clic sur Parcours : Choisir → liste des mondes
            self.parcours_clique = 0.0
            self.log("navigation", "parcours : Choisir")
            self.click_until(CHOISIR_CLIC, lambda: detect() != "SOUS_MENU", "choisir", tries=3, wait=4)
        elif st in NAV and self._choix_jeu():
            self._choisir_parcours()  # resté sur le choix du jeu d'une partie privée (après Joue)
        elif st == "CHOISIR_SEUL" and NAV["SOUS_MENU"][0] and any(match(q, 20) for q in NAV["SOUS_MENU"][0][:2]):
            # une tuile à gauche ou à droite = menu Entraînement / Rapide / Choisir (la tuile du centre est Rapide)
            time.sleep(0.5)
        elif st in NAV:
            # place 3D → Joue ; panneau / tiroir → croix ; sous-menu Rapide/Choisir → clic à côté
            self.stats["hors_parcours"] += 1
            self.log("navigation", st.lower())
            self.click_until(NAV[st][1], lambda: detect() != st, st.lower(), tries=3, wait=3)
        else:
            now = time.time()
            if self.unknown_since is None:
                self.unknown_since = now
            elif now - self.unknown_since > 12:  # laisse le temps aux chargements
                self.stats["inconnu_long"] += 1
                self.log("inconnu_long", f"popup={hexpx(*POPUP[:2])} amoi={hexpx(*AMOI[:2])} "
                                        f"fleche={hexpx(*FLECHE_FOND[:2])} engr={hexpx(*ENGRENAGE[:2])}")
                self.shot(f"inconnu{self.stats['inconnu_long']}")
                if CONNEXION_CLIC and len(CONNEXION) == 5 and all(match(p, 14) for p in CONNEXION[:4]) \
                        and match(CONNEXION[4], 30):
                    # jeu déconnecté : on se reconnecte avec le 1er compte (le dernier utilisé), au plus 1 fois / 2 min
                    if time.time() - self.derniere_reconnexion > 120:
                        self.derniere_reconnexion = time.time()
                        self.stats["reconnexions"] = self.stats.get("reconnexions", 0) + 1
                        self.log("reconnexion", f"écran Connexion : clic sur le 1er compte (n°{self.stats['reconnexions']})")
                        click(*CONNEXION_CLIC)
                elif match(FLECHE_FOND, 8) and match(ENGRENAGE, 8):
                    self.stats["secours"] += 1
                    self.restart("secours")
                elif match(FLECHE_FOND, 8):
                    # page de menu avec flèche retour rouge (ex. « Créations » d'un joueur) : retour
                    self.stats["hors_parcours"] += 1
                    click(*FLECHE)
                    self.log("fleche_retour")
                else:
                    # menu en tuiles, fenêtre, fiche… : on clique à côté, à un endroit différent à chaque fois
                    self.stats["hors_parcours"] += 1
                    xy = DEHORS[self.n_dehors % len(DEHORS)] if DEHORS else VIDE
                    self.n_dehors += 1
                    click(*xy)
                    self.log("clic_dehors", f"{xy}")
                self.unknown_since = time.time()
            time.sleep(0.05)

    def run(self, minutes: float):
        self.log("demarrage", f"écran {ECRAN_W}x{ECRAN_H}, {len(MOUVEMENT)} étapes de mouvement, "
                              f"{self.tours_par_monde} tours/monde")
        deadline = time.time() + minutes * 60 if minutes else None
        stop_file = self.folder / "STOP"
        # au démarrage (relance auto incluse) : le jeu passe devant, puis plein écran
        if not jeu_devant() and mettre_jeu_devant():
            self.log("jeu_au_premier_plan", "au démarrage")
        self.assurer_plein_ecran(prendre_focus=True)
        try:
            while True:
                if time.time() - self.dernier_controle_fenetre > 2:
                    self.dernier_controle_fenetre = time.time()
                    self.assurer_plein_ecran(prendre_focus=False)
                if deadline and time.time() > deadline:
                    # comme la pause F8 : on finit la série de tours en cours, arrêt sur la liste des mondes
                    if not self.fin_apres_serie:
                        self.fin_apres_serie = True
                        self.log("fin_duree", "durée atteinte : arrêt à la fin de la série de tours")
                    if not jeu_devant() or time.time() > deadline + 600:  # garde-fou : 10 min de plus au maximum
                        self.log("fin_duree", "arrêt"); bip_fin(); break
                if stop_file.exists():
                    stop_file.unlink(missing_ok=True)
                    self.log("fin_fichier_stop"); break
                if self.keys.stop:
                    self.log("fin_arret", "F9 ou arrêt demandé"); break
                title = foreground_title()
                if not jeu_devant():
                    release_all()
                    self.log("pause_focus", f"fenêtre active : {title!r}")
                    t = time.time()
                    while not jeu_devant() and not stop_file.exists():
                        time.sleep(1)
                        # personne n'a touché au PC depuis 5 min (la nuit, une fenêtre restée devant) : on reprend
                        if inactivite_s() > 300 and time.time() - t > 60:
                            if mettre_jeu_devant():
                                self.log("jeu_au_premier_plan", f"PC inutilisé depuis {inactivite_s() / 60:.0f} min")
                                break
                            # échec : la touche Alt envoyée remet le compteur d'inactivité à zéro → nouvel essai dans 5 min
                        if deadline and time.time() > deadline:
                            break
                        if self.keys.stop:
                            break
                    self.stats["pause_focus_s"] += round(time.time() - t)
                    continue
                try:
                    self.step()
                except Interruption:
                    release_all()
                    continue
                except Exception as e:  # une erreur ponctuelle ne doit pas arrêter la nuit
                    release_all()
                    self.stats["erreurs"] = self.stats.get("erreurs", 0) + 1
                    self.log("erreur", repr(e)[:300])
                    time.sleep(1)
                self.save_stats()
                self.rotate_log()
        except KeyboardInterrupt:
            self.log("fin_ctrl_c")
        finally:
            release_all()
            self.save_stats(force=True)
            self.events.close()


def main():
    for flux in (sys.stdout, sys.stderr):  # accents et flèches lisibles même redirigés vers un fichier
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--minutes", type=float, default=0, help="durée max (0 = illimité)")
    ap.add_argument("--tours", type=int, default=None, help="tours par monde avant d'alterner (défaut : config.json)")
    ap.add_argument("--config", default=str(CONFIG_DEFAUT), help="fichier de réglages")
    ap.add_argument("--out", default=None, help="dossier des journaux")
    ap.add_argument("--trace", action="store_true", help="journalise chaque écran et étape de navigation")
    ap.add_argument("--niveau", action="store_true", help="s'arrête dès le passage au niveau suivant")
    ap.add_argument("--encouragements-seulement", action="store_true",
                    help="ne fait aucun parcours : reste sur la liste des mondes et envoie les encouragements")
    ap.add_argument("--encouragements-max", type=int, default=0, help="s'arrête après ce nombre d'encouragements envoyés")
    ap.add_argument("--sans-preparation", action="store_true",
                    help="ne pas vérifier / ajouter les deux mondes dans « Joués Récemment » au démarrage")
    ap.add_argument("--preparer-seulement", action="store_true",
                    help="seulement mettre les deux mondes en tête de « Joués Récemment », puis s'arrêter")
    a = ap.parse_args()
    global TRACE
    TRACE = a.trace
    cfg = appliquer_config(Path(a.config))
    tours = a.tours or int(cfg.get("reglages", {}).get("tours_par_monde", 3))
    base = Path(a.out) if a.out else Path(__file__).with_name("runs") / datetime.now().strftime("%Y%m%d_%H%M%S")
    base.mkdir(parents=True, exist_ok=True)
    print(f"journaux : {base}", flush=True)
    if a.encouragements_seulement and not ENC:
        print("Encouragements désactivés ou aucun ami choisi dans la config : rien à faire.")
        sys.exit(2)
    bot = Bot(base, tours, preparer=(not a.sans_preparation or a.preparer_seulement) and not a.encouragements_seulement)
    bot.seulement_encourager = a.encouragements_seulement
    bot.enc_max = max(0, a.encouragements_max)
    bot.seulement_preparer = a.preparer_seulement
    bot.jusqu_niveau = a.niveau
    bot.run(a.minutes)


if __name__ == "__main__":
    main()
