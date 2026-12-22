"""Étape 5 : montage. Fond tiré au hasard (vidéo de fonds/ en boucle, muette, teintée ; ou dégradé façon ciel)
+ titre + sous-titres + parchemin source (2 s, muet) -> fin Taha 20:55 -> abonne-toi FR/EN.
Plus de 2:59 au total (récit + fin + abonne-toi) -> vidéo HORIZONTALE 1920x1080 (plus un Short).
python montage.py <dossier_run> [--planche] [--horizontal]"""
import math, random, re, subprocess, sys, zlib
from pathlib import Path
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFont
from commun import (W, H, FPS, SR, F_BLACK, F_MED, F_SAWS, FONDS, FIN, CIEL, CACHE, lire_json, ecrire_json)

LEAD, GAP, GAP_LONG, PARCH = 0.4, 0.38, 0.65, 2.0
MAX_SHORT = 179.0      # au-delà de 2:59, YouTube ne la prend plus en Short -> format horizontal
HORIZ = False          # mis à True par main() quand la vidéo dépasse MAX_SHORT (W, H passent à 1920x1080)
TEINTES = {"naturel": "eq=saturation=0.9", "noir et blanc": "hue=s=0", "sépia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
           "bleu nuit": "colorbalance=bs=0.35:bm=0.2:rs=-0.15:rm=-0.1,eq=saturation=0.7"}
DEGRADES = {"noir → blanc": ("0x0b0b0e", "0xeeeeee"), "marron → blanc": ("0x3a2414", "0xf3e7d6"), "bleu → blanc": ("0x0d2a5c", "0xeaf3ff"),
            "bleu nuit → ciel": ("0x050b1e", "0x7fb2e5"), "ocre → crème": ("0x6b3f12", "0xfff4dc")}


def font(p, s): return ImageFont.truetype(p, int(s))
def ease(x): x = min(max(x, 0), 1); return x * x * (3 - 2 * x)


# --- fond ----------------------------------------------------------------------
AMBIANCES = {"oiseaux": "oiseaux.ogg", "vent": "vent_doux.ogg", "vagues": "vagues.ogg", "pluie": "pluie.ogg", "grillons": "nuit_grillons.ogg"}
VOL_AMB = 0.035         # ambiance TRÈS basse sous la voix (pic voix = 0.89, soit environ -28 dB)


def choisir_ambiance(fond, seed):
    r = random.Random(seed * 7 + 1)
    if fond["type"] == "video": return r.choice(["pluie", "vent", "grillons"])
    if fond["type"] == "image":                     # image de nuit -> grillons / vent ; de jour -> oiseaux / vent
        return r.choice(["grillons", "vent"] if fond.get("lumiere", 0.5) < 0.35 else ["oiseaux", "vent"])
    sombre = fond["nom"].startswith(("noir", "bleu nuit", "marron")) and fond["sens"] > 0
    return r.choice(["grillons", "vent"] if sombre else ["oiseaux", "vent", "vagues"])


def piste_ambiance(nom, dur):
    from commun import ROOT
    v = charger_wav(ROOT / "assets/sfx" / AMBIANCES[nom]); v = v / (np.abs(v).max() or 1)
    n, xf = int(dur * SR), int(1.5 * SR)
    out = np.zeros(n + len(v), np.float32); i = 0; ramp = np.linspace(0, 1, xf, dtype=np.float32)
    while i < n:                                   # boucle avec fondu enchaîné de 1,5 s
        seg = v.copy(); seg[:xf] *= ramp; seg[-xf:] *= ramp[::-1]
        out[i:i + len(seg)] += seg; i += len(seg) - xf
    out = out[:n]; f = int(1.0 * SR)
    out[:f] *= np.linspace(0, 1, f); out[-f:] *= np.linspace(1, 0, f)
    return out * VOL_AMB


def choisir_fond(seed):
    r = random.Random(seed)
    vids = sorted(FONDS.glob("*.mp4"))
    imgs = sorted(p for p in FONDS.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
    tirage = r.random()
    if imgs and (tirage < 0.5 or not vids):        # images : 50 % ; vidéos : 30 % ; dégradés : 20 %
        im = r.choice(imgs)
        g = Image.open(im).convert("L"); g.thumbnail((64, 64)); lum = float(np.asarray(g).mean()) / 255
        return {"type": "image", "fichier": im.name, "lumiere": round(lum, 2), "sens": r.choice([-1, 1]),
                "zoom": r.choice(["avant", "arriere"])}
    if vids and tirage < 0.8:
        v = r.choice(vids); t = r.choice(list(TEINTES))
        return {"type": "video", "fichier": v.name, "teinte": t, "debut": round(r.uniform(0, 20), 1), "sens": r.choice([-1, 1])}
    return {"type": "degrade", "nom": r.choice(list(DEGRADES)), "sens": r.choice([-1, 1])}


def flux_image(f, dur):
    """Image fixe animée : lent zoom (avant ou arrière) + léger glissement, recadrée en 1080x1920."""
    im = Image.open(FONDS / f["fichier"]).convert("RGB")
    k = max(W / im.width, H / im.height) * 1.18                     # marge pour zoomer et glisser
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    n = int(dur * FPS) + 2
    for i in range(n):
        u = i / max(1, n - 1); u = u * u * (3 - 2 * u)
        z = 1.0 + 0.15 * (u if f["zoom"] == "avant" else 1 - u)        # fenêtre plus petite = plus zoomé
        cw, ch = im.width / z / 1.0, im.height / z / 1.0
        cw, ch = min(cw, im.width), min(ch, im.height)
        cw, ch = min(cw, ch * W / H), min(ch, cw * H / W)
        mx, my = (im.width - cw) / 2, (im.height - ch) / 2
        x0 = mx + f["sens"] * mx * 0.6 * (u - 0.5) * 2; y0 = my
        yield im.crop((round(x0), round(y0), round(x0 + cw), round(y0 + ch))).resize((W, H), Image.BILINEAR)


def flux_fond(f, dur):
    if f["type"] == "image":
        yield from flux_image(f, dur); return
    if f["type"] == "video":
        src = FONDS / f["fichier"]
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout)
        sc = f"scale={round(W * 1.25)}:-2" if HORIZ else "scale=-2:2160"
        vf = (f"{sc},crop={W}:{H}:x='(iw-{W})/2+{f['sens']}*(iw-{W})/2*0.8*sin(t/14)':y='(ih-{H})/2',fps={FPS},"
              f"{TEINTES[f['teinte']]},eq=brightness=0.06:contrast=1.15")
        cmd = ["ffmpeg", "-v", "error", "-stream_loop", "-1", "-ss", str(f["debut"] % max(1, d - 1)), "-i", str(src), "-t", str(dur), "-an", "-vf", vf]
    else:
        c0, c1 = DEGRADES[f["nom"]]
        if f["sens"] < 0: c0, c1 = c1, c0
        cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
               f"gradients=s={W}x{H + 680}:c0={c0}:c1={c1}:x0={W // 2}:y0=0:x1={W // 2}:y1={H + 680}:nb_colors=2:type=linear:speed=0:rate={FPS}:duration={dur}",
               "-vf", f"crop={W}:{H}:0:'340+{f['sens']}*330*sin(t/9)',noise=alls=5:allf=t,vignette=PI/5"]
    p = subprocess.Popen(cmd + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    n, last = 0, None
    while True:
        b = p.stdout.read(W * H * 3)
        if len(b) < W * H * 3: break
        last = Image.frombytes("RGB", (W, H), b); n += 1; yield last
    while last is not None and n < int(dur * FPS) + 2: n += 1; yield last


# --- timeline ------------------------------------------------------------------
def timeline(lines, words):
    t, voix, subs = LEAD, [], []
    for L in lines:
        w = words[L["id"]]; off = t - w["start"]
        voix.append((off, L["id"]))
        if L["id"] != "t": subs.append((L["id"], off))
        g = 0.7 if L["id"] == "t" else (GAP_LONG if L["text"].rstrip()[-1:] in "?…" or L["id"] == "n1" else GAP)
        t = off + w["end"] + g
    return voix, subs, t


PETITS = {"le", "la", "les", "l'", "un", "une", "des", "de", "du", "d'", "à", "au", "aux", "et", "ou", "ne", "n'", "que",
          "qu'", "qui", "chez", "en", "dans", "sur", "par", "pour", "avec", "sans", "son", "sa", "ses", "mon", "ma", "mes",
          "ton", "ta", "tes", "ce", "cet", "cette", "il", "elle", "je", "tu", "nous", "vous", "ils", "elles", "se", "s'", "lui", "y"}


def chunks(ws, maxc=24):
    """Coupe aux ponctuations, puis découpe chaque morceau long en parts équilibrées (jamais un mot seul en fin)."""
    clauses, cur = [], []
    for w in ws:
        cur.append(w)
        if w["w"][-1] in ",.?:…!;»": clauses.append(cur); cur = []
    if cur: clauses.append(cur)
    out = []
    for c in clauses:
        if out and len(c) == 1 and len(" ".join(x["w"] for x in out[-1] + c)) <= maxc + 8:
            out[-1] = out[-1] + c; continue
        L = len(" ".join(x["w"] for x in c))
        n = max(1, math.ceil(L / maxc))
        if n == 1: out.append(c); continue
        cible, part, acc = L / n, [], 0
        for w in c:
            if part and acc + len(w["w"]) / 2 > cible and len(out) < 10**6:
                reste = []  # ne jamais finir une ligne sur un petit mot (« chez le », « et ne »)
                while len(part) > 1 and part[-1]["w"].lower().strip("«»\"“”") in PETITS: reste.insert(0, part.pop())
                out.append(part); part = reste; acc = sum(len(x["w"]) + 1 for x in reste)
            part.append(w); acc += len(w["w"]) + 1
        if len(part) == 1 and out: out[-1] = out[-1] + part
        else: out.append(part)
    return out


def sous_titres(subs, words):
    sc = []
    for vid, off in subs:
        cs = chunks(words[vid]["words"], maxc=40)
        for i in range(len(cs) - 1, 0, -1):  # ﷺ ne commence jamais un sous-titre : il reste collé à « Prophète »
            while cs[i] and "ﷺ" in cs[i][0]["w"]: cs[i - 1].append(cs[i].pop(0))
        cs = [c for c in cs if c]
        for i, c in enumerate(cs):
            s = off + c[0]["s"] - 0.05
            e = off + (cs[i + 1][0]["s"] - 0.05 if i + 1 < len(cs) else c[-1]["e"] + 0.35)
            sc.append([s, e, [(w["w"], off + w["s"]) for w in c]])
    sc.sort(key=lambda c: c[0])
    for i in range(len(sc) - 1): sc[i][1] = min(sc[i][1], sc[i + 1][0])
    return sc


def dessiner_sub(im, t, sc):
    d = ImageDraw.Draw(im)
    for s, e, ws in sc:
        if not (s <= t < e): continue
        # Style « bandeau + livre » (validé 2026-12-11) : Amiri crème sur bandeau sombre arrondi, 2 lignes max,
        # mot en cours doré et souligné. Taille fixe ; ne réduit que si un mot très long déborde.
        a = ease((t - s) / 0.15)
        mots = [w for w, _ in ws]; cur = max([i for i, (_, ts) in enumerate(ws) if ts <= t], default=-1)
        taille, maxw = (74, 1500) if HORIZ else (88, W - 220)
        while True:
            f = font(F_SAWS, taille); sp = d.textlength(" ", font=f)
            lw = [d.textlength(m, font=f) for m in mots]
            tot = sum(lw) + sp * (len(mots) - 1)
            if tot <= maxw: lignes = [list(range(len(mots)))]
            else:  # coupe équilibrée en 2 lignes
                best = None
                for c in range(1, len(mots)):
                    g = sum(lw[:c]) + sp * (c - 1); dr = sum(lw[c:]) + sp * (len(mots) - c - 1)
                    if best is None or max(g, dr) < best[0]: best = (max(g, dr), c)
                lignes = [list(range(best[1])), list(range(best[1], len(mots)))]
            larg = [sum(lw[i] for i in L) + sp * (len(L) - 1) for L in lignes]
            if max(larg) <= maxw or taille <= 56: break
            taille -= 4
        lh = taille * 1.27; bw = max(max(larg) + 110, 560); bh = len(lignes) * lh + 34
        y0 = (H * 0.80 if HORIZ else 1245) - bh / 2 + 10  # vertical : ~65 % de la hauteur (planche validée) ; horizontal : tiers bas
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ov).rounded_rectangle(((W - bw) / 2, y0 - 10, (W + bw) / 2, y0 - 10 + bh), 36,
                                             fill=(8, 10, 16, int(170 * a)))
        im.paste(ov, (0, 0), ov); d = ImageDraw.Draw(im)
        for L, lg, li in zip(lignes, larg, range(len(lignes))):
            x = (W - lg) / 2; y = y0 + li * lh
            for i in L:
                actif = i == cur and "ﷺ" not in mots[i]
                col = (255, 200, 90) if actif else (255, 246, 228)
                d.text((x, y), mots[i], font=f, fill=col)
                if actif: d.line((x, y + taille * 1.2, x + lw[i], y + taille * 1.2), fill=col, width=5)
                x += lw[i] + sp


def lignes_titre(titre, d, f, maxw):
    out, cur = [], ""
    for m in titre.split():
        if cur and d.textlength(cur + " " + m, font=f) > maxw: out.append(cur); cur = m
        else: cur = (cur + " " + m).strip()
    return out + [cur]


def dessiner_titre(im, t, titre, fin_t):
    if t > fin_t + 0.6: return
    a = ease(t / 0.5) * (1 - ease((t - fin_t) / 0.6))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    sz = 120; f = font(F_BLACK, sz); mw = 1500 if HORIZ else W - 120
    ls = lignes_titre(titre, d, f, mw)
    while len(ls) > 3 or any(d.textlength(l, font=f) > mw + 40 for l in ls): sz -= 6; f = font(F_BLACK, sz); ls = lignes_titre(titre, d, f, mw)
    fs = font(F_SAWS, sz * 1.25); col = (255, 238, 205, int(255 * a)); sc = (15, 10, 6, int(255 * a))
    for i, l in enumerate(ls):  # ﷺ absent de Montserrat : dessiné en Amiri
        morceaux = l.split("ﷺ"); y = (H / 2 - len(ls) * sz * 0.56 - 60 if HORIZ else 330) + i * sz * 1.12
        x = (W - sum(d.textlength(m, font=f) for m in morceaux) - d.textlength("ﷺ", font=fs) * (len(morceaux) - 1)) / 2
        for j, m in enumerate(morceaux):
            d.text((x, y), m, font=f, fill=col, stroke_width=11, stroke_fill=sc); x += d.textlength(m, font=f)
            if j < len(morceaux) - 1:
                d.text((x, y - sz * 0.3), "ﷺ", font=fs, fill=col, stroke_width=6, stroke_fill=sc); x += d.textlength("ﷺ", font=fs)
    im.paste(ov, (0, 0), ov)


def parchemin(h):
    w, hh = 900, 1100
    yy, xx = np.mgrid[0:hh, 0:w].astype(np.float32)
    r = ((xx - w / 2) / (w * 0.62)) ** 2 + ((yy - hh / 2) / (hh * 0.62)) ** 2
    base = np.array([230, 208, 165], np.float32) * (1 - 0.32 * np.clip(r, 0, 1.4))[..., None]
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(im); ink = (70, 40, 20); cx = w / 2
    d.rectangle((0, 0, w - 1, hh - 1), outline=ink, width=8)
    nom = re.sub(r"[`‘’´]", "", h["rapporteur"]).strip() or "un compagnon"
    def ct(y, s, f):
        while d.textlength(s, font=f) > w - 80: f = font(f.path, f.size - 4)
        d.text((cx - d.textlength(s, font=f) / 2, y), s, font=f, fill=ink)
    ct(140, "D'après", font(F_MED, 56)); ct(230, nom, font(F_BLACK, 72)); ct(345, "(qu'Allah l'agrée)", font(F_MED, 50))
    d.line((cx - 230, 480, cx + 230, 480), fill=ink, width=4); d.ellipse((cx - 13, 467, cx + 13, 493), fill=ink)
    num = f" n° {h['numero']}" if h.get("numero") else ""
    ct(560, f"Hadith {h.get('grade_court') or 'authentique'}{num}".strip(), font(F_BLACK, 56))
    ct(660, f"rapporté par {h.get('imam', '')}", font(F_MED, 48))
    ct(740, h.get("recueil", ""), font(F_BLACK, 66))
    if h.get("hadeethenc_id"): ct(900, "Traduction : HadeethEnc.com", font(F_MED, 40))
    return im


# --- abonne-toi (fait une fois, gardé dans cache/) --------------------------------
def charger_wav(p):
    a = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(a, np.float32).copy()


def encoder(frames, n, audio, path):
    wav = path.with_suffix(".wav"); sf.write(wav, audio, SR)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium",
                          "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", str(path)], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(frames(i).tobytes())
        if i % 300 == 0: print(f"{path.name} {i}/{n}", flush=True)
    p.stdin.close(); p.wait()


def cta():
    out = CACHE / ("abonne_h.mp4" if HORIZ else "abonne.mp4")
    if out.exists(): return out
    WC = lire_json(CACHE / "words_cta.json"); c1, c2 = WC["c1"], WC["c2"]
    T1 = 0.4; T2 = T1 + (c1["end"] - c1["start"]) + 0.35; DUR = T2 + (c2["end"] - c2["start"]) + 1.3
    sky = Image.open(CIEL).convert("RGB"); k = max(W / sky.width, H / sky.height)
    sky = sky.resize((round(sky.width * k), round(sky.height * k)), Image.LANCZOS).crop((0, 0, W, H))
    def frame(i):
        t = i / FPS; im = sky.copy(); d = ImageDraw.Draw(im, "RGBA")
        dy = -400 if HORIZ else 0  # horizontal : tout remonte de 400 px
        for s, y, t0 in (("Abonne-toi pour", 620 + dy, T1), ("de nouveaux récits.", 720 + dy, T1), ("Subscribe for", 900 + dy, T2), ("new stories.", 990 + dy, T2)):
            if t < t0: continue
            a = ease((t - t0) / 0.3); f = font(F_BLACK, 84 if t0 == T1 else 70)
            col = (255, 255, 255, int(255 * a)) if t0 == T1 else (255, 226, 150, int(255 * a))
            d.text(((W - d.textlength(s, font=f)) / 2, y), s, font=f, fill=col, stroke_width=7, stroke_fill=(10, 10, 20, int(255 * a)))
        since = t - (T1 + 0.2)
        if since >= 0:
            bk = min(1.0, since / 0.3); bk = (1 + 0.15 * math.sin(bk * math.pi) if bk < 1 else 1.0) * min(1, since / 0.15)
            clic = 1.2 <= since < 1.45; done = since >= 1.45
            w, h, x, y = 520 * bk, 136 * bk, W / 2, 1300 + dy
            d.rounded_rectangle((x - w / 2 + 8, y - h / 2 + 10, x + w / 2 + 8, y + h / 2 + 10), 68 * bk, fill=(5, 5, 10, 200))
            col = (150, 150, 150) if done else ((180, 25, 25) if clic else (224, 36, 36))
            d.rounded_rectangle((x - w / 2, y - h / 2, x + w / 2, y + h / 2), 68 * bk, fill=col, outline=(20, 15, 15), width=6)
            if bk > 0.5:
                s = "ABONNÉ" if done else "S'ABONNER"; f = font(F_BLACK, 58 * bk)
                d.text((x - d.textlength(s, font=f) / 2, y - 36 * bk), s, font=f, fill=(255, 255, 255))
            if 0.8 <= since < 1.7:
                q = ease((since - 0.8) / 0.4); cx, cy = x + 300 - 150 * q, y + 190 - 140 * q
                d.ellipse((cx - 26, cy - 26, cx + 26, cy + 26), fill=(242, 242, 242), outline=(20, 15, 15), width=5)
        if t > DUR - 0.5: im = Image.blend(im, Image.new("RGB", (W, H)), ease((t - (DUR - 0.5)) / 0.5))
        return im
    audio = np.zeros(int(DUR * SR), np.float32)
    for t0, vid in ((T1, "c1"), (T2, "c2")):
        v = charger_wav(CACHE / "voix" / f"{vid}.wav")[int(WC[vid]["start"] * SR):]; v = v * (0.89 / (np.abs(v).max() or 1))
        i = int(t0 * SR); n = min(len(v), len(audio) - i); audio[i:i + n] += v[:n]
    from commun import ROOT
    clic = charger_wav(ROOT / "assets/sfx/clic.wav"); i = int((T1 + 1.4) * SR); audio[i:i + len(clic)] += clic[: len(audio) - i] * 0.5
    encoder(frame, int(DUR * FPS), audio, out)
    return out


# --- miniature (simple) ----------------------------------------------------------
def miniature(run, fond, h):
    g = flux_fond(fond, 1.0); im = next(g).copy(); g.close()
    im = Image.blend(im, Image.new("RGB", (W, H)), 0.35)
    d = ImageDraw.Draw(im)
    def ligne(y, s, taille, col, police=F_BLACK, maxw=W - 100):
        f = font(police, taille)
        while d.textlength(s.replace("ﷺ", "  "), font=f) > maxw: taille -= 4; f = font(police, taille)
        fs = font(F_SAWS, taille * 1.3); morceaux = s.split("ﷺ")
        tw = sum(d.textlength(m, font=f) for m in morceaux) + d.textlength("ﷺ", font=fs) * (len(morceaux) - 1)
        x = (W - tw) / 2
        for i, m in enumerate(morceaux):
            d.text((x, y), m, font=f, fill=col, stroke_width=max(4, taille // 12), stroke_fill=(10, 8, 6)); x += d.textlength(m, font=f)
            if i < len(morceaux) - 1:
                d.text((x, y - taille * 0.35), "ﷺ", font=fs, fill=col, stroke_width=4, stroke_fill=(10, 8, 6)); x += d.textlength("ﷺ", font=fs)
        return taille
    Y = dict(hadith=110, recueil=330, numero=450, theme=650, l1=730) if HORIZ else dict(hadith=560, recueil=800, numero=960, theme=1230, l1=1320)
    ligne(Y["hadith"], "HADITH", 190, (255, 255, 255))
    ligne(Y["recueil"], h.get("recueil", ""), 92, (255, 214, 120))
    if h.get("numero"): ligne(Y["numero"], f"n° {h['numero']}", 150, (255, 255, 255))
    livre = h.get("theme", "")
    if livre:
        ligne(Y["theme"], f"{h.get('theme_label', 'Thème')} :", 64, (230, 230, 230), F_MED)
        ls, cur, f84 = [], "", font(F_BLACK, 84)
        for m in livre.split():
            if cur and d.textlength((cur + " " + m).replace("ﷺ", "  "), font=f84) > min(W - 140, 1500): ls.append(cur); cur = m
            else: cur = (cur + " " + m).strip()
        for i, l in enumerate((ls + [cur])[:3 if HORIZ else 9]): ligne(Y["l1"] + i * 100, l, 84, (255, 214, 120))
    im.save(run / "miniature.jpg", quality=92)
    return run / "miniature.jpg"


def duree(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout or 0)


def duree_cta():
    WC = lire_json(CACHE / "words_cta.json"); c1, c2 = WC["c1"], WC["c2"]
    return 0.4 + (c1["end"] - c1["start"]) + 0.35 + (c2["end"] - c2["start"]) + 1.3


# --- principal -----------------------------------------------------------------
def main():
    run = Path(sys.argv[1]); sys.stdout.reconfigure(encoding="utf-8")
    lines, words, h = lire_json(run / "lines.json"), lire_json(run / "words.json"), lire_json(run / "hadith.json")
    voix, subs, t_fin = timeline(lines, words)
    DUR = t_fin + PARCH
    total = DUR + duree(FIN) + duree_cta()
    if total > MAX_SHORT or "--horizontal" in sys.argv:
        global HORIZ, W, H
        HORIZ, W, H = True, 1920, 1080
    print(f"durée totale {total:.1f} s -> {'HORIZONTAL 1920x1080' if HORIZ else 'vertical 1080x1920 (Short)'}", flush=True)
    graine = zlib.crc32(str(h.get("cle") or h["hadithnumber"]).encode()) % 100000
    fond = choisir_fond(graine); fond["format"] = "horizontal" if HORIZ else "vertical"; ecrire_json(run / "fond.json", fond)
    miniature(run, fond, h)
    sc = sous_titres(subs, words)
    titre = next(L["text"] for L in lines if L["id"] == "t")
    titre_fin = voix[1][0] + words["n1"]["start"] - 0.2
    parch = parchemin(h)
    if parch.height > H * 0.9: k = H * 0.9 / parch.height; parch = parch.resize((round(parch.width * k), round(parch.height * k)), Image.LANCZOS)
    px, py = (W - parch.width) // 2, (H - parch.height) // 2
    fl = flux_fond(fond, DUR + 0.2)

    def frame(i):
        t = i / FPS; im = next(fl).copy()
        if t < 0.4: im = Image.blend(Image.new("RGB", (W, H)), im, ease(t / 0.4))
        dessiner_titre(im, t, titre, titre_fin)
        if t < t_fin: dessiner_sub(im, t, sc)
        else:
            a = ease((t - t_fin) / 0.35)
            dark = Image.blend(im, Image.new("RGB", (W, H)), 0.45 * a)
            p = parch.copy(); p.putalpha(int(255 * a)); dark.paste(p, (px, py), p); im = dark
        return im

    if "--planche" in sys.argv:
        ts = [s + 0.3 for s, _, _ in sc[::max(1, len(sc) // 7)]][:7] + [t_fin + 1.0]
        ts[0] = 1.5
        ims, i = [], 0
        for k in range(int(max(ts) * FPS) + 2):
            im = frame(k)
            if i < len(ts) and k >= ts[i] * FPS: ims.append(im.resize((W // 4, H // 4))); i += 1
        sheet = Image.new("RGB", (W // 4 * len(ims), H // 4))
        for j, im in enumerate(ims): sheet.paste(im, (j * (W // 4), 0))
        sheet.save(run / "planche.png"); print("planche ok, fond", fond, "durée", round(DUR, 1)); return

    audio = np.zeros(int((DUR + 0.3) * SR), np.float32)
    for t0, vid in voix:
        v = charger_wav(run / "voix" / f"{vid}.wav"); v = v * (0.89 / (np.abs(v).max() or 1))
        i = int(t0 * SR)
        if i < 0: v, i = v[-i:], 0
        n = min(len(v), len(audio) - i); audio[i:i + n] += v[:n]
    amb = choisir_ambiance(fond, graine); fond["ambiance"] = amb; ecrire_json(run / "fond.json", fond)
    a2 = piste_ambiance(amb, DUR + 0.3)
    gain = np.ones(len(a2), np.float32); r = int(0.4 * SR)
    for t0, vid in voix:                     # silence total pendant chaque citation « » (paroles du Prophète ﷺ comprises)
        L = next(x for x in lines if x["id"] == vid)
        if "«" not in L["text"]: continue
        i0 = max(0, int((t0 + words[vid]["start"] - 0.3) * SR)); i1 = min(len(gain), int((t0 + words[vid]["end"] + 0.3) * SR))
        gain[i0:i1] = 0
        if i0 > r: gain[i0 - r:i0] = np.minimum(gain[i0 - r:i0], np.linspace(1, 0, r))
        if i1 + r < len(gain): gain[i1:i1 + r] = np.minimum(gain[i1:i1 + r], np.linspace(0, 1, r))
    a2 *= gain; audio[:len(a2)] += a2[:len(audio)]
    partA = run / "recit.mp4"
    encoder(frame, int(DUR * FPS), audio, partA)
    out = run / f"{run.name}.mp4"
    # fin Taha 20:55 (verticale) : telle quelle en Short ; en horizontal, centrée sur une copie floutée d'elle-même
    v1 = ("[1:v]split[fa][fb];[fa]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=30:2,eq=brightness=-0.15[fbg];"
          "[fb]scale=-2:1080[ffg];[fbg][ffg]overlay=(W-w)/2:0,fps=30,format=yuv420p,setsar=1[v1];") if HORIZ else \
         "[1:v]scale=1080:1920,fps=30,format=yuv420p,setsar=1[v1];"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(partA), "-i", str(FIN), "-i", str(cta()), "-filter_complex",
                    "[0:v]fps=30,format=yuv420p,setsar=1[v0];" + v1 + "[2:v]fps=30,format=yuv420p,setsar=1[v2];"
                    "[0:a]aresample=48000,aformat=channel_layouts=stereo[a0];[1:a]aresample=48000,aformat=channel_layouts=stereo[a1];[2:a]aresample=48000,aformat=channel_layouts=stereo[a2];"
                    "[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[v][a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(out)], check=True)
    print("ok", out, "fond", fond, "durée", round(DUR, 1))


if __name__ == "__main__":
    main()
