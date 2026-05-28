# Dangerous Dave – Sega Master System Port

A port of the Allegro/C++ Dangerous Dave remake to the Sega Master System,
built with [devkitSMS](https://github.com/sverx/devkitSMS) and SDCC.

---

## Project Status

| Component | Status |
|---|---|
| Game engine (physics, collision, logic) | ✅ Complete |
| Level maps (3 placeholder levels) | ✅ Structural skeleton |
| Graphics tile data | ⚠️ Placeholder (all-zero) — needs art pipeline |
| Sound effects | ⚠️ Stub functions — needs PSG data |
| ROM builds and passes ihx2sms | ✅ Yes (32 KB) |

The ROM compiles and links cleanly. To produce a *playable* game you need to
run the art pipeline described below.

---

## Building

### Prerequisites

| Tool | Version | Where to get |
|---|---|---|
| SDCC | ≥ 4.x | http://sdcc.sourceforge.net/ |
| devkitSMS | latest | https://github.com/sverx/devkitSMS |

devkitSMS is included partially under `SMSlib/` and `crt0_sms.rel`.
`ihx2sms` is the Linux binary from devkitSMS.

```bash
make          # builds dave.sms
make clean    # removes generated files
make run      # launches in Meka emulator (if installed)
```

---

## Architecture

### Original vs. SMS

| Aspect | Original (Allegro/C++) | SMS Port |
|---|---|---|
| Resolution | 640 × 480 | 256 × 192 |
| Colour depth | 16-bit RGB | 6-bit (64 colours, 2 palettes of 16) |
| Graphics | Runtime BMP load (`load_bitmap`) | Compiled-in tile arrays |
| Collision | `getpixel()` on hidden bitmaps | Tile-flag lookup in RAM copy of tilemap |
| Input | `key[]` array (Allegro) | `SMS_getKeysStatus()` |
| Audio | None in source | PSG stubs (PSGlib-ready) |
| Game loop | `while(!key[KEY_ESC])` busy loop | `SMS_waitForVBlank()` locked to 60 Hz |
| Enemy movement | sin/cos via `<math.h>` floats | 8-bit sin LUT, integer arithmetic |
| Levels | Single level (level 6 active) | 3 levels with transition logic |

### Coordinate scaling

The original uses a 640 × 480 canvas with Dave starting at (66, 345).
Scaling to 256 × 192 (factor ≈ 0.40 H, 0.40 V):
- Dave start level 0: (10, 136)
- All coin/key/door positions re-derived from the tile layout

### Memory layout (SMS, 64 KB address space)

```
0x0000–0x7FFF   ROM (slots 0–1, first 32 KB of cart)
0x8000–0xBFFF   ROM slot 2 (bank-switchable)
0xC000–0xDFFF   RAM (8 KB)
0xE000–0xFFFF   RAM mirror + hardware registers
```

SDCC `--data-loc 0xC000` places all globals/statics here.
`ram_map[]` (1408 bytes) lives in this region and holds the live tilemap
including collision flags (the VDP only sees the tile index, not the flags).

### Tile VRAM layout

```
Tiles   0–127  Background / terrain
Tiles 128–159  Collectibles / hazards / door
Tiles 160–191  Dave walk-left (3 frames × 4 tiles each)
Tiles 192–223  Dave walk-right (same)
Tiles 224–227  Dave jump frame
Tiles 232–239  Enemy orbit frames (2 × 4 tiles)
Tiles 240–242  Bullet + explosion
Tiles 243–247  HUD icons
Tiles 248–255  Digit glyphs 0–9 (partial)
```

### Sprite rendering

The SMS supports 64 hardware sprites (8 × 8 px each), max 8 per scanline.
Dave is rendered as four 8 × 8 sprites forming a 16 × 16 image.
The enemy and bullet each use one sprite.

---

## Art Pipeline (required for playable ROM)

### Step 1 – Extract source assets

```bash
unzip Dave-master.zip
# Assets/assets/*.png contain the PC sprites
```

### Step 2 – Reduce to SMS palette

Each PNG must be colour-reduced to at most 16 BG colours + 16 sprite colours
(SMS: 6-bit RGB, each channel 0–3).

Recommended tool: **BMP2Tile** (https://github.com/maxim-zhao/bmp2tile)

1. Open the PNG in BMP2Tile.
2. Set palette mode "SMS" (6-bit).
3. Reduce colours to 16 (use the palette editor to match `dave_bg_palette`
   / `dave_spr_palette` in `src/dave_tiles.h`).
4. Export tiles as C array: **File → Export tiles as C**.
5. Export tilemap (for background levels) as C array.

Alternatively use the Python script `folder2c` from devkitSMS:

```bash
cd devkitSMS/folder2c
./folder2c path/to/tiles output_prefix
```

### Step 3 – Slice sprites

Dave sprites (dave1.png … dave7.png) are 28 × 40 px originals.
Scale to 16 × 16 for SMS (or 16 × 16 native if they fit).
Each 16 × 16 sprite becomes four 8 × 8 tiles numbered consecutively.

### Step 4 – Paste into dave_tiles.h

Replace the `dave_tiles[256 * 32]` placeholder with the exported byte array.
Update `dave_bg_palette[16]` and `dave_spr_palette[16]` to match the
colours chosen during reduction.

### Step 5 – Build level maps

The original levels are in `background.dat` / `bk[n].bmp` (640 × 480 px).
Scale each level to 256 × 176 px (32 × 22 tiles at 8 × 8 px).

In a tilemap editor (e.g. [Tiled](https://www.mapeditor.org/)):
1. Import the scaled background as an image layer.
2. Create a tile layer using the SMS tile set.
3. Paint a second layer for collision flags (TILE_SOLID, TILE_COIN etc.).
4. Export as C array with the `T(tile, flags)` format used in `dave_maps.h`.

---

## Controls (SMS joypad)

| Button | Action |
|---|---|
| D-Pad Left/Right | Move Dave |
| Button 1 (fire A) | Jump |
| Button 2 (fire B) | Shoot (level 3+ only) |

---

## Adding Sound (PSGlib)

1. Copy `devkitSMS/PSGlib/` next to `SMSlib/`.
2. Convert sound effects to VGM / PSGlib format.
3. In `src/dave_sfx.h` add `#include "PSGlib.h"` and implement the stubs.
4. Add `PSGlib.lib` to the linker line in `Makefile`.

---

## File Structure

```
dave_sms/
├── Makefile
├── README.md
├── crt0_sms.rel          devkitSMS startup code (Z80)
├── ihx2sms               Intel HEX → SMS ROM converter
├── SMSlib/
│   ├── src/
│   │   ├── SMSlib.h      SMS hardware abstraction API
│   │   └── peep-rules.txt SDCC Z80 peephole optimisations
│   └── SMSlib.lib        Pre-built SMSlib
└── src/
    ├── dave.c            Main game source
    ├── dave_tiles.h      Tile graphics + palette data (needs art pipeline)
    ├── dave_maps.h       Level tilemaps with collision flags
    └── dave_sfx.h        PSG sound stubs
```

---

## Known Limitations / TODO

- **Graphics**: Placeholder zeros until art pipeline is run.
- **Scrolling**: Not yet implemented; current maps fit within one 256 × 192 screen.
  For scrolling levels, use `SMS_setBGScrollX()` and extend maps to 512+ px wide
  with a camera variable tracking Dave's position.
- **Score display**: Digit tiles 248–255 are stubs; replace with a real font.
- **Lives display**: Currently uses bullet tile as a life icon placeholder.
- **Enemy variety**: Only one orbiting enemy type; originals had more.
- **All 5 original levels**: Only 3 levels implemented structurally.
