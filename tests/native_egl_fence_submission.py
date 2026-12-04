from pathlib import Path
import ast,os,subprocess,sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
if not(ROOT/'src/emu').is_dir():ROOT=Path.cwd()
source=Path(sys.argv[1])if len(sys.argv)>1 else ROOT/'src/emu/gl-forward'
a=ROOT/'.local/angle-sdk'
tree=ast.parse((ROOT/'tests/native_android_forward_egl_fork.py').read_text());fixture=next(ast.literal_eval(n.value)for n in tree.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='fixture'for t in n.targets));fixture=fixture.replace('execl("runtime/darwin/gl-host","gl-host",NULL);','execl(getenv("MEB_FENCE_HOST"),"gl-host",NULL);')
main=r"""#define GL_FORWARD_ANDROID_SHARED_RAM 1
#include "gles-client.c"
#include "fixture.h"
int main(void){EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);int x,y,n;if(!eglInitialize(d,&x,&y))return 10;EGLint attrs[]={EGL_RENDERABLE_TYPE,0x40,EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};EGLConfig cfg;if(!eglChooseConfig(d,attrs,&cfg,1,&n)||n!=1)return 11;EGLint ca[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE},pa[]={EGL_WIDTH,2,EGL_HEIGHT,2,EGL_NONE};EGLContext ctx=eglCreateContext(d,cfg,EGL_NO_CONTEXT,ca);EGLSurface s=eglCreatePbufferSurface(d,cfg,pa);if(!ctx||!s||!eglMakeCurrent(d,s,s,ctx))return 12;glClearColor(.25,.5,.75,1);glClear(0x4000);glFinish();EGLSyncKHR fence=eglCreateSyncKHR(d,EGL_SYNC_FENCE_KHR,NULL);if(!fence)return 13;EGLint status=eglClientWaitSyncKHR(d,fence,0,250000000ULL),signal=0;eglGetSyncAttribKHR(d,fence,EGL_SYNC_STATUS_KHR,&signal);printf("EGL_ZERO_FLAG_WAIT=%x SIGNAL=%x\n",status,signal);eglDestroySyncKHR(d,fence);glFinish();void *gfence=glFenceSync(0x9117,0);u32 gstatus=glClientWaitSync(gfence,0,250000000ULL);i32 glength=0,gsignal=0;glGetSynciv(gfence,0x9114,1,&glength,&gsignal);printf("GL_ZERO_FLAG_WAIT=%x SIGNAL=%x\n",gstatus,gsignal);glDeleteSync(gfence);glFinish();unsigned char pixels[16]={0};glReadPixels(0,0,2,2,0x1908,0x1401,pixels);printf("EGL_FENCE_RGBA=");for(unsigned i=0;i<16;i++)printf("%02x",pixels[i]);printf("\n");unsigned error=glGetError();printf("EGL_FENCE_GL_ERROR=%x\n",error);int okay=status==EGL_CONDITION_SATISFIED_KHR&&signal==EGL_SIGNALED_KHR&&(gstatus==0x911a||gstatus==0x911c)&&gsignal==0x9119&&!error;eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);eglDestroySurface(d,s);eglDestroyContext(d,ctx);eglTerminate(d);atomic_store(&meb_android_gl_wire->closed,1);pthread_join(fixture_thread,NULL);return okay?0:42;}
"""
with tempfile.TemporaryDirectory(prefix='egl-fence-gpu-')as folder:
 w=Path(folder);(w/'fixture.h').write_text(fixture);(w/'main.c').write_text(main);host=w/'host';exe=w/'probe'
 commands=[['cc','-O2','-I'+str(a/'include'),'-I'+str(source),str(source/'glhost-darwin.c'),'-L'+str(a/'lib'),'-lEGL','-lGLESv2','-lm','-o',str(host)],['cc','-O2','-pthread','-DMAP_POPULATE=0','-DSYS_gettid=SYS_thread_selfid','-I'+str(w),'-I'+str(a/'include'),'-I'+str(ROOT/'src/emu/gl-forward'),str(w/'main.c'),'-o',str(exe)],[str(exe)]]
 for command in commands:
  p=subprocess.run(command,capture_output=True,text=True,timeout=60,env={**os.environ,'DYLD_LIBRARY_PATH':str(a/'lib'),'MEB_FENCE_HOST':str(host)});print(p.stdout,end='');print(p.stderr,end='',file=sys.stderr)
  if p.returncode:sys.exit(p.returncode)
