#!/bin/sh
# usage: tools/docker-build.sh /path/to/H2-V2.3-Cassette-R12-EXPERIMENTAL.upt [LABEL]
# Needs build/hiby_player + build/patches.json (tools/build_addon.sh, tools/patch_player.py).
# The image is assembled on the container's own case-sensitive filesystem.
set -e
cd "$(dirname "$0")/.."
UPT=$(cd "$(dirname "$1")" && pwd)/$(basename "$1"); LABEL=${2:-R13}
docker build -q -t h2-cassette-build tools >/dev/null
rm -rf build/image; mkdir -p build/image
docker run --rm -v "$PWD":/src -v "$(dirname "$UPT")":/base:ro -w /src h2-cassette-build sh -c "
  python3 tools/build_image.py '/base/$(basename "$UPT")' build/hiby_player /tmp/image '$LABEL' &&
  cp /tmp/image/*.upt /tmp/image/verification-results.json /src/build/image/"
ls -la build/image
