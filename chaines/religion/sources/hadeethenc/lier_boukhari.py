"""Relie chaque hadith HadeethEnc « rapporté par Al-Bukhârî » à son numéro dans Sahih al-Boukhari,
en comparant les textes ARABES (trigrammes de mots, sans voyelles). -> bukhari_map.json
python lier_boukhari.py"""
import json, re
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent; B = D.parent / "boukhari"


def ar_norm(s):
    s = re.sub(r"[ً-ْٰـ]", "", s)                    # voyelles, tatweel
    s = re.sub(r"[إأآا]", "ا", s).replace("ى", "ي").replace("ة", "ه")
    s = re.sub(r"[^ء-ي ]", " ", s)
    s = re.sub(r"صلي الله عليه وسلم|رضي الله عنهما|رضي الله عنها|رضي الله عنه", " ", s)
    return s.split()


def grams(ws, n=3): return {" ".join(ws[i:i + n]) for i in range(len(ws) - n + 1)}


he = json.load(open(D / "fr.json", encoding="utf-8"))
bk = {h["hadithnumber"]: h for h in json.load(open(B / "ara-bukhari.json", encoding="utf-8"))["hadiths"] if h["text"].strip()}
idx = defaultdict(set)
bg = {}
for n, h in bk.items():
    g = grams(ar_norm(h["text"])); bg[n] = g
    for x in g: idx[x].add(n)
out = {}
for hid, h in he.items():
    if not re.search(r"b[uû]kh", h.get("attribution", ""), re.I): continue
    g = grams(ar_norm(h.get("hadeeth_ar", "")))
    if len(g) < 4: continue
    votes = defaultdict(int)
    for x in g:
        if len(idx.get(x, ())) <= 40:
            for n in idx[x]: votes[n] += 1
    if not votes: continue
    n, v = max(votes.items(), key=lambda kv: kv[1])
    out[hid] = {"bukhari": n, "score": round(v / len(g), 3)}
json.dump(out, open(D / "bukhari_map.json", "w", encoding="utf-8"), indent=1)
sc = [o["score"] for o in out.values()]
print(len(out), "reliés ;", sum(s >= 0.6 for s in sc), "avec score >= 0.6 ;", sum(s >= 0.4 for s in sc), ">= 0.4")
