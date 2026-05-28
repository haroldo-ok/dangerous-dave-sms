#!/usr/bin/env python3
"""
convert_assets.py - Builds dave_tiles.h from:
  - Original game tiles extracted from map.bmp (16x16 each → 4 SMS 8x8 tiles)
  - Sprite PNGs for Dave/enemy (from Assets/assets/)
"""
import os
from PIL import Image
from collections import Counter

ASSET_DIR  = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets')
MAP_BMP    = os.path.join(os.path.dirname(os.path.abspath(__file__)),
             '..', '..', '..', 'tmp', 'dangerous_dave-main', 'map.bmp')
# Fallback if running from different location
if not os.path.exists(MAP_BMP):
    MAP_BMP = '/tmp/dangerous_dave-main/map.bmp'
OUT_FILE   = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'dave_tiles.h')

# ── Palettes ──────────────────────────────────────────────────────────────
FIXED_BG_PAL = [
    0x00, 0x15, 0x01, 0x02, 0x03, 0x2A, 0x3F, 0x15,
    0x3C, 0x28, 0x0F, 0x0A, 0x1B, 0x04, 0x30, 0x38,
]
FIXED_SPR_PAL = [
    0x33, 0x2F, 0x3F, 0x03, 0x1B, 0x02, 0x2A, 0x05,
    0x0F, 0x15, 0x17, 0x06, 0x24, 0x0A, 0x39, 0x00,
]
# Magenta→grey remap for platform tile
REMAP_PLATFORM = {0x11:7,0x22:7,0x33:5,0x37:6,0x3B:5,0x23:7,0x32:7,0x12:7,0x21:7}
# Magenta→yellow remap for trophy/key
REMAP_YELLOW   = {0x11:11,0x22:11,0x33:10,0x37:10,0x3B:10,0x23:11,0x32:11,0x12:11,0x21:11}

# ── Colour helpers ────────────────────────────────────────────────────────
def rgb_to_sms(r,g,b):
    return ((r>>6)&3)|(((g>>6)&3)<<2)|(((b>>6)&3)<<4)

def nearest_pal(sms_c, pal, remap=None):
    if remap and sms_c in remap: return remap[sms_c]
    sr,sg,sb = sms_c&3,(sms_c>>2)&3,(sms_c>>4)&3
    bi,bd = 0,999
    for i,c in enumerate(pal):
        cr,cg,cb = c&3,(c>>2)&3,(c>>4)&3
        d=(sr-cr)**2+(sg-cg)**2+(sb-cb)**2
        if d<bd: bd,bi=d,i
    return bi

def encode_8x8(img8, pal, remap=None, transparent_idx=0):
    """Convert 8x8 RGBA image to 32-byte SMS tile."""
    tile_bytes = []
    for y in range(8):
        rows = []
        for x in range(8):
            px = img8.getpixel((x,y))
            if len(px)==4 and px[3]<128:
                rows.append(transparent_idx)
            else:
                rows.append(nearest_pal(rgb_to_sms(px[0],px[1],px[2]), pal, remap))
        for plane in range(4):
            byte = 0
            for bit in range(8):
                if (rows[bit]>>plane)&1: byte |= (0x80>>bit)
            tile_bytes.append(byte)
    return tile_bytes

def place16(all_tiles, base, img16, pal, remap=None, transparent_idx=0):
    """Place a 16x16 image as 4 SMS tiles (TL,TR,BL,BR) at base..base+3."""
    img = img16.convert('RGBA').resize((16,16), Image.NEAREST)
    for ty in range(2):
        for tx in range(2):
            quad = img.crop((tx*8, ty*8, tx*8+8, ty*8+8))
            idx = base + ty*2 + tx
            if idx < 256:
                all_tiles[idx] = encode_8x8(quad, pal, remap, transparent_idx)

def place8(all_tiles, base, img, tw, th, pal, remap=None, transparent_idx=0):
    """Scale img to tw×th, split into 8x8 tiles, place at base."""
    from PIL import Image as PILImage
    img2 = img.convert('RGBA').resize((tw,th), PILImage.NEAREST)
    pw=((tw+7)//8)*8; ph=((th+7)//8)*8
    if pw!=tw or ph!=th:
        out=PILImage.new('RGBA',(pw,ph),(0,0,0,0)); out.paste(img2,(0,0)); img2=out
    i=0
    for ty2 in range(0,ph,8):
        for tx2 in range(0,pw,8):
            quad=img2.crop((tx2,ty2,tx2+8,ty2+8))
            if base+i < 256:
                all_tiles[base+i]=encode_8x8(quad,pal,remap,transparent_idx)
            i+=1

def make_digit_tile(digit, fg_idx, bg_idx):
    DIGITS=[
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
    bmp=DIGITS[digit%10]
    rows=[]
    for y in range(8):
        row=[]
        for x in range(8):
            if y==0 or y>7: row.append(bg_idx)
            else:
                by=y-1
                if by<7 and x<5 and (bmp[by]>>(4-x))&1: row.append(fg_idx)
                else: row.append(bg_idx)
        rows.append(row)
    tile_bytes=[]
    for row in rows:
        for plane in range(4):
            byte=0
            for bit in range(8):
                if (row[bit]>>plane)&1: byte|=(0x80>>bit)
            tile_bytes.append(byte)
    return tile_bytes

def make_door_tile(part):
    TL=[[3,3,3,3,3,3,3,3],[3,12,12,12,12,12,12,12],[3,12,12,12,12,12,12,12],
        [3,12,12,0,0,12,12,12],[3,12,12,0,0,12,12,12],[3,12,12,12,12,12,12,12],
        [3,12,12,12,12,12,12,12],[3,12,12,12,12,12,12,12]]
    TR=[[3,3,3,3,3,3,3,3],[12,12,12,12,12,12,12,3],[12,12,12,12,12,12,12,3],
        [12,12,0,0,12,10,12,3],[12,12,0,0,12,10,12,3],[12,12,12,12,12,12,12,3],
        [12,12,12,12,12,12,12,3],[12,12,12,12,12,12,12,3]]
    BL=[[3,12,12,12,12,12,12,12],[3,12,12,12,12,12,12,12],[3,12,12,12,12,12,12,12],
        [3,12,12,12,12,12,12,12],[3,3,3,3,3,3,3,3],[0,0,0,0,0,0,0,0],
        [0,0,0,0,0,0,0,0],[0,0,0,0,0,0,0,0]]
    BR=[[12,12,12,12,12,12,12,3],[12,12,12,12,12,12,12,3],[12,12,12,12,12,12,12,3],
        [12,12,12,12,12,12,12,3],[3,3,3,3,3,3,3,3],[0,0,0,0,0,0,0,0],
        [0,0,0,0,0,0,0,0],[0,0,0,0,0,0,0,0]]
    rows=[TL,TR,BL,BR][part]
    tile_bytes=[]
    for row in rows:
        for plane in range(4):
            byte=0
            for bit in range(8):
                if (row[bit]>>plane)&1: byte|=(0x80>>bit)
            tile_bytes.append(byte)
    return tile_bytes

def load(fname):
    return Image.open(os.path.join(ASSET_DIR, fname)).convert('RGBA')

def main():
    map_img = Image.open(MAP_BMP)
    all_tiles = [[0]*32 for _ in range(256)]

    print("Extracting tiles from original map.bmp...")
    # Each tile in map.bmp is at pixel position (col*16, level*160 + row*16)
    # Level 1 is at y=0, level 2 at y=160, etc.

    def from_map(map_x, map_y):
        return map_img.crop((map_x, map_y, map_x+16, map_y+16))

    # ── BG tiles (4 slots each = 2×2 SMS tiles per original tile) ────────
    # Tile layout: base+0=TL, base+1=TR, base+2=BL, base+3=BR
    # Tile 0-3: sky/empty (black)
    # Tile 4-7: red wall   (map.bmp level1 col0,row0)
    place16(all_tiles, 4,  from_map(0,0),      FIXED_BG_PAL)
    # Tile 8-11: girder platform  (map.bmp level1 col44,row9 = tile_id 30)
    place16(all_tiles, 8,  from_map(704,144),   FIXED_BG_PAL)
    # Tile 12-15: crack/wall variant (tile_id 1, level1 col3,row0 area)
    # Use red wall variant for crack too (it looks similar)
    place16(all_tiles, 12, from_map(0,0),       FIXED_BG_PAL)
    # Tile 16-19: water (tile_id 36, level1 col34,row4)
    place16(all_tiles, 16, from_map(544,64),    FIXED_BG_PAL)
    # Tile 20-23: fire  (tile_id 6, level1 col24,row1)
    place16(all_tiles, 20, from_map(384,16),    FIXED_BG_PAL)

    # Collectibles: use 2×2 (4 tiles) for authentic 16x16 look
    # Tile 128-131: blue diamond (tile_id 47, level1 col3,row2)
    place16(all_tiles, 128, from_map(48,32),    FIXED_BG_PAL)
    # Tile 132-135: trophy/key (tile_id 10, level1 col11,row2)
    place16(all_tiles, 132, from_map(176,32),   FIXED_BG_PAL)
    # Tile 136-139: door exit (hand-crafted, keep existing design)
    for i in range(4):
        all_tiles[136+i] = make_door_tile(i)

    # Fire hazard 4-tile: use map extract
    place16(all_tiles, 140, from_map(384,16),   FIXED_BG_PAL)

    print("Sprite tiles...")
    # Dave sprites (use asset PNGs) - transparent_idx=0 (chroma 0x33)
    place8(all_tiles, 160, load('dave5.png'), 16,16, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 164, load('dave6.png'), 16,16, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 168, load('dave5.png'), 16,16, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 192, load('dave1.png'), 16,16, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 196, load('dave2.png'), 16,16, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 200, load('dave3.png'), 16,16, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 224, load('dave7.png'), 16,16, FIXED_SPR_PAL, None, 0)
    dave7_m = load('dave7.png').transpose(Image.FLIP_LEFT_RIGHT)
    place8(all_tiles, 228, dave7_m,           16,16, FIXED_SPR_PAL, None, 0)
    monster = load('monster.png')
    place8(all_tiles, 232, monster,           16,16, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 236, monster.crop((4,0,monster.width-4,monster.height)), 16,16, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 240, load('monsterBullet.png'), 8,8, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 241, load('explosion1.png'),    8,8, FIXED_SPR_PAL, None, 0)
    place8(all_tiles, 242, load('explosion2.png'),    8,8, FIXED_SPR_PAL, None, 0)

    print("Digit tiles...")
    for d in range(8):
        all_tiles[248+d] = make_digit_tile(d, 6, 0)
    all_tiles[244] = make_digit_tile(8, 6, 0)
    all_tiles[245] = make_digit_tile(9, 6, 0)

    print(f"Writing {OUT_FILE}...")
    with open(OUT_FILE, 'w') as f:
        f.write('/* dave_tiles.h - tiles from DAVE.EXE map.bmp + sprite PNGs */\n')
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
        f.write('#endif\n')

    nz = sum(1 for t in all_tiles if any(b!=0 for b in t))
    print(f"Done: {nz}/256 tiles populated.")

if __name__ == '__main__':
    main()
