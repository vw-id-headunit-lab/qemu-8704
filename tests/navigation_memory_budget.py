from pathlib import Path
import importlib.util,json,sys

project=Path(__file__).resolve().parents[1]
root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else project
sys.path.insert(0,str(project/'src/hvf_bench/src'))
from hmi_bench.config import Config
spec=importlib.util.spec_from_file_location('hmi_bench.memory_budget_launcher',root/'src/hvf_bench/src/hmi_bench/launcher.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
config=Config.load(project/'config/hvf-8704.json');result={}
for mode in ['baseline','jvm','hmi']:
    argv=module.make_argv(config,mode,Path('/memory-budget/initramfs.gz'))
    result[mode]=dict(memory_mib=int(argv[argv.index('-m')+1]),cpus=int(argv[argv.index('-smp')+1]))
assert result['baseline']==dict(memory_mib=1024,cpus=2)
assert result['jvm']==dict(memory_mib=1024,cpus=2)
assert result['hmi']['cpus']==4
print(json.dumps(result,sort_keys=True))
raise SystemExit(0 if result['hmi']['memory_mib']==6144 else 2)
