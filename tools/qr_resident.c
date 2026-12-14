/* Streaming renderer for the exact repository QR artwork. */
#include <stdint.h>
#include "qr-config.h"
typedef uint32_t u32;typedef uint8_t u8;
#define W(a) (*(volatile u32 *)(a))
#define RECT ((void(*)(u32,u32,u32,u32,u32))RECT_ADDR)
#define POST ((void(*)(u32))POST_ADDR)
typedef struct{const u8 *p;unsigned flags,bits,left,off,n;u32 hash;} stream;
static unsigned take(stream *s){u8 *w=(u8*)0x57000;unsigned v;if(s->left){v=w[(s->n-s->off)&4095];s->left--;}else{if(!s->bits){s->flags=*s->p++;s->bits=8;}unsigned match=s->flags&1;s->flags>>=1;s->bits--;if(match){unsigned t=s->p[0]|(s->p[1]<<8);s->p+=2;s->off=t>>4;s->left=(t&15)+2;v=w[(s->n-s->off)&4095];}else v=*s->p++;}w[s->n++&4095]=v;s->hash=(s->hash^v)*0x01000193;return v;}
static void draw(void){const u8 *p=(const u8*)COMPRESSED_ADDR;u32 h=0x811c9dc5;for(unsigned i=0;i<COMPRESSED_BYTES;i++)h=(h^p[i])*0x01000193;if(h!=COMPRESSED_HASH)return;stream s={p,0,0,0,0,0,0x811c9dc5};uint16_t pal[16];for(unsigned i=0;i<16;i++){unsigned lo=take(&s);pal[i]=lo|(take(&s)<<8);}RECT(0,0,240,40,0);RECT(0,256,240,320,0);RECT(0,40,12,256,0);RECT(228,40,240,256,0);for(unsigned y=0;y<216;y++){unsigned byte=0,start=0,last=16;for(unsigned x=0;x<216;x++){if(!(x&1))byte=take(&s);unsigned g=(byte>>((x&1)*4))&15;if(g!=last){if(x>start)RECT(12+start,40+y,12+x,41+y,pal[last]);start=x;last=g;}}RECT(12+start,40+y,228,41+y,pal[last]);}W(STATE_ADDR+8)=s.hash;W(STATE_ADDR+4)++;}
void poll(void){u32 phase=W(TICK_ADDR)>>10;if(phase==W(STATE_ADDR)||W(DEFCB_ADDR))return;W(STATE_ADDR)=phase;W(DEFCB_ADDR)=(u32)draw;POST(4);}
