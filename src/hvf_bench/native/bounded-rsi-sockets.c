#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/stat.h>
#include <stdint.h>
#include <time.h>
static int (*original_connect)(int,const struct sockaddr*,socklen_t);
static int (*original_setsockopt)(int,int,int,const void*,socklen_t);
static uint64_t outgoing[16384];
static pthread_once_t once=PTHREAD_ONCE_INIT;
static void resolve(void){*(void**)(&original_connect)=dlsym(RTLD_NEXT,"connect");*(void**)(&original_setsockopt)=dlsym(RTLD_NEXT,"setsockopt");}
static long long milliseconds(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;return (long long)t.tv_sec*1000+t.tv_nsec/1000000;}
int setsockopt(int fd,int level,int option,const void*value,socklen_t length){
 pthread_once(&once,resolve);if(!original_setsockopt){errno=ENOSYS;return -1;}
 if(fd>=0&&fd<16384&&level==SOL_SOCKET&&(option==SO_RCVTIMEO||option==SO_SNDTIMEO)&&value&&length>=sizeof(struct timeval)){
  struct stat st;
  if(!fstat(fd,&st)&&st.st_ino&&__atomic_load_n(&outgoing[fd],__ATOMIC_ACQUIRE)==(uint64_t)st.st_ino){
   const struct timeval*t=value;
   if((t->tv_sec==0&&t->tv_usec==0)||t->tv_sec>2||(t->tv_sec==2&&t->tv_usec>0)){struct timeval cap={2,0};return original_setsockopt(fd,level,option,&cap,sizeof(cap));}
  }
 }
 return original_setsockopt(fd,level,option,value,length);
}
int connect(int fd,const struct sockaddr*address,socklen_t length){
 pthread_once(&once,resolve);if(!original_connect){errno=ENOSYS;return -1;}
 int type=0;socklen_t size=sizeof(type);
 if(!address||(address->sa_family!=AF_INET&&address->sa_family!=AF_INET6)||getsockopt(fd,SOL_SOCKET,SO_TYPE,&type,&size)||type!=SOCK_STREAM)return original_connect(fd,address,length);
 if(fd>=0&&fd<16384){struct stat st;if(!fstat(fd,&st))__atomic_store_n(&outgoing[fd],(uint64_t)st.st_ino,__ATOMIC_RELEASE);}
 struct timeval timeout={2,0};original_setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));original_setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
 int flags=fcntl(fd,F_GETFL);
 if(flags<0||(flags&O_NONBLOCK)||fcntl(fd,F_SETFL,flags|O_NONBLOCK))return original_connect(fd,address,length);
 int result=original_connect(fd,address,length),error=errno;
 if(result<0&&(error==EINPROGRESS||error==EINTR||error==EALREADY)){
  long long start=milliseconds(),end=start+1000;
  if(start<0){error=EIO;result=-1;}
  else for(;;){
   long long now=milliseconds();if(now<0){error=EIO;result=-1;break;}long long left=end-now;if(left<=0){error=ETIMEDOUT;result=-1;break;}
   struct pollfd p={fd,POLLOUT,0};int ready=poll(&p,1,(int)left);
   if(ready<0&&errno==EINTR)continue;
   if(ready<=0){error=ready==0?ETIMEDOUT:errno;result=-1;break;}
   error=0;size=sizeof(error);if(getsockopt(fd,SOL_SOCKET,SO_ERROR,&error,&size))error=errno;result=error?-1:0;break;
  }
 }
 int saved=error;if(fcntl(fd,F_SETFL,flags)&&result==0){saved=errno;result=-1;}errno=saved;return result;
}
