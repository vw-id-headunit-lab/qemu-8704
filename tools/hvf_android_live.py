from pathlib import Path
import fcntl,hashlib,io,json,mmap,os,socket,struct,threading,time
from PIL import Image
from hvf_console import ROOT
from hvf_guest_command import session,run
SOURCE='original_android_HVF_HWC_client_target/main'
_checked=None
_checked_at=0

def state():
 global _checked,_checked_at
 j=json.loads((ROOT/'var/hvf/android-current.json').read_bytes());identity=(j['session'],j['qemu_pid'])
 if not j.get('adapted_kernel')or j.get('display_width')!=1920 or j.get('display_height')!=1080:raise ValueError('Android HVF display binding unavailable')
 os.kill(j['qemu_pid'],0)
 if identity!=_checked or time.monotonic()-_checked_at>=1:
  s,actual,port=session('android')
  if (str(s),actual['qemu_pid'])!=identity:raise ValueError('Android HVF identity changed')
  _checked=identity;_checked_at=time.monotonic()
 return j

def owner():
 j=state();return Path(j['session']),j['qemu_pid']

def read_frame(path):
 with Path(path).open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as shared:
  for _ in range(16):
   header=shared[:64];magic,sequence,at,packet_magic,w,h,stride,fmt,size,index,reserved=struct.unpack('<8sQd8I8x',header)
   if magic!=b'MEBHVF01'or not sequence or sequence%2:time.sleep(.001);continue
   if packet_magic!=0x4d524642 or not 1<=w<=4096 or not 1<=h<=4096 or not w<=stride<=8192 or fmt not in(1,2,4)or size!=stride*h*(2 if fmt==4 else 4)or size>32*1024*1024:raise ValueError('Android HVF framebuffer format differs')
   data=shared[64:64+size]
   if shared[:64]==header:return data,dict(width=w,height=h,stride=stride,format=fmt,frame_index=index,received_unix=at,sequence=sequence)
  raise RuntimeError('Android HVF framebuffer is being updated')

def sample(display='main',*,image_format='PNG'):
 if display!='main':raise ValueError('HVF framebuffer display differs')
 j=state();data,p=read_frame(Path(j['session'])/'android-frame.shared')
 if(p['width'],p['height'])!=(1920,1080):raise ValueError('Android HVF physical display size differs')
 mode='RGB'if p['format']==4 else'RGBA';decoder='BGR;16'if p['format']==4 else'RGBX'if p['format']==2 else'RGBA';im=Image.frombytes(mode,(p['width'],p['height']),data,'raw',decoder,p['stride']*(2 if p['format']==4 else 4));buffer=io.BytesIO()
 if image_format=='JPEG':im.convert('RGB').save(buffer,format='JPEG',quality=85)
 elif image_format=='PNG':im.save(buffer,format='PNG')
 else:raise ValueError('Android HVF image encoding differs')
 encoded=buffer.getvalue();sha=hashlib.sha256(data).hexdigest();proof=dict(p,session=j['session'],qemu_pid=j['qemu_pid'],guest_pid=j['qemu_pid'],frame_source=SOURCE,frame_age_seconds=max(0,time.time()-p['received_unix']),image_sha256=hashlib.sha256(encoded).hexdigest(),sha256=hashlib.sha256(encoded).hexdigest(),pixel_sha256=sha,native_planes=[dict(display=0,pixel_sha256=sha)],display_role='main',logical_display_id=0,physical_display_id=0,adapted_kernel=True)
 return encoded,proof

class InputError(RuntimeError):
 def __init__(self,message,released=False):super().__init__(message);self.released=released

class Input:
 def __init__(self):self.lock=threading.RLock();self.socket=None;self.epoch=None;self.sequence=0;self.held=False;self.lease=None;self.last=None
 def receive(self,size):
  out=bytearray()
  while len(out)<size:
   data=self.socket.recv(size-len(out))
   if not data:raise EOFError('Android HVF input ended')
   out.extend(data)
  return bytes(out)
 def exchange(self,action,x=0,y=0):
  self.sequence+=1;self.socket.sendall(struct.pack('<5I',0x4d424949,self.sequence,action,x,y));magic,seq,status,held=struct.unpack('<4I',self.receive(16))
  if magic!=0x4d424941 or seq!=self.sequence or status:raise InputError('Android HVF uinput acknowledgement differs: '+str((magic,seq,status,held)))
  self.held=bool(held);return self.sequence
 def connect(self,j,epoch):
  if self.socket is not None and self.epoch==epoch:return
  self.close();lease=(Path(j['session'])/'input-bridge.lock').open('a+b')
  try:
   fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB);sock=socket.create_connection(('127.0.0.1',j['input_port']),timeout=2);sock.settimeout(2);self.socket=sock;self.lease=lease;self.epoch=epoch;self.exchange(0)
  except BaseException:
   lease.close();self.close();raise
 def emit(self,events,epoch):
  with self.lock:
   j=state();expected=j['session']+':'+str(j['qemu_pid'])
   if epoch!=expected:raise ValueError('Android HVF touch epoch differs')
   self.connect(j,epoch);held=self.held
   if not isinstance(events,list)or not events:raise ValueError('Android HVF events missing')
   for event in events:
    if not isinstance(event,list)or len(event)!=3 or event[0]not in('down','move','up')or any(type(v)is not int for v in event[1:])or not 0<=event[1]<1920 or not 0<=event[2]<1080:raise ValueError('Android HVF touch event differs')
    if(event[0]=='down'and held)or(event[0]=='move'and not held):raise ValueError('Android HVF gesture order differs')
    held=event[0]!='up'
   started=time.monotonic()
   try:
    for action,x,y in events:self.exchange({'down':1,'move':2,'up':3}[action],x,y);self.last=[x,y]
   except Exception as error:
    released=False
    try:self.exchange(0);released=not self.held
    except Exception:pass
    self.close();raise InputError(str(error),released=released)from error
   return dict(epoch=epoch,sequence=self.sequence,latency_ms=(time.monotonic()-started)*1000,pointer_released=not self.held,source='HVF_kernel_uinput_to_original_Android_InputReader')
 def status(self):
  with self.lock:
   try:
    j=state();self.connect(j,j['session']+':'+str(j['qemu_pid']));return dict(input_ready=True,input_held=self.held,input_source='HVF_kernel_uinput_to_original_Android_InputReader')
   except Exception as error:return dict(input_ready=False,input_held=self.held,input_error=str(error))
 def close(self):
  with self.lock:
   if self.socket:
    try:self.exchange(0)
    except Exception:pass
    self.socket.close();self.socket=None
   if self.lease:self.lease.close();self.lease=None
   self.epoch=None;self.held=False
_input=Input()
def emit(events,epoch):return _input.emit(events,epoch)
def status():return _input.status()
def close():_input.close()
