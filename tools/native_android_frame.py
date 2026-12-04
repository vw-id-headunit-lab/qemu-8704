from pathlib import Path
import base64,hashlib,json,re,struct,time
from hvf_qnx import owner
from native_domain_state import require_running
from native_guest_command import _lines
COMMAND='screencap -p >/data/local/tmp/meb-nav-android.png&&sha256sum /data/local/tmp/meb-nav-android.png&&base64 /data/local/tmp/meb-nav-android.png'
DEFAULT_DISPLAY='main'
DISPLAY_ROLES={'main':dict(logical_display_id=0,physical_display_id=21442613134359552),'avatar':dict(logical_display_id=1,physical_display_id=21442613134359553)}
def display_role(display):
 if not isinstance(display,str)or display not in DISPLAY_ROLES:raise ValueError('Unknown Android display role')
 return dict(DISPLAY_ROLES[display],display_role=display)
def capture_path(display):
 return '/data/local/tmp/meb-a'+str(display_role(display)['logical_display_id'])+'.png'
def capture_command(display=DEFAULT_DISPLAY):
 role=display_role(display);path=capture_path(display)
 return 'screencap -p -d '+str(role['physical_display_id'])+' >'+path+'&&sha256sum '+path+'&&base64 '+path
def frame_names(display):
 display_role(display);suffix=''if display=='main'else'-'+display
 return ('native-android-frame'+suffix+'.png','native-android-capture'+suffix+'.json','native-android-frame'+suffix+'.json')
SOURCE='original_android_surfaceflinger_screencap'
LOCATION_INTENT='android.intent.action.MANAGE_PERMISSION_APPS'
LOCATION_GROUP='android.permission-group.LOCATION'
LOCATION_READINESS_COMMAND="dumpsys activity -a processes | grep -q 'mSystemReady=true'"
LOCATION_CAPTURE_COMMAND=LOCATION_READINESS_COMMAND+" && cmd -w window size && cmd -w activity start-activity -W -a "+LOCATION_INTENT+" --es android.intent.extra.PERMISSION_NAME "+LOCATION_GROUP+" && sleep 1 && "+COMMAND

def validate(result,session,pid):
 s=Path(session)
 if result.get('guest')!='android'or result.get('uid')!=2000 or result.get('session')!=str(s)or result.get('qemu_pid')!=pid:raise ValueError('Android frame guest or epoch differs')
 command=result.get('command');display='main'if command in(COMMAND,LOCATION_CAPTURE_COMMAND)else next((role for role in DISPLAY_ROLES if command==capture_command(role)),None)
 if display is None or result.get('exit')!=0 or result.get('transport')!='original-native-vlm-vm4'or not result.get('kernel','').startswith('5.4.131-android11'):raise ValueError('Original Android capture command differs')
 capture=s/'exynos-uart.bin'
 if result.get('capture')!=str(capture):raise ValueError('Android UART capture belongs to another domain')
 start,end=result['raw_start'],result['raw_end']
 if type(start)is not int or type(end)is not int or not 0<=start<end or end-start>1<<20:raise ValueError('Android capture receipt span differs')
 with capture.open('rb')as f:f.seek(start);raw=f.read(end-start)
 if hashlib.sha256(raw).hexdigest()!=result['raw_sha256']:raise ValueError('Android UART receipt changed')
 lines=_lines(raw);begins=[i for i,line in enumerate(lines)if re.fullmatch('MEBB_[0-9a-f]{16}',line)]
 if len(begins)!=1:raise ValueError('Android capture begin marker differs')
 first=begins[0];marker='MEBE_'+lines[first][5:]+':0'
 if marker not in lines[first+1:]:raise ValueError('Android capture completion absent')
 last=lines.index(marker,first+1);stdout='\n'.join(lines[first+1:last])
 if stdout!=result['stdout']:raise ValueError('Android capture stdout differs from original receipt')
 if result['command']==LOCATION_CAPTURE_COMMAND and ('Status: ok'not in stdout or 'com.android.permissioncontroller/'not in stdout):raise ValueError('Original location activity launch was not confirmed')
 path='/data/local/tmp/meb-nav-android.png'if command in(COMMAND,LOCATION_CAPTURE_COMMAND)else capture_path(display)
 rows=stdout.splitlines();matches=[(i,re.fullmatch(r'([0-9a-f]{64})  '+re.escape(path),line))for i,line in enumerate(rows)];matches=[(i,m)for i,m in matches if m]
 if len(matches)!=1:raise ValueError('Original screencap hash missing')
 i,match=matches[0];encoded=''.join(line for line in rows[i+1:]if re.fullmatch('[A-Za-z0-9+/]+={0,2}',line));png=base64.b64decode(encoded,validate=True)
 if hashlib.sha256(png).hexdigest()!=match.group(1)or png[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('Original Android PNG differs')
 width,height=struct.unpack('>II',png[16:24])
 if not 1<=width<=4096 or not 1<=height<=2160:raise ValueError('Android raster dimensions invalid')
 return png,dict(session=str(s),qemu_pid=pid,vmid=4,uid=2000,kernel=result['kernel'],frame_source=SOURCE,sha256=match.group(1),width=width,height=height,raw_capture=str(capture),raw_start=start,raw_end=end,raw_sha256=result['raw_sha256'],**display_role(display))

def publish(result):
 s,pid=owner();require_running(s,pid,4);png,proof=validate(result,s,pid);proof['captured_unix']=time.time()
 png_name,capture_name,proof_name=frame_names(proof['display_role'])
 for name,data in [(png_name,png),(capture_name,json.dumps(result).encode()),(proof_name,json.dumps(proof).encode())]:
  p=s/name;tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_bytes(data);tmp.replace(p)
 return proof

def sample_recorded(display='main'):
 png_name,capture_name,proof_name=frame_names(display)
 s,pid=owner();require_running(s,pid,4);proof=json.loads((s/proof_name).read_bytes());result=json.loads((s/capture_name).read_bytes());png,current=validate(result,s,pid)
 if current['display_role']!=display:raise ValueError('Android capture display differs')
 for key,value in current.items():
  if proof.get(key)!=value:raise ValueError('Android frame proof differs: '+key)
 if (s/png_name).read_bytes()!=png:raise ValueError('Published Android pixels changed')
 age=time.time()-proof['captured_unix']
 if age<0:raise ValueError('Android capture time differs')
 return png,dict(proof,frame_age_seconds=age)


_live_lock=__import__('threading').RLock()
_live_reader=None
_live_epoch=None

def close():
 global _live_reader,_live_epoch
 with _live_lock:
  if _live_reader is not None:_live_reader.close()
  _live_reader=None;_live_epoch=None

def sample(display=DEFAULT_DISPLAY,*,image_format='PNG'):
 global _live_reader,_live_epoch
 from types import SimpleNamespace
 from native_hmi_scanout import Scanout
 import io
 if image_format not in ('PNG','JPEG'):raise ValueError('Unsupported original Android image format')
 role=display_role(display)
 with _live_lock:
  s,pid=owner();require_running(s,pid,4);epoch=(str(s),pid)
  if _live_epoch!=epoch:close()
  try:
   if _live_reader is None:
    _live_reader=Scanout(SimpleNamespace(session=s,base=SimpleNamespace(pid=pid)));_live_epoch=epoch
   targets=_live_reader.current_targets();logical=role['logical_display_id']
   if logical not in targets:raise ProcessLookupError('Original Android display absent')
   image,proof=_live_reader.pixels(targets[logical],logical)
   encoded=io.BytesIO();image=image.convert('RGB')if image_format=='JPEG'else image;image.save(encoded,format=image_format,**({'quality':82}if image_format=='JPEG'else{}));png=encoded.getvalue()
   if owner()!=(s,pid):raise ValueError('Original Android owner changed during capture')
   require_running(s,pid,4)
   return png,dict(proof,session=str(s),qemu_pid=pid,vmid=4,uid=2000,kernel='5.4.131-android11',frame_source='original_android_native_HWC_client_target',image_format=image_format,mime_type='image/jpeg'if image_format=='JPEG'else'image/png',sha256=hashlib.sha256(png).hexdigest(),frame_age_seconds=max(0,time.time()-proof['captured_unix']),**role)
  except BlockingIOError:raise
  except BaseException:close();raise
