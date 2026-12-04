from pathlib import Path
import ast,textwrap,threading,sys
source=Path(sys.argv[1]if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'src/emu/original_8704_vm.py').read_text();tree=ast.parse(source);cls=next(x for x in tree.body if isinstance(x,ast.ClassDef)and x.name=='NativeInteractiveConsole');fn=next(x for x in cls.body if isinstance(x,ast.FunctionDef)and x.name=='_transmit');code=textwrap.dedent(ast.get_source_segment(source,fn))
class Clock:
 now=0.
 def monotonic(self):return self.now
 def sleep(self,n):self.now+=n
clock=Clock();space={'time':clock};exec(code,space)
class Wire:
 def __init__(self):self.data=b''
 def sendall(self,b):self.data+=b
class Fixture:
 def __init__(self,foreign):self.direct_wire=None;self.keys={'android':(4,b'KEY')};self.closed=threading.Event();self.lock=threading.Lock();self.socket=Wire();self.byte_delay=.003;self.calls=0;self.foreign=foreign
 def focus(self):
  self.calls+=1
  if self.calls==3:return {'host_monotonic':clock.now+.001,'vmid':3,'read_only':False}if self.foreign else None
  return {'host_monotonic':clock.now+.001,'vmid':4,'read_only':False}
line=b'abcdefghijklmnopqrstuvwxyz0123456789\r';transient=Fixture(False)
try:space['_transmit'](transient,'android',line);ok=transient.socket.data==b'KEY'+line
except ValueError as e:print('TRANSIENT_ERROR='+str(e));ok=False
print('TRANSIENT_EXACT_LINE_DELIVERED='+str(ok));foreign=Fixture(True)
try:space['_transmit'](foreign,'android',line);blocked=False
except ValueError:blocked=foreign.socket.data==b'KEY'+line[:16]
print('FOREIGN_FOCUS_STILL_BLOCKED='+str(blocked));sys.exit(0 if ok and blocked else 1)
