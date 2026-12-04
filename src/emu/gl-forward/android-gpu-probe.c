#define GL_FORWARD_ANDROID_SHARED_RAM 1
#include "gles-client.c"
int main(void){
 printf("MEB_ANDROID_GPU_PID=%u WIRE_SYMBOL=%p\n",(unsigned)getpid(),(void*)&meb_android_gl_wire);fflush(stdout);
 EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);EGLint major=0,minor=0,count=0;
 if(!eglInitialize(d,&major,&minor))return 11;
 EGLint attrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};EGLConfig config;
 if(!eglChooseConfig(d,attrs,&config,1,&count)||count!=1)return 12;
 EGLint ca[]={EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE},sa[]={EGL_WIDTH,2,EGL_HEIGHT,2,EGL_NONE};
 EGLContext context=eglCreateContext(d,config,EGL_NO_CONTEXT,ca);EGLSurface surface=eglCreatePbufferSurface(d,config,sa);
 if(!context||!surface||!eglMakeCurrent(d,surface,surface,context))return 13;
 glViewport(0,0,2,2);glClearColor(0.25f,0.5f,0.75f,1.0f);glClear(0x4000);glFinish();unsigned char pixels[16]={0};glReadPixels(0,0,2,2,0x1908,0x1401,pixels);
 printf("MEB_ANDROID_GPU_RGBA=");for(unsigned i=0;i<sizeof(pixels);i++)printf("%02x",pixels[i]);printf("\n");
 unsigned error=glGetError();printf("MEB_ANDROID_GPU_ERROR=%u\n",error);fflush(stdout);
 eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);eglDestroySurface(d,surface);eglDestroyContext(d,context);eglTerminate(d);
 int ok=!error;for(unsigned i=0;i<4;i++)ok=ok&&pixels[i*4]==64&&pixels[i*4+1]==128&&(pixels[i*4+2]==191||pixels[i*4+2]==192)&&pixels[i*4+3]==255;
 return ok?0:14;
}
