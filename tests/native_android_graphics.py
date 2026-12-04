from pathlib import Path
import gzip,hashlib,importlib.util,json,os,sys,io
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
previous=dict(os.environ)
try:
 sys.path[:0]=[str(root/'src/emu'),str(repo/'tools'),str(repo/'src/emu'),str(repo/'src/firmware')]
 def load(name):
  spec=importlib.util.spec_from_file_location(name,root/'src/emu'/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);sys.modules[name]=m;return m
 g=load('offline_android_graphics');p=load('offline_preinit');o=load('offline_development')
 assert not g.selected({})
 for env in [{'MEB_NATIVE_ANDROID_GRAPHICS':g.PROFILE},{'MEB_NATIVE_ANDROID_GRAPHICS':'unknown','OEM_8704_OFFLINE_DEVELOPMENT':o.PROFILE}]:
  try:g.selected(env)
  except ValueError:pass
  else:raise AssertionError('Undeclared graphics profile accepted')
 import vlm_offline_live_darwin as v
 kernel,generic,vendor=v.vm.android_parts(v.factory_file('android/boot.img').read_bytes(),v.factory_file('android/vendor_boot.img').read_bytes());original=vendor+generic;captured={};build=p.build
 def capture(files,**kw):captured.update(files=files,**kw);return build(files,**kw)
 p.build=capture;os.environ['OEM_8704_OFFLINE_DEVELOPMENT']=o.PROFILE;os.environ.pop('OEM_8704_OFFLINE_KEYSTORE',None);os.environ.pop('MEB_NATIVE_ANDROID_GRAPHICS',None)
 _,before=o.adapt_ramdisk(original);baseline=dict(captured);os.environ['MEB_NATIVE_ANDROID_GRAPHICS']=g.PROFILE
 derived,proof=o.adapt_ramdisk(original);assert proof['original_sha256']==hashlib.sha256(original).hexdigest()
 assert proof['original_image_modified']is False and proof['secure_return_patched']is False and proof['guest_selinux_enforcing_changed']is False
 assert captured['files']['vendor-init.rc']==baseline['files']['vendor-init.rc'] and b'exec_start wait_for_keymaster\n'in captured['files']['vendor-init.rc']
 for name in ['init.rc','init.zygote64_32.rc']:assert captured['files'][name]==baseline['files'][name]
 assert captured['files']['fstab.exynosauto9']==baseline['files']['fstab.exynosauto9']+b'\n'+g.FSTAB_LINE
 action=b'    setprop ro.hardware.egl swiftshader\n';assert captured['files']['services.rc'].count(action)==1
 assert captured['files']['services.rc'].replace(action,b'',1)==baseline['files']['services.rc']
 for name in ['odm_links','odm_labels']:assert captured[name]==baseline[name]
 assert {k:v for k,v in captured['odm_files'].items()if k!='fstab.offline-dev'}=={k:v for k,v in baseline['odm_files'].items()if k!='fstab.offline-dev'}
 assert captured['odm_files']['fstab.offline-dev']==(captured['files']['fstab.exynosauto9'],0o644)
 assert captured['graphics']==g.plan() and proof['preinit']['graphics_library_exec_mount']is True
 assert proof['native_graphics']['original_loader_changed']is False and proof['native_graphics']['original_services_changed']is False
 assert proof['native_graphics']['original_gralloc_and_hwc_preserved']is True and proof['native_graphics']['image_bytes']==64<<20
 assert proof['private_odm_filesystem']['bytes']==8<<20 and g.original_label()==g.LABEL
 from android_local_shell import _ramdisk_members
 members=_ramdisk_members(derived);assert members.issuperset({'offline-init','offline-odm.ext4','offline-egl.ext4','init'})
 data=gzip.decompress(derived[len(original):]);pos=0;entries={}
 while pos<len(data):
  fields=[int(data[pos+6+i*8:pos+14+i*8],16)for i in range(13)];name_at=pos+110;at=(name_at+fields[11]+3)&~3;name=data[name_at:name_at+fields[11]-1].decode();entries[name]=data[at:at+fields[6]];pos=(at+fields[6]+3)&~3
  if name=='TRAILER!!!':break
 early=[name for name in ['first_stage_ramdisk/fstab.exynosauto9','fstab.exynosauto9']if name in entries];assert early
 for name in early:assert entries[name]==captured['files']['fstab.exynosauto9'] and entries[name].count(g.FSTAB_LINE)==1
 assert hashlib.sha256(entries['offline-egl.ext4']).hexdigest()==proof['native_graphics']['image_sha256']
 from dissect.extfs import ExtFS
 fs=ExtFS(io.BytesIO(entries['offline-egl.ext4']))
 private,binding=g.driver_assets()
 for name,raw in private.items():assert fs.get('/'+name).open().read()==raw
 assert proof['native_graphics']['binding']['mapper4_bridge']['sha256']==binding['mapper4_bridge']['sha256']
 assert proof['native_graphics']['binding']['mapper4_bridge']['link_stubs_shipped']is False
 for name,item in binding['renderer_bindings'].items():
  assert item['original_sha256']==g.FILES[name]and item['original_exports_unchanged']is True
  assert '.text'in item['original_code_and_data_sections_unchanged']
 assert g.original_mapper_exports()['methods']==sorted(g.MAPPER_IMPORTS)
 print(json.dumps(dict(scope='Original native ramdisk and pinned real ARM64 graphics libraries; source/ELF/filesystem verification, runtime separately observed',kernel_sha256=hashlib.sha256(kernel).hexdigest(),derived_ramdisk_bytes=len(derived),renderer=proof['native_graphics'],original_security_services_preserved=True)))
 print('NATIVE_ANDROID_GRAPHICS_PASS graphics_only=1 pinned_ARM64_ELFs=1 first_stage_loop1_driver_ext4_roundtrip=1 original_labels=1 original_loader_and_service_restored=1 renderer_gralloc_import_to_original_mapper4=1 original_gralloc_hwc_keystore_and_kernels_preserved=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
finally:os.environ.clear();os.environ.update(previous)
