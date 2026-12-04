from pathlib import Path
from native_center_live import CenterLive
import sys,os,re,json,shlex,secrets,subprocess,time,asyncio,signal,hashlib,struct
from aiohttp import web
from hvf_console import ROOT
from hvf_guest_command import session as render_session
from native_guest_command import run,session,close as close_native,recover_completed
from hvf_qnx import frame_info as qnx_frame_info,owner as qnx_owner
from native_hmi_frame import sample as native_hmi_sample,close as close_hmi_frame
from native_touch import emit as native_touch_emit
from native_android_live import AndroidLive
import native_android_input
import hvf_android_live
from hvf_center import sample as center_sample,emit as center_emit,owner as center_owner,vehicle as center_vehicle,vehicle_status as center_vehicle_status,close as close_center,mode as center_mode
from hvf_guest_command import run as center_run
from native_android_frame import sample as native_android_sample,publish as publish_native_android,capture_command as android_capture_command,display_role as android_display_role,frame_names as android_frame_names,DEFAULT_DISPLAY as android_default_display,close as close_native_android
from native_command_jobs import CommandJobs,CommandNotSent,native_can_resume
ANDROID_APPLICATIONS={'manual': ('用户手册', 'com.ebanma.usermanual/.arouter.view.LauncherActivity'), 'messages': ('消息中心', 'com.ebanma.information.delivery/.MainActivity'), 'weather': ('天气', 'mxnavi.com.cnsweather/.MainActivity'), 'phone': ('移动数据连接', 'com.neusoft.mobilesetting/.MainActivity'), 'carplay': ('CarPlay', 'com.thunder.carplay/.home.ui.activity.HomeFragmentActivity'), 'music': ('在线音乐', 'com.fawvw.vehicle.online.music/com.fawvw.vehicle.online.media.MainActivity'), 'radio': ('在线电台', 'com.fawvw.vehicle.online.radio/com.fawvw.vehicle.online.media.MainActivity'), 'personal': ('个人中心', 'com.ebanma.personalcenter/.MainActivity'), 'lightapps': ('轻应用', 'com.ebanma.bmas.lightappcenter/.ui.MainActivity'), 'miniapps': ('小程序', 'com.ebanma.tinyapp.csvw/com.ebanma.tinyapp.BridgeActivity'), 'voice': ('语音设置', 'com.iflytek.cutefly.speechclient.hmi/.SettingActivity'), 'keyboard': ('输入法设置', 'com.hanvon.inputmethod.callaime_ids5/.settings.ActivitySettingHome'), 'dvr': ('行车记录仪', 'com.ebanma.dvr/.MainActivity'), 'maintain': ('保养服务', 'com.ebanma.maintain/.MainActivity'), 'smarthome': ('智能家居', 'com.ebanma.smarthome/.HomeActivity'), 'aicenter': ('智能中心', 'com.ebanma.aicenter/.MainActivity'), 'eshop': ('商城', 'com.ebanma.eshop/.arouter.view.LauncherActivity'), 'orders': ('订单', 'com.ebanma.purchasingorder/.OrderActivity'), 'oru': ('远程更新信息', 'com.neusoft.oru/.MainActivity'), 'ota': ('系统更新', 'com.abupdate.ids.ota/.ui.activity.MainActivity')}
STATE=ROOT/'var/hvf/dashboard.json'
PAGE=r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>8704 原厂主控</title><style>
*{box-sizing:border-box}body{margin:0;background:#0d1420;color:#e9f0fa;font:14px system-ui}header{padding:12px 18px;background:#192638;display:flex;flex-wrap:wrap;gap:12px;align-items:center}header strong{font-size:18px}main{max-width:1800px;margin:auto;padding:12px;display:grid;gap:12px}.display{background:#111c2b;border:1px solid #30465f;border-radius:10px;overflow:hidden}h2{font-size:14px;margin:0;padding:10px 12px;background:#1b2a3e}.display iframe{border:0;width:100%;height:clamp(340px,calc(56.25vw + 100px),1080px);min-height:340px;display:block}.display img{display:block;width:100%;max-width:1080px;height:auto;margin:auto}.display img[hidden]{display:none}.qnx-displays{display:grid;grid-template-columns:1fr 1fr;gap:12px}.qnx-displays p{padding:12px;color:#b0c1d5}.qnx-displays img{width:100%;height:auto;display:block}.qnx-displays img[hidden]{display:none}.consoles{display:grid;grid-template-columns:1fr 1fr;gap:12px}section{background:#152235;border:1px solid #30465f;border-radius:8px;overflow:hidden}form{padding:12px;display:grid;gap:8px}label{font-weight:600}textarea{width:100%;min-height:72px;resize:vertical;background:#08111e;color:#deebfa;border:1px solid #4d6685;border-radius:4px;padding:9px;font:13px ui-monospace,monospace}button{justify-self:start;background:#2d88ba;color:white;border:0;border-radius:4px;padding:8px 15px;cursor:pointer}button:disabled{opacity:.5}pre{margin:0 12px 12px;min-height:130px;max-height:360px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;background:#08111e;padding:10px;border-radius:4px;font:12px ui-monospace,monospace}.sub{font-size:12px;color:#b0c1d5;font-weight:400}@media(max-width:760px){.consoles{grid-template-columns:1fr}}
[hidden]{display:none!important}.display-controls{display:flex;gap:14px;flex-wrap:wrap;margin-left:auto}.display-controls label{display:flex;align-items:center;gap:5px;font-weight:400;cursor:pointer}.display-controls input{accent-color:#21c9ef;width:16px;height:16px}
main.dual-view{grid-template-columns:repeat(2,minmax(0,1fr))}main.dual-view>.consoles,main.dual-view>.qnx-displays{grid-column:1/-1}main.dual-view .display iframe{height:clamp(340px,calc(28.125vw + 80px),640px)}#android-frame{touch-action:none;user-select:none;-webkit-user-drag:none;cursor:crosshair}@media(max-width:1000px){main.dual-view{grid-template-columns:1fr}main.dual-view .display iframe{height:clamp(340px,calc(56.25vw + 100px),1080px)}}
</style><header><strong>8704 原厂主控</strong><span id="vehicle-state">读取车辆电源…</span><button id="vehicle-toggle" type="button" disabled>车辆电源</button><div class="display-controls" role="group" aria-label="画面显示开关"><label><input id="toggle-center" type="checkbox" checked>中控屏</label><label><input id="toggle-ic" type="checkbox">仪表屏</label><label><input id="toggle-hud" type="checkbox">HUD</label><label><input id="toggle-android" type="checkbox" checked>Android 应用屏</label></div></header><main><div id="panel-center" class="display"><h2>原厂主控 · HVF 加速</h2><p id="center-note">等待同一载体的 HVF 主控画面</p><img id="center-frame" alt="原厂主控实时画面" hidden></div><div id="qnx-displays" class="qnx-displays" hidden><section id="panel-ic" hidden><h2>IC 仪表 · 原 QNX 图形帧</h2><p id="ic-note">等待原 QNX IC 实时图形输出</p><img id="ic-frame" alt="原 QNX IC 当前图形帧" hidden></section><section id="panel-hud" hidden><h2>HUD · 原 GTF HUD 流（局部）</h2><p id="hud-note">等待原 HUD 流有效像素</p><img id="hud-frame" alt="原 GTF HUD 当前局部画面" hidden></section></div><div id="panel-android" class="display"><h2>Android 原厂应用 · HVF / HWC</h2><label style="display:flex;gap:8px;padding:10px 12px">安卓屏幕<select id="android-display" aria-label="安卓屏幕"><option value="main" selected>屏0 · 安卓应用</option><option value="avatar">屏1 · Avatar</option></select></label><div id="android-app-controls" style="display:flex;flex-wrap:wrap;gap:8px;padding:0 12px 10px"><select id="android-app-select" aria-label="已安装原厂应用">__ANDROID_APP_OPTIONS__</select><button id="android-app-open">打开应用</button><button data-android-app="settings">设置</button><button data-android-app="home">主页</button><button data-android-app="back">返回</button></div><img id="android-frame" alt="原 8704 Android 实时画面" hidden></div><div class="consoles"><section><h2>Linux 原生指令台 <span class="sub">原厂内核 · UID 65534</span></h2><form data-guest="linux"><label for="linux-command">Linux 命令</label><textarea id="linux-command" spellcheck="false">id && uname -r</textarea><button type="submit">执行 Linux</button></form><pre id="linux-output" role="log">等待命令</pre></section><section><h2>Android 11 原生指令台 <span class="sub">HVF 适配内核 · UID 2000</span></h2><form data-guest="android"><label for="android-command">Android 命令</label><textarea id="android-command" spellcheck="false">id && uname -r</textarea><button type="submit">执行 Android</button></form><pre id="android-output" role="log">等待命令</pre></section></div></main><script>
let token='__TOKEN__';
async function refreshConsoleToken(){
 const response=await fetch('/',{cache:'no-store'}),html=await response.text(),match=html.match(/(?:const|let) token='([^']+)'/);
 if(!response.ok||!match)throw Error('无法更新本机会话');
 token=match[1];return token;
}
for(const form of document.querySelectorAll('form'))form.addEventListener('submit',async event=>{
 event.preventDefault();const guest=form.dataset.guest,button=form.querySelector('button'),out=document.getElementById(guest+'-output'),command=form.querySelector('textarea').value,epoch=guest==='android'?androidEpoch:qnxEpoch;
 const body={guest,command,request_id:crypto.randomUUID().replaceAll('-','')};button.disabled=true;out.textContent='正在执行…';
 try{
  if(!epoch)throw Error('正在连接原生会话');
  while(true){
   if((guest==='android'?androidEpoch:qnxEpoch)!==epoch)throw Error('运行会话已改变，请核对原请求 '+body.request_id);
   let response;
   try{response=await fetch('/api/command',{method:'POST',headers:{'Content-Type':'application/json','X-Console-Token':token},body:JSON.stringify(body)})}
   catch(error){out.textContent='正在获取原请求回执 · '+body.request_id;await new Promise(resolve=>setTimeout(resolve,1000));continue}
   if(response.status===403){await refreshConsoleToken();continue}
   const text=await response.text();let data;try{data=JSON.parse(text)}catch(error){throw Error(text||'原生接口响应为空')}
   if(response.status===503&&/still completing|receipt belongs to another request|readiness unavailable|already has a process owner/.test(data.error)){out.textContent='等待原生指令通道 · '+body.request_id+'\n'+data.error;await new Promise(resolve=>setTimeout(resolve,1000));continue}
   if(!response.ok)throw Error(data.error);
   out.textContent='$ '+command+'\n'+data.stdout+'\n[exit='+data.exit+' · uid='+data.uid+' · QEMU '+data.qemu_pid+' · '+data.kernel+' · 请求 '+body.request_id+']';break;
  }
 }catch(error){out.textContent='执行失败：'+error.message+'\n请求 '+body.request_id}finally{button.disabled=false}
});
let vehicleBusy=false,vehicleReadBusy=false,vehicleInfo=null;
function showVehicle(info){vehicleInfo=info;if(info.mode==='rem'){document.getElementById('vehicle-state').textContent='原厂工程模式 · 触控可用';const button=document.getElementById('vehicle-toggle');button.disabled=true;button.textContent='车辆电源';return;}document.getElementById('vehicle-state').textContent=info.started===true?'车辆 · 已启动':info.started===false?'车辆 · 已熄火':'车辆 · 电源切换中';const button=document.getElementById('vehicle-toggle');button.disabled=vehicleBusy||!info.ready;button.textContent=info.started?'车辆熄火':'启动车辆';button.setAttribute('aria-pressed',String(info.started===true))}
async function refreshVehicle(){if(vehicleBusy||vehicleReadBusy)return;vehicleReadBusy=true;try{const response=await fetch('/api/vehicle',{cache:'no-store'}),info=await response.json();if(!response.ok)throw Error(info.error);showVehicle(info)}catch(error){document.getElementById('vehicle-state').textContent='车辆电源：'+error.message;document.getElementById('vehicle-toggle').disabled=true}finally{vehicleReadBusy=false}}
document.getElementById('vehicle-toggle').addEventListener('click',async()=>{if(vehicleBusy||!vehicleInfo?.ready)return;const body={started:!vehicleInfo.started,epoch:vehicleInfo.epoch,request_id:crypto.randomUUID().replaceAll('-','')};vehicleBusy=true;document.getElementById('vehicle-toggle').disabled=true;document.getElementById('vehicle-state').textContent=body.started?'正在启动车辆…':'正在熄火…';try{while(true){let response;try{response=await fetch('/api/vehicle',{method:'POST',headers:{'Content-Type':'application/json','X-Console-Token':token},body:JSON.stringify(body)})}catch(error){await new Promise(resolve=>setTimeout(resolve,1000));continue}if(response.status===403){await refreshConsoleToken();continue}const info=await response.json();if(!response.ok)throw Error(info.error);showVehicle(info);break}}catch(error){document.getElementById('vehicle-state').textContent='车辆电源：'+error.message}finally{vehicleBusy=false;if(vehicleInfo)document.getElementById('vehicle-toggle').disabled=!vehicleInfo.ready}});
refreshVehicle();setInterval(refreshVehicle,10000);
const displayEnabled={center:true,ic:false,hud:false,android:false};let qnxEpoch=null,androidEpoch=null;const qnxViews=[];
async function status(){try{const r=await fetch('/api/status',{cache:'no-store'}),s=await r.json();androidEpoch=s.android.live?s.android.session+':'+s.android.qemu_pid:null;const epoch=s.qnx.live?s.qnx.session+':'+s.qnx.qemu_pid:null;if(epoch!==qnxEpoch){qnxEpoch=epoch;for(const view of qnxViews)view.reset()}}catch{}}status();setInterval(status,5000);
__NATIVE_ANDROID_CLIENT__
function nativeFrameView(role){const image=document.getElementById(role+'-frame'),note=document.getElementById(role+'-note');let url=null,captured=0,busy=false,enabled=false,timer=null,request=null,generation=0;const reset=()=>{if(url)URL.revokeObjectURL(url);url=null;captured=0;image.removeAttribute('src');image.hidden=true;note.hidden=false;note.textContent='等待原厂 '+role.toUpperCase()+' 图形帧'};const refresh=async()=>{if(!enabled||busy)return;busy=true;const current=generation,controller=new AbortController();request=controller;try{const response=await fetch('/api/qnx-frame/'+role+'.png?t='+Date.now(),{cache:'no-store',signal:controller.signal});if(!response.ok)return;const epoch=response.headers.get('X-QNX-Epoch'),age=Number(response.headers.get('X-QNX-Frame-Age'));if(!epoch||epoch!==qnxEpoch||!Number.isFinite(age)||age<0)return;const data=await response.blob();if(!enabled||current!==generation||epoch!==qnxEpoch)return;const next=URL.createObjectURL(data),previous=url;image.src=next;image.hidden=false;url=next;captured=Date.now()-age*1000;if(previous)URL.revokeObjectURL(previous)}catch(error){}finally{busy=false;if(request===controller)request=null;if(enabled&&captured){note.hidden=false;note.textContent='最近原厂帧 · '+Math.max(0,Math.floor((Date.now()-captured)/1000))+' 秒前'}}};const setEnabled=value=>{enabled=value;generation++;if(timer!==null)clearInterval(timer);timer=null;if(request)request.abort();reset();if(enabled){refresh();timer=setInterval(refresh,2000)}};return{role,reset,refresh,setEnabled}}
for(const role of ['ic','hud'])qnxViews.push(nativeFrameView(role));
function setDisplay(role,enabled){displayEnabled[role]=enabled;document.getElementById('panel-'+role).hidden=!enabled;if(role==='center'){setCenterDisplay(enabled)}else if(role==='android'){androidGeneration++;stopAndroidLive();clearAndroidFrame();if(enabled)refreshFrame()}else qnxViews.find(view=>view.role===role).setEnabled(enabled);document.getElementById('qnx-displays').hidden=!(displayEnabled.ic||displayEnabled.hud);document.querySelector('main').classList.toggle('dual-view',displayEnabled.center&&displayEnabled.android)}
for(const role of ['center','ic','hud','android'])document.getElementById('toggle-'+role).addEventListener('change',event=>setDisplay(role,event.target.checked));

let androidTouchBusy=false,androidPageActive=true;
document.getElementById('android-display').addEventListener('change',event=>{androidDisplay=event.target.value;setDisplay('android',displayEnabled.android)});
function setAndroidControlsBusy(busy){
 androidTouchBusy=busy;for(const control of document.querySelectorAll('#android-app-controls button,#android-app-controls select,#android-display'))control.disabled=busy;
}
async function openAndroidApp(app,label){
 if(androidTouchBusy||!androidEpoch)return;
 const selector=document.getElementById('android-app-select');if(Array.from(selector.options).some(option=>option.value===app))selector.value=app;
 if(app==='avatar'){androidDisplay='avatar';document.getElementById('android-display').value='avatar';setDisplay('android',true);return}
 const epoch=androidEpoch,request_id=crypto.randomUUID().replaceAll('-','');setAndroidControlsBusy(true);
 try{

  while(androidPageActive){
   let response;
   try{response=await fetch('/api/android-app',{method:'POST',headers:{'Content-Type':'application/json','X-Console-Token':token},body:JSON.stringify({app,epoch,request_id})})}catch(error){await new Promise(resolve=>setTimeout(resolve,1500));continue}
   if(response.status===403){await refreshConsoleToken();continue}
   const result=await response.json();
   if(response.status===503){await new Promise(resolve=>setTimeout(resolve,1500));continue}
   if(!response.ok||result.exit!==0||/Error:|Exception|does not exist/.test(result.stdout||''))throw Error(result.error||result.stdout||'安卓应用未打开');
   if(androidDisplay!=='main'){androidDisplay='main';document.getElementById('android-display').value='main';setDisplay('android',true)}else await refreshFrame();
   return;
  }
 }catch(error){document.getElementById('android-output').textContent='安卓应用：'+error.message}finally{setAndroidControlsBusy(false)}
}
for(const button of document.querySelectorAll('[data-android-app]'))button.addEventListener('click',()=>openAndroidApp(button.dataset.androidApp,button.textContent));
document.getElementById('android-app-open').addEventListener('click',()=>{const select=document.getElementById('android-app-select');openAndroidApp(select.value,select.selectedOptions[0].textContent)});

setDisplay('android',true);
window.addEventListener('pagehide',()=>{androidPageActive=false},{once:true});

__NATIVE_CENTER_CLIENT__
</script></html>'''
def descriptor():
 return json.loads(STATE.read_bytes())if STATE.exists()else None
def ensure():
 old=descriptor()
 if old:
  try:
   os.kill(old['pid'],0);ps=subprocess.run(['ps','-p',str(old['pid']),'-o','command='],capture_output=True,text=True).stdout
   if str(Path(__file__).resolve())in ps:return old['url']
  except ProcessLookupError:pass
 root=ROOT/'var/hvf';root.mkdir(exist_ok=True)
 with(root/'dashboard.stdout').open('ab')as out,(root/'dashboard.stderr').open('ab')as err:child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--worker'],stdout=out,stderr=err,cwd=ROOT,start_new_session=True)
 for _ in range(100):
  d=descriptor()
  if d and d['pid']==child.pid:return d['url']
  if child.poll()is not None:raise RuntimeError('Dashboard worker exited; inspect var/hvf/dashboard.stderr')
  time.sleep(.1)
 raise TimeoutError('Dashboard preparation observation expired; worker retained')
def recorded_frame_info(role):
 if role not in ('ic','hud'):raise ValueError('Unknown original display role')
 s,pid=qnx_owner();info=json.loads((s/('native-forward-'+role+'.json')).read_bytes())
 shape=(800,400)if role=='ic'else(1140,114)
 source='original_qnx_gles_forward'if role=='ic'else'original_qnx_gl_pbo_readback'
 p=s/('native-forward-'+role+'.png');data=p.read_bytes()
 if info['session']!=str(s)or info['qemu_pid']!=pid or info['path']!=str(p)or info['frame_source']!=source or(info['width'],info['height'])!=shape:raise ValueError('Recorded frame owner or role differs')
 if data[:8]!=b'\x89PNG\r\n\x1a\n'or struct.unpack('>II',data[16:24])!=shape or hashlib.sha256(data).hexdigest()!=info['sha256']:raise ValueError('Recorded native pixels differ')
 private=json.loads((s/'qnx-gl-forward-private.json').read_bytes());state=json.loads((ROOT/'var/hvf/qnx-gl-forward.json').read_bytes());ident=info['channel_id'];channel=state['channels'].get(str(ident))
 if private['profile']!='original-gtf-v1'or state['pid']!=private['relay_owner']or state['linux_qemu_pid']!=private['linux_qemu_pid']or ident<=private['channel_floor']or not channel or channel['qnx_pid']!=info['original_pid']or channel['host_pid']!=info['host_pid']:raise ValueError('Recorded native channel epoch differs')
 age=time.time()-info['observed_unix']+info['frame_age_seconds']
 if age<0:raise ValueError('Recorded frame timestamp differs')
 return dict(info,frame_age_seconds=age,recorded=True)


def android_touch_command(events,duration_ms,width,height,display=None):
 prefix='input touchscreen'if display is None else'input touchscreen -d '+str(android_display_role(display)['logical_display_id'])
 if type(width)is not int or type(height)is not int or not 0<width<=4096 or not 0<height<=2160:raise ValueError('Android frame dimensions differ')
 if not isinstance(events,list)or not 2<=len(events)<=64 or type(duration_ms)is not int or not 0<=duration_ms<=2000:raise ValueError('Expected Android pointer gesture and duration')
 for i,event in enumerate(events):
  expected='down'if i==0 else'up'if i==len(events)-1 else'move'
  if not isinstance(event,list)or len(event)!=3 or event[0]!=expected or any(type(v)is not int for v in event[1:])or not 0<=event[1]<width or not 0<=event[2]<height:raise ValueError('Android pointer coordinates or order differ')
 x,y=events[0][1:];end_x,end_y=events[-1][1:]
 if duration_ms<500 and all((e[1]-x)**2+(e[2]-y)**2<64 for e in events):return f'{prefix} tap {x} {y}'
 return f'{prefix} swipe {x} {y} {end_x} {end_y} {max(50,duration_ms)}'

class AndroidInput:
 def __init__(self,jobs,stop,native_jobs=None):
  self.native_jobs=native_jobs or jobs;self.jobs=jobs;self.stop=stop;self.tasks={};self.auto_tasks={};self.active=0;self.capture_lock=asyncio.Lock();self.frame_lock=asyncio.Lock()
 @staticmethod
 def save(path,value):
  temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False)+'\n');temp.chmod(0o600);temp.replace(path)
 @staticmethod
 def context(epoch,display='main'):
  s,pid=hvf_android_live.owner()if display=='main'else qnx_owner()
  if epoch!=str(s)+':'+str(pid):raise ValueError('Android frame epoch changed')
  return s,pid
 async def sample(self,display=android_default_display):
  android_display_role(display)
  async with self.frame_lock:return await asyncio.to_thread(hvf_android_live.sample if display=='main'else native_android_sample,display)
 async def execute(self,command,request_id,epoch,display='main'):
  while not self.stop.is_set():
   self.context(epoch,display)
   try:return await(self.jobs if display=='main'else self.native_jobs).execute('android',command,request_id)
   except(CommandNotSent,TimeoutError):await asyncio.sleep(1)
  raise asyncio.CancelledError()
 async def capture(self,epoch,request_id=None,display=android_default_display):
  android_display_role(display)
  if display=='main':
   self.context(epoch,display);_,proof=await self.sample(display);return proof
  command=android_capture_command(display)
  async with self.capture_lock:
   s,pid=self.context(epoch,display);path=s/('native-android-ui-frame-job-'+display+'.json')
   while True:
    saved=json.loads(path.read_bytes())if path.exists()else None
    if saved and (saved['epoch']!=epoch or saved['display']!=display):raise ValueError('Android capture epoch changed')
    if saved and saved['phase']=='complete'and request_id and saved.get('purpose',saved['request_id'])==request_id:return saved['frame']
    if not saved or saved['phase']in('complete','failed'):
     retry=saved is not None and saved['phase']=='failed'
     saved=dict(epoch=epoch,display=display,request_id=secrets.token_hex(16)if retry else(request_id or secrets.token_hex(16)),purpose=request_id,phase='running');self.save(path,saved)
    try:result=await self.execute(command,saved['request_id'],epoch,display)
    except RuntimeError as error:
     if str(error)!='Original command job has no confirmed resumable receipt; no resend':raise
     job_path=s/('native-command-job-'+saved['request_id']+'.json');job=json.loads(job_path.read_bytes());observer=job.get('observer_pid')
     if job.get('command')!=command or type(observer)is not int or observer<=1 or observer==os.getpid()or native_can_resume(job):raise
     try:os.kill(observer,0)
     except ProcessLookupError:
      saved.update(phase='failed',error='Previous read-only capture observer exited without a resumable receipt');self.save(path,saved);continue
     raise
    if result['exit']!=0:
     saved.update(phase='failed',exit=result['exit']);self.save(path,saved);raise RuntimeError('Original Android capture exit '+str(result['exit']))
    async with self.frame_lock:
     proof=await asyncio.to_thread(publish_native_android,result)
     proof['captured_unix']=min(proof['captured_unix'],(s/('native-command-job-'+saved['request_id']+'.json')).stat().st_mtime)
     self.save(s/android_frame_names(display)[2],proof)
    saved.update(phase='complete',frame=proof);self.save(path,saved)
    if request_id and saved.get('purpose',saved['request_id'])!=request_id:continue
    return proof
 def refresh(self,epoch,display=android_default_display):
  android_display_role(display);task=self.auto_tasks.get(display)
  if self.active or self.stop.is_set()or(task is not None and not task.done()):return
  async def update():
   try:return await self.capture(epoch,display=display)
   except Exception:return None
  self.auto_tasks[display]=asyncio.create_task(update())
 async def perform(self,path,saved):
  self.active+=1
  try:
   observed=await self.execute(saved['command'],saved['request_id'],saved['epoch'],saved.get('display','main'))
   frame=None
   if observed['exit']==0:_,frame=await self.sample(saved.get('display','main'))
   result=dict(source='original_android_inputmanager_shell',display=saved.get('display','main'),epoch=saved['epoch'],request_id=saved['request_id'],input=observed,frame=frame)
   saved.pop('error',None);saved.update(phase='complete',result=result);self.save(path,saved);return result
  except Exception as error:
   saved.update(phase='needs_receipt',error=repr(error));self.save(path,saved);raise
  finally:self.active-=1
 def task(self,path,saved):
  key=(saved['epoch'],saved['request_id']);task=self.tasks.get(key)
  if task is None or task.done():task=asyncio.create_task(self.perform(path,saved));self.tasks[key]=task
  return task
 async def submit(self,body):
  if not isinstance(body,dict)or set(body)!={'events','duration_ms','epoch','request_id','display'}or not isinstance(body['request_id'],str)or not re.fullmatch('[0-9a-f]{32}',body['request_id']):raise ValueError('Expected Android gesture, epoch and request ID')
  display=body['display'];role=dict(display_role='main',logical_display_id=0,physical_display_id=0)if display=='main'else android_display_role(display)
  s,pid=self.context(body['epoch'],display);_,proof=await self.sample(display)
  if any(proof.get(k)!=value for k,value in role.items()):raise ValueError('Android image display binding changed')
  if (proof['session'],proof['qemu_pid'])!=(str(s),pid):raise ValueError('Android image owner changed')
  command=android_touch_command(body['events'],body['duration_ms'],proof['width'],proof['height'],display);path=s/('native-android-ui-touch-'+body['request_id']+'.json')
  if path.exists():
   saved=json.loads(path.read_bytes())
   if saved['body']!=body:raise ValueError('Android request ID reused with another gesture')
  else:
   saved=dict(body=body,display=display,epoch=body['epoch'],request_id=body['request_id'],command=command,phase='new');self.save(path,saved)
  if saved['phase']=='complete':return saved['result']
  return await asyncio.shield(self.task(path,saved))
 async def recover(self):
  try:s,pid=hvf_android_live.owner()
  except Exception:return
  epoch=str(s)+':'+str(pid)
  for path in s.glob('native-android-ui-touch-*.json'):
   saved=json.loads(path.read_bytes())
   if saved['epoch']==epoch and saved['phase']!='complete':self.task(path,saved)
 async def close(self):
  tasks=list(self.tasks.values())+list(self.auto_tasks.values())
  for task in tasks:task.cancel()
  if tasks:await asyncio.gather(*tasks,return_exceptions=True)

VEHICLE_READ_COMMAND="printf 'MEB_VEHICLE_STATES\\n' && curl --noproxy '*' -fgsS --max-time 3 'http://[::1]:7770/vehicledynamics/vehicleStates/' && printf '\\nMEB_VEHICLE_POWER\\n' && curl --noproxy '*' -fgsS --max-time 3 'http://[::1]:7770/vehicledynamics/powermanagement/'"

def vehicle_state(receipt):
 if receipt['exit']!=0:raise RuntimeError('Vehicle state query exit '+str(receipt['exit'])+': '+receipt['stdout'])
 raw=receipt['stdout'];decoder=json.JSONDecoder()
 states=decoder.raw_decode(raw.split('MEB_VEHICLE_STATES\n',1)[1].lstrip())[0]
 power=decoder.raw_decode(raw.split('MEB_VEHICLE_POWER\n',1)[1].lstrip())[0]
 signals={}
 for name in ('keyContact','ignition','comfortReadyState'):
  rows=[row for row in states['data']if row.get('name')==name]
  if len(rows)!=1 or not re.fullmatch('/vehicledynamics/vehicleStates/[0-9a-f-]{36}',rows[0]['uri']):raise ValueError('Original vehicle signal differs: '+name)
  signals[name]=dict(value=rows[0]['switchValue'],uri=rows[0]['uri'])
 rows=power['data']
 if len(rows)!=1 or not re.fullmatch('/vehicledynamics/powermanagement/[0-9a-f-]{36}',rows[0]['uri']):raise ValueError('Original vehicle power source differs')
 signals['power']=dict(value=rows[0]['powerstates'],uri=rows[0]['uri'])
 values=[signals[name]['value']for name in ('keyContact','ignition','comfortReadyState')]
 started=True if values==['ON']*3 and signals['power']['value']=='on'else False if values==['OFF']*3 and signals['power']['value']=='standby'else None
 return dict(ready=all(signal['value']in(('on','standby')if name=='power'else('ON','OFF','IDLE'))for name,signal in signals.items()),started=started,signals=signals,session=receipt['session'],qemu_pid=receipt['qemu_pid'],epoch=receipt['session']+':'+str(receipt['qemu_pid']),observed_unix=time.time(),source='original_HVF_RSI_vehicle_power_readback'if receipt.get('kernel')=='generic HVF'else'original_native_VM3_RSI_vehicle_power_readback',receipt=receipt)

def vehicle_write_command(state,started):
 if type(started)is not bool:raise ValueError('Vehicle started must be boolean')
 commands=[]
 for name in ('keyContact','ignition','comfortReadyState','power'):
  uri=state['signals'][name]['uri'];kind='powermanagement'if name=='power'else'vehicleStates'
  if not re.fullmatch('/vehicledynamics/'+kind+'/[0-9a-f-]{36}',uri):raise ValueError('Vehicle signal URI differs')
  payload={'powerstates':'on'if started else'standby'}if name=='power'else{'switchValue':'ON'if started else'OFF'}
  commands.append("curl --noproxy '*' -fgsS --max-time 3 -X POST -H 'Content-Type: application/json' -d "+shlex.quote(json.dumps(payload,separators=(',',':')))+' '+shlex.quote('http://[::1]:7770'+uri)+' >/dev/null')
 return ' && '.join(commands+[VEHICLE_READ_COMMAND])

async def native_input_resident(jobs,stop,live):
 while not stop.is_set():
  if not live.clients:
   await asyncio.sleep(.1);continue
  requested=asyncio.Event();worker=asyncio.create_task(native_android_input.bootstrap(jobs,requested))
  try:
   while not stop.is_set()and live.clients and not worker.done():await asyncio.sleep(.1)
  finally:
   requested.set()
   await worker

async def worker():
 jobs=CommandJobs(qnx_owner,run,native_can_resume,recover_completed)
 hvf_jobs=CommandJobs(hvf_android_live.owner,hvf_android_live.run,lambda saved:False)
 android_live={role:AndroidLive(role)for role in ('main','avatar')}
 vehicle_lock=asyncio.Lock();vehicle_latest=None
 stop=asyncio.Event();center_live=CenterLive(center_sample,center_emit,center_owner);android_input=AndroidInput(hvf_jobs,stop,native_jobs=jobs);token=secrets.token_hex(32);locks=jobs.locks;port=None;native_probe=None;native_probe_epoch=None;native_probe_started=0
 @web.middleware
 async def local(request,handler):
  if request.host not in{f'127.0.0.1:{port}',f'localhost:{port}'}:raise web.HTTPForbidden(text='Local host required')
  if request.method=='POST':
   if request.headers.get('Origin')not in(None,f'http://127.0.0.1:{port}',f'http://localhost:{port}')or request.headers.get('X-Console-Token')!=token:raise web.HTTPForbidden(text='Local session required')
  response=await handler(request);response.headers['Cache-Control']='no-store';response.headers['Referrer-Policy']='no-referrer';return response
 async def index(request):
  return web.Response(text=PAGE.replace('__TOKEN__',token).replace('__NATIVE_CENTER_CLIENT__',Path(__file__).with_name('native_center_client.js').read_text()).replace('__NATIVE_ANDROID_CLIENT__',Path(__file__).with_name('native_android_client.js').read_text()).replace('__ANDROID_APP_OPTIONS__',''.join('<option value="'+key+'">'+label+'</option>'for key,(label,component)in ANDROID_APPLICATIONS.items())+'<option value="avatar">语音助手 · 屏1</option><option disabled>应用商店 · 待原车资料</option>'),content_type='text/html')
 async def native_services():
  async with hvf_jobs.locks['android']:observed=await asyncio.to_thread(hvf_android_live.run,'android','service check activity; service check window; service check package')
  return time.monotonic(),observed
 async def status(request):
  nonlocal native_probe,native_probe_epoch,native_probe_started
  result={}
  try:
   proof=center_live.proof
   owned,pid=await asyncio.to_thread(center_owner)
   if proof is None or time.monotonic()-center_live.proof_at>1 or(proof['session'],proof['qemu_pid'])!=(str(owned),pid):_,proof=await asyncio.to_thread(center_sample,image_format='JPEG')
   result['center']=dict(live=True,qemu_pid=proof['qemu_pid'],session=proof['session'],guest_pid=proof['guest_pid'],source=proof['frame_source'])
  except Exception as error:result['center']=dict(live=False,error=str(error))
  for name in locks:
   try:s,j,p=(render_session('android')if name=='android'else session(name));result[name]=dict(live=True,qemu_pid=j['qemu_pid'],session=str(s))
   except(Exception,)as error:result[name]=dict(live=False,error=str(error))
  result['android'].update(framework_boot_completed=None,framework_services_ready=False)
  if result['android']['live']:
   try:
    epoch=(result['android']['session'],result['android']['qemu_pid']);finished=native_probe_started
    completed=native_probe if native_probe is not None and native_probe_epoch==epoch and native_probe.done()else None
    if native_probe is not None and native_probe.done():
     try:finished=native_probe.result()[0]
     except Exception:pass
    if native_probe is None or native_probe_epoch!=epoch or(native_probe.done()and time.monotonic()-finished>=15 and (completed is None or completed.exception() is not None or not(completed.result()[1].get('framework_boot_completed')is True and all('Service '+name+': found'in completed.result()[1].get('stdout','')for name in ['activity','window','package'])))):
     native_probe=asyncio.create_task(native_services());native_probe_epoch=epoch;native_probe_started=time.monotonic()
    if not native_probe.done():result['android']['framework_pending']=True
    if completed is None and native_probe.done():completed=native_probe
    if completed is not None:
     observed_at,observed=completed.result()
     if(observed['session'],observed['qemu_pid'])!=epoch:raise ValueError('Original native command owner changed')
     result['android']['framework_observed_monotonic']=observed_at
     result['android']['framework_observation_age_seconds']=max(0,time.monotonic()-observed_at)
     result['android']['framework_boot_completed']=observed['framework_boot_completed']
     result['android']['framework_services_ready']=observed['framework_boot_completed'] is True and all('Service '+name+': found'in observed['stdout']for name in ['activity','window','package'])
   except Exception as error:result['android']['framework_error']=str(error)
  try:
   owned,pid=await asyncio.to_thread(qnx_owner);result['qnx']=dict(live=True,qemu_pid=pid,session=str(owned))
  except Exception as error:result['qnx']=dict(live=False,error=str(error))
  return web.json_response(result)
 async def vehicle(request):
  nonlocal vehicle_latest
  try:
   body=await request.json()if request.method=='POST'else None
   if body is not None and(not isinstance(body,dict)or set(body)!={'started','epoch','request_id'}or type(body['started'])is not bool or not isinstance(body['request_id'],str)or not re.fullmatch('[0-9a-f]{32}',body['request_id'])):raise ValueError('Expected vehicle started, epoch and request_id')
   async with vehicle_lock:
    owned,pid=await asyncio.to_thread(center_owner);epoch=str(owned)+':'+str(pid)
    if body is not None and body['epoch']!=epoch:raise ValueError('Original vehicle session changed')
    current_mode=await asyncio.to_thread(center_mode,owned,pid)
    if current_mode=='rem':return web.json_response(dict(ready=False,started=None,mode='rem',epoch=epoch,session=str(owned),qemu_pid=pid,error='Vehicle power requires normal HMI mode')if body is not None else dict(ready=False,started=None,mode='rem',epoch=epoch,session=str(owned),qemu_pid=pid),status=409 if body is not None else 200)
    adapter=await asyncio.to_thread(center_vehicle_status,epoch)
    if vehicle_latest is None or vehicle_latest['epoch']!=epoch or time.time()-vehicle_latest['observed_unix']>=5:
     observed=await asyncio.to_thread(center_run,'linux',VEHICLE_READ_COMMAND)
     vehicle_latest=vehicle_state(observed)
    if body is not None:
     await asyncio.to_thread(center_vehicle,body['started'],epoch)
     observed=await asyncio.to_thread(center_run,'linux',VEHICLE_READ_COMMAND);observed['request_id']=body['request_id'];vehicle_latest=vehicle_state(observed)
     with(ROOT/'var/hvf/dashboard-command-ledger.jsonl').open('a')as stream:stream.write(json.dumps(observed,ensure_ascii=False)+'\n')
     if vehicle_latest['started']is not body['started']:return web.json_response(dict(vehicle_latest,error='Original vehicle signals have not reached requested state'),status=503)
    return web.json_response(dict(vehicle_latest,ready=vehicle_latest['ready']and adapter is not None,age_seconds=max(0,time.time()-vehicle_latest['observed_unix'])))
  except(ValueError,KeyError,TypeError,json.JSONDecodeError)as error:return web.json_response(dict(error=str(error)),status=400)
  except Exception as error:return web.json_response(dict(error=str(error)),status=503)
 async def qnx_frame(request):
  try:info=await asyncio.to_thread(qnx_frame_info,request.match_info['role'])
  except Exception:
   try:info=await asyncio.to_thread(recorded_frame_info,request.match_info['role'])
   except Exception as error:raise web.HTTPServiceUnavailable(text=str(error))
  return web.FileResponse(info['path'],headers={'X-QNX-Epoch':info['session']+':'+str(info['qemu_pid']),'X-QNX-Frame-Age':str(info['frame_age_seconds']),'X-QNX-Frame-State':'recorded'if info.get('recorded')else'fresh'})
 async def native_live(request):
  return await center_live.handle(request,token)
 async def native_live_stats(request):
  return web.json_response(center_live.stats())
 async def native_linux_frame(request):
  try:png,proof=await asyncio.to_thread(native_hmi_sample)
  except Exception as error:raise web.HTTPServiceUnavailable(text=str(error))
  return web.Response(body=png,content_type='image/png',headers={'X-Native-Epoch':proof['session']+':'+str(proof['qemu_pid']),'X-Native-Guest-Pid':str(proof['guest_pid']),'X-Native-Frame-Age':str(proof['frame_age_seconds']),'X-Native-Source':proof['frame_source']})
 async def native_touch(request):
  try:
   body=await request.json()
   if set(body)!={'events','epoch'}:raise ValueError('Expected native touch events and epoch')
   result=await asyncio.to_thread(native_touch_emit,body['events'],body['epoch'])
   return web.json_response(result)
  except(ValueError,KeyError,TypeError,json.JSONDecodeError)as error:return web.json_response(dict(error=str(error)),status=400)
  except Exception as error:return web.json_response(dict(error=str(error)),status=503)
 async def android_touch(request):
  try:return web.json_response(await android_input.submit(await request.json()))
  except(ValueError,KeyError,TypeError,json.JSONDecodeError)as error:return web.json_response(dict(error=str(error)),status=400)
  except Exception as error:return web.json_response(dict(error=str(error)),status=503)
 async def android_stream(request):
  display=request.query.get('display','main')
  if display not in android_live:raise web.HTTPBadRequest(text='Unknown Android display')
  return await android_live[display].handle(request,token)
 async def android_stream_stats(request):
  return web.json_response({role:live.stats()for role,live in android_live.items()})
 async def android_frame(request):
  if request.headers.get('X-Console-Token')!=token:raise web.HTTPForbidden(text='Local frame session required')
  display=request.query.get('display',android_default_display)
  try:android_display_role(display)
  except ValueError as error:raise web.HTTPBadRequest(text=str(error))
  try:
   png,proof=await android_input.sample(display)
  except Exception as error:raise web.HTTPServiceUnavailable(text='Android VM4 pixels unavailable: '+str(error))
  return web.Response(body=png,content_type='image/png',headers={'X-Android-Epoch':proof['session']+':'+str(proof['qemu_pid']),'X-Android-VMID':'4','X-Android-Source':proof['frame_source'],'X-Android-Frame-Age':str(proof['frame_age_seconds']),'X-Android-Display-Role':proof['display_role'],'X-Android-Logical-Display':str(proof['logical_display_id']),'X-Android-Physical-Display':str(proof['physical_display_id'])})
 async def android_app(request):
  try:
   body=await request.json()
   if set(body)!={'app','epoch','request_id'}or not isinstance(body['request_id'],str)or not re.fullmatch('[0-9a-f]{32}',body['request_id']):raise ValueError('Expected Android app, epoch and request ID')
   android_input.context(body['epoch'])
   commands={'settings':'am start --display 0 -a android.settings.SETTINGS','store':'am start --display 0 -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n com.mosi.mosc.appstore/com.mosi.module_hu.ui.activity.HomepageActivity --es openAppType fromLinuxHMI -f 0x10010000','home':'input keyevent 3','back':'input keyevent 4'}
   commands.update({key:'am start --display 0 -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n '+component+' --es openAppType fromLinuxHMI -f 0x10010000'for key,(label,component)in ANDROID_APPLICATIONS.items()})
   if body['app']not in commands:raise ValueError('Unknown Android app action')
   result=await android_input.execute(commands[body['app']],body['request_id'],body['epoch'])
   return web.json_response(result)
  except(ValueError,KeyError,TypeError,json.JSONDecodeError)as error:return web.json_response(dict(error=str(error)),status=400)
  except Exception as error:return web.json_response(dict(error=str(error)),status=503)
 async def command(request):
  try:
   body=await request.json();guest=body['guest'];cmd=body['command']
   if set(body)not in({'guest','command'},{'guest','command','request_id'})or guest not in locks:raise ValueError('Expected guest and command, with optional request_id')
   selected_jobs=hvf_jobs if guest=='android'else jobs
   if 'request_id'in body:result=await selected_jobs.execute(guest,cmd,body['request_id'])
   else:
    async with selected_jobs.locks[guest]:result=await asyncio.to_thread(hvf_android_live.run if guest=='android'else run,guest,cmd)
   with(ROOT/'var/hvf/dashboard-command-ledger.jsonl').open('a')as f:f.write(json.dumps(result,ensure_ascii=False)+'\n')
   return web.json_response(result)
  except(ValueError,KeyError,TypeError,json.JSONDecodeError)as e:return web.json_response(dict(error=str(e)),status=400)
  except Exception as e:return web.json_response(dict(error=str(e)),status=503)
 app=web.Application(middlewares=[local],client_max_size=16384);app.router.add_get('/',index);app.router.add_get('/api/status',status);app.router.add_get('/api/vehicle',vehicle);app.router.add_post('/api/vehicle',vehicle);app.router.add_get('/api/native-linux-frame.png',native_linux_frame);app.router.add_get('/api/native-live',native_live);app.router.add_get('/api/native-live-stats',native_live_stats);app.router.add_get('/api/android-frame.png',android_frame);app.router.add_get('/api/android-live',android_stream);app.router.add_get('/api/android-live-stats',android_stream_stats);app.router.add_get('/api/qnx-frame/{role}.png',qnx_frame);app.router.add_post('/api/command',command);app.router.add_post('/api/native-touch',native_touch);app.router.add_post('/api/android-touch',android_touch);app.router.add_post('/api/android-app',android_app);runner=web.AppRunner(app);await runner.setup();previous=descriptor();preferred=previous['port']if previous else 0;site=web.TCPSite(runner,'127.0.0.1',preferred);await site.start();port=site._server.sockets[0].getsockname()[1];STATE.write_text(json.dumps(dict(pid=os.getpid(),port=port,url=f'http://127.0.0.1:{port}/'),indent=2)+'\n');loop=asyncio.get_running_loop();await android_input.recover()
 for sig in(signal.SIGTERM,signal.SIGINT):loop.add_signal_handler(sig,stop.set)
 resident=asyncio.create_task(native_input_resident(jobs,stop,android_live['avatar']))
 def resident_done(task):
  if not task.cancelled()and task.exception():
   with(ROOT/'var/hvf/dashboard.stderr').open('a')as f:f.write('ANDROID_INPUT_BOOTSTRAP '+repr(task.exception())+'\n')
 resident.add_done_callback(resident_done)
 try:await stop.wait()
 finally:
  stop.set();resident.cancel();await asyncio.gather(resident,return_exceptions=True);await center_live.close();await asyncio.gather(*(live.close()for live in android_live.values()));await android_input.close();await runner.cleanup();native_android_input.close();close_native();close_hmi_frame();close_native_android();hvf_android_live.close();close_center()
if __name__=='__main__':
 if '--worker'in sys.argv:asyncio.run(worker())
 else:print(ensure())
