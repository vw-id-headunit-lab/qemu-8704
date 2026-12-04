static uint32_t me3_name(uint32_t pid,uint32_t tid,GLuint native,unsigned kind){
 if(!native)return 0;struct ME_Owner *o=me_owner(pid,0);struct ME_Thread *t=me_thread(pid,tid,0);if(o&&t)for(unsigned i=o->name_count;i>1;i--){struct ME_ObjectName *n=&o->object_names[i-1];if(n->native==native&&n->kind==kind&&((kind==5||kind==7||kind==9)?n->context==t->context:n->group==me_context_group(pid,tid)))return i-1;}return UINT32_MAX;
}
static GLint me3_uniform_width(GLuint program,GLint location){
 GLint count=0,max=0;glGetProgramiv(program,GL_ACTIVE_UNIFORMS,&count);glGetProgramiv(program,GL_ACTIVE_UNIFORM_MAX_LENGTH,&max);if(max<=0||max>65536)return 1;char *name=malloc(max);if(!name)return 1;GLint width=1;
 for(GLint i=0;i<count;i++){GLsizei n=0;GLint size=0;GLenum type=0;glGetActiveUniform(program,i,max,&n,&size,&type,name);GLint base=glGetUniformLocation(program,name);if(base>=0&&location>=base&&location<base+size){switch(type){case GL_FLOAT_VEC2:case GL_INT_VEC2:case GL_UNSIGNED_INT_VEC2:case GL_BOOL_VEC2:width=2;break;case GL_FLOAT_VEC3:case GL_INT_VEC3:case GL_UNSIGNED_INT_VEC3:case GL_BOOL_VEC3:width=3;break;case GL_FLOAT_VEC4:case GL_INT_VEC4:case GL_UNSIGNED_INT_VEC4:case GL_BOOL_VEC4:case GL_FLOAT_MAT2:width=4;break;case GL_FLOAT_MAT2x3:case GL_FLOAT_MAT3x2:width=6;break;case GL_FLOAT_MAT2x4:case GL_FLOAT_MAT4x2:width=8;break;case GL_FLOAT_MAT3:width=9;break;case GL_FLOAT_MAT3x4:case GL_FLOAT_MAT4x3:width=12;break;case GL_FLOAT_MAT4:width=16;break;}break;}}
 free(name);return width;
}
static uint64_t me3_pixel_span_host(GLenum format,GLenum type,GLsizei w,GLsizei h,GLsizei d){
 if(w<=0||h<=0||d<=0)return 0;uint64_t channels=format==GL_RGBA||format==GL_RGBA_INTEGER||format==0x80e1?4:format==GL_RGB||format==GL_RGB_INTEGER?3:format==GL_RG||format==GL_RG_INTEGER||format==GL_LUMINANCE_ALPHA?2:1,scalar;
 switch(type){case GL_BYTE:case GL_UNSIGNED_BYTE:scalar=channels;break;case GL_SHORT:case GL_UNSIGNED_SHORT:case GL_HALF_FLOAT:case 0x8d61:scalar=channels*2;break;case GL_INT:case GL_UNSIGNED_INT:case GL_FLOAT:scalar=channels*4;break;case GL_UNSIGNED_SHORT_5_6_5:case GL_UNSIGNED_SHORT_4_4_4_4:case GL_UNSIGNED_SHORT_5_5_5_1:scalar=2;break;case GL_UNSIGNED_INT_2_10_10_10_REV:case GL_UNSIGNED_INT_10F_11F_11F_REV:case GL_UNSIGNED_INT_5_9_9_9_REV:case GL_UNSIGNED_INT_24_8:scalar=4;break;case GL_FLOAT_32_UNSIGNED_INT_24_8_REV:scalar=8;break;default:return 0;}
 GLint alignment=4,row=0,image=0,x=0,y=0,z=0;glGetIntegerv(GL_UNPACK_ALIGNMENT,&alignment);glGetIntegerv(GL_UNPACK_ROW_LENGTH,&row);glGetIntegerv(GL_UNPACK_IMAGE_HEIGHT,&image);glGetIntegerv(GL_UNPACK_SKIP_PIXELS,&x);glGetIntegerv(GL_UNPACK_SKIP_ROWS,&y);glGetIntegerv(GL_UNPACK_SKIP_IMAGES,&z);
 if(alignment<1||alignment>8||row<0||image<0||x<0||y<0||z<0)return UINT64_MAX;
 uint64_t stride=((uint64_t)(row?row:w)*scalar+alignment-1)&~(uint64_t)(alignment-1),plane=stride*(image?image:h);return(uint64_t)z*plane+(uint64_t)y*stride+(uint64_t)x*scalar+(uint64_t)(d-1)*plane+(uint64_t)(h-1)*stride+(uint64_t)w*scalar;
}
struct ME3Sync {uint32_t pid,group,token;GLsync native;};
static struct ME3Sync me3_syncs[4096];static unsigned me3_sync_count;
static int me3_valid(uint32_t op,uint32_t len,const uint8_t *p){
 if(len<112||u32(p,4)!=len-112||u32(p,8)>1024*1024||u32(p,12)||(op==202&&u32(p,8)))return 0;
 switch(u32(p,0)){case 1:case 2:case 3:case 4:case 5:case 6:case 7:case 8:case 9:case 10:case 11:case 12:case 13:case 14:case 15:case 16:case 17:case 18:case 19:case 20:case 21:case 22:case 23:case 24:case 25:case 26:case 27:case 28:case 29:case 30:case 31:case 32:case 33:case 34:case 35:case 36:case 37:case 38:case 39:case 40:case 41:case 42:case 43:case 44:case 45:case 46:case 47:case 48:case 49:case 50:case 51:case 52:case 53:case 54:case 55:case 56:case 57:case 58:case 59:case 60:case 61:case 62:case 63:case 64:case 65:case 66:case 67:case 68:case 69:case 70:case 71:case 72:case 73:case 74:case 75:case 76:case 77:case 78:case 79:case 80:case 81:case 82:case 83:case 84:case 85:case 86:case 87:case 88:case 89:case 90:case 91:case 92:case 93:case 94:case 95:case 96:case 97:case 98:case 99:case 100:case 101:case 102:case 103:case 104:case 105:return 1; default:return 0;}
}
static int me3_dispatch(uint32_t pid,uint32_t tid,uint32_t opcode,const uint8_t *p){
 uint32_t fn=u32(p,0),input=u32(p,4),capacity=u32(p,8),bytes=0;uint64_t a[12],result=0;memcpy(a,p+16,96);const uint8_t *data=p+112;uint8_t *out=calloc(capacity?capacity:1,1);if(!out)return 0;
#define REQUIRE(x) do{if(!(x)){free(out);return 0;}}while(0)
#define UI(i) ((GLuint)a[i])
#define SI(i) ((GLint)(int64_t)a[i])
#define OB(i) M((uint32_t)a[i])
#define LI(i) ((GLintptr)(int64_t)a[i])
 switch(fn){case 1:{REQUIRE(input==0);glBindBufferBase(UI(0),UI(1),OB(2));break;}
case 2:{REQUIRE(input==0);glBindBufferRange(UI(0),UI(1),OB(2),LI(3),LI(4));break;}
case 3:{REQUIRE(input==0);glBindVertexArray(OB(0));break;}
case 4:{REQUIRE(input==0);glBindTransformFeedback(UI(0),OB(1));break;}
case 5:{REQUIRE(input==0);glUniformBlockBinding(OB(0),UI(1),UI(2));break;}
case 6:{REQUIRE(input==0);glTexStorage2D(UI(0),SI(1),UI(2),SI(3),SI(4));break;}
case 7:{REQUIRE(input==0);glTexStorage3D(UI(0),SI(1),UI(2),SI(3),SI(4),SI(5));break;}
case 8:{REQUIRE(input==0);glRenderbufferStorageMultisample(UI(0),SI(1),UI(2),SI(3),SI(4));break;}
case 9:{REQUIRE(input==0);glBlitFramebuffer(SI(0),SI(1),SI(2),SI(3),SI(4),SI(5),SI(6),SI(7),UI(8),UI(9));break;}
case 10:{REQUIRE(input==0);glFramebufferTextureLayer(UI(0),UI(1),OB(2),SI(3),SI(4));break;}
case 11:{REQUIRE(input==0);glDrawArraysInstanced(UI(0),SI(1),SI(2),SI(3));break;}
case 12:{REQUIRE(input==0);GLint element=0;glGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING,&element);REQUIRE(element||SI(1)==0);glDrawElementsInstanced(UI(0),SI(1),UI(2),(const void *)(uintptr_t)a[3],SI(4));break;}
case 13:{REQUIRE(input==0);GLint element=0;glGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING,&element);REQUIRE(element||SI(3)==0);glDrawRangeElements(UI(0),UI(1),UI(2),SI(3),UI(4),(const void *)(uintptr_t)a[5]);break;}
case 14:{REQUIRE(input==0);glCopyBufferSubData(UI(0),UI(1),LI(2),LI(3),LI(4));break;}
case 15:{REQUIRE(input==0);glCopyTexSubImage3D(UI(0),SI(1),SI(2),SI(3),SI(4),SI(5),SI(6),SI(7),SI(8));break;}
case 16:{REQUIRE(input==0);glBeginQuery(UI(0),OB(1));break;}
case 17:{REQUIRE(input==0);glEndQuery(UI(0));break;}
case 18:{REQUIRE(input==0);glBeginTransformFeedback(UI(0));break;}
case 19:{REQUIRE(input==0);glEndTransformFeedback();break;}
case 20:{REQUIRE(input==0);glPauseTransformFeedback();break;}
case 21:{REQUIRE(input==0);glResumeTransformFeedback();break;}
case 22:{REQUIRE(input==0);glVertexAttribIPointer(UI(0),SI(1),UI(2),SI(3),(const void *)(uintptr_t)a[4]);break;}
case 23:{REQUIRE(input==0);glVertexAttribI4i(UI(0),SI(1),SI(2),SI(3),SI(4));break;}
case 24:{REQUIRE(input==0);glVertexAttribI4ui(UI(0),UI(1),UI(2),UI(3),UI(4));break;}
case 25:{REQUIRE(input==0);glUniform1ui(SI(0),UI(1));break;}
case 26:{REQUIRE(input==0);glUniform2ui(SI(0),UI(1),UI(2));break;}
case 27:{REQUIRE(input==0);glUniform3ui(SI(0),UI(1),UI(2),UI(3));break;}
case 28:{REQUIRE(input==0);glUniform4ui(SI(0),UI(1),UI(2),UI(3),UI(4));break;}
case 29:{REQUIRE(a[0]<=4096&&input==a[0]*4);for(unsigned i=0;i<a[0];i++){REQUIRE(((const uint32_t*)data)[i]>0&&((const uint32_t*)data)[i]<MAXOBJ);GLuint id;glGenVertexArrays(1,&id);me_name_set(pid,tid,((const uint32_t*)data)[i],id,7);}break;}
case 30:{REQUIRE(a[0]<=4096&&input==a[0]*4);for(unsigned i=0;i<a[0];i++){uint32_t id=((const uint32_t*)data)[i];GLuint native=M(id);glDeleteVertexArrays(1,&native);if(id<MAXOBJ){gmap[id]=0;struct ME_Owner *o=me_owner(pid,0);if(o&&id<o->name_count)o->object_names[id].native=0;}}break;}
case 31:{REQUIRE(input==0);result=glIsVertexArray(OB(0));break;}
case 32:{REQUIRE(a[0]<=4096&&input==a[0]*4);for(unsigned i=0;i<a[0];i++){REQUIRE(((const uint32_t*)data)[i]>0&&((const uint32_t*)data)[i]<MAXOBJ);GLuint id;glGenQueries(1,&id);me_name_set(pid,tid,((const uint32_t*)data)[i],id,8);}break;}
case 33:{REQUIRE(a[0]<=4096&&input==a[0]*4);for(unsigned i=0;i<a[0];i++){uint32_t id=((const uint32_t*)data)[i];GLuint native=M(id);glDeleteQueries(1,&native);if(id<MAXOBJ){gmap[id]=0;struct ME_Owner *o=me_owner(pid,0);if(o&&id<o->name_count)o->object_names[id].native=0;}}break;}
case 34:{REQUIRE(input==0);result=glIsQuery(OB(0));break;}
case 35:{REQUIRE(a[0]<=4096&&input==a[0]*4);for(unsigned i=0;i<a[0];i++){REQUIRE(((const uint32_t*)data)[i]>0&&((const uint32_t*)data)[i]<MAXOBJ);GLuint id;glGenTransformFeedbacks(1,&id);me_name_set(pid,tid,((const uint32_t*)data)[i],id,9);}break;}
case 36:{REQUIRE(a[0]<=4096&&input==a[0]*4);for(unsigned i=0;i<a[0];i++){uint32_t id=((const uint32_t*)data)[i];GLuint native=M(id);glDeleteTransformFeedbacks(1,&native);if(id<MAXOBJ){gmap[id]=0;struct ME_Owner *o=me_owner(pid,0);if(o&&id<o->name_count)o->object_names[id].native=0;}}break;}
case 37:{REQUIRE(input==0);result=glIsTransformFeedback(OB(0));break;}
case 38:{REQUIRE(input==0&&capacity>=4);glGetIntegeri_v(UI(0),UI(1),(GLint*)out);bytes=4;break;}
case 39:{REQUIRE(input==0&&capacity>=8);glGetInteger64i_v(UI(0),UI(1),(GLint64*)out);bytes=8;break;}
case 40:{REQUIRE(input==0&&capacity>=4);glGetQueryiv(UI(0),UI(1),(GLint*)out);bytes=4;break;}
case 41:{REQUIRE(input==0&&capacity>=4);glGetQueryObjectuiv(OB(0),UI(1),(GLuint*)out);bytes=4;break;}
case 42:{REQUIRE(a[1]<=16384&&input==a[1]*4);glUniform1uiv(SI(0),SI(1),(const GLuint*)data);break;}
case 43:{REQUIRE(a[1]<=16384&&input==a[1]*8);glUniform2uiv(SI(0),SI(1),(const GLuint*)data);break;}
case 44:{REQUIRE(a[1]<=16384&&input==a[1]*12);glUniform3uiv(SI(0),SI(1),(const GLuint*)data);break;}
case 45:{REQUIRE(a[1]<=16384&&input==a[1]*16);glUniform4uiv(SI(0),SI(1),(const GLuint*)data);break;}
case 46:{REQUIRE(a[1]<=16384&&input==a[1]*24);glUniformMatrix2x3fv(SI(0),SI(1),(GLboolean)a[2],(const GLfloat*)data);break;}
case 47:{REQUIRE(a[1]<=16384&&input==a[1]*32);glUniformMatrix2x4fv(SI(0),SI(1),(GLboolean)a[2],(const GLfloat*)data);break;}
case 48:{REQUIRE(a[1]<=16384&&input==a[1]*24);glUniformMatrix3x2fv(SI(0),SI(1),(GLboolean)a[2],(const GLfloat*)data);break;}
case 49:{REQUIRE(a[1]<=16384&&input==a[1]*48);glUniformMatrix3x4fv(SI(0),SI(1),(GLboolean)a[2],(const GLfloat*)data);break;}
case 50:{REQUIRE(a[1]<=16384&&input==a[1]*32);glUniformMatrix4x2fv(SI(0),SI(1),(GLboolean)a[2],(const GLfloat*)data);break;}
case 51:{REQUIRE(a[1]<=16384&&input==a[1]*48);glUniformMatrix4x3fv(SI(0),SI(1),(GLboolean)a[2],(const GLfloat*)data);break;}
case 52:{REQUIRE(input==(a[0]==GL_COLOR?16:4));glClearBufferfv(UI(0),SI(1),(const GLfloat*)data);break;}
case 53:{REQUIRE(input==(a[0]==GL_COLOR?16:4));glClearBufferiv(UI(0),SI(1),(const GLint*)data);break;}
case 54:{REQUIRE(input==(a[0]==GL_COLOR?16:4));glClearBufferuiv(UI(0),SI(1),(const GLuint*)data);break;}
case 55:{REQUIRE(input==0);GLfloat depth;uint32_t bits=UI(2);memcpy(&depth,&bits,4);glClearBufferfi(UI(0),SI(1),depth,SI(3));break;}
case 56:{REQUIRE(a[1]<=4096&&input==a[1]*4);glInvalidateFramebuffer(UI(0),SI(1),(const GLenum*)data);break;}
case 57:{REQUIRE(a[1]<=4096&&input==a[1]*4);glInvalidateSubFramebuffer(UI(0),SI(1),(const GLenum*)data,SI(2),SI(3),SI(4),SI(5));break;}
case 58:{REQUIRE(input>0&&input<=65536&&data[input-1]==0);result=glGetUniformBlockIndex(OB(0),(const char*)data);break;}
case 59:{REQUIRE(input>0&&input<=65536&&data[input-1]==0);result=glGetFragDataLocation(OB(0),(const char*)data);break;}
case 60:{REQUIRE(input==0&&capacity>=4096);const GLubyte *text=glGetStringi(UI(0),UI(1));if(text){bytes=(uint32_t)strlen((const char*)text)+1;REQUIRE(bytes<=capacity);memcpy(out,text,bytes);result=1;}break;}
case 61:{REQUIRE(input==0&&capacity>=16384);GLint count=1;if(UI(2)==GL_UNIFORM_BLOCK_ACTIVE_UNIFORM_INDICES)glGetActiveUniformBlockiv(OB(0),UI(1),GL_UNIFORM_BLOCK_ACTIVE_UNIFORMS,&count);REQUIRE(count>=0&&(uint64_t)count*4<=capacity);glGetActiveUniformBlockiv(OB(0),UI(1),UI(2),(GLint*)out);bytes=count*4;result=count;break;}
case 62:{REQUIRE(a[1]<=4096&&input==a[1]*4&&capacity>=input);glGetActiveUniformsiv(OB(0),SI(1),(const GLuint*)data,UI(2),(GLint*)out);bytes=UI(1)*4;break;}
case 63:{REQUIRE(a[1]<=4096&&input<=65536&&capacity>=a[1]*4);const char **names=calloc(a[1]?a[1]:1,sizeof(*names));REQUIRE(names);unsigned offset=0;for(unsigned i=0;i<a[1];i++){if(offset>=input){free(names);free(out);return 0;}names[i]=(const char*)data+offset;const uint8_t *end=memchr(data+offset,0,input-offset);if(!end){free(names);free(out);return 0;}offset=(unsigned)(end-data)+1;}if(offset!=input){free(names);free(out);return 0;}glGetUniformIndices(OB(0),SI(1),names,(GLuint*)out);free(names);bytes=a[1]*4;break;}
case 64:{REQUIRE(input==0&&a[2]<=65536&&capacity>=a[2]+4);GLsizei length=0;glGetActiveUniformBlockName(OB(0),UI(1),SI(2),&length,(char*)out+4);memcpy(out,&length,4);bytes=UI(2)+4;break;}
case 65:{REQUIRE(input==0);GLsync sync=glFenceSync(UI(0),UI(1));if(sync)glFlush();if(sync){unsigned slot=0;while(slot<4096&&me3_syncs[slot].native)slot++;REQUIRE(slot<4096&&me3_sync_count<UINT32_MAX);uint32_t token=++me3_sync_count;me3_syncs[slot]=(struct ME3Sync){pid,me_context_group(pid,tid),token,sync};result=token;}break;}
case 66:{REQUIRE(input==0);struct ME3Sync *slot=NULL;for(unsigned i=0;i<4096;i++)if(me3_syncs[i].token==a[0]&&me3_syncs[i].pid==pid&&me3_syncs[i].group==me_context_group(pid,tid)){slot=&me3_syncs[i];break;}GLsync native=slot&&slot->pid==pid&&slot->group==me_context_group(pid,tid)?slot->native:NULL;glDeleteSync(native);if(slot&&native)slot->native=NULL;break;}
case 67:{REQUIRE(input==0);struct ME3Sync *slot=NULL;for(unsigned i=0;i<4096;i++)if(me3_syncs[i].token==a[0]&&me3_syncs[i].pid==pid&&me3_syncs[i].group==me_context_group(pid,tid)){slot=&me3_syncs[i];break;}GLsync native=slot&&slot->pid==pid&&slot->group==me_context_group(pid,tid)?slot->native:NULL;result=glIsSync(native);break;}
case 68:{REQUIRE(input==0);struct ME3Sync *slot=NULL;for(unsigned i=0;i<4096;i++)if(me3_syncs[i].token==a[0]&&me3_syncs[i].pid==pid&&me3_syncs[i].group==me_context_group(pid,tid)){slot=&me3_syncs[i];break;}GLsync native=slot&&slot->pid==pid&&slot->group==me_context_group(pid,tid)?slot->native:NULL;result=glClientWaitSync(native,UI(1),(GLuint64)a[2]);break;}
case 69:{REQUIRE(input==0);struct ME3Sync *slot=NULL;for(unsigned i=0;i<4096;i++)if(me3_syncs[i].token==a[0]&&me3_syncs[i].pid==pid&&me3_syncs[i].group==me_context_group(pid,tid)){slot=&me3_syncs[i];break;}GLsync native=slot&&slot->pid==pid&&slot->group==me_context_group(pid,tid)?slot->native:NULL;glWaitSync(native,UI(1),(GLuint64)a[2]);break;}
case 70:{REQUIRE(input==0&&a[2]<=4096&&capacity>=(a[2]+1)*4);struct ME3Sync *slot=NULL;for(unsigned i=0;i<4096;i++)if(me3_syncs[i].token==a[0]&&me3_syncs[i].pid==pid&&me3_syncs[i].group==me_context_group(pid,tid)){slot=&me3_syncs[i];break;}GLsync native=slot&&slot->pid==pid&&slot->group==me_context_group(pid,tid)?slot->native:NULL;GLsizei length=0;glGetSynciv(native,UI(1),SI(2),&length,(GLint*)out+1);REQUIRE(length>=0&&length<=SI(2));memcpy(out,&length,4);bytes=(length+1)*4;break;}
case 71:{REQUIRE(input<=64*1024*1024-112);REQUIRE(a[11]<=1&&(!a[11]||input==0));GLint unpack=0;glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpack);REQUIRE((unpack!=0)==(a[11]!=0));if(input)REQUIRE(me3_pixel_span_host(UI(6),UI(7),SI(3),SI(4),1)==input);const void *pixels=a[11]?(const void*)(uintptr_t)a[10]:(input?data:NULL);glTexImage2D(UI(0),SI(1),SI(2),SI(3),SI(4),SI(5),UI(6),UI(7),pixels);break;}
case 72:{REQUIRE(input<=64*1024*1024-112);REQUIRE(a[11]<=1&&(!a[11]||input==0));GLint unpack=0;glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpack);REQUIRE((unpack!=0)==(a[11]!=0));if(input)REQUIRE(me3_pixel_span_host(UI(6),UI(7),SI(4),SI(5),1)==input);REQUIRE(unpack||input||SI(4)<=0||SI(5)<=0);const void *pixels=a[11]?(const void*)(uintptr_t)a[10]:(input?data:NULL);glTexSubImage2D(UI(0),SI(1),SI(2),SI(3),SI(4),SI(5),UI(6),UI(7),pixels);break;}
case 73:{REQUIRE(input<=64*1024*1024-112);REQUIRE(a[11]<=1&&(!a[11]||input==0));GLint unpack=0;glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpack);REQUIRE((unpack!=0)==(a[11]!=0));if(input)REQUIRE(me3_pixel_span_host(UI(7),UI(8),SI(3),SI(4),SI(5))==input);const void *pixels=a[11]?(const void*)(uintptr_t)a[10]:(input?data:NULL);glTexImage3D(UI(0),SI(1),SI(2),SI(3),SI(4),SI(5),SI(6),UI(7),UI(8),pixels);break;}
case 74:{REQUIRE(input<=64*1024*1024-112);REQUIRE(a[11]<=1&&(!a[11]||input==0));GLint unpack=0;glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpack);REQUIRE((unpack!=0)==(a[11]!=0));if(input)REQUIRE(me3_pixel_span_host(UI(8),UI(9),SI(5),SI(6),SI(7))==input);REQUIRE(unpack||input||SI(5)<=0||SI(6)<=0);const void *pixels=a[11]?(const void*)(uintptr_t)a[10]:(input?data:NULL);glTexSubImage3D(UI(0),SI(1),SI(2),SI(3),SI(4),SI(5),SI(6),SI(7),UI(8),UI(9),pixels);break;}
case 75:{REQUIRE(a[6]<=64*1024*1024-112&&(a[11]?input==0:input==0||input==a[6]));REQUIRE(a[11]<=1&&(!a[11]||input==0));GLint unpack=0;glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpack);REQUIRE((unpack!=0)==(a[11]!=0));const void *pixels=a[11]?(const void*)(uintptr_t)a[10]:(input?data:NULL);glCompressedTexImage2D(UI(0),SI(1),UI(2),SI(3),SI(4),SI(5),SI(6),pixels);break;}
case 76:{REQUIRE(a[7]<=64*1024*1024-112&&(a[11]?input==0:input==0||input==a[7]));REQUIRE(a[11]<=1&&(!a[11]||input==0));GLint unpack=0;glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpack);REQUIRE((unpack!=0)==(a[11]!=0));const void *pixels=a[11]?(const void*)(uintptr_t)a[10]:(input?data:NULL);glCompressedTexSubImage2D(UI(0),SI(1),SI(2),SI(3),SI(4),SI(5),UI(6),SI(7),pixels);break;}
case 77:{REQUIRE(a[7]<=64*1024*1024-112&&(a[11]?input==0:input==0||input==a[7]));REQUIRE(a[11]<=1&&(!a[11]||input==0));GLint unpack=0;glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpack);REQUIRE((unpack!=0)==(a[11]!=0));const void *pixels=a[11]?(const void*)(uintptr_t)a[10]:(input?data:NULL);glCompressedTexImage3D(UI(0),SI(1),UI(2),SI(3),SI(4),SI(5),SI(6),SI(7),pixels);break;}
case 78:{REQUIRE(a[9]<=64*1024*1024-112&&(a[11]?input==0:input==0||input==a[9]));REQUIRE(a[11]<=1&&(!a[11]||input==0));GLint unpack=0;glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpack);REQUIRE((unpack!=0)==(a[11]!=0));const void *pixels=a[11]?(const void*)(uintptr_t)a[10]:(input?data:NULL);glCompressedTexSubImage3D(UI(0),SI(1),SI(2),SI(3),SI(4),SI(5),SI(6),SI(7),UI(8),SI(9),pixels);break;}
case 79:{REQUIRE(a[2]<=64*1024*1024-112&&input==a[2]);glProgramBinary(OB(0),UI(1),data,SI(2));break;}
case 80:{REQUIRE(input==0);glCopyTexImage2D(UI(0),SI(1),UI(2),SI(3),SI(4),SI(5),SI(6),SI(7));break;}
case 81:{REQUIRE(input==0);glCopyTexSubImage2D(UI(0),SI(1),SI(2),SI(3),SI(4),SI(5),SI(6),SI(7));break;}
case 82:{REQUIRE(input==16);glVertexAttribI4iv(UI(0),(const GLint*)data);break;}
case 83:{REQUIRE(input==0&&capacity>=(a[1]==GL_CURRENT_VERTEX_ATTRIB?16:4));glGetVertexAttribIiv(UI(0),UI(1),(GLint*)out);bytes=UI(1)==GL_CURRENT_VERTEX_ATTRIB?16:4;break;}
case 84:{REQUIRE(input==16);glVertexAttribI4uiv(UI(0),(const GLuint*)data);break;}
case 85:{REQUIRE(input==0&&capacity>=(a[1]==GL_CURRENT_VERTEX_ATTRIB?16:4));glGetVertexAttribIuiv(UI(0),UI(1),(GLuint*)out);bytes=UI(1)==GL_CURRENT_VERTEX_ATTRIB?16:4;break;} case 86:{REQUIRE(input==0);result=glIsBuffer(OB(0));break;}
case 87:{REQUIRE(input==0);result=glIsFramebuffer(OB(0));break;}
case 88:{REQUIRE(input==0);result=glIsRenderbuffer(OB(0));break;}
case 89:{REQUIRE(input==0);result=glIsTexture(OB(0));break;}
case 90:{REQUIRE(input==0);glReleaseShaderCompiler();break;}
case 91:{REQUIRE(input==0);glValidateProgram(OB(0));break;}
case 92:{REQUIRE(input==0);GLfloat value;uint32_t bits=UI(0);memcpy(&value,&bits,4);glSampleCoverage(value,(GLboolean)a[1]);break;}
case 93:{REQUIRE(input==0&&capacity>=64);GLint n=me3_uniform_width(OB(0),SI(1));REQUIRE(n>=1&&n<=16);glGetUniformfv(OB(0),SI(1),(GLfloat*)out);bytes=n*4;result=n;break;}
case 94:{REQUIRE(input==0&&capacity>=64);GLint n=me3_uniform_width(OB(0),SI(1));REQUIRE(n>=1&&n<=16);glGetUniformiv(OB(0),SI(1),(GLint*)out);bytes=n*4;result=n;break;}
case 95:{REQUIRE(input==0&&capacity>=64);GLint n=me3_uniform_width(OB(0),SI(1));REQUIRE(n>=1&&n<=16);glGetUniformuiv(OB(0),SI(1),(GLuint*)out);bytes=n*4;result=n;break;}
case 96:{REQUIRE(input==0&&capacity>=16);glGetVertexAttribiv(UI(0),UI(1),(GLint*)out);bytes=(UI(1)==GL_CURRENT_VERTEX_ATTRIB?4:1)*4;result=bytes/4;if(UI(1)==GL_VERTEX_ATTRIB_ARRAY_BUFFER_BINDING){GLint native=0;glGetVertexAttribiv(UI(0),UI(1),&native);GLint name=(GLint)me3_name(pid,tid,(GLuint)native,3);memcpy(out,&name,4);}break;}
case 97:{REQUIRE(input==0&&capacity>=16);glGetVertexAttribfv(UI(0),UI(1),(GLfloat*)out);bytes=(UI(1)==GL_CURRENT_VERTEX_ATTRIB?4:1)*4;result=bytes/4;if(UI(1)==GL_VERTEX_ATTRIB_ARRAY_BUFFER_BINDING){GLint native=0;glGetVertexAttribiv(UI(0),UI(1),&native);GLfloat name=(GLfloat)me3_name(pid,tid,(GLuint)native,3);memcpy(out,&name,4);}break;}
case 98:{REQUIRE(input==0);void *pointer=NULL;glGetVertexAttribPointerv(UI(0),UI(1),&pointer);result=(uintptr_t)pointer;break;}
case 99:{REQUIRE(input==0&&capacity>=4);GLint value=0;glGetFramebufferAttachmentParameteriv(UI(0),UI(1),UI(2),&value);if(UI(2)==GL_FRAMEBUFFER_ATTACHMENT_OBJECT_NAME&&value){GLint type=0;glGetFramebufferAttachmentParameteriv(UI(0),UI(1),GL_FRAMEBUFFER_ATTACHMENT_OBJECT_TYPE,&type);value=me3_name(pid,tid,(GLuint)value,type==GL_TEXTURE?4:6);}memcpy(out,&value,4);bytes=4;break;}
case 100:{REQUIRE(input==0&&capacity>=4);glGetRenderbufferParameteriv(UI(0),UI(1),(GLint*)out);bytes=4;break;}
case 101:{REQUIRE(input==0&&a[3]<=4096&&capacity>=a[3]*4);glGetInternalformativ(UI(0),UI(1),UI(2),SI(3),(GLint*)out);bytes=UI(3)*4;break;}
case 102:{REQUIRE(input==0&&a[1]<=4096&&capacity>=(a[1]+1)*4);GLsizei count=0;glGetAttachedShaders(OB(0),SI(1),&count,(GLuint*)out+1);REQUIRE(count>=0&&count<=SI(1));((uint32_t*)out)[0]=count;for(int i=0;i<count;i++)((uint32_t*)out)[i+1]=me3_name(pid,tid,((GLuint*)out)[i+1],1);bytes=(count+1)*4;break;}
case 103:{REQUIRE(input==0&&a[1]<=65536&&capacity>=a[1]+4);GLsizei length=0;glGetShaderSource(OB(0),SI(1),&length,(char*)out+4);memcpy(out,&length,4);bytes=UI(1)+4;break;}
case 104:{REQUIRE(a[1]<=4096&&input<=65536);const char *names[4096];unsigned offset=0;for(unsigned i=0;i<a[1];i++){REQUIRE(offset<input);names[i]=(const char*)data+offset;const uint8_t *end=memchr(data+offset,0,input-offset);REQUIRE(end);offset=(unsigned)(end-data)+1;}REQUIRE(offset==input);glTransformFeedbackVaryings(OB(0),SI(1),names,UI(2));break;}
case 105:{REQUIRE(input==0&&a[2]<=65536&&capacity>=a[2]+12);glGetTransformFeedbackVarying(OB(0),UI(1),SI(2),(GLsizei*)out,(GLsizei*)(out+4),(GLenum*)(out+8),(char*)out+12);bytes=UI(2)+12;break;}
default:free(out);return 0;}
#undef REQUIRE
#undef UI
#undef SI
#undef OB
#undef LI
 if(opcode==201){struct{uint64_t value;uint32_t bytes,reserved;}reply={result,bytes,0};int okay=bytes<=capacity&&me_write_all(&reply,sizeof(reply))&&me_write_all(out,bytes);free(out);return okay;}
 free(out);return 1;
}
