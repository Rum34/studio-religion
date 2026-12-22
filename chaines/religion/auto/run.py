"""Fabrique UNE vidéo de la chaîne religion de bout en bout, sans intervention.
python run.py [--he ID] [--depuis script.json] [--drive remote:Religion] [--py-tts chemin_python]
Étapes (chacune dans son propre processus pour libérer la carte graphique) :
  ecrire (Qwen3 LLM) -> voix (Qwen3-TTS clone) -> aligner (whisper) -> montage (ffmpeg + PIL) -> sources.txt -> Drive."""
import argparse, datetime, subprocess, sys
from pathlib import Path
from commun import AUTO, RUNS, ETAT, lire_json, ecrire_json


def etape(cmd):
    print("\n>>>", " ".join(map(str, cmd)), flush=True)
    subprocess.run(list(map(str, cmd)), check=True, cwd=AUTO)


def sources(run):
    h, lines = lire_json(run / "hadith.json"), lire_json(run / "lines.json")
    fond = lire_json(run / "fond.json", {})
    txt = [f"VIDÉO : {run.name}.mp4", f"Titre : {lines[0]['text']}", "",
           f"SOURCE : {h['recueil']}" + (f", hadith n° {h['numero']}" if h.get('numero') else " (numéro non fourni par HadeethEnc)") + f" — {h.get('theme_label', 'Thème')} : {h.get('theme', '?')}",
           f"Rapporté par : {h['rapporteur']}", f"HadeethEnc : {h.get('attribution', '')} — Degré : {h.get('grade', '')}",
           *([f"Correspondance des textes arabes HadeethEnc / Boukhari : {h['score_arabe']} (1 = identique ; refusé sous 0,4)"] if h.get('score_arabe') else []),
           *([f"Référence arabe HadeethEnc : {h['reference_ar']}"] if h.get('reference_ar') else []), "",
           f"Vérifier : {h.get('lien', '')}", f"           {h.get('sunnah', '')}",
           "Contrôle conseillé : comparer avec la traduction de Mokhtar Chakroun au même numéro.", "",
           *([f"⚠️ {h['avertissement']}", ""] if h.get("avertissement") else []),
           ("=== 1. FRANÇAIS (HadeethEnc, traduction relue — utilisée pour le script) ===" if h.get("hadeethenc_id")
            else "=== 1. FRANÇAIS (fawazahmed0, NON relue — utilisée pour le script) ==="), h["text"], "",
           f"=== 2. ARABE ({h['recueil']}) ===", h.get("ar", ""), "",
           "=== 3. ANGLAIS (" + ("Muhsin Khan" if h.get("recueil") == "Sahih Al-Boukhari" else "HadeethEnc") + ") ===", h.get("en", ""), "",
           "=== EXPLICATION (HadeethEnc) ===", h.get("explication", ""), "",
           *([f"=== ENSEIGNEMENTS (HadeethEnc{', original arabe' if h.get('enseignements_langue') == 'ar' else ''}) ==="]
             + [f"{i + 1}. {x}" for i, x in enumerate(h['enseignements'])] + [""] if h.get("enseignements") else []),
           f"=== SCRIPT LU DANS LA VIDÉO (relu par le LLM puis LanguageTool : {h.get('corrections_auto', 0)} correction(s) automatique(s), 0 faute restante) ===", *[L["text"] for L in lines], "",
           "=== À METTRE DANS LA DESCRIPTION YOUTUBE ===",
           f"Source : {h['recueil']}" + (f" n° {h['numero']}" if h.get('numero') else "") + "." + (" Traduction : HadeethEnc.com" if h.get("hadeethenc_id") else ""), "",
           f"Fond : {fond}", "",
           "À CONTRÔLER AVANT DE PUBLIER : chaque phrase entre « » doit être dans le texte n° 1 ; rien d'inventé."]
    (run / "sources.txt").write_text("\n".join(txt), encoding="utf-8")
    src = f"Source : {h['recueil']}" + (f", hadith n° {h['numero']}" if h.get('numero') else "") + \
          (f", d'après {h['rapporteur']} (qu'Allah l'agrée)." if h.get('rapporteur') else ".")
    pub = ["TITRE", lines[0]["text"], "", "DESCRIPTION", lines[1]["text"], "",
           "Apprenons ensemble notre belle religion, simplement.", "", "📖 " + src,
           *(["Traduction : HadeethEnc.com"] if h.get("hadeethenc_id") else []), "",
           "Abonne-toi pour d'autres histoires 🤍", "",
           *((["#hadith #islam #prophete #rappel #sunnah", "",
               "FORMAT HORIZONTAL (plus de 2:59) : vidéo YouTube classique, pas un Short."])
             if fond.get("format") == "horizontal" else
             ["#hadith #islam #prophete #rappel #sunnah #shorts", "", "(TikTok : même description sans #shorts)"]),
           "(Titre et description tirés du script vérifié : relis-les avant de publier.)"]
    (run / "publication.txt").write_text("\n".join(pub), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--he", help="id HadeethEnc imposé"); ap.add_argument("--depuis"); ap.add_argument("--run")
    ap.add_argument("--model", default="Qwen/Qwen3-14B")
    ap.add_argument("--drive", help="destination rclone, ex. gdrive:Religion")
    ap.add_argument("--py-tts", default=sys.executable, help="python qui a qwen_tts (venv local)")
    a = ap.parse_args()
    run = Path(a.run) if a.run else RUNS / datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    run.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    if not (run / "lines.json").exists():
        cmd = [py, "ecrire.py", run, "--model", a.model]
        if a.he: cmd += ["--he", a.he]
        if a.depuis: cmd += ["--depuis", a.depuis]
        etape(cmd)
    etape([a.py_tts, "voix.py", run])
    if not (run / "words.json").exists(): etape([py, "aligner.py", run])
    etape([py, "montage.py", run])
    sources(run)
    h = lire_json(run / "hadith.json")
    e = lire_json(ETAT, {"utilises": []}); e["utilises"] = sorted({str(x) for x in e["utilises"]} | {h.get("cle") or str(h["hadithnumber"])}); ecrire_json(ETAT, e)
    if a.drive:
        etape(["rclone", "copyto", run / f"{run.name}.mp4", f"{a.drive}/{run.name}.mp4"])
        etape(["rclone", "copyto", run / "sources.txt", f"{a.drive}/{run.name}_sources.txt"])
        etape(["rclone", "copyto", run / "miniature.jpg", f"{a.drive}/{run.name}_miniature.jpg"])
        etape(["rclone", "copyto", run / "publication.txt", f"{a.drive}/{run.name}_publication.txt"])
        etape(["rclone", "copyto", ETAT, f"{a.drive}/.etat/etat.json"])
    print("\nTERMINÉ :", run / f"{run.name}.mp4")


if __name__ == "__main__":
    main()
