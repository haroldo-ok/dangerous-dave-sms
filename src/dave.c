/*
 * Dangerous Dave - Sega Master System Port
 * Ported from the Allegro/C++ remake (dave.cpp) to devkitSMS / SMSlib
 *
 * Architecture notes vs. original:
 *  - Resolution: 256x192 (SMS) vs 640x480 (PC). All coordinates scaled ~0.40x H, ~0.40y V.
 *  - Collision detection: tile-based (read tile map) instead of getpixel() on hidden bitmaps.
 *  - Sprites: SMS hardware sprites (8x8 or 8x16 tiles), max 64 per frame / 8 per scanline.
 *  - Dave sprite: 2x2 tiles (16x16 pixels) using adjoining sprites.
 *  - Palette: SMS has 64 colours (6-bit RGB). Two 16-colour palettes (BG + sprites).
 *  - Input: SMS_getKeysStatus() replaces Allegro key[].
 *  - No dynamic bitmap loading; all graphics are compiled-in as tile/map data arrays.
 *  - Game loop driven by VBlank interrupt via SMS_waitForVBlank().
 *
 * Tile layout (VRAM):
 *   Tiles 0-127    : background / terrain tiles
 *   Tiles 128-159  : collectible / hazard / door overlay tiles
 *   Tiles 160-191  : Dave walk-left frames (3 frames, 2 tiles wide x 2 tiles tall = 4 tiles each → 12 tiles)
 *   Tiles 192-223  : Dave walk-right frames (same)
 *   Tiles 224-231  : Dave jump frame
 *   Tiles 232-239  : Enemy orbit frames
 *   Tiles 240-247  : Bullet / explosion tiles
 *   Tiles 248-255  : HUD (score label, lives icon)
 *
 * Tilemap column 0..31, row 0..23 (32x24 = 768 tiles, covers 256x192 screen).
 * Row 22-23 is the HUD strip at the bottom.
 */

#include "SMSlib.h"
#include "dave_tiles.h"   /* generated tile/map data */
#include "dave_maps.h"    /* level tile maps        */
#include "dave_sfx.h"     /* PSG sound data         */

/* ── constants ─────────────────────────────────────────────── */

#define SCREEN_W        256
#define SCREEN_H        192
#define TILE_W          8
#define TILE_H          8
#define MAP_COLS    96  /* 48 orig cols x2, shared by all levels */
#define MAP_ROWS    22     /* playfield rows (rows 22-23 = HUD) */

/* sprite tile indices */
#define SPR_DAVE_R0     192    /* right walk frame 0, top-left tile */
#define SPR_DAVE_R1     196    /* right walk frame 1 */
#define SPR_DAVE_R2     200    /* right walk frame 2 */
#define SPR_DAVE_L0     160    /* left walk frame 0 */
#define SPR_DAVE_L1     164
#define SPR_DAVE_L2     168
#define SPR_DAVE_JUMP   224    /* jump right (dave7) */
#define SPR_DAVE_JUMPL  228    /* jump left  (dave7 mirrored) */
#define SPR_ENEMY0      232
#define SPR_ENEMY1      236
#define SPR_BULLET      240
#define SPR_EXPL0       241
#define SPR_EXPL1       242

/* tile type flags stored in map data high byte */
#define TILE_SOLID      0x01   /* blocks movement */
#define TILE_COIN       0x02   /* collectible point */
#define TILE_KEY        0x04   /* level key        */
#define TILE_DOOR       0x08   /* exit (needs key) */
#define TILE_HAZARD     0x10   /* kills Dave       */
#define TILE_PLATFORM   0x20   /* one-way: solid from above, passable from below */

/* Tile base indices for 2x2 (16x16) originals: TL=base, TR=base+1, BL=base+2, BR=base+3 */
#define TBASE_SKY       0    /* empty sky           */
#define TBASE_WALL      4    /* red brick wall      */
#define TBASE_PLATFORM  8    /* girder platform     */
#define TBASE_WATER     16   /* water hazard        */
#define TBASE_FIRE      20   /* fire hazard (map)   */
#define TBASE_DIAMOND   128  /* blue diamond        */
#define TBASE_KEY       132  /* trophy / key        */
#define TBASE_DOOR      136  /* exit door           */

/* physics */
#define DAVE_SPEED      1
#define JUMP_FRAMES     40
#define GRAVITY_SPEED   1
#define BULLET_SPEED    4
#define ENEMY_ORBIT_R   14     /* enemy orbit radius in pixels */

/* HUD */
#define HUD_ROW         22
#define MAX_LIVES       5
#define NUM_LEVELS      3      /* levels implemented in this build */

/* ── types ──────────────────────────────────────────────────── */

typedef struct {
    signed int  px, py;          /* pixel position (top-left of 16x16 sprite) */
    unsigned char dir;         /* 0=left, 1=right */
    unsigned char frame;       /* animation counter (0..29) */
    unsigned char jump_left;   /* frames remaining in jump arc */
    unsigned char alive;
    unsigned char has_key;
    unsigned char can_shoot;
} Dave;

typedef struct {
    signed int  px, py;
    unsigned char active;
} Bullet;

typedef struct {
    signed int  ocx, ocy;        /* orbit centre (pixels) */
    signed int  px, py;          /* current pixel position (computed each frame) */
    unsigned char angle;         /* 0..255, wraps */
    unsigned char alive;
    unsigned char exploding;
    unsigned char expl_timer;
} Enemy;

typedef struct {
    unsigned char tile_x, tile_y;  /* tile coordinates of the coin */
    unsigned char collected;
} Coin;

/* ── globals ────────────────────────────────────────────────── */

static Dave    dave;
static Bullet  bullet;
static Enemy   enemy;
static Coin    coins[10];
static Coin    key_item;

static unsigned char current_level;
static unsigned int  camera_x;        /* camera left edge in SMS pixels (multiple of 8) */
#define SCREEN_TILE_W   32            /* SMS screen = 32 tiles = 256px wide */
#define LEVEL_SMS_COLS  level_sms_cols[current_level]  /* per-level width */
static unsigned char lives;
static unsigned int  score;
static unsigned char level_complete;
static unsigned char game_over;
static unsigned char key_collected;

/* sine/cosine lookup (256 entries, scaled to radius * value, precomputed as int8) */
/* sin256[i] = round(127 * sin(i * 2*pi/256)) */
static const signed char sin256[256] = {
     0,  3,  6,  9, 12, 15, 18, 21, 24,28, 31, 34, 37, 40, 43, 46,
    49, 51, 54, 57, 60, 63, 65, 68, 71, 73, 76, 78, 81, 83, 85, 88,
    90, 92, 94, 96, 98,100,102,104,106,107,109,111,112,113,115,116,
   117,118,120,121,122,122,123,124,125,125,126,126,126,127,127,127,
   127,127,127,127,126,126,126,125,125,124,123,122,122,121,120,118,
   117,116,115,113,112,111,109,107,106,104,102,100, 98, 96, 94, 92,
    90, 88, 85, 83, 81, 78, 76, 73, 71, 68, 65, 63, 60, 57, 54, 51,
    49, 46, 43, 40, 37, 34, 31, 28, 24, 21, 18, 15, 12,  9,  6,  3,
     0, -3, -6, -9,-12,-15,-18,-21,-24,-28,-31,-34,-37,-40,-43,-46,
   -49,-51,-54,-57,-60,-63,-65,-68,-71,-73,-76,-78,-81,-83,-85,-88,
   -90,-92,-94,-96,-98,-100,-102,-104,-106,-107,-109,-111,-112,-113,
  -115,-116,-117,-118,-120,-121,-122,-122,-123,-124,-125,-125,-126,
  -126,-126,-127,-127,-127,-127,-127,-127,-127,-126,-126,-126,-125,
  -125,-124,-123,-122,-122,-121,-120,-118,-117,-116,-115,-113,-112,
  -111,-109,-107,-106,-104,-102,-100,-98,-96,-94,-92,-90,-88,-85,
   -83,-81,-78,-76,-73,-71,-68,-65,-63,-60,-57,-54,-51,-49,-46,-43,
   -40,-37,-34,-31,-28,-24,-21,-18,-15,-12,-9,-6,-3
};

/* cos is sin shifted by 64 */
#define cos256(i) sin256[((i)+64)&0xFF]

/* ── forward declarations ───────────────────────────────────── */
static void game_init(void);
static void level_init(unsigned char lv);
static void hud_update(void);
static void dave_update(unsigned int keys);
static void enemy_update(void);
static void bullet_update(void);
static void collision_check(void);
static void sprites_draw(void);
static unsigned char tile_solid_at(signed int px, signed int py);
static unsigned char tile_blocks_up(signed int px, signed int py);
static unsigned char edge_blocks_up(signed int x0, signed int y0,
                                    signed int dx, signed int dy,
                                    unsigned char n);
static unsigned char tile_type_at(signed int px, signed int py);
static void tile_clear_at(unsigned char tx, unsigned char ty);
static void score_add(unsigned int pts);

/* ── tile/map query helpers ─────────────────────────────────── */

/*
 * Returns the high-byte type flags for the tile at pixel (px, py).
 * Relies on the current level's tilemap stored in RAM (ram_map[]).
 */
static unsigned char ram_map[MAP_COLS * MAP_ROWS * 2];  /* word per tile */

static unsigned char tile_type_at(signed int px, signed int py) {
    unsigned char tx, ty;
    if (px < 0 || py < 0) return TILE_SOLID;
    tx = (unsigned char)((unsigned int)px >> 3);   /* /8 */
    ty = (unsigned char)((unsigned int)py >> 3);
    if (tx >= MAP_COLS || ty >= MAP_ROWS) return TILE_SOLID;
    return ram_map[(ty * MAP_COLS + tx) * 2 + 1];  /* high byte = flags */
}

static unsigned char tile_solid_at(signed int px, signed int py) {
    return (tile_type_at(px, py) & TILE_SOLID) ? 1 : 0;
}

/* Returns 1 if tile blocks UPWARD movement (walls yes, one-way platforms no) */
static unsigned char tile_blocks_up(signed int px, signed int py) {
    unsigned char flags = tile_type_at(px, py);
    if (!(flags & TILE_SOLID)) return 0;
    if (flags & TILE_PLATFORM) return 0;  /* platforms: passable from below */
    return 1;
}

static void tile_clear_at(unsigned char tx, unsigned char ty) {
    /* Each collectible is a 2x2 block of SMS tiles — clear all four.
     * SMS_setTileatXY addresses the VDP name table (32 cols, ring buffer).
     * Name table col = world_col % 32. */
    unsigned char dx, dy;
    for (dy = 0; dy < 2; dy++) {
        for (dx = 0; dx < 2; dx++) {
            unsigned char wx = tx + dx;  /* world tile col */
            unsigned char wy = ty + dy;  /* world tile row */
            unsigned int idx = (wy * (unsigned int)MAP_COLS + wx) * 2;
            ram_map[idx]     = 0;
            ram_map[idx + 1] = 0;
            SMS_setTileatXY(wx % 32, wy, 0);  /* ring-buffer col */
        }
    }
}

/* ── score ──────────────────────────────────────────────────── */

static void score_add(unsigned int pts) {
    score += pts;
}

/* ── HUD ────────────────────────────────────────────────────── */

static const unsigned char digit_tiles[10] = {
    248, 249, 250, 251, 252, 253, 254, 255, 244, 245
};

static void hud_update(void) {
    unsigned char i;
    unsigned int s = score;

    /* score: 5 digits at columns 4-8, row 22 */
    for (i = 0; i < 5; i++) {
        unsigned char d = (unsigned char)(s % 10);
        s /= 10;
        SMS_setTileatXY((unsigned char)(8 - i), HUD_ROW, digit_tiles[d]);
    }

    /* lives: row 22, cols 16-20 (draw life icons) */
    for (i = 0; i < MAX_LIVES; i++) {
        SMS_setTileatXY((unsigned char)(16 + i), HUD_ROW,
                        (i < lives) ? 4 : 1);  /* tile 4=red block as life icon */
    }

    /* key indicator col 25 */
    SMS_setTileatXY(25, HUD_ROW, key_collected ? 129 : 1);  /* tile 129=key icon */
}

/* ── level initialisation ───────────────────────────────────── */

static void level_init(unsigned char lv) {
    unsigned char i;

    current_level  = lv;
    level_complete = 0;
    camera_x       = 0;
    key_collected  = 0;
    bullet.active  = 0;

    /* copy level tilemap to RAM */
    {
        const unsigned char *src = dave_maps[lv];
        unsigned int sz = MAP_COLS * MAP_ROWS * 2;
        unsigned int j;
        for (j = 0; j < sz; j++) ram_map[j] = src[j];
    }
    /* Upload first 32 columns of the 80-col map to VDP name table.
     * VDP name table = 32 cols × 28 rows. We fill rows 0-21. */
    {
        unsigned char r, c;
        for (r = 0; r < MAP_ROWS; r++) {
            for (c = 0; c < SCREEN_TILE_W; c++) {
                unsigned int idx = ((unsigned int)r * MAP_COLS + c) * 2;
                SMS_setTileatXY(c, r, ram_map[idx]);
            }
        }
    }

    /* Dave starting position (scaled from 640x480 → 256x192, ~0.4) */
    /* see per-level start below */
    /* Dave start position from DAVE.EXE init state, scaled 2x */
    {
        static const unsigned int dave_px_tbl[3] = {32, 16, 16};
        static const unsigned int dave_py_tbl[3] = {128, 128, 80};
        dave.px = (signed int)dave_px_tbl[lv];
        dave.py = (signed int)dave_py_tbl[lv];
    }
    dave.dir      = 1;
    dave.frame    = 0;
    dave.jump_left= 0;
    dave.alive    = 1;
    dave.has_key  = 0;
    dave.can_shoot= (lv >= 2) ? 1 : 0;  /* gun unlocked from level 3 (index 2) */

    /* coins: positions per level (scaled) */
    {
        /* coin positions per level – tile coords */
        static const unsigned char coin_pos[3][10][2] = {
            /* level 0 (orig lv1 house, 80 SMS cols) */
            {{2,3},{34,3},{6,5},{14,5},{2,9},{6,9},{34,9},{2,13},{6,13},{14,13}},
            /* level 1 (orig lv2, 96 SMS cols) — key at (26,11), door at (92,3) */
            {{2,3},{14,3},{40,3},{2,7},{14,7},{2,11},{40,11},{60,11},{2,15},{40,15}},
            /* level 2 (orig lv3, 80 SMS cols starting at orig col 60) */
            {{74,9},{12,17},{8,7},{10,7},{14,7},{20,7},{24,7},{28,7},{32,7},{36,7}},
        };
        for (i = 0; i < 10; i++) {
            coins[i].tile_x    = coin_pos[lv][i][0];
            coins[i].tile_y    = coin_pos[lv][i][1];
            coins[i].collected = 0;
        }
    }

    /* key position */
    {
        static const unsigned char key_pos[3][2] = {{22,5},{26,11},{14,17}};
        key_item.tile_x    = key_pos[lv][0];
        key_item.tile_y    = key_pos[lv][1];
        key_item.collected = 0;
    }

    /* enemy: orbiting at fixed centre per level */
    {
        static const unsigned char enemy_cx[3] = {168, 160, 152};
        static const unsigned char enemy_cy[3] = { 64,  72,  80};
        enemy.ocx       = enemy_cx[lv];
        enemy.ocy       = enemy_cy[lv];
        enemy.angle    = 0;
        enemy.alive    = 1;
        enemy.exploding= 0;
        enemy.expl_timer = 0;
    }

    hud_update();
    SMS_displayOn();
}

/* ── dave collision helpers ─────────────────────────────────── */

/* Probe n points along an edge — solid check (for ground, left, right) */
static unsigned char edge_solid(signed int x0, signed int y0,
                                signed int dx,  signed int dy,
                                unsigned char n) {
    unsigned char i;
    for (i = 0; i < n; i++) {
        if (tile_solid_at(x0 + (signed int)i * dx,
                          y0 + (signed int)i * dy)) return 1;
    }
    return 0;
}

/* Probe n points — blocks-up check (walls only, not one-way platforms) */
static unsigned char edge_blocks_up(signed int x0, signed int y0,
                                    signed int dx,  signed int dy,
                                    unsigned char n) {
    unsigned char i;
    for (i = 0; i < n; i++) {
        if (tile_blocks_up(x0 + (signed int)i * dx,
                           y0 + (signed int)i * dy)) return 1;
    }
    return 0;
}

/* ── dave update ────────────────────────────────────────────── */

static void dave_update(unsigned int keys) {
    unsigned char can_left, can_right, can_up, on_ground;

    if (!dave.alive) return;

    /* probe edges (Dave is 16x16 pixels) */
    can_left  = !edge_solid(dave.px - 1, dave.py + 1, 0, 4, 4);  /* 4 probes, 4px apart */
    can_right = !edge_solid(dave.px + 16,dave.py + 1, 0, 4, 4);
    can_up    = !edge_blocks_up(dave.px + 1, dave.py - 1, 4, 0, 4);
    on_ground = edge_solid (dave.px + 1, dave.py + 16,4, 0, 4);

    /* horizontal movement */
    if ((keys & PORT_A_KEY_LEFT) && can_left) {
        dave.px -= DAVE_SPEED;
        dave.dir = 0;
        dave.frame = (dave.frame + 1) % 30;
    } else if ((keys & PORT_A_KEY_RIGHT) && can_right) {
        dave.px += DAVE_SPEED;
        dave.dir = 1;
        dave.frame = (dave.frame + 1) % 30;
    }

    /* jump */
    if ((SMS_getKeysPressed() & (PORT_A_KEY_1 | PORT_A_KEY_2)) && on_ground && !dave.jump_left) {
        dave.jump_left = JUMP_FRAMES;
    }

    if (dave.jump_left) {
        if (can_up) {
            dave.py -= DAVE_SPEED;
            dave.jump_left--;
        } else {
            /* Hit ceiling — stop jump immediately, no decrement (avoids 0-- = 255) */
            dave.jump_left = 0;
        }
    } else if (!on_ground) {
        /* gravity */
        if (!edge_solid(dave.px + 1, dave.py + 16 + GRAVITY_SPEED, 4, 0, 4)) {
            dave.py += GRAVITY_SPEED;
        } else {
            /* snap down 1px at a time until bottom edge touches solid */
            {
                unsigned char snap;
                for (snap = 0; snap < 8; snap++) {
                    if (edge_solid(dave.px + 1, dave.py + 16, 4, 0, 4)) break;
                    dave.py++;
                }
            }
        }
    }

    /* shooting */
    if ((keys & PORT_A_KEY_2) && dave.can_shoot && !bullet.active) {
        bullet.px = dave.px + (dave.dir ? 16 : -8);
        bullet.py = dave.py + 8;
        bullet.active = 1;
    }

    /* clamp to screen */
    if (dave.px < 0)         dave.px = 0;
    if (dave.px > (signed int)(LEVEL_SMS_COLS * 8 - 16)) dave.px = (signed int)(LEVEL_SMS_COLS * 8 - 16);
    if (dave.py < 0)         dave.py = 0;
    if (dave.py > MAP_ROWS * TILE_H - 16) dave.py = MAP_ROWS * TILE_H - 16;

    /* collect coins — AABB overlap between Dave (16x16) and collectible (16x16).
     * Collectible TL tile = (tile_x, tile_y), so its pixel rect is
     * [tile_x*8 .. tile_x*8+16) x [tile_y*8 .. tile_y*8+16).
     * Dave world pixel rect = [dave.px .. dave.px+16) x [dave.py .. dave.py+16).
     * AABB overlap: no gap on either axis. */
    {
        unsigned char i;
        for (i = 0; i < 10; i++) {
            signed int cx, cy;
            if (coins[i].collected) continue;
            cx = (signed int)coins[i].tile_x * 8;
            cy = (signed int)coins[i].tile_y * 8;
            if (dave.px + 15 >= cx && dave.px <= cx + 15 &&
                dave.py + 15 >= cy && dave.py <= cy + 15) {
                coins[i].collected = 1;
                tile_clear_at(coins[i].tile_x, coins[i].tile_y);
                score_add(100);
                hud_update();
            }
        }
    }

    /* collect key */
    {
        signed int kx = (signed int)key_item.tile_x * 8;
        signed int ky = (signed int)key_item.tile_y * 8;
        if (!key_collected &&
            dave.px + 15 >= kx && dave.px <= kx + 15 &&
            dave.py + 15 >= ky && dave.py <= ky + 15) {
            key_collected = 1;
            tile_clear_at(key_item.tile_x, key_item.tile_y);
            score_add(500);
            hud_update();
        }
    }

    /* check door (bottom-right area – tile type TILE_DOOR) */
    if (key_collected && (tile_type_at(dave.px + 8, dave.py + 8) & TILE_DOOR)) {
        level_complete = 1;
    }

    /* hazard kill */
    if (tile_type_at(dave.px + 4, dave.py + 4) & TILE_HAZARD) {
        dave.alive = 0;
    }
    if (tile_type_at(dave.px + 12, dave.py + 4) & TILE_HAZARD) {
        dave.alive = 0;
    }
}

/* ── enemy update ───────────────────────────────────────────── */

static void enemy_update(void) {
    if (!enemy.alive) {
        if (enemy.exploding) {
            enemy.expl_timer--;
            if (!enemy.expl_timer) enemy.exploding = 0;
        }
        return;
    }

    enemy.angle = (enemy.angle + 2) & 0xFF;
    enemy.px = enemy.ocx + ((signed int)sin256[enemy.angle] * ENEMY_ORBIT_R / 127);
    enemy.py = enemy.ocy + ((signed int)cos256(enemy.angle) * ENEMY_ORBIT_R / 127);

    /* check collision with dave */
    if (dave.alive) {
        signed int dx = dave.px + 8 - enemy.px;
        signed int dy = dave.py + 8 - enemy.py;
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        if (dx < 12 && dy < 12) {
            dave.alive = 0;
        }
    }
}

/* ── bullet update ──────────────────────────────────────────── */

static void bullet_update(void) {
    if (!bullet.active) return;

    bullet.px += (dave.dir ? BULLET_SPEED : -BULLET_SPEED);

    /* off screen */
    if (bullet.px < 0 || bullet.px > SCREEN_W) {
        bullet.active = 0;
        return;
    }

    /* hit solid tile */
    if (tile_solid_at(bullet.px, bullet.py)) {
        bullet.active = 0;
        return;
    }

    /* hit enemy */
    if (enemy.alive) {
        signed int dx = bullet.px - enemy.px;
        signed int dy = bullet.py - enemy.py;
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        if (dx < 8 && dy < 8) {
            enemy.alive    = 0;
            enemy.exploding= 1;
            enemy.expl_timer = 20;
            bullet.active  = 0;
            score_add(1000);
            hud_update();
        }
    }
}

/* ── sprite rendering ───────────────────────────────────────── */

static void sprites_draw(void) {
    unsigned char dave_tile;

    SMS_initSprites();

    /* Dave: 2x2 sprite. Screen position = world position - camera_x */
    if (dave.alive) {
        signed int dave_screen_x = dave.px - (signed int)camera_x;
        /* Only draw if on screen */
        if (dave_screen_x > -16 && dave_screen_x < 256) {
        unsigned char f = dave.frame / 10;  /* 0, 1, 2 */
        if (dave.jump_left) {
            dave_tile = (dave.dir == 0) ? SPR_DAVE_JUMPL : SPR_DAVE_JUMP;
        } else if (dave.dir == 0) {
            dave_tile = (f == 0) ? SPR_DAVE_L0 :
                        (f == 1) ? SPR_DAVE_L1 : SPR_DAVE_L2;
        } else {
            dave_tile = (f == 0) ? SPR_DAVE_R0 :
                        (f == 1) ? SPR_DAVE_R1 : SPR_DAVE_R2;
        }

        /* top row: two side-by-side 8x8 sprites */
        SMS_addSprite((unsigned char)dave_screen_x, (unsigned char)dave.py,     dave_tile);
        SMS_addSprite((unsigned char)(dave_screen_x + 8),(unsigned char)dave.py, dave_tile + 1);
        /* bottom row */
        SMS_addSprite((unsigned char)dave_screen_x, (unsigned char)(dave.py + 8),dave_tile + 2);
        SMS_addSprite((unsigned char)(dave_screen_x + 8),(unsigned char)(dave.py + 8),dave_tile + 3);
        } /* on-screen check */
    }

    /* Enemy: 2x2 sprite (4 tiles) like Dave */
    if (enemy.alive) {
        signed int esx = enemy.px - (signed int)camera_x;
        unsigned char et = (enemy.angle & 0x10) ? SPR_ENEMY1 : SPR_ENEMY0;
        SMS_addSprite((unsigned char)esx,      (unsigned char)enemy.py,      et);
        SMS_addSprite((unsigned char)(esx + 8),(unsigned char)enemy.py,      et + 1);
        SMS_addSprite((unsigned char)esx,      (unsigned char)(enemy.py + 8),et + 2);
        SMS_addSprite((unsigned char)(esx + 8),(unsigned char)(enemy.py + 8),et + 3);
    } else if (enemy.exploding) {
        unsigned char et = (enemy.expl_timer & 0x04) ? SPR_EXPL0 : SPR_EXPL1;
        SMS_addSprite((unsigned char)enemy.px,      (unsigned char)enemy.py,      et);
        SMS_addSprite((unsigned char)(enemy.px + 8),(unsigned char)enemy.py,      et);
        SMS_addSprite((unsigned char)enemy.px,      (unsigned char)(enemy.py + 8),et);
        SMS_addSprite((unsigned char)(enemy.px + 8),(unsigned char)(enemy.py + 8),et);
    }

    /* Bullet */
    if (bullet.active) {
        SMS_addSprite((unsigned char)(bullet.px - (signed int)camera_x), (unsigned char)bullet.py, SPR_BULLET);
    }

    SMS_copySpritestoSAT();
}

/* ── death / respawn ────────────────────────────────────────── */

static void dave_respawn(void) {
    unsigned char i;
    /* brief pause (approx 60 frames) */
    for (i = 0; i < 60; i++) SMS_waitForVBlank();

    lives--;
    if (lives == 0) {
        game_over = 1;
        return;
    }
    level_init(current_level);
}

/* ── game over / win screens (minimal text) ─────────────────── */

static void show_message(unsigned char tx, unsigned char ty,
                         const unsigned char *str) {
    SMS_setNextTileatXY(tx, ty);
    SMS_print(str);
}

static void game_over_screen(void) {
    unsigned int i;
    /* blank display */
    SMS_VRAMmemsetW(0, 0x0000, 16384);
    show_message(8, 10, (const unsigned char *)"GAME  OVER");
    SMS_displayOn();
    for (i = 0; i < 180u; i++) SMS_waitForVBlank();
}

static void win_screen(void) {
    unsigned int i;
    SMS_VRAMmemsetW(0, 0x0000, 16384);
    show_message(7, 10, (const unsigned char *)"YOU  WIN!");
    SMS_displayOn();
    for (i = 0; i < 180u; i++) SMS_waitForVBlank();
}

/* ── game init ──────────────────────────────────────────────── */

static void game_init(void) {
    lives     = 3;
    score     = 0;
    game_over = 0;

    /* crt0 calls SMS_init() before main(), which sets display OFF.
     * All VRAM/CRAM writes are safe while display is off. */

    /* Clear VRAM */
    SMS_VRAMmemsetW(0, 0x0000, 16384);

    /* Load all tile graphics into VRAM (tiles 0-255, 8192 bytes) */
    SMS_loadTiles(dave_tiles, 0, sizeof(dave_tiles));

    /* Load colour palettes into CRAM */
    SMS_loadBGPalette(dave_bg_palette);
    SMS_loadSpritePalette(dave_spr_palette);
    SMS_setBackdropColor(0);

    /* Text renderer: tile 248 = digit '0', tile 249 = '1', etc. */
    SMS_configureTextRenderer(248 - '0');

    SMS_setSpriteMode(SPRITEMODE_NORMAL);
    SMS_useFirstHalfTilesforSprites(1);  /* our tiles are at VRAM 0x0000, not 0x2000 */
    /* Display is turned on at the end of level_init() */
}

/* ── main ───────────────────────────────────────────────────── */

void main(void) {

    game_init();
    level_init(0);

    while (1) {
        unsigned int keys;

        SMS_waitForVBlank();
        keys = SMS_getKeysStatus();

        /* ── update ── */
        dave_update(keys);
        enemy_update();
        bullet_update();

        /* ── death ── */
        if (!dave.alive) {
            dave_respawn();
            if (game_over) {
                game_over_screen();
                /* restart */
                game_init();
                level_init(0);
            }
            continue;
        }

        /* ── level transition ── */
        if (level_complete) {
            unsigned char next = current_level + 1;
            if (next >= NUM_LEVELS) {
                win_screen();
                game_init();
                level_init(0);
            } else {
                level_init(next);
            }
            continue;
        }

        /* ── camera update ── */
        {
            /* Dave's screen-relative X = world px minus camera */
            signed int dave_screen_x = dave.px - (signed int)camera_x;
            /* Scroll right: Dave past 3/4 screen and level not at right edge */
            if (dave_screen_x > 192 && camera_x + 256 < (unsigned int)(LEVEL_SMS_COLS * 8)) {
                camera_x += 8;
                /* Load new right-edge column into name table ring buffer */
                {
                    unsigned char new_col = (unsigned char)((camera_x / 8 + 31) % LEVEL_SMS_COLS);
                    unsigned char nt_col  = (unsigned char)((camera_x / 8 + 31) % SCREEN_TILE_W);
                    unsigned char r;
                    for (r = 0; r < MAP_ROWS; r++) {
                        unsigned int idx = ((unsigned int)r * MAP_COLS + new_col) * 2;
                        SMS_setTileatXY(nt_col, r, ram_map[idx]);
                    }
                }
            }
            /* Scroll left: Dave past 1/4 screen and not at left edge */
            else if (dave_screen_x < 64 && camera_x >= 8) {
                camera_x -= 8;
                {
                    unsigned char new_col = (unsigned char)((camera_x / 8) % LEVEL_SMS_COLS);
                    unsigned char nt_col  = (unsigned char)((camera_x / 8) % SCREEN_TILE_W);
                    unsigned char r;
                    for (r = 0; r < MAP_ROWS; r++) {
                        unsigned int idx = ((unsigned int)r * MAP_COLS + new_col) * 2;
                        SMS_setTileatXY(nt_col, r, ram_map[idx]);
                    }
                }
            }
            SMS_setBGScrollX((unsigned char)(256 - ((camera_x) & 0xFF)));
        }

        /* ── render ── */
        sprites_draw();
    }
}

SMS_EMBED_SEGA_ROM_HEADER(9999, 0);
SMS_EMBED_SDSC_HEADER_AUTO_DATE(1, 0,
    "DangerousDave-SMS",
    "Dangerous Dave SMS",
    "Port of the Dangerous Dave remake to Sega Master System via devkitSMS");
