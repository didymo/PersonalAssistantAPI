#!/usr/bin/env bash
# Build the API image from the current commit and save it to one file.
#
#   tools/build-image.sh
#
# Only committed files go in, so the commit in the label is the whole story.
# Output: dist/personal-assistant-api-<commit>.tar and its .sha256
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ -n "$(git status --porcelain)" ]]; then
  echo "There are uncommitted changes. Commit them first." >&2
  exit 1
fi

commit="$(git rev-parse HEAD)"
short="${commit:0:12}"
image="localhost/personal-assistant-api:$short"
file="personal-assistant-api-$short.tar"

context="$(mktemp -d)"
trap 'rm -rf "$context"' EXIT
git archive HEAD | tar -x -C "$context"

podman build --pull=missing \
  --label "org.opencontainers.image.revision=$commit" \
  -t "$image" -f "$context/Containerfile" "$context"

mkdir -p dist
rm -f "dist/$file" "dist/$file.sha256"
podman save --format oci-archive -o "dist/$file" "$image"
(cd dist && sha256sum "$file" | tee "$file.sha256")

# Saving compresses the layers, which changes the digest. The one inside the
# file is what 'podman load' gives, so that is the one to pin.
digest="$(tar -xOf "dist/$file" index.json |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["manifests"][0]["digest"])')"

echo
echo "Pin:   Image=$image@$digest"
echo "File:  dist/$file ($(du -h "dist/$file" | cut -f1))"
