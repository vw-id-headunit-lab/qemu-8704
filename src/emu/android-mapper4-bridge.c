#include <stddef.h>
#include <stdint.h>
typedef struct native_handle { int version,numFds,numInts; int data[]; } native_handle_t;
typedef const native_handle_t *buffer_handle_t;
typedef struct hw_module_t {
 uint32_t tag; uint16_t module_api_version,hal_api_version;
 const char *id,*name,*author; void *methods,*dso; uint64_t reserved[25];
} hw_module_t;
typedef struct gralloc_module_t {
 hw_module_t common;
 int (*registerBuffer)(const struct gralloc_module_t*,buffer_handle_t);
 int (*unregisterBuffer)(const struct gralloc_module_t*,buffer_handle_t);
 int (*lock)(const struct gralloc_module_t*,buffer_handle_t,int,int,int,int,int,void**);
 int (*unlock)(const struct gralloc_module_t*,buffer_handle_t);
} gralloc_module_t;
_Static_assert(sizeof(hw_module_t)==248,"original arm64 hw_module ABI");
_Static_assert(offsetof(gralloc_module_t,lock)==264,"original gralloc0 lock ABI");
extern int mapper_lock(buffer_handle_t,uint64_t,int,int,int,int,void**) __asm__("_Z17mali_gralloc_lockPK13native_handlemiiiiPPv");
extern int mapper_unlock(buffer_handle_t) __asm__("_Z19mali_gralloc_unlockPK13native_handle");
extern int hw_get_module(const char*,const hw_module_t**);
extern int __android_log_print(int,const char*,const char*,...);
static int rejected(const gralloc_module_t *module,buffer_handle_t handle){(void)module;(void)handle;return -38;}
static int lock_buffer(const gralloc_module_t *module,buffer_handle_t handle,int usage,int left,int top,int width,int height,void **pixels){
 (void)module;
 if(!handle||!pixels||left<0||top<0||width<=0||height<=0||left>2147483647-width||top>2147483647-height)return -22;
 *pixels=0;
 int status=mapper_lock(handle,(uint32_t)usage,left,top,width,height,pixels);
 if(status||!*pixels)__android_log_print(6,"MebMapper4","lock status=%d pixels=%p size=%dx%d usage=%x",status,*pixels,width,height,usage);
 return status;
}
static int unlock_buffer(const gralloc_module_t *module,buffer_handle_t handle){
 (void)module;if(!handle)return -22;int status=mapper_unlock(handle);
 if(status)__android_log_print(6,"MebMapper4","unlock status=%d",status);return status;
}
static const gralloc_module_t bridge={
 .common={.tag=0x48574d54,.module_api_version=1,.id="gralloc",.name="SwiftShader to original Mapper4",.author="MEB-EMU"},
 .registerBuffer=rejected,.unregisterBuffer=rejected,.lock=lock_buffer,.unlock=unlock_buffer};
__attribute__((visibility("default"))) int mb_get_module(const char *name,const hw_module_t **module){
 if(!name||!module)return -22;
 const char *id="gralloc";unsigned i=0;while(name[i]&&name[i]==id[i])i++;
 if(!name[i]&&!id[i]){*module=&bridge.common;return 0;}
 return hw_get_module(name,module);
}
