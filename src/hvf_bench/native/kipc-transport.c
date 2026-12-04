#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/un.h>
#include <unistd.h>

#define LIMIT 0x6800u
#define DEST_LIMIT 128u
struct context { int fd,control; pid_t owner; unsigned references; uint16_t channel; pthread_mutex_t operation; struct context *next; };
static pthread_mutex_t contexts_lock=PTHREAD_MUTEX_INITIALIZER;
static struct context *contexts;
static void raw_close(int fd){syscall(SYS_close,fd);}
static uint16_t u16(const void *p){uint16_t v;memcpy(&v,p,2);return v;}
static uint64_t u64(const void *p){uint64_t v;memcpy(&v,p,8);return v;}
static void put16(void *p,uint16_t v){memcpy(p,&v,2);}
static void put32(void *p,uint32_t v){memcpy(p,&v,4);}
static struct context *get_context(int fd){
 pthread_mutex_lock(&contexts_lock);struct context *p=contexts;
 while(p&&p->fd!=fd)p=p->next;
 if(p)p->references++;
 pthread_mutex_unlock(&contexts_lock);return p;
}
static void release_context(struct context *p){
 pthread_mutex_lock(&contexts_lock);int dispose=!--p->references;pthread_mutex_unlock(&contexts_lock);
 if(dispose){raw_close(p->control);pthread_mutex_destroy(&p->operation);free(p);}
}
static int reply(int fd,uint64_t *value){
 unsigned char response[12];ssize_t n;
 do n=recv(fd,response,sizeof(response),MSG_TRUNC);while(n<0&&errno==EINTR);
 if(n!=12){if(n>=0)errno=EPROTO;return -1;}
 int32_t error;memcpy(&error,response,4);if(error){errno=error;return -1;}
 if(value)*value=u64(response+4);return 0;
}
static int rpc(struct context *p,const void *request,size_t length,uint64_t *value){
 if(p->owner!=getpid()){errno=EBADF;return -1;}
 pthread_mutex_lock(&p->operation);ssize_t n;
 do n=send(p->control,request,length,MSG_NOSIGNAL);while(n<0&&errno==EINTR);
 int result=n==(ssize_t)length?reply(p->control,value):-1;
 if(n>=0&&n!=(ssize_t)length)errno=EIO;
 int saved=errno;pthread_mutex_unlock(&p->operation);errno=saved;return result;
}
static int connect_socket(const char *path){
 if(strlen(path)>=sizeof(((struct sockaddr_un*)0)->sun_path)){errno=ENAMETOOLONG;return -1;}
 int fd=socket(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0);if(fd<0)return -1;
 struct sockaddr_un address={.sun_family=AF_UNIX};strcpy(address.sun_path,path);
 if(connect(fd,(struct sockaddr*)&address,sizeof(address))<0){int saved=errno;raw_close(fd);errno=saved;return -1;}return fd;
}
static int kipc_open(const char *path,int flags,mode_t mode,int dirfd){
 const char *endpoint=getenv("BENCH_KIPC_SOCKET");
 if(!endpoint||!*endpoint||strcmp(path,"/dev/kipc"))return syscall(SYS_openat,dirfd,path,flags,mode);
 if((flags&O_ACCMODE)!=O_RDWR||(flags&(O_CREAT|O_TRUNC))){errno=EINVAL;return -1;}
 int data=connect_socket(endpoint);if(data<0)return -1;
 unsigned char hello[12]={0};put32(hello,1);uint64_t key=0;
 if(send(data,hello,4,MSG_NOSIGNAL)!=4||reply(data,&key)<0){int saved=errno;raw_close(data);errno=saved;return -1;}
 int control=connect_socket(endpoint);if(control<0){int saved=errno;raw_close(data);errno=saved;return -1;}
 put32(hello,2);memcpy(hello+4,&key,8);
 if(send(control,hello,12,MSG_NOSIGNAL)!=12||reply(control,0)<0){int saved=errno;raw_close(data);raw_close(control);errno=saved;return -1;}
 struct context *p=calloc(1,sizeof(*p));if(!p){raw_close(data);raw_close(control);return -1;}
 p->fd=data;p->control=control;p->owner=getpid();p->references=1;pthread_mutex_init(&p->operation,0);
 pthread_mutex_lock(&contexts_lock);p->next=contexts;contexts=p;pthread_mutex_unlock(&contexts_lock);
 if(flags&O_NONBLOCK)fcntl(data,F_SETFL,fcntl(data,F_GETFL)|O_NONBLOCK);
 return data;
}
int open(const char *path,int flags,...){mode_t mode=0;if(flags&O_CREAT){va_list a;va_start(a,flags);mode=va_arg(a,int);va_end(a);}return kipc_open(path,flags,mode,AT_FDCWD);}
int open64(const char *path,int flags,...){mode_t mode=0;if(flags&O_CREAT){va_list a;va_start(a,flags);mode=va_arg(a,int);va_end(a);}return kipc_open(path,flags,mode,AT_FDCWD);}
int __open_2(const char *path,int flags){return kipc_open(path,flags,0,AT_FDCWD);}
int __open64_2(const char *path,int flags){return kipc_open(path,flags,0,AT_FDCWD);}
int openat(int dirfd,const char *path,int flags,...){mode_t mode=0;if(flags&O_CREAT){va_list a;va_start(a,flags);mode=va_arg(a,int);va_end(a);}return kipc_open(path,flags,mode,dirfd);}
off_t lseek(int fd,off_t offset,int whence){
 struct context *p=get_context(fd);if(!p)return syscall(SYS_lseek,fd,offset,whence);
 if(whence!=SEEK_SET||offset<1||offset>65535){release_context(p);errno=EINVAL;return -1;}
 unsigned char request[6];put32(request,3);put16(request+4,(uint16_t)offset);uint64_t value;
 int status=rpc(p,request,sizeof(request),&value);if(status==0)p->channel=(uint16_t)offset;
 int saved=errno;release_context(p);errno=saved;return status<0?-1:(off_t)value;
}
off64_t lseek64(int fd,off64_t offset,int whence){return lseek(fd,offset,whence);}
ssize_t write(int fd,const void *buffer,size_t count){
 struct context *p=get_context(fd);if(!p)return syscall(SYS_write,fd,buffer,count);
 const unsigned char *bytes=buffer;uint16_t targets[DEST_LIMIT];unsigned destinations=1;size_t header=14;
 int error=0;if(count<14){error=EINVAL;goto done;}
 uint16_t source=u16(bytes),destination=u16(bytes+2),length=u16(bytes+4);
 if(length>LIMIT||source!=p->channel||!source){error=EINVAL;goto done;}
 if(destination==6001){
  if(count<24){error=EINVAL;goto done;}destinations=u16(bytes+6);header=24+2*destinations;
  if(!destinations||destinations>DEST_LIMIT||count!=header+length||u64(bytes+8)!=(uintptr_t)(bytes+24)||u64(bytes+16)!=(uintptr_t)(bytes+header)){error=EINVAL;goto done;}
  memcpy(targets,bytes+24,2*destinations);
 }else{
  if(count!=14u+length||u64(bytes+6)!=(uintptr_t)(bytes+14)){error=EINVAL;goto done;}targets[0]=destination;
 }
 unsigned char packet[12+2*DEST_LIMIT+LIMIT];put32(packet,4);put16(packet+4,source);put16(packet+6,destinations);put32(packet+8,length);memcpy(packet+12,targets,2*destinations);memcpy(packet+12+2*destinations,bytes+header,length);
 if(rpc(p,packet,12+2*destinations+length,0)<0){error=errno;goto done;}
 release_context(p);return count;
 done:release_context(p);errno=error;return -1;
}
int ioctl(int fd,unsigned long request,...){
 struct context *p=get_context(fd);if(p){release_context(p);errno=ENOTTY;return -1;}
 va_list a;va_start(a,request);void *arg=va_arg(a,void*);va_end(a);
 return syscall(SYS_ioctl,fd,request,arg);
}
int close(int fd){
 pthread_mutex_lock(&contexts_lock);struct context **slot=&contexts;
 while(*slot&&(*slot)->fd!=fd)slot=&(*slot)->next;
 struct context *p=*slot;if(p)*slot=p->next;pthread_mutex_unlock(&contexts_lock);
 int status=syscall(SYS_close,fd),saved=errno;if(p)release_context(p);errno=saved;return status;
}
