from pathlib import Path
import importlib.util,sys
R=Path(__file__).resolve().parents[1]
if not(R/'tools').is_dir():R=Path.cwd()
sys.path.insert(0,str(R/'tools'));source=Path(sys.argv[1])if len(sys.argv)>1 else R/'tools/native_guest_command.py';spec=importlib.util.spec_from_file_location('receipt_candidate',source);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Clock:
 now=0.
 def monotonic(self):return self.now
 def sleep(self,n):self.now+=n
class Bridge:
 calls=0
 def __init__(self,permanent=False):self.permanent=permanent
 def focus(self):self.calls+=1;return None if self.permanent or self.calls<4 else {'vmid':4}
 def serial(self,*args):raise AssertionError('A retained command must never be resent')
clock=Clock();m.time=clock;archives=[];m._archive=lambda t,r:archives.append((t,r));ticket=dict(begin='MEBB_0123456789abcdef',command='echo observed-fixture',prefix='',capture='/fixture/original-uart');m._pending={'android':ticket};b=Bridge();m._receipt=lambda t:{'stdout':'observed-fixture\n','exit':0}if b.calls>=4 else None
try:r=m._exchange(b,'android',ticket['command'],reuse_completed=True);okay=r['stdout']=='observed-fixture\n'and len(archives)==1 and not m._pending
except RuntimeError:okay=False
print('TRANSIENT_RECEIPT_REUSED_WITHOUT_RESEND='+str(okay));m._pending={'android':ticket};b=Bridge(True);m._receipt=lambda t:None;start=clock.now
try:m._exchange(b,'android',ticket['command'],reuse_completed=True);blocked=False
except RuntimeError:blocked=m._pending['android']is ticket and clock.now-start<=3.02
print('ABSENT_HEARTBEAT_RETAINS_ORIGINAL_NONCE='+str(blocked));sys.exit(0 if okay and blocked else 1)
