# SPDX-License-Identifier: GPL-2.0-or-later
"""Writes the vehicle palette PNG from manifest.json: an 8 x 4 grid of flat colour cells.

Standard library only, so it runs under plain python3 or Blender's Python and gives the same bytes
every time. Usage: python3 tools/blender/make_palette.py
"""

import json
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent


def chunk(kind, data):
    """One PNG chunk with its CRC."""
    body = kind + data
    return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body) & 0xFFFFFFFF)


def palette_rows(palette):
    """Rows of RGB bytes, top row first."""
    cols, rows, px = palette['columns'], palette['rows'], palette['cellPx']
    grid = [[(0, 0, 0)] * cols for _ in range(rows)]
    seen = set()
    for name, entry in palette['cells'].items():
        col, row = entry['cell']
        if (col, row) in seen:
            raise ValueError(f'cell {col},{row} used twice ({name})')
        seen.add((col, row))
        h = entry['hex']
        grid[row][col] = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    if len(seen) != cols * rows:
        raise ValueError(f'palette has {len(seen)} cells, expected {cols * rows}')
    out = []
    for row in range(rows):
        line = b''.join(bytes(grid[row][col]) * px for col in range(cols))
        out.extend([line] * px)
    return out


def write_png(path, rows):
    """Writes 8-bit RGB rows with filter 0 and fixed compression, so the bytes are stable."""
    height = len(rows)
    width = len(rows[0]) // 3
    raw = b''.join(b'\x00' + r for r in rows)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(raw, 9))
    png += chunk(b'IEND', b'')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def main():
    manifest = json.loads((HERE / 'manifest.json').read_text())
    palette = manifest['palette']
    out = REPO / 'public' / palette['file']
    write_png(out, palette_rows(palette))
    print(f'wrote {out.relative_to(REPO)}')


if __name__ == '__main__':
    main()
