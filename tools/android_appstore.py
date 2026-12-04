import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
SDK = Path(os.environ.get('ANDROID_SDK_ROOT', Path.home() / 'Library/Android/sdk'))
INPUTS = ROOT / 'var/inputs/derived/android-appstore'
STATE = ROOT / 'var/android-appstore'
ADB = SDK / 'platform-tools/adb'
AVD = 'MEB_AppStore_Android11'
SERIAL = 'emulator-5554'
PACKAGE = 'com.mosi.mosc.appstore'
COMPONENT = PACKAGE + '/com.mosi.module_hu.ui.activity.HomepageActivity'
ORIGINAL_SHA = 'e9de3e9d2c51de133328395a3c210377c478db08fd916df8900b842ceaaa2a77'
APPMANAGER_SHA = '9dddd45378c3b8157f0cdfccc7d95deee5afd4b569440d55fd7873fe841dc357'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def adb(*args, check=True):
    command = [str(ADB), '-s', SERIAL, *map(str, args)]
    result = subprocess.run(command, capture_output=True, text=True)
    record = dict(command=command, stdout=result.stdout, stderr=result.stderr,
                  exit=result.returncode, unix=time.time())
    with (ROOT / '.local/progress-boundary/VERIFICATION.txt').open('a') as log:
        log.write('\nSTANDALONE_APPSTORE_LAUNCHER ' + json.dumps(record, ensure_ascii=False) + '\n')
    if check and result.returncode:
        raise RuntimeError(json.dumps(record, ensure_ascii=False))
    return result.stdout


def wait_for(predicate, label):
    limit = time.monotonic() + 180
    while not predicate():
        if time.monotonic() >= limit:
            raise RuntimeError(label + '尚未就绪；保留同一模拟器，未停止或重启')
        time.sleep(1)


def assets():
    mapping = {
        'framework-standalone.jar': '/system/framework/framework.jar',
        'framework-popup.jar': '/system/framework/framework-popup.jar',
        'android.car.jar': '/system/framework/android.car.jar',
        'lge_cnsapilib.jar': '/system/framework/lge_cnsapilib.jar',
        'com.cns.android.jar': '/system/framework/com.cns.android.jar',
        'cns_extapi.xml': '/system/etc/permissions/cns_extapi.xml',
        'rsiservice-privapp-permissions.xml': '/system/etc/permissions/rsiservice-privapp-permissions.xml',
        'init.zygote64.rc': '/system/etc/init/hw/init.zygote64.rc',
        'rsiservice-standalone.apk': '/system/priv-app/RsiService/RsiService.apk',
        'original-appmanager.apk': '/system/priv-app/AppManager/AppManager.apk',
        'appmanager-privapp-permissions.xml': '/system/etc/permissions/appmanager-privapp-permissions.xml',
        'androidappmanager.json': '/system/etc/rsi/conf/androidappmanager.json',
        'sdk_vendor_sepolicy.cil': '/vendor/etc/selinux/vendor_sepolicy.cil',
        'sdk_vendor_service_contexts': '/vendor/etc/selinux/vendor_service_contexts',
        'sdk_precompiled_sepolicy': '/vendor/etc/selinux/precompiled_sepolicy',
    }
    mapping.update({str(p.relative_to(INPUTS)): '/system/lib64/' + p.name
                    for p in sorted((INPUTS / 'lib64').glob('*.so'))})
    if len(mapping) != 65:
        raise RuntimeError('原RSI及AppManager依赖闭包与已核对50个库不符')
    return {INPUTS / local: remote for local, remote in mapping.items()}


def start():
    files = assets()
    for path in [ADB, SDK / 'emulator/emulator', INPUTS / 'original-appstore.apk', *files]:
        if not path.is_file():
            raise FileNotFoundError(path)
    if digest(INPUTS / 'original-appstore.apk') != ORIGINAL_SHA:
        raise RuntimeError('原厂应用商店APK哈希变化')
    if digest(INPUTS / 'original-appmanager.apk') != APPMANAGER_SHA:
        raise RuntimeError('原厂AppManager APK哈希变化')
    devices = subprocess.run([str(ADB), 'devices'], capture_output=True, text=True, check=True).stdout
    if SERIAL not in devices:
        command = [str(SDK / 'emulator/emulator'), '-avd', AVD, '-port', '5554',
                   '-accel', 'on', '-gpu', 'auto', '-memory', '2048', '-cores', '4',
                   '-skin', '1920x1080', '-no-snapshot', '-no-boot-anim', '-no-audio',
                   '-no-metrics', '-camera-back', 'none', '-writable-system']
        STATE.mkdir(parents=True, exist_ok=True)
        with (STATE / 'emulator.log').open('ab') as log:
            process = subprocess.Popen(command, stdout=log, stderr=log, start_new_session=True)
        (STATE / 'runtime.json').write_text(json.dumps(dict(pid=process.pid, serial=SERIAL,
            avd=AVD, command=command, log=str(STATE / 'emulator.log'), unix=time.time()), indent=2))
    adb('wait-for-device')
    if adb('emu', 'avd', 'name').splitlines()[0] != AVD:
        raise RuntimeError('5554端口不是本项目独立AVD，保持其状态')
    remote = adb('shell', 'sha256sum', *files.values(), check=False)
    hashes = {line.split()[-1]: line.split()[0] for line in remote.splitlines() if len(line.split()) == 2}
    changed = {local: destination for local, destination in files.items()
               if hashes.get(destination) != digest(local)}
    if changed:
        adb('root')
        adb('wait-for-device')
        adb('shell', 'stop')
        mounted = adb('remount')
        if 'reboot' in mounted.lower() and 'remount succeeded' not in mounted.lower():
            adb('reboot')
            adb('wait-for-device')
            adb('root')
            adb('wait-for-device')
            adb('shell', 'stop')
            adb('remount')
        for local, destination in changed.items():
            adb('shell', 'mkdir', '-p', str(Path(destination).parent))
            adb('push', local, destination)
            adb('shell', 'chmod', '644', destination)
            adb('shell', 'restorecon', destination)
        verified = adb('shell', 'sha256sum', *changed.values())
        for local, destination in changed.items():
            if digest(local) + '  ' + destination not in verified:
                raise RuntimeError('部署后哈希不一致：' + destination)
        adb('reboot')
        adb('wait-for-device')
    adb('shell', 'setprop', 'debug.hwui.drawing_enabled', '1')
    wait_for(lambda: 'package:' in adb('shell', 'pm', 'path', 'android', check=False), '原生PackageManager')
    wait_for(lambda: adb('shell', 'getprop', 'sys.boot_completed').strip() == '1', '实际开机完成')
    location = adb('shell', 'pm', 'path', PACKAGE).strip()
    installed = adb('shell', 'sha256sum', location.removeprefix('package:'), check=False) if location else ''
    if not installed.startswith(ORIGINAL_SHA):
        result = adb('install', '-r', INPUTS / 'original-appstore.apk')
        if 'Success' not in result:
            raise RuntimeError(result)
    adb('shell', 'am', 'startservice', '--user', '0', '-n', 'com.neusoft.rsiservice/.service.RsiService')
    wait_for(lambda: ': found' in adb('shell', 'service', 'check', 'appToken_service'), '原RSI Binder服务')
    wait_for(lambda: ': found' in adb('shell', 'service', 'check', 'cns_hmi_service'), '原厂HMI Binder服务')
    wait_for(lambda: ': found' in adb('shell', 'service', 'check', 'LGE_AppManager'), '原厂原生AppManager服务')
    output = adb('shell', 'am', 'start', '--user', '0', '-W', '-n', COMPONENT)
    print(output, end='')
    print('独立窗口：' + AVD + '；原APK SHA256=' + ORIGINAL_SHA)
    print(adb('shell', 'dumpsys', 'activity', 'activities').split('mResumedActivity:')[-1].splitlines()[0])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', nargs='?', choices=['start', 'status', 'stop'], default='start')
    action = parser.parse_args().action
    if action == 'start':
        start()
    elif action == 'status':
        print(adb('shell', 'service', 'check', 'appToken_service'), end='')
        print('\n'.join(x for x in adb('shell', 'dumpsys', 'activity', 'activities').splitlines() if 'mResumedActivity:' in x))
    else:
        if adb('emu', 'avd', 'name').splitlines()[0] != AVD:
            raise RuntimeError('AVD不匹配，未停止')
        print(adb('emu', 'kill'), end='')
