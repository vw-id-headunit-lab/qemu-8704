import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('minimal_profile', ROOT / 'src/emu/offline_android_softpipe.py')
profile = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'original_8704_vm': SimpleNamespace(ROOT=ROOT)}):
    spec.loader.exec_module(profile)


class RuntimeProfileTests(unittest.TestCase):
    def test_metal_aarch64_has_no_unused_cpu_backend(self):
        self.assertEqual(profile.asset_names('aarch64', profile.METAL_PROFILE), {'libGLES_meb.so', 'mbforward.so'})

    def test_original_arm32_abi_kept(self):
        self.assertEqual(profile.asset_names('armv7', profile.METAL_PROFILE), profile.NAMES)

    def test_optional_cpu_profile_keeps_its_dependencies(self):
        self.assertEqual(profile.asset_names('aarch64', profile.PROFILE), profile.NAMES | {'libLLVM-15.so'})

    def test_bundle_matches_active_profile(self):
        manifest = json.loads((ROOT / 'config/runtime-assets.json').read_text())
        names = {row['path'] for row in manifest['files']}
        prefix = 'src/hvf_android/runtime/renderer/softpipe/'
        required = {prefix + arch + '/' + name for arch, _, _ in profile.LAYOUT for name in profile.asset_names(arch, profile.METAL_PROFILE)}
        self.assertEqual({name for name in names if name.startswith(prefix)}, required)
        self.assertFalse(any(name.endswith('.exe') for name in names))


if __name__ == '__main__':
    unittest.main()
