#!/usr/bin/env python3
"""
gen_maps.py - Generates dave_maps.h with hardcoded level geometry.

The back.png is a decorative scrolling background strip, not level collision data.
Level geometry (walls, platforms, floor, coins, key, door, hazards) is defined
here as ASCII art maps, then exported as the [tile_index, flag_byte] format
that dave.c expects.

Tile indices (must match dave_tiles.h):
  0/1 = sky (open, no collision)
  4   = solid wall / floor (red brick)
  8   = solid platform (grey)
  128 = coin (collectible)
  129 = key
  130 = door (exit, needs key)
  131 = fire hazard

Flag bytes (dave.c):
  0x00 = open
  0x01 = solid
  0x02 = coin
  0x04 = key
  0x08 = door
  0x10 = hazard
"""

OUT_FILE = 'src/dave_maps.h'

# ASCII art level maps. Each char = one 8x8 tile. 32 columns x 22 rows.
# '#' = solid wall (tile 4)
# '=' = solid platform (tile 8)  
# '.' = sky/open (tile 1)
# 'o' = coin (tile 128)
# 'k' = key (tile 129)
# 'd' = door (tile 130, 2 high)
# 'f' = fire hazard (tile 131)
# 'w' = water decoration (tile 16, passable)

# Dangerous Dave level 1 layout (adapted to 32x22 SMS tile grid)
# Original level is wider than one screen; we fit key gameplay into 32 cols.
LEVEL0 = [
    "################################",  # row  0: ceiling
    "#..............................#",  # row  1
    "#..............................#",  # row  2
    "#..............................#",  # row  3
    "#..............................#",  # row  4
    "#..............................#",  # row  5
    "#..............................#",  # row  6
    "#..............................#",  # row  7
    "#....========..................#",  # row  8: left platform
    "#..............................#",  # row  9
    "#..........k.......========....#",  # row 10: key on right platform
    "#..............................#",  # row 11
    "#..............................#",  # row 12
    "#.oooooooooo...................#",  # row 13: coins left
    "#..............................#",  # row 14
    "#..............................#",  # row 15
    "#.................========.....#",  # row 16: mid platform
    "#..............................#",  # row 17
    "#.fff......................d...#",  # row 18: hazard left, door right
    "#..............................#",  # row 19
    "#..............................#",  # row 20
    "################################",  # row 21: floor
]

# Level 2 (varied geometry)
LEVEL1 = [
    "################################",
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#.ooo.ooo.ooo.ooo.ooo.ooo......#",  # coins
    "#..............................#",
    "#..k...........................#",  # key
    "#....===........===............#",
    "#..............................#",
    "#......................d........#",  # door
    "#..............................#",
    "#..............................#",
    "#...====.....====..............#",
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#.ff.......................fff..#",  # hazards
    "#..............................#",
    "#..............................#",
    "################################",
]

# Level 3 (harder, gun available)
LEVEL2 = [
    "################################",
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#..o.o.o.o.o.o.o.o.o.o.........#",  # coins
    "#..............................#",
    "#......................k........#",  # key
    "#..............................#",
    "#......================........#",
    "#..............................#",
    "#..d...........................#",  # door (left side this time)
    "#..............................#",
    "#..............................#",
    "#..............................#",
    "#..ff.........ff..........ff...#",  # hazards
    "#..............................#",
    "#..............................#",
    "################################",
]

TILE_MAP = {
    '#': (4,   0x01),  # solid wall
    '=': (8,   0x01),  # solid platform
    '.': (1,   0x00),  # sky
    'o': (128, 0x02),  # coin
    'k': (129, 0x04),  # key
    'd': (130, 0x08),  # door
    'f': (131, 0x10),  # fire hazard
    'w': (16,  0x00),  # water (passable decoration)
}

def encode_map(rows):
    out = []
    for r in rows:
        assert len(r) == 32, f"Row length {len(r)} != 32: '{r}'"
        for ch in r:
            tile, flag = TILE_MAP.get(ch, (1, 0x00))
            out.append((tile, flag))
    assert len(out) == 32*22
    return out

LEVELS = [LEVEL0, LEVEL1, LEVEL2]

import os
os.chdir(os.path.dirname(os.path.abspath(__file__)) + '/..')

with open(OUT_FILE, 'w') as f:
    f.write('/* dave_maps.h - AUTO-GENERATED by tools/gen_maps.py */\n')
    f.write('#ifndef DAVE_MAPS_H\n#define DAVE_MAPS_H\n\n')
    f.write('#define MAP_COLS   32\n#define MAP_ROWS   22\n')
    f.write('#define MAP_SIZE   (MAP_COLS * MAP_ROWS * 2)\n\n')
    f.write('#define TF_SOLID   0x01\n#define TF_COIN    0x02\n')
    f.write('#define TF_KEY     0x04\n#define TF_DOOR    0x08\n#define TF_HAZARD  0x10\n\n')

    for lv, rows in enumerate(LEVELS):
        data = encode_map(rows)
        f.write(f'static const unsigned char level{lv}_map[MAP_SIZE] = {{\n')
        for row_idx in range(22):
            f.write(f'  /* row {row_idx:2d} */ ')
            parts = []
            for col in range(32):
                tile, flag = data[row_idx*32 + col]
                parts.append(f'{tile}, 0x{flag:02X}')
            f.write(', '.join(parts))
            f.write(',\n')
        f.write('};\n\n')

    f.write('const unsigned char * const dave_maps[3] = {\n')
    f.write('  level0_map, level1_map, level2_map\n};\n\n')
    f.write('#endif /* DAVE_MAPS_H */\n')

print(f"Written {OUT_FILE}")

# Also print coin/key/door positions for updating dave.c
for lv, rows in enumerate(LEVELS):
    print(f"\nLevel {lv} item positions:")
    for ty, row in enumerate(rows):
        for tx, ch in enumerate(row):
            if ch in 'okdf':
                print(f"  '{ch}' at tile ({tx},{ty})")
