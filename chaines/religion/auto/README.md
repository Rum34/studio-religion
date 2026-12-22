# Moteur automatique — chaîne religion

Fabrique seul une vidéo tous les 2 jours sur Kaggle (PC éteint) et la dépose sur Google Drive (`Mon Drive/Religion/`) :
`<date>_religion.mp4`, `_miniature.jpg`, `_sources.txt`. **Rien n'est publié automatiquement** : relire `sources.txt` avant de publier.

## Chaîne de fabrication (`run.py`)
| étape | fichier | outil |
|---|---|---|
| choix du hadith | `choisir.py` | HadeethEnc (FR relu) relié à Boukhari par l'arabe (`sources/hadeethenc/bukhari_map.json`, score ≥ 0,4) ; réserve : `sources/boukhari` |
| script | `ecrire.py` | Qwen3-8B (4 bits) ; citations « » vérifiées mot pour mot ; 170–210 mots ; jusqu'à 4 essais |
| voix | `voix.py` | Qwen3-TTS clone (v1 titre, v2 récit), ﷺ = clip réel Freesound 788916 |
| mots | `aligner.py` | faster-whisper large-v3-turbo |
| montage | `montage.py` | fond pluie (muet, boucle) ou dégradé ; ambiance très basse coupée pendant les « » ; parchemin 2 s ; fin Taha 20:55 ; abonne-toi (cache/) ; **plus de 2:59 au total → horizontal 1920×1080** (fin Taha sur fond flou, `cache/abonne_h.mp4`, pas de #shorts) |
| miniature | `montage.py` | HADITH / Sahih Al-Boukhari / n° / Livre (`livres.py`) |

État (hadiths déjà faits, date de la dernière vidéo) : `Drive:Religion/.etat/etat.json`.

## Kaggle
- Notebook `kaggle/religion_auto.py` → https://www.kaggle.com/code/hassanoubram/religion-auto (GPU T4, internet).
- Datasets privés : `hassanoubram/studio-religion-auto` (archive du code) et `hassanoubram/religion-config` (rclone.conf = accès Drive, client OAuth perso « rclone-religion »).
- Programmé chaque jour ; saute le jour si la dernière vidéo a moins de 44 h. En cas d'échec : `Drive:Religion/ERREUR_<date>.txt`.

## Mettre à jour après une modification
```
bash chaines/religion/auto/sync_repo.sh "message"            # GitHub privé Rum34/studio-religion-auto
tar -czf ~/kaggle_religion/code/studio.tar.gz -C ~/studio-religion-auto --exclude=.git .
python -m kaggle datasets version -p ~/kaggle_religion/code -m "message"
```

## Test local
`python run.py --run runs/test --depuis runs/test/script_manuel.json --py-tts ../../../tools/qwen-tts/venv/Scripts/python`
