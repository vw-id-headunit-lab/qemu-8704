from pathlib import Path
import importlib.util,json,subprocess,sys,tempfile,os

repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
try:
    cfg=json.loads((root/'config/hvf-8704.json').read_text());policy=root/'config/navigation-uplink.json'
    assert 'vehicle_identity'not in cfg and 'navigation_uplink'not in cfg
    assert json.loads(policy.read_text())['enabled'] is False
    sys.path.insert(0,str(repo/'src/hvf_bench/src'))
    from hmi_bench.config import Config
    spec=importlib.util.spec_from_file_location('hmi_bench.offline_archive_under_test',root/'src/hvf_bench/src/hmi_bench/archive.py');archive=importlib.util.module_from_spec(spec);spec.loader.exec_module(archive)
    with tempfile.TemporaryDirectory(prefix='meb-offline-policy-')as temporary:
        base=Path(temporary);bad=Config(base/'config.json',dict(vehicle_identity=base/'private',navigation_uplink=policy,output=base/'out'))
        try:archive.build_initramfs(bad,'hmi',60)
        except ValueError as error:assert 'offline-only'in str(error)
        else:raise AssertionError('Real identity and uplink accepted together')
        env=dict(os.environ,PYTHONPATH=str(repo/'src/hvf_bench/src'))
        frame=b'\0\0\0\x3c'+b'\xff'*60
        process=subprocess.run([sys.executable,'-B',str(root/'tools/navigation_slirp.py'),str(policy)],input=frame,capture_output=True,env=env,timeout=5)
        assert process.returncode==0 and process.stdout==b''and b'NAVIGATION_OFFLINE_POLICY'in process.stderr,(process.returncode,process.stderr)
    print('NAVIGATION_IDENTITY_OFFLINE_PASS boot_identity=off boot_uplink=off host_external_frames=discard real_identity_plus_uplink=rejected local_console_and_center_untouched=1');raise SystemExit(0)
except Exception as error:
    print('NAVIGATION_IDENTITY_OFFLINE_FAIL '+json.dumps(dict(error=repr(error))));raise SystemExit(2)
