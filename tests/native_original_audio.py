from pathlib import Path
import importlib.util,json,sys,os,hashlib,io
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo;previous=dict(os.environ)
try:
 sys.path[:0]=[str(root/'src/emu'),str(repo/'tools'),str(repo/'src/emu'),str(repo/'src/firmware')]
 def load(name):
  spec=importlib.util.spec_from_file_location(name,root/'src/emu'/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);sys.modules[name]=m;return m
 o=load('offline_development');p=load('offline_preinit');import vlm_offline_live_darwin as v
 from offline_android_backend import RawView
 from android_sparse import PartitionView,partitions
 from dissect.extfs import ExtFS
 from elftools.elf.elffile import ELFFile
 base=repo/'var/inputs/support/abox-dsp-native/virtual-lun0-dsp/ufs-lun0.raw';manifest=json.loads(base.with_suffix('.json').read_bytes());row=next(x for x in manifest['partitions']if x['slot']==48);proof=[]
 with base.open('rb')as f:
  view=RawView(f,row['first']*4096,row['payload']['bytes']);fs=ExtFS(PartitionView(view,next(x for x in partitions(view)if x['name']=='vendor_a')))
  for arch,path,digest in [('EM_AARCH64','/lib64/hw/audio.primary.default.so','1f756de7a257fe69d26f5fc7eac8985f1c4749f6076c15da5546c0a6421d54ff'),('EM_ARM','/lib/hw/audio.primary.default.so','8a2e6975a3d4787f4a3ecb65df6a1e12eac93d27f1f70893151441cf470b9b22')]:
   raw=fs.get(path).open().read();elf=ELFFile(io.BytesIO(raw));assert hashlib.sha256(raw).hexdigest()==digest and elf['e_machine']==arch;assert any(x.name=='HMI'for x in elf.get_section_by_name('.dynsym').iter_symbols());proof.append(dict(path='/vendor'+path,sha256=digest,bytes=len(raw),architecture=arch))
 _,generic,vendor=v.vm.android_parts(v.factory_file('android/boot.img').read_bytes(),v.factory_file('android/vendor_boot.img').read_bytes());original=vendor+generic;captured={};build=p.build
 def capture(files,**kw):captured.update(files=files,**kw);return build(files,**kw)
 p.build=capture;os.environ['OEM_8704_OFFLINE_DEVELOPMENT']=o.PROFILE;os.environ.pop('MEB_NATIVE_ANDROID_GRAPHICS',None);os.environ.pop('OEM_8704_OFFLINE_KEYSTORE',None);os.environ.pop('OEM_8704_OFFLINE_AUDIO',None)
 o.adapt_ramdisk(original);baseline=dict(captured);os.environ['OEM_8704_OFFLINE_AUDIO']='stock-default-v1';_,result=o.adapt_ramdisk(original);action=b'    setprop ro.hardware.audio.primary default\n    setprop sys.offline_audio ORIGINAL_DEFAULT_SOFTWARE\n    write /dev/kmsg "OFFLINE AUDIO: original default software backend"\n'
 assert captured['files']['services.rc'].count(action)==1 and captured['files']['services.rc'].replace(action,b'')==baseline['files']['services.rc']
 for name in captured['files']:
  if name!='services.rc':assert captured['files'][name]==baseline['files'][name]
 for name in ['odm_files','odm_links','odm_labels']:assert captured[name]==baseline[name]
 for name in ['original_image_modified','guest_selinux_enforcing_changed','secure_return_patched']:assert result[name]is False
 policy=o.policy(native=True,writable=True);assert policy['audio_backend']=='ORIGINAL_DEFAULT_SOFTWARE'and policy['tee_success_synthesized']is False and policy['stock_keystore_software_fallback']is False
 assert "env['OEM_8704_OFFLINE_AUDIO']='stock-default-v1'"in(root/'tools/hvf_qnx.py').read_text()
 print(json.dumps(dict(scope='Original8704 default audio HAL selection and unchanged files; actual service stability requires native execution',original_hal=proof)))
 print('NATIVE_ORIGINAL_AUDIO_PASS same_firmware_dual_ABI_HAL=1 original_audio_watchdog_retained=1 private_module_selection_only=1 security_and_other_configs_preserved=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
finally:os.environ.clear();os.environ.update(previous)
