"""Suivi en direct du dernier run de bsp_bot : une ligne par anomalie, un bilan toutes les N secondes."""
import csv, json, sys, time
from pathlib import Path

RUNS = Path(__file__).with_name("runs")
PERIOD = int(sys.argv[1]) if len(sys.argv) > 1 else 120
NORMAL = {"tour_ok", "rejouer", "maison", "entree", "demarrage", "recois_trouve", "termine_trouve",
          "pas_de_socle", "popup_ok", "clic_repete", "preparation", "preparation_ok", "monde_rejoint", "accueil", "navigation", "plein_ecran_ok",
          "encouragements", "encouragement_envoye", "encouragement_indisponible", "encouragement_trop_tot"}
if "nuit" in sys.argv:  # mode économe : les morts reprises toutes seules ne sont pas des alertes
    NORMAL |= {"mort", "recommencer", "fin_duree", "capture_err", "menu_trouve", "sortie_maison"}

def bsp_mo():
    import subprocess
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq BlockStarPlanet.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, timeout=10).stdout
        return out.split('","')[-1].strip().strip('"').replace("\xa0", "").replace(" Ko", "").replace(" K", "").replace(",", "").replace(".", "") and \
            str(int("".join(ch for ch in out.split('","')[-1] if ch.isdigit())) // 1024)
    except Exception:
        return "?"

def latest():
    dirs = [d for d in RUNS.iterdir() if (d / "events.csv").exists()]
    return max(dirs, key=lambda d: (d / "events.csv").stat().st_mtime) if dirs else None

run, pos, last_sum = None, 0, 0.0
while True:
    d = latest()
    if d != run:
        # 1er run vu au démarrage du suivi : on saute ce qui est déjà lu ; un run nouveau : depuis le début
        first = run is None
        run = d
        pos = (d / "events.csv").stat().st_size if (first and d) else 0
        if d:
            print(f"[suivi] run {d.name}", flush=True)
    if run:
        f = run / "events.csv"
        with open(f, encoding="utf-8") as fh:
            fh.seek(pos)
            for row in csv.reader(fh.read().splitlines()):
                if len(row) >= 2 and row[1] not in NORMAL:
                    print(f"[alerte] {row[0]} {row[1]} {row[3] if len(row) > 3 else ''}".rstrip(), flush=True)
            pos = fh.tell()
        if time.time() - last_sum >= PERIOD:
            last_sum = time.time()
            try:
                s = json.loads((run / "stats.json").read_text(encoding="utf-8"))
                print(f"[bilan] {s.get('maj','')[11:]} {s['duree_min']} min : {s['tours']} tours, {s['morts']} morts, "
                      f"{s['entrees']} entrées, {s['tours_par_heure']} tours/h, popups {s['popups']}, "
                      f"inconnus {s['inconnu_long']}, erreurs {s.get('erreurs', 0)}, jeu {bsp_mo()} Mo", flush=True)
            except Exception:
                pass
    time.sleep(3)
