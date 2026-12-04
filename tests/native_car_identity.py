from pathlib import Path
import importlib.util,json,tempfile,sys

root=Path(sys.argv[1]).resolve();manifest=Path(sys.argv[2]).resolve()


def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


try:
    host=module(root/'src/hvf_bench/src/hmi_bench/car_configuration.py','identity_host')
    vin=host.vehicle_identity(manifest)
    fixture=json.loads(host.vehicle_identity_fixture(manifest));assert len(fixture)==1 and fixture[0]['vehicleIdentificationNumber']==vin.decode('ascii')
    guest=module(root/'src/hvf_bench/guest/car-identity.py','identity_guest')
    with tempfile.TemporaryDirectory(prefix='meb-identity-contract-')as temporary:
        base=Path(temporary);seed=base/'seed';seed.write_bytes(vin);mock=base/'vehicleData.json'
        original=[dict(id='test-fixture',name='original',steering='left')];mock.write_text(json.dumps(original))
        result=guest.stage(seed,base/'account',mock,ownership=False)
        assert result['imported']and result['official_vin_bytes']==17
        target=base/'account/cfg/official_vin';assert target.read_bytes()==vin and target.stat().st_mode&0o777==0o600
        rows=json.loads(mock.read_text());assert rows[0].pop('vehicleIdentificationNumber')==vin.decode('ascii')and rows==original
        assert not(base/'account/cfg/vin').exists()
        assert guest.stage(base/'absent',base/'other',mock,ownership=False)==dict(imported=False)
        invalid=json.loads(manifest.read_text());invalid['files'][0]['sha256']='0'*64;bad=base/'invalid.json';bad.write_text(json.dumps(invalid))
        try:host.vehicle_identity(bad)
        except ValueError:pass
        else:raise AssertionError('Changed source hash accepted')
    archive=(root/'src/hvf_bench/src/hmi_bench/archive.py').read_text();setup=(root/'src/hvf_bench/guest/platform-setup.sh').read_text()
    assert "members['bench-official-vin']"in archive and "0o100600"in archive
    assert setup.index('car-identity.py /tmp/bench-official-vin')<setup.index('exec /lge/app_ro/bin/rsi-mockup')
    assert "echo 'vehicleinformation:car'"in setup and "fixtures['vehicleinformation/vehicleData.json']"in archive
    print('ORIGINAL_CAR_IDENTITY_PASS source_manifest_and_RSI_match=1 bytes=17 mode=0600 existing_fields_preserved=1 no_fake_vin_or_hashedvin=1 missing_seed_unchanged=1 changed_hash_rejected=1');raise SystemExit(0)
except Exception as error:
    print('ORIGINAL_CAR_IDENTITY_FAIL '+json.dumps(dict(error=repr(error))));raise SystemExit(2)
