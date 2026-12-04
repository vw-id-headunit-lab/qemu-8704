from pathlib import Path
import hashlib,json,os,re,sys


def stage(source, account=Path('/data/lge/account'), mock=Path('/tmp/bench-full-mockup/vehicleinformation/vehicleData.json'), ownership=True):
    source=Path(source)
    if not source.is_file():
        return dict(imported=False)
    vin=source.read_bytes()
    if re.fullmatch(rb'[A-HJ-NPR-Z0-9]{17}',vin) is None:
        raise ValueError('Original identity seed is not an exact VIN')
    account=Path(account);mock=Path(mock);target=account/'cfg/official_vin'
    if any(p.is_symlink()for p in [account,account/'cfg',target,mock]):
        raise ValueError('Original identity target must not be a symlink')
    if target.exists()and target.read_bytes()!=vin:
        raise ValueError('Refusing to replace a different original vehicle identity')
    rows=json.loads(mock.read_bytes())
    if not isinstance(rows,list)or len(rows)!=1 or not isinstance(rows[0],dict):
        raise ValueError('Original vehicleinformation fixture differs')
    previous=rows[0].get('vehicleIdentificationNumber')
    if previous and previous!=vin.decode('ascii'):
        raise ValueError('Existing vehicleinformation identifies another car')
    rows[0]['vehicleIdentificationNumber']=vin.decode('ascii')
    for directory in [account,account/'cfg']:
        directory.mkdir(mode=0o755,parents=True,exist_ok=True)
        if ownership:os.chown(str(directory),2005,100)
    temporary=target.with_name('official_vin.next-'+str(os.getpid()))
    with temporary.open('xb')as stream:stream.write(vin)
    temporary.chmod(0o600)
    if ownership:os.chown(str(temporary),2005,100)
    temporary.replace(target)
    mock.write_text(json.dumps(rows,ensure_ascii=False)+'\n')
    return dict(imported=True,official_vin_bytes=17,official_vin_sha256=hashlib.sha256(vin).hexdigest(),vehicleinformation_identity=True)


if __name__=='__main__':
    print('ORIGINAL_CAR_IDENTITY_STAGED '+json.dumps(stage(sys.argv[1])))
