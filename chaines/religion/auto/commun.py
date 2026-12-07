"""Chemins et réglages communs du moteur automatique de la chaîne religion."""
import json, os, re, unicodedata
from pathlib import Path

AUTO = Path(__file__).resolve().parent
REL = AUTO.parent
ROOT = REL.parents[1]
FONDS = REL / "fonds"
VOIX_REF = REL / "voix"
FIN = REL / "fin/fin_2055.mp4"
CIEL = REL / "fin/ciel_nuit.png"
CACHE = AUTO / "cache"            # voix fixes (abonne-toi) et séquence de fin, réutilisées à chaque vidéo
RUNS = Path(os.environ.get("RELIGION_RUNS", AUTO / "runs"))
ETAT = Path(os.environ.get("RELIGION_ETAT", AUTO / "etat.json"))   # hadiths déjà utilisés

F_BLACK = str(ROOT / "assets/fonts/Montserrat-Black.ttf")
F_MED = str(ROOT / "assets/fonts/Montserrat-Medium.ttf")
F_SAWS = str(ROOT / "assets/fonts/Amiri-Bold.ttf")
W, H, FPS, SR = 1080, 1920, 30, 48000

VOIX = {"v1": (VOIX_REF / "narrateur_ref.wav", "Il y a fort longtemps, dans une ville baignée de lumière, vivait un homme sage et patient."),
        "v2": (VOIX_REF / "voix2_ref.wav", "Chaque matin, il ouvrait sa porte aux voyageurs, et personne ne repartait le cœur vide. Abonne-toi pour d'autres histoires.")}
SAWS_CLIP = VOIX_REF / "saws_freesound_788916.mp3"
CTA = [{"id": "c1", "voice": "v1", "text": "Abonne-toi pour de nouveaux récits."},
       {"id": "c2", "voice": "v1", "lang": "English", "text": "Subscribe for new stories."}]
FIN_RECIT = "Apprenons ensemble notre belle religion, simplement."


def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def lire_json(p, defaut=None):
    p = Path(p)
    return json.load(open(p, encoding="utf-8")) if p.exists() else defaut


def ecrire_json(p, d):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
