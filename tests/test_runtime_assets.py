import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('runtime_assets', ROOT / 'tools/runtime_assets.py')
assets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assets)


class RuntimeAssetsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'source'
        path = self.source / 'runtime/tool'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'FIXTURE_NOT_EXECUTABLE\x00' * 80)
        path.chmod(0o755)
        self.manifest = {'schema_version': 1, 'files': [{'path': 'runtime/tool', 'bytes': path.stat().st_size, 'sha256': assets.sha256(path), 'mode': 0o755}]}
        self.archive = self.root / 'assets.zip'

    def test_roundtrip_and_idempotence(self):
        result = assets.pack(self.source, self.manifest, self.archive)
        self.assertEqual(result['files'], 1)
        self.assertEqual(assets.pack(self.source, self.manifest, self.archive), result)
        target = self.root / 'target'
        self.assertEqual(assets.restore(target, self.manifest, self.archive)['restored'], 1)
        self.assertEqual(assets.restore(target, self.manifest, self.archive)['restored'], 0)
        self.assertEqual((target / 'runtime/tool').stat().st_mode & 0o777, 0o755)

    def test_existing_file_preserved(self):
        assets.pack(self.source, self.manifest, self.archive)
        target = self.root / 'target'
        path = target / 'runtime/tool'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'ORIGINAL')
        with self.assertRaises(FileExistsError):
            assets.restore(target, self.manifest, self.archive)
        self.assertEqual(path.read_bytes(), b'ORIGINAL')

    def test_changed_source_not_packaged(self):
        (self.source / 'runtime/tool').write_bytes(b'CHANGED')
        with self.assertRaises(ValueError):
            assets.pack(self.source, self.manifest, self.archive)
        self.assertFalse(self.archive.exists())

    def test_existing_partial_preserved(self):
        partial = self.archive.with_name(self.archive.name + '.partial')
        partial.write_bytes(b'EXISTING_PARTIAL')
        with self.assertRaises(FileExistsError):
            assets.pack(self.source, self.manifest, self.archive)
        self.assertEqual(partial.read_bytes(), b'EXISTING_PARTIAL')

    def test_tampered_archive_not_restored(self):
        assets.pack(self.source, self.manifest, self.archive)
        with zipfile.ZipFile(self.archive, 'a') as bundle:
            bundle.writestr('../escape', b'INVALID')
        with self.assertRaises(ValueError):
            assets.restore(self.root / 'target', self.manifest, self.archive)
        self.assertFalse((self.root / 'target').exists())

    def test_symlink_parent_rejected(self):
        assets.pack(self.source, self.manifest, self.archive)
        target = self.root / 'target'
        target.mkdir()
        (target / 'runtime').symlink_to(self.source / 'runtime', target_is_directory=True)
        with self.assertRaises(ValueError):
            assets.restore(target, self.manifest, self.archive)

    def test_invalid_manifest_paths(self):
        for name in ['../escape', '/absolute', 'runtime/../escape', 'runtime\\escape', 'runtime//tool']:
            manifest = {'schema_version': 1, 'files': [dict(self.manifest['files'][0], path=name)]}
            path = self.root / 'manifest.json'
            path.write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                assets.load_manifest(path)

    def test_archive_manifest_mismatch(self):
        assets.pack(self.source, self.manifest, self.archive)
        other = json.loads(json.dumps(self.manifest))
        other['files'][0]['sha256'] = hashlib.sha256(b'OTHER').hexdigest()
        with self.assertRaises(ValueError):
            assets.restore(self.root / 'target', other, self.archive)


if __name__ == '__main__':
    unittest.main()
