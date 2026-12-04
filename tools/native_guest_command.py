from pathlib import Path
import hashlib,json,os,re,secrets,shlex,sys,threading,time
from hvf_console import ROOT
from hvf_qnx import owner

sys.path.insert(0,str(ROOT/'src/emu'))
import native_uart_console
from original_8704_vm import NativeInteractiveConsole,native_console_record
import linux_early_uart
from native_command_jobs import CommandNotSent

_lock=threading.RLock()
_runs={name:threading.RLock()for name in('linux','android')}
_bridge=None
_lease=None
_epoch=None
_pending={}
_identities={}

def session(guest):
 if guest not in _runs:raise ValueError('Unknown native guest')
 with _lock:native_uart_console.configure_usi04()
 s,pid=owner()
 from native_domain_state import require_running
 require_running(s,pid,3 if guest=='linux'else 4)
 policy=json.loads((s/('linux-initcall-dtb.json'if guest=='linux'else'android-local-shell.json')).read_bytes())
 if policy.get('local_'+guest+'_shell')is not True:raise ValueError('Original native console was not staged')
 binding=linux_early_uart.read_direct_binding(s)if guest=='linux'else json.loads((s/'linux-native-console.json').read_bytes())
 return s,dict(qemu_pid=pid,session=str(s),kernel='original Exynos',console_route=binding['source']),binding['port']

def close():
 global _bridge,_epoch,_pending,_identities
 with _runs['linux'],_runs['android'],_lock:
  if _bridge is not None:_bridge.close()
  _bridge=None;_epoch=None;_pending={};_identities={};_release()

def _claim(s):
 global _lease
 import fcntl
 if _lease is not None:return
 fd=os.open(Path(s)/'native-console-owner.lock',os.O_CREAT|os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
 try:
  try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:raise CommandNotSent('Original native console already has a process owner; use its page API; no command sent')from None
  raw=json.dumps(dict(pid=os.getpid(),session=str(s))).encode();os.ftruncate(fd,0);os.write(fd,raw);_lease=fd
 except BaseException:os.close(fd);raise

def _release():
 global _lease
 if _lease is not None:os.close(_lease);_lease=None

def _capture(bridge,guest):
 return bridge.session/('linux-usi04-uart.bin'if guest=='linux'else'exynos-uart.bin')

def _journal_path(s,guest):
 return Path(s)/('native-console-command-'+guest+'.json')

def _controller(guest):
 global _bridge,_epoch
 with _lock:
  try:s,j,_=session(guest)
  except ValueError as error:
   if str(error)!='QNX owner is not reporting live execution':raise
   raise CommandNotSent('Original owner readiness unavailable before console acquisition; no command sent')from error
  epoch=(str(s),j['qemu_pid'])
  if _bridge is not None and _epoch!=epoch:raise CommandNotSent('Original native epoch changed; reconnect the console owner; no command sent')
  if _bridge is None:
   _claim(s)
   try:_bridge=NativeInteractiveConsole(s,direct_console=False)
   except ValueError as error:
    _release()
    if str(error)!='No recent live focus from the native QMP owner':raise
    raise CommandNotSent('Original live focus unavailable before console acquisition; no command sent')from error
   except BaseException:_release();raise
   _epoch=epoch;legacy=s/'native-console-command.json'
   if legacy.exists():
    ticket=json.loads(legacy.read_bytes());name=ticket['guest']
    if name not in _runs or(ticket['session'],ticket['qemu_pid'])!=epoch:raise ValueError('Legacy native command owner differs')
    destination=_journal_path(s,name)
    if destination.exists():raise ValueError('Two retained commands for one native guest')
    os.replace(legacy,destination)
   for name in _runs:
    journal=_journal_path(s,name)
    if not journal.exists():continue
    ticket=json.loads(journal.read_bytes());capture=_capture(_bridge,name)
    if ticket['guest']!=name or(ticket['session'],ticket['qemu_pid'])!=epoch or ticket['capture']!=str(capture)or not re.fullmatch('MEBB_[0-9a-f]{16}',ticket['begin'])or not re.fullmatch('MEBE_[0-9a-f]{16}',ticket['end'])or type(ticket['start'])is not int or ticket['start']<0:raise ValueError('Retained original command owner differs')
    ticket['capture']=capture;_pending[name]=ticket
   for name in _runs:
    identity=_identity_from_archive(s,j['qemu_pid'],name)
    if identity is not None:_identities[name]=identity
  if guest=='linux':_bridge.open_direct_console()
  return _bridge,s,j

def _lines(raw):
 result=[]
 for line in raw.split(b'\n')[:-1]:
  parsed=native_console_record(line);result.append(parsed[1]if parsed else line.rstrip(b'\r').decode('utf8','replace'))
 return result

def _receipt(ticket,raw_end=None):
 p=Path(ticket['capture'])
 if not p.exists():return None
 if raw_end is not None and(type(raw_end)is not int or not 0<raw_end-ticket['start']<=16<<20):raise ValueError('Archived native receipt span differs')
 with p.open('rb')as f:f.seek(ticket['start']);raw=f.read((16<<20)+1 if raw_end is None else raw_end-ticket['start'])
 if len(raw)>16<<20:raise RuntimeError('Native output exceeds 16MiB; original command retained')
 lines=_lines(raw)
 try:start=lines.index(ticket['begin'])+1
 except ValueError:return None
 for at in range(start,len(lines)):
  match=re.fullmatch(re.escape(ticket['end'])+r':(\d+)',lines[at])
  if match:
   stdout='\n'.join(lines[start:at])+('\n'if at>start else'')
   if ticket.get('framing')==2:
    if not stdout.endswith('\n'):raise ValueError('Native result separator missing')
    stdout=stdout[:-1]
   return dict(stdout=stdout,exit=int(match.group(1)),raw_sha256=hashlib.sha256(raw).hexdigest(),raw_start=ticket['start'],raw_end=ticket['start']+len(raw))
 return None

def _identity_from_archive(s,pid,guest):
 path=Path(s)/'native-console-commands.jsonl'
 if not path.exists():return None
 capture=Path(s)/('linux-usi04-uart.bin'if guest=='linux'else'exynos-uart.bin')
 selected=None
 with path.open()as stream:
  for line in stream:
   ticket=json.loads(line)
   if ticket.get('command')=='id -u; uname -r'and not ticket.get('prefix')and ticket.get('guest')==guest and(ticket.get('session'),ticket.get('qemu_pid'))==(str(s),pid):selected=ticket
 if selected is None:return None
 if selected.get('capture')!=str(capture)or not re.fullmatch('MEBB_[0-9a-f]{16}',selected.get('begin',''))or selected.get('end')!='MEBE_'+selected['begin'][5:]:raise ValueError('Archived native identity owner differs')
 proof=selected['result'];observed=_receipt(selected,proof['raw_end'])
 if observed is None or any(observed.get(k)!=proof.get(k)for k in ['stdout','exit','raw_sha256','raw_start','raw_end']):raise ValueError('Archived native identity receipt changed')
 uid=65534 if guest=='linux'else 2000;values=observed['stdout'].splitlines()
 if observed['exit']!=0 or len(values)!=2 or values[0]!=str(uid)or not values[1].startswith('5.4.131'):raise ValueError('Archived native UID or kernel differs')
 return dict(uid=uid,kernel=values[1],observed_unix=time.time(),proof=dict(proof,capture=str(capture)),reused_identity_nonce=selected['begin'])

def _journal(ticket):
 p=_journal_path(ticket['session'],ticket['guest']);tmp=p.with_suffix('.tmp');data=dict(ticket,capture=str(ticket['capture']))
 fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w')as f:json.dump(data,f,ensure_ascii=False)
 os.replace(tmp,p)

def _archive(ticket,result):
 s=Path(ticket['session']);data=dict(ticket,capture=str(ticket['capture']),result=result)
 with(s/'native-console-commands.jsonl').open('a')as f:f.write(json.dumps(data,ensure_ascii=False)+'\n')
 _journal_path(s,ticket['guest']).unlink(missing_ok=True)

def _receipt_focus(bridge,deadline):
 focus=bridge.focus();resume=min(deadline,time.monotonic()+3)
 while focus is None and time.monotonic()<resume:
  time.sleep(.01);focus=bridge.focus()
 if focus is None:raise RuntimeError('Native heartbeat unavailable; original command retained')

def _exchange(bridge,guest,command,timeout=60,prefix='',reuse_completed=False):
 previous=_pending.get(guest)
 if previous is not None:
  if previous['command']!=command or previous.get('prefix','')!=prefix:raise CommandNotSent('Original '+guest+' command receipt belongs to another request; resume its exact command first; no command sent')
  deadline=time.monotonic()+timeout;result=_receipt(previous)
  while result is None:
   if time.monotonic()>=deadline:raise TimeoutError('Previous original '+guest+' command is still completing; owner and nonce retained without resend')
   _receipt_focus(bridge,deadline)
   time.sleep(.1);result=_receipt(previous)
  _archive(previous,result);del _pending[guest]
  if reuse_completed and previous['command']==command and previous.get('prefix','')==prefix:
   return dict(result,capture=str(previous['capture']),reused_completed_nonce=previous['begin'])
 nonce=secrets.token_hex(8);begin='MEBB_'+nonce;end='MEBE_'+nonce;shell='/bin/sh'if guest=='linux'else'/system/bin/sh'
 wire='echo '+begin+'; '+prefix+shell+' -c '+shlex.quote(command)+' 2>&1; printf '+shlex.quote('\\n'+end+':%s\\n')+' "$?"'
 if len(wire.encode())+1>240:raise ValueError('Framed native command requires source staging')
 capture=_capture(bridge,guest);ticket=dict(guest=guest,capture=capture,start=capture.stat().st_size if capture.exists()else 0,begin=begin,end=end,command=command,session=str(bridge.session),qemu_pid=_epoch[1],framing=2,prefix=prefix)
 _pending[guest]=ticket;_journal(ticket);sent=bridge.serial(guest,wire);deadline=time.monotonic()+timeout
 while time.monotonic()<deadline:
  result=_receipt(ticket)
  if result is not None:
   _archive(ticket,result);del _pending[guest];result.update(sent=sent,capture=str(capture));return result
  _receipt_focus(bridge,deadline)
  time.sleep(.1)
 raise TimeoutError('Original '+guest+' command is still completing; owner and nonce retained')

def _source_path(s,guest):
 return Path(s)/('native-console-source-'+guest+'.json')

def _save_source(job):
 p=_source_path(job['session'],job['guest']);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(job));tmp.chmod(0o600);os.replace(tmp,p)

def _source(s,pid,guest):
 p=_source_path(s,guest)
 if not p.exists():return None
 job=json.loads(p.read_bytes());directory=job['directory'];root='/tmp/'if guest=='linux'else'/data/local/tmp/'
 if (job['session'],job['qemu_pid'],job['guest'])!=(str(s),pid,guest)or not re.fullmatch(re.escape(root)+r'mN[0-9a-f]{24}',directory)or job['sha256']!=hashlib.sha256(job['command'].encode()).hexdigest():raise ValueError('Retained native source owner or content differs')
 identity=job['identity'];uid=65534 if guest=='linux'else 2000
 if identity['uid']!=uid or not identity['kernel'].startswith('5.4.131')or identity['proof']['stdout']!=str(uid)+'\n'+identity['kernel']+'\n':raise ValueError('Retained native source identity differs')
 return job

def _source_parts(guest,path,command):
 shell='/bin/sh'if guest=='linux'else'/system/bin/sh';parts=[];part=''
 def wire(text):
  append='printf %s '+shlex.quote(text)+' >>'+path
  framed='echo MEBB_0000000000000000; '+shell+' -c '+shlex.quote(append)+' 2>&1; printf '+shlex.quote('\\nMEBE_0000000000000000:%s\\n')+' "$?"'
  return append,len(framed.encode())+1
 for char in command:
  if char in '\n\t\r':
   if part:parts.append(wire(part)[0]);part=''
   escaped={'\n':'\\n','\t':'\\t','\r':'\\r'}[char];parts.append('printf '+shlex.quote(escaped)+' >>'+path);continue
  if wire(part+char)[1]>240:
   if not part:raise ValueError('Native source character exceeds framed UART limit')
   parts.append(wire(part)[0]);part=''
  part+=char
 if part:parts.append(wire(part)[0])
 return parts

def _staged(bridge,guest,command,s,pid,identity,job=None,prefix=''):
 if job is None:
  directory=('/tmp/'if guest=='linux'else'/data/local/tmp/')+'mN'+secrets.token_hex(12)
  job=dict(session=str(s),qemu_pid=pid,guest=guest,command=command,directory=directory,sha256=hashlib.sha256(command.encode()).hexdigest(),identity=identity,prefix=prefix,phase='prepare',index=0);_save_source(job)
 directory=job['directory'];path=directory+'/s';parts=_source_parts(guest,path,command)
 if job['phase']=='prepare':
  result=_exchange(bridge,guest,'mkdir -m 700 '+directory+' && : >'+path,reuse_completed=True)
  if result['exit']!=0:raise RuntimeError('Native source directory creation failed: '+result['stdout'])
  job['phase']='upload';_save_source(job)
 if job['phase']=='upload':
  while job['index']<len(parts):
   result=_exchange(bridge,guest,parts[job['index']],reuse_completed=True)
   if result['exit']!=0:raise RuntimeError('Native source append failed: '+result['stdout'])
   job['index']+=1;_save_source(job)
  job['phase']='verify';_save_source(job)
 if job['phase']=='verify':
  result=_exchange(bridge,guest,'sha256sum '+path,reuse_completed=True)
  if result['exit']!=0 or result['stdout'].split()[0:1]!=[job['sha256']]:raise RuntimeError('Native staged source hash differs; no payload execution')
  job['source_hash_receipt']=result;job['phase']='execute';_save_source(job)
 if job['phase']=='execute':
  result=_exchange(bridge,guest,('/bin/sh'if guest=='linux'else'/system/bin/sh')+' '+path,prefix=prefix,reuse_completed=True)
  job['result']=result;job['phase']='cleanup';_save_source(job)
 if job['phase']!='cleanup':raise ValueError('Unknown retained native source phase')
 cleaned=_exchange(bridge,guest,'rm -f '+path+'; rmdir '+directory,reuse_completed=True)
 if cleaned['exit']!=0:raise RuntimeError('Consumed native source cleanup failed: '+cleaned['stdout'])
 result=dict(job['result'],source_cleanup_exit=cleaned['exit']);_source_path(s,guest).unlink();return result

def run(guest,command,*,observe_framework=False):
 if guest not in _runs:raise ValueError('Unknown native guest')
 if not isinstance(command,str)or not command.strip()or len(command.encode())>4096 or any(not(c.isprintable()or c in '\n\t\r')for c in command):raise ValueError('Expected printable source up to4096bytes')
 framework_prefix='getprop sys.boot_completed; 'if guest=='android'and observe_framework else''
 launch=guest=='android'and re.search(r'(?:^|[;&|]\s*)(?:/system/bin/)?(?:cmd\s+(?:-w\s+)?activity\s+start-activity|am\s+start(?:-activity)?)(?=\s|$)',command)is not None
 launch_guard='dumpsys activity -a processes|grep -q mSystemReady=true && 'if launch else''
 prefix=framework_prefix+launch_guard
 previous=_pending.get(guest)
 if previous is not None and previous['command']==command and previous.get('prefix','')==framework_prefix:prefix=framework_prefix
 if previous is not None and(previous['command']!=command or previous.get('prefix','')!=prefix):
  staged=_source(previous['session'],previous['qemu_pid'],guest)
  if staged is not None and staged['command']==command and staged.get('prefix','')==framework_prefix:prefix=framework_prefix
  if staged is None or staged['command']!=command or staged.get('prefix','')!=prefix:raise CommandNotSent('Original '+guest+' command receipt belongs to another request; resume its exact command first; no command sent')
 with _runs[guest]:
  bridge,s,j=_controller(guest);uid=65534 if guest=='linux'else 2000
  job=_source(s,j['qemu_pid'],guest)
  if job is not None and job['command']==command and job.get('prefix','')==framework_prefix:prefix=framework_prefix
  if job is not None:
   if job['command']!=command or job.get('prefix','')!=prefix:raise CommandNotSent('Original staged '+guest+' source retained; resume the same command before another request; no command sent')
   _identities.setdefault(guest,job['identity'])
  if guest not in _identities:
   capture=_capture(bridge,guest)
   raw=b''
   if capture.exists():
    with capture.open('rb') as stream:
     stream.seek(max(0,capture.stat().st_size-32768));raw=stream.read(32768)
   prompt=rb'8704-vm3\$' if guest=='linux' else rb'(?:console:|:)/[^\r\n]* \$'
   if not re.search(prompt,raw):raise CommandNotSent('Original '+guest+' shell prompt not yet observed; no command sent')
   checked=_exchange(bridge,guest,'id -u; uname -r',reuse_completed=True);values=checked['stdout'].splitlines()
   if checked['exit']!=0 or len(values)!=2 or values[0]!=str(uid)or not values[1].startswith('5.4.131'):raise RuntimeError('Original native UID or kernel differs: '+checked['stdout'])
   _identities[guest]=dict(uid=int(values[0]),kernel=values[1],observed_unix=time.time(),proof=checked)
  identity=_identities[guest]
  retained=job if job is not None else _pending.get(guest)
  if retained is not None and retained['command']==command and retained.get('prefix','')==framework_prefix:prefix=framework_prefix
  if job is not None:
   result=_staged(bridge,guest,command,s,j['qemu_pid'],identity,job,prefix=prefix)
  else:
   try:
    if any(c in command for c in '\n\t\r'):raise ValueError('Framed native command requires source staging')
    result=_exchange(bridge,guest,command,prefix=prefix,reuse_completed=True)
   except ValueError as error:
    if str(error)!='Framed native command requires source staging':raise
    result=_staged(bridge,guest,command,s,j['qemu_pid'],identity,prefix=prefix)
  stdout=result['stdout'];framework=None
  if guest=='android'and observe_framework:
   first,separator,stdout=stdout.partition('\n')
   if not separator:raise RuntimeError('Original framework property response incomplete')
   framework=first.strip()=='1'
  response=dict(guest=guest,uid=identity['uid'],kernel=identity['kernel'],identity_observed_unix=identity['observed_unix'],identity_proof=identity['proof'],command=command,stdout=stdout,exit=result['exit'],qemu_pid=j['qemu_pid'],session=str(s),firmware='8704',framework_boot_completed=framework,transport='original-native-'+('usi04'if guest=='linux'else'vlm-vm4'),capture=result['capture'],raw_start=result['raw_start'],raw_end=result['raw_end'],raw_sha256=result['raw_sha256'])
  if launch:response['activity_launch_requires_system_ready']=bool(launch_guard and prefix.endswith(launch_guard))
  if 'source_cleanup_exit'in result:response['source_cleanup_exit']=result['source_cleanup_exit']
  return response

def recover_completed(saved):
 s=Path(saved['session']);guest=saved['guest'];pid=saved['qemu_pid'];command=saved['command']
 current,detail,_=session(guest)
 if(current,detail['qemu_pid'])!=(s,pid):raise ValueError('Completed receipt epoch differs')
 if _journal_path(s,guest).exists()or _source_path(s,guest).exists():return None
 observers=[]
 for p in s.glob('native-command-job-*.json'):
  job=json.loads(p.read_bytes())
  if all(job.get(k)==saved[k]for k in ('guest','command','session','qemu_pid')):observers.append(job)
 if len(observers)!=1:return None
 path=s/'native-console-commands.jsonl'
 if not path.exists():return None
 matches=[]
 for line in path.read_text().splitlines():
  ticket=json.loads(line)
  if(ticket.get('session'),ticket.get('qemu_pid'),ticket.get('guest'),ticket.get('command'),ticket.get('prefix',''))==(str(s),pid,guest,command,''):matches.append(ticket)
 if len(matches)!=1:return None
 ticket=matches[0];capture=s/('linux-usi04-uart.bin'if guest=='linux'else'exynos-uart.bin')
 if ticket.get('capture')!=str(capture):raise ValueError('Completed capture binding differs')
 observed=_receipt(ticket,ticket['result']['raw_end'])
 if observed is None or any(observed.get(k)!=ticket['result'].get(k)for k in ('stdout','exit','raw_sha256','raw_start','raw_end')):raise ValueError('Completed receipt bytes differ')
 identity=_identity_from_archive(s,pid,guest)
 if identity is None:raise ValueError('Completed identity proof absent')
 return dict(guest=guest,uid=identity['uid'],kernel=identity['kernel'],identity_observed_unix=identity['observed_unix'],identity_proof=identity['proof'],command=command,stdout=observed['stdout'],exit=observed['exit'],qemu_pid=pid,session=str(s),firmware='8704',framework_boot_completed=None,transport='original-native-'+('usi04'if guest=='linux'else'vlm-vm4'),capture=str(capture),raw_start=observed['raw_start'],raw_end=observed['raw_end'],raw_sha256=observed['raw_sha256'],recovered_original_nonce=ticket['begin'])

if __name__=='__main__':
 try:print(json.dumps(run(sys.argv[1],sys.argv[2]),ensure_ascii=False,indent=2))
 finally:close()
