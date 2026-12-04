#include <stdint.h>
#include <stdlib.h>
#include <string.h>
static unsigned char *me_bulk_pack(const void *data,uint32_t bytes,uint32_t *size){
 *size=0;if(!data||bytes<65536||(bytes&3))return NULL;
 unsigned char *out=malloc(bytes);if(!out)return NULL;
 const unsigned char *in=data;uint32_t words=bytes/4,at=0,written=0;
 while(at<words){uint32_t value,count=1;memcpy(&value,in+at*4,4);
  while(count<words-at){uint32_t next;memcpy(&next,in+(at+count)*4,4);if(next!=value)break;count++;}
  if(written+8>=bytes){free(out);return NULL;}memcpy(out+written,&count,4);memcpy(out+written+4,&value,4);written+=8;at+=count;
 }
 *size=written;return out;
}
static int me_bulk_unpack(void *output,uint32_t bytes,const void *input,uint32_t encoded){
 if(!bytes||(bytes&3)||!encoded||(encoded&7)||encoded>=bytes)return 0;
 const unsigned char *in=input;unsigned char *out=output;uint32_t at=0;
 for(uint32_t i=0;i<encoded;i+=8){uint32_t count,value;memcpy(&count,in+i,4);memcpy(&value,in+i+4,4);if(!count||count>bytes/4-at)return 0;
  uint32_t block[16];for(unsigned j=0;j<16;j++)block[j]=value;
  while(count>=16){memcpy(out+at*4,block,sizeof(block));at+=16;count-=16;}
  while(count--){memcpy(out+at*4,&value,4);at++;}
 }
 return at==bytes/4;
}
