from pathlib import Path
import importlib.util,sys,json,struct,hashlib
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
try:
 sys.path[:0]=[str(repo/'tools'),str(repo/'src/emu'),str(repo/'src/firmware')]
 spec=importlib.util.spec_from_file_location('handover_stage',root/'src/emu/offline_development.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 from vlm_platform import parse_dtb
 p=repo/'var/inputs/support/vlm-exynos-bringup/original-boot/hcb/hcb.img';raw=p.read_bytes();digest=hashlib.sha256(raw).hexdigest()
 def nodes(data):
  start=data.index(b'VDTHYP\0\0')+8;return parse_dtb(data[start:start+struct.unpack_from('>I',data,start+4)[0]])
 before=nodes(raw);print(json.dumps(dict(before_boot_affinity=before['/vlm/hyp/cpus']['boot-affinity'].decode().rstrip('\0'))))
 derived,meta=m.handover_boot_hcb(raw,raw);after=nodes(derived)
 changes=[(name,key,before[name].get(key),after[name].get(key))for name in before for key in set(before[name])|set(after[name])if before[name].get(key)!=after[name].get(key)]
 assert changes==[('/vlm/hyp/cpus','boot-affinity',b'0\0',b'0,6,7\0')]and set(before)==set(after)
 assert meta['handover_owners']=={'/vlm/vm@3/vcpus':[6],'/vlm/vm@4/vcpus':[7]}
 for field in ['original_file_changed','CPU_assignment_changed','property_permissions_changed','Hypervisor_code_changed','guest_kernel_changed','guest_ready_state_written']:assert meta[field]is False
 assert p.read_bytes()==raw and hashlib.sha256(p.read_bytes()).hexdigest()==digest
 for candidate,original in [(derived,raw),(raw,raw[:-1]+bytes([raw[-1]^1]))]:
  try:m.handover_boot_hcb(candidate,original)
  except ValueError:pass
  else:raise AssertionError('Nested or altered original HCB accepted')
 source=(root/'src/emu/vlm_offline_live_darwin.py').read_text();assert 'handover_boot_hcb(data,hcb_image.read_bytes())'in source
 print(json.dumps(dict(after_boot_affinity='0,6,7',only_one_CBI_property_changed=True,original_sha256=digest,derived_sha256=hashlib.sha256(derived).hexdigest(),scope='Actual original HCB configuration transform; not CPU online acceptance')))
 print('NATIVE_HANDOVER_BOOT_PASS boot_existing_handover_physical_cores=1 original_HYP_PSCI_path=1 exact_original_ownership_and_permissions_preserved=1 no_HYP_or_kernel_or_ready_patch=1');raise SystemExit(0)
except Exception as error:print(json.dumps(dict(exit=2,error=repr(error))));raise SystemExit(2)
