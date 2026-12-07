"""Télécharge le catalogue français de HadeethEnc (hadeethenc.com, API publique) -> fr.json.
Reprend là où il s'est arrêté. python telecharger.py"""
import json, time, urllib.request
from pathlib import Path

D = Path(__file__).resolve().parent; OUT = D / "fr.json"
API = "https://hadeethenc.com/api/v1"


def get(path):
    for essai in range(4):
        try:
            req = urllib.request.Request(API + path, headers={"User-Agent": "studio-religion/1.0"})
            return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
        except Exception as e:
            time.sleep(3 * (essai + 1)); err = e
    raise err


cats = get("/categories/list/?language=fr")
ids = {}
for c in cats:
    page = 1
    while True:
        r = get(f"/hadeeths/list/?language=fr&category_id={c['id']}&page={page}&per_page=100")
        for h in r["data"]: ids[h["id"]] = h["title"]
        if page >= int(r["meta"]["last_page"]): break
        page += 1; time.sleep(0.3)
print(len(ids), "hadiths dans", len(cats), "catégories", flush=True)
data = json.load(open(OUT, encoding="utf-8")) if OUT.exists() else {}
for i, hid in enumerate(ids):
    if hid in data: continue
    try: data[hid] = get(f"/hadeeths/one/?language=fr&id={hid}")
    except Exception as e: print("échec", hid, e); continue
    if i % 50 == 0:
        json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False); print(i, "/", len(ids), flush=True)
    time.sleep(0.35)
json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
print("terminé", len(data))
