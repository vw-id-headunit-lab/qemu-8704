from pathlib import Path
import sys,importlib.util,json,asyncio,tempfile,hashlib,base64,io,time,shlex,subprocess
R=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else R;sys.path[:0]=[str(root/'tools'),str(R/'tools')]
try:
 import native_android_frame as f
 spec=importlib.util.spec_from_file_location('paired_dashboard',root/'tools/hvf_dashboard.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 assert f.DEFAULT_DISPLAY=='avatar'
 assert f.display_role('avatar')==dict(display_role='avatar',logical_display_id=1,physical_display_id=21442613134359553)
 assert f.display_role('main')['logical_display_id']==0 and f.frame_names('main')!=f.frame_names('avatar')
 assert '<option value="avatar" selected>'in m.PAGE and '屏0 · 主屏／设置'in m.PAGE and "display:pointer.display"in m.PAGE and 'X-Android-Display-Role'in m.PAGE
 for role in ['main','avatar']:
  c=f.capture_command(role);assert '-d '+str(f.display_role(role)['physical_display_id'])in c
  wire='echo MEBB_0000000000000000; /system/bin/sh -c '+shlex.quote(c)+' 2>&1; printf '+shlex.quote('\\nMEBE_0000000000000000:%s\\n')+' "$?"';assert len(wire.encode())+1<=240,(role,len(wire.encode())+1)
  assert m.android_touch_command([['down',200,300],['up',200,300]],100,1560,700,role)=='input touchscreen -d '+str(f.display_role(role)['logical_display_id'])+' tap 200 300'
  assert m.android_touch_command([['down',200,300],['up',400,500]],300,1560,700,role).startswith('input touchscreen -d '+str(f.display_role(role)['logical_display_id'])+' swipe ')
 for role in ['wrong',0,True,None]:
  try:f.display_role(role)
  except ValueError:pass
  else:raise AssertionError('Unknown role accepted')
 from PIL import Image
 with tempfile.TemporaryDirectory()as folder:
  s=Path(folder);f.owner=lambda:(s,42);f.require_running=lambda *args:None;proofs={};images={}
  for role,color in [('main',(20,40,60)),('avatar',(60,120,160))]:
   image=io.BytesIO();Image.new('RGB',(32,18),color).save(image,format='PNG');png=image.getvalue();sha=hashlib.sha256(png).hexdigest();stdout=sha+'  '+f.capture_path(role)+'\n'+base64.b64encode(png).decode()+'\n';raw=('MEBB_0123456789abcdef\n'+stdout+'\nMEBE_0123456789abcdef:0\n').encode();capture=s/'exynos-uart.bin';start=capture.stat().st_size if capture.exists()else 0
   with capture.open('ab')as stream:stream.write(raw)
   result=dict(guest='android',uid=2000,session=str(s),qemu_pid=42,command=f.capture_command(role),exit=0,transport='original-native-vlm-vm4',kernel='5.4.131-android11-2-ab151',capture=str(capture),raw_start=start,raw_end=start+len(raw),raw_sha256=hashlib.sha256(raw).hexdigest(),stdout=stdout)
   data,proof=f.validate(result,s,42);assert data==png and proof['display_role']==role;proofs[role]=f.publish(result);images[role]=png
  for role in ['main','avatar']:
   png,proof=f.sample(role);assert png==images[role]and proof['display_role']==role
  p=s/f.frame_names('avatar')[1];old=json.loads(p.read_text());bad=dict(old,command=f.capture_command('main'));p.write_text(json.dumps(bad))
  try:f.sample('avatar')
  except ValueError:pass
  else:raise AssertionError('Cross display receipt accepted')
  p.write_text(json.dumps(old))
  async def check():
   m.qnx_owner=lambda:(s,42);m.native_android_sample=lambda role:(images[role],dict(proofs[role],width=1560,height=700));m.publish_native_android=lambda result:dict(proofs[next(role for role in ['main','avatar']if result['command']==f.capture_command(role))],captured_unix=time.time())
   class Jobs:
    def __init__(self):self.cache={};self.commands=[];self.fail_capture=False
    async def execute(self,guest,command,ident):
     if ident not in self.cache:
      self.commands.append(command);self.cache[ident]=dict(session=str(s),qemu_pid=42,command=command,stdout='',exit=0)
      if self.fail_capture and command==f.capture_command('avatar'):self.cache[ident]['exit']=1;self.fail_capture=False
      (s/('native-command-job-'+ident+'.json')).write_text(json.dumps(self.cache[ident]))
     await asyncio.sleep(0);return self.cache[ident]
   jobs=Jobs();stop=asyncio.Event();ui=m.AndroidInput(jobs,stop);epoch=str(s)+':42'
   def body(role,ident):return dict(events=[['down',200,300],['up',200,300]],duration_ms=100,epoch=epoch,request_id=ident*32,display=role)
   avatar=body('avatar','1');main=body('main','2');a,b,c=await asyncio.gather(ui.submit(avatar),ui.submit(avatar),ui.submit(main));assert a==b and a['display']=='avatar'and c['display']=='main';assert jobs.commands.count('input touchscreen -d 1 tap 200 300')==1 and jobs.commands.count('input touchscreen -d 0 tap 200 300')==1
   before=list(jobs.commands);ui=m.AndroidInput(jobs,stop);assert await ui.submit(avatar)==a and jobs.commands==before
   for bad in [dict(avatar,display='main'),{k:v for k,v in avatar.items()if k!='display'}]:
    try:await ui.submit(bad)
    except ValueError:pass
    else:raise AssertionError('Changed or missing display accepted')
   assert jobs.commands==before
   old_sample=m.native_android_sample;m.native_android_sample=lambda role:(images['main'],dict(proofs['main'],width=1560,height=700))
   try:await ui.submit(body('avatar','3'))
   except ValueError:pass
   else:raise AssertionError('Wrong display frame dispatched input')
   assert jobs.commands==before;m.native_android_sample=old_sample
   jobs.fail_capture=True;retry=body('avatar','5')
   try:await ui.submit(retry)
   except RuntimeError:pass
   else:raise AssertionError('Failed capture accepted')
   count=jobs.commands.count('input touchscreen -d 1 tap 200 300');r=await ui.submit(retry);assert r['input']['exit']==0 and jobs.commands.count('input touchscreen -d 1 tap 200 300')==count
   for role in ['main','avatar']:assert json.loads((s/('native-android-ui-frame-job-'+role+'.json')).read_text())['display']==role
   await ui.close()
  asyncio.run(check())
 with tempfile.TemporaryDirectory()as js_folder:
  page=Path(js_folder)/'page.js';page.write_text(m.PAGE.split('<script>',1)[1].split('</script>',1)[0]);q=subprocess.run(['node','--check',str(page)],capture_output=True,text=True);assert q.returncode==0,q.stderr
 print('ANDROID_DISPLAY_PAIR_PASS default_Avatar1=1 retain_main0=1 physical_logical_pair=1 per_display_UART_and_PNG=1 cross_display_rejected=1 same_ID_input_once=1 service_reload_resume=1 failed_capture_no_input_replay=1 JavaScript_parse=1');raise SystemExit(0)
except Exception as error:print(json.dumps(dict(exit=2,error=repr(error)),ensure_ascii=False));raise SystemExit(2)
