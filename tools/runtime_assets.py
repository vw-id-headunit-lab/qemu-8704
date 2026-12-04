import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load_manifest(path):
    manifest = json.loads(Path(path).read_text(encoding='utf-8'))
    if manifest.get('schema_version') != 1:
        raise ValueError('Unsupported runtime asset manifest')
    names = set()
    for row in manifest['files']:
        name = row['path']
        parts = PurePosixPath(name)
        if not name or parts.is_absolute() or '..' in parts.parts or '\\' in name or str(parts) != name or name in names:
            raise ValueError('Invalid or duplicate asset path')
        if not isinstance(row['bytes'], int) or row['bytes'] < 0:
            raise ValueError('Invalid asset size')
        if len(row['sha256']) != 64 or any(c not in '0123456789abcdef' for c in row['sha256']):
            raise ValueError('Invalid asset digest')
        if not isinstance(row['mode'], int) or row['mode'] & ~0o777:
            raise ValueError('Invalid asset permissions')
        names.add(name)
    return manifest


def destination(root, name):
    root = Path(root).resolve()
    path = root / name
    if not path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError('Asset destination escapes checkout')
    return path


def verify_files(root, manifest):
    errors = []
    for row in manifest['files']:
        path = destination(root, row['path'])
        if not path.is_file():
            errors.append({'path': row['path'], 'kind': 'missing'})
        elif path.stat().st_size != row['bytes'] or sha256(path) != row['sha256']:
            errors.append({'path': row['path'], 'kind': 'hash-mismatch'})
    return errors


def verify_archive(archive, manifest):
    with zipfile.ZipFile(archive) as bundle:
        expected = {row['path'] for row in manifest['files']} | {'RUNTIME_ASSETS.json', 'RESTORE.txt'}
        names = bundle.namelist()
        if len(names) != len(set(names)) or set(names) != expected:
            raise ValueError('Archive inventory differs from manifest')
        if json.loads(bundle.read('RUNTIME_ASSETS.json')) != manifest:
            raise ValueError('Archive manifest differs from checkout')
        for row in manifest['files']:
            info = bundle.getinfo(row['path'])
            if info.file_size != row['bytes'] or (info.external_attr >> 16) & 0o777 != row['mode']:
                raise ValueError('Archive size or permissions differ: ' + row['path'])
            with bundle.open(info) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != row['sha256']:
                    raise ValueError('Archive hash differs: ' + row['path'])
    return {'files': len(manifest['files']), 'bytes': Path(archive).stat().st_size, 'sha256': sha256(archive)}


def pack(root, manifest, archive):
    archive = Path(archive).resolve()
    if archive.exists():
        return verify_archive(archive, manifest)
    errors = verify_files(root, manifest)
    if errors:
        raise ValueError('Source assets differ: ' + json.dumps(errors))
    archive.parent.mkdir(parents=True, exist_ok=True)
    partial = archive.with_name(archive.name + '.partial')
    owned = False
    try:
        with zipfile.ZipFile(partial, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=3, allowZip64=True) as bundle:
            owned = True
            for row in manifest['files']:
                info = zipfile.ZipInfo(row['path'])
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o100000 | row['mode']) << 16
                digest = hashlib.sha256()
                with destination(root, row['path']).open('rb') as source, bundle.open(info, 'w', force_zip64=True) as target:
                    while chunk := source.read(1024 * 1024):
                        target.write(chunk)
                        digest.update(chunk)
                if digest.hexdigest() != row['sha256']:
                    raise ValueError('Source changed while packing: ' + row['path'])
            bundle.writestr('RUNTIME_ASSETS.json', json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
            bundle.writestr('RESTORE.txt', 'From the matching Git checkout:\npython3 tools/runtime_assets.py restore /absolute/path/to/THIS.zip\npython3 tools/runtime_assets.py verify\n')
        result = verify_archive(partial, manifest)
        os.link(partial, archive)
        return result
    finally:
        if owned and partial.exists():
            partial.unlink()


def restore(root, manifest, archive):
    verify_archive(archive, manifest)
    for row in manifest['files']:
        path = destination(root, row['path'])
        if path.exists() and (not path.is_file() or path.stat().st_size != row['bytes'] or sha256(path) != row['sha256']):
            raise FileExistsError('Existing asset differs; left unchanged: ' + row['path'])
    restored = 0
    with zipfile.ZipFile(archive) as bundle:
        for row in manifest['files']:
            path = destination(root, row['path'])
            if path.exists():
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.asset-', delete=False) as target:
                    temporary = Path(target.name)
                    with bundle.open(row['path']) as source:
                        while chunk := source.read(1024 * 1024):
                            target.write(chunk)
                temporary.chmod(row['mode'])
                os.link(temporary, path)
                restored += 1
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
    errors = verify_files(root, manifest)
    if errors:
        raise ValueError('Restored asset verification failed: ' + json.dumps(errors))
    return {'restored': restored, 'verified': len(manifest['files'])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['pack', 'restore', 'verify'])
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--manifest', type=Path)
    args = parser.parse_args()
    try:
        manifest = load_manifest(args.manifest or args.root / 'config/runtime-assets.json')
        if args.action == 'verify':
            errors = verify_files(args.root, manifest)
            result = {'valid': not errors, 'files': len(manifest['files']), 'errors': errors}
            if args.archive:
                result['archive'] = verify_archive(args.archive, manifest)
            code = 2 if errors else 0
        else:
            if args.archive is None:
                raise ValueError('Archive path is required')
            result = (pack if args.action == 'pack' else restore)(args.root, manifest, args.archive)
            code = 0
        print(json.dumps(result, ensure_ascii=False))
        return code
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
