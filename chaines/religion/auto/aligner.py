"""Étape 4 : aligne les mots du script sur les voix (faster-whisper) -> <run>/words.json (+ cache/words_cta.json).
python aligner.py <dossier_run>"""
import difflib, json, re, sys, unicodedata
from pathlib import Path
import numpy as np, soundfile as sf
from commun import CACHE, CTA, lire_json, ecrire_json

SAWS = ["sallallahou", "alayhi", "wa", "sallam"]


def tok(w):
    w = unicodedata.normalize("NFD", w.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in w if unicodedata.category(c) != "Mn"))


def span(a, sr, thr=0.02):
    idx = np.where(np.abs(a) > thr)[0]
    return (idx[0] / sr, idx[-1] / sr) if len(idx) else (0, len(a) / sr)


def aligner(model, L, wav):
    a, sr = sf.read(wav, dtype="float32"); a = a if a.ndim == 1 else a.mean(1)
    t0, t1 = span(a, sr); dur = len(a) / sr
    a16 = np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a).astype(np.float32)
    segs, _ = model.transcribe(a16, language="en" if L.get("lang") == "English" else "fr", word_timestamps=True)
    ww = [w for s in segs for w in s.words]
    disp, toks, owner = [], [], []
    for w in L["text"].split():
        disp.append(w)
        for p in (SAWS if "ﷺ" in w else [tok(w)]):
            if p: toks.append(p); owner.append(len(disp) - 1)
    times = [None] * len(toks)
    for i, j, n in difflib.SequenceMatcher(a=toks, b=[tok(w.word) for w in ww], autojunk=False).get_matching_blocks():
        for k in range(n): times[i + k] = (ww[j + k].start, ww[j + k].end)
    known = [i for i, t in enumerate(times) if t]
    for i in range(len(toks)):                      # interpolation des mots non reconnus
        if times[i]: continue
        p = max([k for k in known if k < i], default=None); q = min([k for k in known if k > i], default=None)
        x0 = times[p][1] if p is not None else t0; x1 = times[q][0] if q is not None else t1
        n = (q if q is not None else len(toks)) - (p if p is not None else -1); r = i - (p if p is not None else -1)
        u = x0 + (x1 - x0) * (r - 1) / max(1, n - 1); times[i] = (u, u + (x1 - x0) / max(1, n - 1))
    words, pre = [], ""
    for d in range(len(disp)):
        ts = [times[i] for i in range(len(toks)) if owner[i] == d]
        if not ts:
            if disp[d] in ("«", "“") : pre = disp[d] + " "; continue
            if words: words[-1]["w"] += " " + disp[d]
            else: pre = disp[d] + " "
            continue
        words.append({"w": pre + disp[d], "s": round(min(t[0] for t in ts), 3), "e": round(max(t[1] for t in ts), 3)}); pre = ""
    return {"dur": round(dur, 3), "start": round(t0, 3), "end": round(t1, 3), "words": words}, "".join(w.word for w in ww).strip()


def main():
    from faster_whisper import WhisperModel
    import ctranslate2
    run = Path(sys.argv[1]); sys.stdout.reconfigure(encoding="utf-8")
    model = None
    if ctranslate2.get_cuda_device_count() > 0:
        try:                                     # la carte graphique peut manquer de bibliothèques CUDA (Kaggle) -> processeur
            model = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
            list(model.transcribe(np.zeros(16000, np.float32), language="fr")[0])
        except Exception as e:
            print("whisper sur GPU impossible, passage au processeur :", e); model = None
    if model is None:
        model = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
    out, txt = {}, []
    for L in lire_json(run / "lines.json"):
        out[L["id"]], t = aligner(model, L, run / "voix" / f"{L['id']}.wav"); txt.append(f"{L['id']}: {t}")
    ecrire_json(run / "words.json", out)
    (run / "transcription.txt").write_text("\n".join(txt), encoding="utf-8")
    if not (CACHE / "words_cta.json").exists():
        ecrire_json(CACHE / "words_cta.json", {L["id"]: aligner(model, L, CACHE / "voix" / f"{L['id']}.wav")[0] for L in CTA})
    print("\n".join(txt))


if __name__ == "__main__":
    main()
