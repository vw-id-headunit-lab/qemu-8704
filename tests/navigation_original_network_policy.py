from pathlib import Path
import hashlib,subprocess,sys
r=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 source=r/'src/hvf_bench/guest/hmi-init.sh';text=source.read_text();assert "policy=/mnt/agl/etc/sysctl.d/sai.conf"in text
 assert '1db79010f84584fcf78865eb89de0ea20c38ebbf6fd76fa23a429a5b0133206f\\ *)'in text
 assert '$BB sysctl -p "$policy"'in text
 assert text.index('ORIGINAL_NETWORK_POLICY_READY')<text.index('if [ -f /platform-setup ]')<text.index('$BB sh /navigation-setup')
 assert 'net.ipv4.ip_local_reserved_ports ='not in text and'net.ipv6.ip_nonlocal_bind ='not in text
 result=subprocess.run(['/bin/sh','-n',source],capture_output=True,text=True);assert result.returncode==0,result.stderr
 print('ORIGINAL_NETWORK_POLICY_SOURCE_PASS stock_sai_conf=1 before_services=1 original_file_unmodified=1')
except Exception as e:print(repr(e));raise SystemExit(2)
