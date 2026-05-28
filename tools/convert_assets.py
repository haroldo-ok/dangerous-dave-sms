#!/usr/bin/env python3
"""
convert_assets.py - Converts Dangerous Dave assets to SMS 4bpp tile data.

Key fixes vs previous version:
  - Sprite palette: index 0 = 0x33 (magenta chroma-key, never in sprites).
    Black outlines map to idx 15 (visible dark), not idx 0 (invisible).
  - BG palette entry 7 corrected to 0x15 (grey, not blue).
  - Platform magenta → grey remapping.
"""
import os
from PIL import Image
from collections import Counter

ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets')
OUT_FILE  = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'dave_tiles.h')

# ── Palettes ─────────────────────────────────────────────────────────
# SMS colour byte: 0bBBGGRR  (2 bits per channel, value 0/1/2/3 = 0/85/170/255)

FIXED_BG_PAL = [
    0x00,  # 0  black          sky / open space
    0x15,  # 1  dark grey      sky tint / platform shadow
    0x01,  # 2  dark red       wall shadow
    0x02,  # 3  mid red        wall body
    0x03,  # 4  bright red     wall highlight / fire
    0x2A,  # 5  light grey     platform body
    0x3F,  # 6  white          platform highlight
    0x15,  # 7  dark grey      platform shadow (same as 1)
    0x3C,  # 8  cyan           coin / diamond
    0x28,  # 9  dark cyan      coin shadow
    0x0F,  # 10 yellow         key / pickup
    0x0A,  # 11 dark yellow    key shadow
    0x1B,  # 12 orange-brown   door wood
    0x04,  # 13 dark green     door shadow
    0x30,  # 14 blue           water
    0x38,  # 15 light blue     water highlight
]

# Sprite palette:
# Index 0 = CHROMA KEY (0x33 = bright magenta, never appears in any sprite PNG).
# Black sprite outlines map to index 15 (visible dark, not transparent).
# Built from top-15 most-used sprite colours, with black demoted to last slot.
FIXED_SPR_PAL = [
    0x33,  # 0  TRANSPARENT KEY (bright magenta, never in sprites)
    0x2F,  # 1  pale yellow    dave shirt/highlight
    0x3F,  # 2  white          highlight
    0x03,  # 3  bright red     dave hat/shoes
    0x1B,  # 4  skin orange    dave body
    0x02,  # 5  dark red       dave shadow
    0x2A,  # 6  light grey     enemy body / dave trousers
    0x05,  # 7  olive          dave pants detail
    0x0F,  # 8  yellow         bullet / gun
    0x15,  # 9  dark grey      shadow
    0x17,  # 10 light red      explosion
    0x06,  # 11 brown          enemy
    0x24,  # 12 dark blue      dave shirt
    0x0A,  # 13 dark yellow    enemy detail
    0x39,  # 14 light blue     dave shirt highlight
    0x00,  # 15 black          sprite outlines (drawn, not transparent)
]

# Magenta → grey remap for platform tile (source uses magenta as colour-key)
REMAP_PLATFORM = {
    0x11: 7, 0x22: 7, 0x33: 5, 0x37: 6, 0x3B: 5,
    0x23: 7, 0x32: 7, 0x12: 7, 0x21: 7, 0x13: 7, 0x31: 7,
}
# Magenta → yellow remap for sphere (key item)
REMAP_KEY = {
    0x11: 11, 0x22: 11, 0x33: 10, 0x37: 10, 0x3B: 10,
    0x23: 11, 0x32: 11, 0x12: 11, 0x21: 11,
}

# ── Colour helpers ────────────────────────────────────────────────────
def rgb_to_sms(r, g, b):
    return ((r >> 6) & 3) | (((g >> 6) & 3) << 2) | (((b >> 6) & 3) << 4)

def nearest_pal(sms_c, palette, remap=None):
    if remap and sms_c in remap:
        return remap[sms_c]
    sr, sg, sb = sms_c & 3, (sms_c >> 2) & 3, (sms_c >> 4) & 3
    bi, bd = 0, 999
    for i, c in enumerate(palette):
        cr, cg, cb = c & 3, (c >> 2) & 3, (c >> 4) & 3
        d = (sr-cr)**2 + (sg-cg)**2 + (sb-cb)**2
        if d < bd:
            bd, bi = d, i
    return bi

# ── Tile encoding ─────────────────────────────────────────────────────
def image_to_tiles(img_rgba, palette, remap=None, transparent_idx=0):
    w, h = img_rgba.size
    assert w % 8 == 0 and h % 8 == 0, f"{w}x{h} not multiple of 8"
    tiles = []
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            rows = []
            for y in range(8):
                row = []
                for x in range(8):
                    px = img_rgba.getpixel((tx+x, ty+y))
                    if px[3] < 128:
                        row.append(transparent_idx)
                    else:
                        sms = rgb_to_sms(px[0], px[1], px[2])
                        row.append(nearest_pal(sms, palette, remap))
                rows.append(row)
            tile_bytes = []
            for row in rows:
                for plane in range(4):
                    byte = 0
                    for bit in range(8):
                        if (row[bit] >> plane) & 1:
                            byte |= (0x80 >> bit)
                    tile_bytes.append(byte)
            tiles.append(tile_bytes)
    return tiles

def fit(img, tw, th):
    img2 = img.resize((tw, th), Image.NEAREST)
    pw = ((tw+7)//8)*8; ph = ((th+7)//8)*8
    if pw!=tw or ph!=th:
        out = Image.new('RGBA',(pw,ph),(0,0,0,0)); out.paste(img2,(0,0)); return out
    return img2

def load(fname):
    return Image.open(os.path.join(ASSET_DIR, fname)).convert('RGBA')

def place(all_tiles, start, img, tw, th, palette, remap=None, transparent_idx=0):
    img2 = fit(img, tw, th)
    tiles = image_to_tiles(img2, palette, remap, transparent_idx)
    for i, t in enumerate(tiles):
        if start+i < 256: all_tiles[start+i] = t

def make_solid_tile(pal_idx):
    rows = [[pal_idx]*8]*8
    tile_bytes = []
    for row in rows:
        for plane in range(4):
            byte = 0
            for bit in range(8):
                if (row[bit] >> plane) & 1: byte |= (0x80 >> bit)
            tile_bytes.append(byte)
    return tile_bytes

def make_digit_tile(digit, fg_idx, bg_idx):
    DIGITS = [
        [0b01110,0b10001,0b10011,0b10101,0b11001,0b10001,0b01110],
        [0b00100,0b01100,0b00100,0b00100,0b00100,0b00100,0b01110],
        [0b01110,0b10001,0b00001,0b00110,0b01000,0b10000,0b11111],
        [0b11110,0b00001,0b00001,0b00110,0b00001,0b00001,0b11110],
        [0b00010,0b00110,0b01010,0b10010,0b11111,0b00010,0b00010],
        [0b11111,0b10000,0b10000,0b11110,0b00001,0b00001,0b11110],
        [0b00110,0b01000,0b10000,0b11110,0b10001,0b10001,0b01110],
        [0b11111,0b00001,0b00010,0b00100,0b01000,0b01000,0b01000],
        [0b01110,0b10001,0b10001,0b01110,0b10001,0b10001,0b01110],
        [0b01110,0b10001,0b10001,0b01111,0b00001,0b00010,0b01100],
    ]
    bmp = DIGITS[digit % 10]
    rows = []
    for y in range(8):
        row = []
        for x in range(8):
            if y == 0 or y > 7:
                row.append(bg_idx)
            else:
                by = y-1
                if by < 7 and x < 5 and (bmp[by] >> (4-x)) & 1:
                    row.append(fg_idx)
                else:
                    row.append(bg_idx)
        rows.append(row)
    tile_bytes = []
    for row in rows:
        for plane in range(4):
            byte = 0
            for bit in range(8):
                if (row[bit] >> plane) & 1: byte |= (0x80 >> bit)
            tile_bytes.append(byte)
    return tile_bytes


def make_door_tile(part):
    """Create one quadrant of a 16x16 door (brown with frame, window, knob)."""
    # palette indices: 3=dark red frame, 12=orange-brown door, 10=yellow knob, 0=black
    TL = [
        [3,3,3,3,3,3,3,3],
        [3,12,12,12,12,12,12,12],
        [3,12,12,12,12,12,12,12],
        [3,12,12,0,0,12,12,12],
        [3,12,12,0,0,12,12,12],
        [3,12,12,12,12,12,12,12],
        [3,12,12,12,12,12,12,12],
        [3,12,12,12,12,12,12,12],
    ]
    TR = [
        [3,3,3,3,3,3,3,3],
        [12,12,12,12,12,12,12,3],
        [12,12,12,12,12,12,12,3],
        [12,12,0,0,12,10,12,3],
        [12,12,0,0,12,10,12,3],
        [12,12,12,12,12,12,12,3],
        [12,12,12,12,12,12,12,3],
        [12,12,12,12,12,12,12,3],
    ]
    BL = [
        [3,12,12,12,12,12,12,12],
        [3,12,12,12,12,12,12,12],
        [3,12,12,12,12,12,12,12],
        [3,12,12,12,12,12,12,12],
        [3,3,3,3,3,3,3,3],
        [0,0,0,0,0,0,0,0],
        [0,0,0,0,0,0,0,0],
        [0,0,0,0,0,0,0,0],
    ]
    BR = [
        [12,12,12,12,12,12,12,3],
        [12,12,12,12,12,12,12,3],
        [12,12,12,12,12,12,12,3],
        [12,12,12,12,12,12,12,3],
        [3,3,3,3,3,3,3,3],
        [0,0,0,0,0,0,0,0],
        [0,0,0,0,0,0,0,0],
        [0,0,0,0,0,0,0,0],
    ]
    rows = [TL,TR,BL,BR][part]
    tile_bytes = []
    for row in rows:
        for plane in range(4):
            byte = 0
            for bit in range(8):
                if (row[bit] >> plane) & 1: byte |= (0x80 >> bit)
            tile_bytes.append(byte)
    return tile_bytes

def main():
    all_tiles = [[0]*32 for _ in range(256)]

    print("BG tiles...")
    all_tiles[0] = make_solid_tile(0)   # blank / sky
    all_tiles[1] = make_solid_tile(0)   # sky
    place(all_tiles, 4,  load('redTile.png'),      8,  8,  FIXED_BG_PAL)
    place(all_tiles, 5,  load('redTile.png'),      8,  8,  FIXED_BG_PAL)
    place(all_tiles, 8,  load('platformTile.png'), 8,  8,  FIXED_BG_PAL, REMAP_PLATFORM)
    place(all_tiles, 12, load('door.png'),         16, 16, FIXED_BG_PAL)
    for i,f in enumerate(['water1.png','water2.png','water3.png','water4.png']):
        place(all_tiles, 16+i*2, load(f), 16, 8, FIXED_BG_PAL)
    for i,f in enumerate(['weed1.png','weed2.png','weed3.png','weed4.png']):
        place(all_tiles, 24+i, load(f), 8, 8, FIXED_BG_PAL, REMAP_PLATFORM)
    place(all_tiles, 128, load('diamonds.png'),  8, 8, FIXED_BG_PAL)
    place(all_tiles, 129, load('sphere.png'),    8, 8, FIXED_BG_PAL, REMAP_KEY)
    place(all_tiles, 130, load('door.png'),      8, 8, FIXED_BG_PAL)
    # Tiles 136-139: 2x2 hand-crafted door graphic (16x16 = 4 tiles)
    for i in range(4):
        all_tiles[136 + i] = make_door_tile(i)
    place(all_tiles, 131, load('fire2.png'),     8, 8, FIXED_BG_PAL)
    for i,f in enumerate(['fire1.png','fire2.png','fire3.png','fire4.png']):
        place(all_tiles, 132+i, load(f), 8, 8, FIXED_BG_PAL)

    print("Sprite tiles...")
    # dave1/2/3 face RIGHT (pixels on left side = body faces right)
    # dave5/6   face LEFT  (pixels on right side = body faces left)
    # Sprites use transparent_idx=0 (chroma key = magenta 0x33)

    # LEFT walk frames: dave5 (idle-L), dave6 (walk-L), dave5 again
    place(all_tiles, 160, load('dave5.png'), 16, 16, FIXED_SPR_PAL, None, 0)
    place(all_tiles, 164, load('dave6.png'), 16, 16, FIXED_SPR_PAL, None, 0)
    place(all_tiles, 168, load('dave5.png'), 16, 16, FIXED_SPR_PAL, None, 0)  # 3rd frame = repeat idle

    # RIGHT walk frames: dave1 (idle-R), dave2 (walk-R1), dave3 (walk-R2)
    place(all_tiles, 192, load('dave1.png'), 16, 16, FIXED_SPR_PAL, None, 0)
    place(all_tiles, 196, load('dave2.png'), 16, 16, FIXED_SPR_PAL, None, 0)
    place(all_tiles, 200, load('dave3.png'), 16, 16, FIXED_SPR_PAL, None, 0)

    # Jump-right: dave7 at tiles 224-227
    place(all_tiles, 224, load('dave7.png'), 16, 16, FIXED_SPR_PAL, None, 0)

    # Jump-left: dave7 horizontally mirrored at tiles 228-231
    # Mirror the full 16x16 image, then re-slice into 2x2 tiles.
    # After mirroring: what was tile [tl,tr,bl,br] becomes [tr_m,tl_m,br_m,bl_m]
    # where _m means the 8x8 tile itself is also mirrored.
    dave7_full = fit(load('dave7.png'), 16, 16)
    dave7_mirror = dave7_full.transpose(Image.FLIP_LEFT_RIGHT)
    place(all_tiles, 228, dave7_mirror, 16, 16, FIXED_SPR_PAL, None, 0)

    # Enemy: scale full monster.png (40x22) to 16x16 — ONE complete enemy sprite
    # Two animation frames: slightly different crops for walking animation
    monster = load('monster.png')
    place(all_tiles, 232, monster, 16, 16, FIXED_SPR_PAL, None, 0)       # frame 0: full scale
    # Frame 1: crop centre of monster for a slightly different look
    w, h = monster.size
    centre_crop = monster.crop((4, 0, w-4, h))  # trim 4px each side
    place(all_tiles, 236, centre_crop, 16, 16, FIXED_SPR_PAL, None, 0)  # frame 1: centre crop

    place(all_tiles, 240, load('monsterBullet.png'), 8, 8, FIXED_SPR_PAL, None, 0)
    place(all_tiles, 241, load('explosion1.png'),    8, 8, FIXED_SPR_PAL, None, 0)
    place(all_tiles, 242, load('explosion2.png'),    8, 8, FIXED_SPR_PAL, None, 0)

    print("Digit tiles...")
    for d in range(8):
        all_tiles[248+d] = make_digit_tile(d, 6, 0)   # white on black
    all_tiles[244] = make_digit_tile(8, 6, 0)
    all_tiles[245] = make_digit_tile(9, 6, 0)

    print(f"Writing {OUT_FILE}...")
    with open(OUT_FILE, 'w') as f:
        f.write('/* dave_tiles.h - AUTO-GENERATED by tools/convert_assets.py */\n')
        f.write('#ifndef DAVE_TILES_H\n#define DAVE_TILES_H\n\n#include "SMSlib.h"\n\n')
        f.write('const unsigned char dave_tiles[256 * 32] = {\n')
        for idx, tile in enumerate(all_tiles):
            f.write('  /* {:3d} */ '.format(idx))
            f.write(', '.join('0x{:02X}'.format(b) for b in tile))
            f.write(',\n')
        f.write('};\n\n')
        f.write('const unsigned char dave_bg_palette[16] = {\n  ')
        f.write(', '.join('0x{:02X}'.format(c) for c in FIXED_BG_PAL))
        f.write('\n};\n\n')
        f.write('const unsigned char dave_spr_palette[16] = {\n  ')
        f.write(', '.join('0x{:02X}'.format(c) for c in FIXED_SPR_PAL))
        f.write('\n};\n\n')
        f.write('#endif /* DAVE_TILES_H */\n')

    nz = sum(1 for t in all_tiles if any(b!=0 for b in t))
    print(f"Done: {nz}/256 tiles populated.")

if __name__ == '__main__':
    main()
