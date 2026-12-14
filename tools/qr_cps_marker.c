/* Publish the ordinary UwU CPS marker only after the QR artwork is drawn. */
#include <stdint.h>
#include "qr-config.h"
typedef uint32_t u32;
#define W(a) (*(volatile u32 *)(a))
void cps_tx(const void *data,u32 n){
 const uint8_t *p=data;static const uint8_t stock[]={6,'D','P','5','7','0','U','V'};
 unsigned same=n==8 && W(STATE_ADDR+4)!=0 && W(STATE_ADDR+8)==IMAGE_HASH;
 for(unsigned i=0;same&&i<8;i++)if(p[i]!=stock[i])same=0;
 if(same){data=(const void*)0x56900;W(0x56908)++;}
 ((void(*)(const void*,u32))CPS_ORIGINAL)(data,n);
}
