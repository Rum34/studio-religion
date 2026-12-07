"""Étape 1 : propose des hadiths HadeethEnc (traduction FR relue), TOUS recueils, SANS filtre de thème ni de longueur
(décision du 2026-12-05). Ordre : Boukhari (relié à son numéro par l'arabe) -> Muslim -> autres recueils
-> réserve « notre Boukhari » (fawazahmed0) quand tout HadeethEnc est épuisé.
python choisir.py [n]   -> affiche n candidats"""
import json, random, re, sys, urllib.request
from commun import REL, ETAT, lire_json, ecrire_json

HE = REL / "sources/hadeethenc"
BK = REL / "sources/boukhari"
SCORE_MIN = 0.4          # ressemblance minimale des textes arabes HadeethEnc / Boukhari
MOTS_RECIT = r"un homme|une femme|un bédouin|un bedouin|vint|arriva|demanda|racont|un jour|il y avait|nous étions|chien|chameau|" \
             r"enfant|garçon|voyage|pluie|eau|pain|nourriture|pauvre|aumône|sourire|aida|entra|sortit|rencontr|marchait"
SAWS = r"\((?:sur lui la paix et le salut|que la paix et le salut soient sur lui|qu[’']Allah le couvre d[’']éloges et le préserve|" \
       r"paix et salut sur lui|ﷺ)\)|[-—–]\s*(?:sur lui la paix et le salut|que la paix et le salut soient sur lui|qu[’']Allah le couvre d[’']éloges et le préserve)\s*[-—–]"
# recueils : nom arabe dans la référence HadeethEnc -> (titre FR, « rapporté par … »)
RECUEILS = [(r"صحيح البخاري", "Sahih Al-Boukhari", "l'imam Al-Boukhari"), (r"صحيح مسلم", "Sahih Muslim", "l'imam Muslim"),
            (r"سنن أبي داود", "Sunan Abî Dâwud", "l'imam Abû Dâwud"), (r"(?:سنن|جامع) الترمذي", "Jâmi' At-Tirmidhî", "l'imam At-Tirmidhî"),
            (r"سنن النسائي", "Sunan An-Nasâ'î", "l'imam An-Nasâ'î"), (r"سنن ابن ماجه", "Sunan Ibn Mâjah", "l'imam Ibn Mâjah"),
            (r"مسند أحمد", "Musnad Ahmad", "l'imam Ahmad"), (r"موطأ", "Al-Muwatta'", "l'imam Mâlik"), (r"سنن الدارمي", "Sunan Ad-Dârimî", "l'imam Ad-Dârimî")]


def nettoyer(t):
    t = re.sub(SAWS, "ﷺ", t, flags=re.I)
    return re.sub(r"\s+", " ", t).replace(" ,", ",").strip()


def rapporteur(h):
    intro = h.get("hadeeth_intro") or h["hadeeth"][:200]
    m = re.match(r"\s*(?:D[’']après\s+)?(.+?)\s*[(—–-]\s*qu[’']Allah", intro)
    nom = m.group(1).strip(" ,—–-") if m else ""
    nom = re.split(r"\s+(?:relate|rapporte|a dit|dit|raconte)|\s*[:«]", nom)[0].strip()
    return nom if 2 < len(nom) < 45 else ""


_cache = {}
def donnees():
    if not _cache:
        _cache["he"] = json.load(open(HE / "fr.json", encoding="utf-8"))
        _cache["map"] = json.load(open(HE / "bukhari_map.json", encoding="utf-8"))
        _cache["cats"] = lire_json(HE / "categories_fr.json", {})
        _cache["fr"] = {h["hadithnumber"]: h for h in json.load(open(BK / "fra-bukhari.json", encoding="utf-8"))["hadiths"]}
        _cache["en"] = {h["hadithnumber"]: h for h in json.load(open(BK / "eng-bukhari.json", encoding="utf-8"))["hadiths"]}
        _cache["ar"] = {h["hadithnumber"]: h for h in json.load(open(BK / "ara-bukhari.json", encoding="utf-8"))["hadiths"]}
    return _cache


def api_he(hid, langue):
    """Fiche HadeethEnc dans une autre langue (référence arabe, version anglaise), gardée en cache."""
    f = HE / f"cache_{langue}.json"; c = lire_json(f, {})
    if str(hid) not in c:
        try:
            req = urllib.request.Request(f"https://hadeethenc.com/api/v1/hadeeths/one/?language={langue}&id={hid}", headers={"User-Agent": "studio-religion"})
            c[str(hid)] = json.load(urllib.request.urlopen(req, timeout=30)); ecrire_json(f, c)
        except Exception as e:
            print("HadeethEnc", langue, hid, "indisponible :", e); return {}
    return c[str(hid)]


def grade_court(g):
    return "authentique" if re.search(r"authenti", g, re.I) else ("bon" if re.search(r"\bbon\b", g, re.I) else "")


def fiche(hid):
    d = donnees(); hid = str(hid); h = d["he"][hid]; m = d["map"].get(hid)
    cats = [d["cats"].get(str(c), "") for c in (h.get("categories") or [])]
    base = {"source": "hadeethenc", "hadeethenc_id": hid, "cle": f"he:{hid}", "text": nettoyer(h["hadeeth"]),
            "rapporteur": rapporteur(h), "attribution": h.get("attribution", ""), "grade": h.get("grade", ""),
            "grade_court": grade_court(h.get("grade", "")), "explication": nettoyer(h.get("explanation", "")),
            "lien": f"https://hadeethenc.com/fr/browse/hadith/{hid}", "ar_hadeethenc": h.get("hadeeth_ar", ""),
            "theme_label": "Thème", "theme": next((c for c in cats if c), "")}
    if m and m["score"] >= SCORE_MIN:                                  # Boukhari : numéro trouvé par l'arabe
        n = m["bukhari"]; from livres import LIVRES
        en = d["en"].get(n, {}).get("text", "")
        return {**base, "recueil": "Sahih Al-Boukhari", "imam": "l'imam Al-Boukhari", "numero": n, "hadithnumber": n,
                "score_arabe": m["score"], "sunnah": f"https://sunnah.com/bukhari:{n}", "reference": d["fr"][n]["reference"],
                "theme_label": "Livre", "theme": LIVRES.get(d["fr"][n]["reference"]["book"], base["theme"]),
                "rapporteur": base["rapporteur"] or (re.match(r"\s*Narrated ([^:]{2,50}):", en) or [None, ""])[1].strip(),
                "ar": d["ar"].get(n, {}).get("text", ""), "en": en}
    ar = api_he(hid, "ar"); ref = ar.get("reference", "") or ""
    recueil, imam, numero = "", "", ""
    for ligne in ref.splitlines():                                     # 1re ligne qui cite un recueil connu
        for motif, titre, im in RECUEILS:
            if re.search(motif, ligne):
                recueil, imam = titre, im
                nums = re.findall(r"\((\d+)\)", ligne); numero = int(nums[-1]) if nums else ""
                break
        if recueil: break
    if not recueil:
        recueil = re.sub(r"^\s*Rapporté par\s*", "", base["attribution"]).split(" - ")[0].strip() or "HadeethEnc"
        imam = "l'imam " + recueil
    en = api_he(hid, "en").get("hadeeth", "")
    return {**base, "recueil": recueil, "imam": imam, "numero": numero, "hadithnumber": numero or f"HE{hid}",
            "score_arabe": None, "sunnah": "", "reference_ar": ref.splitlines()[0] if ref else "",
            "ar": h.get("hadeeth_ar", ""), "en": en}


# --- réserve : notre Boukhari complet (fawazahmed0), quand tout HadeethEnc est épuisé ---
def fiche_bk(n):
    d = donnees(); fr = d["fr"][n]; en = d["en"].get(n, {}).get("text", ""); from livres import LIVRES
    m = re.match(r"\s*Rapporté par ([^:]{2,60}?)\s*:", fr["text"]) or re.match(r"\s*Narrated ([^:]{2,50}):", en)
    return {"hadithnumber": n, "numero": n, "cle": f"bk:{n}", "source": "boukhari-fawaz", "recueil": "Sahih Al-Boukhari",
            "imam": "l'imam Al-Boukhari", "text": nettoyer(fr["text"].replace("(ﷺ)", "ﷺ")),
            "rapporteur": m.group(1).strip() if m else "", "attribution": "Sahih al-Boukhari", "grade": "Authentique (Sahih al-Boukhari)",
            "grade_court": "authentique", "explication": "", "lien": "", "sunnah": f"https://sunnah.com/bukhari:{n}",
            "reference": fr["reference"], "theme_label": "Livre", "theme": LIVRES.get(fr["reference"]["book"], ""),
            "ar": d["ar"].get(n, {}).get("text", ""), "en": en, "fr_fawaz": fr["text"],
            "avertissement": "TRADUCTION FRANÇAISE NON RELUE (fichier fawazahmed0) : comparer chaque phrase avec l'arabe, l'anglais et la traduction de Mokhtar Chakroun."}


def deja_faits():
    u = lire_json(ETAT, {}).get("utilises", [])
    return {str(x) for x in u}                       # anciens numéros Boukhari (int) + clés « he:ID » / « bk:N »


def candidats(n=8, seed=None):
    d = donnees(); deja = deja_faits()
    rangs = {0: [], 1: [], 2: []}
    for hid, h in d["he"].items():
        m = d["map"].get(hid)
        if f"he:{hid}" in deja or (m and str(m["bukhari"]) in deja): continue
        att = h.get("attribution", "")
        rang = 0 if (m and m["score"] >= SCORE_MIN) else (1 if re.search(r"muslim", att, re.I) else 2)
        rangs[rang].append((len(re.findall(MOTS_RECIT, h["hadeeth"], re.I)), hid))
    rnd = random.Random(seed)
    for r in (0, 1, 2):
        ok = sorted(rangs[r], reverse=True)
        if ok:
            meilleurs = [hid for _, hid in ok[:max(n * 6, 40)]]          # les plus « récit » d'abord
            return [fiche(h) for h in rnd.sample(meilleurs, min(n, len(meilleurs)))], sum(len(v) for v in rangs.values())
    dans_he = {m["bukhari"] for m in d["map"].values()}
    ok = [k for k, h in d["fr"].items() if f"bk:{k}" not in deja and str(k) not in deja and k not in dans_he
          and len(h["text"]) >= 300 and re.match(r"\s*Rapporté par", h["text"])]
    return [fiche_bk(k) for k in rnd.sample(ok, min(n, len(ok)))], len(ok)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    d = donnees()
    print("HadeethEnc :", len(d["he"]), "hadiths ; Boukhari relié :", sum(1 for m in d["map"].values() if m["score"] >= SCORE_MIN))
    cs, total = candidats(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    print(total, "hadiths encore disponibles")
    for h in cs: print(h["recueil"], h["numero"], "|", h["theme_label"], h["theme"], "|", h["rapporteur"], "|", h["text"][:100])
