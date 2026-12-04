from pathlib import Path
import re,sys,subprocess,tempfile
p=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'src/emu/android-softpipe/native-egl.c';source=p.read_text()
def function(name):
 m=re.search(r'(?m)^.*\b'+re.escape(name)+r'\([^\n]*\)\{',source);assert m,name;start=m.start();a=m.end()-1;depth=0
 for i in range(a,len(source)):
  if source[i]=='{':depth+=1
  elif source[i]=='}':
   depth-=1
   if not depth:return source[start:i+1]
 raise ValueError(name)
init=function('initialize');ef=function('ef')
if 'E(EGLBoolean,eglInitialize,'in source:
 egl='EGLBoolean eglInitialize(EGLDisplay d,EGLint *major,EGLint *minor){EGLBoolean(*p)(EGLDisplay,EGLint*,EGLint*)=ef("eglInitialize");return p?p(d,major,minor):0;}'
else:egl=function('eglInitialize')
head=r"""
#include <unistd.h>
#include <sys/wait.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <pthread.h>
#include <dlfcn.h>
typedef int EGLBoolean;typedef int EGLint;typedef void *EGLDisplay;typedef void(*__eglMustCastToProperFunctionPointerType)(void);
#define EGLAPIENTRY
#define EGL_NOT_INITIALIZED 0
#define ROOT "/fixture/"
#define MAPPER "/fixture/mapper"
#define LOCK_SYMBOL "mapper_lock"
static pid_t parent;static pthread_once_t once=PTHREAD_ONCE_INIT;static void *eglcore,*glcore,*gl1core,*mapper,*map_lock,*map_unlock;static int(*log_write)(int,const char*,const char*);
static const char*cpu_driver(void){return getpid()==parent?"llvmpipe":"softpipe";}
static int fake_initialize(EGLDisplay d,EGLint*a,EGLint*b){return d!=NULL;}
static int fake_log(int a,const char*b,const char*c){return 0;}
static void*fake_dlopen(const char*n,int f){return (void*)1;}
static void*fake_dlsym(void*h,const char*n){if(!strcmp(n,"eglInitialize"))return(void*)fake_initialize;if(!strcmp(n,"__android_log_write"))return(void*)fake_log;return NULL;}
static int fail(int n){return 0;}
#define dlopen fake_dlopen
#define dlsym fake_dlsym
"""
main=r"""
int main(void){parent=getpid();unsetenv("GALLIUM_DRIVER");ef("preload-only");printf("PARENT_PRELOAD_DRIVER=%s\n",getenv("GALLIUM_DRIVER")?getenv("GALLIUM_DRIVER"):"<unset>");fflush(stdout);int fd[2];if(pipe(fd))return 9;pid_t child=fork();if(child<0)return 9;if(child==0){close(fd[0]);int a,b;int ok=eglInitialize((void*)1,&a,&b);const char*d=getenv("GALLIUM_DRIVER");if(!d)d="<unset>";write(fd[1],d,strlen(d));close(fd[1]);_exit(ok&&!strcmp(d,"softpipe")?0:2);}close(fd[1]);char d[64]={0};read(fd[0],d,sizeof(d)-1);close(fd[0]);int status;waitpid(child,&status,0);printf("CHILD_INITIALIZE_DRIVER=%s\n",d);return WIFEXITED(status)?WEXITSTATUS(status):8;}
"""
_tmp=tempfile.TemporaryDirectory(prefix='meb-native-EGL-fork-');c=Path(_tmp.name)/'fork-fixture.c';exe=Path(_tmp.name)/'fork-fixture';c.write_text(head+init+'\n'+ef+'\n'+egl+'\n'+main);r=subprocess.run(['cc','-O0','-pthread',str(c),'-o',str(exe)],capture_output=True,text=True);assert r.returncode==0,r.stderr;r=subprocess.run([str(exe)],capture_output=True,text=True);print(r.stdout,end='');print(r.stderr,end='',file=sys.stderr);code=r.returncode;_tmp.cleanup();sys.exit(code)
