from pathlib import Path
import argparse,hashlib,json,os,shutil,subprocess

ROOT=Path(__file__).resolve().parents[3]

def main():
    parser=argparse.ArgumentParser(description='Build the opt-in local KIPC ABI transport and original-library probe')
    parser.add_argument('--zig',default=str(ROOT/'.local/deps/zig-aarch64-macos-0.15.2/zig'))
    parser.add_argument('--output-dir',type=Path,default=ROOT/'.local/build/kipc-transport')
    args=parser.parse_args();output=args.output_dir.resolve();output.mkdir(parents=True,exist_ok=True)
    compiler=shutil.which(args.zig)
    if compiler is None:parser.error('Zig executable not found: '+args.zig)
    env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.local/cache/zig-global'),ZIG_LOCAL_CACHE_DIR=str(ROOT/'.local/cache/zig-local'))
    base=[compiler,'cc','-target','aarch64-linux-gnu.2.27','-O2','-g0','-mno-outline-atomics','-Wall','-Wextra','-Werror'];records=[]
    for extra,source,name in [(['-shared','-fPIC','-pthread'],'src/hvf_bench/native/kipc-transport.c','libkipc-transport.so'),(['-ldl'],'tests/native_kipc_probe.c','kipc-native-probe')]:
        command=base+extra+[str(ROOT/source),'-o',str(output/name)];p=subprocess.run(command,env=env,capture_output=True,text=True,timeout=90);records.append(dict(command=command,stdout=p.stdout,stderr=p.stderr,exit_status=p.returncode))
        (output/'build.json').write_text(json.dumps(dict(commands=records),indent=2)+'\n')
        if p.returncode:raise SystemExit(p.returncode)
        raw=(output/name).read_bytes()
        if raw[:4]!=b'\x7fELF' or int.from_bytes(raw[18:20],'little')!=183:raise ValueError('Expected AArch64 ELF: '+name)
    shutil.copyfile(ROOT/'src/hvf_bench/guest/kipc-broker.py',output/'kipc-broker.py')
    shutil.copyfile(ROOT/'tests/native_kipc_transport.py',output/'native_kipc_transport.py')
    files={p.name:dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in output.iterdir()if p.name!='build.json' and p.is_file()}
    (output/'build.json').write_text(json.dumps(dict(commands=records,files=files),indent=2)+'\n');print(output)

if __name__=='__main__':main()
