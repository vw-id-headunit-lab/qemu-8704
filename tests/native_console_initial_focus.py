from pathlib import Path
import ast,textwrap,threading,sys
source=Path(sys.argv[1]if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'src/emu/original_8704_vm.py').read_text();tree=ast.parse(source);cls=next(x for x in tree.body if isinstance(x,ast.ClassDef)and x.name=='NativeInteractiveConsole');fn=next(x for x in cls.body if isinstance(x,ast.FunctionDef)and x.name=='_transmit')
class Clock:
 now=0.
 def monotonic(self):return self.now
 def sleep(self,n):self.now+=n
clock=Clock();space={'time':clock};exec(textwrap.dedent(ast.get_source_segment(source,fn)),space)
class Wire:
 def __init__(self):self.data=b''
 def sendall(self,b):self.data+=b
class Fixture:
 def __init__(self,mode):self.direct_wire=None;self.keys={'android':(4,b'KEY')};self.closed=threading.Event();self.lock=threading.Lock();self.socket=Wire();self.byte_delay=.003;self.calls=0;self.mode=mode
 def focus(self):
  self.calls+=1
  if self.mode=='absent' or self.mode=='transient' and self.calls==1:return None
  return {'host_monotonic':clock.now+.001,'vmid':3 if self.mode=='foreign'else 4,'read_only':self.mode=='readonly'}
line=b'echo original\r';f=Fixture('transient')
try:space['_transmit'](f,'android',line);delivered=f.socket.data==b'KEY'+line
except ValueError:delivered=False
print('INITIAL_TRANSIENT_EXACT_LINE='+str(delivered));okay=delivered
for mode in ['absent','foreign','readonly']:
 f=Fixture(mode)
 try:space['_transmit'](f,'android',line);blocked=False
 except ValueError:blocked=f.socket.data in (b'',b'KEY')
 print(mode.upper()+'_COMMAND_BYTES_BLOCKED='+str(blocked));okay=okay and blocked
sys.exit(0 if okay else 1)
