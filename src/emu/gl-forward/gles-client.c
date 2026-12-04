#define _GNU_SOURCE
#include "fd-transport.h"
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
#include "native-bulk.h"
#endif

#ifdef GL_FORWARD_QNX
static u32 reflection_word(const unsigned char *p,unsigned offset)
{u32 v;memcpy(&v,p+offset,4);return v;}
static struct ProgramReflection *program_reflection(u32 program)
{
 struct Record *r=current_record();u32 epoch=__sync_add_and_fetch(&reflection_epoch,0);
 if(r->reflection_epoch!=epoch){release_reflections(r);r->reflection_epoch=epoch;}
 for(struct ProgramReflection *p=r->reflections;p;p=p->next)
  if(p->program==program&&p->context==r->egl_context)return p;
 u32 h[8]={0};emit_iv(172,(i32 *)&program,1);recv_bytes(h,sizeof(h),0);
 if(h[7]>1024*1024)transport_failed();
 struct ProgramReflection *p=malloc(sizeof(*p)+h[7]);
 if(!p){unsigned char scratch[256];u32 left=h[7];while(left){u32 n=left>sizeof(scratch)?sizeof(scratch):left;recv_bytes(scratch,n,0);left-=n;}unlock_record();return 0;}
 if(h[7])recv_all(p->data,h[7]);else unlock_record();
 if(h[0]!=1||h[1]!=program||h[2]!=1||h[3]>16384||h[4]>16384||h[5]>4096||h[6]>4096||epoch!=__sync_add_and_fetch(&reflection_epoch,0)){free(p);return 0;}
 unsigned offset=0,seen[2]={0};
 while(offset<h[7]){
  if(h[7]-offset<24){free(p);transport_failed();}
  unsigned char *entry=p->data+offset;u32 kind=reflection_word(entry,0),index=reflection_word(entry,4),n=reflection_word(entry,16);
  if(kind<1||kind>2||index!=seen[kind-1]++||!n||n>4096||n>h[7]-offset-24||entry[24+n-1]){free(p);transport_failed();}
  offset+=24+n;
 }
 if(seen[0]!=h[3]||seen[1]!=h[4]){free(p);transport_failed();}
 if(r->reflection_count>=64)release_reflections(r);
 p->program=program;p->context=r->egl_context;memcpy(p->header,h,sizeof(h));p->next=r->reflections;r->reflections=p;r->reflection_count++;return p;
}
static int reflection_parameter(u32 program,u32 pname,i32 *value)
{
 unsigned slot;switch(pname){case 0x8b82:slot=2;break;case 0x8b89:slot=3;break;case 0x8b86:slot=4;break;case 0x8b8a:slot=5;break;case 0x8b87:slot=6;break;default:return 0;}
 struct ProgramReflection *p=program_reflection(program);if(!p)return 0;if(value)*value=(i32)p->header[slot];return 1;
}
static int reflection_location(u32 program,u32 kind,const char *name,i32 *value)
{
 struct ProgramReflection *p=program_reflection(program);if(!p)return 0;
 for(unsigned offset=0;offset<p->header[7];){unsigned char *e=p->data+offset;u32 n=reflection_word(e,16);
  if(reflection_word(e,0)==kind&&!strcmp((char *)e+24,name)){*value=(i32)reflection_word(e,20);return 1;}offset+=24+n;}
 return 0;
}
static int reflection_active(u32 program,u32 kind,u32 index,i32 capacity,i32 *length,i32 *size,u32 *type,char *name)
{
 if(capacity<0)return 0;
 struct ProgramReflection *p=program_reflection(program);if(!p)return 0;
 for(unsigned offset=0;offset<p->header[7];){unsigned char *e=p->data+offset;u32 n=reflection_word(e,16);
  if(reflection_word(e,0)==kind&&reflection_word(e,4)==index){
   u32 count=capacity>4096?4096:(u32)capacity,copied=count?(n-1<count-1?n-1:count-1):0;
   if(length)*length=(i32)copied;if(size)*size=(i32)reflection_word(e,8);if(type)*type=reflection_word(e,12);
   if(name&&count){memset(name,0,count);memcpy(name,e+24,copied);}return 1;
  }offset+=24+n;
 }return 0;
}
#define REFLECTION_INVALIDATE() ((void)__sync_add_and_fetch(&reflection_epoch,1))
#else
#define REFLECTION_INVALIDATE() ((void)0)
#define reflection_parameter(a,b,c) 0
#define reflection_location(a,b,c,d) 0
#define reflection_active(a,b,c,d,e,f,g,h) 0
#endif

void glViewport(i32 x, i32 y, i32 w, i32 h) { i32 p[4] = { x, y, w, h }; emit_iv(2, p, 4); }
void glClearColor(float r, float g, float b, float a) { float p[4] = { r, g, b, a }; emit_iv(3, (i32 *)p, 4); }
void glClear(u32 mask) { emit_iv(4, (i32 *)&mask, 1); }
void glFinish(void) { rec(6, 0); }
void glFlush(void) { rec(6, 0); }

u32 glCreateShader(u32 type) { u32 id = __sync_add_and_fetch(&g_id,1); u32 p[2] = { id, type }; emit_iv(7, (i32 *)p, 2); return id; }
void glShaderSource(u32 sh, i32 count, const char *const *str, const i32 *len)
{
    u32 total = 0; i32 i;
    for (i = 0; i < count; i++)
        total += (len && len[i] >= 0) ? (u32)len[i] : (u32)strlen(str[i]);
    u32 h[2] = { sh, total };
    rec(8, 8 + total);
    PART(h, 8);
    for (i = 0; i < count; i++) {
        u32 l = (len && len[i] >= 0) ? (u32)len[i] : (u32)strlen(str[i]);
        PART(str[i], l);
    }
}
void glCompileShader(u32 sh) { emit_iv(9, (i32 *)&sh, 1); }
u32 glCreateProgram(void) { u32 id = __sync_add_and_fetch(&g_id,1); emit_iv(10, (i32 *)&id, 1); return id; }
void glProgramParameteri(u32 program,u32 pname,i32 value) { i32 p[3]={(i32)program,(i32)pname,value};emit_iv(143,p,3); }
void glGetProgramBinary(u32 program,i32 capacity,i32 *length,u32 *format,void *binary)
{
    i32 args[2]={(i32)program,capacity};u32 result[2]={0};
    emit_iv(145,args,2);recv_bytes(result,8,0);
    if(result[0]>(capacity>0?(u32)capacity:0))transport_failed();
    if(result[0]){
        if(binary)recv_all(binary,result[0]);
        else{
            unsigned char scratch[4096];u32 left=result[0];
            while(left){u32 n=left>sizeof(scratch)?sizeof(scratch):left;recv_bytes(scratch,n,0);left-=n;}
            unlock_record();
        }
    }else unlock_record();
    if(length)*length=(i32)result[0];if(format)*format=result[1];
}
void glAttachShader(u32 pid, u32 sid) { u32 p[2] = { pid, sid }; emit_iv(11, (i32 *)p, 2); }
void glLinkProgram(u32 pid) { emit_iv(12, (i32 *)&pid, 1); REFLECTION_INVALIDATE(); }
void glUseProgram(u32 pid) { emit_iv(13, (i32 *)&pid, 1); }
void glBindAttribLocation(u32 pid, u32 index, const char *name)
{
    u32 l = (u32)strlen(name); u32 h[3] = { pid, index, l };
    rec(14, 12 + l); PART(h, 12); PART(name, l);
}
void glDeleteShader(u32 s) { u32 p[3]={1,s,0};emit_iv(141,(i32 *)p,3); }
void glDeleteProgram(u32 p) { u32 v[3]={2,p,0};emit_iv(141,(i32 *)v,3); REFLECTION_INVALIDATE(); }
void glDetachShader(u32 p, u32 s) { u32 v[3]={3,p,s};emit_iv(141,(i32 *)v,3); }


void glGetShaderiv(u32 s, u32 pname, i32 *p) { u32 v[2]={s,pname}; emit_iv(102,(i32 *)v,2); i32 out=0; recv_all(&out,4); if(p)*p=out; }
void glGetProgramiv(u32 pr, u32 pname, i32 *p) { if(reflection_parameter(pr,pname,p))return;u32 v[2]={pr,pname}; emit_iv(103,(i32 *)v,2); i32 out=0; recv_all(&out,4); if(p)*p=out; }
static void native_info_log(u32 kind,u32 object,i32 capacity,i32 *length,char *log)
{
 if(capacity>1024*1024)transport_failed();
 i32 args[3]={(i32)kind,(i32)object,capacity};u32 n=0;emit_iv(148,args,3);recv_bytes(&n,4,0);
 if(n>(capacity>0?(u32)capacity-1:0))transport_failed();
 if(log)recv_bytes(log,n,1);
 else{char scratch[256];u32 left=n;while(left){u32 k=left>sizeof(scratch)?sizeof(scratch):left;recv_bytes(scratch,k,0);left-=k;}unlock_record();}
 if(length)*length=(i32)n;if(log&&capacity>0)log[n]=0;
}
void glGetShaderInfoLog(u32 s,i32 capacity,i32 *length,char *log) {native_info_log(1,s,capacity,length,log);}
void glGetProgramInfoLog(u32 p,i32 capacity,i32 *length,char *log) {native_info_log(2,p,capacity,length,log);}
void glVertexAttribDivisor(u32 index,u32 divisor) {u32 p[2]={index,divisor};emit_iv(160,(i32 *)p,2);}



void glGenBuffers(i32 n, u32 *b)
{
    if (!b) return;
    rec(15, 4 + (u32)n * 4);
    u32 cnt = (u32)n; PART(&cnt, 4);
    for (i32 i = 0; i < n; i++) { b[i] = __sync_add_and_fetch(&g_id,1); PART(&b[i], 4); }
}
void glBindBuffer(u32 target, u32 id) { struct Record *r=current_record();if(target==0x8892)r->array_buffer=id;if(target==0x8893)r->element_buffer=id; u32 p[2] = { target, id }; emit_iv(16, (i32 *)p, 2); }
void glBufferData(u32 target, i32 size, const void *data, u32 usage)
{
    u32 sz = size < 0 ? 0 : (u32)size;
    u32 dn = data ? sz : 0;
    u32 h[3] = { target, sz, usage };
    rec(17, 12 + dn); PART(h, 12); if (dn) PART(data, dn);
}
void glBufferSubData(u32 target, i32 offset, i32 size, const void *data)
{
    u32 sz = size < 0 ? 0 : (u32)size;
    u32 dn = data ? sz : 0;
    u32 h[3] = { target, (u32)offset, sz };
    rec(18, 12 + dn); PART(h, 12); if (dn) PART(data, dn);
}
static void delete_objects(u32 kind, i32 count, const u32 *ids)
{
    if (count <= 0 || !ids) return;
    u32 header[2] = {kind, (u32)count};
    rec(130, 8 + (u32)count * 4); PART(header, 8); PART(ids, (u32)count * 4);
}
void glDeleteBuffers(i32 n, const u32 *ids)
{
    struct Record *r = current_record();
    for (i32 i = 0; ids && i < n; i++) {
        if (r->array_buffer == ids[i]) r->array_buffer = 0;
        if (r->element_buffer == ids[i]) r->element_buffer = 0;
        for (unsigned a = 0; a < 16; a++)
            if (r->attribs[a].buffer == ids[i]) {r->attribs[a].buffer = 0; r->attribs[a].pointer = 0;}
    }
    delete_objects(1, n, ids);
}


void glVertexAttribPointer(u32 index, i32 size, u32 type, u32 norm, i32 stride, const void *ptr)
{
    if(index>=16 || size<1 || size>4 || stride<0)abort();
    struct Record *r=current_record();struct ClientAttrib *a=&r->attribs[index];
    a->size=size;a->type=type;a->norm=norm;a->stride=stride;a->pointer=ptr;a->buffer=r->array_buffer;
    if(!a->buffer)return;
    if((uintptr_t)ptr>UINT32_MAX)abort();
    u32 p[6] = { index, (u32)size, type, norm ? 1u : 0u, (u32)stride, (u32)(uintptr_t)ptr };
    emit_iv(19, (i32 *)p, 6);
}
void glEnableVertexAttribArray(u32 index) { if(index<16)current_record()->attribs[index].enabled=1; emit_iv(20, (i32 *)&index, 1); }
void glDisableVertexAttribArray(u32 index) { if(index<16)current_record()->attribs[index].enabled=0; emit_iv(21, (i32 *)&index, 1); }


static void uni_vec(u32 op, i32 loc, i32 count, u32 per, const float *v)
{
    u32 h[2] = { (u32)loc, (u32)count };
    u32 fn = (u32)count * per * 4;
    rec(op, 8 + fn); PART(h, 8); if (fn) PART(v, fn);
}
static void uni_mat(u32 op, i32 loc, i32 count, u32 transpose, u32 elems, const float *v)
{
    u32 h[3] = { (u32)loc, (u32)count, transpose };
    u32 fn = (u32)count * elems * 4;
    rec(op, 12 + fn); PART(h, 12); if (fn) PART(v, fn);
}
void glUniform1fv(i32 loc, i32 count, const float *v) { uni_vec(22, loc, count, 1, v); }
void glUniform2fv(i32 loc, i32 count, const float *v) { uni_vec(23, loc, count, 2, v); }
void glUniform3fv(i32 loc, i32 count, const float *v) { uni_vec(24, loc, count, 3, v); }
void glUniform4fv(i32 loc, i32 count, const float *v) { uni_vec(25, loc, count, 4, v); }
void glUniformMatrix2fv(i32 loc, i32 count, u32 t, const float *v) { uni_mat(26, loc, count, t, 4, v); }
void glUniformMatrix3fv(i32 loc, i32 count, u32 t, const float *v) { uni_mat(27, loc, count, t, 9, v); }
void glUniformMatrix4fv(i32 loc, i32 count, u32 t, const float *v) { uni_mat(28, loc, count, t, 16, v); }
void glUniform1f(i32 loc, float v) { float p[2]; ((i32 *)p)[0] = loc; p[1] = v; rec(29, 8); PART(p, 8); }
void glUniform1i(i32 loc, i32 v) { i32 p[2] = { loc, v }; emit_iv(30, p, 2); }


static unsigned scalar_bytes(u32 type)
{
    switch(type){case 0x1400:case 0x1401:return 1;
    case 0x1402:case 0x1403:return 2;
    case 0x1404:case 0x1405:case 0x1406:case 0x140c:return 4;
    default:abort();return 0;}
}
static int has_client_arrays(void)
{
    struct Record *r=current_record();
    for(unsigned i=0;i<16;i++)
        if(r->attribs[i].enabled && !r->attribs[i].buffer)return 1;
    return 0;
}
static void upload_client_arrays(unsigned vertices)
{
    struct Record *r=current_record();
    for(unsigned i=0;i<16;i++){
        struct ClientAttrib *a=&r->attribs[i];
        if(!a->enabled||a->buffer||!vertices)continue;
        unsigned element=a->size*scalar_bytes(a->type),stride=a->stride?a->stride:element;
        unsigned long long bytes=(unsigned long long)(vertices-1)*stride+element;
        if(!a->pointer || bytes>16*1024*1024-24)abort();
        u32 h[6]={i,a->size,a->type,a->norm,a->stride,(u32)bytes};
        rec(128,24+bytes);PART(h,24);PART(a->pointer,bytes);
    }
}
void glDrawArrays(u32 mode, i32 first, i32 count)
{
    if(first<0 || count<0 || (u32)count>0x7fffffffU-(u32)first)abort();
    if(count)upload_client_arrays((u32)first+count);
    i32 p[3]={(i32)mode,first,count};emit_iv(31,p,3);
}
void glDrawElements(u32 mode, i32 count, u32 type, const void *indices)
{
    if(count<0 || (type!=0x1401 && type!=0x1403 && type!=0x1405))abort();
    if(!count)return;
    struct Record *r=current_record();
    unsigned n=scalar_bytes(type),maximum=0;
    if(!r->element_buffer){
        if(!indices || (unsigned long long)count*n>16*1024*1024-16)abort();
        if(has_client_arrays()){
            const unsigned char *b=indices;
            for(i32 i=0;i<count;i++){u32 v=0;memcpy(&v,b+i*n,n);if(v>maximum)maximum=v;}
            if(maximum==0xffffffffU)abort();
            upload_client_arrays(maximum+1);
        }
        u32 h[4]={mode,(u32)count,type,(u32)count*n};rec(129,16+h[3]);PART(h,16);PART(indices,h[3]);
    }else{
        if((uintptr_t)indices>UINT32_MAX)abort();
        if(has_client_arrays()){

            u32 query[3]={(u32)count,type,(u32)(uintptr_t)indices};
            maximum=0xffffffffU;
            emit_iv(138,(i32 *)query,3);
            if(recv_all(&maximum,4)<0 || maximum==0xffffffffU)abort();
            upload_client_arrays(maximum+1);
        }
        u32 p[4]={mode,(u32)count,type,(u32)(uintptr_t)indices};emit_iv(32,(i32 *)p,4);
    }
}


void glEnable(u32 cap) { emit_iv(33, (i32 *)&cap, 1); }
void glDisable(u32 cap) { emit_iv(34, (i32 *)&cap, 1); }
void glBlendFunc(u32 s, u32 d) { u32 p[2] = { s, d }; emit_iv(35, (i32 *)p, 2); }
void glDepthFunc(u32 f) { emit_iv(36, (i32 *)&f, 1); }
void glCullFace(u32 m) { emit_iv(37, (i32 *)&m, 1); }
void glFrontFace(u32 m) { emit_iv(38, (i32 *)&m, 1); }
void glDepthMask(u32 flag) { emit_iv(39, (i32 *)&flag, 1); }
void glClearDepthf(float d) { rec(40, 4); PART(&d, 4); }
void glClearDepth(double d) { glClearDepthf((float)d); }
void glLineWidth(float w) { rec(42, 4); PART(&w, 4); }
void glPolygonOffset(float factor, float units) { float p[2] = { factor, units }; rec(43, 8); PART(p, 8); }


void glGenTextures(i32 n, u32 *t)
{
    if (!t) return;
    rec(50, 4 + (u32)n * 4);
    u32 cnt = (u32)n; PART(&cnt, 4);
    for (i32 i = 0; i < n; i++) { t[i] = __sync_add_and_fetch(&g_id,1); PART(&t[i], 4); }
}
void glBindTexture(u32 target, u32 id) {
#ifdef GL_FORWARD_QNX
 qnx_trace_callers(__builtin_frame_address(0));
#endif
 u32 p[2] = { target, id }; emit_iv(51, (i32 *)p, 2);
}
static u32 tex_bytes(u32 fmt,u32 type,i32 w,i32 h)
{
    if(w<=0||h<=0)return 0;
    u32 channels,bytes;
    switch(fmt){
     case 0x1902:case 0x1903:case 0x1906:case 0x1909:case 0x8d94:channels=1;break;
     case 0x8227:case 0x8228:case 0x190a:case 0x84f9:channels=2;break;
     case 0x1907:case 0x8d98:channels=3;break;
     case 0x1908:case 0x8d99:case 0x80e1:channels=4;break;
     default:return 0;
    }
    switch(type){
     case 0x1400:case 0x1401:bytes=channels;break;
     case 0x1402:case 0x1403:case 0x140b:case 0x8d61:bytes=channels*2;break;
     case 0x1404:case 0x1405:case 0x1406:bytes=channels*4;break;
     case 0x8363:case 0x8033:case 0x8034:bytes=2;break;
     case 0x8368:case 0x8c3b:case 0x8c3e:case 0x84fa:bytes=4;break;
     case 0x8dad:bytes=8;break;
     default:return 0;
    }
    uint64_t size=(uint64_t)(u32)w*(u32)h*bytes;
    if(size>16*1024*1024-36)transport_failed();
    return (u32)size;
}

#ifdef GL_FORWARD_ANDROID_SHARED_RAM
static void me3_glTexImage2D(u32 target, i32 level, i32 ifmt, i32 w, i32 h, i32 border, u32 fmt, u32 type, const void *data)
;
#endif
void glTexImage2D(u32 target, i32 level, i32 ifmt, i32 w, i32 h, i32 border, u32 fmt, u32 type, const void *data)
{
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
 me3_glTexImage2D(target,level,ifmt,w,h,border,fmt,type,data);
#else
    u32 sz = data ? tex_bytes(fmt, type, w, h) : 0;
    u32 hd[9] = { target, (u32)level, (u32)ifmt, (u32)w, (u32)h, (u32)border, fmt, type, sz };
    rec(52, 36 + sz); PART(hd, 36); if (sz) PART(data, sz);
#endif
}
void glTexParameteri(u32 target, u32 pname, i32 param) { i32 p[3] = { (i32)target, (i32)pname, param }; emit_iv(53, p, 3); }
void glTexParameterf(u32 target, u32 pname, float param) { u32 h[2] = { target, pname }; rec(58, 12); PART(h, 8); PART(&param, 4); }
void glActiveTexture(u32 texture) { emit_iv(54, (i32 *)&texture, 1); }
void glPixelStorei(u32 pname, i32 param) { i32 p[2] = { (i32)pname, param }; emit_iv(55, p, 2); }
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
static void me3_glTexSubImage2D(u32 target, i32 level, i32 x, i32 y, i32 w, i32 h, u32 fmt, u32 type, const void *data)
;
#endif
void glTexSubImage2D(u32 target, i32 level, i32 x, i32 y, i32 w, i32 h, u32 fmt, u32 type, const void *data)
{
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
 me3_glTexSubImage2D(target,level,x,y,w,h,fmt,type,data);
#else
    u32 sz = data ? tex_bytes(fmt, type, w, h) : 0;
    u32 hd[8] = { target, (u32)level, (u32)x, (u32)y, (u32)w, (u32)h, fmt, type };

    u32 hd2[9]; for (int i=0;i<8;i++) hd2[i]=hd[i]; hd2[8]=sz;
    rec(56, 36 + sz); PART(hd2, 36); if (sz) PART(data, sz);
#endif
}
void glGenerateMipmap(u32 target) { emit_iv(57, (i32 *)&target, 1); }


i32 glGetAttribLocation(u32 pid, const char *name)
{
    i32 cached;if(reflection_location(pid,1,name,&cached))return cached;
    u32 l = (u32)strlen(name); u32 h[2] = { pid, l };
    rec(100, 8 + l); PART(h, 8); PART(name, l);
    i32 loc = -1; recv_all(&loc, 4); return loc;
}
i32 glGetUniformLocation(u32 pid, const char *name)
{
    i32 cached;if(reflection_location(pid,2,name,&cached))return cached;
    u32 l = (u32)strlen(name); u32 h[2] = { pid, l };
    rec(101, 8 + l); PART(h, 8); PART(name, l);
    i32 loc = -1; recv_all(&loc, 4); return loc;
}


#ifdef GL_FORWARD_ANDROID_SHARED_RAM
#include "android-gl-capabilities.h"
#endif
i32 glGetError(void) {
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
 if(android_gl_error){u32 e=android_gl_error;android_gl_error=0;return e;}
#endif
 rec(105,0);i32 e=0;recv_all(&e,4);return e;
}
const char *glGetString(u32 name)
{
#ifdef GL_FORWARD_QNX
    char (*info)[16385]=current_record()->gl_strings;
#else
    static __thread char info[5][16385];
#endif
    unsigned slot;
    switch(name){case 0x1f00:slot=0;break;case 0x1f01:slot=1;break;
        case 0x1f02:slot=2;break;case 0x1f03:slot=3;break;case 0x8b8c:slot=4;break;
        default:return 0;}
    emit_iv(140,(const i32 *)&name,1);u32 length=0;
    recv_bytes(&length,4,0);if(length>16384)transport_failed();
    recv_bytes(info[slot],length,1);info[slot][length]=0;
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
    if(name==0x1f03&&length)android_gl_filter_extensions(info[slot]);
#endif
    return length?info[slot]:0;
}

void glGenFramebuffers(i32 n,u32 *objects){if(n<0||!objects)return;rec(78,4+4*n);PART(&n,4);for(i32 i=0;i<n;i++){objects[i]=__sync_add_and_fetch(&g_id,1);PART(&objects[i],4);}}
void glGenRenderbuffers(i32 n,u32 *objects){if(n<0||!objects)return;rec(79,4+4*n);PART(&n,4);for(i32 i=0;i<n;i++){objects[i]=__sync_add_and_fetch(&g_id,1);PART(&objects[i],4);}}
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
__attribute__((visibility("default"))) int meb_gl_get_integers(unsigned count,const u32 *names,i32 *values){
 if(!count||count>16||!names||!values)return 0;
 rec(175,4+count*4);PART(&count,4);PART(names,count*4);recv_all(values,count*4);return 1;
}
#endif
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
__attribute__((visibility("default"))) int meb_gl_read_pixels_to_buffer(i32 x,i32 y,i32 width,i32 height,u32 format,u32 type,void *pixels,u32 stride,u32 flip){
 if(width<1||height<1||width>2048||height>2048||format!=0x1908||type!=0x1401||!pixels||stride<(u32)width*4||stride>131072||flip>1)return 22;
 size_t span=(size_t)(height-1)*stride+(size_t)width*4;uintptr_t raw=(uintptr_t)pixels;volatile unsigned char *touch=pixels;unsigned char byte=*touch;*touch=byte;
 for(size_t at=4096-(raw&4095);at<span;at+=4096){touch=(volatile unsigned char*)pixels+at;byte=*touch;*touch=byte;}
 i32 args[6]={x,y,width,height,(i32)format,(i32)type};uint64_t address=(uintptr_t)pixels&UINT64_C(0x00ffffffffffffff);u32 layout[2]={stride,flip},reply[2]={0};
 rec(176,40);PART(args,24);PART(&address,8);PART(layout,8);recv_all(reply,8);
 if((!reply[1]&&reply[0]!=(u32)width*(u32)height*4)||(reply[1]&&reply[0]))transport_failed();return(int)reply[1];
}
#endif
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
__attribute__((visibility("default"))) int meb_gl_tex_image_from_buffer(u32 target,i32 width,i32 height,const void *pixels,u32 stride){
 if(target!=0x0de1||width<1||height<1||width>2048||height>2048||!pixels||stride<(u32)width*4||stride>131072)return 22;
 size_t span=(size_t)(height-1)*stride+(size_t)width*4;uintptr_t raw=(uintptr_t)pixels;volatile unsigned char seen=*(const volatile unsigned char*)pixels;
 for(size_t at=4096-(raw&4095);at<span;at+=4096)seen^=*((const volatile unsigned char*)pixels+at);(void)seen;
 u32 args[6]={target,0,(u32)width,(u32)height,0x1908,0x1401};uint64_t address=(uintptr_t)pixels&UINT64_C(0x00ffffffffffffff);u32 layout[2]={stride,0},reply[2]={0};
 rec(177,40);PART(args,24);PART(&address,8);PART(layout,8);recv_all(reply,8);
 if((!reply[1]&&reply[0]!=(u32)width*(u32)height*4)||(reply[1]&&reply[0]))transport_failed();return(int)reply[1];
}
#endif
static void native_state_query(u32 kind,u32 pname,void *values,u32 width)
{
 u32 args[2]={kind,pname},count=0;emit_iv(147,(i32 *)args,2);
 recv_bytes(&count,4,0);if(count>4096)transport_failed();
 if(values)recv_bytes(values,count*width,1);
 else{unsigned char scratch[256];u32 left=count*width;while(left){u32 n=left>sizeof(scratch)?sizeof(scratch):left;recv_bytes(scratch,n,0);left-=n;}unlock_record();}
}
unsigned char glIsEnabled(u32 cap)
{unsigned char value=0;native_state_query(4,cap,&value,1);return value;}
void glGetIntegerv(u32 pname, i32 *p) {
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
 if(pname==0x821d){if(p)*p=(i32)android_gl_extension_count();return;}
#endif
#if defined(GL_FORWARD_QNX) || defined(GL_FORWARD_ANDROID_SHARED_RAM)
 native_state_query(1,pname,p,4);
#else
    emit_iv(104,(i32 *)&pname,1);i32 v[16];if(recv_all(v,64)<0)return;
    unsigned n=(pname==0xba2 || pname==0xc10 || pname==0xc23)?4:(pname==0xd3a?2:1);
    if(p)for(unsigned i=0;i<n;i++)p[i]=v[i];
#endif
}
void glGetInteger64v(u32 pname,int64_t *values)
{
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
 if(pname==0x821d){if(values)*values=android_gl_extension_count();return;}
#endif
 emit_iv(146,(i32 *)&pname,1);u32 count=0;recv_bytes(&count,4,0);if(count>4096)transport_failed();
 if(values)recv_bytes(values,count*8,1);
 else{unsigned char scratch[256];u32 left=count*8;while(left){u32 n=left>sizeof(scratch)?sizeof(scratch):left;recv_bytes(scratch,n,0);left-=n;}unlock_record();}
}
void glGetFloatv(u32 pname,float *p) {
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
 if(pname==0x821d){if(p)*p=(float)android_gl_extension_count();return;}
#endif
#if defined(GL_FORWARD_QNX) || defined(GL_FORWARD_ANDROID_SHARED_RAM)
 native_state_query(3,pname,p,4);
#else
 emit_iv(107,(i32 *)&pname,1);float v[16];if(recv_all(v,64)<0)return;
 unsigned n=(pname==0xc22 || pname==0x8005)?4:(pname==0xb70 || pname==0x846d || pname==0x846e?2:1);
 if(p)for(unsigned i=0;i<n;i++)p[i]=v[i];
#endif
}


#ifndef GL_FORWARD_QNX
int slog2f(void) { return 0; }
int slog2c(void) { return 0; }
int slog2_register(void) { return 0; }
#endif



void glBindFramebuffer(u32 target,u32 object){u32 p[]={(u32)target,(u32)object};emit_iv(60,(i32 *)p,2);}
void glBindRenderbuffer(u32 target,u32 object){u32 p[]={(u32)target,(u32)object};emit_iv(61,(i32 *)p,2);}
void glBlendColor(float r,float g,float b,float a){float v[4]={r,g,b,a};rec(86,16);PART(v,16);}
void glBlendEquation(u32 mode){u32 p[]={(u32)mode};emit_iv(72,(i32 *)p,1);}
void glBlendEquationSeparate(u32 rgb,u32 alpha){u32 p[]={(u32)rgb,(u32)alpha};emit_iv(73,(i32 *)p,2);}
void glBlendFuncSeparate(u32 sr,u32 dr,u32 sa,u32 da){u32 p[]={(u32)sr,(u32)dr,(u32)sa,(u32)da};emit_iv(71,(i32 *)p,4);}
u32 glCheckFramebufferStatus(u32 target){emit_iv(109,(i32 *)&target,1);u32 out=0;recv_all(&out,4);return out;}
void glClearStencil(i32 value){u32 p[]={(u32)value};emit_iv(67,(i32 *)p,1);}
void glColorMask(u32 r,u32 g,u32 b,u32 a){u32 p[]={(u32)r,(u32)g,(u32)b,(u32)a};emit_iv(66,(i32 *)p,4);}
void glDeleteFramebuffers(i32 n, const u32 *ids) { delete_objects(2, n, ids); }
void glDeleteRenderbuffers(i32 n, const u32 *ids) { delete_objects(3, n, ids); }
void glDeleteTextures(i32 n, const u32 *ids) { delete_objects(0, n, ids); }
void glDepthRangef(float near,float far){float v[2]={near,far};rec(85,8);PART(v,8);}

void glFramebufferRenderbuffer(u32 target,u32 attachment,u32 rbTarget,u32 object){u32 p[]={(u32)target,(u32)attachment,(u32)rbTarget,(u32)object};emit_iv(64,(i32 *)p,4);}
void glFramebufferTexture2D(u32 target,u32 attachment,u32 textureTarget,u32 object,i32 level){u32 p[]={(u32)target,(u32)attachment,(u32)textureTarget,(u32)object,(u32)level};emit_iv(62,(i32 *)p,5);}
static void get_active(u32 op,u32 program,u32 index,i32 capacity,i32 *length,i32 *size,u32 *type,char *name)
{
    if(reflection_active(program,op==123?1:2,index,capacity,length,size,type,name))return;
    if(capacity<0)return;
    u32 count=capacity>4096?4096:(u32)capacity;
    u32 args[3]={program,index,count},result[3]={0};
    emit_iv(op,(i32 *)args,3);
    if(recv_bytes(result,12,0))return;
    char scratch[4096];
    if(count){if(recv_all(scratch,count))return;if(name)memcpy(name,scratch,count);}
    else unlock_record();
    if(length)*length=result[0];if(size)*size=result[1];if(type)*type=result[2];
}
void glGetActiveAttrib(u32 program,u32 index,i32 capacity,i32 *length,i32 *size,u32 *type,char *name)
{get_active(123,program,index,capacity,length,size,type,name);}
void glGetActiveUniform(u32 program,u32 index,i32 capacity,i32 *length,i32 *size,u32 *type,char *name)
{get_active(124,program,index,capacity,length,size,type,name);}
void glGetBooleanv(u32 pname,unsigned char *p) {
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
 if(pname==0x821d){if(p)*p=android_gl_extension_count()!=0;return;}
#endif
#if defined(GL_FORWARD_QNX) || defined(GL_FORWARD_ANDROID_SHARED_RAM)
 native_state_query(2,pname,p,1);
#else
 emit_iv(106,(i32 *)&pname,1);unsigned char v[16];if(recv_all(v,16)<0)return;
 unsigned n=pname==0xc23?4:1;if(p)for(unsigned i=0;i<n;i++)p[i]=v[i];
#endif
}
void glGetShaderPrecisionFormat(u32 shader,u32 precision,i32 *range,i32 *bits) {
 u32 p[2]={shader,precision};emit_iv(108,(i32 *)p,2);i32 v[3]={0,0,0};recv_all(v,12);
 if(range){range[0]=v[0];range[1]=v[1];}if(bits)*bits=v[2];
}
void glHint(u32 target,u32 mode){u32 v[2]={target,mode};emit_iv(87,(i32 *)v,2);}
void glReadPixels(i32 x,i32 y,i32 w,i32 h,u32 format,u32 type,void *pixels)
{
    if(w<0||h<0||w>2048||h>2048||format!=0x1908||type!=0x1401)return;
    if(!w||!h)return;
    i32 args[6]={x,y,w,h,(i32)format,(i32)type};
#if defined(GL_FORWARD_QNX) || defined(GL_FORWARD_ANDROID_SHARED_RAM)
    uint64_t offset=(uintptr_t)pixels;u32 bytes=0;
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
    u32 encoded=0;rec(174,32);PART(args,24);PART(&offset,8);recv_bytes(&bytes,4,0);recv_bytes(&encoded,4,0);
    if(bytes>(u32)w*(u32)h*4||(!pixels&&bytes)||encoded>bytes||(!bytes&&encoded))transport_failed();
    if(encoded&&encoded<bytes){unsigned char *packed=malloc(encoded);if(!packed)transport_failed();recv_all(packed,encoded);int okay=me_bulk_unpack(pixels,bytes,packed,encoded);free(packed);if(!okay)transport_failed();}
    else if(bytes&&encoded==bytes)recv_all(pixels,bytes);else if(bytes)transport_failed();else unlock_record();
#else
    rec(173,32);PART(args,24);PART(&offset,8);recv_bytes(&bytes,4,0);
    if(bytes>(u32)w*(u32)h*4||(!pixels&&bytes))transport_failed();
    if(bytes)recv_all(pixels,bytes);else unlock_record();
#endif
#else
    if(!pixels)return;
    emit_iv(120,args,6);recv_all(pixels,(unsigned)w*h*4);
#endif
}
void glRenderbufferStorage(u32 target,u32 format,i32 width,i32 height){u32 p[]={(u32)target,(u32)format,(u32)width,(u32)height};emit_iv(63,(i32 *)p,4);}
void glScissor(i32 x,i32 y,i32 width,i32 height){u32 p[]={(u32)x,(u32)y,(u32)width,(u32)height};emit_iv(65,(i32 *)p,4);}
void glShaderBinary(i32 count,const u32 *shaders,u32 format,const void *binary,i32 length)
{
    if(count < 0 || length < 0) return;
    u32 h[3]={(u32)count,format,(u32)length};
    rec(110,12+4*count+length);PART(h,12);PART(shaders,4*count);PART(binary,length);
}
void glStencilFunc(u32 func,i32 ref,u32 mask){u32 p[]={(u32)func,(u32)ref,(u32)mask};emit_iv(69,(i32 *)p,3);}
void glStencilFuncSeparate(u32 face,u32 func,i32 ref,u32 mask){u32 p[]={(u32)face,(u32)func,(u32)ref,(u32)mask};emit_iv(76,(i32 *)p,4);}
void glStencilMask(u32 mask){u32 p[]={(u32)mask};emit_iv(68,(i32 *)p,1);}
void glStencilMaskSeparate(u32 face,u32 mask){u32 p[]={(u32)face,(u32)mask};emit_iv(75,(i32 *)p,2);}
void glStencilOp(u32 fail,u32 zfail,u32 pass){u32 p[]={(u32)fail,(u32)zfail,(u32)pass};emit_iv(70,(i32 *)p,3);}
void glStencilOpSeparate(u32 face,u32 fail,u32 zfail,u32 pass){u32 p[]={(u32)face,(u32)fail,(u32)zfail,(u32)pass};emit_iv(77,(i32 *)p,4);}
void glUniform1iv(i32 loc,i32 count,const i32 *v){if(count<0)return;u32 h[2]={(u32)loc,(u32)count};rec(80,8+count*4);PART(h,8);PART(v,count*4);}
void glUniform2f(i32 loc,float x,float y){float v[]={x,y};uni_vec(23,loc,1,2,v);}
void glUniform2i(i32 loc,i32 x,i32 y){i32 v[]={x,y};glUniform2iv(loc,1,v);}
void glUniform2iv(i32 loc,i32 count,const i32 *v){if(count<0)return;u32 h[2]={(u32)loc,(u32)count};rec(81,8+count*8);PART(h,8);PART(v,count*8);}
void glUniform3f(i32 loc,float x,float y,float z){float v[]={x,y,z};uni_vec(24,loc,1,3,v);}
void glUniform3i(i32 loc,i32 x,i32 y,i32 z){i32 v[]={x,y,z};glUniform3iv(loc,1,v);}
void glUniform3iv(i32 loc,i32 count,const i32 *v){if(count<0)return;u32 h[2]={(u32)loc,(u32)count};rec(82,8+count*12);PART(h,8);PART(v,count*12);}
void glUniform4f(i32 loc,float x,float y,float z,float w){float v[]={x,y,z,w};uni_vec(25,loc,1,4,v);}
void glUniform4i(i32 loc,i32 x,i32 y,i32 z,i32 w){i32 v[]={x,y,z,w};glUniform4iv(loc,1,v);}
void glUniform4iv(i32 loc,i32 count,const i32 *v){if(count<0)return;u32 h[2]={(u32)loc,(u32)count};rec(83,8+count*16);PART(h,8);PART(v,count*16);}
void glVertexAttrib1f(u32 index,float x){float v[]={x,0.0,0.0,1.0};rec(84,20);PART(&index,4);PART(v,16);}
void glVertexAttrib1fv(u32 index,const float *v){glVertexAttrib1f(index,v[0]);}
void glVertexAttrib2f(u32 index,float x,float y){float v[]={x,y,0.0,1.0};rec(84,20);PART(&index,4);PART(v,16);}
void glVertexAttrib2fv(u32 index,const float *v){glVertexAttrib2f(index,v[0],v[1]);}
void glVertexAttrib3f(u32 index,float x,float y,float z){float v[]={x,y,z,1.0};rec(84,20);PART(&index,4);PART(v,16);}
void glVertexAttrib3fv(u32 index,const float *v){glVertexAttrib3f(index,v[0],v[1],v[2]);}
void glVertexAttrib4f(u32 index,float x,float y,float z,float w){float v[]={x,y,z,w};rec(84,20);PART(&index,4);PART(v,16);}
void glVertexAttrib4fv(u32 index,const float *v){glVertexAttrib4f(index,v[0],v[1],v[2],v[3]);}


static u32 object_query(u32 kind,u32 object)
{ u32 p[2]={kind,object},value=0;emit_iv(142,(i32 *)p,2);recv_all(&value,4);return value; }
u32 glIsShader(u32 shader) { return object_query(1,shader); }
u32 glIsProgram(u32 program) { return object_query(2,program); }

void glDrawBuffers(i32 count,const u32 *buffers)
{u32 n=count>0?(u32)count:0;if(n>4096||(n&&!buffers))transport_failed();rec(158,4+n*4);PART(&count,4);if(n)PART(buffers,n*4);}
void glReadBuffer(u32 source) {emit_iv(159,(i32 *)&source,1);}
static void sampler_names(u32 operation,i32 count,u32 *ids)
{
 u32 n=count>0?(u32)count:0;if(n>4096||(n&&!ids))transport_failed();
 u32 header[2]={operation,(u32)count};rec(150,8+n*4);PART(header,8);
 for(u32 i=0;i<n;i++){if(operation==1)ids[i]=__sync_add_and_fetch(&g_id,1);PART(ids+i,4);}
 u32 got=0;recv_bytes(&got,4,0);if(got!=(operation==1?n:0))transport_failed();
 if(got)recv_bytes(ids,got*4,1);else unlock_record();
}
void glGenSamplers(i32 count,u32 *ids) {sampler_names(1,count,ids);}
void glDeleteSamplers(i32 count,const u32 *ids) {sampler_names(2,count,(u32 *)ids);}
void glBindSampler(u32 unit,u32 sampler) {u32 p[4]={1,unit,sampler,0};emit_iv(151,(i32 *)p,4);}
void glSamplerParameteri(u32 sampler,u32 pname,i32 value) {u32 p[4]={2,sampler,pname,(u32)value};emit_iv(151,(i32 *)p,4);}
void glSamplerParameterf(u32 sampler,u32 pname,float value) {u32 p[4]={3,sampler,pname,0};memcpy(p+3,&value,4);emit_iv(151,(i32 *)p,4);}
static void sampler_vector(u32 op,u32 sampler,u32 pname,const void *values)
{u32 p[3]={op,sampler,pname},n=pname==0x1004?4:1;if(!values)transport_failed();rec(151,12+n*4);PART(p,12);PART(values,n*4);}
void glSamplerParameteriv(u32 sampler,u32 pname,const i32 *v) {sampler_vector(4,sampler,pname,v);}
void glSamplerParameterfv(u32 sampler,u32 pname,const float *v) {sampler_vector(5,sampler,pname,v);}
static void sampler_query(u32 op,u32 sampler,u32 pname,void *values)
{u32 p[3]={op,sampler,pname};emit_iv(152,(i32 *)p,3);if(!values)transport_failed();recv_all(values,(op!=1&&pname==0x1004?4:1)*4);}
u32 glIsSampler(u32 sampler) {u32 result=0;sampler_query(1,sampler,0,&result);return result;}
void glGetSamplerParameteriv(u32 sampler,u32 pname,i32 *v) {sampler_query(2,sampler,pname,v);}
void glGetSamplerParameterfv(u32 sampler,u32 pname,float *v) {sampler_query(3,sampler,pname,v);}


static u32 texture_parameter_count(u32 pname) {return(pname==0x1004||pname==0x8e46)?4:1;}
static void texture_parameters(u32 kind,u32 target,u32 pname,const void *values)
{u32 args[3]={kind,target,pname},n=texture_parameter_count(pname);rec(161,12+4*n);PART(args,12);PART(values,4*n);}
void glTexParameteriv(u32 target,u32 pname,const i32 *values) {texture_parameters(1,target,pname,values);}
void glTexParameterfv(u32 target,u32 pname,const float *values) {texture_parameters(2,target,pname,values);}
static void get_texture_parameters(u32 kind,u32 target,u32 pname,void *values)
{u32 args[3]={kind,target,pname},out[4];emit_iv(162,(i32 *)args,3);recv_all(out,16);if(values)memcpy(values,out,texture_parameter_count(pname)*4);}
void glGetTexParameteriv(u32 target,u32 pname,i32 *values) {get_texture_parameters(1,target,pname,values);}
void glGetTexParameterfv(u32 target,u32 pname,float *values) {get_texture_parameters(2,target,pname,values);}

#ifdef GL_FORWARD_QNX
#include "qnx-buffer-map.h"
#include "qnx-required-gl.inc"
#endif
#ifdef GL_FORWARD_ANDROID_SHARED_RAM
#include "android-buffer-map.h"
#include "android-gles3-client.h"
#endif
#include "egl-client.h"
#ifdef OEM_GL_NATIVE_BINDINGS
#include "native-aliases.inc"
#endif
