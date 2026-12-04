from pathlib import Path
import ast,io,json,re,socket,sys
from elftools.elf.elffile import ELFFile
r=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 expected='fd53:7cb8:383:3::f108';original='fd53:7cb8:383:3::108';worker=(r/'tools/hvf_qnx_gl_forward.py').read_text();tree=ast.parse(worker)
 address=next(ast.literal_eval(n.value)for n in tree.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='BRIDGE_ADDRESS'for t in n.targets));assert address==expected and address!=original
 tree=ast.parse((r/'src/hvf_bench/guest/qnx-gl-relay.py').read_text());call=next(n for n in ast.walk(tree)if isinstance(n,ast.Call)and isinstance(n.func,ast.Name)and n.func.id=='listen_native_bridge');assert ast.literal_eval(call.args[0])==address
 source=(r/'src/emu/gl-forward/qnx-transport.h').read_text();tokens=re.search(r'meb_qnx_bridge_ipv6\[16\]=\{([^}]+)\}',source).group(1).split(',');assert len(tokens)==16;assert bytes(int(x,0)for x in tokens)==socket.inet_pton(socket.AF_INET6,address);assert 'memcpy(address+8,meb_qnx_bridge_ipv6,16)'in source
 policy=(r/'src/emu/qnx_gl_forward.py').read_text();assert 'to '+address+' port 'in policy and "state.get('bridge_address')!='"+address+"'"in policy
 fn=next(x for x in ast.parse(worker).body if isinstance(x,ast.AsyncFunctionDef)and x.name=='worker');choose=next(x for x in fn.body if isinstance(x,ast.If)and 'previous.get' in ast.unparse(x.test))
 for previous,wanted in [({'linux_qemu_pid':7,'session':'/same','channel_floor':9,'channels':{'12':{},'30':{}}},30),({'linux_qemu_pid':7,'session':'/same','channel_floor':30,'channels':{}},30),({'linux_qemu_pid':8,'session':'/other','channel_floor':30,'channels':{}},0)]:
  namespace=dict(previous=previous,channel=dict(qemu_pid=7,session='/same'),floor=0);exec(compile(ast.Module(body=[choose],type_ignores=[]),'original_relay_sequence','exec'),namespace);assert namespace['floor']==wanted
 assert 'preferred_lft 0'in worker
 assert 'ip -6 addr replace 'in worker and 'if BRIDGE_ADDRESS not in address:'in worker and "j.get('bridge_address')!=BRIDGE_ADDRESS"in worker
 b=(r/'runtime/guest/qnx-gl/libmeb-qnx-gl-forward.so').read_bytes();elf=ELFFile(io.BytesIO(b));assert elf['e_machine']=='EM_AARCH64';assert socket.inet_pton(socket.AF_INET6,address)in b
 print('NATIVE_QNX_BRIDGE_ADDRESS_PASS address='+address+' original_native_VM3_address_preserved=1 matching_client_listener_interface=1 compiled_original_QNX_ABI=1 explicit_existing_relay_migration=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
