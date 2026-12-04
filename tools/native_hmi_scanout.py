import hashlib,io,json,struct,time
from PIL import Image,ImageChops
from native_android_gl_shared_ram import NativeMemory
import android_task_context
from vlm_platform import walk_user_4k

SOURCE='original_ILM_native_HWC_and_authenticated_HMI'
ILM_HEADER=bytes.fromhex('7f454c460201010000000000000000000300b7000100000010400000000000004000000000000000c8c200000000000000000000400038000700400019001800')
HWC_HEADER=bytes.fromhex('7f454c460201010000000000000000000300b700010000000090010000000000400000000000000090d003000000000000000000400038000a0040001a001800')

class Scanout:
 def __init__(self,hmi):
  self.hmi=hmi;self.memory=None;self.hwc=None;self.ilm=None;self.hmi_stamp=None;self.hmi_image=None;self.hmi_sha=None;self.buffers={};self.output_hash=None;self.encoded={};self.hwc_retry_at=0;self.compose_key=None;self.composite=None;self.presented={}
 def close(self):
  if self.memory:self.memory.close();self.memory=None
 def linux_user(self,a,n):
  h=self.hmi;out=bytearray();pgd=h.address(h.read(h.mm+0x40))
  while n:
   count=min(n,4096-(a&4095));pa=walk_user_4k(a,h.base.tcr,pgd,h.word);out.extend(h.base.physical(pa,count));a+=count;n-=count
  return bytes(out)
 def linux_q(self,a):return int.from_bytes(self.linux_user(a,8),'little')
 def ilm_context(self):
  if self.ilm is not None:return self.ilm
  h=self.hmi;v=h.read(h.mm);seen=set();found=[]
  while v:
   if v in seen or len(seen)>=4096:raise ValueError('Original HMI VMA list changed')
   seen.add(v);f=h.read(v+0xa0)
   if f:
    dent=h.read(f+0x18);length=h.read(dent+0x20)>>32;pointer=h.read(dent+0x28)
    if 0<length<256:
     name=b''.join(h.base.physical(h.address(pointer+i),1)for i in range(length))
     if name==b'libilmControl.so.1.9.1':found.append(h.read(v))
   v=h.read(v+16)
  if not found:raise ValueError('Original ILM control library absent')
  base=min(found)
  if self.linux_user(base,64)!=ILM_HEADER or hashlib.sha256(self.linux_user(base+0x4010,17788)).hexdigest()!='349d0e8769b5ed6e8b51639fcf8ef9f2657745262c9a49c9d17bac5ca9baec3a':raise ValueError('Original ILM executable identity differs')
  ctx=self.linux_q(base+0x1bff0)
  if ctx!=base+0x1c330:raise ValueError('Original ILM context differs')
  self.ilm=ctx;return ctx
 def scene(self):
  q=self.linux_q;read=self.linux_user;ctx=self.ilm_context()
  def linked(head,offset=0):
   out=[];seen=set();n=q(head)
   while n!=head:
    if n in seen or len(seen)>=512 or n<0x10000 or q(q(n)+8)!=n:raise BlockingIOError('Original ILM scene changed')
    seen.add(n);out.append(n-offset);n=q(n)
   return out
  surfaces={}
  for a in linked(ctx+0x30):
   raw=read(a+0x28,104);sid=int.from_bytes(read(a+0x20,4),'little')
   surfaces[sid]=dict(id=sid,source=list(struct.unpack_from('<4I',raw,8)),destination=list(struct.unpack_from('<4I',raw,32)),opacity=struct.unpack_from('<d',raw)[0],attributes=struct.unpack_from('<I',raw,96)[0],orientation=struct.unpack_from('<I',raw,48)[0])
  layers={}
  for a in linked(ctx+0x40):
   lid=int.from_bytes(read(a+0x18,4),'little');props=read(a+0x20,64)
   layers[lid]=(props,[int.from_bytes(read(x+0x20,4),'little')for x in linked(a+0x68,0xa8)])
  screens={}
  for a in linked(ctx+0x50):screens[int.from_bytes(read(a+0x24,4),'little')]=[int.from_bytes(read(x+0x18,4),'little')for x in linked(a+0x60,0x78)]
  for lid in screens[0]:
   props=layers[lid][0]
   if struct.unpack_from('<4I',props,8)!=(0,0,1920,1080)or struct.unpack_from('<4I',props,32)!=(0,0,1920,1080)or struct.unpack_from('<d',props)[0]!=1:raise ValueError('Unsupported original ILM layer transform')
  return [surfaces[sid]for lid in screens[0]for sid in layers[lid][1]]
 def discover_hwc(self):
  h=self.hmi;m=self.memory
  if m is None:self.memory=m=NativeMemory(h.session,h.base.pid)
  m.epoch();m.cache.clear();rows=android_task_context.capture(m.symbols,m.read)
  if rows['issues']:raise BlockingIOError('Original Android task list changed')
  candidates=[]
  for row in rows['tasks']:
   if not row['comm'].startswith('composer@'):continue
   task=int(row['task'],16);mm=m.read(task+0x4d8)
   if not mm:continue
   maps=m.maps(mm);loaded=[x['start']for x in maps if x['file']=='hwcomposer.exynosdrm.so']
   if not loaded:continue
   base=min(loaded)
   if m.user(mm,base,64)!=HWC_HEADER or hashlib.sha256(m.user(mm,base+0x19000,125856)).hexdigest()!='ef7535246c40a3c8e9648633a912e56cd11f832385c6948239397f24c9d1a113':raise ValueError('Original HWC executable identity differs')
   needle=struct.pack('<3Q',*(base+n for n in [0x1f1e8,0x1f1f0,0x1f1f8]))
   for v in maps:
    if v['file']is not None or not v['flags']&2 or v['end']-v['start']>64<<20:continue
    tail=b''
    for a in range(v['start'],v['end'],4096):
     try:b=tail+m.user(mm,a,min(4096,v['end']-a))
     except (ValueError,KeyError,AssertionError):tail=b'';continue
     origin=a-len(tail);tail=b[-23:];at=0
     while True:
      pos=b.find(needle,at)
      if pos<0:break
      at=pos+1;p=origin+pos-0x70
      if p<v['start']or p+0x138>v['end']:continue
      raw=m.user(mm,p,0x138)
      if raw[:8]==bytes.fromhex('5444574801000002')and struct.unpack_from('<Q',raw,8)[0]==base+0x3c8d8:
       candidates.append(dict(pid=row['pid'],task=task,mm=mm,object=p,base=base,header=raw[:0x88]))
  if not candidates:raise ProcessLookupError('Original HWC device is not running')
  if len(candidates)!=1:raise BlockingIOError('Original HWC device is not uniquely bound')
  self.hwc=candidates[0]
 def current_targets(self):
  if self.hwc is None:self.discover_hwc()
  m=self.memory;h=self.hwc;m.epoch()
  if m.read(h['task']+0x4d8)!=h['mm']or m.user(h['mm'],h['object'],0x88)!=h['header']:self.hwc=None;raise ProcessLookupError('Original HWC process changed')
  def q(a):return int.from_bytes(m.user(h['mm'],a,8),'little')
  rows={};seen=set()
  def visit(n,parent):
   n&=0x00ffffffffffffff
   if not n:return
   if n in seen or len(seen)>=16:raise BlockingIOError('Original HWC display tree changed')
   seen.add(n);raw=m.user(h['mm'],n,0x4f0)
   if struct.unpack_from('<Q',raw,16)[0]&0x00ffffffffffffff!=parent:raise BlockingIOError('Original HWC display parent changed')
   key=struct.unpack_from('<Q',raw,32)[0];body=n+0x30;display=struct.unpack_from('<Q',raw,0x3d0)[0]
   if key!=display or key not in (0,1):raise ValueError('Original physical HWC display identity differs')
   rows[key]=body;visit(struct.unpack_from('<Q',raw)[0],n);visit(struct.unpack_from('<Q',raw,8)[0],n)
  visit(q(h['object']+0x110),h['object']+0x110)
  if len(rows)!=q(h['object']+0x118):raise BlockingIOError('Original HWC display count changed')
  return rows
 def pixels(self,body,display):
  m=self.memory;h=self.hwc;mm=h['mm']
  for attempt in range(4):
   target=m.user(mm,body+0x3d8,16);handle,fence=struct.unpack_from('<Qi',target)
   if not handle:raise ProcessLookupError('Original HWC has no submitted client target')
   if fence!=-1:continue
   raw=m.user(mm,handle,0x108);version,nfds,nints=struct.unpack_from('<3i',raw)
   if version!=12 or nfds+nints!=0x53 or struct.unpack_from('<I',raw,32)[0]!=0x03141592:raise ValueError('Original native mapper handle differs')
   width,height,fmt=struct.unpack_from('<3I',raw,44);stride=struct.unpack_from('<I',raw,72)[0];usage=struct.unpack_from('<Q',raw,56)[0]|struct.unpack_from('<Q',raw,64)[0];address=struct.unpack_from('<Q',raw,256)[0]
   if(width,height)!=(1920,1080)or stride<width or stride>32768 or fmt not in(1,2,5)or usage&(1<<14)or not address:raise ValueError('Unsupported or protected original HWC client target')
   size=stride*height*4;pixels=m.user_raster(mm,address,size)
   if pixels!=m.user_raster(mm,address,size)or target!=m.user(mm,body+0x3d8,16)or raw!=m.user(mm,handle,0x108):continue
   cached=self.buffers.get(display);layout=(fmt,width,height,stride)
   if cached is not None and cached[0]==layout and cached[1]==pixels:image,digest=cached[2:]
   else:
    mode='BGRA'if fmt==5 else'RGBA';image=Image.frombytes('RGBA',(width,height),pixels,'raw',mode,stride*4)
    if fmt==2:image.putalpha(255)
    digest=hashlib.sha256(pixels).hexdigest();self.buffers[display]=(layout,pixels,image,digest)
   return image,dict(display=display,HWC_pid=h['pid'],HWC_display_object=hex(body),native_handle=hex(handle),CPU_mapping=hex(address),first_physical=hex(m.user_page(mm,address)),format=fmt,stride=stride,width=width,height=height,pixel_sha256=digest,double_read_equal=True,acquire_fence=-1,captured_unix=time.time())
  raise BlockingIOError('Original HWC client target is being submitted')
 def sample(self,proof,*,image_format='PNG'):
  if image_format not in ('PNG','JPEG'):raise ValueError('Unsupported native image format')
  scene=self.scene()
  if scene!=self.scene():raise BlockingIOError('Original ILM state changed')
  active=[x for x in scene if not x['attributes']&0x80000000 and x['opacity']>0]
  wanted={36:0,108:1};bound=[x for x in active if x['id']in wanted]
  path=self.hmi.session/'gl-forward-frame.ppm.pam';before=path.stat();stamp=(before.st_ino,before.st_size,before.st_mtime_ns)
  if stamp!=self.hmi_stamp:
   raw=path.read_bytes();after=path.stat()
   if stamp!=(after.st_ino,after.st_size,after.st_mtime_ns):raise BlockingIOError('Original HMI RGBA frame changed')
   header,pixels=raw.split(b'ENDHDR\n',1)
   if header!=b'P7\nWIDTH 1920\nHEIGHT 1080\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\n'or len(pixels)!=1920*1080*4:raise ValueError('Original HMI RGBA frame layout differs')
   self.hmi_image=Image.frombytes('RGBA',(1920,1080),pixels);self.hmi_sha=hashlib.sha256(raw).hexdigest();self.hmi_stamp=stamp
  hmi=self.hmi_image;targets={};cache={};planes=[];missing=[];pending=[]
  if bound:
   if self.hwc is None and time.monotonic()<self.hwc_retry_at:missing=[wanted[p['id']]for p in bound]
   else:
    try:targets=self.current_targets()
    except ProcessLookupError:
     self.hwc=None;self.presented.clear();self.buffers.clear();self.hwc_retry_at=time.monotonic()+1;missing=[wanted[p['id']]for p in bound]
  for p in bound:
   display=wanted[p['id']]
   if display not in missing and display not in cache:
    try:
     cache[display]=self.pixels(targets[display],display);self.presented[display]=cache[display]
    except ProcessLookupError:
     self.presented.pop(display,None);self.buffers.pop(display,None);missing.append(display)
    except BlockingIOError:
     pending.append(display)
     if display in self.presented:
      image,receipt=self.presented[display];cache[display]=(image,dict(receipt,retained_previous_frame=True,source_age_seconds=max(0,time.time()-receipt['captured_unix'])))
     else:missing.append(display)
  compose_key=(repr(scene),self.hmi_sha,tuple((display,entry[1].get('pixel_sha256',id(entry[0])))for display,entry in cache.items()),tuple(missing))
  reuse=compose_key==self.compose_key and self.composite is not None
  output=self.composite if reuse else Image.new('RGB',(1920,1080));black=True
  for p in active:
   sid=p['id']
   if sid==9002 and p['source']==[0,0,1,1]and p['destination']==[0,0,1,1]:continue
   if sid==16:
    if p['source']!=[0,0,1920,1080]or p['destination']!=p['source']or p['opacity']!=1 or p['orientation']:raise ValueError('Unsupported original HMI plane transform')
    if not reuse:
     if black:output=hmi.convert('RGB')
     else:
      alpha=hmi.getchannel('A');inv=ImageChops.invert(alpha)
      output=Image.merge('RGB',tuple(ImageChops.add(src,ImageChops.multiply(dst,inv))for src,dst in zip(hmi.split()[:3],output.split())))
     black=False
    continue
   if sid not in wanted:raise ValueError('Original visible plane has no native source: '+str(sid))
   sx,sy,sw,sh=p['source'];dx,dy,dw,dh=p['destination']
   if(sx,sy)!=(0,0)or(sw,sh)!=(dw,dh)or p['orientation']or not(0<=dx<dx+dw<=1920 and 0<=dy<dy+dh<=1080):raise ValueError('Unsupported original panel-aligned Android viewport')
   display=wanted[sid]
   if display in missing:continue
   image,receipt=cache[display]
   if not reuse:
    box=(dx,dy,dx+dw,dy+dh);region=image.crop(box)
    if p['opacity']!=1:region.putalpha(region.getchannel('A').point(lambda a:round(a*p['opacity'])))
    output.paste(region,(dx,dy),region.getchannel('A'));black=False
   planes.append(dict(ILM_surface=sid,source_rectangle=p['source'],destination_rectangle=p['destination'],coordinate_space='original Android physical-panel scanout clipped by original ILM viewport',**receipt))
  if scene!=self.scene():raise BlockingIOError('Original ILM visibility changed during scanout')
  self.hmi.check_live()
  if self.memory:self.memory.epoch()
  digest=self.output_hash if reuse else hashlib.sha256(output.tobytes('raw','BGRX')).hexdigest()
  self.compose_key=compose_key;self.composite=output
  if digest!=self.output_hash:self.encoded={};self.output_hash=digest
  if image_format not in self.encoded:
   data=io.BytesIO();output.save(data,format=image_format,**({'quality':90,'subsampling':0}if image_format=='JPEG'else{}));self.encoded[image_format]=data.getvalue()
  png=self.encoded[image_format];proof=dict(proof,frame_source=SOURCE,composition_source=SOURCE,HMI_RGBA_sha256=self.hmi_sha,native_planes=planes,unavailable_displays=missing,pending_displays=pending,ILM_render_order=[p['id']for p in active],pixel_buffer_sha256=digest,image_sha256=hashlib.sha256(png).hexdigest(),image_format=image_format,mime_type='image/jpeg'if image_format=='JPEG'else'image/png',source_frame_mtime_ns=before.st_mtime_ns,scope='Original live ILM visibility/order, panel-coordinate native HWC client targets and premultiplied authenticated HMI RGBA; no screencap or browser overlay')
  proof['png_sha256'if image_format=='PNG'else'jpeg_sha256']=hashlib.sha256(png).hexdigest()
  return png,proof
