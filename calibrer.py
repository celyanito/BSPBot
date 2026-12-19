"""Calibrage de BSPBot : relever des points à l'écran et vérifier ceux de config.json.

  python calibrer.py              mode relevé : affiche en direct la position de la souris et la couleur
                                  du pixel ; F7 = note le point dans calibrage.txt ; F9 = quitter.
  python calibrer.py --verifier   compare maintenant l'écran avec chaque point de config.json
                                  (à lancer sur l'écran concerné : liste des mondes, parcours, TERMINÉ…).
"""
import ctypes
import ctypes.wintypes as wt
import json
import sys
import time
from datetime import datetime
from pathlib import Path

for flux in (sys.stdout, sys.stderr):
    try:
        flux.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")
kernel32 = ctypes.WinDLL("kernel32")
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # mêmes pixels physiques que le bot
user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
gdi32.GetPixel.restype = wt.DWORD
gdi32.GetPixel.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
_dc = user32.GetDC(None)
ECRAN_W, ECRAN_H = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
DOSSIER = Path(__file__).parent
VK_F7, VK_F9 = 0x76, 0x78


def couleur(x, y):
    c = gdi32.GetPixel(_dc, x, y)
    if c == 0xFFFFFFFF:
        return None
    return c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF


def hexa(rgb):
    return "??????" if rgb is None else "#{:02X}{:02X}{:02X}".format(*rgb)


def releve():
    sortie = DOSSIER / "calibrage.txt"
    print(f"Écran {ECRAN_W}x{ECRAN_H}. Souris sur le point voulu, F7 = noter, F9 = quitter.")
    print(f"Les points notés vont dans {sortie}\n")
    pt = wt.POINT()
    f7_avant = False
    while not user32.GetAsyncKeyState(VK_F9) & 0x8000:
        user32.GetCursorPos(ctypes.byref(pt))
        x, y = pt.x, pt.y
        c = hexa(couleur(x, y))
        print(f"\r  x={x:<5} y={y:<5} couleur={c}   ", end="", flush=True)
        f7 = bool(user32.GetAsyncKeyState(VK_F7) & 0x8000)
        if f7 and not f7_avant:
            ligne = f'{datetime.now():%H:%M:%S}  "x": {x}, "y": {y}, "couleur": "{c}"'
            with open(sortie, "a", encoding="utf-8") as fh:
                fh.write(ligne + "\n")
            print(f"\r  noté : {ligne}          ")
            kernel32.Beep(900, 80)
        f7_avant = f7
        time.sleep(0.05)
    print("\nFin.")


def verifier():
    cfg = json.loads((DOSSIER / "config.json").read_text(encoding="utf-8"))
    ref_w, ref_h = cfg.get("resolution_reference", [1920, 1080])
    sx, sy = ECRAN_W / ref_w, ECRAN_H / ref_h
    print(f"Écran {ECRAN_W}x{ECRAN_H} (référence {ref_w}x{ref_h}, échelle {sx:.3f} x {sy:.3f})\n")
    for nom, p in cfg["points"].items():
        if "couleur" not in p:
            continue
        x, y = round(p["x"] * sx), round(p["y"] * sy)
        attendu = int(p["couleur"].lstrip("#"), 16)
        att = (attendu >> 16 & 0xFF, attendu >> 8 & 0xFF, attendu & 0xFF)
        vu = couleur(x, y)
        ecart = max(abs(a - b) for a, b in zip(att, vu)) if vu else 999
        etat = "OK " if ecart <= 12 else "-- "
        print(f"  {etat} {nom:<20} ({x:>4},{y:>4})  attendu {p['couleur']}  vu {hexa(vu)}  écart {ecart:>3}  {p.get('note', '')}")
    print("\nOK = ce point est visible sur l'écran actuel. Normal que seuls les points de cet écran-là soient OK.")


if __name__ == "__main__":
    verifier() if "--verifier" in sys.argv else releve()
