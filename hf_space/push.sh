#!/bin/bash
# Publish the live demo to a Hugging Face Space (free CPU tier).
#
#   HF_TOKEN=hf_... hf_space/push.sh your-name/hospitality-intelligence
#
# Create the Space first at https://huggingface.co/new-space (SDK: Docker,
# hardware: CPU basic, free) and a token with write access at
# https://huggingface.co/settings/tokens. Hugging Face builds the image itself.
#
# Optional Space variables (Space settings → Variables):
#   REPO_URL          link to the source code, shown on the landing page
#   OLLAMA_MODEL      model to bake in (default qwen2.5-coder:3b)
# Optional Space secret:
#   MB_ADMIN_PASSWORD to be able to sign in to Metabase as admin@example.com
set -euo pipefail

SPACE=${1:?usage: HF_TOKEN=... hf_space/push.sh <user>/<space>}
: "${HF_TOKEN:?set HF_TOKEN to a Hugging Face token with write access}"

ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf -- "$WORK"' EXIT

# The token goes in a header, so it is never written to disk.
auth="Authorization: Basic $(printf 'user:%s' "$HF_TOKEN" | base64 | tr -d '\n')"
git() { command git -c http.extraHeader="$auth" -c user.name="hf_space/push.sh" -c user.email="noreply@huggingface.co" "$@"; }

git clone --quiet --depth 1 "https://huggingface.co/spaces/${SPACE}" "$WORK/space"

# Replace everything except the Space's own git files with the files the image needs.
find "$WORK/space" -mindepth 1 -maxdepth 1 ! -name .git ! -name .gitattributes -exec rm -rf -- {} +
for path in sql metabase reporting assistant static_site deploy/site hf_space .dockerignore; do
  mkdir -p "$WORK/space/$(dirname "$path")"
  cp -R "$ROOT/$path" "$WORK/space/$path"
done
find "$WORK/space" -name __pycache__ -type d -prune -exec rm -rf -- {} +
cp "$ROOT/hf_space/Dockerfile" "$WORK/space/Dockerfile"
cp "$ROOT/hf_space/README.md" "$WORK/space/README.md"

cd "$WORK/space"
git add -A
if git diff --cached --quiet; then
  echo "The Space is already up to date."
  exit 0
fi
git commit --quiet -m "Sync from $(command git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo 'local copy')"
git push --quiet origin HEAD
echo "Pushed. Build progress: https://huggingface.co/spaces/${SPACE}?logs=build"
