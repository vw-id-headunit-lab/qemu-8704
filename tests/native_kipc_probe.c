#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef void(*ctor_t)(void*,uint16_t,int);
typedef void(*dtor_t)(void*);
typedef long(*send_t)(void*,uint16_t,uint32_t,const char*);
typedef long(*recv_t)(void*,uint16_t*,uint32_t*,char**);
typedef long(*multi_t)(void*,uint16_t*,uint16_t,uint32_t,const char*);
static void*sym(void *lib,const char *name){void *p=dlsym(lib,name);if(!p){fprintf(stderr,"symbol missing: %s\n",name);exit(3);}return p;}
int main(int argc,char **argv){
 if(argc<3)return 3;int channel=atoi(argv[2]);
 void *lib=dlopen("/lge/app_ro/lib64/libkipc.so",RTLD_NOW|RTLD_LOCAL);if(!lib){fprintf(stderr,"dlopen: %s\n",dlerror());return 3;}
 ctor_t ctor=(ctor_t)sym(lib,"_ZN4kipc9InterfaceC1Etb");dtor_t dtor=(dtor_t)sym(lib,"_ZN4kipc9InterfaceD1Ev");send_t send_packet=(send_t)sym(lib,"_ZN4kipc9Interface8send_pktEtjPKc");recv_t receive=(recv_t)sym(lib,"_ZN4kipc9Interface8recv_pktERtRjPPc");multi_t multicast=(multi_t)sym(lib,"_ZN4kipc9Interface8send_pktEPttjPKc");
 union{uint64_t align[9];unsigned char bytes[72];}object;memset(&object,0,sizeof(object));ctor(&object,channel,0);int fd;memcpy(&fd,object.bytes+32,4);
 printf("{\"event\":\"constructed\",\"channel\":%d,\"fd\":%d}\n",channel,fd);fflush(stdout);if(fd<0){dtor(&object);return 2;}
 int result=0;
 if(!strcmp(argv[1],"receive")){
  uint16_t source=0;uint32_t length=0;char *data=0;long status=receive(&object,&source,&length,&data);
  printf("{\"event\":\"received\",\"channel\":%d,\"source\":%u,\"length\":%u,\"status\":%ld,\"payload_match\":%s}\n",channel,source,length,status,status==0&&length==18&&data&&!memcmp(data,"KIPC_UNIT_BYTES_29",18)?"true":"false");
  result=status==0&&length==18&&source==1001&&data&&!memcmp(data,"KIPC_UNIT_BYTES_29",18)?0:1;
 }else if(!strcmp(argv[1],"send")&&argc==4){
  int destination=atoi(argv[3]);errno=0;long status=send_packet(&object,destination,18,"KIPC_UNIT_BYTES_29");printf("{\"event\":\"sent\",\"source\":%d,\"destination\":%d,\"status\":%ld,\"errno\":%d}\n",channel,destination,status,errno);result=status==32?0:1;
 }else if((!strcmp(argv[1],"missing")||!strcmp(argv[1],"unsupported"))&&argc==4){
  errno=0;long status=send_packet(&object,atoi(argv[3]),18,"KIPC_UNIT_BYTES_29");printf("{\"event\":\"unregistered_destination\",\"status\":%ld,\"errno\":%d}\n",status,errno);int library_failed=status<0;
  unsigned char packet[32]={0};uint16_t source=channel,destination=atoi(argv[3]),length=18;uint64_t pointer=(uintptr_t)(packet+14);memcpy(packet,&source,2);memcpy(packet+2,&destination,2);memcpy(packet+4,&length,2);memcpy(packet+6,&pointer,8);memcpy(packet+14,"KIPC_UNIT_BYTES_29",18);
  errno=0;ssize_t raw_status=write(fd,packet,sizeof(packet));int raw_errno=errno;printf("{\"event\":\"unregistered_destination_write\",\"status\":%ld,\"errno\":%d}\n",(long)raw_status,raw_errno);result=library_failed&&raw_status<0&&raw_errno==(!strcmp(argv[1],"unsupported")?EOPNOTSUPP:ENXIO)?0:1;
 }else if(!strcmp(argv[1],"multicast")&&argc==5){
  uint16_t targets[2]={atoi(argv[3]),atoi(argv[4])};errno=0;long status=multicast(&object,targets,2,18,"KIPC_UNIT_BYTES_29");printf("{\"event\":\"multicast_sent\",\"status\":%ld,\"errno\":%d}\n",status,errno);result=status==46?0:1;
 }else result=3;
 fflush(stdout);dtor(&object);dlclose(lib);return result;
}
