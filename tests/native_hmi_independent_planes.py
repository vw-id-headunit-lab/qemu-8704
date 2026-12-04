from pathlib import Path
import hashlib,io,runpy,sys,tempfile,time,types
from PIL import Image
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
sys.path[:0]=[str(repo/'tools'),str(repo/'src/emu')]
try:
 Scanout=runpy.run_path(str(root/'tools/native_hmi_scanout.py'))['Scanout']
 with tempfile.TemporaryDirectory(prefix='meb-independent-plane-')as folder:
  path=Path(folder)/'gl-forward-frame.ppm.pam'
  def hmi(value):
   image=Image.new('RGBA',(1920,1080),value);path.write_bytes(b'P7\nWIDTH 1920\nHEIGHT 1080\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n'+image.tobytes());return image
  source=hmi((8,12,16,80));reader=Scanout(types.SimpleNamespace(session=Path(folder),check_live=lambda:None));reader.hwc={}
  scene=[dict(id=108,source=[0,0,640,480],destination=[0,0,640,480],opacity=1,attributes=0,orientation=0),dict(id=16,source=[0,0,1920,1080],destination=[0,0,1920,1080],opacity=1,attributes=0,orientation=0)]
  reader.scene=lambda:scene;reader.current_targets=lambda:{1:1}
  def pending(*args):raise BlockingIOError('Original HWC client target is being submitted')
  reader.pixels=pending
  png,p=reader.sample({});assert p['unavailable_displays']==[1];assert Image.open(io.BytesIO(png)).tobytes()==source.convert('RGB').tobytes()
  print('waiting_HWC=HMI_continues',flush=True)
  native=Image.new('RGBA',(1920,1080),(30,50,70,255))
  def ready(*args):return native,dict(display=1,pixel_sha256=hashlib.sha256(native.tobytes()).hexdigest(),captured_unix=time.time())
  reader.pixels=ready;png,p=reader.sample({});first=p['pixel_buffer_sha256'];assert len(p['native_planes'])==1
  reader.pixels=pending;source=hmi((18,22,26,80));png,p=reader.sample({});assert p['pixel_buffer_sha256']!=first and p['native_planes'][0]['retained_previous_frame']
  native=Image.new('RGBA',(1920,1080),(170,20,60,255));reader.pixels=ready;png,p=reader.sample({});assert not p['native_planes'][0].get('retained_previous_frame')
  def absent(*args):raise ProcessLookupError('Original HWC has no submitted client target')
  reader.pixels=absent;png,p=reader.sample({});assert p['native_planes']==[]and p['unavailable_displays']==[1]
  assert Image.open(io.BytesIO(png)).tobytes()==source.convert('RGB').tobytes()
 print('NATIVE_INDEPENDENT_PLANES_PASS waiting=HMI_live busy=last_completed recovery=new_pixels cleared=no_stale_plane')
except Exception as e:print('NATIVE_INDEPENDENT_PLANES_FAIL '+repr(e));raise SystemExit(2)
