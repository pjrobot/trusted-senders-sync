#!/bin/sh
# Build dist/trusted-senders-<version>.xpi from addon/. The version is in the name because
# Thunderbird can show the old version when a file it installed from is replaced.
set -eu
cd "$(dirname "$0")/.."
python3 -m json.tool addon/experiment/schema.json >/dev/null
version="$(python3 -c 'import json; print(json.load(open("addon/manifest.json"))["version"])')"
rm -rf dist
mkdir dist
python3 -m zipfile -c "dist/trusted-senders-$version.xpi" addon/* LICENSE
echo "built dist/trusted-senders-$version.xpi"
