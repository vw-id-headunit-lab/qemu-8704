from pathlib import Path
import asyncio,hashlib,importlib.util,sys

root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 spec=importlib.util.spec_from_file_location('changed_frame_fixture',root/'tools/native_center_live.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 async def check():
  count=0;stopped=asyncio.Event()
  def sample(**kwargs):
   nonlocal count
   count+=1;data=b'one'if count<10 else b'two'
   return data,dict(session='/fixture',qemu_pid=17,frame_source='original_ILM_native_HWC_and_authenticated_HMI',width=1920,height=1080,frame_age_seconds=0,guest_pid=19,image_sha256=hashlib.sha256(data).hexdigest(),HMI_RGBA_sha256='same-linux',native_planes=[dict(display=0,pixel_sha256=hashlib.sha256(data).hexdigest())])
  class Socket:
   closed=False
   async def send_json(self,data):pass
  live=module.CenterLive(sample,None,None);live.clients[Socket()]=dict(acks=[],decoded=0,held=False)
  task=asyncio.create_task(live.pump())
  while count<20:await asyncio.sleep(.01)
  task.cancel();await asyncio.gather(task,return_exceptions=True)
  assert live.sequence==2,(count,live.sequence)
  stats=live.stats();assert stats['changed_fps']<=2/3 and stats['source_changed_fps']['android_main']<=2/3,stats
  assert stats['sample_fps']>stats['changed_fps'],stats
 asyncio.run(check());print('NATIVE_CHANGED_FRAMES_PASS samples>=20 transmitted=2 duplicate_frames=excluded Linux/Android=separate')
except Exception as error:print('NATIVE_CHANGED_FRAMES_FAIL '+repr(error));raise SystemExit(2)
