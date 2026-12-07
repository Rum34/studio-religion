"""Notebook Kaggle : fabrique une vidéo de la chaîne religion et l'envoie sur Google Drive (dossier Religion/).
Programmé chaque jour sur Kaggle ; ne fabrique une vidéo que si la précédente date d'au moins 44 h (= 1 vidéo tous les 2 jours).
Entrées (datasets PRIVÉS du compte) : studio-religion-auto (le code) et religion-config (rclone.conf)."""
import datetime, glob, json, os, shutil, subprocess, sys, traceback

W = "/kaggle/working"; STUDIO = "/tmp/studio"; ETAT = f"{W}/etat.json"; DRIVE = "gdrive:Religion"
os.environ.update(HF_HOME="/tmp/hf", RELIGION_ETAT=ETAT, RELIGION_RUNS="/tmp/runs", PYTHONIOENCODING="utf-8", TOKENIZERS_PARALLELISM="false")
LOG = []


def sh(cmd, check=True):
    print("$", cmd, flush=True)
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    out = (r.stdout or "") + (r.stderr or "")
    print(out[-4000:], flush=True); LOG.append(f"$ {cmd}\n{out[-6000:]}")
    if check and r.returncode: raise RuntimeError(f"échec ({r.returncode}) : {cmd}")
    return out


def trouver(nom):
    r = glob.glob(f"/kaggle/input/**/{nom}", recursive=True)
    if not r: raise FileNotFoundError(nom + " introuvable dans /kaggle/input")
    return r[0]


def preparer():
    # code
    shutil.rmtree(STUDIO, ignore_errors=True); os.makedirs(STUDIO)
    try:
        sh(f"tar -xzf {trouver('studio.tar.gz')} -C {STUDIO}")
    except FileNotFoundError:                  # Kaggle a peut-être déjà décompressé l'archive
        src = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(trouver("chaines/religion/auto/run.py")))))
        shutil.rmtree(STUDIO); shutil.copytree(src, STUDIO)
    # rclone + accès Drive
    if not shutil.which("rclone"):
        sh("cd /tmp && curl -sSLo rc.zip https://downloads.rclone.org/rclone-current-linux-amd64.zip && unzip -q -o rc.zip && cp rclone-*-linux-amd64/rclone /usr/local/bin/ && chmod +x /usr/local/bin/rclone")
    os.makedirs(os.path.expanduser("~/.config/rclone"), exist_ok=True)
    shutil.copy(trouver("rclone.conf"), os.path.expanduser("~/.config/rclone/rclone.conf"))


def etat_drive():
    sh(f"rclone copyto {DRIVE}/.etat/etat.json {ETAT}", check=False)
    return json.load(open(ETAT)) if os.path.exists(ETAT) else {"utilises": []}


def installer():
    sh("pip install -q qwen-tts==0.1.1 transformers==4.57.3 accelerate==1.12.0 bitsandbytes faster-whisper soundfile 2>&1 | tail -3")
    if not shutil.which("ffmpeg"): sh("apt-get -qq update && apt-get -qq install -y ffmpeg > /dev/null")


def main():
    preparer()
    e = etat_drive()
    der = e.get("derniere_video")
    if der and "--forcer" not in sys.argv:
        h = (datetime.datetime.utcnow() - datetime.datetime.fromisoformat(der)).total_seconds() / 3600
        if h < 44: print(f"Dernière vidéo il y a {h:.0f} h : pas de vidéo aujourd'hui (1 tous les 2 jours)."); return
    installer()
    sh("nvidia-smi --query-gpu=name,memory.total --format=csv", check=False)
    auto = f"{STUDIO}/chaines/religion/auto"
    for essai in range(3):                    # si un script est refusé par les vérifications, on change de hadith
        run = f"/tmp/runs/{datetime.datetime.utcnow():%Y-%m-%d}_religion" + (f"_{essai}" if essai else "")
        try:
            sh(f"cd {auto} && python run.py --run {run} --drive {DRIVE}")
            e = json.load(open(ETAT)); e["derniere_video"] = datetime.datetime.utcnow().isoformat(timespec="seconds")
            json.dump(e, open(ETAT, "w")); sh(f"rclone copyto {ETAT} {DRIVE}/.etat/etat.json")
            for f in glob.glob(f"{run}/*.mp4") + glob.glob(f"{run}/*.txt") + glob.glob(f"{run}/*.jpg"): shutil.copy(f, W)
            print("VIDÉO ENVOYÉE SUR LE DRIVE"); return
        except Exception as ex:
            print("essai", essai + 1, "raté :", ex, flush=True)
            if os.path.exists(f"{run}/voix"): break          # échec après l'écriture du script : inutile de changer de hadith
    raise RuntimeError("aucune vidéo fabriquée")


try:
    main()
except Exception:
    LOG.append(traceback.format_exc()); print(LOG[-1])
    p = f"{W}/ERREUR.txt"; open(p, "w").write("\n\n".join(LOG)[-200000:])
    subprocess.run(f"rclone copyto {p} {DRIVE}/ERREUR_{datetime.datetime.utcnow():%Y-%m-%d}.txt", shell=True)
    raise
