#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <errno.h>
#include <time.h>
#include <sys/types.h>
static volatile sig_atomic_t done;
static uid_t uid;
static const char*command;
static void stop(int n){(void)n;done=1;}
static int readfile(const char*path,char*b,size_t size){int f=open(path,O_RDONLY|O_CLOEXEC);if(f<0)return -1;ssize_t n=read(f,b,size-1);close(f);if(n<0)return -1;b[n]=0;return (int)n;}
static unsigned long long identity(pid_t pid,int*adj){
 char path[128],b[4096],*p;snprintf(path,sizeof(path),"/proc/%d/cmdline",pid);int n=readfile(path,b,sizeof(b));if(n<1||strcmp(b,command))return 0;
 snprintf(path,sizeof(path),"/proc/%d/status",pid);if(readfile(path,b,sizeof(b))<0)return 0;p=strstr(b,"\nUid:");unsigned a,c,d,e;if(!p||sscanf(p,"\nUid:%u%u%u%u",&a,&c,&d,&e)!=4||a!=uid||c!=uid||d!=uid||e!=uid)return 0;
 snprintf(path,sizeof(path),"/proc/%d/oom_score_adj",pid);if(readfile(path,b,sizeof(b))<0)return 0;char*end;long value=strtol(b,&end,10);if(end==b||value< -1000||value>1000)return 0;*adj=(int)value;
 snprintf(path,sizeof(path),"/proc/%d/stat",pid);if(readfile(path,b,sizeof(b))<0)return 0;p=strrchr(b,')');if(!p)return 0;p+=2;for(int field=3;field<22;field++){p=strchr(p,' ');if(!p)return 0;p++;}return strtoull(p,0,10);
}
static pid_t find(void){DIR*d=opendir("/proc");if(!d)return 0;struct dirent*e;pid_t found=0;while((e=readdir(d))){char*end;long p=strtol(e->d_name,&end,10);if(*end||p<=1)continue;int adj;if(identity((pid_t)p,&adj)){if(found){found=0;break;}found=(pid_t)p;}}closedir(d);return found;}
static void pause_ms(long ms){struct timespec t={ms/1000,(ms%1000)*1000000};while(!done&&nanosleep(&t,&t)&&errno==EINTR){}}
int main(int argc,char**argv){
 if(argc!=3)return 2;char*end;unsigned long n=strtoul(argv[1],&end,10);if(*end||n<1000||n>65535||!argv[2][0]||strlen(argv[2])>128)return 2;uid=(uid_t)n;command=argv[2];
 struct sigaction sa={0};sa.sa_handler=stop;sigaction(SIGTERM,&sa,0);sigaction(SIGINT,&sa,0);sigaction(SIGHUP,&sa,0);
 pid_t pid=0;unsigned long long birth=0;int paused=0,last=-1;fprintf(stderr,"BACKGROUND_BUDGET_READY uid=%u command=%s run_ms=25 period_ms=100 foreground_oom_adj_max=0\n",(unsigned)uid,command);
 while(!done){
  int adj=0;unsigned long long current=pid?identity(pid,&adj):0;
  if(!current||current!=birth){pid=find();birth=pid?identity(pid,&adj):0;paused=0;last=-1;if(!birth){pause_ms(1000);continue;}}
  int background=adj>0;
  if(background!=last){fprintf(stderr,"BACKGROUND_BUDGET_STATE pid=%d start=%llu adj=%d budgeted=%d\n",pid,birth,adj,background);last=background;}
  if(kill(pid,SIGCONT)){pid=0;continue;}paused=0;
  if(!background){pause_ms(100);continue;}
  pause_ms(25);if(done)break;
  int after=0;if(identity(pid,&after)!=birth){pid=0;continue;}
  if(after<=0)continue;
  if(!kill(pid,SIGSTOP))paused=1;
  pause_ms(75);
 }
 if(pid&&paused){int adj;if(identity(pid,&adj)==birth)kill(pid,SIGCONT);}
 fprintf(stderr,"BACKGROUND_BUDGET_EXIT restored=%d\n",pid);return 0;
}
