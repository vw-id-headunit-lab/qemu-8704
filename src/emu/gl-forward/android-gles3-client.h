#include <EGL/egl.h>
static uint64_t me3_call(u32 fn,const uint64_t *args,const void *data,u32 bytes,void *out,u32 capacity,int sync){
 uint32_t h[4]={fn,bytes,capacity,0};uint64_t values[12]={0};if(args)memcpy(values,args,sizeof(values));
 if(bytes>64*1024*1024-112||capacity>1024*1024)transport_failed();uint32_t packed_bytes=0;unsigned char *packed=!sync&&(fn==71||fn==72)?me_bulk_pack(data,bytes,&packed_bytes):NULL;
 rec(packed?203:(sync?201:202),112+(packed?packed_bytes:bytes));PART(h,16);PART(values,96);if(bytes)PART(packed?packed:data,packed?packed_bytes:bytes);free(packed);
 if(!sync)return 0;struct {uint64_t value;uint32_t bytes,reserved;} reply;
 recv_bytes(&reply,sizeof(reply),0);if(reply.bytes>capacity||reply.reserved)transport_failed();if(reply.bytes&&out)recv_bytes(out,reply.bytes,1);else if(reply.bytes){unsigned char scratch[256];u32 left=reply.bytes;while(left){u32 n=left>256?256:left;recv_bytes(scratch,n,0);left-=n;}unlock_record();}else unlock_record();return reply.value;
}
#define ME3_ARGS(...) (uint64_t[12]){__VA_ARGS__}
void glBindBufferBase(u32 x0, u32 x1, u32 x2){me3_call(1,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2),NULL,0,NULL,0,0);}
void glBindBufferRange(u32 x0, u32 x1, u32 x2, intptr_t x3, intptr_t x4){me3_call(2,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4),NULL,0,NULL,0,0);}
void glBindVertexArray(u32 x0){me3_call(3,ME3_ARGS((uint64_t)x0),NULL,0,NULL,0,0);}
void glBindTransformFeedback(u32 x0, u32 x1){me3_call(4,ME3_ARGS((uint64_t)x0,(uint64_t)x1),NULL,0,NULL,0,0);}
void glUniformBlockBinding(u32 x0, u32 x1, u32 x2){me3_call(5,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2),NULL,0,NULL,0,0);}
void glTexStorage2D(u32 x0, i32 x1, u32 x2, i32 x3, i32 x4){me3_call(6,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4),NULL,0,NULL,0,0);}
void glTexStorage3D(u32 x0, i32 x1, u32 x2, i32 x3, i32 x4, i32 x5){me3_call(7,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4,(uint64_t)x5),NULL,0,NULL,0,0);}
void glRenderbufferStorageMultisample(u32 x0, i32 x1, u32 x2, i32 x3, i32 x4){me3_call(8,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4),NULL,0,NULL,0,0);}
void glBlitFramebuffer(i32 x0, i32 x1, i32 x2, i32 x3, i32 x4, i32 x5, i32 x6, i32 x7, u32 x8, u32 x9){me3_call(9,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4,(uint64_t)x5,(uint64_t)x6,(uint64_t)x7,(uint64_t)x8,(uint64_t)x9),NULL,0,NULL,0,0);}
void glFramebufferTextureLayer(u32 x0, u32 x1, u32 x2, i32 x3, i32 x4){me3_call(10,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4),NULL,0,NULL,0,0);}
void glDrawArraysInstanced(u32 x0, i32 x1, i32 x2, i32 x3){me3_call(11,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3),NULL,0,NULL,0,0);}
void glDrawElementsInstanced(u32 x0, i32 x1, u32 x2, const void * x3, i32 x4){me3_call(12,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uintptr_t)x3,(uint64_t)x4),NULL,0,NULL,0,0);}
void glDrawRangeElements(u32 x0, u32 x1, u32 x2, i32 x3, u32 x4, const void * x5){me3_call(13,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4,(uintptr_t)x5),NULL,0,NULL,0,0);}
void glCopyBufferSubData(u32 x0, u32 x1, intptr_t x2, intptr_t x3, intptr_t x4){me3_call(14,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4),NULL,0,NULL,0,0);}
void glCopyTexSubImage3D(u32 x0, i32 x1, i32 x2, i32 x3, i32 x4, i32 x5, i32 x6, i32 x7, i32 x8){me3_call(15,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4,(uint64_t)x5,(uint64_t)x6,(uint64_t)x7,(uint64_t)x8),NULL,0,NULL,0,0);}
void glBeginQuery(u32 x0, u32 x1){me3_call(16,ME3_ARGS((uint64_t)x0,(uint64_t)x1),NULL,0,NULL,0,0);}
void glEndQuery(u32 x0){me3_call(17,ME3_ARGS((uint64_t)x0),NULL,0,NULL,0,0);}
void glBeginTransformFeedback(u32 x0){me3_call(18,ME3_ARGS((uint64_t)x0),NULL,0,NULL,0,0);}
void glEndTransformFeedback(void){me3_call(19,ME3_ARGS(),NULL,0,NULL,0,0);}
void glPauseTransformFeedback(void){me3_call(20,ME3_ARGS(),NULL,0,NULL,0,0);}
void glResumeTransformFeedback(void){me3_call(21,ME3_ARGS(),NULL,0,NULL,0,0);}
void glVertexAttribIPointer(u32 x0, i32 x1, u32 x2, i32 x3, const void * x4){me3_call(22,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uintptr_t)x4),NULL,0,NULL,0,0);}
void glVertexAttribI4i(u32 x0, i32 x1, i32 x2, i32 x3, i32 x4){me3_call(23,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4),NULL,0,NULL,0,0);}
void glVertexAttribI4ui(u32 x0, u32 x1, u32 x2, u32 x3, u32 x4){me3_call(24,ME3_ARGS((uint64_t)x0,(uint64_t)x1,(uint64_t)x2,(uint64_t)x3,(uint64_t)x4),NULL,0,NULL,0,0);}
void glUniform1ui(i32 location,u32 x0){me3_call(25,ME3_ARGS(location,x0),NULL,0,NULL,0,0);}
void glUniform2ui(i32 location,u32 x0,u32 x1){me3_call(26,ME3_ARGS(location,x0,x1),NULL,0,NULL,0,0);}
void glUniform3ui(i32 location,u32 x0,u32 x1,u32 x2){me3_call(27,ME3_ARGS(location,x0,x1,x2),NULL,0,NULL,0,0);}
void glUniform4ui(i32 location,u32 x0,u32 x1,u32 x2,u32 x3){me3_call(28,ME3_ARGS(location,x0,x1,x2,x3),NULL,0,NULL,0,0);}
void glGenVertexArrays(i32 count,u32 *objects){if(count<0||count>4096||!objects)transport_failed();for(i32 i=0;i<count;i++)objects[i]=__sync_add_and_fetch(&g_id,1);me3_call(29,ME3_ARGS(count),objects,count*4,NULL,0,0);}
void glDeleteVertexArrays(i32 count,const u32 *objects){if(count<0||count>4096||(!objects&&count))transport_failed();me3_call(30,ME3_ARGS(count),objects,count*4,NULL,0,0);}
u32 glIsVertexArray(u32 object){return (u32)me3_call(31,ME3_ARGS(object),NULL,0,NULL,0,1);}
void glGenQueries(i32 count,u32 *objects){if(count<0||count>4096||!objects)transport_failed();for(i32 i=0;i<count;i++)objects[i]=__sync_add_and_fetch(&g_id,1);me3_call(32,ME3_ARGS(count),objects,count*4,NULL,0,0);}
void glDeleteQueries(i32 count,const u32 *objects){if(count<0||count>4096||(!objects&&count))transport_failed();me3_call(33,ME3_ARGS(count),objects,count*4,NULL,0,0);}
u32 glIsQuery(u32 object){return (u32)me3_call(34,ME3_ARGS(object),NULL,0,NULL,0,1);}
void glGenTransformFeedbacks(i32 count,u32 *objects){if(count<0||count>4096||!objects)transport_failed();for(i32 i=0;i<count;i++)objects[i]=__sync_add_and_fetch(&g_id,1);me3_call(35,ME3_ARGS(count),objects,count*4,NULL,0,0);}
void glDeleteTransformFeedbacks(i32 count,const u32 *objects){if(count<0||count>4096||(!objects&&count))transport_failed();me3_call(36,ME3_ARGS(count),objects,count*4,NULL,0,0);}
u32 glIsTransformFeedback(u32 object){return (u32)me3_call(37,ME3_ARGS(object),NULL,0,NULL,0,1);}
void glGetIntegeri_v(u32 x0,u32 x1,i32 *values){i32 result=0;me3_call(38,ME3_ARGS(x0,x1),NULL,0,&result,sizeof(result),1);if(values)*values=result;}
void glGetInteger64i_v(u32 x0,u32 x1,int64_t *values){int64_t result=0;me3_call(39,ME3_ARGS(x0,x1),NULL,0,&result,sizeof(result),1);if(values)*values=result;}
void glGetQueryiv(u32 x0,u32 x1,i32 *values){i32 result=0;me3_call(40,ME3_ARGS(x0,x1),NULL,0,&result,sizeof(result),1);if(values)*values=result;}
void glGetQueryObjectuiv(u32 x0,u32 x1,u32 *values){u32 result=0;me3_call(41,ME3_ARGS(x0,x1),NULL,0,&result,sizeof(result),1);if(values)*values=result;}
void glUniform1uiv(i32 location,i32 count,const u32 *values){if(count<0||count>16384)transport_failed();me3_call(42,ME3_ARGS(location,count),values,count*4,NULL,0,0);}
void glUniform2uiv(i32 location,i32 count,const u32 *values){if(count<0||count>16384)transport_failed();me3_call(43,ME3_ARGS(location,count),values,count*8,NULL,0,0);}
void glUniform3uiv(i32 location,i32 count,const u32 *values){if(count<0||count>16384)transport_failed();me3_call(44,ME3_ARGS(location,count),values,count*12,NULL,0,0);}
void glUniform4uiv(i32 location,i32 count,const u32 *values){if(count<0||count>16384)transport_failed();me3_call(45,ME3_ARGS(location,count),values,count*16,NULL,0,0);}
void glUniformMatrix2x3fv(i32 location,i32 count,u32 transpose,const float *values){if(count<0||count>16384)transport_failed();me3_call(46,ME3_ARGS(location,count,transpose),values,count*24,NULL,0,0);}
void glUniformMatrix2x4fv(i32 location,i32 count,u32 transpose,const float *values){if(count<0||count>16384)transport_failed();me3_call(47,ME3_ARGS(location,count,transpose),values,count*32,NULL,0,0);}
void glUniformMatrix3x2fv(i32 location,i32 count,u32 transpose,const float *values){if(count<0||count>16384)transport_failed();me3_call(48,ME3_ARGS(location,count,transpose),values,count*24,NULL,0,0);}
void glUniformMatrix3x4fv(i32 location,i32 count,u32 transpose,const float *values){if(count<0||count>16384)transport_failed();me3_call(49,ME3_ARGS(location,count,transpose),values,count*48,NULL,0,0);}
void glUniformMatrix4x2fv(i32 location,i32 count,u32 transpose,const float *values){if(count<0||count>16384)transport_failed();me3_call(50,ME3_ARGS(location,count,transpose),values,count*32,NULL,0,0);}
void glUniformMatrix4x3fv(i32 location,i32 count,u32 transpose,const float *values){if(count<0||count>16384)transport_failed();me3_call(51,ME3_ARGS(location,count,transpose),values,count*48,NULL,0,0);}
void glClearBufferfv(u32 buffer,i32 drawbuffer,const float *values){u32 n=buffer==0x1800?4:1;me3_call(52,ME3_ARGS(buffer,drawbuffer),values,n*4,NULL,0,0);}
void glClearBufferiv(u32 buffer,i32 drawbuffer,const i32 *values){u32 n=buffer==0x1800?4:1;me3_call(53,ME3_ARGS(buffer,drawbuffer),values,n*4,NULL,0,0);}
void glClearBufferuiv(u32 buffer,i32 drawbuffer,const u32 *values){u32 n=buffer==0x1800?4:1;me3_call(54,ME3_ARGS(buffer,drawbuffer),values,n*4,NULL,0,0);}
void glClearBufferfi(u32 buffer,i32 drawbuffer,float depth,i32 stencil){u32 d;memcpy(&d,&depth,4);me3_call(55,ME3_ARGS(buffer,drawbuffer,d,stencil),NULL,0,NULL,0,0);}
void glInvalidateFramebuffer(u32 target,i32 count,const u32 *attachments){if(count<0||count>4096)transport_failed();me3_call(56,ME3_ARGS(target,count),attachments,count*4,NULL,0,0);}
void glInvalidateSubFramebuffer(u32 target,i32 count,const u32 *attachments,i32 x,i32 y,i32 width,i32 height){if(count<0||count>4096)transport_failed();me3_call(57,ME3_ARGS(target,count,x,y,width,height),attachments,count*4,NULL,0,0);}
u32 glGetUniformBlockIndex(u32 program,const char *name){u32 n=strlen(name)+1;return me3_call(58,ME3_ARGS(program),name,n,NULL,0,1);}
i32 glGetFragDataLocation(u32 program,const char *name){u32 n=strlen(name)+1;return me3_call(59,ME3_ARGS(program),name,n,NULL,0,1);}
const unsigned char *glGetStringi(u32 name,u32 index){
 struct Cache {u32 name,index;EGLContext context;char *text;struct Cache *next;};static __thread struct Cache *cache;EGLContext context=eglGetCurrentContext();
 for(struct Cache *c=cache;c;c=c->next)if(c->name==name&&c->index==index&&c->context==context)return(const unsigned char*)c->text;
 char value[4096]={0};
 if(name==0x1f03){const char *p=glGetString(name);u32 i=0;while(p&&*p){while(*p==' ')p++;if(!*p)break;const char *end=strchr(p,' ');size_t n=end?(size_t)(end-p):strlen(p);if(i++==index){if(n>=sizeof(value))transport_failed();memcpy(value,p,n);break;}p=end;}if(!value[0]){android_gl_set_error(0x0501);return NULL;}}
 else{uint64_t valid=me3_call(60,ME3_ARGS(name,index),NULL,0,value,sizeof(value),1);if(!valid)return NULL;}
 struct Cache *c=calloc(1,sizeof(*c));if(!c)transport_failed();c->text=strdup(value);if(!c->text)transport_failed();c->name=name;c->index=index;c->context=context;c->next=cache;cache=c;return(const unsigned char*)c->text;
}
void glGetActiveUniformBlockiv(u32 program,u32 block,u32 pname,i32 *values){i32 out[4096];u32 n=(u32)me3_call(61,ME3_ARGS(program,block,pname),NULL,0,out,sizeof(out),1);if(n>4096)transport_failed();if(values)memcpy(values,out,n*4);}
void glGetActiveUniformsiv(u32 program,i32 count,const u32 *indices,u32 pname,i32 *values){if(count<0||count>4096)transport_failed();me3_call(62,ME3_ARGS(program,count,pname),indices,count*4,values,count*4,1);}
void glGetUniformIndices(u32 program,i32 count,const char *const *names,u32 *indices){if(count<0||count>4096)transport_failed();u32 bytes=0;for(i32 i=0;i<count;i++){size_t n=strlen(names[i])+1;if(n>65536-bytes)transport_failed();bytes+=n;}char *data=malloc(bytes?bytes:1);if(!data)transport_failed();u32 at=0;for(i32 i=0;i<count;i++){u32 n=strlen(names[i])+1;memcpy(data+at,names[i],n);at+=n;}me3_call(63,ME3_ARGS(program,count),data,bytes,indices,count*4,1);free(data);}
void glGetActiveUniformBlockName(u32 program,u32 block,i32 size,i32 *length,char *name){if(size<0||size>65536)transport_failed();unsigned char *out=calloc(1,size+4);if(!out)transport_failed();me3_call(64,ME3_ARGS(program,block,size),NULL,0,out,size+4,1);if(length)memcpy(length,out,4);if(name&&size)memcpy(name,out+4,size);free(out);}
void *glFenceSync(u32 condition,u32 flags){return(void*)(uintptr_t)me3_call(65,ME3_ARGS(condition,flags),NULL,0,NULL,0,1);}
void glDeleteSync(void *sync){me3_call(66,ME3_ARGS((uintptr_t)sync),NULL,0,NULL,0,0);}
u32 glIsSync(void *sync){return me3_call(67,ME3_ARGS((uintptr_t)sync),NULL,0,NULL,0,1);}
u32 glClientWaitSync(void *sync,u32 flags,uint64_t timeout){return me3_call(68,ME3_ARGS((uintptr_t)sync,flags,timeout),NULL,0,NULL,0,1);}
void glWaitSync(void *sync,u32 flags,uint64_t timeout){me3_call(69,ME3_ARGS((uintptr_t)sync,flags,timeout),NULL,0,NULL,0,0);}
void glGetSynciv(void *sync,u32 pname,i32 size,i32 *length,i32 *values){if(size<0||size>4096)transport_failed();i32 out[4097]={0};me3_call(70,ME3_ARGS((uintptr_t)sync,pname,size),NULL,0,out,(size+1)*4,1);if(length)*length=out[0];if(values&&out[0]>0&&out[0]<=size)memcpy(values,out+1,out[0]*4);}

static u32 me3_pixel_span(u32 format,u32 type,i32 width,i32 height,i32 depth){
 if(width<=0||height<=0||depth<=0)return 0;u32 channels=format==0x1908||format==0x8d99||format==0x80e1?4:format==0x1907||format==0x8d98?3:format==0x8227||format==0x8228||format==0x190a?2:1,scalar;
 switch(type){case 0x1400:case 0x1401:scalar=channels;break;case 0x1402:case 0x1403:case 0x140b:case 0x8d61:scalar=channels*2;break;case 0x1404:case 0x1405:case 0x1406:scalar=channels*4;break;case 0x8363:case 0x8033:case 0x8034:scalar=2;break;case 0x8368:case 0x8c3b:case 0x8c3e:case 0x84fa:scalar=4;break;case 0x8dad:scalar=8;break;default:return 0;}
 u32 names[6]={0x0cf5,0x0cf2,0x806e,0x0cf4,0x0cf3,0x806d};i32 state[6];if(!meb_gl_get_integers(6,names,state))transport_failed();i32 alignment=state[0],row=state[1],image=state[2],skipx=state[3],skipy=state[4],skipz=state[5];
 if(alignment<1||alignment>8||row<0||image<0||skipx<0||skipy<0||skipz<0)transport_failed();uint64_t stride=((uint64_t)(row?row:width)*scalar+alignment-1)&~(uint64_t)(alignment-1),plane=stride*(image?image:height),total=(uint64_t)skipz*plane+(uint64_t)skipy*stride+(uint64_t)skipx*scalar+(uint64_t)(depth-1)*plane+(uint64_t)(height-1)*stride+(uint64_t)width*scalar;
 if(total>64*1024*1024-112)transport_failed();return(u32)total;
}
static void me3_glTexImage2D(u32 target,i32 level,i32 internal,i32 width,i32 height,i32 border,u32 format,u32 type,const void *pixels){i32 pbo=0;glGetIntegerv(0x88ef,&pbo);uint64_t args[12]={target,level,internal,width,height,border,format,type,0,0,0,0};args[10]=(uintptr_t)pixels;args[11]=pbo!=0;u32 n=(!pbo&&pixels)?me3_pixel_span(format,type,width,height,1):0;me3_call(71,args,n?pixels:NULL,n,NULL,0,0);}
static void me3_glTexSubImage2D(u32 target,i32 level,i32 x,i32 y,i32 width,i32 height,u32 format,u32 type,const void *pixels){i32 pbo=0;glGetIntegerv(0x88ef,&pbo);uint64_t args[12]={target,level,x,y,width,height,format,type,0,0,0,0};args[10]=(uintptr_t)pixels;args[11]=pbo!=0;u32 n=(!pbo&&pixels)?me3_pixel_span(format,type,width,height,1):0;me3_call(72,args,n?pixels:NULL,n,NULL,0,0);}
void glTexImage3D(u32 target,i32 level,i32 internal,i32 width,i32 height,i32 depth,i32 border,u32 format,u32 type,const void *pixels){i32 pbo=0;glGetIntegerv(0x88ef,&pbo);uint64_t args[12]={target,level,internal,width,height,depth,border,format,type,0,0,0};args[10]=(uintptr_t)pixels;args[11]=pbo!=0;u32 n=(!pbo&&pixels)?me3_pixel_span(format,type,width,height,depth):0;me3_call(73,args,n?pixels:NULL,n,NULL,0,0);}
void glTexSubImage3D(u32 target,i32 level,i32 x,i32 y,i32 z,i32 width,i32 height,i32 depth,u32 format,u32 type,const void *pixels){i32 pbo=0;glGetIntegerv(0x88ef,&pbo);uint64_t args[12]={target,level,x,y,z,width,height,depth,format,type,0,0};args[10]=(uintptr_t)pixels;args[11]=pbo!=0;u32 n=(!pbo&&pixels)?me3_pixel_span(format,type,width,height,depth):0;me3_call(74,args,n?pixels:NULL,n,NULL,0,0);}
void glCompressedTexImage2D(u32 target,i32 level,u32 internal,i32 width,i32 height,i32 border,i32 size,const void *pixels){if(size<0||size>64*1024*1024-112)transport_failed();i32 pbo=0;glGetIntegerv(0x88ef,&pbo);uint64_t args[12]={target,level,internal,width,height,border,size,0,0,0,0,0};args[10]=(uintptr_t)pixels;args[11]=pbo!=0;me3_call(75,args,(!pbo&&pixels)?pixels:NULL,(!pbo&&pixels)?size:0,NULL,0,0);}
void glCompressedTexSubImage2D(u32 target,i32 level,i32 x,i32 y,i32 width,i32 height,u32 format,i32 size,const void *pixels){if(size<0||size>64*1024*1024-112)transport_failed();i32 pbo=0;glGetIntegerv(0x88ef,&pbo);uint64_t args[12]={target,level,x,y,width,height,format,size,0,0,0,0};args[10]=(uintptr_t)pixels;args[11]=pbo!=0;me3_call(76,args,(!pbo&&pixels)?pixels:NULL,(!pbo&&pixels)?size:0,NULL,0,0);}
void glCompressedTexImage3D(u32 target,i32 level,u32 internal,i32 width,i32 height,i32 depth,i32 border,i32 size,const void *pixels){if(size<0||size>64*1024*1024-112)transport_failed();i32 pbo=0;glGetIntegerv(0x88ef,&pbo);uint64_t args[12]={target,level,internal,width,height,depth,border,size,0,0,0,0};args[10]=(uintptr_t)pixels;args[11]=pbo!=0;me3_call(77,args,(!pbo&&pixels)?pixels:NULL,(!pbo&&pixels)?size:0,NULL,0,0);}
void glCompressedTexSubImage3D(u32 target,i32 level,i32 x,i32 y,i32 z,i32 width,i32 height,i32 depth,u32 format,i32 size,const void *pixels){if(size<0||size>64*1024*1024-112)transport_failed();i32 pbo=0;glGetIntegerv(0x88ef,&pbo);uint64_t args[12]={target,level,x,y,z,width,height,depth,format,size,0,0};args[10]=(uintptr_t)pixels;args[11]=pbo!=0;me3_call(78,args,(!pbo&&pixels)?pixels:NULL,(!pbo&&pixels)?size:0,NULL,0,0);}
void glProgramBinary(u32 program,u32 format,const void *binary,i32 length){if(length<0||length>64*1024*1024-112)transport_failed();me3_call(79,ME3_ARGS(program,format,length),binary,length,NULL,0,0);}
void glCopyTexImage2D(u32 x0,i32 x1,u32 x2,i32 x3,i32 x4,i32 x5,i32 x6,i32 x7){me3_call(80,ME3_ARGS(x0,x1,x2,x3,x4,x5,x6,x7),NULL,0,NULL,0,0);}
void glCopyTexSubImage2D(u32 x0,i32 x1,i32 x2,i32 x3,i32 x4,i32 x5,i32 x6,i32 x7){me3_call(81,ME3_ARGS(x0,x1,x2,x3,x4,x5,x6,x7),NULL,0,NULL,0,0);}
void glVertexAttribI4iv(u32 index,const i32 *values){me3_call(82,ME3_ARGS(index),values,16,NULL,0,0);}
void glGetVertexAttribIiv(u32 index,u32 pname,i32 *values){i32 out[4]={0};u32 n=pname==0x8626?4:1;me3_call(83,ME3_ARGS(index,pname),NULL,0,out,n*4,1);if(values)memcpy(values,out,n*4);}
void glVertexAttribI4uiv(u32 index,const u32 *values){me3_call(84,ME3_ARGS(index),values,16,NULL,0,0);}
void glGetVertexAttribIuiv(u32 index,u32 pname,u32 *values){u32 out[4]={0};u32 n=pname==0x8626?4:1;me3_call(85,ME3_ARGS(index,pname),NULL,0,out,n*4,1);if(values)memcpy(values,out,n*4);}



u32 glIsBuffer(u32 object){return me3_call(86,ME3_ARGS(object),NULL,0,NULL,0,1);}
u32 glIsFramebuffer(u32 object){return me3_call(87,ME3_ARGS(object),NULL,0,NULL,0,1);}
u32 glIsRenderbuffer(u32 object){return me3_call(88,ME3_ARGS(object),NULL,0,NULL,0,1);}
u32 glIsTexture(u32 object){return me3_call(89,ME3_ARGS(object),NULL,0,NULL,0,1);}
void glReleaseShaderCompiler(void){me3_call(90,NULL,NULL,0,NULL,0,0);}
void glValidateProgram(u32 program){me3_call(91,ME3_ARGS(program),NULL,0,NULL,0,0);}
void glSampleCoverage(float value,u32 invert){u32 bits;memcpy(&bits,&value,4);me3_call(92,ME3_ARGS(bits,invert),NULL,0,NULL,0,0);}
void glGetUniformfv(u32 program,i32 location,float *values){float out[16]={0};u32 n=me3_call(93,ME3_ARGS(program,location),NULL,0,out,sizeof(out),1);if(n>16)transport_failed();if(values)memcpy(values,out,n*4);}
void glGetUniformiv(u32 program,i32 location,i32 *values){i32 out[16]={0};u32 n=me3_call(94,ME3_ARGS(program,location),NULL,0,out,sizeof(out),1);if(n>16)transport_failed();if(values)memcpy(values,out,n*4);}
void glGetUniformuiv(u32 program,i32 location,u32 *values){u32 out[16]={0};u32 n=me3_call(95,ME3_ARGS(program,location),NULL,0,out,sizeof(out),1);if(n>16)transport_failed();if(values)memcpy(values,out,n*4);}
void glGetVertexAttribiv(u32 index,u32 pname,i32 *values){i32 out[4]={0};u32 n=me3_call(96,ME3_ARGS(index,pname),NULL,0,out,sizeof(out),1);if(n>4)transport_failed();if(values)memcpy(values,out,n*4);}
void glGetVertexAttribfv(u32 index,u32 pname,float *values){float out[4]={0};u32 n=me3_call(97,ME3_ARGS(index,pname),NULL,0,out,sizeof(out),1);if(n>4)transport_failed();if(values)memcpy(values,out,n*4);}
void glGetVertexAttribPointerv(u32 index,u32 pname,void **value){uint64_t offset=me3_call(98,ME3_ARGS(index,pname),NULL,0,NULL,0,1);if(value)*value=(void*)(uintptr_t)offset;}
void glGetFramebufferAttachmentParameteriv(u32 target,u32 attachment,u32 pname,i32 *value){i32 n=0;me3_call(99,ME3_ARGS(target,attachment,pname),NULL,0,&n,4,1);if(value)*value=n;}
void glGetRenderbufferParameteriv(u32 target,u32 pname,i32 *value){i32 n=0;me3_call(100,ME3_ARGS(target,pname),NULL,0,&n,4,1);if(value)*value=n;}
void glGetInternalformativ(u32 target,u32 format,u32 pname,i32 count,i32 *values){if(count<0||count>4096)transport_failed();me3_call(101,ME3_ARGS(target,format,pname,count),NULL,0,values,count*4,1);}
void glGetAttachedShaders(u32 program,i32 size,i32 *count,u32 *shaders){if(size<0||size>4096)transport_failed();u32 out[4097]={0};me3_call(102,ME3_ARGS(program,size),NULL,0,out,(size+1)*4,1);if(out[0]>(u32)size)transport_failed();if(count)*count=out[0];if(shaders)memcpy(shaders,out+1,out[0]*4);}
void glGetShaderSource(u32 shader,i32 size,i32 *length,char *source){if(size<0||size>65536)transport_failed();char *out=calloc(1,size+4);if(!out)transport_failed();me3_call(103,ME3_ARGS(shader,size),NULL,0,out,size+4,1);if(length)memcpy(length,out,4);if(source&&size)memcpy(source,out+4,size);free(out);}
void glTransformFeedbackVaryings(u32 program,i32 count,const char *const *names,u32 mode){if(count<0||count>4096)transport_failed();u32 n=0;for(i32 i=0;i<count;i++){size_t a=strlen(names[i])+1;if(a>65536-n)transport_failed();n+=a;}char *data=malloc(n?n:1);if(!data)transport_failed();u32 at=0;for(i32 i=0;i<count;i++){u32 a=strlen(names[i])+1;memcpy(data+at,names[i],a);at+=a;}me3_call(104,ME3_ARGS(program,count,mode),data,n,NULL,0,0);free(data);}
void glGetTransformFeedbackVarying(u32 program,u32 index,i32 size,i32 *length,i32 *count,u32 *type,char *name){if(size<0||size>65536)transport_failed();char *out=calloc(1,size+12);if(!out)transport_failed();me3_call(105,ME3_ARGS(program,index,size),NULL,0,out,size+12,1);if(length)memcpy(length,out,4);if(count)memcpy(count,out+4,4);if(type)memcpy(type,out+8,4);if(name&&size)memcpy(name,out+12,size);free(out);}

#undef ME3_ARGS
