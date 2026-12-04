from pathlib import Path
import subprocess,sys,tempfile

root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 source=(root/'src/emu/android-softpipe/native-egl.c').read_text()
 def function(name):
  start=source.index('static ',source.index(name)-40);opening=source.index('{',source.index(name,start));depth=1;at=opening+1
  while depth:
   depth+=(source[at]=='{')-(source[at]=='}');at+=1
  return source[start:at]
 body='\n'.join(function(n)for n in ['bytes_per_pixel(','decode_pixel(','encode_pixel(','read_buffer(','write_buffer('])
 fixture=r'''
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
typedef struct {int width,height,stride,format;void *handle;} ANativeWindowBuffer;
static unsigned char memory[8192];static int bulk_rows,locks,unlocks,status;
static void *copy(void *out,const void *in,size_t n){if(n==37*4)bulk_rows++;return memcpy(out,in,n);}
#undef memcpy
#define memcpy copy
static int lock_pixels(ANativeWindowBuffer *b,int write,void **out){(void)b;(void)write;locks++;*out=status?NULL:memory;return status;}
static int map_unlock(void *handle){(void)handle;unlocks++;return status;}
BODY
#include "BULK"
int main(void){
 unsigned char rgba[37*9*4],expected[8192];for(unsigned i=0;i<sizeof(rgba);i++)rgba[i]=(unsigned char)(i*37+11);
 for(int format=1;format<=5;format++)for(int window=0;window<=1;window++){
  ANativeWindowBuffer b={37,9,43,format,(void*)1};int bpp=bytes_per_pixel(format);memset(memory,0xa5,sizeof(memory));memset(expected,0xa5,sizeof(expected));
  for(int y=0;y<9;y++)for(int x=0;x<37;x++)encode_pixel(expected+(y*43+x)*bpp,rgba+((window?8-y:y)*37+x)*4,format);
  assert(write_buffer(&b,rgba,window)==0&&memcmp(memory,expected,sizeof(memory))==0);
  unsigned char *result=read_buffer(&b);assert(result);
  for(int y=0;y<9;y++)for(int x=0;x<37;x++){unsigned char pixel[4];decode_pixel(pixel,expected+(y*43+x)*bpp,format);assert(memcmp(result+(y*37+x)*4,pixel,4)==0);}free(result);
 }
 assert(locks==20&&unlocks==20);status=-13;ANativeWindowBuffer b={37,9,43,1,(void*)1};assert(read_buffer(&b)==NULL&&write_buffer(&b,rgba,0)==-13);assert(unlocks==20);
 unsigned char *raw=malloc(262144),*out=malloc(262145);assert(raw&&out);for(unsigned i=0;i<262144/4;i++){uint32_t value=i<50000?0x22334455u:i;memcpy(raw+i*4,&value,4);}uint32_t size=0;unsigned char *packed=me_bulk_pack(raw,262144,&size);assert(packed&&size<262144&&me_bulk_unpack(out+1,262144,packed,size));assert(memcmp(out+1,raw,262144)==0);uint32_t bad=0;memcpy(packed,&bad,4);assert(!me_bulk_unpack(out+1,262144,packed,size));free(packed);free(out);free(raw);
 if(!bulk_rows){puts("NATIVE_PIXEL_COPY_FAIL RGBA remains per-pixel");return 2;}
 printf("NATIVE_PIXEL_COPY_PASS formats=1..5 stride=preserved flip=exact mapper-errors=preserved bulk=lossless row-copies=%d\n",bulk_rows);return 0;
}
'''.replace('BODY',body).replace('BULK',str(root/'src/emu/gl-forward/native-bulk.h'))
 with tempfile.TemporaryDirectory(prefix='native-pixel-copy-')as folder:
  p=Path(folder);(p/'test.c').write_text(fixture)
  build=subprocess.run(['/usr/bin/clang','-std=c11','-O2','-Wall','-Wextra','-Werror',str(p/'test.c'),'-o',str(p/'test')],capture_output=True,text=True)
  if build.returncode:raise RuntimeError(build.stderr)
  result=subprocess.run([str(p/'test')],capture_output=True,text=True);print(result.stdout,end='');print(result.stderr,end='',file=sys.stderr);raise SystemExit(result.returncode)
except Exception as error:print('NATIVE_PIXEL_COPY_FAIL '+repr(error));raise SystemExit(2)
