// SPDX-License-Identifier: MIT
// Shuffled receive-only sweep. Every usable position appears once per pass.
#ifndef PROMISC_SCAN_H
#define PROMISC_SCAN_H
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
typedef struct { uint32_t rng; uint16_t last; uint8_t seen[(CODEPLUG_ZONE_MAX+7)/8]; } promisc_scan_t;
static uint32_t promisc_random(promisc_scan_t *s) { uint32_t x=s->rng?s->rng:0x9e3779b9u;x^=x<<13;x^=x>>17;x^=x<<5;return s->rng=x; }
static void promisc_scan_begin(promisc_scan_t *s,uint32_t seed,uint16_t current) { memset(s,0,sizeof(*s));s->rng=seed?seed:0x9e3779b9u;s->last=current; }
static int promisc_scan_next(promisc_scan_t *s,uint16_t count,bool (*usable)(uint16_t,void *),void *ctx) {
 if(count>CODEPLUG_ZONE_MAX)count=CODEPLUG_ZONE_MAX;
 for(int pass=0;pass<2;pass++){
  int chosen=-1;uint32_t n=0;
  for(uint16_t i=0;i<count;i++)if(!(s->seen[i/8]&(1u<<(i%8)))&&usable(i,ctx)){
   ++n;if(promisc_random(s)%n==0)chosen=i;
  }
  if(chosen>=0){s->seen[chosen/8]|=(uint8_t)(1u<<(chosen%8));s->last=(uint16_t)chosen;return chosen;}
  memset(s->seen,0,sizeof(s->seen));
 }
 return -1;
}
#endif
