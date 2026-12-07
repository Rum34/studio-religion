"""GitHub Actions : fabrique une vidéo de la chaîne religion et l'envoie sur Google Drive (dossier Religion/).
Lancé chaque jour par .github/workflows/religion.yml ; ne fabrique une vidéo que si la précédente date d'au moins 20 h
(= 1 vidéo par jour), sauf avec --forcer (lancement manuel).
Script : Gemini (secret GEMINI_API_KEY). Voix : Qwen3-TTS 0.6B sur CPU. Drive : rclone (secret RCLONE_CONF)."""
import datetime, glob, json, os, subprocess, sys, traceback
from pathlib import Path

AUTO = Path(__file__).resolve().parent.parent
RUNS = Path(os.environ.get("RELIGION_RUNS", "/tmp/runs")); ETAT = Path(os.environ["RELIGION_ETAT"]); DRIVE = "gdrive:Religion"
LOG = []


def sh(cmd, check=True):
    print("$", cmd, flush=True)
    r = subprocess.run(cmd, shell=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(r.stdout[-6000:], flush=True); LOG.append(f"$ {cmd}\n{r.stdout[-8000:]}")
    if check and r.returncode: raise RuntimeError(f"échec ({r.returncode}) : {cmd}")
    return r.stdout


def maintenant():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def main():
    sh(f"rclone copyto {DRIVE}/.etat/etat.json {ETAT}", check=False)
    e = json.load(open(ETAT)) if ETAT.exists() else {"utilises": []}
    der = e.get("derniere_video")
    if der and "--forcer" not in sys.argv:
        h = (maintenant() - datetime.datetime.fromisoformat(der)).total_seconds() / 3600
        if h < 20: print(f"Dernière vidéo il y a {h:.0f} h : pas de vidéo aujourd'hui (1 par jour)."); return
    for essai in range(3):                    # si un script est refusé par les vérifications, on change de hadith
        run = RUNS / (f"{maintenant():%Y-%m-%d}_religion" + (f"_{essai}" if essai else ""))
        try:
            he = os.environ.get("RELIGION_HE", "").strip() if essai == 0 else ""     # hadith imposé au lancement manuel
            sh(f"cd {AUTO} && python run.py --run {run} --drive {DRIVE}" + (f" --he {he}" if he.isdigit() else ""))
            e = json.load(open(ETAT)); e["derniere_video"] = maintenant().isoformat(timespec="seconds")
            json.dump(e, open(ETAT, "w")); sh(f"rclone copyto {ETAT} {DRIVE}/.etat/etat.json")
            print("VIDÉO ENVOYÉE SUR LE DRIVE"); return
        except Exception as ex:
            print("essai", essai + 1, "raté :", ex, flush=True)
            if (run / "voix").exists(): break          # échec après l'écriture du script : inutile de changer de hadith
    raise RuntimeError("aucune vidéo fabriquée")


try:
    main()
except Exception:
    LOG.append(traceback.format_exc()); print(LOG[-1])
    p = RUNS / "ERREUR.txt"; RUNS.mkdir(parents=True, exist_ok=True); p.write_text("\n\n".join(LOG)[-200000:], encoding="utf-8")
    subprocess.run(f"rclone copyto {p} {DRIVE}/ERREUR_{maintenant():%Y-%m-%d}.txt", shell=True)
    sys.exit(1)
