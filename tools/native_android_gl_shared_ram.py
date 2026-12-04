from pathlib import Path
import argparse,hashlib,json,mmap,os,re,struct,subprocess,sys,time
from collections import deque
ROOT=Path(__file__).resolve().parents[1]
if not(ROOT/'src/emu').is_dir():ROOT=Path.cwd()
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'src/emu')]
from hvf_qnx import owner
from original_8704_vm import QMP
from vlm_platform import walk_guest_4k,walk_user_4k
import android_task_context as tasks

class NativeMemory:
 def __init__(self,session,pid):
  self.session=Path(session);self.pid=pid;self.symbols=json.loads((ROOT/'var/inputs/symbols/android-symbols.json').read_bytes());assert self.symbols['sha256']==tasks.ANDROID_SHA
  self.names={x['name']:int(x['address'],16)for x in self.symbols['symbols']};self.tcr=int(self.symbols['observed_tcr_el1'],16);self.root=0xa0080000+self.names['swapper_pg_dir']-self.names['_text'];self.cache={};self.banks=[];self.writefds={};self.qmp=None
  j=json.loads((ROOT/'var/hvf/qnx-current.json').read_bytes());assert j['session']==str(self.session);self.qmp_port=j['network_qmp_port']
  for base,name in[(0x40000000,'mach-virt.ram'),(0xa00000000,'exynos-vm4-factory-ram-0'),(0xb80000000,'exynos-vm4-factory-ram-1')]:
   path=self.session/(name+'.temporary-ram');f=path.open('rb');view=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ);self.banks.append((base,len(view),f,view,path))
 def bank(self,address,count):
  for row in self.banks:
   if row[0]<=address and address+count<=row[0]+row[1]:return row
  raise ValueError('Address outside bound native RAM banks')
 def physical(self,address,count):
  base,size,f,view,path=self.bank(address,count);return view[address-base:address-base+count]
 def word(self,address):
  base,size,f,view,path=self.bank(address,8);return struct.unpack_from('<Q',view,address-base)[0]
 def kernel(self,address):
  page=address&~4095
  if page not in self.cache:self.cache[page]=int(walk_guest_4k(page,self.tcr,self.root,self.word)['physical_target'],16)
  return self.cache[page]+(address&4095)
 def read(self,address):return self.word(self.kernel(address))
 def bytes(self,address,count):
  out=bytearray()
  while count:
   n=min(count,4096-(address&4095));out.extend(self.physical(self.kernel(address),n));address+=n;count-=n
  return bytes(out)
 def user_page(self,mm,address):return walk_user_4k(address,self.tcr,self.kernel(self.read(mm+0x40)),self.word)
 def user(self,mm,address,count):
  address&=0x00ffffffffffffff;out=bytearray()
  while count:
   n=min(count,4096-(address&4095));out.extend(self.physical(self.user_page(mm,address),n));address+=n;count-=n
  return bytes(out)
 def user_raster(self,mm,address,count):
  address&=0x00ffffffffffffff
  if not 0<count<=256<<20:raise ValueError('Native raster size differs')
  pgd=self.kernel(self.read(mm+0x40));key=(mm,address,count,pgd)
  cache=getattr(self,'raster_maps',None)
  if cache is None:self.raster_maps=cache={}
  cached=cache.get(key)
  if cached is not None and any(value!=self.word(at)for at,value in cached[0].items()):
   del cache[key];raise BlockingIOError('Original raster mapping changed')
  if cached is None:
   tables={};spans=[]
   def word(at):
    if at not in tables:tables[at]=self.word(at)
    return tables[at]
   while count:
    n=min(count,4096-(address&4095));physical=walk_user_4k(address,self.tcr,pgd,word)
    if spans and spans[-1][0]+spans[-1][1]==physical:spans[-1][1]+=n
    else:spans.append([physical,n])
    address+=n;count-=n
   cached=(tables,spans)
   if len(cache)>=16:cache.clear()
   cache[key]=cached
  tables,spans=cached;out=b''.join(self.physical(physical,n)for physical,n in spans)
  if pgd!=self.kernel(self.read(mm+0x40))or any(value!=self.word(at)for at,value in tables.items()):
   cache.pop(key,None);raise BlockingIOError('Original raster mapping changed')
  return out
 def maps(self,mm):
  a=self.read(mm);out=[]
  while a:
   start,end,nxt=[self.read(a+x)for x in(0,8,16)];
   if start>=end:raise ValueError('Transient native VMA changed during discovery')
   f=self.read(a+0xa0);name=None
   if f:
    dent=self.read(f+0x18)
    if dent:
     n=self.read(dent+0x20)>>32;pointer=self.read(dent+0x28)
     if 0<n<256:name=self.bytes(pointer,n).decode(errors='replace')
   out.append(dict(vma=a,start=start,end=end,flags=self.read(a+0x50),file=name));a=nxt
   if len(out)>10000:raise ValueError('Native VMA list exceeded bound')
  return out
 def epoch(self):
  j=json.loads((ROOT/'var/hvf/qnx-current.json').read_bytes());n=json.loads((self.session/'native-runtime-state.json').read_bytes());assert j['session']==str(self.session)and n['qemu_pid']==self.pid;os.kill(self.pid,0)
 def store(self,address,data):
  base,size,f,view,path=self.bank(address,len(data))
  if path not in self.writefds:
   fd=os.open(path,os.O_RDWR|os.O_CLOEXEC);assert os.fstat(fd).st_ino==os.fstat(f.fileno()).st_ino;self.writefds[path]=fd
  if os.pwrite(self.writefds[path],data,address-base)!=len(data):raise OSError('Short owned native RAM write')
 def close(self):
  if self.qmp:self.qmp.close()
  for fd in self.writefds.values():os.close(fd)
  for base,size,f,view,path in self.banks:view.close();f.close()

def write_group(memory,entries):
 if not entries:return []
 prepared=[];ended=[]
 for channel,parts,expected in entries:
  assert channel.m is memory
  try:channel.owner()
  except ProcessLookupError:ended.append(channel);continue
  pages={}
  for address,data in parts:
   assert channel.queue<=address and address+len(data)<=channel.queue+channel.size
   for va in range(address&~4095,(address+len(data)+4095)&~4095,4096):pages[va]=memory.user_page(channel.mm,va)
  prepared.append((channel,parts,expected,pages))
 if not prepared:return ended
 memory.epoch()
 if memory.qmp is None:memory.qmp=QMP(memory.qmp_port)
 q=memory.qmp;assert q.execute('query-status')['running'];q.execute('stop');start=time.monotonic()
 try:
  assert not q.execute('query-status')['running'];memory.cache.clear();memory.epoch()
  validated=[]
  for channel,parts,expected,pages in prepared:
   try:channel.owner()
   except ProcessLookupError:ended.append(channel);continue
   if int.from_bytes(memory.user(channel.mm,channel.symbol,8),'little')&0x00ffffffffffffff!=channel.queue:ended.append(channel);continue
   channel.header()
   for off,value in expected.items():assert int.from_bytes(memory.user(channel.mm,channel.queue+off,4),'little')==value
   vma=channel.vma
   assert memory.read(vma+0x40)==channel.mm and memory.read(vma)<=channel.queue and channel.queue+channel.size<=memory.read(vma+8)and memory.read(vma+0x50)&2
   nxt,prev=memory.read(vma+16),memory.read(vma+24)
   assert(not nxt or memory.read(nxt+24)==vma)and(not prev or memory.read(prev+16)==vma)
   if not prev:assert memory.read(channel.mm)==vma
   for va,physical in pages.items():assert memory.user_page(channel.mm,va)==physical
   validated.append((channel,parts,expected,pages))
  for channel,parts,expected,pages in validated:
   for address,data in parts:
    off=0
    while off<len(data):
     va=address+off;n=min(len(data)-off,4096-(va&4095));memory.store(pages[va&~4095]+(va&4095),data[off:off+n]);off+=n
 finally:
  elapsed=time.monotonic()-start
  for channel,_,_,_ in prepared:channel.state['pause_count']+=1;channel.state['pause_seconds']+=elapsed
  q.execute('cont')
 return ended

def write_owned_readback(channel,request,pixels):
 m=channel.m;address=request['address'];width=request['width'];height=request['height'];stride=request['stride'];row=width*4;size=(height-1)*stride+row
 if not 1<=width<=2048 or not 1<=height<=2048 or not row<=stride<=131072 or not 0<address<address+size<=1<<48 or len(pixels)!=row*height or request['flip']not in(0,1):raise RuntimeError('Owned readback layout differs')
 channel.owner();h=channel.header()
 if h[7]!=request['tx_end']or h[8]!=request['tx_end']or h[9]!=h[10]:raise RuntimeError('Owned readback request indices differ')
 key=(address,size);cache=getattr(channel,'bulk_vmas',None)
 if cache is None:channel.bulk_vmas=cache={}
 if key not in cache:
  maps=m.maps(channel.mm);found=[v for v in maps if v['start']<=address and address+size<=v['end']and v['flags']&2]
  if len(found)!=1:raise RuntimeError('Owned readback writable VMA absent')
  if len(cache)>=16:cache.clear()
  cache[key]=found[0]['vma']
 vma=cache[key]
 m.user_raster(channel.mm,address,size);pgd=m.kernel(m.read(channel.mm+0x40));tables,spans=m.raster_maps[(channel.mm,address,size,pgd)]
 segments=[];logical=0
 for physical,count in spans:segments.append((logical,logical+count,physical));logical+=count
 if logical!=size:raise RuntimeError('Owned readback span size differs')
 parts=[];index=0
 for y in range(height):
  source=(height-1-y if request['flip']else y)*row;offset=y*stride;left=row
  while left:
   while index<len(segments)and offset>=segments[index][1]:index+=1
   if index>=len(segments)or offset<segments[index][0]:raise RuntimeError('Owned readback row mapping differs')
   start,end,physical=segments[index];count=min(left,end-offset);parts.append((physical+offset-start,pixels[source:source+count]));offset+=count;source+=count;left-=count
 m.epoch()
 if m.qmp is None:m.qmp=QMP(m.qmp_port)
 q=m.qmp
 if not q.execute('query-status')['running']:raise BlockingIOError('Owned readback runtime currently paused')
 started=time.monotonic();q.execute('stop')
 try:
  if q.execute('query-status')['running']:raise RuntimeError('Owned readback quiescence absent')
  m.cache.clear();m.epoch();channel.owner()
  if int.from_bytes(m.user(channel.mm,channel.symbol,8),'little')&0x00ffffffffffffff!=channel.queue:raise ProcessLookupError('Owned graphics queue changed')
  current=channel.header()
  if current[7:11]!=h[7:11]:raise RuntimeError('Owned readback queue changed before write')
  queue_vma=channel.vma
  if m.read(queue_vma+0x40)!=channel.mm or not m.read(queue_vma)<=channel.queue or not channel.queue+channel.size<=m.read(queue_vma+8)or not m.read(queue_vma+0x50)&2:raise ProcessLookupError('Owned graphics queue VMA changed')
  queue_next,queue_prev=m.read(queue_vma+16),m.read(queue_vma+24)
  if(queue_next and m.read(queue_next+24)!=queue_vma)or(queue_prev and m.read(queue_prev+16)!=queue_vma)or(not queue_prev and m.read(channel.mm)!=queue_vma):raise ProcessLookupError('Owned graphics queue VMA links changed')
  if m.read(vma+0x40)!=channel.mm or not m.read(vma)<=address or not address+size<=m.read(vma+8)or not m.read(vma+0x50)&2:cache.pop(key,None);raise BlockingIOError('Owned readback VMA changed')
  nxt,prev=m.read(vma+16),m.read(vma+24)
  if(nxt and m.read(nxt+24)!=vma)or(prev and m.read(prev+16)!=vma)or(not prev and m.read(channel.mm)!=vma):cache.pop(key,None);raise BlockingIOError('Owned readback VMA links changed')
  if pgd!=m.kernel(m.read(channel.mm+0x40))or any(value!=m.word(at)for at,value in tables.items()):m.raster_maps.pop((channel.mm,address,size,pgd),None);raise BlockingIOError('Owned readback PTE changed')
  for physical,data in parts:m.store(physical,data)
 finally:
  elapsed=time.monotonic()-started;channel.state['pause_count']+=1;channel.state['pause_seconds']+=elapsed;q.execute('cont')
 channel.state['owned_readback_count']=channel.state.get('owned_readback_count',0)+1;channel.state['owned_readback_bytes']=channel.state.get('owned_readback_bytes',0)+len(pixels)

def read_owned_upload(channel,request):
 m=channel.m;address=request['address'];width=request['width'];height=request['height'];stride=request['stride'];row=width*4;size=(height-1)*stride+row
 if not 1<=width<=2048 or not 1<=height<=2048 or not row<=stride<=131072 or not 0<address<address+size<=1<<48 or request['flip']!=0:raise RuntimeError('Owned upload layout differs')
 channel.owner();h=channel.header()
 if h[7]!=request['tx_end']or h[8]!=request['tx_end']or h[9]!=h[10]:raise RuntimeError('Owned upload request indices differ')
 key=(address,size);cache=getattr(channel,'upload_vmas',None)
 if cache is None:channel.upload_vmas=cache={}
 if key not in cache:
  maps=m.maps(channel.mm);found=[v for v in maps if v['start']<=address and address+size<=v['end']and v['flags']&1]
  if len(found)!=1:raise RuntimeError('Owned upload readable VMA absent')
  if len(cache)>=16:cache.clear()
  cache[key]=found[0]['vma']
 vma=cache[key]
 m.user_raster(channel.mm,address,size);pgd=m.kernel(m.read(channel.mm+0x40));tables,spans=m.raster_maps[(channel.mm,address,size,pgd)]
 m.epoch()
 if m.qmp is None:m.qmp=QMP(m.qmp_port)
 q=m.qmp
 if not q.execute('query-status')['running']:raise BlockingIOError('Owned upload runtime currently paused')
 started=time.monotonic();q.execute('stop')
 try:
  if q.execute('query-status')['running']:raise RuntimeError('Owned upload quiescence absent')
  m.cache.clear();m.epoch();channel.owner()
  if int.from_bytes(m.user(channel.mm,channel.symbol,8),'little')&0x00ffffffffffffff!=channel.queue:raise ProcessLookupError('Owned graphics queue changed')
  current=channel.header()
  if current[7:11]!=h[7:11]:raise RuntimeError('Owned upload queue changed before snapshot')
  queue_vma=channel.vma
  if m.read(queue_vma+0x40)!=channel.mm or not m.read(queue_vma)<=channel.queue or not channel.queue+channel.size<=m.read(queue_vma+8)or not m.read(queue_vma+0x50)&2:raise ProcessLookupError('Owned graphics queue VMA changed')
  queue_next,queue_prev=m.read(queue_vma+16),m.read(queue_vma+24)
  if(queue_next and m.read(queue_next+24)!=queue_vma)or(queue_prev and m.read(queue_prev+16)!=queue_vma)or(not queue_prev and m.read(channel.mm)!=queue_vma):raise ProcessLookupError('Owned graphics queue VMA links changed')
  if m.read(vma+0x40)!=channel.mm or not m.read(vma)<=address or not address+size<=m.read(vma+8)or not m.read(vma+0x50)&1:cache.pop(key,None);raise BlockingIOError('Owned upload VMA changed')
  nxt,prev=m.read(vma+16),m.read(vma+24)
  if(nxt and m.read(nxt+24)!=vma)or(prev and m.read(prev+16)!=vma)or(not prev and m.read(channel.mm)!=vma):cache.pop(key,None);raise BlockingIOError('Owned upload VMA links changed')
  if pgd!=m.kernel(m.read(channel.mm+0x40))or any(value!=m.word(at)for at,value in tables.items()):m.raster_maps.pop((channel.mm,address,size,pgd),None);raise BlockingIOError('Owned upload PTE changed')
  snapshot=m.user_raster(channel.mm,address,size);pixels=b''.join(snapshot[y*stride:y*stride+row]for y in range(height))
 finally:
  elapsed=time.monotonic()-started;channel.state['pause_count']+=1;channel.state['pause_seconds']+=elapsed;q.execute('cont')
 return pixels

class Channel:
 MAGIC=0x315249574247454d
 def __init__(self,memory,row,symbol,module,asset,host,expected=None):
  self.m=memory;self.pid=row['pid'];self.task=int(row['task'],16);self.mm=self.m.read(self.task+0x4d8);self.symbol=symbol;self.queue=int.from_bytes(self.m.user(self.mm,symbol,8),'little')&0x00ffffffffffffff
  if expected is not None and self.mm!=expected['mm']:raise ProcessLookupError('Discovered original graphics mm changed')
  if not self.queue:raise BlockingIOError('Original client has not allocated its queue')
  h=struct.unpack('<Q10I',self.m.user(self.mm,self.queue,48));self.cap=h[4];self.size=h[2]
  if h[6]:raise BlockingIOError('Original graphics queue already closed')
  assert self.cap in(65536,1048576)and self.size==64+self.cap*2
  maps=self.m.maps(self.mm);self.vma=next(x['vma']for x in maps if x['start']<=self.queue and self.queue+self.size<=x['end']and x['flags']&2)
  base=min(x['start']for x in maps if x['file']==module)
  if expected is not None and(base!=expected['base']or self.queue!=expected['queue']):raise BlockingIOError('Discovered original graphics mapping changed')
  assert self.m.user(self.mm,base,64)==asset[:64];self.owner();self.header();self.pending=bytearray();self.reply=bytearray();self.stderr=bytearray();self.parser=bytearray();self.remaining=0;self.bulk=None;self.bulk_body=None;self.bulk_wire=bytearray()
  self.state=dict(native_pid=self.pid,task=hex(self.task),mm=hex(self.mm),queue=hex(self.queue),symbol=hex(symbol),capacity=self.cap,phase='initializing',tx_bytes=0,rx_bytes=0,pause_count=0,pause_seconds=0,op_counts={})
  env={k:v for k,v in os.environ.items()if not k.startswith(('MHI2_','MEB_QNX_GL_'))};env.update(DYLD_LIBRARY_PATH=str(ROOT/'.local/angle-sdk/lib'),MEB_QNX_GL_STRICT='original-gtf-v1',MEB_QNX_GL_ORIGINAL_PID=str(self.pid))
  self.child=subprocess.Popen([str(host)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,bufsize=0)
  for stream in[self.child.stdin,self.child.stdout,self.child.stderr]:os.set_blocking(stream.fileno(),False)
  self.state['host_pid']=self.child.pid;self.write([(self.queue+24,struct.pack('<I',1))],{24:0});self.state['phase']='actual_original_GLES_to_Metal'
 def owner(self):
  p=self.m.read(self.task+0x5f0)
  if not p or self.m.read(p+0x68)!=self.m.names['init_pid_ns']or self.m.read(p+0x60)&0xffffffff!=self.pid or self.m.read(self.task+0x4d8)!=self.mm:raise ProcessLookupError('Bound original graphics PID/mm ended')
 def header(self):
  h=struct.unpack('<Q10I',self.m.user(self.mm,self.queue,48));assert h[:5]==(self.MAGIC,1,self.size,self.pid,self.cap)and h[6]==0
  assert(h[7]-h[8])&0xffffffff<=self.cap and(h[9]-h[10])&0xffffffff<=self.cap
  return h
 def write(self,parts,expected):
  if self in write_group(self.m,[(self,parts,expected)]):raise ProcessLookupError('Bound original graphics queue ended')
 def feed(self,data,base=0):
  at=0
  while at<len(data):
   if self.remaining:
    n=min(self.remaining,len(data)-at)
    if self.bulk_body is not None:self.bulk_body.extend(data[at:at+n])
    self.remaining-=n;at+=n
    if not self.remaining and self.bulk_body is not None:
     x,y,width,height,fmt,kind,address,stride,flip=struct.unpack('<6IQ2I',self.bulk_body);size=(height-1)*stride+width*4
     if self.bulk is not None or self.reply or not 1<=width<=2048 or not 1<=height<=2048 or fmt!=0x1908 or kind!=0x1401 or not width*4<=stride<=131072 or flip>1 or not 0<address<address+size<=1<<48:raise RuntimeError('Owned readback request differs')
     if self.bulk_opcode==177 and(x!=0x0de1 or y or flip):raise RuntimeError('Owned upload target differs')
     self.bulk=dict(address=address,width=width,height=height,stride=stride,flip=flip,tx_end=(base+at)&0xffffffff,direction=self.bulk_opcode);self.bulk_body=None;self.bulk_wire.clear()
    continue
   n=min(8-len(self.parser),len(data)-at);self.parser.extend(data[at:at+n]);at+=n
   if len(self.parser)==8:
    op,length=struct.unpack('<II',self.parser);self.parser.clear();assert length<=64*1024*1024;self.remaining=length;self.state.update(last_opcode=op,last_payload_bytes=length);counts=self.state['op_counts'];counts[str(op)]=counts.get(str(op),0)+1
    if op in(176,177):
     self.bulk_opcode=op
     if length!=40:raise RuntimeError('Owned readback descriptor length differs')
     self.bulk_body=bytearray()
 def upload_step(self):
  request=self.bulk;total=request['width']*request['height']*4;stage=request.get('upload_stage','ready');progress=False
  if stage in('ready','ack'):
   if len(self.bulk_wire)<8:
    try:data=os.read(self.child.stdout.fileno(),8-len(self.bulk_wire))
    except BlockingIOError:data=None
    if data:self.bulk_wire.extend(data);progress=True
    if data==b''or self.child.poll()is not None:raise RuntimeError('Owned upload Metal producer ended')
   if len(self.bulk_wire)<8:return progress
   count,status=struct.unpack('<2I',self.bulk_wire)
   if(status and count)or(not status and count!=total):raise RuntimeError('Owned upload Metal reply differs')
   if status or stage=='ack':
    self.reply.extend(self.bulk_wire);self.bulk=None;self.bulk_wire.clear()
    if not status:self.state['owned_upload_count']=self.state.get('owned_upload_count',0)+1;self.state['owned_upload_bytes']=self.state.get('owned_upload_bytes',0)+total
    return True
   if self.pending or self.header()[8]!=request['tx_end']:return progress
   try:request['pixels']=read_owned_upload(self,request)
   except BlockingIOError:return progress
   request['upload_stage']='send';request['upload_sent']=0;self.bulk_wire.clear();stage='send';progress=True
  if stage=='send':
   body=request['pixels'];deadline=time.monotonic()+.002
   for _ in range(64):
    at=request['upload_sent']
    try:n=os.write(self.child.stdin.fileno(),memoryview(body)[at:at+262144])
    except BlockingIOError:break
    if not n:break
    request['upload_sent']+=n;progress=True
    if request['upload_sent']==len(body):del request['pixels'];request['upload_stage']='ack';break
    if time.monotonic()>=deadline:break
  return progress
 def step(self,deferred=None):
  self.owner();h=self.header();th,tt,rh,rt=h[7:11];parts=[];expected={};progress=False;count=(th-tt)&0xffffffff
  if count and len(self.pending)<self.cap*2:
   at=tt&(self.cap-1);n=min(count,self.cap-at);data=self.m.user(self.mm,self.queue+64+at,n);self.pending.extend(data);self.feed(data,tt);parts.append((self.queue+36,struct.pack('<I',(tt+n)&0xffffffff)));expected[36]=tt;self.state['tx_bytes']+=n
  if self.pending:
   try:n=os.write(self.child.stdin.fileno(),self.pending)
   except BlockingIOError:n=0
   if n:del self.pending[:n]
  try:data=os.read(self.child.stderr.fileno(),65536)
  except BlockingIOError:data=None
  if data:self.stderr.extend(data);del self.stderr[:-65536]
  if self.bulk is not None and self.bulk.get('direction')==177:
   progress=self.upload_step()or progress
  elif self.bulk is not None:
   total=self.bulk['width']*self.bulk['height']*4;wire_size=8+total
   deadline=time.monotonic()+.002
   for _ in range(64):
    target=8 if len(self.bulk_wire)<8 else 8+struct.unpack_from('<I',self.bulk_wire)[0]
    if target>wire_size:raise RuntimeError('Owned readback Metal payload exceeds original raster')
    if len(self.bulk_wire)>=target:break
    try:data=os.read(self.child.stdout.fileno(),min(262144,target-len(self.bulk_wire)))
    except BlockingIOError:break
    if data:self.bulk_wire.extend(data);progress=True
    if data==b''or self.child.poll()is not None:raise RuntimeError('Owned readback Metal producer ended')
    if time.monotonic()>=deadline:break
   if len(self.bulk_wire)>=8:
    count,status=struct.unpack_from('<2I',self.bulk_wire)
    if(status and count)or(not status and count!=total)or len(self.bulk_wire)>8+count:raise RuntimeError('Owned readback Metal reply differs')
    if len(self.bulk_wire)==8+count and self.header()[8]==self.bulk['tx_end']:
     try:
      if not status:write_owned_readback(self,self.bulk,bytes(self.bulk_wire[8:]))
     except BlockingIOError:pass
     else:self.reply.extend(self.bulk_wire[:8]);self.bulk=None;self.bulk_wire.clear()
  elif len(self.reply)<self.cap*8:
   try:data=os.read(self.child.stdout.fileno(),self.cap)
   except BlockingIOError:data=None
   if data:self.reply.extend(data)
   if data==b''or self.child.poll()is not None:raise RuntimeError('Owned strict Metal producer ended: '+str(self.child.poll()))
  try:data=os.read(self.child.stderr.fileno(),65536)
  except BlockingIOError:data=None
  if data:self.stderr.extend(data);del self.stderr[:-65536]
  used=(rh-rt)&0xffffffff
  if self.reply and used<self.cap:
   at=rh&(self.cap-1);n=min(len(self.reply),self.cap-used,self.cap-at);parts.extend([(self.queue+64+self.cap+at,bytes(self.reply[:n])),(self.queue+40,struct.pack('<I',(rh+n)&0xffffffff))]);expected[40]=rh;del self.reply[:n];self.state['rx_bytes']+=n
  if parts:
   if deferred is None:self.write(parts,expected)
   else:deferred.append((self,parts,expected))
  return bool(parts or self.pending or self.reply or progress)
 def close(self,reason):
  if reason!='original_graphics_process_ended':
   try:self.write([(self.queue+28,struct.pack('<I',1))],{28:0})
   except BaseException as error:self.state['close_queue_error']=repr(error)
  self.state.update(phase=reason,stderr_tail=self.stderr.decode(errors='replace'));self.child.stdin.close()
  try:self.state['host_exit']=self.child.wait(timeout=10)
  except subprocess.TimeoutExpired:self.state['host_exit']='still_draining'
  for stream in[self.child.stdout,self.child.stderr]:stream.close()

def module_symbol(asset):
 from elftools.elf.elffile import ELFFile
 import io
 elf=ELFFile(io.BytesIO(asset));assert elf.elfclass==64
 return next(x['st_value']for x in elf.get_section_by_name('.dynsym').iter_symbols()if x.name=='meb_android_gl_wire')

def discovery_worker(args):
 if args.session is None or type(args.qemu_pid)is not int or args.qemu_pid<=1:raise ValueError('Readonly discovery owner required')
 asset=args.module.read_bytes();digest=hashlib.sha256(asset).hexdigest();offset=None if args.console_probe else module_symbol(asset)
 memory=NativeMemory(args.session,args.qemu_pid);excluded=set();control=bytearray();cached={};scans=0;start=args.capture_start;capture=args.session/'exynos-uart.bin'
 os.set_blocking(sys.stdin.fileno(),False)
 def controls():
  nonlocal excluded
  try:data=os.read(sys.stdin.fileno(),65536)
  except BlockingIOError:return True
  if not data:return False
  control.extend(data)
  if len(control)>1<<20:raise ValueError('Discovery control exceeds bound')
  while b'\n'in control:
   line,_,rest=control.partition(b'\n');control[:]=rest;value=json.loads(line)
   if set(value)!={'exclude'}or not isinstance(value['exclude'],list)or len(value['exclude'])>65536 or any(type(x)is not int or x<=0 for x in value['exclude']):raise ValueError('Discovery exclusions differ')
   excluded=set(value['exclude'])
  return True
 try:
  while controls():
   began=time.monotonic();memory.epoch();memory.cache.clear();candidates=[];errors=[];alive=set();requested={}
   if args.console_probe:
    with capture.open('rb')as f:f.seek(start);wire=f.read()
    for found in re.finditer(rb'MEB_ANDROID_GPU_PID=(\d+) WIRE_SYMBOL=(0x[0-9a-f]+)',wire):requested[int(found[1])]=int(found[2],16)
   try:rows=tasks.capture(memory.symbols,memory.read)
   except(ValueError,KeyError,AssertionError)as error:rows={'tasks':[],'issues':[repr(error)]}
   if not rows['issues']:
    for row in rows['tasks']:
     if not controls():return
     npid=row['pid']
     if type(npid)is not int or npid in excluded or(args.console_probe and npid not in requested):continue
     task=int(row['task'],16);mm=None
     try:
      mm=memory.read(task+0x4d8)
      if not mm:continue
      key=(npid,row['task'],mm);alive.add(key);now=time.monotonic();entry=cached.get(key)
      if entry is None or now>=entry['until']:
       vm=memory.maps(mm);mapped=[x['start']for x in vm if x['file']==args.module.name]
       if mapped:
        base=min(mapped);entry=dict(base=base,symbol=requested[npid]if args.console_probe else base+offset,until=now+2)
       else:entry=dict(base=None,until=now+2)
       cached[key]=entry
      if entry['base']is None:continue
      base=entry['base'];symbol=entry['symbol']
      queue=int.from_bytes(memory.user(mm,symbol,8),'little')&0x00ffffffffffffff
      if not queue:continue
      if memory.user(mm,base,64)!=asset[:64]:cached.pop(key,None);continue
      header=struct.unpack('<Q10I',memory.user(mm,queue,48));cap=header[4]
      if header[:2]!=(Channel.MAGIC,1)or cap not in(65536,1048576)or header[2]!=64+2*cap or header[3]!=npid or header[6]:continue
      pid=memory.read(task+0x5f0)
      if not pid or memory.read(pid+0x68)!=memory.names['init_pid_ns']or memory.read(pid+0x60)&0xffffffff!=npid or memory.read(task+0x4d8)!=mm:continue
      candidates.append(dict(row=row,mm=mm,base=base,symbol=symbol,queue=queue))
     except(BlockingIOError,ProcessLookupError,ValueError,KeyError,AssertionError)as error:
      if mm is not None:cached.pop((npid,row['task'],mm),None)
      errors.append(dict(pid=npid,error=repr(error)))
   cached={key:value for key,value in cached.items()if key in alive};scans+=1
   report=dict(type='scan',session=str(args.session),qemu_pid=args.qemu_pid,module_sha256=digest,worker_pid=os.getpid(),scans=scans,seconds=time.monotonic()-began,candidates=candidates,issues=rows['issues'],transient_errors=errors[:16],observed_unix=time.time())
   sys.stdout.write(json.dumps(report,separators=(',',':'))+'\n');sys.stdout.flush()
   time.sleep(max(0,.5-(time.monotonic()-began)))
 finally:
  assert memory.qmp is None and not memory.writefds
  memory.close()

class Discovery:
 def __init__(self,session,pid,module,asset,console_probe,capture_start,command=None):
  self.session=str(session);self.pid=pid;self.digest=hashlib.sha256(asset).hexdigest();self.pending=bytearray();self.output=bytearray();self.stderr=bytearray();self.sent=None;self.sending=None;self.latest=None;self.rows=deque()
  argv=command or[sys.executable,'-B',str(Path(__file__).resolve()),'--discover-worker','--session',self.session,'--qemu-pid',str(pid),'--module',str(module),'--capture-start',str(capture_start),*(['--console-probe']if console_probe else[])]
  self.child=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
  for stream in[self.child.stdin,self.child.stdout,self.child.stderr]:os.set_blocking(stream.fileno(),False)
 def poll(self,excluded):
  values=tuple(sorted(excluded))
  if not self.pending and values!=self.sent:self.pending.extend(json.dumps({'exclude':values},separators=(',',':')).encode()+b'\n');self.sending=values
  if self.pending:
   try:n=os.write(self.child.stdin.fileno(),self.pending)
   except BlockingIOError:n=0
   del self.pending[:n]
   if not self.pending:self.sent=self.sending
  try:data=os.read(self.child.stderr.fileno(),65536)
  except BlockingIOError:data=None
  if data:self.stderr.extend(data);del self.stderr[:-65536]
  try:data=os.read(self.child.stdout.fileno(),65536)
  except BlockingIOError:data=None
  if data:self.output.extend(data)
  if len(self.output)>1<<20:raise ValueError('Discovery reply exceeds bound')
  while b'\n'in self.output:
   line,_,rest=self.output.partition(b'\n');self.output[:]=rest;j=json.loads(line)
   if j.get('type')!='scan'or(j.get('session'),j.get('qemu_pid'),j.get('module_sha256'),j.get('worker_pid'))!=(self.session,self.pid,self.digest,self.child.pid):raise ValueError('Readonly discovery reply owner differs')
   if not isinstance(j.get('candidates'),list)or len(j['candidates'])>512:raise ValueError('Readonly discovery candidate count differs')
   self.rows.extend(j['candidates'])
   if len(self.rows)>1024:raise ValueError('Readonly discovery candidate backlog exceeds bound')
   self.latest={k:v for k,v in j.items()if k!='candidates'};self.latest['candidates']=len(j['candidates'])
  if data==b''or self.child.poll()is not None:raise RuntimeError('Readonly discovery ended: '+str(self.child.poll())+' '+self.stderr.decode(errors='replace'))
  return self.rows.popleft()if self.rows else None
 def close(self):
  self.child.stdin.close()
  try:code=self.child.wait(timeout=3)
  except subprocess.TimeoutExpired:
   self.child.terminate();code=self.child.wait(timeout=5)
  for stream in[self.child.stdout,self.child.stderr]:stream.close()
  return dict(worker_pid=self.child.pid,exit=code,stderr_tail=self.stderr.decode(errors='replace'))

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host',type=Path,default=ROOT/'runtime/darwin/gl-host');ap.add_argument('--module',type=Path,required=True);ap.add_argument('--session',type=Path);ap.add_argument('--state',type=Path);ap.add_argument('--console-probe',action='store_true');ap.add_argument('--once',action='store_true');ap.add_argument('--discover-worker',action='store_true');ap.add_argument('--qemu-pid',type=int);ap.add_argument('--capture-start',type=int,default=0);args=ap.parse_args()
 if args.discover_worker:return discovery_worker(args)
 asset=args.module.read_bytes();module=args.module.name;symbol_offset=None if args.console_probe else module_symbol(asset)
 while True:
  try:session,pid=owner()
  except(FileNotFoundError,ValueError,ProcessLookupError):time.sleep(.2);continue
  if args.session and session!=args.session:raise ValueError('Original runtime epoch differs')
  break
 memory=NativeMemory(session,pid);path=args.state or session/'android-gl-shared-ram.json';capture=session/'exynos-uart.bin';capture_start=capture.stat().st_size;channels={};done=[];seen=set();last_scan=0;last_save=0;discovery=None;record=dict(pid=os.getpid(),qemu_pid=pid,session=str(session),module=str(args.module),module_sha256=hashlib.sha256(asset).hexdigest(),source='original Android owned mmap GLES to strict host Metal',phase='waiting_for_original_graphics_queue',transfer_profile='quiesced-multi-channel-batch-v1',discovery_profile='out-of-process-readonly-v1',bulk_io_profile='bounded-drain-2ms-64syscalls-v1',quiesced_batches=0,quiesced_batch_channels=0)
 def save():
  record['observed_unix']=time.time();record['channels']=[x.state for x in channels.values()];record['completed']=done;temp=path.with_suffix('.tmp');temp.write_text(json.dumps(record,indent=2)+'\n');temp.replace(path)
 save()
 def discover(candidate):
  row=candidate['row'];npid=row['pid']
  if npid in channels or npid in seen:return
  if type(candidate['mm'])is not int or memory.read(int(row['task'],16)+0x4d8)!=candidate['mm']:return
  if not args.console_probe and candidate['symbol']!=candidate['base']+symbol_offset:raise ValueError('Discovered graphics symbol differs')
  try:
   channel=Channel(memory,row,candidate['symbol'],module,asset,args.host,expected=candidate);channels[npid]=channel;record['phase']='actual_original_GLES_to_Metal';save()
  except(BlockingIOError,ProcessLookupError,ValueError):return
 try:
  while True:
   memory.epoch();now=time.monotonic()
   if now-last_scan>=.5:memory.cache.clear();last_scan=now
   if discovery is None:
    discovery=Discovery(session,pid,args.module,asset,args.console_probe,capture_start);record['discovery_worker_pid']=discovery.child.pid
   candidate=discovery.poll(set(channels)|seen)
   if discovery.latest is not None:record['discovery']=discovery.latest
   deferred=[];active=False
   for npid,channel in list(channels.items()):
    try:active=channel.step(deferred)or active
    except ProcessLookupError:channel.close('original_graphics_process_ended');done.append(channel.state);seen.add(npid);del channels[npid]
    except RuntimeError as error:channel.state['error']=str(error);channel.close('strict_host_execution_error');done.append(channel.state);seen.add(npid);del channels[npid]
   if deferred:
    ended=write_group(memory,deferred);record['quiesced_batches']+=1;record['quiesced_batch_channels']+=len(deferred)
    for channel in ended:
     channel.close('original_graphics_process_ended');done.append(channel.state);seen.add(channel.pid);channels.pop(channel.pid,None)
   if candidate is not None:discover(candidate)
   if args.once and done and not channels:record['phase']='original_owned_graphics_roundtrip_ended';break
   if now-last_save>=1:save();last_save=now
   time.sleep(0 if active else .0005)
 except BaseException as error:record.update(phase='concrete_execution_error',error=repr(error));raise
 finally:
  if discovery is not None:record['discovery_stop']=discovery.close()
  for channel in channels.values():channel.close('broker_ended')
  save();memory.close();print(json.dumps(record),flush=True)
if __name__=='__main__':main()
