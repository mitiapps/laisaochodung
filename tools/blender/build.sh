#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Rebuilds the palette and every vehicle model under public/models/vehicles/.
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
done
