from pathlib import Path
import hashlib,importlib.util,json,sys
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
try:
 sys.path[:0]=[str(repo/'tools'),str(repo/'src/emu'),str(repo/'src/firmware')]
 spec=importlib.util.spec_from_file_location('keymaster_startup_stage',root/'src/emu/offline_development.py');o=importlib.util.module_from_spec(spec);spec.loader.exec_module(o)
 import offline_preinit as preinit
 import vlm_offline_live_darwin as v
 kernel,generic,vendor=v.vm.android_parts(v.factory_file('android/boot.img').read_bytes(),v.factory_file('android/vendor_boot.img').read_bytes());captured={};build=preinit.build
 def capture(files,**kw):
  captured.update(files=files,**kw);return build(files,**kw)
 preinit.build=capture
 assert not o.software_keystore_selected()
 derived,meta=o.adapt_ramdisk(vendor+generic)
 original=o._source('vendor_a','/etc/init/init.exynosauto9.rc');wait=b'    exec_start wait_for_keymaster\n';mount=b'    mount_all /odm/etc/fstab.offline-dev --late\n';staged=captured['files']['vendor-init.rc']
 assert original.count(wait)==staged.count(wait)==1
 assert staged.index(b'on late-fs\n')<staged.index(wait)<staged.index(mount)
 source=o._source('system_a','/system/etc/init/wait_for_keymaster.rc');assert b'/system/bin/wait_for_keymaster\n'in source
 tee=o._source('vendor_a','/etc/init/android.hardware.keymaster@4.0_tee-service.rc');assert b'    class early_hal\n'in tee
 init=captured['files']['init.rc'];assert b'    class_start early_hal\n'in init and b'android.hardware.keymaster@4.0_tee-service.rc'in init
 assert 'offline-keystore'not in captured['odm_files'] and 'vintf/manifest.xml'not in captured['odm_files']
 assert meta['original_image_modified']is False and meta['guest_selinux_enforcing_changed']is False
 print(json.dumps(dict(scope='Actual original ramdisk derivation; runtime separately observed',original_wait_rc_sha256=hashlib.sha256(source).hexdigest(),tee_rc_sha256=hashlib.sha256(tee).hexdigest(),derived_sha256=hashlib.sha256(derived).hexdigest(),late_fs_wait_preserved=True)))
 print('NATIVE_KEYMASTER_STARTUP_PASS original_early_hal=1 original_late_fs_wait=1 no_software_keystore=1 no_original_image_or_policy_write=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
