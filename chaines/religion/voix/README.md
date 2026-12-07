# Voix de la chaîne religion (Qwen3-TTS, clonage modèle Base 1.7B, bf16)

| fichier | rôle | texte de référence (ref_text) |
|---|---|---|
| narrateur_ref.wav | voix 1 : narrateur, et 1re personne d'un dialogue | Il y a fort longtemps, dans une ville baignée de lumière, vivait un homme sage et patient. |
| voix2_ref.wav | voix 2 : 2e personne quand le texte en a deux | Chaque matin, il ouvrait sa porte aux voyageurs, et personne ne repartait le cœur vide. Abonne-toi pour d'autres histoires. |
| voix3_ref.wav | voix 3 : 3e personne quand le texte en a trois | Cette question ne relève pas de la jurisprudence pour que je puisse te donner une fatwa, un avis juridique, mais je vais te donner une astuce. Essaie de prier cette nuit jusqu'à l'aube, et tu te rappelleras, par la volonté d'Allah, où tu as mis ton argent. |

Générer : `tools/qwen-tts/venv/Scripts/python tools/qwen-tts/clone_test.py "texte" nom` (dans tools/qwen-tts/).

## ﷺ dit par une vraie voix
`saws_freesound_788916.mp3` — « ṣallā Allāhu ʿalayhi wa sallam » (2,3 s, voix d'homme, ~150 Hz), vérifié par Whisper.
Source : https://freesound.org/people/ibrahim_baig/sounds/788916/ — auteur ibrahim_baig — licence **CC0** (domaine public, usage commercial permis, pas d'attribution obligatoire).
