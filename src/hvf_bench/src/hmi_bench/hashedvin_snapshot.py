from pathlib import Path
import hashlib,json,re,uuid


def snapshot(path):
    source=Path(path)
    if source.is_symlink():raise ValueError('Hashedvin capture is a symlink')
    root=source.parents[2]
    name=source.relative_to(root).as_posix()
    if not name.startswith('rsi/baseline/')or source.suffix!='.json':raise ValueError('Expected an original RSI baseline capture')
    entries=[json.loads(line)for line in(root/'manifest.jsonl').read_text().splitlines()if line.strip()]
    entries=[entry for entry in entries if entry.get('path')==name]
    raw=source.read_bytes()
    if len(entries)!=1 or entries[0].get('bytes')!=len(raw)or entries[0].get('sha256')!=hashlib.sha256(raw).hexdigest():raise ValueError('Original hashedvin capture does not match manifest')
    capture=json.loads(raw);rows=capture.get('data')
    if capture.get('status')!='ok'or not isinstance(rows,list)or len(rows)!=1:raise ValueError('Expected one original hashedvin record')
    row=rows[0]
    if not isinstance(row,dict)or not isinstance(row.get('MD5HashedVin'),str)or not re.fullmatch('[0-9a-fA-F]{32}',row['MD5HashedVin']):raise ValueError('Original hashedvin field differs')
    identity=row.get('id')
    if not isinstance(identity,str)or str(uuid.UUID(identity))!=identity:raise ValueError('Original hashedvin element ID differs')
    if row.get('name')!=''or row.get('uri')!='/hashedvin/hashedvin/'+identity:raise ValueError('Original hashedvin resource URI differs')
    return (json.dumps([{key:row[key]for key in ['MD5HashedVin','id','name','uri']}],separators=(',',':'))+'\n').encode('utf8')

def headunit(path):
    snapshot(path)
    from .car_configuration import vehicle_identity
    source=Path(path);row=json.loads(source.read_bytes())['data'][0]
    vin=vehicle_identity(source.parents[2]/'identity-import.json')
    fid=row.get('fid')
    if not isinstance(fid,str) or re.fullmatch('[A-Za-z0-9._ -]{23}',fid) is None:
        raise ValueError('Original captured FID differs')
    if row.get('vin')!=vin.decode('ascii') or hashlib.md5(vin).hexdigest()!=row['MD5HashedVin'].lower():
        raise ValueError('Original headunit and account VIN exports differ')
    return (json.dumps(dict(fid=fid,vin=vin.decode('ascii'),capture_sha256=hashlib.sha256(source.read_bytes()).hexdigest()),separators=(',',':'))+'\n').encode('ascii')
