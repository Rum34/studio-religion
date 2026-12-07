#!/usr/bin/env bash
# Copie le moteur religion (et seulement lui) dans le dépôt privé GitHub Rum34/studio-religion, puis pousse.
# bash chaines/religion/auto/sync_repo.sh ["message de commit"]
set -euo pipefail
SRC="$(cd "$(dirname "$0")/../../.." && pwd)"
DST="${RELIGION_REPO:-$HOME/studio-religion}"
mkdir -p "$DST"
copie() { mkdir -p "$DST/$(dirname "$1")"; cp -r "$SRC/$1" "$DST/$(dirname "$1")/"; }
rm -rf "$DST/chaines" "$DST/assets"
for f in chaines/religion/auto chaines/religion/fonds chaines/religion/voix chaines/religion/fin chaines/religion/recitation \
         chaines/religion/sources/hadeethenc chaines/religion/sources/boukhari \
         assets/fonts/Montserrat-Black.ttf assets/fonts/Montserrat-Medium.ttf assets/fonts/Amiri-Bold.ttf assets/fonts/licences \
         assets/sfx/oiseaux.ogg assets/sfx/vent_doux.ogg assets/sfx/vagues.ogg assets/sfx/pluie.ogg assets/sfx/nuit_grillons.ogg \
         assets/sfx/clic.wav assets/CREDITS.md; do copie "$f"; done
mkdir -p "$DST/.github/workflows" && cp "$SRC/chaines/religion/auto/github/religion.yml" "$DST/.github/workflows/religion.yml"
rm -f "$DST"/chaines/religion/voix/*.wav       # voix clonées : jamais dans le dépôt (public), prises sur le Drive
rm -rf "$DST/chaines/religion/auto/runs" "$DST/chaines/religion/auto/etat.json" "$DST/chaines/religion/auto/__pycache__"
cat > "$DST/.gitignore" <<'EOF'
chaines/religion/auto/runs/
chaines/religion/auto/etat.json
chaines/religion/voix/*.wav
__pycache__/
.env
*.conf
EOF
cat > "$DST/README.md" <<'EOF'
# studio-religion
Moteur automatique de la chaîne religion : HadeethEnc/Boukhari -> script (Qwen3) -> voix (Qwen3-TTS clone) -> montage -> Google Drive.
Lancé par GitHub Actions (`.github/workflows/religion.yml` -> `chaines/religion/auto/github/lancer.py`). Point d'entrée : `chaines/religion/auto/run.py`.
Source de vérité : le dossier studio-ia-claude ; ce dépôt est recopié par `sync_repo.sh`.
EOF
cd "$DST"
[ -d .git ] || git init -q -b main
git add -A
git commit -q -m "${1:-mise à jour du moteur}

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" || echo "rien à committer"
git push -q origin main 2>/dev/null || echo "push à faire (remote absent ?)"
echo "dépôt prêt : $DST ($(du -sh . | cut -f1))"
