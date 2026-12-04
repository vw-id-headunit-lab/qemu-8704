#define GL_FORWARD_ANDROID_SHARED_RAM 1
#ifndef MEB_GLES_CLIENT
#define MEB_GLES_CLIENT "gles-client.c"
#endif
#include MEB_GLES_CLIENT
#ifdef MEB_HOST_FIXTURE
#include "metal-fixture.h"
#endif
static int gpu_fail(const char *what,int code){printf("GLES3_FAIL=%s ERROR=%x\n",what,(unsigned)glGetError());fflush(stdout);return code;}
static u32 compile_shader(u32 type,const char *source){u32 s=glCreateShader(type);glShaderSource(s,1,&source,NULL);glCompileShader(s);i32 ok=0;glGetShaderiv(s,0x8b81,&ok);if(!ok){char log[2048];i32 n=0;glGetShaderInfoLog(s,sizeof(log),&n,log);printf("SHADER_LOG=%s\n",log);return 0;}return s;}
int main(void){
 printf("MEB_ANDROID_GPU_PID=%u WIRE_SYMBOL=%p\n",(unsigned)getpid(),(void*)&meb_android_gl_wire);fflush(stdout);
 EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);EGLint major,minor,n;if(!eglInitialize(d,&major,&minor))return 10;
 EGLint attrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,0x40,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};EGLConfig config;if(!eglChooseConfig(d,attrs,&config,1,&n)||n!=1)return 11;
 EGLint ca[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE},pa[]={EGL_WIDTH,2,EGL_HEIGHT,2,EGL_NONE};EGLContext c=eglCreateContext(d,config,EGL_NO_CONTEXT,ca);EGLSurface surface=eglCreatePbufferSurface(d,config,pa);if(!c||!surface||!eglMakeCurrent(d,surface,surface,c))return 12;
 printf("GLES3_VERSION=%s\nGLES3_RENDERER=%s\n",glGetString(0x1f02),glGetString(0x1f01));printf("GLES3_EXTENSION0=%s\n",glGetStringi(0x1f03,0));fflush(stdout);
{

 const char *extensions=glGetString(0x1f03);i32 count=0;glGetIntegerv(0x821d,&count);unsigned tokens=0;for(const char *q=extensions;q&&*q;){while(*q==' ')q++;if(!*q)break;tokens++;q=strchr(q,' ');}if(tokens!=(unsigned)count)return gpu_fail("EXTENSION_COUNT",40);
 struct Requirement {const char *extension,*function;} requirements[]={
 {"GL_KHR_debug","glDebugMessageCallbackKHR"},{"GL_EXT_debug_marker","glInsertEventMarkerEXT"},{"GL_EXT_disjoint_timer_query","glGetQueryObjectui64vEXT"},{"GL_EXT_occlusion_query_boolean","glGenQueriesEXT"},{"GL_OES_vertex_array_object","glGenVertexArraysOES"},{"GL_EXT_map_buffer_range","glMapBufferRangeEXT"},{"GL_OES_mapbuffer","glMapBufferOES"},{"GL_EXT_multisampled_render_to_texture","glFramebufferTexture2DMultisampleEXT"},{"GL_EXT_texture_storage","glTexStorage2DEXT"}};
 unsigned missing=0;for(unsigned i=0;i<sizeof(requirements)/sizeof(*requirements);i++){const char *p=strstr(extensions,requirements[i].extension);if(p&&(p==extensions||p[-1]==' ')&&(p[strlen(requirements[i].extension)]==' '||!p[strlen(requirements[i].extension)])&&!eglGetProcAddress(requirements[i].function)){printf("UNIMPLEMENTED_ADVERTISED=%s:%s\n",requirements[i].extension,requirements[i].function);missing++;}}
 printf("ADVERTISED_MISSING_REQUIRED_PROCS=%u\n",missing);fflush(stdout);if(missing)return 41;
 for(i32 i=0;i<count;i++){const char *e=(const char*)glGetStringi(0x1f03,i);if(!e||!strstr(extensions,e))return gpu_fail("INDEXED_EXTENSION",42);}
 if(glGetStringi(0x1f03,count)!=NULL||glGetError()!=0x501)return gpu_fail("INDEXED_EXTENSION_BOUND",43);
 printf("EXTENSION_ENUMERATION_AND_REQUIRED_PROCS=PASS COUNT=%d\n",count);

}
 u32 dummy,vao,vbo,ubo;glGenBuffers(1,&dummy);glGenVertexArrays(1,&vao);glBindVertexArray(vao);i32 actualvao=0;glGetIntegerv(0x85b5,&actualvao);if(actualvao!=vao||!glIsVertexArray(vao))return gpu_fail("VAO",13);
 glGenBuffers(1,&vbo);glBindBuffer(0x8892,vbo);glBufferData(0x8892,6*sizeof(float),NULL,0x88e4);float *vertices=glMapBufferRange(0x8892,0,6*sizeof(float),2|8);if(!vertices)return gpu_fail("VBO_MAP",14);const float triangle[]={-1,-1,3,-1,-1,3};memcpy(vertices,triangle,sizeof(triangle));if(!glUnmapBuffer(0x8892))return gpu_fail("VBO_UNMAP",15);glVertexAttribPointer(0,2,0x1406,0,0,(void*)0);glEnableVertexAttribArray(0);
 const char *vs="#version 300 es\nlayout(location=0)in vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";const char *fs="#version 300 es\nprecision highp float;layout(std140)uniform Colors{vec4 tint;};uniform vec4 scale;out vec4 color;void main(){color=tint*scale;}";
 u32 vertex=compile_shader(0x8b31,vs),fragment=compile_shader(0x8b30,fs);if(!vertex||!fragment)return 16;u32 program=glCreateProgram();glAttachShader(program,vertex);glAttachShader(program,fragment);glLinkProgram(program);i32 linked=0;glGetProgramiv(program,0x8b82,&linked);if(!linked)return gpu_fail("LINK",17);glUseProgram(program);const float scale[]={1,1,1,1};glUniform4fv(glGetUniformLocation(program,"scale"),1,scale);
 u32 block=glGetUniformBlockIndex(program,"Colors");if(block==0xffffffff)return gpu_fail("UBO_INDEX",18);i32 blocksize=0;glGetActiveUniformBlockiv(program,block,0x8a40,&blocksize);if(blocksize!=16)return gpu_fail("UBO_SIZE",19);glUniformBlockBinding(program,block,0);glGenBuffers(1,&ubo);glBindBuffer(0x8a11,ubo);glBufferData(0x8a11,16,NULL,0x88e4);float *uniforms=glMapBufferRange(0x8a11,0,16,2|8);if(!uniforms)return gpu_fail("UBO_MAP",20);const float tint[]={.25,.5,.75,1};memcpy(uniforms,tint,16);if(!glUnmapBuffer(0x8a11))return 21;glBindBufferBase(0x8a11,0,ubo);
 u32 msfb,rb,resolve,texture,query;glGenFramebuffers(1,&msfb);glBindFramebuffer(0x8d40,msfb);glGenRenderbuffers(1,&rb);glBindRenderbuffer(0x8d41,rb);glRenderbufferStorageMultisample(0x8d41,4,0x8058,2,2);glFramebufferRenderbuffer(0x8d40,0x8ce0,0x8d41,rb);if(glCheckFramebufferStatus(0x8d40)!=0x8cd5)return gpu_fail("MSAA4_FBO",22);
 glGenTextures(1,&texture);glBindTexture(0xde1,texture);glTexStorage2D(0xde1,1,0x8058,2,2);glTexParameteri(0xde1,0x2801,0x2600);glTexParameteri(0xde1,0x2800,0x2600);glGenFramebuffers(1,&resolve);glBindFramebuffer(0x8ca9,resolve);glFramebufferTexture2D(0x8ca9,0x8ce0,0xde1,texture,0);if(glCheckFramebufferStatus(0x8ca9)!=0x8cd5)return gpu_fail("RESOLVE_FBO",23);
 glBindFramebuffer(0x8d40,msfb);glViewport(0,0,2,2);glGenQueries(1,&query);glBeginQuery(0x8c2f,query);glDrawArraysInstanced(4,0,3,1);glEndQuery(0x8c2f);glBindFramebuffer(0x8ca8,msfb);glBindFramebuffer(0x8ca9,resolve);glBlitFramebuffer(0,0,2,2,0,0,2,2,0x4000,0x2600);glBindFramebuffer(0x8ca8,resolve);glReadBuffer(0x8ce0);
 unsigned char pixels[16]={0};glReadPixels(0,0,2,2,0x1908,0x1401,pixels);printf("GLES3_SHADER_UBO_MSAA4_RGBA=");for(unsigned i=0;i<16;i++)printf("%02x",pixels[i]);printf("\n");fflush(stdout);for(unsigned i=0;i<4;i++)if(pixels[4*i]!=64||pixels[4*i+1]!=128||pixels[4*i+2]!=191||pixels[4*i+3]!=255)return gpu_fail("SHADER_PIXELS",24);
 u32 visible=0;glGetQueryObjectuiv(query,0x8866,&visible);if(!visible)return gpu_fail("QUERY",25);void *sync=glFenceSync(0x9117,0);if(!sync||!glIsSync(sync))return gpu_fail("FENCE",26);u32 wait=glClientWaitSync(sync,1,1000000000ULL);if(wait!=0x911a&&wait!=0x911c)return gpu_fail("WAIT",27);i32 syncStatus=0,length=0;glGetSynciv(sync,0x9114,1,&length,&syncStatus);if(length!=1||syncStatus!=0x9119)return gpu_fail("SYNC_STATUS",28);glDeleteSync(sync);
 glBindBuffer(0x8a11,ubo);float *check=glMapBufferRange(0x8a11,0,16,1);if(!check||memcmp(check,tint,16))return gpu_fail("UBO_READBACK",29);if(!glUnmapBuffer(0x8a11))return 30;
 u32 pbo;unsigned char upload[80]={0};const unsigned char expected[]={255,0,0,255,0,255,0,255,0,0,255,255,255,255,255,255};memcpy(upload+36,expected,8);memcpy(upload+52,expected+8,8);glGenBuffers(1,&pbo);glBindBuffer(0x88ec,pbo);glBufferData(0x88ec,sizeof(upload),upload,0x88e4);glPixelStorei(0x0cf2,4);glPixelStorei(0x0cf4,1);glPixelStorei(0x0cf3,1);glBindTexture(0xde1,texture);glTexSubImage2D(0xde1,0,0,0,2,2,0x1908,0x1401,(const void*)16);glBindBuffer(0x88ec,0);glPixelStorei(0x0cf2,0);glPixelStorei(0x0cf4,0);glPixelStorei(0x0cf3,0);memset(pixels,0,16);glReadPixels(0,0,2,2,0x1908,0x1401,pixels);if(memcmp(pixels,expected,16))return gpu_fail("PBO_OFFSET_STRIDE",31);
 glPixelStorei(0x0cf2,4);glPixelStorei(0x0cf4,1);glPixelStorei(0x0cf3,1);glTexSubImage2D(0xde1,0,0,0,2,2,0x1908,0x1401,upload+16);glPixelStorei(0x0cf2,0);glPixelStorei(0x0cf4,0);glPixelStorei(0x0cf3,0);memset(pixels,0,16);glReadPixels(0,0,2,2,0x1908,0x1401,pixels);if(memcmp(pixels,expected,16))return gpu_fail("CPU_UNPACK_STRIDE",32);
 printf("GLES3_PBO_CPU_STRIDE_RGBA=");for(unsigned i=0;i<16;i++)printf("%02x",pixels[i]);printf("\nGLES3_BUFFER_QUERY_SYNC=PASS\n");u32 error=glGetError();printf("GLES3_FINAL_ERROR=%x\n",error);fflush(stdout);if(error)return 33;
 float tintcopy[4]={0};i32 tintloc=glGetUniformLocation(program,"scale");glGetUniformfv(program,tintloc,tintcopy);if(memcmp(tintcopy,scale,16))return gpu_fail("UNIFORM_GETTER",34);
 if(!glIsBuffer(ubo)||!glIsTexture(texture)||!glIsFramebuffer(resolve)||!glIsRenderbuffer(rb))return gpu_fail("OBJECT_QUERIES",35);
 i32 attachment=0;glGetFramebufferAttachmentParameteriv(0x8ca8,0x8ce0,0x8cd1,&attachment);if(attachment!=texture)return gpu_fail("ATTACHMENT_NAME",36);
 u32 attached[2]={0};i32 count=0;glGetAttachedShaders(program,2,&count,attached);if(count!=2||!((attached[0]==vertex&&attached[1]==fragment)||(attached[1]==vertex&&attached[0]==fragment)))return gpu_fail("ATTACHED_SHADERS",37);
 if(!eglGetProcAddress("glGetInternalformativ")||!eglGetProcAddress("glFenceSync"))return gpu_fail("PROC_ADDRESS",38);
 printf("GLES3_OBJECT_UNIFORM_PROC_GETTERS=PASS\n");

 u32 bgra;glGenTextures(1,&bgra);glBindTexture(0xde1,bgra);const unsigned char bgraPixels[]={0,0,255,255,0,255,0,255,255,0,0,255,255,255,255,255};glTexImage2D(0xde1,0,0x80e1,2,2,0,0x80e1,0x1401,bgraPixels);glTexParameteri(0xde1,0x2801,0x2600);glTexParameteri(0xde1,0x2800,0x2600);glBindFramebuffer(0x8d40,resolve);glFramebufferTexture2D(0x8d40,0x8ce0,0xde1,bgra,0);if(glCheckFramebufferStatus(0x8d40)!=0x8cd5)return gpu_fail("BGRA_FBO",44);memset(pixels,0,16);glReadPixels(0,0,2,2,0x1908,0x1401,pixels);if(memcmp(pixels,expected,16))return gpu_fail("BGRA_UPLOAD_CHANNEL_SPAN",45);printf("BGRA_UPLOAD_RGBA=");for(unsigned i=0;i<16;i++)printf("%02x",pixels[i]);printf("\n");if(glGetError())return 46;glDeleteTextures(1,&bgra);
 glDeleteQueries(1,&query);glDeleteBuffers(1,&pbo);glDeleteFramebuffers(1,&msfb);glDeleteFramebuffers(1,&resolve);glDeleteRenderbuffers(1,&rb);glDeleteTextures(1,&texture);glDeleteBuffers(1,&vbo);glDeleteBuffers(1,&ubo);glDeleteBuffers(1,&dummy);glDeleteVertexArrays(1,&vao);glDeleteProgram(program);glDeleteShader(vertex);glDeleteShader(fragment);eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);eglDestroySurface(d,surface);eglDestroyContext(d,c);eglTerminate(d);
#ifdef MEB_HOST_FIXTURE
 atomic_store(&meb_android_gl_wire->closed,1);pthread_join(fixture_thread,NULL);
#endif
 return 0;
}
