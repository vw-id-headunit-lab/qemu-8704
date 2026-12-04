from pathlib import Path
import importlib.util,json,struct,sys
repo=Path(__file__).resolve().parents[1];r=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
try:
 sys.path.insert(0,str(repo/'src/emu'));spec=importlib.util.spec_from_file_location('qnx_observer_order_under_test',r/'src/emu/qnx_gl_forward.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 original=(repo/'var/inputs/analysis/cpu/qnx/qtd/ifs-exynosauto9_evt1-qla_qtd.bin.vw_cn').read_bytes();assets={n:(r/'runtime/guest/qnx-gl'/n).read_bytes()for n in ['libmeb-qnx-gl-forward.so','libMEG.so','libMEBGL2.so']};candidate,record=m.forward_image(original,assets,b'41451\n0123456789abcdef0123456789abcdef\n',observe=True,control_only=True)
 def script(b):
  row=next(x for x in m.directory(b)[0]if x['name']==m.SCRIPT);off,n=struct.unpack_from('<II',b,row['pos']+24);return b[m.IMAGEFS+off:m.IMAGEFS+off+n]
 before=script(original);after=script(candidate);line=b"\nMEB_QNX_OBSERVE=original-control-v1 LD_PRELOAD=/proc/boot/libmeb-qnx-gl-forward.so qon -d /proc/boot/ksh -c ':' >/tmp/meb-qnx-observer.log 2>&1\n";ready=b'    waitfor_ipv6 vlan0\n'
 assert after.count(line)==1 and after.index(line)==after.index(ready)+len(ready)
 assert after.replace(line,b'')==before and record['native_observer']['start_after']=='original waitfor_ipv6 vlan0'
 assert m.digest(original)==m.IFS_SHA and record['original_other_payload_bytes_unchanged']is True
 print('NATIVE_QNX_OBSERVER_STARTUP_PASS wait_real_original_IPv6=1 observer_after_network=1 original_script_other_bytes_preserved=1 no_retry_or_original_timeout_extension=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
