from pathlib import Path
from types import SimpleNamespace
import importlib.util,json,sys,tempfile,contextlib,io
R=Path(__file__).resolve().parents[1]
if not(R/'src/emu').is_dir():R=Path.cwd()
sys.path[:0]=[str(R/'tools'),str(R/'src/emu')];source=Path(sys.argv[1])if len(sys.argv)>1 else R/'tools/native_android_gl_shared_ram.py';spec=importlib.util.spec_from_file_location('native_discovery_fixture',source);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Clock:
 def __init__(self):self.value=1.
 def monotonic(self):return self.value
 def time(self):return 1000+self.value
 def sleep(self,n):self.value+=n
clock=Clock();created={};scans=[];lookup=[];rows=[dict(pid=1000+i,comm='fixture',task=hex(0x100000+i*0x10000))for i in range(104)]
class Memory:
 def __init__(self,*args):self.cache={};self.symbols={}
 def epoch(self):
  if clock.value>10:raise AssertionError('fixture discovery failed to finish')
 def read(self,a):return a-0x4d8
 def maps(self,mm):
  clock.sleep(.004);lookup.append(mm);return [dict(file='mbforward.so',start=0x10000)]
 def user(self,mm,*args):return (1 if mm in[int(rows[i]['task'],16)for i in[0,103]]else 0).to_bytes(8,'little')
 def close(self):pass
class Channel:
 def __init__(self,memory,row,*args):self.pid=row['pid'];self.times=[];self.state=dict(native_pid=self.pid,phase='fixture');created[self.pid]=self
 def step(self):
  if clock.value>=3:raise ProcessLookupError('fixture original process ended')
  self.times.append(clock.value)
 def close(self,reason):self.state['phase']=reason
m.NativeMemory=Memory;m.Channel=Channel;m.time=clock
with tempfile.TemporaryDirectory(prefix='native-discovery-regression-')as d:
 session=Path(d);(session/'exynos-uart.bin').write_bytes(b'');m.owner=lambda:(session,123)
 def capture(*args):clock.sleep(.029);scans.append(clock.value);return dict(tasks=rows,issues=[])
 m.tasks=SimpleNamespace(capture=capture);original=sys.argv;sys.argv=[str(source),'--module',str(R/'src/hvf_android/runtime/renderer/softpipe/aarch64/mbforward.so'),'--session',str(session),'--once']
 try:
  with contextlib.redirect_stdout(io.StringIO()):m.main()
 finally:sys.argv=original
 gaps=[b-a for c in created.values()for a,b in zip(c.times,c.times[1:])];maximum=max(gaps,default=1000);complete=set(created)=={1000,1103}and all(c.times for c in created.values());print('DISCOVERED_ORIGINAL_PROCESS_FIXTURES='+str(sorted(created)));print('MAX_ACTIVE_PUMP_GAP_MS=%.3f'%(maximum*1000));print('COMPLETE_DISCOVERY='+str(complete));print('SOURCE_NATIVE_CHANNEL_AND_IDENTITY_GUARDS_UNCHANGED='+str(source.read_text().split('def main():')[0]==(R/'tools/native_android_gl_shared_ram.py').read_text().split('def main():')[0]));sys.exit(0 if complete and maximum<.075 else 91)
