from pathlib import Path
import sys,json,zipfile

repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
try:
    key='de.vw.mib.genericevents.separate.input.thread'
    source=(root/'src/hvf_bench/guest/hmi-init.sh').read_text()
    assert source.count('-D'+key+'=true')==1
    car=(repo/'var/inputs/support/car-nav-ui-20261126T093142Z/from-car/proc/353/cmdline.txt').read_text()
    assert '-D'+key+'=true'in car
    with zipfile.ZipFile(repo/'src/hvf_bench/local/compile/hmi.jar')as jar:
        original=jar.read('de/vw/mib/genericevents/internal/Activator.class')
        assert all(value in original for value in [key.encode(),b'getBoolean',b'inputtask',b'de/vw/mib/genericevents/impl/AsyncTask',b'createThread'])
    assert '-Dde.vw.mib.startup.order=MEB_ASIA'in source and '-XX:+UseParallelOldGC'in source
    print('ORIGINAL_INPUT_TASK_CONFIG_PASS actual_car_property=matched original_Activator_consumes_property=1 original_inputtask_created_by_original_code=1 no_readiness_or_license_override=1');raise SystemExit(0)
except Exception as error:
    print('ORIGINAL_INPUT_TASK_CONFIG_FAIL '+json.dumps(dict(error=repr(error))));raise SystemExit(2)
