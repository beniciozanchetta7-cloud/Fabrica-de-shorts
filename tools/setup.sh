#!/usr/bin/env bash
# Prepara el motor de la skill (copia completa, version fijada) y sus dependencias.
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=https://github.com/kaomei/stickman-video-director.git
COMMIT=f7604b4
if [ ! -f vendor/skill/SKILL.md ]; then
  rm -rf vendor/_src && git clone --filter=blob:none --no-checkout "$REPO" vendor/_src
  git -C vendor/_src checkout "$COMMIT" -- skills/directing-stickman-videos
  mv vendor/_src/skills/directing-stickman-videos vendor/skill && rm -rf vendor/_src
fi
(cd vendor/skill && npm ci --silent)
python3 -m pip install --quiet numpy pillow opencv-python-headless scipy pycairo openai-whisper
node vendor/skill/scripts/autopilot.mjs doctor
