"""Étape 2 : un LLM local (Qwen3) choisit un hadith parmi les candidats et écrit le script.
python ecrire.py <dossier_run> [--he ID_HADEETHENC] [--model Qwen/Qwen3-8B] [--depuis script.json]
Sortie : <run>/lines.json, <run>/hadith.json. Le texte entre « » doit être copié du hadith (vérifié par le code)."""
import argparse, difflib, json, re, sys
from pathlib import Path
from commun import REL, FIN_RECIT, norm, ecrire_json
from choisir import candidats, fiche

CHARTE = """Tu écris le script d'une histoire islamique (YouTube Shorts) pour une chaîne francophone familiale.
AUCUNE limite de durée : le hadith prend tout le temps nécessaire ; on ne coupe jamais une parole pour gagner du temps.
Style : récit documentaire cinématographique, naturel, accessible, émotionnel, sans exagération ni sensationnalisme.
Chaque phrase doit donner envie d'écouter la suivante ; aucune répétition, aucune longueur.

RÈGLES ABSOLUES (priorité sur la viralité) :
- AUTHENTICITÉ : tu racontes UNIQUEMENT ce que dit le hadith fourni (traduction HadeethEnc). Tu n'inventes aucun événement,
  dialogue, émotion, geste, lieu ou situation présentés comme historiques.
- DIALOGUES : TOUTES les questions et TOUS les dialogues du hadith doivent figurer dans le script, COPIÉS MOT POUR MOT entre « »
  (questions posées au Prophète ﷺ, ses réponses, les paroles des compagnons), même si la tournure est inhabituelle.
  Aucun mot ajouté, retiré ou reformulé. Ne résume jamais une parole en narration.
- Ne mets jamais de guillemets autour d'une phrase reformulée. Aucun verset du Coran en dehors de ce que cite le hadith lui-même.
- Les passages durs (combat, peine, mort) sont racontés avec sobriété, sans détail cru.
- RESPECT : ne banalise jamais les obligations ni les actes d'adoration. INTERDIT : « Rien d'extraordinaire », « Ce n'est que… »,
  « Il suffit simplement de… », ou tout contraste qui rabaisse un enseignement. Exemple correct :
  « Il ne s'agissait pas de rechercher des actes extraordinaires, mais de préserver les obligations. »
- Après « le Prophète », « Muhammad » ou « le Messager d'Allah », écris ﷺ. Les compagnons ne sont jamais décrits physiquement.
- Français impeccable : orthographe, accords, phrases bien construites, chaque phrase finit par . ? ! ou …

STRUCTURE (la longueur suit le hadith ; la narration autour des paroles reste courte et efficace) :
1. "titre" : 2 à 6 mots, intrigant, sans révéler la fin.
2. "accroche" (tout début, quelques secondes) : une phrase intrigante qui fait naître une question, sans révéler la conclusion.
   Jamais « Aujourd'hui, nous allons raconter… ».
3. "recit" : liste de phrases, dans l'ordre :
   - la PREMIÈRE phrase cite le rapporteur : « D'après <rapporteur>, … » (ex. « D'après Abû Hurayrah, le Messager d'Allah ﷺ a dit : ») ;
   - si TOUTE l'histoire est racontée par le Prophète ﷺ (il dit : « Un homme… »), sa parole est citée EN ENTIER, une phrase
     par élément, chaque élément entre « » ; AUCUNE phrase de narration ne vient couper sa parole (ni transition, ni commentaire) :
     la montée et la révélation sont alors portées par sa parole elle-même ;
   - mise en situation : personnages et contexte en une ou deux phrases, directement vers l'événement ;
   - cœur de l'histoire : les événements dans l'ordre naturel, avec les dialogues authentiques ;
   - montée émotionnelle : on ralentit, une phrase de transition qui prépare le moment clé ;
   - révélation : la parole ou l'événement le plus marquant, narration sobre, la parole authentique parle d'elle-même.
4. "lecon" : liste de phrases, dans l'ordre :
   - une phrase de transition qui donne envie d'écouter la suite (ex. « Que retenir de cette histoire ? Écoute bien, car les savants
     en tirent de précieux enseignements. ») ;
   - deux à quatre enseignements, un par phrase, repris FIDÈLEMENT de la liste « ENSEIGNEMENTS » fournie (sinon de l'explication),
     sans rien ajouter. Les termes arabes utiles sont gardés en translittération (ex. « la sincérité : al-ikhlâs »).
Réponds UNIQUEMENT avec un objet JSON : {"titre": "...", "accroche": "...", "recit": ["...", ...], "lecon": ["...", ...]}"""

CHOIX = """Voici des hadiths numérotés. Choisis celui qui fera le plus beau récit court pour une famille avec enfants :
une vraie petite histoire (des personnes, une situation, une fin), émouvante ou étonnante, facile à comprendre,
sans sujet juridique, sans violence, sans thème réservé aux adultes. Réponds UNIQUEMENT avec le numéro."""


class LLM:
    def __init__(self, model):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        self.tok = AutoTokenizer.from_pretrained(model)
        q = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16)
        self.m = AutoModelForCausalLM.from_pretrained(model, quantization_config=q, device_map="auto", dtype=torch.float16)

    def __call__(self, system, user, max_new=1200, temp=0.7):
        import torch
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        ids = self.tok.apply_chat_template(msgs, add_generation_prompt=True, enable_thinking=False, return_tensors="pt").to(self.m.device)
        with torch.no_grad():
            out = self.m.generate(ids, max_new_tokens=max_new, do_sample=True, temperature=temp, top_p=0.9)
        return self.tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True).strip()


import time
FIN = time.time() + 25 * 60          # limite totale de l'écriture du script (GitHub ne doit jamais rester bloqué)


class Gemini:
    """API Gemini (clé gratuite AI Studio, variable GEMINI_API_KEY). Réessaie si Google est surchargé, puis modèle de secours."""
    MODELES = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]   # léger d'abord (rapide, rarement surchargé)

    def __init__(self, cle):
        self.cle = cle

    def __call__(self, system, user, max_new=4000, temp=0.7):
        import time, urllib.error, urllib.request
        corps_req = json.dumps({"systemInstruction": {"parts": [{"text": system}]},
                                "contents": [{"role": "user", "parts": [{"text": user}]}],
                                "generationConfig": {"temperature": temp, "maxOutputTokens": 32000,      # la réflexion consomme aussi des jetons
                                                     **({"responseMimeType": "application/json"} if "JSON" in system else {})}}).encode()
        dernier = None
        for mod in self.MODELES:
            for essai in range(3):
                if time.time() > FIN: raise RuntimeError("Gemini : plus de 25 min sans script, abandon")
                try:
                    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{mod}:generateContent",
                                                 data=corps_req, headers={"Content-Type": "application/json", "x-goog-api-key": self.cle})
                    r = json.load(urllib.request.urlopen(req, timeout=120))
                    c = r["candidates"][0]
                    txt = "".join(p.get("text", "") for p in c.get("content", {}).get("parts", []) if not p.get("thought"))
                    if c.get("finishReason") not in (None, "STOP"): print("réponse Gemini incomplète :", c.get("finishReason"), flush=True)
                    print("LLM :", mod, flush=True); return txt.strip()
                except urllib.error.HTTPError as e:
                    dernier = f"{mod} {e.code}"
                    if e.code in (429, 500, 502, 503, 504): time.sleep(20 * (essai + 1)); continue
                    break                                  # 404/403 : modèle indisponible -> suivant
                except Exception as e:
                    dernier = f"{mod} {e}"; time.sleep(15)
        raise RuntimeError("Gemini indisponible : " + str(dernier))


def enseignements(h):
    """Enseignements HadeethEnc (« hints ») : en français s'ils existent, sinon en arabe. -> (liste, langue)"""
    from choisir import donnees
    he = donnees()["he"].get(str(h.get("hadeethenc_id", "")), {})
    if he.get("hints"): return he["hints"], "fr"
    if he.get("hints_ar"): return he["hints_ar"], "ar"
    return [], ""


def nouveau_llm(model):
    import os
    return Gemini(os.environ["GEMINI_API_KEY"]) if os.environ.get("GEMINI_API_KEY") else LLM(model)


def corps(h):
    """Texte du hadith sans « Rapporté par X : »."""
    return re.sub(r"^\s*Rapporté par [^:]{3,60}?:\s*", "", h["text"]).replace("(ﷺ)", "ﷺ")


def saws(s):
    s = s.replace("(ﷺ)", "ﷺ")
    s = re.sub(r"(Compagnons|Anṣâr|Muhâjirûn|gens|hommes)\s*\(qu[’']Allah l[’']agrée\)", r"\1 (qu'Allah les agrée)", s)
    s = re.sub(r"\b(le Prophète|du Prophète|au Prophète|Muhammad|Messager d[’']Allah)(?!\s*ﷺ)", r"\1 ﷺ", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def nettoyer_d(d):
    d["recit"] = [saws(x) for x in d["recit"]]; d["lecon"] = [saws(x) for x in d["lecon"]]; d["accroche"] = saws(d["accroche"])
    return d


def verifier(d, h):
    """Renvoie la liste des problèmes (vide = OK)."""
    pb = []
    src = norm(h["text"])
    phrases = [d["accroche"], *d["recit"], *d["lecon"]]
    for p in phrases:
        for q in re.findall(r"[«“\"]([^»”\"]{4,})[»”\"]", p):
            nq = norm(q)
            m = difflib.SequenceMatcher(None, src, nq, autojunk=False).find_longest_match(0, len(src), 0, len(nq))
            if m.size < 0.85 * len(nq):
                pb.append(f"citation non trouvée dans le hadith : « {q} »")
    tout = norm(" ".join(phrases))                # chaque question / dialogue du hadith doit être dit en entier
    for q in re.findall(r"«([^»]{4,})»", h["text"]):
        for morceau in re.split(r"(?<=[.!?…])\s+", q):
            if len(norm(morceau)) > 3 and norm(morceau) not in tout:
                pb.append(f"parole du hadith manquante (à citer mot pour mot) : « {morceau.strip()} »")
    intro = h["text"].split("«")[0]                        # qui parle dans le hadith ? (texte avant le 1er «)
    debut_hadith = norm(h["text"].split("«", 1)[1])[:40] if "«" in h["text"] else ""
    if debut_hadith and not re.search(r"Messager|Prophète|ﷺ", intro):      # c'est un compagnon qui raconte
        lignes = [p for p in d["recit"] if "«" in p] + [" "]
        avant = " ".join(d["recit"][:d["recit"].index(lignes[0]) + 1]).split("«")[0] if lignes[0] != " " else ""
        cite = norm(lignes[0].split("«", 1)[1])[:40] if "«" in lignes[0] else ""
        if re.search(r"(Messager d.Allah|Prophète)\s*ﷺ?\s*(a dit|dit|a raconté|raconte)\s*:?\s*$", avant.strip(), re.I) \
           and cite[:25] == debut_hadith[:25]:
            pb.append(f"ATTRIBUTION FAUSSE : dans ce hadith c'est {h.get('rapporteur') or 'le compagnon'} qui raconte, pas le Prophète ﷺ. "
                      f"Écris « D'après {h.get('rapporteur') or '…'}, … » et ne mets « le Prophète ﷺ a dit » que devant SES propres paroles.")
    for p in ([] if d.get("_exact") else d["recit"]):             # récit découpé par le code : déjà mot pour mot
        if len(p) > 420 or len(re.findall(r"[.!?…]\s", p)) > 3:
            pb.append(f"élément trop long (une ou deux phrases par élément de « recit », chaque élément entre « » s'il cite) : « {p[:80]}… »"); break
    if len(d["lecon"]) > 5: pb.append("trop d'enseignements : une phrase de transition puis 2 à 4 enseignements maximum")
    n = len(" ".join(phrases + [d["titre"]]).split())
    if re.search(r"aujourd.hui,? nous allons", d["accroche"], re.I): pb.append("accroche interdite : « Aujourd'hui, nous allons… »")
    for x in re.findall(r"rien d.extraordinaire|ce n.est que|il suffit (?:simplement )?de|seulement les obligations", " ".join(phrases), re.I):
        pb.append(f"formulation qui banalise l'enseignement, interdite : « {x} »")
    return pb


RELECTURE = """Tu es correcteur professionnel de français. Corrige UNIQUEMENT les fautes d'orthographe, de grammaire,
d'accord (ex. « de la salut » -> « du salut »), de conjugaison, de ponctuation, et les phrases mal construites
(ex. « Abû Hurayrah raconta un jour un bédouin qui alla trouver le Prophète » -> « Abû Hurayrah raconta qu'un jour, un bédouin alla trouver le Prophète »).
Chaque phrase se termine par un point, un point d'interrogation, un point d'exclamation ou des points de suspension.
Ne change NI le sens, NI le texte entre « », NI les noms propres, NI le signe ﷺ. Renvoie UNIQUEMENT le même objet JSON, corrigé."""
CAT_IGNOREES = {"CASING", "TYPOGRAPHY", "STYLE", "REPETITIONS_STYLE", "REDUNDANCY"}


def champs(d):
    return [("titre", None)] + [("accroche", None)] + [("recit", i) for i in range(len(d["recit"]))] + [("lecon", i) for i in range(len(d["lecon"]))]


def lire(d, k, i): return d[k] if i is None else d[k][i]
def poser(d, k, i, v):
    if i is None: d[k] = v
    else: d[k][i] = v


def ponctuer(d):
    for k, i in champs(d)[1:]:
        v = lire(d, k, i).strip()
        if v and v[-1] not in ".?!…»": poser(d, k, i, v + ".")
    return d


def languagetool(texte):
    import time, urllib.parse, urllib.request
    data = urllib.parse.urlencode({"text": texte, "language": "fr", "level": "picky"}).encode()
    for essai in range(4):
        try:
            req = urllib.request.Request("https://api.languagetool.org/v2/check", data=data, headers={"User-Agent": "studio-religion"})
            return json.load(urllib.request.urlopen(req, timeout=40))["matches"]
        except Exception as e:
            err = e; time.sleep(10 * (essai + 1))
    raise RuntimeError(f"correcteur LanguageTool injoignable ({err})")


def corriger_grammaire(d):
    """Corrige seul les fautes sûres (hors citations « ») et renvoie (d, fautes restantes)."""
    restes, nb = [], 0
    for passe in range(3):                          # 2 passes de correction + 1 passe de contrôle
        cs = champs(d); texte = "\n".join(lire(d, k, i) for k, i in cs)
        cit = [(m.start(), m.end()) for m in re.finditer(r"«[^»]*»", texte)]
        restes, modifs = [], []
        for m in languagetool(texte):
            o, L = m["offset"], m["length"]; mot = texte[o:o + L]; cat = m["rule"]["category"]["id"]
            if cat in CAT_IGNOREES or any(a <= o < b for a, b in cit): continue
            if cat == "TYPOS" and (mot[:1].isupper() or re.search(r"[ʽ’'ʿâîûḥṣ]", mot)): continue     # noms propres translittérés
            reps = [r["value"] for r in m["replacements"]]
            if re.match(r"(?i)c[e']\s*h[aâ]dith", mot) or any(re.match(r"(?i)cet\s+h[aâ]dith", r) for r in reps): continue   # « ce hadith » est correct
            if any(re.search(r"(?i)\bl[’']\s*h[aâ]dith|[«»]", r) for r in reps) or re.search(r"[‘ʿʽ'’]", mot): continue  # « le hadith », noms en ‘Umar
            if reps and passe < 2 and "\n" not in reps[0]: modifs.append((o, L, reps[0])); continue
            restes.append(f"faute de français : « {mot} » ({m['message']})" + (f" -> « {reps[0]} »" if reps else ""))
        for o, L, r in sorted(modifs, reverse=True): texte = texte[:o] + r + texte[o + L:]
        nb += len(modifs)
        for (k, i), v in zip(cs, texte.split("\n")): poser(d, k, i, v)
        if not modifs: break
    d["_corrections_auto"] = d.get("_corrections_auto", 0) + nb
    return d, restes


CHARTE_COURTE = """Tu prépares l'habillage d'une vidéo (YouTube Shorts) qui lit un hadith EN ENTIER, mot pour mot (le code s'en charge :
tu n'écris PAS le récit). Chaîne islamique francophone familiale. Tu écris seulement :
1. "titre" : 2 à 6 mots, intrigant, sans révéler la fin, sans rien inventer.
2. "accroche" : UNE phrase intrigante qui fait naître une question, tirée UNIQUEMENT de ce que dit le hadith (aucun geste, lieu,
   émotion ou détail inventé, aucun guillemet). Jamais « Aujourd'hui, nous allons… ». Ne prête au Prophète ﷺ aucune parole.
3. "lecon" : liste de phrases : d'abord UNE phrase de transition qui donne envie d'écouter la suite (ex. « Que retenir de cette
   histoire ? Écoute bien, car les savants en tirent de précieux enseignements. »), puis 2 à 4 enseignements, un par phrase,
   repris FIDÈLEMENT de la liste « ENSEIGNEMENTS » (sinon de l'explication), sans rien ajouter ; termes arabes utiles en
   translittération (ex. « la sincérité : al-ikhlâs »).
RESPECT : ne banalise jamais les obligations ni l'adoration (INTERDIT : « Rien d'extraordinaire », « Ce n'est que… »,
« Il suffit simplement de… »). Après « le Prophète » ou « le Messager d'Allah », écris ﷺ. Pluriel : « qu'Allah les agrée ».
Français impeccable, chaque phrase finit par . ? ! ou …
Réponds UNIQUEMENT avec un objet JSON : {"titre": "...", "accroche": "...", "lecon": ["...", ...]}"""


CONTROLE = """Tu es un correcteur de français très exigeant. On te donne des phrases (titre, accroche, leçons) en JSON.
Tu ne corriges rien : tu CHERCHES les fautes. Vérifie un par un : accord du verbe avec son sujet (y compris dans les questions,
ex. « Quel geste ont valu » est FAUX -> « Quel geste a valu »), accords en genre et en nombre, conjugaison, participes passés,
genre des noms (« le salut »), orthographe, prépositions, phrases bancales. Ignore le style et les noms propres translittérés.
Réponds UNIQUEMENT en JSON : {"fautes": [{"phrase": "...", "faute": "...", "correction": "..."}]} ; liste vide s'il n'y a AUCUNE faute."""


def controle(llm, x):
    """Contrôle final par le LLM : renvoie la liste des fautes trouvées (vide = OK)."""
    if llm is None: return []
    try:
        r = extraire_json(llm(CONTROLE, json.dumps({k: x[k] for k in ("titre", "accroche", "lecon")}, ensure_ascii=False), temp=0.1))
        return [f"faute de français (contrôleur) : « {f.get('phrase', '')[:80]} » : {f.get('faute', '')} -> {f.get('correction', '')}"
                for f in r.get("fautes", []) if f.get("correction") and norm(f.get("correction", "")) != norm(f.get("phrase", ""))]
    except Exception as e:
        print("contrôle ignoré :", e); return []


def ligne_intro(h):
    """Première ligne lue, tirée du texte HadeethEnc avant le 1er « (qui parle ?), sans rien inventer."""
    intro = re.sub(r"\s+", " ", h["text"].split("«")[0]).strip()
    m = re.match(r"^(.+?)\s*\((?:qu[’']Allah|que Allah)[^)]*\)\s*(.*)$", intro)
    if not m:
        return intro or (f"D'après {h['rapporteur']} :" if h.get("rapporteur") else "")
    nom = re.sub(r"^D[’']après\s+", "", m.group(1).strip(" ,"))
    reste = m.group(2).strip().lstrip(":, ").strip()
    if re.match(r"^(a dit|dit|a raconté|raconte|relate|rapporte)\s*:?$", reste) or not reste:
        return f"{nom} a raconté :"                                   # c'est le compagnon qui parle
    reste = re.sub(r"^(?:relate|rapporte|raconte|rapporta|relata)\s+qu(?:e\s+|[’'])", "", reste)
    if re.match(r"^(Un|Une|Le|La|Les|Il|Elle|Ils|Nous|Alors|Lorsque|Quand|Un jour)", reste):
        reste = reste[0].lower() + reste[1:]
    return f"D'après {nom}, {reste}"


def recit_exact(h):
    """Le hadith découpé en lignes courtes, MOT POUR MOT (HadeethEnc). On ne coupe jamais à l'intérieur d'une réplique ;
    une ligne qui commence ou finit au milieu d'une citation reçoit « ou » (sous-titres + ambiance coupée)."""
    t = h["text"]
    reste = t[t.index("«"):] if "«" in t else t.split(":", 1)[-1]
    reste = re.sub(r"\s+", " ", reste.replace("[", "").replace("]", "")).strip()
    q, ouvert = "", False                                             # " droits -> “ ” (alternés)
    for c in reste:
        if c == '"': q += "”" if ouvert else "“"; ouvert = not ouvert
        else: q += c
    reste = re.sub(r"“\s+", "“", re.sub(r"\s+”", "”", q))
    phrases, cur, prof, i = [], "", 0, 0                              # coupe après . ! ? … seulement hors répliques intérieures
    while i < len(reste):
        c = reste[i]; cur += c
        if c in "«“": prof += 1
        elif c in "»”": prof = max(0, prof - 1)
        fin = c in ".!?…" and (i + 1 == len(reste) or reste[i + 1] == " ")
        ferme = c in "»”" and i > 0 and reste[i - 1] in ".!?… " and (i + 1 == len(reste) or reste[i + 1] == " ")
        if (fin or ferme) and prof <= 1 and i + 2 < len(reste) and (reste[i + 2].isupper() or reste[i + 2] in "«“-"):
            phrases.append(cur.strip()); cur = ""
        i += 1
    if cur.strip(): phrases.append(cur.strip())
    morceaux = []                                                     # phrase très longue : coupée aux virgules
    for p in phrases:
        while len(p) > 360:
            k = max(p.rfind(", ", 0, 320), p.rfind(" ; ", 0, 320))
            if k < 80: break
            morceaux.append(p[:k + 1]); p = p[k + 2:]
        morceaux.append(p)
    lignes, cur = [], ""
    for p in morceaux:                                                # 1 à 2 phrases par ligne
        if cur and (len(cur) + len(p) > 200 or len(re.findall(r"[.!?…](?=\s|$)", cur)) >= 2):
            lignes.append(cur); cur = p
        else:
            cur = (cur + " " + p).strip()
    if cur: lignes.append(cur)
    out, prof = [], 0
    for L in lignes:
        debut, txt = prof, ""
        for c in L:                                                   # « » du 1er niveau gardés ; plus profond -> “ ”
            if c == "«":
                prof += 1; txt += "«" if prof == 1 else "“"
            elif c == "»":
                txt += "»" if prof == 1 else "”"; prof = max(0, prof - 1)
            else:
                txt += c
        txt = re.sub(r"\s+", " ", txt).strip()
        if debut > 0 and not txt.startswith("«"): txt = "« " + txt
        if prof > 0 and not txt.endswith("»"): txt += " »"
        out.append(txt)
    return [x for x in [ligne_intro(h)] + out if x.strip()]


def extraire_json(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    if not m: raise ValueError("pas de JSON dans la réponse : " + txt[:200].replace("\n", " "))
    return json.loads(m.group(0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run"); ap.add_argument("--he", help="id HadeethEnc"); ap.add_argument("--model", default="Qwen/Qwen3-14B")
    ap.add_argument("--depuis", help="script JSON déjà écrit (sans LLM, test local)")
    a = ap.parse_args(); run = Path(a.run); run.mkdir(parents=True, exist_ok=True)
    sys.stdout.reconfigure(encoding="utf-8")
    llm = None if a.depuis else nouveau_llm(a.model)
    if a.he:
        h = fiche(a.he)
    else:
        cs, _ = candidats(8)
        liste = "\n\n".join(f"[{i + 1}] {c['text']}" for i, c in enumerate(cs))
        rep = llm(CHOIX, liste, max_new=10, temp=0.2)
        k = int(re.search(r"\d+", rep).group(0)) if re.search(r"\d+", rep) else 1
        h = cs[min(max(k, 1), len(cs)) - 1]
    print("hadith", h["hadithnumber"], h["text"][:120], flush=True)
    num = f" n° {h['numero']}" if h.get("numero") else ""
    user = f"HADITH ({h['recueil']}{num}, {h['attribution']}, {h['grade']}) :\n{h['text']}\n\n"
    user += f"RAPPORTEUR : {h.get('rapporteur') or 'inconnu'}\n\n"
    ens, langue_ens = enseignements(h)
    if ens:
        user += (f"ENSEIGNEMENTS (HadeethEnc{', en arabe : traduis-les fidèlement' if langue_ens == 'ar' else ''}) :\n- "
                 + "\n- ".join(ens) + "\n\n")
    if h.get("explication"):
        user += f"EXPLICATION (HadeethEnc, pour la leçon seulement) :\n{h['explication']}"
    else:
        user += (f"VERSION ANGLAISE DE RÉFÉRENCE (Muhsin Khan), pour vérifier le sens :\n{h['en']}\n\n"
                 "Il n'y a pas d'explication : la leçon reste générale et ne dit RIEN de plus que le hadith.")
    recit = recit_exact(h)                       # le hadith lui-même : découpé par le code, MOT POUR MOT
    d, pb = None, ["pas encore écrit"]
    if a.depuis:
        d = json.load(open(a.depuis, encoding="utf-8"))
        d = ponctuer(nettoyer_d(d)); d, fautes = corriger_grammaire(d)
        pb = verifier(d, h) + fautes; print("vérification ->", pb or "OK")

    def habillage(x):                            # titre + accroche + leçons (écrits par le LLM), sans le récit
        x = {"titre": x["titre"], "accroche": saws(x["accroche"]), "recit": [], "lecon": [saws(y) for y in x["lecon"]]}
        return ponctuer(x)

    def complet(x):
        return {**x, "recit": recit, "_exact": True}

    for essai in range(0 if a.depuis else 6):
        msg = user if essai == 0 or d is None else user + "\n\nTa version précédente avait ces problèmes, corrige-les :\n- " + "\n- ".join(pb)
        try:
            x = habillage(extraire_json(llm(CHARTE_COURTE, msg)))
            pb = verifier(complet(x), h)
            if not pb:
                for rel in range(3):                       # 3 relectures du français ; gardées seulement si tout reste valide
                    try:
                        x2 = habillage(extraire_json(llm(RELECTURE, json.dumps({k: x[k] for k in ("titre", "accroche", "lecon")}, ensure_ascii=False), temp=0.2)))
                        if not verifier(complet(x2), h):
                            print("relecture", rel + 1, "->", "aucun changement" if x2 == x else "corrigé", flush=True); x = x2
                    except Exception as e:
                        print("relecture ignorée :", e)
                x, fautes = corriger_grammaire(x)          # LanguageTool : corrige seul, refuse s'il reste une faute
                fautes += controle(llm, x)                 # contrôleur séparé : ne corrige pas, cherche les fautes
                d = complet(x); pb = verifier(d, h) + fautes
            else:
                d = complet(x)
        except Exception as e:
            pb = [f"JSON invalide ({e})"]
        print("essai", essai + 1, "->", pb or "OK", flush=True)
        if not pb: break
    if pb: sys.exit("script refusé : " + " ; ".join(pb))
    lines = [{"id": "t", "voice": "v1", "text": d["titre"].strip(" .")}, {"id": "n1", "voice": "v2", "text": d["accroche"]}]
    for i, p in enumerate(d["recit"] + d["lecon"] + [FIN_RECIT]):
        lines.append({"id": f"n{i + 2}", "voice": "v2", "text": p})
    for L in lines:                    # la TTS ne lit pas les guillemets
        if re.search(r"[«»“”\"]", L["text"]): L["tts"] = re.sub(r"[«»“”\"]", "", L["text"]).strip()
    ecrire_json(run / "lines.json", lines)
    ecrire_json(run / "hadith.json", {**h, "corrections_auto": d.get("_corrections_auto", 0),
                                         "enseignements": ens, "enseignements_langue": langue_ens})
    print("\n".join(L["text"] for L in lines))


if __name__ == "__main__":
    main()
