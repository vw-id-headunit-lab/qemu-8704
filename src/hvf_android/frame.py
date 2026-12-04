from pathlib import Path
import socket,struct,threading,time,json,hashlib,mmap
from PIL import Image
class FrameSink:
 def __init__(self,port,output):
  self.shared_file=(Path(output)/'android-frame.shared').open('w+b');self.shared_file.truncate(32*1024*1024+64);self.shared=mmap.mmap(self.shared_file.fileno(),0);self.sequence=0
  self.avatar_file=(Path(output)/'android-frame-avatar.shared').open('w+b');self.avatar_file.truncate(32*1024*1024+64);self.avatar=mmap.mmap(self.avatar_file.fileno(),0)
  self.port=port;self.output=Path(output);self.closed=False;self.socket=None;self.frames=0;self.last_save={0:0,1:0};self.thread=threading.Thread(target=self.read,daemon=True);self.thread.start()
 def close(self):
  self.closed=True
  if self.socket:
   try:self.socket.shutdown(socket.SHUT_RDWR)
   except OSError:pass
   self.socket.close()
  self.thread.join(timeout=2)
  if not self.thread.is_alive():self.shared.close();self.shared_file.close();self.avatar.close();self.avatar_file.close()
 def take(self,s,n):
  out=bytearray()
  while len(out)<n:
   if self.closed:raise EOFError()
   try:b=s.recv(min(n-len(out),1048576))
   except socket.timeout:continue
   if not b:raise EOFError()
   out.extend(b)
  return bytes(out)
 def read(self):
  while not self.closed:
   try:
    with socket.create_connection(('127.0.0.1',self.port),timeout=1)as s:
     self.socket=s;s.settimeout(.5)
     while not self.closed:
      header=self.take(s,32);magic,w,h,stride,fmt,size,index,reserved=struct.unpack('<8I',header)
      if magic!=0x4d524642 or not 1<=w<=4096 or not 1<=h<=4096 or not w<=stride<=8192 or fmt not in(1,2,4)or size!=stride*h*(2 if fmt==4 else 4)or size>32*1024*1024:raise ValueError('Invalid Android framebuffer packet')
      if reserved not in(0,1):raise ValueError('Android physical display differs')
      shared=self.shared if reserved==0 else self.avatar
      data=self.take(s,size);self.frames+=1;self.sequence+=2
      shared[8:16]=struct.pack('<Q',self.sequence-1)
      shared[64:64+size]=data
      shared[:64]=struct.pack('<8sQd8I8x',b'MEBHVF01',self.sequence,time.time(),magic,w,h,stride,fmt,size,index,reserved)
      if time.monotonic()-self.last_save[reserved]>=1:
       report=dict(width=w,height=h,stride=stride,format=fmt,frame_index=index,received_frames=self.frames,source='Original Android SurfaceFlinger composite via open-source gralloc adapter',host_time=time.time());(self.output/('android-frame.json'if reserved==0 else'android-frame-avatar.json')).write_text(json.dumps(report,indent=2)+'\n');self.last_save[reserved]=time.monotonic()
   except(OSError,EOFError):
    if not self.closed:time.sleep(.1)
   except Exception as error:
    (self.output/'android-frame-error.txt').write_text(repr(error));return
