from native_center_live import CenterLive
from native_android_frame import sample,display_role
from hvf_qnx import owner
import native_android_input
import hvf_android_live

class AndroidLive(CenterLive):
 def __init__(self,display):
  role=display_role(display)
  def capture(*,image_format='JPEG'):
   data,proof=sample(display,image_format=image_format)
   proof=dict(proof,guest_pid=proof['HWC_pid'],image_sha256=proof['sha256'],native_planes=[dict(display=role['logical_display_id'],pixel_sha256=proof['pixel_sha256'])],frame_source='original_android_native_HWC_client_target/'+display)
   return data,proof
  def stream_input(events,epoch):return native_android_input.emit(events,epoch,role['logical_display_id'])
  if display=='main':super().__init__(hvf_android_live.sample,hvf_android_live.emit,hvf_android_live.owner)
  else:super().__init__(capture,stream_input,owner)
  self.display=display
 def stats(self):return dict(super().stats(),**(hvf_android_live.status()if self.display=='main'else native_android_input.status()))
