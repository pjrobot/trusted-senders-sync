#!/bin/sh
# Install the pinned trufflehog into DIR. Renovate bumps the pin through renovate.json.
# Usage: scripts/install-trufflehog.sh DIR
set -eu
dir="${1:?usage: $0 DIR}"

# renovate: datasource=github-releases depName=trufflesecurity/trufflehog
TRUFFLEHOG_VERSION="v3.100.2"

mkdir -p "$dir"
archive="$(mktemp)"
trap 'rm -f "$archive"' EXIT
curl -fsSL --retry 3 -o "$archive" \
    "https://github.com/trufflesecurity/trufflehog/releases/download/${TRUFFLEHOG_VERSION}/trufflehog_${TRUFFLEHOG_VERSION#v}_linux_amd64.tar.gz"
tar -xzf "$archive" -C "$dir" trufflehog
"$dir/trufflehog" --version
