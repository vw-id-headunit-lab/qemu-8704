from pathlib import Path
import json,subprocess,sys,tempfile
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
try:
 source=root/'src/emu/android-mapper4-bridge.c'
 if not source.is_file():raise FileNotFoundError('Original Mapper4 adapter is absent')
 fixture=r'''#include "SOURCE"
#include <assert.h>
#include <stdio.h>
static int calls,unlocks,fallbacks,status;static unsigned char pixels[16];static native_handle_t handle={12,0,0};
int mapper_lock(buffer_handle_t h,uint64_t usage,int left,int top,int width,int height,void **out){
 assert(h==&handle&&usage==0x33&&left==2&&top==3&&width==4&&height==5);
 calls++;*out=status?0:pixels;return status;
}
int mapper_unlock(buffer_handle_t h){assert(h==&handle);unlocks++;return status;}
int hw_get_module(const char *id,const hw_module_t **m){(void)id;(void)m;fallbacks++;return -7;}
int __android_log_print(int priority,const char *tag,const char *fmt,...){(void)priority;(void)tag;(void)fmt;return 0;}
int main(void){
 const hw_module_t *m=0;assert(mb_get_module("gralloc",&m)==0&&m&&m->tag==0x48574d54);const gralloc_module_t *g=(const gralloc_module_t*)m;void *out=0;
 assert(g->lock(g,&handle,0x33,2,3,4,5,&out)==0&&out==pixels&&calls==1);
 ((unsigned char*)out)[0]=0x5a;assert(pixels[0]==0x5a&&g->unlock(g,&handle)==0&&unlocks==1);
 status=-13;assert(g->lock(g,&handle,0x33,2,3,4,5,&out)==-13&&!out&&calls==2);assert(g->unlock(g,&handle)==-13&&unlocks==2);
 assert(g->lock(g,&handle,0x33,2147483647,3,4,5,&out)==-22&&calls==2);
 assert(g->registerBuffer(g,&handle)==-38&&g->unregisterBuffer(g,&handle)==-38);
 assert(mb_get_module("audio",&m)==-7&&fallbacks==1&&mb_get_module(0,&m)==-22);
 puts("MAPPER4_ADAPTER_CONTRACT_PASS original_lock_unlock_args_and_status_forwarded=1 no_pixel_or_allocation_fabrication=1 non_gralloc_uses_original_hw_get_module=1");return 0;
}
'''.replace('SOURCE',str(source))
 with tempfile.TemporaryDirectory(prefix='mapper4-contract-')as temp:
  path=Path(temp);c=path/'test.c';c.write_text(fixture);binary=path/'test';p=subprocess.run(['/usr/bin/clang','-std=c11','-Wall','-Wextra','-Werror',str(c),'-o',str(binary)],capture_output=True,text=True)
  if p.returncode:raise RuntimeError(p.stderr)
  p=subprocess.run([str(binary)],capture_output=True,text=True);print(p.stdout,end='');print(p.stderr,end='',file=sys.stderr)
  if p.returncode:raise RuntimeError('Adapter contract failed: '+str(p.returncode))
 print('NATIVE_ANDROID_MAPPER4_PASS scope=host_contract_only runtime_requires_real_original_Android_buffer');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
