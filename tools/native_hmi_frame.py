import threading,time
from hvf_qnx import bound_owner as owner
from native_domain_state import require_running
from gl_center_live_darwin import GLCenterReader
from native_hmi_scanout import Scanout

_lock=threading.RLock()
_reader=None
_epoch=None
_scanout=None

def close():
 global _reader,_epoch,_scanout
 with _lock:
  if _scanout is not None:_scanout.close()
  _scanout=None
  if _reader is not None:_reader.close()
  _reader=None;_epoch=None

def sample(*,image_format='PNG'):
 global _reader,_epoch,_scanout
 with _lock:
  s,pid=owner();require_running(s,pid,3);epoch=(str(s),pid)
  if _reader is not None and _epoch!=epoch:close()
  try:
   if _reader is None:_reader=GLCenterReader(s);_epoch=epoch
   proof=_reader.source_proof()
   if proof['qemu_pid']!=pid or proof['guest_pid']!=_reader.provenance['guest_pid'] or proof['frame_source']!='original_hmi_authenticated_ANGLE' or (proof['width'],proof['height'])!=(1920,1080):raise ValueError('Original native HMI frame source differs')
   if _scanout is None:_scanout=Scanout(_reader)
   png,proof=_scanout.sample(proof,image_format=image_format)
   _reader.check_live()
   report=__import__('json').loads((s/'native-runtime-state.json').read_bytes())
   proof.update(QEMU_execution_report=report.get('vm_status'),execution_report_unix=report.get('observed_at_unix'),session=str(s),HMI_frame_age_seconds=max(0,time.time()-proof['source_frame_mtime_ns']/1e9),frame_age_seconds=max(0,time.monotonic()-proof['captured_monotonic']))
   return png,proof
  except BlockingIOError:raise
  except BaseException:close();raise
