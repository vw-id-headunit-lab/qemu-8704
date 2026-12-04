from pathlib import Path
import ast,asyncio,json,sys
from aiohttp import web

root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
source=(root/'tools/hvf_dashboard.py').read_text()
handler=next(n for n in ast.walk(ast.parse(source))if isinstance(n,ast.AsyncFunctionDef)and n.name=='android_frame')
class Input:
 def __init__(self,age=0):self.age=age;self.sampled=[];self.refreshed=[]
 async def sample(self,display):
  self.sampled.append(display)
  return b'fixture',dict(session='/fixture',qemu_pid=7,frame_age_seconds=self.age,display_role=display,logical_display_id=1 if display=='avatar'else 0,physical_display_id=1,frame_source='original_android_surfaceflinger_screencap')
 def refresh(self,*args):self.refreshed.append(args)
class Request:
 def __init__(self,token,display='avatar'):
  self.headers={}if token is None else{'X-Console-Token':token};self.query={'display':display}
def role(name):
 if name not in('main','avatar'):raise ValueError('Unknown original display role')
def load(input):
 scope=dict(web=web,token='current',android_input=input,android_default_display='avatar',android_display_role=role,qnx_owner=lambda:(Path('/fixture'),7))
 exec(compile(ast.Module(body=[handler],type_ignores=[]),str(root/'tools/hvf_dashboard.py'),'exec'),scope)
 return scope['android_frame']
async def check():
 failures=[]
 for token in(None,'stale'):
  input=Input();status=200
  try:await load(input)(Request(token))
  except web.HTTPException as error:status=error.status
  observed=dict(token='missing'if token is None else token,status=status,sample_calls=len(input.sampled),refresh_calls=len(input.refreshed));print(json.dumps(observed))
  if observed!=dict(token=observed['token'],status=403,sample_calls=0,refresh_calls=0):failures.append(observed['token'])
 for age in(0,3):
  input=Input(age);response=await load(input)(Request('current'));assert response.status==200 and input.sampled==['avatar']and len(input.refreshed)==int(age>=2)
 input=Input()
 try:await load(input)(Request('current','unknown'))
 except web.HTTPBadRequest:pass
 else:failures.append('invalid-role')
 if input.sampled or input.refreshed:failures.append('invalid-role-capture')
 start=source.index('async function refreshFrame()');end=source.index('\nfunction ',start);client=source[start:end]
 if "headers:{'X-Console-Token':token}"not in client or 'r.status===403'not in client:failures.append('client-session-header')
 print(json.dumps(dict(scope='actual dashboard frame handler with local sampling sink; missing/stale current authority must not acquire original Android command channel',failures=failures),ensure_ascii=False));return 2 if failures else 0
raise SystemExit(asyncio.run(check()))
