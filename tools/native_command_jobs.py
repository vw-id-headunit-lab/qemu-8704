from pathlib import Path
import asyncio,json,os,re

class CommandNotSent(RuntimeError):pass

class CommandJobs:
 def __init__(self,owner,run,can_resume,recover=None):
  self.owner=owner;self.run=run;self.can_resume=can_resume;self.recover=recover;self.tasks={};self.locks={g:asyncio.Lock()for g in ['linux','android']}

 def context(self,guest,command,request_id):
  if guest not in self.locks or not isinstance(command,str)or not command.strip()or len(command.encode())>4096:raise ValueError('Command job input differs')
  if not isinstance(request_id,str)or not re.fullmatch('[0-9a-f]{32}',request_id):raise ValueError('Command job ID must be 32 lowercase hex characters')
  try:session,pid=self.owner()
  except ValueError as error:
   if str(error)!='QNX owner is not reporting live execution':raise
   raise CommandNotSent('Original owner readiness unavailable before command context; no command sent')from error
  session=Path(session);path=session/('native-command-job-'+request_id+'.json')
  identity=dict(request_id=request_id,guest=guest,command=command,session=str(session),qemu_pid=pid)
  if path.exists():
   saved=json.loads(path.read_bytes())
   if any(saved.get(k)!=v for k,v in identity.items()):raise ValueError('Command job ID reused with different input or epoch')
  else:saved=dict(identity,phase='new')
  return path,saved

 @staticmethod
 def save(path,record):
  temp=path.with_suffix('.tmp');temp.write_text(json.dumps(record)+'\n');temp.chmod(0o600);temp.replace(path)

 async def execute(self,guest,command,request_id):
  path,saved=self.context(guest,command,request_id);key=(saved['session'],saved['qemu_pid'],request_id)
  if saved['phase']=='complete':return saved['result']
  task=self.tasks.get(key)
  if task is None or task.done():
   if saved['phase']not in('new','not_sent','queued')and self.recover:
    result=await asyncio.to_thread(self.recover,saved)
    if result is not None:
     saved.update(phase='complete',result=result,recovered=True);self.save(path,saved);return result
   if saved['phase']not in('new','not_sent','queued') and not self.can_resume(saved):raise RuntimeError('Original command job has no confirmed resumable receipt; no resend')
   saved.update(phase='queued',observer_pid=os.getpid());self.save(path,saved)
   async def perform():
    started=False;thread=None
    try:
     async with self.locks[guest]:
      try:current=self.owner()
      except ValueError as error:
       if str(error)!='QNX owner is not reporting live execution':raise
       raise CommandNotSent('Original owner readiness unavailable before command execution; no command sent')from error
      if current!=(Path(saved['session']),saved['qemu_pid']):raise RuntimeError('Original command job epoch changed; no send')
      saved.update(phase='running');self.save(path,saved);started=True
      def execute_and_record():
       try:
        result=self.run(guest,command)
        if (result.get('session'),result.get('qemu_pid'),result.get('command'))!=(saved['session'],saved['qemu_pid'],command):raise ValueError('Original command job result identity differs')
        saved.update(phase='complete',result=result);self.save(path,saved);return result
       except CommandNotSent as error:
        saved.update(phase='not_sent',error=repr(error));self.save(path,saved);raise
       except Exception as error:
        saved.update(phase='needs_receipt',error=repr(error));self.save(path,saved);raise
      thread=asyncio.create_task(asyncio.to_thread(execute_and_record))
      return await asyncio.shield(thread)
    except asyncio.CancelledError:
     if not started:saved.update(phase='not_sent');self.save(path,saved)
     elif thread is not None:
      try:await asyncio.shield(thread)
      except Exception:pass
     raise
    except CommandNotSent as error:
     saved.update(phase='not_sent',error=repr(error));self.save(path,saved);raise
    except Exception as error:
     saved.update(phase='needs_receipt',error=repr(error));self.save(path,saved);raise
   task=asyncio.create_task(perform());self.tasks[key]=task
  return await asyncio.shield(task)

def native_can_resume(saved):
 s=Path(saved['session']);source=s/('native-console-source-'+saved['guest']+'.json')
 if source.exists():
  j=json.loads(source.read_bytes());return all(j.get(k)==saved[k]for k in ['guest','command','session','qemu_pid'])
 journal=s/('native-console-command-'+saved['guest']+'.json')
 if journal.exists():
  j=json.loads(journal.read_bytes());return all(j.get(k)==saved[k]for k in ['guest','command','session','qemu_pid'])
 return False
