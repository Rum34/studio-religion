# Sahih al-Boukhari (arabe + français)

Source : [fawazahmed0/hadith-api](https://github.com/fawazahmed0/hadith-api) (Unlicense), éditions `ara-bukhari` et `fra-bukhari`, téléchargées le 2026-11-24.

| fichier | langue | hadiths |
|---|---|---|
| `ara-bukhari.json` | arabe (avec harakat) | 7589 (9 textes vides) |
| `fra-bukhari.json` | français | 7589 |

Chaque hadith : `hadithnumber`, `arabicnumber`, `text`, `reference` (`book`, `hadith`). On fait le lien entre les deux fichiers avec `hadithnumber`.
Le champ `grades` est vide : tout le recueil est considéré comme authentique (sahih).

Avant de citer un hadith dans une vidéo, vérifier son numéro sur sunnah.com et le noter dans `affirmations.csv`.
