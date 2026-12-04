from pathlib import Path
import io,json,struct,subprocess,sys,tempfile,importlib.util
from elftools.elf.elffile import ELFFile
r=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 s=(r/'src/emu/gl-forward/qnx-transport.h').read_text();begin=s.index('struct QnxDiagnostic {');end=s.index('static void *qnx_native_diagnostic(');part=s[begin:end]
 assert 'qnx_native_diagnostic' in s and 'IO_PKT_THREADS'in s and '/proc/boot/pidin -p io-pkt-v6-hc threads'in s
 function=s[end:s.index('static void *qnx_native_control(')];assert 'system(command)'in function and 'qnx_observer_text'not in function and 'recv_bytes'not in function
 program='#include <stdint.h>\n#include <stddef.h>\n#include <string.h>\n#include <unistd.h>\n#include <stdio.h>\ntypedef uint32_t u32;typedef int32_t i32;\n'+part+'''\nint main(void){
 _Static_assert(offsetof(struct QnxDiagnostic,text)==48,"wire header");
 const char text[]="IO_PKT_THREADS\\nreal-output-fixture\\nIO_PKT_EXIT=0\\n";
 qnx_diagnostic_publish(text,sizeof(text)-1,0);
 if(meb_qnx_diagnostic.sequence!=2||meb_qnx_diagnostic.owner_pid!=(u32)getpid()||meb_qnx_diagnostic.length!=sizeof(text)-1||memcmp(meb_qnx_diagnostic.text,text,sizeof(text)-1))return 2;
 qnx_diagnostic_publish(text,65537,0);if(meb_qnx_diagnostic.sequence!=2)return 3;
 qnx_diagnostic_publish(text,sizeof(text)-1,256);if(meb_qnx_diagnostic.sequence!=4||meb_qnx_diagnostic.command_status!=256)return 4;
 puts("PRIVATE_QNX_DIAGNOSTIC_BUFFER_FIXTURE_PASS even_sequence=4 native_status=256 exact_text=1 overrun_rejected=1");return 0;
}\n'''
 with tempfile.TemporaryDirectory(prefix='meb-qnx-diagnostic-test-')as t:
  p=Path(t);(p/'fixture.c').write_text(program);build=subprocess.run(['/usr/bin/clang','-std=c11','-O2',str(p/'fixture.c'),'-o',str(p/'fixture')],capture_output=True,text=True);assert build.returncode==0,build.stderr
  run=subprocess.run([str(p/'fixture')],capture_output=True,text=True);assert run.returncode==0,(run.stdout,run.stderr,run.returncode);print(run.stdout.strip())
 b=(r/'runtime/guest/qnx-gl/libmeb-qnx-gl-forward.so').read_bytes();e=ELFFile(io.BytesIO(b));symbol=next(x for x in e.get_section_by_name('.dynsym').iter_symbols()if x.name=='meb_qnx_diagnostic');assert symbol['st_size']==65584
 sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'));spec=importlib.util.spec_from_file_location('qnx_diagnostic_under_test',r/'tools/native_qnx_diagnostic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);payload=b'actual-output-fixture\n';raw=m.HEADER.pack(m.MAGIC,2,1,42,len(payload),256,0)+payload;row=m.decode(raw);assert row['text']==payload.decode()and row['command_exit']==1
 partial=m.decode(m.HEADER.pack(m.MAGIC,2,1,42,9000,0,0)+payload,allow_partial=True);assert partial['published_length']==9000 and partial['captured_length']==len(payload)and partial['truncated_by_capture']is True
 for fields in [(m.MAGIC,1,1,42,len(payload),0,0),(m.MAGIC,2,2,42,len(payload),0,0),(m.MAGIC,2,1,0,len(payload),0,0),(m.MAGIC,2,1,42,65537,0,0)]:
  try:m.decode(m.HEADER.pack(*fields)+payload)
  except ValueError:pass
  else:raise AssertionError('Incomplete diagnostic accepted')
 print('NATIVE_QNX_DIAGNOSTIC_BUFFER_PASS bounded_native_text=1 independent_of_Ethernet=1 original_guest_commands_readonly=1 compiled_QNX_export=1 no_boot_or_UI_acceptance_claim=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
