from pathlib import Path
import hashlib,importlib.util,json,sys,tempfile,time,types
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
sys.path[:0]=[str(repo/'tools'),str(repo/'src/emu')]
try:
 spec=importlib.util.spec_from_file_location('hmi_rgba_path_fixture',root/'tools/native_hmi_frame.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 with tempfile.TemporaryDirectory(prefix='meb-rgba-path-')as folder:
  session=Path(folder);(session/'native-runtime-state.json').write_text(json.dumps(dict(vm_status='running',observed_at_unix=1)));counts=dict(RGB_reads=0,identities=0)
  class Reader:
   provenance=dict(guest_pid=19)
   def __init__(self,s):self.session=s
   def check_live(self):counts['identities']+=1
   def source_proof(self):
    self.check_live();return dict(qemu_pid=17,guest_pid=19,frame_source='original_hmi_authenticated_ANGLE',width=1920,height=1080,captured_monotonic=time.monotonic())
   def sample(self,**kw):counts['RGB_reads']+=1;return b'redundant RGB',self.source_proof()
   def close(self):pass
  class Scanout:
   def __init__(self,h):pass
   def sample(self,proof,*,image_format):return b'RGBA_'+image_format.encode(),dict(proof,source_frame_mtime_ns=time.time_ns(),image_sha256=hashlib.sha256(image_format.encode()).hexdigest())
   def close(self):pass
  m.owner=lambda:(session,17);m.require_running=lambda *args:None;m.GLCenterReader=Reader;m.Scanout=Scanout
  for fmt in ['PNG','JPEG']:
   data,proof=m.sample(image_format=fmt);assert data==b'RGBA_'+fmt.encode()and proof['qemu_pid']==17
  print('formats=PNG,JPEG RGB_reads='+str(counts['RGB_reads'])+' live_checks='+str(counts['identities']))
  assert counts['RGB_reads']==0,'RGB source decoded/hashed/encoded before RGBA composition'
  assert counts['identities']>=4
  m.close()
 print('NATIVE_HMI_RGBA_PATH_PASS single_pixel_source=RGBA duplicate_RGB=removed identities=checked')
except Exception as e:print('NATIVE_HMI_RGBA_PATH_FAIL '+repr(e));raise SystemExit(2)
