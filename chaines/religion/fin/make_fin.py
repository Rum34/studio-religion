"""Séquence de fin de la chaîne religion : ciel de nuit + pleine lune,
récitation de Taha 20:55 (Shuraim), sous-titre français vert épais.

    python chaines/religion/fin/make_fin.py            -> fin_2055.mp4 (+ still fin_2055.png)
    python chaines/religion/fin/make_fin.py --still    -> seulement le still
"""
import math, random, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AUDIO = HERE.parent / "recitation" / "020055_shuraim.mp3"
FONT = ROOT / "assets" / "fonts" / "Montserrat-Black.ttf"
FONT_REF = ROOT / "assets" / "fonts" / "Montserrat-Medium.ttf"
OUT = HERE / "fin_2055.mp4"

W, H, FPS = 1080, 1920, 30
LEAD, REC, TAIL = 0.5, 6.8, 1.4          # silence avant / récitation / tenue après
DUR = LEAD + REC + TAIL
INK = (24, 20, 30)
# morceaux du sous-titre, calés sur les mots récités (whisper)
SEGMENTS = [
    (0.00, "C'est d'elle (la terre)|que Nous vous avons créés,"),        # minha khalaqnakum
    (1.44, "et en elle|Nous vous retournerons,"),                         # wa fiha nu'idukum
    (3.18, "et d'elle Nous vous ferons sortir|une fois encore."),         # wa minha nukhrijukum târatan ukhrâ
]
REF = "Coran · sourate Taha (20), verset 55"
GREEN, GREEN_DARK = (142, 218, 103), (0, 0, 0)   # GREEN_DARK = contour (noir pur)


SKY = HERE / "ciel_nuit.png"      # image de fond fournie par l'utilisateur (sinon ciel dessiné)


def background():
    if SKY.exists():
        im = Image.open(SKY).convert("RGB")
        k = max(W / im.width, H / im.height)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        l, t = (im.width - W) // 2, (im.height - H) // 2
        im = im.crop((l, t, l + W, t + H))
        # léger voile sombre en bas pour la lisibilité du sous-titre
        g = np.clip((np.arange(H) - H * 0.5) / (H * 0.5), 0, 1)[:, None, None] * 0.35
        return Image.fromarray((np.asarray(im) * (1 - g)).astype(np.uint8))
    img = Image.new("RGB", (W, H))
    top, bot = np.array([8, 12, 38]), np.array([38, 46, 96])
    t = np.linspace(0, 1, H)[:, None] ** 1.3
    grad = (top * (1 - t) + bot * t).astype(np.uint8)
    img = Image.fromarray(np.repeat(grad[:, None, :], W, axis=1).reshape(H, W, 3))
    d = ImageDraw.Draw(img)
    rnd = random.Random(7)
    for _ in range(170):                                   # étoiles
        x, y, r = rnd.randrange(W), rnd.randrange(int(H * 0.62)), rnd.choice([1, 1, 2, 2, 3])
        c = rnd.randint(170, 255)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(c, c, min(255, c + 20)))
    # halo de la lune
    mx, my, mr = 700, 360, 62
    halo = Image.new("L", (W, H), 0)
    ImageDraw.Draw(halo).ellipse([mx - mr * 3, my - mr * 3, mx + mr * 3, my + mr * 3], fill=70)
    halo = halo.filter(ImageFilter.GaussianBlur(50))
    img = Image.composite(Image.new("RGB", (W, H), (150, 160, 210)), img, halo)
    d = ImageDraw.Draw(img)
    d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(246, 240, 212), outline=INK, width=4)
    for cx, cy, cr in [(-60, -40, 34), (50, 30, 46), (-20, 80, 22), (70, -80, 20)]:   # cratères en aplat
        k = mr / 170; cx, cy, cr = cx * k, cy * k, cr * k
        d.ellipse([mx + cx - cr, my + cy - cr, mx + cx + cr, my + cy + cr], fill=(226, 218, 186))
    # dunes en aplats + contours
    def dune(base, amp, phase, fill):
        pts = [(x, base + amp * math.sin(x / W * math.pi * 1.6 + phase)) for x in range(-20, W + 21, 20)]
        poly = pts + [(W + 20, H + 20), (-20, H + 20)]
        d.polygon(poly, fill=fill)
        d.line(pts, fill=INK, width=6, joint="curve")
    dune(1180, 50, 0.6, (34, 34, 70))
    dune(1300, 60, 2.4, (26, 26, 56))
    dune(1440, 40, 4.0, (18, 18, 42))
    return img


def wrap(text, font, maxw, d):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw:
            cur = t
        else:
            lines.append(cur); cur = w
    return lines + [cur]


def subtitle_layer(n_visible, alphas):
    """Calque RGBA du sous-titre : n morceaux, chacun avec son alpha (0..1)."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    font = ImageFont.truetype(str(FONT), 56)
    lines = []                                   # (texte, index du morceau)
    for i, (_, txt) in enumerate(SEGMENTS):
        lines += [(l, i) for part in txt.split("|") for l in wrap(part, font, W - 90, d)]
    lh = 74
    y = 1390 - len(lines) * lh // 2
    for txt, i in lines:
        if i < n_visible and alphas[i] > 0:
            a = int(255 * alphas[i])
            x = (W - d.textlength(txt, font=font)) / 2
            d.text((x, y), txt, font=font, fill=GREEN + (a,), stroke_width=2, stroke_fill=GREEN_DARK + (a,))
        y += lh
    if n_visible:
        fr = ImageFont.truetype(str(FONT_REF), 34)
        a = int(200 * alphas[0])
        d.text(((W - d.textlength(REF, font=fr)) / 2, y + 30), REF, font=fr, fill=(225, 230, 245, a))
    return layer


def frame(t, bg):
    rt = t - LEAD
    alphas = [max(0.0, min(1.0, (rt - s) / 0.35)) for s, _ in SEGMENTS]
    n = sum(1 for s, _ in SEGMENTS if rt >= s)
    fade = min(1.0, t / 0.5, (DUR - t) / 0.4 if DUR - t < 0.4 else 1.0)
    img = bg.copy().convert("RGBA")
    img.alpha_composite(subtitle_layer(n, alphas))
    img = img.convert("RGB")
    if fade < 1:
        img = Image.blend(Image.new("RGB", (W, H)), img, max(0.0, fade))
    return img


def main():
    bg = background()
    frame(LEAD + 5.0, bg).save(HERE / "fin_2055.png")
    if "--still" in sys.argv:
        return
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-itsoffset", str(LEAD), "-i", str(AUDIO),
           "-filter_complex", f"[1:a]apad,atrim=0:{DUR},afade=t=out:st={DUR-0.4}:d=0.4[a]",
           "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", str(DUR), str(OUT)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for k in range(int(DUR * FPS)):
        t = k / FPS
        f = frame(t, bg)
        p.stdin.write(f.tobytes())
    p.stdin.close(); p.wait()
    print("OK", OUT)


if __name__ == "__main__":
    main()
