// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Kevin Finisterre
#ifndef UI_MARQUEE_H
#define UI_MARQUEE_H
#include <stdint.h>
// One pixel per 45 ms, with 1.2-second rests at both ends.
static int ui_marquee_offset(uint32_t elapsed, int distance)
{
	if (distance <= 0) return 0;
	uint32_t travel = (uint32_t)distance * 45u;
	uint32_t phase = elapsed % (2400u + 2u * travel);
	if (phase < 1200u) return 0;
	phase -= 1200u;
	if (phase < travel) return (int)(phase / 45u);
	phase -= travel;
	if (phase < 1200u) return distance;
	return distance - (int)((phase - 1200u) / 45u);
}
#endif
