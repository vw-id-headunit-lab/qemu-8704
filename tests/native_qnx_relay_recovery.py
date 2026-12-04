from pathlib import Path
import ast,errno,hashlib,json,re,socket,sys,tempfile,time
r=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 worker=ast.parse((r/'tools/hvf_qnx_gl_forward.py').read_text())
 validate=next(n for n in worker.body if isinstance(n,ast.FunctionDef)and n.name=='validate_recovery_contract')
 tree=ast.parse((r/'src/hvf_bench/guest/qnx-gl-relay.py').read_text());listen=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='listen_native_bridge')
 with tempfile.TemporaryDirectory(prefix='meb-native-relay-recovery-')as folder:
  p=Path(folder);token='1'*32;image=p/'private.bin';raw=b'original-native-client\0'+b'44417\n'+token.encode()+b'\n';image.write_bytes(raw)
  previous=dict(pid=900000001,linux_qemu_pid=900000002,bridge_address='fd53:7cb8:383:3::f108',token=token,relay_port=44417,channel_floor=30,channels={'35':{},'36':{}})
  state=p/'state.json';state.write_text(json.dumps(previous));private=p/'private.json';j=dict(relay_owner=previous['pid'],linux_qemu_pid=previous['linux_qemu_pid'],private_ifs=str(image),private_ifs_sha256=hashlib.sha256(raw).hexdigest(),channel_floor=34);private.write_text(json.dumps(j))
  ns=dict(Path=Path,json=json,re=re,hashlib=hashlib,STATE=state,BRIDGE_ADDRESS=previous['bridge_address']);exec(compile(ast.Module(body=[validate],type_ignores=[]),'actual_recovery_validator','exec'),ns)
  out=ns['validate_recovery_contract'](previous,private,'/original-native',77);assert(out['token'],out['port'],out['floor'],out['native_qemu_pid'])==(token,44417,36,77)
  for changed in [dict(previous,pid=9),dict(previous,relay_port=49207),dict(previous,token='2'*32)]:
   try:ns['validate_recovery_contract'](changed,private,'/original-native',77)
   except ValueError:pass
   else:raise AssertionError('Mismatched native contract accepted')
  image.write_bytes(raw+b'changed')
  try:ns['validate_recovery_contract'](previous,private,'/original-native',77)
  except ValueError:pass
  else:raise AssertionError('Changed private native image accepted')
  net=dict(socket=socket,time=time,errno=errno);exec(compile(ast.Module(body=[listen],type_ignores=[]),'actual_relay_listener','exec'),net)
  with socket.socket(socket.AF_INET6,socket.SOCK_STREAM)as reserve:reserve.bind(('::1',0));port=reserve.getsockname()[1]
  server=net['listen_native_bridge']('::1',port)
  try:assert server.getsockname()[1]==port
  finally:server.close()
 source=(r/'tools/hvf_qnx_gl_forward.py').read_text();assert "recovery['port']"in source and "--resume-native"in source and 'relay_migrations'in source
 print('NATIVE_QNX_RELAY_RECOVERY_PASS actual_pinned_socket=1 same_native_client_image_token_port=1 monotonic_floor36=1 wrong_owner_image_redirect_rejected=1 native_QEMU_not_restarted=fixture_scope_only');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
