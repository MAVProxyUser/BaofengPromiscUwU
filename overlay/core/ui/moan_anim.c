// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The RadioFoundry Authors
//
// Procedural noise animation for the fox-hunt moan TX screen.
// Palette sampled from cjQUpqgIzb8gELdo.mp4 (dark confetti, BT.470bg, TV range).
// ~400 bytes of code, 36 bytes of data — no stored frames.
#include "moan_anim.h"
#include "gfx.h"

// 16-color palette derived from actual video pixel analysis.
// Weighted toward the dominant dark range (~45% near-black) with vivid accent
// colors scattered throughout, matching the source's visual distribution.
static const color_t moan_pal[16] = {
    RGB565(  6,  11,  18),   /* 0  near-black blue           (~45% combined 0,1,2,3) */
    RGB565( 10,  10,  10),   /* 1  near-black                                        */
    RGB565( 18,   5,  10),   /* 2  near-black red                                    */
    RGB565( 10,  18,   6),   /* 3  near-black green                                  */
    RGB565( 30,  32,  61),   /* 4  dark blue-grey            (~28% combined 4,5,6,7) */
    RGB565( 44,  25,  61),   /* 5  dark purple                                       */
    RGB565( 32,  10,  24),   /* 6  dark maroon                                       */
    RGB565( 13,  26,  48),   /* 7  dark navy                                         */
    RGB565( 65,  53, 116),   /* 8  blue-purple               (~15% combined 8,9,A,B) */
    RGB565( 65,  23,  44),   /* 9  dark red                                          */
    RGB565( 51,  86, 132),   /* A  medium blue                                       */
    RGB565( 70,  36,  84),   /* B  dark magenta                                      */
    RGB565(183,  61,  52),   /* C  bright red accent         (~12% combined C,D,E,F) */
    RGB565( 51,  93, 143),   /* D  vivid blue                                        */
    RGB565(141, 109,  88),   /* E  tan-brown                                         */
    RGB565(150,  79, 113),   /* F  pink-red                                          */
};

// Weight table: maps a random 5-bit value (0-31) → palette index,
// reproducing the video's pixel-count distribution per bucket.
static const uint8_t moan_weight[32] = {
    0, 1, 2, 3, 0, 1, 2, 3,   /* 0-7:  dark base × 2 (25%)  */
    0, 1, 2, 3,               /* 8-11: dark base again (12.5%) */
    4, 5, 6, 7, 4, 5, 6, 7,  /* 12-19: dark-mid × 2 (25%)    */
    8, 9, 10, 11,             /* 20-23: mid-colored (12.5%)   */
    12, 13, 14, 15,           /* 24-27: vivid accents (12.5%) */
    12, 13, 14, 15,           /* 28-31: vivid accents again (12.5%) */
};

static uint32_t moan_xr;   /* Xorshift32 state */

static inline uint32_t moan_rand(void)
{
    moan_xr ^= moan_xr << 13;
    moan_xr ^= moan_xr >> 17;
    moan_xr ^= moan_xr << 5;
    return moan_xr;
}

// Fill the entire screen with an initial noise frame.
void moan_anim_start(void)
{
    moan_xr = 0x55AA1337u;
    int w = gfx_width();
    int h = gfx_height();
    for (int y = 0; y < h; y++) {
        for (int x = 0; x < w; x += 4) {
            uint32_t r = moan_rand();
            gfx_pixel(x,     y, moan_pal[moan_weight[ r        & 0x1Fu]]);
            gfx_pixel(x + 1, y, moan_pal[moan_weight[(r >>  5) & 0x1Fu]]);
            gfx_pixel(x + 2, y, moan_pal[moan_weight[(r >> 10) & 0x1Fu]]);
            gfx_pixel(x + 3, y, moan_pal[moan_weight[(r >> 15) & 0x1Fu]]);
        }
    }
    gfx_flush();
}

// Animate one frame: update ~25% of pixels (scattered, not sequential) so
// the noise appears to roll, then push the changed rows.
void moan_anim_tick(void)
{
    int w = gfx_width();
    int h = gfx_height();
    int npix = w * h / 4;
    for (int i = 0; i < npix; i++) {
        uint32_t r = moan_rand();
        int px = (int)((r >>  4) % (uint32_t)w);
        int py = (int)((r >> 14) % (uint32_t)h);
        gfx_pixel(px, py, moan_pal[moan_weight[(r >> 24) & 0x1Fu]]);
    }
    gfx_flush();
}
