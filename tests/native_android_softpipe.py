from pathlib import Path
import gzip,hashlib,importlib.util,json,os,sys,io
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
previous=dict(os.environ)
try:
 sys.path[:0]=[str(root/'src/emu'),str(repo/'tools'),str(repo/'src/emu'),str(repo/'src/firmware')]
 def load(name):
  spec=importlib.util.spec_from_file_location(name,root/'src/emu'/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);sys.modules[name]=m;return m
 s=load('offline_android_softpipe');g=load('offline_android_graphics');p=load('offline_preinit');o=load('offline_development')
 import vlm_offline_live_darwin as v
 kernel,generic,vendor=v.vm.android_parts(v.factory_file('android/boot.img').read_bytes(),v.factory_file('android/vendor_boot.img').read_bytes());original=vendor+generic;captured={};build=p.build
 def capture(files,**kw):captured.update(files=files,**kw);return build(files,**kw)
 p.build=capture;os.environ['OEM_8704_OFFLINE_DEVELOPMENT']=o.PROFILE;os.environ.pop('OEM_8704_OFFLINE_KEYSTORE',None);os.environ.pop('MEB_NATIVE_ANDROID_GRAPHICS',None)
 _,_=o.adapt_ramdisk(original);baseline=dict(captured);os.environ['MEB_NATIVE_ANDROID_GRAPHICS']=s.PROFILE
 derived,proof=o.adapt_ramdisk(original);plan=s.plan();assert proof['original_sha256']==hashlib.sha256(original).hexdigest()
 for key in ['original_image_modified','secure_return_patched','guest_selinux_enforcing_changed']:assert proof[key]is False
 for key in ['vendor-init.rc','init.rc','init.zygote64_32.rc']:assert captured['files'][key]==baseline['files'][key]
 action=b'    setprop ro.hardware.egl meb\n';assert captured['files']['services.rc'].count(action)==1 and captured['files']['services.rc'].replace(action,b'')==baseline['files']['services.rc']
 assert captured['files']['fstab.exynosauto9']==baseline['files']['fstab.exynosauto9']+b'\n'+s.fstab_lines(plan)
 assert captured['graphics']==plan and proof['preinit']['graphics_library_exec_mount']is True
 for key in ['original_loader_changed','original_services_changed','original_security_services_changed']:assert proof['native_graphics'][key]is False
 data=gzip.decompress(derived[len(original):]);pos=0;entries={}
 while pos<len(data):
  fields=[int(data[pos+6+i*8:pos+14+i*8],16)for i in range(13)];name_at=pos+110;at=(name_at+fields[11]+3)&~3;name=data[name_at:name_at+fields[11]-1].decode();entries[name]=data[at:at+fields[6]];pos=(at+fields[6]+3)&~3
  if name=='TRAILER!!!':break
 from dissect.extfs import ExtFS
 for mount in plan['mounts']:
  raw=entries[mount['image']];assert len(raw)==next(r['image_bytes']for r in proof['native_graphics']['images']if r['architecture']==mount['architecture']);fs=ExtFS(io.BytesIO(raw))
  for name,value in s.assets()[mount['architecture']].items():assert fs.get('/'+name).open().read()==value
  assert ('/offline-loop'+str(mount['loop'])).encode()in entries['offline-init']
 source=(root/'src/emu/android-softpipe/native-egl.c').read_text()
 for token in ['dequeueBuffer','queueBuffer','cancelBuffer','map_lock','map_unlock','glReadPixels','wait_fence','GL_TEXTURE_EXTERNAL_OES']:assert token in source
 assert 'NATIVE_WINDOW_API_CONNECT'not in source and 'NATIVE_WINDOW_API_DISCONNECT'not in source
 assert 'EGL_PROTECTED_CONTENT_EXT'in source and 'EGL_BAD_ATTRIBUTE'in source
 assert 'mprotect(code,(size_t)size,PROT_READ|PROT_EXEC)'in source and 'PROT_WRITE|PROT_EXEC'not in source and 'munmap(code,'in source
 print(json.dumps(dict(scope='Original ramdisk, real Android ARM64/ARMv7 cores, native buffer adapter, ELF and ext4 verification; not application pixel acceptance',profile=s.PROFILE,abis=plan['original_mappers'],derived_ramdisk_bytes=len(derived),preinit=proof['preinit']['code_bytes'],mounts=plan['mounts'])))
 print('NATIVE_ANDROID_SOFTPIPE_PASS dual_ABI=1 real_CPU_rasterizer=1 original_Mali_ABIs=1 native_window_pixel_bridge_compiled=1 original_policy_hwc_kernels_preserved=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
finally:os.environ.clear();os.environ.update(previous)
