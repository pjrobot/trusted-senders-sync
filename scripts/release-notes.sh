#!/bin/sh
# Print the changelog section for TAG, or fail if TAG isn't the add-on's version or the section
# is missing, empty or still marked unreleased.
# Usage: scripts/release-notes.sh v0.2.0
set -eu
tag="${1:?usage: $0 TAG}"
cd "$(dirname "$0")/.."
version="$(python3 -c 'import json; print(json.load(open("addon/manifest.json"))["version"])')"
[ "$tag" = "v$version" ] || { echo "the tag is $tag but the add-on is $version" >&2; exit 1; }
if grep -qF "## $version (unreleased)" CHANGELOG.md; then
    echo "CHANGELOG.md still says $version is unreleased: give it its date" >&2
    exit 1
fi
notes="$(awk -v v="$version" '/^## / { p = index($0, "## " v " (") == 1; next } p' CHANGELOG.md)"
[ -n "$notes" ] || { echo "CHANGELOG.md has no section for $version" >&2; exit 1; }
echo "$notes"
