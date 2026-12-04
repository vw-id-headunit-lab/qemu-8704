import asyncio,hashlib,json,struct,time
from collections import deque
from aiohttp import web,WSMsgType

class CenterLive:
 def __init__(self,sample,emit,owner):
  self.sample=sample;self.emit=emit;self.owner=owner;self.clients={};self.condition=asyncio.Condition();self.task=None;self.latest=None;self.sequence=0;self.samples=deque(maxlen=240);self.touch_owner=None;self.release_errors=[];self.proof=None;self.proof_at=0;self.changed=deque(maxlen=240);self.digests={};self.source_changes={name:deque(maxlen=240)for name in ('linux','android_main','avatar')};self.started=time.monotonic();self.metrics_at=0
 def stats(self):
  now=time.monotonic();window=3
  def fps(values):return sum(now-window<at<=now for at in values)/window
  return dict(view_mode=self.proof.get('hmi_mode','normal')if self.proof else'normal',target_fps=24,minimum_fps=10,produced_frames=self.sequence,sample_fps=fps(self.samples),changed_fps=fps(self.changed),source_changed_fps={name:fps(values)for name,values in self.source_changes.items()},release_errors=list(self.release_errors),clients=[dict(decoded_fps=fps(c['acks']),decoded_frames=c['decoded'],last_touch_sequence=c.get('touch_sequence'),held=c['held'])for c in self.clients.values()])
 async def pump(self):
  while self.clients:
   started=time.monotonic()
   try:
    data,p=await asyncio.to_thread(self.sample,image_format='JPEG');epoch=p['session']+':'+str(p['qemu_pid']);now=time.monotonic()
    self.proof=p;self.proof_at=now;self.samples.append(now)
    sources={'linux':p.get('HMI_RGBA_sha256')}
    for plane in p.get('native_planes',[]):sources['android_main'if plane['display']==0 else'avatar']=plane['pixel_sha256']
    for name,digest in sources.items():
     if digest is not None and self.digests.get(name)!=digest:self.source_changes[name].append(now);self.digests[name]=digest
    digest=p.get('image_sha256')or hashlib.sha256(data).hexdigest()
    if self.digests.get('composite')!=digest:
     self.digests['composite']=digest;self.changed.append(now);self.sequence+=1
     meta=dict(type='frame',id=self.sequence,epoch=epoch,source=p['frame_source'],width=p['width'],height=p['height'],mime='image/jpeg',sample_age=p['frame_age_seconds'],guest_pid=p['guest_pid'],captured_unix=time.time(),image_sha256=digest)
     header=json.dumps(meta,separators=(',',':')).encode();packet=struct.pack('>I',len(header))+header+data;self.latest=(self.sequence,epoch,packet)
     async with self.condition:self.condition.notify_all()
    if now-self.metrics_at>=1:
     self.metrics_at=now;metrics=self.stats()
     for ws in list(self.clients):
      if not ws.closed:await ws.send_json(dict(type='metrics',epoch=epoch,**metrics))
   except asyncio.CancelledError:raise
   except Exception as error:
    for ws in list(self.clients):
     if not ws.closed:await ws.send_json(dict(type='frame-error',error=str(error)))
    await asyncio.sleep(.1)
   await asyncio.sleep(max(0,1/24-(time.monotonic()-started)))
 async def write(self,ws,state):
  while not ws.closed:
   async with self.condition:
    await self.condition.wait_for(lambda:self.latest is not None and self.latest[0]>state['sent'])
    ident,epoch,packet=self.latest
   if epoch!=state['epoch']:await ws.close(code=1008,message=b'Native epoch changed');return
   state['ack'].clear();state['sent']=ident;await ws.send_bytes(packet)
   try:await asyncio.wait_for(state['ack'].wait(),5)
   except asyncio.TimeoutError:await ws.close(code=1008,message=b'Frame consumer stalled');return
 async def touches(self,ws,state,queue):
  while True:
   body=await queue.get()
   try:
    if body is None:return
    if state['closing']:continue
    ident=body.get('id')
    try:
     if body.get('epoch')!=state['epoch']:raise ValueError('Original touch epoch differs')
     events=body.get('events')
     if not isinstance(events,list)or not events:raise ValueError('Original touch events missing')
     if self.touch_owner is not None and self.touch_owner is not ws:raise ValueError('Another native pointer is active')
     for event in events:
      if not isinstance(event,list)or len(event)!=3 or event[0]not in('down','move','up')or any(type(v)is not int for v in event[1:])or not 0<=event[1]<1920 or not 0<=event[2]<1080:raise ValueError('Original touch event differs')
     if state['held']or any(event[0]=='down'for event in events):
      state['held']=True;state['last']=events[-1][1:];self.touch_owner=ws
     result=await asyncio.to_thread(self.emit,events,state['epoch'])
     for event in events:
      state['held']=event[0]!='up';state['last']=event[1:]
     self.touch_owner=ws if state['held']else None;state['touch_sequence']=result['sequence']
     if not ws.closed:await ws.send_json(dict(type='touch-ack',id=ident,**result))
    except Exception as error:
     if getattr(error,'released',False):
      state['held']=False
      if self.touch_owner is ws:self.touch_owner=None
     if not ws.closed:await ws.send_json(dict(type='touch-error',id=ident,error=str(error)))
   finally:queue.task_done()
 async def handle(self,request,token):
  origin=request.headers.get('Origin')
  if origin not in (None,'http://'+request.host):raise web.HTTPForbidden(text='Local origin required')
  ws=web.WebSocketResponse(heartbeat=10,max_msg_size=16384);await ws.prepare(request);state=None;writer=None;touches=None;queue=None;deferred_cancel=False
  try:
   auth=await ws.receive_json(timeout=10)
   if not isinstance(auth,dict)or auth!={'type':'auth','token':token}:await ws.close(code=1008,message=b'Local session required');return ws
   s,pid=await asyncio.to_thread(self.owner);epoch=str(s)+':'+str(pid)
   state=dict(epoch=epoch,held=False,last=None,sent=0,ack=asyncio.Event(),acks=deque(maxlen=240),decoded=0,closing=False)
   self.clients[ws]=state;await ws.send_json(dict(type='ready',epoch=epoch,target_fps=24,minimum_fps=10))
   if self.task is None or self.task.done():
    self.latest=None;self.proof=None;self.proof_at=0;self.samples.clear();self.changed.clear();self.digests.clear();self.started=time.monotonic();self.metrics_at=0
    for values in self.source_changes.values():values.clear()
    self.task=asyncio.create_task(self.pump())
   queue=asyncio.Queue(maxsize=64);touches=asyncio.create_task(self.touches(ws,state,queue))
   writer=asyncio.create_task(self.write(ws,state))
   async for message in ws:
    if message.type!=WSMsgType.TEXT:continue
    body=json.loads(message.data)
    if body.get('type')=='frame-ack':
     if body.get('id')==state['sent']:
      state['acks'].append(time.monotonic());state['decoded']+=1;state['ack'].set()
    elif body.get('type')=='touch':
     try:queue.put_nowait(body)
     except asyncio.QueueFull:await ws.send_json(dict(type='touch-error',id=body.get('id'),error='Original touch queue full; event not published'))
  except (ValueError,TypeError,asyncio.TimeoutError,ConnectionError):pass
  finally:
   if state:state['closing']=True
   if touches:
    while not queue.empty():queue.get_nowait();queue.task_done()
    queue.put_nowait(None)
    while not touches.done():
     try:await asyncio.shield(touches)
     except asyncio.CancelledError:deferred_cancel=True
     except Exception:break
    await asyncio.gather(touches,return_exceptions=True)
   if writer:writer.cancel();await asyncio.gather(writer,return_exceptions=True)
   if state and state['held']and self.touch_owner is ws:
    for attempt in range(200):
     try:
      await asyncio.to_thread(self.emit,[['up',*state['last']]],state['epoch']);state['held']=False;break
     except Exception as error:
      if 'gesture order differs'in str(error):state['held']=False;break
      if attempt==199:self.release_errors.append(dict(epoch=state['epoch'],error=str(error),point=state['last']))
      await asyncio.sleep(.1)
   if self.touch_owner is ws:self.touch_owner=None
   self.clients.pop(ws,None)
   if not self.clients and self.task:
    self.task.cancel();await asyncio.gather(self.task,return_exceptions=True);self.task=None;self.latest=None
   await ws.close()
   if deferred_cancel:raise asyncio.CancelledError
  return ws
 async def close(self):
  for ws in list(self.clients):await ws.close(code=1001,message=b'Dashboard stopping')
  if self.task:self.task.cancel();await asyncio.gather(self.task,return_exceptions=True)
