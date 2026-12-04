#include <linux/uinput.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <errno.h>
#include <dirent.h>
#include <stdlib.h>
#include <time.h>
static int ui=-1,held=0,tracking=1;
static int transfer(int fd,void *p,size_t n,int writing){char*b=p;while(n){ssize_t k=writing?write(fd,b,n):read(fd,b,n);if(k<0&&errno==EINTR)continue;if(k<=0)return -1;b+=k;n-=k;}return 0;}
static int event(int type,int code,int value){struct input_event e={0};struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);e.time.tv_sec=t.tv_sec;e.time.tv_usec=t.tv_nsec/1000;e.type=type;e.code=code;e.value=value;return transfer(ui,&e,sizeof(e),1);}
static int release(void){if(!held)return 0;int e=event(EV_ABS,ABS_MT_TRACKING_ID,-1)|event(EV_KEY,BTN_TOUCH,0)|event(EV_ABS,ABS_PRESSURE,0)|event(EV_SYN,SYN_REPORT,0);held=0;return e;}
static int create_input(void){ui=open("/dev/uinput",O_WRONLY|O_CLOEXEC);if(ui<0)return -1;
 if(ioctl(ui,UI_SET_EVBIT,EV_KEY)||ioctl(ui,UI_SET_KEYBIT,BTN_TOUCH)||ioctl(ui,UI_SET_EVBIT,EV_ABS)||ioctl(ui,UI_SET_PROPBIT,INPUT_PROP_DIRECT))return -1;
 int codes[]={ABS_X,ABS_Y,ABS_PRESSURE,ABS_MT_SLOT,ABS_MT_TRACKING_ID,ABS_MT_POSITION_X,ABS_MT_POSITION_Y};for(unsigned i=0;i<sizeof(codes)/sizeof(codes[0]);i++)if(ioctl(ui,UI_SET_ABSBIT,codes[i]))return -1;
 struct uinput_user_dev d={0};strcpy(d.name,"MEB HVF Touchscreen");d.id.bustype=BUS_VIRTUAL;d.id.vendor=0x8704;d.id.product=1;d.id.version=1;d.absmax[ABS_X]=d.absmax[ABS_MT_POSITION_X]=1919;d.absmax[ABS_Y]=d.absmax[ABS_MT_POSITION_Y]=1079;d.absmax[ABS_PRESSURE]=255;d.absmax[ABS_MT_TRACKING_ID]=65535;d.absmax[ABS_MT_SLOT]=1;
 if(transfer(ui,&d,sizeof(d),1)||ioctl(ui,UI_DEV_CREATE))return -1;return 0;}
static int port_path(char*out,size_t size){DIR*d=opendir("/sys/class/virtio-ports");if(!d)return -1;struct dirent*e;int found=-1;while((e=readdir(d))){if(e->d_name[0]=='.')continue;char p[512],name[64]={0};snprintf(p,sizeof(p),"/sys/class/virtio-ports/%s/name",e->d_name);int f=open(p,O_RDONLY);if(f<0)continue;int n=read(f,name,sizeof(name)-1);close(f);if(n>0&&strcmp(name,"bench.input\n")==0){snprintf(out,size,"/dev/%s",e->d_name);found=0;break;}}closedir(d);return found;}
int main(void){if(create_input()){perror("MEB_HVF_UINPUT_CREATE");return 1;}char path[512];while(port_path(path,sizeof(path)))usleep(100000);fprintf(stderr,"MEB_HVF_UINPUT_READY=%s\n",path);int fd=open(path,O_RDWR|O_CLOEXEC);if(fd<0){perror("MEB_HVF_INPUT_PORT");return 2;}
 for(;;){uint32_t r[5],ack[4]={0x4d424941,0,0,0};if(transfer(fd,r,sizeof(r),0)){release();usleep(20000);continue;}ack[1]=r[1];int action=r[2];if(r[0]!=0x4d424949||action>3||r[3]>=1920||r[4]>=1080)ack[2]=EINVAL;
 else if(action==0){if(release())ack[2]=EIO;}
 else if((action==1&&held)||(action==2&&!held))ack[2]=EPROTO;
 else {int e=0;if(action==1){held=1;tracking=tracking%65534+1;e|=event(EV_ABS,ABS_MT_SLOT,0)|event(EV_ABS,ABS_MT_TRACKING_ID,tracking)|event(EV_KEY,BTN_TOUCH,1);}
  e|=event(EV_ABS,ABS_X,r[3])|event(EV_ABS,ABS_Y,r[4])|event(EV_ABS,ABS_MT_POSITION_X,r[3])|event(EV_ABS,ABS_MT_POSITION_Y,r[4]);
  if(action==3)e|=release();else e|=event(EV_ABS,ABS_PRESSURE,255)|event(EV_SYN,SYN_REPORT,0);if(e)ack[2]=EIO;
 }ack[3]=held;if(transfer(fd,ack,sizeof(ack),1))release();}
}
