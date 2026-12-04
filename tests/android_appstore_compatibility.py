import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
TARGET = Path(sys.argv[1]).resolve()
SDK = Path.home() / 'Library/Android/sdk'
JDK = PROJECT / '.local/deps/openjdk-17.0.21.1/bin'
INPUTS = TARGET / 'var/inputs/derived/android-appstore'
CLASSPATH = os.pathsep.join(str(p) for p in (SDK / 'cmdline-tools/latest/lib').rglob('*.jar'))
SOURCE = PROJECT / 'src/emu/android-appstore'
ORIGINAL = PROJECT / 'var/inputs/derived/android-appstore/original-appstore.apk'
assert hashlib.sha256(ORIGINAL.read_bytes()).hexdigest() == 'e9de3e9d2c51de133328395a3c210377c478db08fd916df8900b842ceaaa2a77'

with tempfile.TemporaryDirectory(prefix='meb-appstore-same-input-') as directory:
    classes = Path(directory)
    command = [str(JDK / 'javac'), '--release', '8', '-cp', CLASSPATH, '-d', str(classes),
               str(SOURCE / 'StandaloneRsiProfile.java'), str(SOURCE / 'PopupApiPatch.java')]
    compiled = subprocess.run(command, capture_output=True, text=True)
    if compiled.returncode:
        print(compiled.stdout, end='')
        print(compiled.stderr, file=sys.stderr, end='')
        raise SystemExit(compiled.returncode)
    results = []
    for tool, name in [('StandaloneRsiProfile', 'rsiservice-standalone.apk'),
                       ('PopupApiPatch', 'framework-standalone.jar')]:
        result = subprocess.run([str(JDK / 'java'), '-cp', str(classes) + os.pathsep + CLASSPATH,
                                 tool, 'check', str(INPUTS / name)], capture_output=True, text=True)
        print(json.dumps(dict(check=tool, stdout=result.stdout, stderr=result.stderr,
                              exit=result.returncode), ensure_ascii=False))
        results.append(result.returncode == 0)
    rc = (INPUTS / 'init.zygote64.rc').read_text()
    coherent = ('setprop dalvik.vm.boot-image /apex/com.android.art/javalib/boot.art' in rc
                and 'setprop debug.hwui.drawing_enabled 1' in rc
                and '/system/framework/framework-popup.jar' in rc)
    print('COHERENT_BOOT_AND_DRAWING=' + str(coherent))
    appmanager = INPUTS / 'original-appmanager.apk'
    provider = appmanager.is_file() and hashlib.sha256(appmanager.read_bytes()).hexdigest() == '9dddd45378c3b8157f0cdfccc7d95deee5afd4b569440d55fd7873fe841dc357'
    provider = provider and all((INPUTS / 'lib64' / name).is_file() for name in ['libappmgr-jni.so', 'libappmgr.so', 'libutil.so'])
    contexts = INPUTS / 'sdk_vendor_service_contexts'
    provider = provider and all(name + ' u:object_r:meb_rsi_service:s0' in contexts.read_text() for name in ['cns_hmi_service', 'LGE_AppManager'])
    provider = provider and (INPUTS / 'androidappmanager.json').is_file()
    print('ORIGINAL_HMI_PROVIDER_DEPENDENCIES=' + str(provider))
    print('ORIGINAL_APPSTORE_UNCHANGED=true')
    raise SystemExit(0 if all(results) and coherent and provider else 2)
