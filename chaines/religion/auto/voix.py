"""Étape 3 : voix Qwen3-TTS (clone) de chaque ligne -> <run>/voix/<id>.wav.
python voix.py <dossier_run>      (les voix de l'abonne-toi sont faites une fois dans cache/)
Chaque ﷺ = clip réel saws_freesound_788916.mp3 (CC0) collé entre les morceaux."""
import json, os, subprocess, sys
from pathlib import Path
import numpy as np, soundfile as sf, torch
from commun import VOIX, SAWS_CLIP, CTA, CACHE, lire_json


def load_clip(sr):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(SAWS_CLIP), "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.float32).copy()
    idx = np.where(np.abs(a) > 0.02)[0]
    return a[max(0, idx[0] - int(0.03 * sr)): idx[-1] + int(0.08 * sr)]


def trim(a, sr, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    return a[max(0, idx[0] - int(0.02 * sr)): idx[-1] + int(0.05 * sr)] if len(idx) else a


def dire(m, L):
    ref, rt = VOIX[L["voice"]]
    parts = [p.strip(" ,") for p in L.get("tts", L["text"]).split("ﷺ")]
    out, sr = [], None
    for i, p in enumerate(parts):
        if p and any(c.isalnum() for c in p):
            wavs, sr = m.generate_voice_clone(text=p, language=L.get("lang", "French"), ref_audio=str(ref), ref_text=rt)
            out.append(trim(np.asarray(wavs[0], np.float32), sr))
        if i < len(parts) - 1:
            sr = sr or 24000
            clip = load_clip(sr)
            pk = max((np.abs(s).max() for s in out), default=0.5)
            clip = clip * (0.9 * pk / (np.abs(clip).max() or 1))
            out += [np.zeros(int(0.12 * sr), np.float32), clip, np.zeros(int(0.12 * sr), np.float32)]
    return np.concatenate(out), sr


def main():
    run = Path(sys.argv[1]); (run / "voix").mkdir(parents=True, exist_ok=True); (CACHE / "voix").mkdir(parents=True, exist_ok=True)
    from qwen_tts import Qwen3TTSModel
    dev = "cuda:0" if torch.cuda.is_available() else "cpu"
    dt = torch.bfloat16 if dev != "cpu" and torch.cuda.is_bf16_supported() else (torch.float16 if dev != "cpu" else torch.float32)
    if dev != "cpu" and not torch.cuda.is_bf16_supported(): dt = torch.bfloat16   # Qwen3-TTS instable en fp16 : bf16 émulé
    if dev == "cpu": torch.set_num_threads(os.cpu_count() or 4)
    nom = os.environ.get("RELIGION_TTS") or ("Qwen/Qwen3-TTS-12Hz-0.6B-Base" if dev == "cpu" else "Qwen/Qwen3-TTS-12Hz-1.7B-Base")
    print("voix :", nom, dev, flush=True)                       # sans GPU (GitHub Actions) : modèle léger, ~12 s de calcul par s de voix
    m = Qwen3TTSModel.from_pretrained(nom, device_map=dev, dtype=dt, attn_implementation="sdpa")
    todo = [(L, run / "voix") for L in lire_json(run / "lines.json")]
    todo += [(L, CACHE / "voix") for L in CTA if not (CACHE / "voix" / f"{L['id']}.wav").exists()]
    for L, d in todo:
        f = d / f"{L['id']}.wav"
        if f.exists(): continue
        a, sr = dire(m, L)
        sf.write(f, a, sr); print(L["id"], round(len(a) / sr, 1), "s", flush=True)


if __name__ == "__main__":
    main()
