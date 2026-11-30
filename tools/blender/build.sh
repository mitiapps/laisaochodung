#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Rebuilds the palette and, under public/models/vehicles/, the near model <key>.glb of every
# vehicle and the far model <key>.far.glb of every one with a farTriCap in manifest.json (all but
# the debris).
# Usage: tools/blender/build.sh [model-key ...]   (no key: every script in models/)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/make_palette.py"
if [ "$#" -eq 0 ]; then
  for script in "$here"/models/*.py; do
    [ -e "$script" ] || continue
    set -- "$@" "$(basename "$script" .py)"
  done
fi
for key in "$@"; do
  blender --background --factory-startup --python-exit-code 1 --python "$here/models/$key.py" -- "$key"
  if python3 -c 'import json, sys; sys.exit(0 if "farTriCap" in json.load(open(sys.argv[1]))["models"][sys.argv[2]] else 1)' \
    "$here/manifest.json" "$key"; then
    blender --background --factory-startup --python-exit-code 1 --python "$here/models/$key.py" -- "$key" --far
  fi
done
