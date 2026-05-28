/*
 * dave_sfx.h  –  PSG sound effect stubs for Dangerous Dave SMS port
 *
 * The Sega Master System uses the Texas Instruments SN76489 PSG (3 square-
 * wave channels + 1 noise channel).  devkitSMS bundles PSGlib for driving it.
 *
 * HOW TO ADD SOUND
 * ─────────────────
 * 1. Install PSGlib (included in devkitSMS/PSGlib).
 * 2. Convert VGM/MIDI files to PSGlib format with vgm2psg or similar.
 * 3. Include PSGlib.h and link PSGlib.lib.
 * 4. Replace the stub functions below with real PSG calls, e.g.:
 *
 *      #include "PSGlib.h"
 *      extern const unsigned char sfx_jump[];
 *      void sfx_play_jump(void) { PSGSFXPlay(sfx_jump, SFX_CHANNEL2); }
 *
 * For this placeholder build, all sound functions are no-ops.
 */

#ifndef DAVE_SFX_H
#define DAVE_SFX_H

/* Called when Dave jumps */
static void sfx_play_jump(void)   { /* TODO */ }

/* Called when Dave collects a coin */
static void sfx_play_coin(void)   { /* TODO */ }

/* Called when Dave picks up the key */
static void sfx_play_key(void)    { /* TODO */ }

/* Called when Dave fires the gun */
static void sfx_play_shoot(void)  { /* TODO */ }

/* Called when the enemy explodes */
static void sfx_play_expl(void)   { /* TODO */ }

/* Called when Dave dies */
static void sfx_play_death(void)  { /* TODO */ }

/* Called on level complete */
static void sfx_play_level_end(void) { /* TODO */ }

#endif /* DAVE_SFX_H */
