#define _GNU_SOURCE
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <GLES2/gl2ext.h>
#include <system/window.h>
#include <dlfcn.h>
#include <pthread.h>
#include <poll.h>
#include <unistd.h>
#include <sys/mman.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
#include <stddef.h>

#if __SIZEOF_POINTER__ == 8
#define ROOT "/vendor/lib64/egl/meb/"
#define MAPPER "/vendor/lib64/hw/android.hardware.graphics.mapper@4.0-impl.so"
#define LOCK_SYMBOL "_Z17mali_gralloc_lockPK13native_handlemiiiiPPv"
_Static_assert(offsetof(ANativeWindowBuffer,handle)==96,"Android 11 buffer handle ABI64");
#else
#define ROOT "/vendor/lib/egl/meb/"
#define MAPPER "/vendor/lib/hw/android.hardware.graphics.mapper@4.0-impl.so"
#define LOCK_SYMBOL "_Z17mali_gralloc_lockPK13native_handleyiiiiPPv"
_Static_assert(offsetof(ANativeWindowBuffer,handle)==60,"Android 11 buffer handle ABI32");
#endif

static void *eglcore,*glcore,*gl1core,*mapper;
static int (*log_write)(int,const char*,const char*);
static pthread_once_t once=PTHREAD_ONCE_INIT;
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;
static __thread EGLint error=EGL_SUCCESS;
static __thread GLenum glerror=GL_NO_ERROR;
static int (*map_lock)(buffer_handle_t,uint64_t,int,int,int,int,void**);
static int (*map_unlock)(buffer_handle_t);
static const char *cpu_driver(void){
#if defined(__aarch64__)
 long size=sysconf(_SC_PAGESIZE);
 if(size>0){
  void *code=mmap(NULL,(size_t)size,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
  if(code!=MAP_FAILED){int executable=mprotect(code,(size_t)size,PROT_READ|PROT_EXEC)==0;munmap(code,(size_t)size);if(executable)return "llvmpipe";}
 }
#endif
 return "softpipe";
}
static void initialize(void){
 if(access(ROOT "mbforward.so",R_OK)==0){
  eglcore=dlopen(ROOT "mbforward.so",RTLD_NOW|RTLD_LOCAL);glcore=eglcore;
 }else{
  setenv("LIBGL_ALWAYS_SOFTWARE","true",1);setenv("LIBGL_DRIVERS_PATH",ROOT,1);
  eglcore=dlopen(ROOT "mbegl.so",RTLD_NOW|RTLD_LOCAL);
  glcore=dlopen(ROOT "mbgles2.so",RTLD_NOW|RTLD_LOCAL);
  gl1core=dlopen(ROOT "mbgles1.so",RTLD_NOW|RTLD_LOCAL);
 }
 mapper=dlopen(MAPPER,RTLD_NOW|RTLD_LOCAL);
 void *logger=dlopen("liblog.so",RTLD_NOW|RTLD_LOCAL);if(logger)log_write=dlsym(logger,"__android_log_write");
 if(mapper){map_lock=dlsym(mapper,LOCK_SYMBOL);map_unlock=dlsym(mapper,"_Z19mali_gralloc_unlockPK13native_handle");}
}
static void *ef(const char *name){
 pthread_once(&once,initialize);if(!eglcore)return NULL;void *p=dlsym(eglcore,name);
 if(!p){__eglMustCastToProperFunctionPointerType(*get)(const char*)=dlsym(eglcore,"eglGetProcAddress");if(get)p=(void*)get(name);}return p;
}
static void *gf(const char *name){
 pthread_once(&once,initialize);void *p=glcore?dlsym(glcore,name):NULL;
 if(!p&&gl1core)p=dlsym(gl1core,name);
 if(!p&&eglcore){__eglMustCastToProperFunctionPointerType(*get)(const char*)=dlsym(eglcore,"eglGetProcAddress");if(get)p=(void*)get(name);}return p;
}
#define E(ret,name,args,call,failed) ret EGLAPIENTRY name args {ret(*p)args=ef(#name);return p?p call:failed;}
#define G(ret,name,args,call,failed) ret GL_APIENTRY name args {ret(*p)args=gf(#name);return p?p call:failed;}
static EGLBoolean fail(EGLint e){error=e;return EGL_FALSE;}
static int good_buffer(ANativeWindowBuffer *b){
 return b&&b->common.magic==ANDROID_NATIVE_BUFFER_MAGIC&&b->common.version>=offsetof(ANativeWindowBuffer,usage)+sizeof(b->usage)&&b->handle&&b->width>0&&b->height>0&&b->width<=16384&&b->height<=16384&&b->stride>=b->width&&b->stride<=32768&&!(b->usage&(1ULL<<14));
}
static int bytes_per_pixel(int format){switch(format){case 1:case 2:case 5:return 4;case 3:return 3;case 4:return 2;default:return 0;}}
static int lock_pixels(ANativeWindowBuffer *b,int write,void **pixels){
 pthread_once(&once,initialize);if(!good_buffer(b)||!bytes_per_pixel(b->format)||!map_lock||!map_unlock)return -EINVAL;
 *pixels=NULL;int rc=map_lock(b->handle,write?0x30:3,0,0,b->width,b->height,pixels);return rc?rc:(*pixels?0:-EFAULT);
}
static int wait_fence(int fd){
 if(fd<0)return 0;struct pollfd p={.fd=fd,.events=POLLIN};int rc;do rc=poll(&p,1,-1);while(rc<0&&errno==EINTR);int saved=errno;close(fd);return rc>0&&(p.revents&POLLIN)?0:-(saved?saved:EIO);
}
static void decode_pixel(unsigned char *d,const unsigned char *s,int format){
 switch(format){
 case 1:memcpy(d,s,4);break;
 case 2:d[0]=s[0];d[1]=s[1];d[2]=s[2];d[3]=255;break;
 case 3:d[0]=s[0];d[1]=s[1];d[2]=s[2];d[3]=255;break;
 case 4:{uint16_t v;memcpy(&v,s,2);d[0]=((v>>11)&31)*255/31;d[1]=((v>>5)&63)*255/63;d[2]=(v&31)*255/31;d[3]=255;break;}
 case 5:d[0]=s[2];d[1]=s[1];d[2]=s[0];d[3]=s[3];break;
 }
}
static void encode_pixel(unsigned char *d,const unsigned char *s,int format){
 switch(format){
 case 1:memcpy(d,s,4);break;
 case 2:d[0]=s[0];d[1]=s[1];d[2]=s[2];d[3]=255;break;
 case 3:memcpy(d,s,3);break;
 case 4:{uint16_t v=((s[0]>>3)<<11)|((s[1]>>2)<<5)|(s[2]>>3);memcpy(d,&v,2);break;}
 case 5:d[0]=s[2];d[1]=s[1];d[2]=s[0];d[3]=s[3];break;
 }
}
static unsigned char *read_buffer(ANativeWindowBuffer *b){
 void *pixels=NULL;if(lock_pixels(b,0,&pixels))return NULL;
 size_t count=(size_t)b->width*b->height*4;unsigned char *rgba=malloc(count);int bpp=bytes_per_pixel(b->format);
 if(rgba){
  if(b->format==1){for(int y=0;y<b->height;y++)memcpy(rgba+(size_t)y*b->width*4,(unsigned char*)pixels+(size_t)y*b->stride*4,(size_t)b->width*4);}
  else for(int y=0;y<b->height;y++)for(int x=0;x<b->width;x++)decode_pixel(rgba+((size_t)y*b->width+x)*4,(unsigned char*)pixels+((size_t)y*b->stride+x)*bpp,b->format);
 }
 int rc=map_unlock(b->handle);if(rc){free(rgba);return NULL;}return rgba;
}
static int write_buffer(ANativeWindowBuffer *b,const unsigned char *rgba,int window){
 void *pixels=NULL;int rc=lock_pixels(b,1,&pixels);if(rc)return rc;int bpp=bytes_per_pixel(b->format);
 if(b->format==1){for(int y=0;y<b->height;y++)memcpy((unsigned char*)pixels+(size_t)y*b->stride*4,rgba+(size_t)(window?b->height-1-y:y)*b->width*4,(size_t)b->width*4);}
 else for(int y=0;y<b->height;y++)for(int x=0;x<b->width;x++)encode_pixel((unsigned char*)pixels+((size_t)y*b->stride+x)*bpp,rgba+((size_t)(window?b->height-1-y:y)*b->width+x)*4,b->format);
 return map_unlock(b->handle);
}
struct image {ANativeWindowBuffer *buffer;unsigned refs;struct image *next;};
struct surface {EGLSurface core;EGLDisplay display;ANativeWindow *window;int width,height;struct surface *next;EGLConfig config;EGLint colorspace;};
struct binding {EGLContext group;GLuint object;int renderbuffer;struct image *image;struct binding *next;};
struct context {EGLContext core,group;struct context *next;};
struct external_texture {EGLContext group;GLuint object;pid_t pid;struct external_texture *next;};
static struct external_texture *external_textures;
static struct image *images;
static struct surface *surfaces;
static struct binding *bindings;
static struct context *contexts;
static __thread EGLContext current,group;
static __thread EGLSurface draw_surface,read_surface;
static __thread EGLDisplay current_display;
static __thread int current_es3;
static struct image *find_image(EGLImageKHR handle){struct image *p;for(p=images;p;p=p->next)if((EGLImageKHR)p==handle)return p;return NULL;}
static void release_image(struct image *p){
 if(!p||--p->refs)return;struct image **at=&images;while(*at&&*at!=p)at=&(*at)->next;if(*at)*at=p->next;p->buffer->common.decRef(&p->buffer->common);free(p);
}
static struct surface *find_surface(EGLSurface handle){struct surface *p;for(p=surfaces;p;p=p->next)if((EGLSurface)p==handle||p->core==handle)return p;return NULL;}
static EGLSurface core_surface(EGLSurface handle){
 pthread_mutex_lock(&mutex);struct surface *s=find_surface(handle);EGLSurface core=s?s->core:handle;pthread_mutex_unlock(&mutex);return core;
}
static int resize_surface(struct surface *s,int width,int height){
 if(width<=0||height<=0||width>16384||height>16384)return -EINVAL;
 if(width==s->width&&height==s->height)return 0;
 EGLSurface(*create)(EGLDisplay,EGLConfig,const EGLint*)=ef("eglCreatePbufferSurface");EGLBoolean(*destroy)(EGLDisplay,EGLSurface)=ef("eglDestroySurface");EGLBoolean(*make)(EGLDisplay,EGLSurface,EGLSurface,EGLContext)=ef("eglMakeCurrent");if(!create||!destroy||!make)return -ENOSYS;
 EGLint attrs[]={EGL_WIDTH,width,EGL_HEIGHT,height,EGL_GL_COLORSPACE_KHR,s->colorspace,EGL_NONE};EGLSurface next=create(s->display,s->config,attrs);if(next==EGL_NO_SURFACE)return -ENOMEM;
 struct surface *draw=find_surface(draw_surface),*read=find_surface(read_surface);
 if(current&&(draw==s||read==s)){EGLSurface d=draw==s?next:core_surface(draw_surface),r=read==s?next:core_surface(read_surface);if(!make(current_display,d,r,current)){destroy(s->display,next);return -EIO;}}
 EGLSurface old=s->core;s->core=next;s->width=width;s->height=height;destroy(s->display,old);return 0;
}
static void native_message(const char *message){if(log_write)log_write(6,"MebNativeEGL",message);else fprintf(stderr,"MebNativeEGL %s\n",message);}
static EGLBoolean swap_error(const char *stage,int rc,struct surface *s,ANativeWindowBuffer *b,EGLint code){
 char message[256];snprintf(message,sizeof(message),"swap stage=%s rc=%d surface=%dx%d buffer=%dx%d stride=%d format=%d usage=%llx",stage,rc,s->width,s->height,b?b->width:0,b?b->height:0,b?b->stride:0,b?b->format:0,b?(unsigned long long)b->usage:0);native_message(message);return fail(code);
}
static struct image *object_image(GLuint object,int renderbuffer){for(struct binding *p=bindings;p;p=p->next)if(p->group==group&&p->object==object&&p->renderbuffer==renderbuffer)return p->image;return NULL;}
static void bind_image(GLuint object,int renderbuffer,struct image *image){
 struct binding **at=&bindings;while(*at&&!((*at)->group==group&&(*at)->object==object&&(*at)->renderbuffer==renderbuffer))at=&(*at)->next;
 if(*at){struct binding *old=*at;*at=old->next;release_image(old->image);free(old);}
 if(image){struct binding *p=calloc(1,sizeof(*p));if(!p)return;p->group=group;p->object=object;p->renderbuffer=renderbuffer;p->image=image;p->next=bindings;bindings=p;image->refs++;}
}
EGLint EGLAPIENTRY eglGetError(void){EGLint e=error;error=EGL_SUCCESS;if(e!=EGL_SUCCESS)return e;EGLint(*p)(void)=ef("eglGetError");return p?p():EGL_NOT_INITIALIZED;}
EGLDisplay EGLAPIENTRY eglGetDisplay(EGLNativeDisplayType native){
 (void)native;EGLDisplay(*p)(EGLenum,void*,const EGLint*)=ef("eglGetPlatformDisplayEXT");if(p)return p(EGL_PLATFORM_SURFACELESS_MESA,NULL,NULL);
 EGLDisplay(*q)(EGLNativeDisplayType)=ef("eglGetDisplay");return q?q(EGL_DEFAULT_DISPLAY):EGL_NO_DISPLAY;
}
EGLBoolean EGLAPIENTRY eglInitialize(EGLDisplay d,EGLint *major,EGLint *minor){
 EGLBoolean(*p)(EGLDisplay,EGLint*,EGLint*)=ef("eglInitialize");if(!p)return fail(EGL_NOT_INITIALIZED);
 const char *(*backend)(void)=eglcore?dlsym(eglcore,"meb_android_graphics_backend"):NULL;
 const char *driver=backend?backend():cpu_driver();if(!backend)setenv("GALLIUM_DRIVER",driver,1);if(log_write)log_write(4,"MEBNativeEGL",driver);
 return p(d,major,minor);
}
E(EGLBoolean,eglTerminate,(EGLDisplay d),(d),fail(EGL_NOT_INITIALIZED))
E(EGLBoolean,eglGetConfigs,(EGLDisplay d,EGLConfig *c,EGLint size,EGLint *count),(d,c,size,count),fail(EGL_NOT_INITIALIZED))
EGLBoolean EGLAPIENTRY eglChooseConfig(EGLDisplay d,const EGLint *attrs,EGLConfig *c,EGLint size,EGLint *count){
 EGLint copy[256];int at=0,has_surface_type=0;EGLint recordable=EGL_DONT_CARE;
 if(attrs){for(int i=0;attrs[i]!=EGL_NONE;i+=2){if(at>250)return fail(EGL_BAD_ATTRIBUTE);int k=attrs[i],v=attrs[i+1];if(k==EGL_RECORDABLE_ANDROID){if(v!=EGL_TRUE&&v!=EGL_FALSE&&v!=EGL_DONT_CARE)return fail(EGL_BAD_ATTRIBUTE);recordable=v;continue;}if(k==EGL_NATIVE_VISUAL_ID||k==EGL_NATIVE_VISUAL_TYPE)continue;if(k==EGL_SURFACE_TYPE){has_surface_type=1;if(v!=EGL_DONT_CARE&&(v&EGL_WINDOW_BIT))v=(v&~EGL_WINDOW_BIT)|EGL_PBUFFER_BIT;}copy[at++]=k;copy[at++]=v;}}if(!has_surface_type){copy[at++]=EGL_SURFACE_TYPE;copy[at++]=EGL_PBUFFER_BIT;}copy[at]=EGL_NONE;
 EGLBoolean(*p)(EGLDisplay,const EGLint*,EGLConfig*,EGLint,EGLint*)=ef("eglChooseConfig");if(!p)return fail(EGL_NOT_INITIALIZED);if(recordable==EGL_TRUE){if(c&&size<0)return fail(EGL_BAD_PARAMETER);EGLBoolean result=p(d,copy,NULL,0,count);if(result)*count=0;return result;}return p(d,copy,c,size,count);
}
EGLBoolean EGLAPIENTRY eglGetConfigAttrib(EGLDisplay d,EGLConfig c,EGLint attr,EGLint *value){
 EGLBoolean(*p)(EGLDisplay,EGLConfig,EGLint,EGLint*)=ef("eglGetConfigAttrib");if(!p||!value)return fail(EGL_BAD_PARAMETER);
 if(attr==EGL_RECORDABLE_ANDROID){EGLint id;if(!p(d,c,EGL_CONFIG_ID,&id))return EGL_FALSE;*value=EGL_FALSE;return EGL_TRUE;}
 if(attr==EGL_NATIVE_VISUAL_ID){EGLint red,green,blue,alpha;if(!p(d,c,EGL_RED_SIZE,&red)||!p(d,c,EGL_GREEN_SIZE,&green)||!p(d,c,EGL_BLUE_SIZE,&blue)||!p(d,c,EGL_ALPHA_SIZE,&alpha))return EGL_FALSE;*value=red==5&&green==6&&blue==5?4:(alpha?1:2);return EGL_TRUE;}
 if(!p(d,c,attr,value))return EGL_FALSE;if(attr==EGL_SURFACE_TYPE&&(*value&EGL_PBUFFER_BIT))*value|=EGL_WINDOW_BIT;return EGL_TRUE;
}
EGLContext EGLAPIENTRY eglCreateContext(EGLDisplay d,EGLConfig c,EGLContext share,const EGLint *attrs){
 EGLContext(*p)(EGLDisplay,EGLConfig,EGLContext,const EGLint*)=ef("eglCreateContext");if(!p){fail(EGL_NOT_INITIALIZED);return EGL_NO_CONTEXT;}EGLContext result=p(d,c,share,attrs);if(!result)return result;
 struct context *ctx=calloc(1,sizeof(*ctx));if(!ctx){EGLBoolean(*destroy)(EGLDisplay,EGLContext)=ef("eglDestroyContext");destroy(d,result);fail(EGL_BAD_ALLOC);return EGL_NO_CONTEXT;}
 ctx->core=result;ctx->group=result;pthread_mutex_lock(&mutex);for(struct context *q=contexts;q;q=q->next)if(q->core==share){ctx->group=q->group;break;}ctx->next=contexts;contexts=ctx;pthread_mutex_unlock(&mutex);return result;
}
EGLBoolean EGLAPIENTRY eglDestroyContext(EGLDisplay d,EGLContext c){
 EGLBoolean(*p)(EGLDisplay,EGLContext)=ef("eglDestroyContext");if(!p||!p(d,c))return EGL_FALSE;pthread_mutex_lock(&mutex);struct context **at=&contexts;while(*at&&(*at)->core!=c)at=&(*at)->next;if(*at){struct context *old=*at;*at=old->next;free(old);}pthread_mutex_unlock(&mutex);return EGL_TRUE;
}
EGLBoolean EGLAPIENTRY eglMakeCurrent(EGLDisplay d,EGLSurface draw,EGLSurface read,EGLContext ctx){
 EGLBoolean(*p)(EGLDisplay,EGLSurface,EGLSurface,EGLContext)=ef("eglMakeCurrent");if(!p||!p(d,core_surface(draw),core_surface(read),ctx))return EGL_FALSE;current=ctx;current_display=d;draw_surface=draw;read_surface=read;group=ctx;current_es3=0;if(ctx){const GLubyte*(*version)(GLenum)=gf("glGetString");const char *v=version?(const char*)version(GL_VERSION):NULL;current_es3=v&&!strncmp(v,"OpenGL ES ",10)&&atoi(v+10)>=3;}pthread_mutex_lock(&mutex);for(struct context *q=contexts;q;q=q->next)if(q->core==ctx){group=q->group;break;}pthread_mutex_unlock(&mutex);return EGL_TRUE;
}
E(EGLSurface,eglCreatePbufferSurface,(EGLDisplay d,EGLConfig c,const EGLint *attrs),(d,c,attrs),EGL_NO_SURFACE)
EGLSurface EGLAPIENTRY eglCreateWindowSurface(EGLDisplay d,EGLConfig c,EGLNativeWindowType native,const EGLint *attrs){
 ANativeWindow *w=(ANativeWindow*)native;
 EGLint color=EGL_GL_COLORSPACE_LINEAR_KHR;
 if(attrs)for(int i=0;attrs[i]!=EGL_NONE;i+=2){
  if(i>60){fail(EGL_BAD_ATTRIBUTE);return EGL_NO_SURFACE;}
  if(attrs[i]==EGL_GL_COLORSPACE_KHR)color=attrs[i+1];
  else if(attrs[i]==EGL_RENDER_BUFFER&&attrs[i+1]==EGL_BACK_BUFFER){}
  else if(attrs[i]==EGL_PROTECTED_CONTENT_EXT&&attrs[i+1]==EGL_FALSE){}
  else{fail(EGL_BAD_ATTRIBUTE);return EGL_NO_SURFACE;}
 }
 if(!w||w->common.magic!=ANDROID_NATIVE_WINDOW_MAGIC||!w->perform||!w->dequeueBuffer||!w->queueBuffer||!w->cancelBuffer){fail(EGL_BAD_NATIVE_WINDOW);return EGL_NO_SURFACE;}
 int width=0,height=0,format=0;if(w->query(w,NATIVE_WINDOW_WIDTH,&width)||w->query(w,NATIVE_WINDOW_HEIGHT,&height)||width<=0||height<=0){fail(EGL_BAD_NATIVE_WINDOW);return EGL_NO_SURFACE;}
 EGLint chosen;if(!eglGetConfigAttrib(d,c,EGL_NATIVE_VISUAL_ID,&chosen)){return EGL_NO_SURFACE;}
 w->common.incRef(&w->common);
 if(w->perform(w,NATIVE_WINDOW_SET_USAGE,0x33)||w->perform(w,NATIVE_WINDOW_SET_BUFFERS_FORMAT,chosen)||w->query(w,NATIVE_WINDOW_FORMAT,&format)||!bytes_per_pixel(format))goto failed;
 EGLint attributes[]={EGL_WIDTH,width,EGL_HEIGHT,height,EGL_GL_COLORSPACE_KHR,color,EGL_NONE};EGLSurface core=eglCreatePbufferSurface(d,c,attributes);if(core==EGL_NO_SURFACE)goto failed;
 struct surface *s=calloc(1,sizeof(*s));if(!s){EGLBoolean(*destroy)(EGLDisplay,EGLSurface)=ef("eglDestroySurface");destroy(d,core);goto failed;}
 s->core=core;s->display=d;s->window=w;s->width=width;s->height=height;s->config=c;s->colorspace=color;pthread_mutex_lock(&mutex);s->next=surfaces;surfaces=s;pthread_mutex_unlock(&mutex);return (EGLSurface)s;
 failed:w->common.decRef(&w->common);fail(EGL_BAD_ALLOC);return EGL_NO_SURFACE;
}
EGLBoolean EGLAPIENTRY eglDestroySurface(EGLDisplay d,EGLSurface handle){
 EGLBoolean(*p)(EGLDisplay,EGLSurface)=ef("eglDestroySurface");if(!p||!p(d,core_surface(handle)))return EGL_FALSE;pthread_mutex_lock(&mutex);struct surface **at=&surfaces;while(*at&&(EGLSurface)*at!=handle&&(*at)->core!=handle)at=&(*at)->next;struct surface *old=*at;if(old)*at=old->next;pthread_mutex_unlock(&mutex);
 if(old){old->window->common.decRef(&old->window->common);free(old);}return EGL_TRUE;
}
struct pixel_transfer {GLint alignment,row_length,skip_rows,skip_pixels,buffer;};
static int begin_transfer(struct pixel_transfer *state,int unpack){
 void(*get)(GLenum,GLint*)=gf("glGetIntegerv");void(*store)(GLenum,GLint)=gf("glPixelStorei");void(*bind)(GLenum,GLuint)=gf("glBindBuffer");if(!get||!store||(current_es3&&!bind))return -ENOSYS;
 GLenum names[5]={unpack?GL_UNPACK_ALIGNMENT:GL_PACK_ALIGNMENT,unpack?GL_UNPACK_ROW_LENGTH:GL_PACK_ROW_LENGTH,unpack?GL_UNPACK_SKIP_ROWS:GL_PACK_SKIP_ROWS,unpack?GL_UNPACK_SKIP_PIXELS:GL_PACK_SKIP_PIXELS,unpack?GL_PIXEL_UNPACK_BUFFER_BINDING:GL_PIXEL_PACK_BUFFER_BINDING};GLint values[5]={0};
 int(*batch)(unsigned,const GLenum*,GLint*)=gf("meb_gl_get_integers");unsigned count=current_es3?5:1;
 if(batch&&batch(count,names,values)){state->alignment=values[0];if(current_es3){state->row_length=values[1];state->skip_rows=values[2];state->skip_pixels=values[3];state->buffer=values[4];}}
 else{get(names[0],&state->alignment);if(current_es3){get(names[1],&state->row_length);get(names[2],&state->skip_rows);get(names[3],&state->skip_pixels);get(names[4],&state->buffer);}}
 store(names[0],1);
 if(current_es3){bind(unpack?GL_PIXEL_UNPACK_BUFFER:GL_PIXEL_PACK_BUFFER,0);store(names[1],0);store(names[2],0);store(names[3],0);}
 return 0;
}
static void end_transfer(const struct pixel_transfer *state,int unpack){
 void(*store)(GLenum,GLint)=gf("glPixelStorei");void(*bind)(GLenum,GLuint)=gf("glBindBuffer");
 if(current_es3){store(unpack?GL_UNPACK_ROW_LENGTH:GL_PACK_ROW_LENGTH,state->row_length);store(unpack?GL_UNPACK_SKIP_ROWS:GL_PACK_SKIP_ROWS,state->skip_rows);store(unpack?GL_UNPACK_SKIP_PIXELS:GL_PACK_SKIP_PIXELS,state->skip_pixels);bind(unpack?GL_PIXEL_UNPACK_BUFFER:GL_PIXEL_PACK_BUFFER,(GLuint)state->buffer);}
 store(unpack?GL_UNPACK_ALIGNMENT:GL_PACK_ALIGNMENT,state->alignment);
}
static int copy_framebuffer(ANativeWindowBuffer *b,GLuint framebuffer,int window){
 if(!good_buffer(b)||!bytes_per_pixel(b->format))return -EINVAL;
 void(*finish)(void)=gf("glFinish");void(*get)(GLenum,GLint*)=gf("glGetIntegerv");void(*bind)(GLenum,GLuint)=gf("glBindFramebuffer");void(*select)(GLenum)=gf("glReadBuffer");void(*read)(GLint,GLint,GLsizei,GLsizei,GLenum,GLenum,void*)=gf("glReadPixels");if(!finish||!get||!bind||!read||(current_es3&&!select))return -ENOSYS;
 int(*owned)(GLint,GLint,GLsizei,GLsizei,GLenum,GLenum,void*,unsigned,unsigned)=gf("meb_gl_read_pixels_to_buffer");int direct=owned&&b->format==1&&b->width<=2048&&b->height<=2048;
 size_t size=(size_t)b->width*b->height*4;unsigned char *rgba=direct?NULL:malloc(size);if(!direct&&!rgba)return -ENOMEM;
 struct pixel_transfer state;int rc=begin_transfer(&state,0);if(rc){free(rgba);return rc;}
 GLint original=0,selection=0;GLenum target=current_es3?GL_READ_FRAMEBUFFER:GL_FRAMEBUFFER;get(current_es3?GL_READ_FRAMEBUFFER_BINDING:GL_FRAMEBUFFER_BINDING,&original);bind(target,framebuffer);
 if(current_es3){get(GL_READ_BUFFER,&selection);select(framebuffer?GL_COLOR_ATTACHMENT0:GL_BACK);}
 finish();
 if(direct){void *pixels=NULL;rc=lock_pixels(b,1,&pixels);if(!rc){int copied=owned(0,0,b->width,b->height,GL_RGBA,GL_UNSIGNED_BYTE,pixels,(unsigned)b->stride*4,(unsigned)(window!=0));int unlocked=map_unlock(b->handle);rc=copied?-copied:unlocked;}}
 else read(0,0,b->width,b->height,GL_RGBA,GL_UNSIGNED_BYTE,rgba);
 if(current_es3)select((GLenum)selection);bind(target,(GLuint)original);end_transfer(&state,0);if(!direct)rc=write_buffer(b,rgba,window);free(rgba);return rc;
}
static int copy_window_framebuffer(struct surface *s,ANativeWindowBuffer *b){
 EGLSurface draw=core_surface(draw_surface),read=core_surface(read_surface);EGLBoolean(*make)(EGLDisplay,EGLSurface,EGLSurface,EGLContext)=ef("eglMakeCurrent");int changed=draw!=read;if(changed&&(!make||!make(s->display,draw,draw,current)))return -EIO;
 int rc=copy_framebuffer(b,0,1);if(changed&&!make(s->display,draw,read,current))return -EIO;return rc;
}
static int commit_target(void){
 pthread_mutex_lock(&mutex);int have_images=images!=NULL;pthread_mutex_unlock(&mutex);if(!have_images)return 0;
 void(*get)(GLenum,GLint*)=gf("glGetIntegerv");void(*attachment)(GLenum,GLenum,GLenum,GLint*)=gf("glGetFramebufferAttachmentParameteriv");if(!get||!attachment||!current)return 0;
 GLint fb=0,type=0,object=0;get(GL_FRAMEBUFFER_BINDING,&fb);if(!fb)return 0;
 attachment(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_FRAMEBUFFER_ATTACHMENT_OBJECT_TYPE,&type);attachment(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_FRAMEBUFFER_ATTACHMENT_OBJECT_NAME,&object);
 pthread_mutex_lock(&mutex);struct image *image=object_image((GLuint)object,type==GL_RENDERBUFFER);if(image)image->refs++;pthread_mutex_unlock(&mutex);if(!image)return 0;
 int rc=copy_framebuffer(image->buffer,(GLuint)fb,0);pthread_mutex_lock(&mutex);release_image(image);pthread_mutex_unlock(&mutex);return rc;
}
EGLBoolean EGLAPIENTRY eglSwapBuffers(EGLDisplay d,EGLSurface handle){
 pthread_mutex_lock(&mutex);struct surface *s=find_surface(handle);pthread_mutex_unlock(&mutex);
 if(!s){EGLBoolean(*p)(EGLDisplay,EGLSurface)=ef("eglSwapBuffers");return p?p(d,handle):fail(EGL_BAD_SURFACE);}
 if(draw_surface!=handle)return fail(EGL_BAD_CURRENT_SURFACE);
 ANativeWindowBuffer *b=NULL;int fence=-1;int rc=s->window->dequeueBuffer(s->window,&b,&fence);if(rc)return swap_error("dequeue",rc,s,NULL,EGL_BAD_NATIVE_WINDOW);
 const char *stage="fence";rc=wait_fence(fence);if(!rc){stage="buffer";if(!good_buffer(b))rc=-EINVAL;}if(!rc){stage="copy";rc=copy_window_framebuffer(s,b);}if(!rc){stage="resize";rc=resize_surface(s,b->width,b->height);}
 if(rc){s->window->cancelBuffer(s->window,b,-1);return swap_error(stage,rc,s,b,EGL_BAD_ACCESS);}
 rc=s->window->queueBuffer(s->window,b,-1);return rc?swap_error("queue",rc,s,b,EGL_BAD_NATIVE_WINDOW):EGL_TRUE;
}
EGLBoolean EGLAPIENTRY eglSetDamageRegionKHR(EGLDisplay d,EGLSurface handle,EGLint *rects,EGLint count){
 if(count<0||(count>0&&!rects))return fail(EGL_BAD_PARAMETER);
 pthread_mutex_lock(&mutex);struct surface *s=find_surface(handle);pthread_mutex_unlock(&mutex);if(s)return draw_surface==handle&&current?EGL_TRUE:fail(EGL_BAD_MATCH);
 EGLBoolean(*p)(EGLDisplay,EGLSurface,EGLint*,EGLint)=ef("eglSetDamageRegionKHR");return p?p(d,handle,rects,count):fail(EGL_BAD_SURFACE);
}
EGLBoolean EGLAPIENTRY eglSwapBuffersWithDamageKHR(EGLDisplay d,EGLSurface handle,EGLint *rects,EGLint count){
 if(count<0||(count>0&&!rects))return fail(EGL_BAD_PARAMETER);
 return eglSwapBuffers(d,handle);
}
EGLBoolean EGLAPIENTRY eglSwapBuffersWithDamageEXT(EGLDisplay d,EGLSurface handle,EGLint *rects,EGLint count){
 return eglSwapBuffersWithDamageKHR(d,handle,rects,count);
}
EGLBoolean EGLAPIENTRY eglSwapInterval(EGLDisplay d,EGLint interval){
 pthread_mutex_lock(&mutex);struct surface *s=find_surface(draw_surface);pthread_mutex_unlock(&mutex);
 if(s)return s->window->setSwapInterval(s->window,interval)?fail(EGL_BAD_PARAMETER):EGL_TRUE;
 EGLBoolean(*p)(EGLDisplay,EGLint)=ef("eglSwapInterval");return p?p(d,interval):fail(EGL_BAD_DISPLAY);
}
EGLImageKHR EGLAPIENTRY eglCreateImageKHR(EGLDisplay d,EGLContext context,EGLenum target,EGLClientBuffer buffer,const EGLint *attrs){
 if(target!=EGL_NATIVE_BUFFER_ANDROID){PFNEGLCREATEIMAGEKHRPROC p=ef("eglCreateImageKHR");return p?p(d,context,target,buffer,attrs):EGL_NO_IMAGE_KHR;}
 if(context!=EGL_NO_CONTEXT){fail(EGL_BAD_CONTEXT);return EGL_NO_IMAGE_KHR;}
 ANativeWindowBuffer *b=(ANativeWindowBuffer*)buffer;if(!good_buffer(b)||!bytes_per_pixel(b->format)||!b->common.incRef||!b->common.decRef){fail(EGL_BAD_PARAMETER);return EGL_NO_IMAGE_KHR;}
 struct image *image=calloc(1,sizeof(*image));if(!image){fail(EGL_BAD_ALLOC);return EGL_NO_IMAGE_KHR;}image->buffer=b;image->refs=1;b->common.incRef(&b->common);pthread_mutex_lock(&mutex);image->next=images;images=image;pthread_mutex_unlock(&mutex);return (EGLImageKHR)image;
}
EGLBoolean EGLAPIENTRY eglDestroyImageKHR(EGLDisplay d,EGLImageKHR handle){
 pthread_mutex_lock(&mutex);struct image *image=find_image(handle);if(image)release_image(image);pthread_mutex_unlock(&mutex);if(image)return EGL_TRUE;
 PFNEGLDESTROYIMAGEKHRPROC p=ef("eglDestroyImageKHR");return p?p(d,handle):fail(EGL_BAD_PARAMETER);
}
static GLenum texture_target(GLenum target){return target==GL_TEXTURE_EXTERNAL_OES?GL_TEXTURE_2D:target;}
void GL_APIENTRY glBindTexture(GLenum target,GLuint object){
 void(*p)(GLenum,GLuint)=gf("glBindTexture");if(!p)return;p(texture_target(target),object);
 if(target!=GL_TEXTURE_EXTERNAL_OES||!object||!current)return;
 int initialize=0;pthread_mutex_lock(&mutex);struct external_texture *e=external_textures;
 while(e&&(e->group!=group||e->object!=object||e->pid!=getpid()))e=e->next;
 if(!e){e=calloc(1,sizeof(*e));if(e){e->group=group;e->object=object;e->pid=getpid();e->next=external_textures;external_textures=e;initialize=1;}else glerror=GL_OUT_OF_MEMORY;}
 pthread_mutex_unlock(&mutex);
 if(initialize){void(*set)(GLenum,GLenum,GLint)=gf("glTexParameteri");if(set){set(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);set(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);set(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);}}
}
void GL_APIENTRY glTexParameteri(GLenum target,GLenum pname,GLint value){void(*p)(GLenum,GLenum,GLint)=gf("glTexParameteri");if(p)p(texture_target(target),pname,value);}
void GL_APIENTRY glTexParameterf(GLenum target,GLenum pname,GLfloat value){void(*p)(GLenum,GLenum,GLfloat)=gf("glTexParameterf");if(p)p(texture_target(target),pname,value);}
static GLint native_extension_count(void){const char *p=(const char*)glGetString(GL_EXTENSIONS);GLint n=0;while(p&&*p){while(*p==' ')p++;if(!*p)break;n++;p=strchr(p,' ');}return n;}
void GL_APIENTRY glGetIntegerv(GLenum name,GLint *value){if(name==GL_NUM_EXTENSIONS){if(value)*value=native_extension_count();return;}void(*p)(GLenum,GLint*)=gf("glGetIntegerv");if(p)p(name==GL_TEXTURE_BINDING_EXTERNAL_OES?GL_TEXTURE_BINDING_2D:name,value);}
void GL_APIENTRY glEGLImageTargetTexture2DOES(GLenum target,GLeglImageOES handle){
 pthread_mutex_lock(&mutex);struct image *image=find_image((EGLImageKHR)handle);if(image)image->refs++;pthread_mutex_unlock(&mutex);
 if(!image){void(*p)(GLenum,GLeglImageOES)=gf("glEGLImageTargetTexture2DOES");if(p)p(target,handle);return;}
 if(target!=GL_TEXTURE_2D&&target!=GL_TEXTURE_EXTERNAL_OES){glerror=GL_INVALID_ENUM;pthread_mutex_lock(&mutex);release_image(image);pthread_mutex_unlock(&mutex);return;}
 GLint texture=0;void(*get)(GLenum,GLint*)=gf("glGetIntegerv");void(*store)(GLenum,GLint)=gf("glPixelStorei");void(*upload)(GLenum,GLint,GLint,GLsizei,GLsizei,GLint,GLenum,GLenum,const void*)=gf("glTexImage2D");
 int direct=0;int(*owned)(GLenum,GLsizei,GLsizei,const void*,GLuint)=gf("meb_gl_tex_image_from_buffer");
 if(owned&&get&&store&&upload&&good_buffer(image->buffer)&&image->buffer->format==1&&image->buffer->width<=2048&&image->buffer->height<=2048){
  void *pixels=NULL;if(!lock_pixels(image->buffer,0,&pixels)){
   struct pixel_transfer state;get(GL_TEXTURE_BINDING_2D,&texture);int rc=begin_transfer(&state,1);
   if(!rc){rc=owned(texture_target(target),image->buffer->width,image->buffer->height,pixels,(GLuint)image->buffer->stride*4);end_transfer(&state,1);}
   int unlocked=map_unlock(image->buffer->handle);direct=1;
   if(rc||unlocked)glerror=GL_INVALID_OPERATION;else{pthread_mutex_lock(&mutex);bind_image((GLuint)texture,0,image);pthread_mutex_unlock(&mutex);}
  }
 }
 if(!direct){
  unsigned char *rgba=read_buffer(image->buffer);int write_only=(image->buffer->usage&0x30)&&!(image->buffer->usage&0xf);
  if((rgba||write_only)&&get&&store&&upload){struct pixel_transfer state;get(GL_TEXTURE_BINDING_2D,&texture);if(!begin_transfer(&state,1)){upload(texture_target(target),0,GL_RGBA,image->buffer->width,image->buffer->height,0,GL_RGBA,GL_UNSIGNED_BYTE,rgba);end_transfer(&state,1);pthread_mutex_lock(&mutex);bind_image((GLuint)texture,0,image);pthread_mutex_unlock(&mutex);}else glerror=GL_INVALID_OPERATION;}else glerror=GL_INVALID_OPERATION;free(rgba);
 }
 pthread_mutex_lock(&mutex);release_image(image);pthread_mutex_unlock(&mutex);
}
void GL_APIENTRY glEGLImageTargetRenderbufferStorageOES(GLenum target,GLeglImageOES handle){
 pthread_mutex_lock(&mutex);struct image *image=find_image((EGLImageKHR)handle);if(image)image->refs++;pthread_mutex_unlock(&mutex);
 if(!image){void(*p)(GLenum,GLeglImageOES)=gf("glEGLImageTargetRenderbufferStorageOES");if(p)p(target,handle);return;}
 GLint object=0;void(*get)(GLenum,GLint*)=gf("glGetIntegerv");void(*storage)(GLenum,GLenum,GLsizei,GLsizei)=gf("glRenderbufferStorage");
 if(get&&storage){get(GL_RENDERBUFFER_BINDING,&object);storage(target,GL_RGBA8,image->buffer->width,image->buffer->height);pthread_mutex_lock(&mutex);bind_image((GLuint)object,1,image);pthread_mutex_unlock(&mutex);}
 pthread_mutex_lock(&mutex);release_image(image);pthread_mutex_unlock(&mutex);
}
void GL_APIENTRY glDeleteTextures(GLsizei count,const GLuint *objects){
 pthread_mutex_lock(&mutex);for(int i=0;i<count;i++){bind_image(objects[i],0,NULL);struct external_texture **at=&external_textures;while(*at){if((*at)->group==group&&(*at)->object==objects[i]&&(*at)->pid==getpid()){struct external_texture *old=*at;*at=old->next;free(old);break;}at=&(*at)->next;}}pthread_mutex_unlock(&mutex);void(*p)(GLsizei,const GLuint*)=gf("glDeleteTextures");if(p)p(count,objects);
}
void GL_APIENTRY glDeleteRenderbuffers(GLsizei count,const GLuint *objects){
 pthread_mutex_lock(&mutex);for(int i=0;i<count;i++)bind_image(objects[i],1,NULL);pthread_mutex_unlock(&mutex);void(*p)(GLsizei,const GLuint*)=gf("glDeleteRenderbuffers");if(p)p(count,objects);
}
void GL_APIENTRY glFinish(void){void(*p)(void)=gf("glFinish");if(p)p();int rc=commit_target();if(rc){char message[80];snprintf(message,sizeof(message),"writeback error %d",rc);native_message(message);}}
void GL_APIENTRY glFlush(void){glFinish();}
GLenum GL_APIENTRY glGetError(void){GLenum e=glerror;glerror=GL_NO_ERROR;if(e)return e;GLenum(*p)(void)=gf("glGetError");return p?p():GL_INVALID_OPERATION;}
EGLSyncKHR EGLAPIENTRY eglCreateSyncKHR(EGLDisplay d,EGLenum type,const EGLint *attrs){if(type==EGL_SYNC_NATIVE_FENCE_ANDROID){fail(EGL_BAD_ATTRIBUTE);return EGL_NO_SYNC_KHR;}if(commit_target()){fail(EGL_BAD_ACCESS);return EGL_NO_SYNC_KHR;}PFNEGLCREATESYNCKHRPROC p=ef("eglCreateSyncKHR");return p?p(d,type,attrs):EGL_NO_SYNC_KHR;}
E(EGLBoolean,eglDestroySyncKHR,(EGLDisplay d,EGLSyncKHR s),(d,s),fail(EGL_BAD_PARAMETER))
E(EGLint,eglClientWaitSyncKHR,(EGLDisplay d,EGLSyncKHR s,EGLint flags,EGLTimeKHR timeout),(d,s,flags,timeout),EGL_FALSE)
E(EGLBoolean,eglWaitSyncKHR,(EGLDisplay d,EGLSyncKHR s,EGLint flags),(d,s,flags),EGL_FALSE)
E(EGLBoolean,eglGetSyncAttribKHR,(EGLDisplay d,EGLSyncKHR s,EGLint attr,EGLint *v),(d,s,attr,v),EGL_FALSE)
E(EGLBoolean,eglBindTexImage,(EGLDisplay d,EGLSurface s,EGLint b),(d,core_surface(s),b),EGL_FALSE)
E(EGLBoolean,eglReleaseTexImage,(EGLDisplay d,EGLSurface s,EGLint b),(d,core_surface(s),b),EGL_FALSE)
E(EGLSurface,eglCreatePbufferFromClientBuffer,(EGLDisplay d,EGLenum t,EGLClientBuffer b,EGLConfig c,const EGLint *a),(d,t,b,c,a),EGL_NO_SURFACE)
E(EGLSurface,eglCreatePixmapSurface,(EGLDisplay d,EGLConfig c,EGLNativePixmapType n,const EGLint *a),(d,c,n,a),EGL_NO_SURFACE)
E(EGLBoolean,eglCopyBuffers,(EGLDisplay d,EGLSurface s,EGLNativePixmapType n),(d,core_surface(s),n),EGL_FALSE)
E(EGLBoolean,eglQueryContext,(EGLDisplay d,EGLContext c,EGLint a,EGLint *v),(d,c,a,v),EGL_FALSE)
EGLBoolean EGLAPIENTRY eglQuerySurface(EGLDisplay d,EGLSurface handle,EGLint attr,EGLint *value){
 if(!value)return fail(EGL_BAD_PARAMETER);pthread_mutex_lock(&mutex);struct surface *s=find_surface(handle);pthread_mutex_unlock(&mutex);
 if(s&&(attr==EGL_WIDTH||attr==EGL_HEIGHT)){int width=0,height=0;if(s->window->query(s->window,NATIVE_WINDOW_WIDTH,&width)||s->window->query(s->window,NATIVE_WINDOW_HEIGHT,&height)||width<=0||height<=0)return fail(EGL_BAD_NATIVE_WINDOW);if(find_surface(draw_surface)==s||find_surface(read_surface)==s){int rc=resize_surface(s,width,height);if(rc)return fail(rc==-ENOMEM?EGL_BAD_ALLOC:EGL_BAD_ACCESS);}*value=attr==EGL_WIDTH?width:height;return EGL_TRUE;}
 if(s&&attr==EGL_RENDER_BUFFER){*value=EGL_BACK_BUFFER;return EGL_TRUE;}
 if(s&&attr==EGL_SWAP_BEHAVIOR){*value=EGL_BUFFER_DESTROYED;return EGL_TRUE;}
 if(s&&attr==EGL_BUFFER_AGE_EXT){*value=0;return EGL_TRUE;}
 EGLBoolean(*p)(EGLDisplay,EGLSurface,EGLint,EGLint*)=ef("eglQuerySurface");return p?p(d,s?s->core:handle,attr,value):fail(EGL_BAD_SURFACE);
}
E(EGLBoolean,eglSurfaceAttrib,(EGLDisplay d,EGLSurface s,EGLint a,EGLint v),(d,core_surface(s),a,v),EGL_FALSE)
E(EGLBoolean,eglBindAPI,(EGLenum api),(api),EGL_FALSE)
E(EGLenum,eglQueryAPI,(void),(),EGL_OPENGL_ES_API)
EGLBoolean EGLAPIENTRY eglReleaseThread(void){EGLBoolean(*p)(void)=ef("eglReleaseThread");if(!p||!p())return EGL_FALSE;current=group=EGL_NO_CONTEXT;draw_surface=read_surface=EGL_NO_SURFACE;current_display=EGL_NO_DISPLAY;current_es3=0;return EGL_TRUE;}
E(EGLContext,eglGetCurrentContext,(void),(),EGL_NO_CONTEXT)
E(EGLDisplay,eglGetCurrentDisplay,(void),(),EGL_NO_DISPLAY)
EGLSurface EGLAPIENTRY eglGetCurrentSurface(EGLint which){EGLSurface(*p)(EGLint)=ef("eglGetCurrentSurface");EGLSurface result=p?p(which):EGL_NO_SURFACE;pthread_mutex_lock(&mutex);struct surface *s=find_surface(result);if(s)result=(EGLSurface)s;pthread_mutex_unlock(&mutex);return result;}
E(EGLBoolean,eglWaitClient,(void),(),EGL_FALSE)
E(EGLBoolean,eglWaitGL,(void),(),EGL_FALSE)
E(EGLBoolean,eglWaitNative,(EGLint engine),(engine),EGL_FALSE)
static int token(const char *list,const char *name){size_t n=strlen(name);for(const char *p=list;p&&*p;){while(*p==' ')p++;const char *end=strchr(p,' ');size_t len=end?(size_t)(end-p):strlen(p);if(len==n&&!memcmp(p,name,n))return 1;p=end;}return 0;}
const char *EGLAPIENTRY eglQueryString(EGLDisplay d,EGLint name){
 const char*(*p)(EGLDisplay,EGLint)=ef("eglQueryString");if(!p)return NULL;const char *s=p(d,name);if(!s||name!=EGL_EXTENSIONS||d==EGL_NO_DISPLAY)return s;
 static char ext[8192];pthread_mutex_lock(&mutex);if(!ext[0]){snprintf(ext,sizeof(ext),"%s EGL_ANDROID_image_native_buffer%s",s,token(s,"EGL_ANDROID_recordable")?"":" EGL_ANDROID_recordable");}pthread_mutex_unlock(&mutex);return ext;
}
const GLubyte *GL_APIENTRY glGetString(GLenum name){
 const GLubyte*(*p)(GLenum)=gf("glGetString");if(!p)return NULL;const char *s=(const char*)p(name);if(!s||name!=GL_EXTENSIONS)return (const GLubyte*)s;
 static __thread char ext[16384];snprintf(ext,sizeof(ext),"%s%s%s%s",s,token(s,"GL_OES_EGL_image")?"":" GL_OES_EGL_image",token(s,"GL_OES_EGL_image_external")?"":" GL_OES_EGL_image_external",token(s,"GL_OES_EGL_image_external_essl3")?"":" GL_OES_EGL_image_external_essl3");return (const GLubyte*)ext;
}
void GL_APIENTRY glShaderSource(GLuint shader,GLsizei count,const GLchar *const*strings,const GLint *lengths){
 void(*p)(GLuint,GLsizei,const GLchar *const*,const GLint*)=gf("glShaderSource");if(!p||count<=0||!strings){if(p)p(shader,count,strings,lengths);return;}
 size_t size=0;for(int i=0;i<count;i++){if(!strings[i])return;size_t n=lengths&&lengths[i]>=0?(size_t)lengths[i]:strlen(strings[i]);if(n>SIZE_MAX-size-1)return;size+=n;}char *source=malloc(size+1);if(!source)return;size_t at=0;for(int i=0;i<count;i++){size_t n=lengths&&lengths[i]>=0?(size_t)lengths[i]:strlen(strings[i]);memcpy(source+at,strings[i],n);at+=n;}source[size]=0;
 const char *old="samplerExternalOES";size_t n=strlen(old);char *q=source;while((q=strstr(q,old))){memcpy(q,"sampler2D",9);memset(q+9,' ',n-9);q+=n;}
 q=source;while((q=strstr(q,"#extension"))){char *end=strchr(q,'\n');if(!end)end=q+strlen(q);if((strstr(q,"GL_OES_EGL_image_external")&&strstr(q,"GL_OES_EGL_image_external")<end))memset(q,' ',(size_t)(end-q));q=end;}
 const char *str=source;GLint length=(GLint)size;p(shader,1,&str,&length);free(source);
}

void GL_APIENTRY glGetFloatv(GLenum name,GLfloat *value){if(name==GL_NUM_EXTENSIONS){if(value)*value=(GLfloat)native_extension_count();return;}void(*p)(GLenum,GLfloat*)=gf("glGetFloatv");if(p)p(name,value);}
void GL_APIENTRY glGetInteger64v(GLenum name,GLint64 *value){if(name==GL_NUM_EXTENSIONS){if(value)*value=native_extension_count();return;}void(*p)(GLenum,GLint64*)=gf("glGetInteger64v");if(p)p(name,value);}
const GLubyte *GL_APIENTRY glGetStringi(GLenum name,GLuint index){
 if(name!=GL_EXTENSIONS){glerror=GL_INVALID_ENUM;return NULL;}
 struct NativeExtension {EGLContext context;pid_t pid;GLuint index;char *text;struct NativeExtension *next;};static __thread struct NativeExtension *cache;
 for(struct NativeExtension *p=cache;p;p=p->next)if(p->context==current&&p->pid==getpid()&&p->index==index)return(const GLubyte*)p->text;
 const char *text=(const char*)glGetString(GL_EXTENSIONS);GLuint i=0;
 while(text&&*text){while(*text==' ')text++;if(!*text)break;const char *end=strchr(text,' ');size_t n=end?(size_t)(end-text):strlen(text);if(i++==index){struct NativeExtension *p=calloc(1,sizeof(*p));if(!p){glerror=GL_OUT_OF_MEMORY;return NULL;}p->text=malloc(n+1);if(!p->text){free(p);glerror=GL_OUT_OF_MEMORY;return NULL;}memcpy(p->text,text,n);p->text[n]=0;p->context=current;p->pid=getpid();p->index=index;p->next=cache;cache=p;return(const GLubyte*)p->text;}text=end;}
 glerror=GL_INVALID_VALUE;return NULL;
}

__eglMustCastToProperFunctionPointerType EGLAPIENTRY eglGetProcAddress(const char *name){
 if(!name)return NULL;
#define PROC(x) if(!strcmp(name,#x))return (__eglMustCastToProperFunctionPointerType)x
 PROC(eglChooseConfig);PROC(eglGetConfigAttrib);PROC(eglQueryString);
 PROC(eglCreateWindowSurface);PROC(eglDestroySurface);PROC(eglMakeCurrent);PROC(eglSwapBuffers);PROC(eglQuerySurface);PROC(eglSurfaceAttrib);PROC(eglGetCurrentSurface);PROC(eglReleaseThread);PROC(eglSwapInterval);PROC(eglBindTexImage);PROC(eglReleaseTexImage);PROC(eglCopyBuffers);
 PROC(eglSetDamageRegionKHR);PROC(eglSwapBuffersWithDamageKHR);PROC(eglSwapBuffersWithDamageEXT);
 PROC(eglCreateImageKHR);PROC(eglDestroyImageKHR);PROC(eglCreateSyncKHR);PROC(eglDestroySyncKHR);PROC(eglClientWaitSyncKHR);PROC(eglWaitSyncKHR);PROC(eglGetSyncAttribKHR);
 PROC(glGetFloatv);PROC(glGetStringi);PROC(glGetInteger64v);PROC(glGetError);PROC(glBindTexture);PROC(glTexParameteri);PROC(glTexParameterf);PROC(glGetIntegerv);PROC(glEGLImageTargetTexture2DOES);PROC(glEGLImageTargetRenderbufferStorageOES);PROC(glDeleteTextures);PROC(glDeleteRenderbuffers);PROC(glFinish);PROC(glFlush);PROC(glGetString);PROC(glShaderSource);
#undef PROC
 void *p=gf(name);if(!p)p=ef(name);return (__eglMustCastToProperFunctionPointerType)p;
}

#include "gles3-dispatch.inc"
