// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The RadioFoundry Authors
//
// Procedural moan-TX noise animation — dark confetti sampled from cjQUpqgIzb8gELdo.mp4.
// All storage: 32 bytes palette + 4 bytes PRNG state + ~400 bytes code. Zero flash images.
// Call moan_anim_start() once when fox-hunt TX begins, moan_anim_tick() every ~250 ms.
#ifndef RFOUNDRY_MOAN_ANIM_H
#define RFOUNDRY_MOAN_ANIM_H

void moan_anim_start(void);
void moan_anim_tick(void);

#endif /* RFOUNDRY_MOAN_ANIM_H */
