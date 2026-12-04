"""Reload only the original viewer's input page; preserve its VM and input owner."""
from pathlib import Path
import asyncio,hashlib,json,os,signal,subprocess,sys,time
from urllib.parse import urlsplit
from aiohttp import web,ClientSession,WSMsgType
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/hvf_bench/src'))
from hmi_bench.viewer import _VIEWER_HTML

def restore_viewer(session,record):
 session=Path(session).resolve();path=session/'session.json';current=json.loads(path.read_bytes())
 if record['session']!=str(session) or current['qemu_pid']!=record['qemu_pid'] or current['viewer_url']!=record['url']:return False
 parts=urlsplit(record['original_url'])
 if parts.scheme!='http' or parts.hostname!='127.0.0.1' or not parts.port:raise ValueError('Invalid retained original viewer')
 current['viewer_url']=record['original_url'];temporary=session/'session.touch-next.json';temporary.write_text(json.dumps(current,indent=2)+'\n');os.replace(temporary,path);return True

async def worker(directory):
 session=Path(directory).resolve();original=json.loads((session/'session.json').read_bytes());pid=original['qemu_pid'];os.kill(pid,0)
 upstream=original['viewer_url'];parts=urlsplit(upstream)
 if parts.scheme!='http' or parts.hostname!='127.0.0.1' or not parts.port:raise ValueError('Expected existing loopback original viewer')
 base='http://127.0.0.1:'+str(parts.port);port=None;stop=asyncio.Event()
 @web.middleware
 async def local(request,handler):
  allowed={f'127.0.0.1:{port}',f'localhost:{port}'}
  if request.host not in allowed or request.headers.get('Origin')not in(None,*('http://'+x for x in allowed)):raise web.HTTPForbidden(text='Local viewer origin required')
  return await handler(request)
 async with ClientSession()as client:
  async def index(request):
   return web.Response(text=_VIEWER_HTML.replace('__TOUCH_ENABLED__','true'),content_type='text/html',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'})
  async def relay(request):
   url=base+str(request.rel_url)
   if request.path=='/websockify':
    if request.headers.get('Upgrade','').lower()!='websocket':raise web.HTTPBadRequest(text='WebSocket required')
    async with client.ws_connect(url,protocols=('binary',),headers={'Origin':base},max_msg_size=16*1024*1024)as upstream_ws:
     downstream=web.WebSocketResponse(protocols=('binary',),max_msg_size=16*1024*1024);await downstream.prepare(request)
     async def pipe(source,target):
      async for item in source:
       if item.type==WSMsgType.BINARY:await target.send_bytes(item.data)
       elif item.type==WSMsgType.TEXT:await target.send_str(item.data)
       elif item.type==WSMsgType.ERROR:break
     tasks=[asyncio.create_task(pipe(downstream,upstream_ws)),asyncio.create_task(pipe(upstream_ws,downstream))]
     try:await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
     finally:
      for task in tasks:task.cancel()
      await asyncio.gather(*tasks,return_exceptions=True);await downstream.close()
     return downstream
   if request.method not in('GET','POST'):raise web.HTTPMethodNotAllowed(request.method,['GET','POST'])
   headers={'Origin':base}
   if 'Content-Type'in request.headers:headers['Content-Type']=request.headers['Content-Type']
   async with client.request(request.method,url,data=await request.read(),headers=headers,allow_redirects=False)as response:
    body=await response.read();keep={k:v for k,v in response.headers.items()if k.lower()in('content-type','cache-control','x-content-type-options','referrer-policy')}
    return web.Response(body=body,status=response.status,headers=keep)
  app=web.Application(middlewares=[local],client_max_size=16384);app.router.add_get('/',index);app.router.add_get('/vnc.html',index);app.router.add_route('*','/{tail:.*}',relay)
  runner=web.AppRunner(app);await runner.setup();site=web.TCPSite(runner,'127.0.0.1',0);await site.start();port=site._server.sockets[0].getsockname()[1]
  url=f'http://127.0.0.1:{port}/vnc.html?autoconnect=true&resize=scale&path=websockify&touch=true'
  current=json.loads((session/'session.json').read_bytes())
  if current['qemu_pid']!=pid or current['viewer_url']!=upstream:raise ValueError('Original viewer owner changed')
  current['viewer_url']=url;temporary=session/'session.touch-next.json';temporary.write_text(json.dumps(current,indent=2)+'\n');os.replace(temporary,session/'session.json')
  record=dict(pid=os.getpid(),qemu_pid=pid,session=str(session),url=url,original_url=upstream,source_sha256=hashlib.sha256((ROOT/'src/hvf_bench/src/hmi_bench/viewer.py').read_bytes()).hexdigest(),scope='original noVNC page input cancellation, same original RFB and input backend; no native VM or UI replacement')
  (session/'touch-viewer.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record),flush=True)
  loop=asyncio.get_running_loop()
  for signum in(signal.SIGTERM,signal.SIGINT):loop.add_signal_handler(signum,stop.set)
  async def owner_watch():
   while not stop.is_set():
    await asyncio.sleep(2)
    try:
     os.kill(pid,0);active=json.loads((ROOT/'var/hvf/current.json').read_bytes())
     if active['session']!=str(session):stop.set()
    except (ProcessLookupError,FileNotFoundError):stop.set()
  watcher=asyncio.create_task(owner_watch())
  try:await stop.wait()
  finally:
   watcher.cancel();await asyncio.gather(watcher,return_exceptions=True);await runner.cleanup();restore_viewer(session,record)

def ensure(directory):
 session=Path(directory).resolve();record=session/'touch-viewer.json'
 if record.exists():
  old=json.loads(record.read_bytes())
  try:
   os.kill(old['pid'],0);args=subprocess.run(['ps','-p',str(old['pid']),'-o','command='],capture_output=True,text=True,check=True).stdout
   if str(Path(__file__).resolve())in args and str(session)in args:return old
  except(ProcessLookupError,subprocess.CalledProcessError):pass
  restore_viewer(session,old)
 with(session/'touch-viewer.stdout').open('ab')as out,(session/'touch-viewer.stderr').open('ab')as err:
  child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--worker',str(session)],stdout=out,stderr=err,start_new_session=True,cwd=ROOT)
 for _ in range(100):
  if record.exists():
   state=json.loads(record.read_bytes())
   if state['pid']==child.pid:return state
  if child.poll()is not None:raise RuntimeError('Viewer page relay exited; inspect touch-viewer.stderr')
  time.sleep(.05)
 raise TimeoutError('Viewer observation elapsed; original VM and relay retained')

if __name__=='__main__':
 if len(sys.argv)==3 and sys.argv[1]=='--worker':asyncio.run(worker(sys.argv[2]))
 elif len(sys.argv)==2:print(json.dumps(ensure(sys.argv[1]),indent=2))
 else:raise SystemExit('Usage: hvf_touch_viewer.py SESSION | --worker SESSION')
