"""Offline storage safety, integrity and resume checks; no account or network."""
from pathlib import Path
import sys
import tempfile
import unittest
import json
import struct
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from api_eval.evidence import Evidence
from artifact_storage.dataset import config_check, digest, prepare, transfer, verify_package, validate_activation

CONFIG = {'repo_id': 'researcher/private-fixture', 'private': True, 'shard_bytes': 2 * 1024 * 1024}


class FakeHub:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.files = {}
        self.version = 0
        self.private = True
        self.uploads = 0
        self.fail_at = None

    def repo_info(self, *args, **kwargs):
        return SimpleNamespace(private=self.private, sha=str(self.version))

    def list_repo_files(self, *args, **kwargs):
        return list(self.files)

    def upload_file(self, path_or_fileobj, path_in_repo, parent_commit, **kwargs):
        self.uploads += 1
        if self.uploads == self.fail_at:
            raise OSError('simulated interruption')
        assert parent_commit == str(self.version)
        self.files[path_in_repo] = Path(path_or_fileobj).read_bytes()
        self.version += 1

    def download(self, name, revision):
        assert revision == str(self.version)
        target = self.folder / ('remote-' + name.replace('/', '_'))
        target.write_bytes(self.files[name])
        return target


class StorageTests(unittest.TestCase):
    def fixture(self, folder, secret=False, large=False):
        ev = Evidence(Path(folder) / 'fixture-run')
        ev.put('raw/config.resolved.json', {'protocol': 'synthetic-v1', 'task': {'target_errors': 0}})
        ev.put('raw/manifest.json', {'synthetic': True})
        if secret:
            ev.put('raw/verification/text.txt', b'hf_' + b'A' * 30)
        elif large:
            for n in range(3):
                ev.put(f'raw/verification/{n}.bin', b'z' * 700000)
        else:
            ev.put('raw/verification/text.txt', b'synthetic storage data')
        ev.finalize({'status': 'synthetic_complete'})
        return ev.root

    def test_package_hashes_allowlist_and_determinism(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self.fixture(tmp)
            (run / '.env').write_text('excluded')
            first = prepare(run, Path(tmp) / 'first', CONFIG)
            second = prepare(run, Path(tmp) / 'second', CONFIG)
            self.assertEqual(first, second)
            self.assertFalse(any(x['path'] == '.env' for x in first['files']))
            self.assertEqual(verify_package(Path(tmp) / 'first', CONFIG), first)

    def test_unfinalized_run_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, 'finalized'):
            prepare(tmp, Path(tmp).parent / 'never-written', CONFIG)

    def test_detected_credential_rejected_without_echoing_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self.fixture(tmp, secret=True)
            with self.assertRaisesRegex(ValueError, 'Possible credential') as raised:
                prepare(run, Path(tmp) / 'package', CONFIG)
            self.assertNotIn('hf_', str(raised.exception))

    def test_modified_raw_evidence_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self.fixture(tmp)
            (run / 'raw/verification/text.txt').write_text('modified')
            with self.assertRaisesRegex(ValueError, 'checksum'):
                prepare(run, Path(tmp) / 'package', CONFIG)

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self.fixture(tmp)
            (run / 'raw/verification/link').symlink_to(run / 'raw/verification/text.txt')
            with self.assertRaisesRegex(ValueError, 'Symlinks'):
                prepare(run, Path(tmp) / 'package', CONFIG)

    def test_corrupted_shard_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / 'package'
            manifest = prepare(self.fixture(tmp), package, CONFIG)
            (package / manifest['shards'][0]['path']).write_bytes(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'integrity'):
                verify_package(package, CONFIG)

    def test_public_dataset_rejected_before_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / 'package'
            prepare(self.fixture(tmp), package, CONFIG)
            hub = FakeHub(tmp)
            hub.private = False
            with self.assertRaisesRegex(ValueError, 'not private'):
                transfer(package, CONFIG, hub, hub.download, upload=True)
            self.assertEqual(hub.uploads, 0)

    def test_interrupted_upload_resumes_and_publishes_manifest_last(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / 'package'
            manifest = prepare(self.fixture(tmp, large=True), package, CONFIG)
            self.assertGreater(len(manifest['shards']), 1)
            hub = FakeHub(tmp)
            hub.fail_at = 2
            with self.assertRaises(OSError):
                transfer(package, CONFIG, hub, hub.download, upload=True)
            self.assertFalse(any(name.endswith('/manifest.json') for name in hub.files))
            hub.fail_at = None
            result = transfer(package, CONFIG, hub, hub.download, upload=True)
            self.assertTrue(result['remote_bytes_verified'])
            self.assertTrue(list(hub.files)[-1].endswith('/manifest.json'))
            count = hub.uploads
            transfer(package, CONFIG, hub, hub.download, upload=True)
            self.assertEqual(hub.uploads, count)
            transfer(package, CONFIG, hub, hub.download, upload=False)

    def test_existing_conflict_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / 'package'
            manifest = prepare(self.fixture(tmp), package, CONFIG)
            hub = FakeHub(tmp)
            remote = f"runs/{manifest['run_id']}/manifest.json"
            hub.files[remote] = b'other run'
            with self.assertRaisesRegex(ValueError, 'conflict'):
                transfer(package, CONFIG, hub, hub.download, upload=True)
            self.assertEqual(hub.uploads, 0)

    def test_private_destination_and_shard_budget_required(self):
        for config in ({**CONFIG, 'private': False}, {**CONFIG, 'repo_id': '../outside'},
                       {**CONFIG, 'shard_bytes': True}):
            with self.assertRaises(ValueError):
                config_check(config)

    def capture_fixture(self, folder, values=(1.0, 2.0)):
        p = Path(folder) / 'capture.safetensors'
        header = json.dumps({'hidden': {'dtype': 'F32', 'shape': [1, 1, 2], 'data_offsets': [0, 8]}}).encode()
        header += b' ' * (-len(header) % 8)
        p.write_bytes(struct.pack('<Q', len(header)) + header + struct.pack('<ff', *values))
        metadata = {'shape': [1, 1, 2], 'layers': [0], 'positions': [1], 'prompt_ids': [10],
                    'generated_ids': [11], 'capture_sha256': digest(p), 'dtype': 'bfloat16'}
        return p, metadata

    def test_activation_metadata_and_finite_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            p, metadata = self.capture_fixture(tmp)
            result = validate_activation(p, metadata)
            self.assertEqual(result['storage_dtype'], 'F32')
            self.assertTrue(result['finite'])
            with self.assertRaisesRegex(ValueError, 'shape'):
                validate_activation(p, {**metadata, 'shape': [2, 1, 2]})
            with self.assertRaisesRegex(ValueError, 'outside'):
                validate_activation(p, {**metadata, 'positions': [2]})

    def test_activation_nonfinite_value_rejected_even_with_valid_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            p, metadata = self.capture_fixture(tmp, (float('nan'), 2.0))
            with self.assertRaisesRegex(ValueError, 'Nonfinite'):
                validate_activation(p, metadata)

    def test_activation_hash_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p, metadata = self.capture_fixture(tmp)
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                validate_activation(p, {**metadata, 'capture_sha256': '0' * 64})

    def test_packaging_checks_each_capture_and_requires_token_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            p, metadata = self.capture_fixture(tmp)
            for companion in (True, False):
                ev = Evidence(Path(tmp) / ('run-with' if companion else 'run-without'))
                ev.put('raw/config.resolved.json', {'protocol': 'synthetic-v1', 'task': {'target_errors': 0}})
                ev.put('raw/calls/0001/attempt_01/activations.safetensors', p.read_bytes())
                if companion:
                    ev.put('raw/calls/0001/attempt_01/local_tokens.json', metadata)
                ev.finalize({'status': 'fixture'})
                if companion:
                    result = prepare(ev.root, Path(tmp) / 'valid-package', CONFIG)
                    self.assertEqual(len(result['activation_checks']), 1)
                else:
                    with self.assertRaisesRegex(ValueError, 'matching token'):
                        prepare(ev.root, Path(tmp) / 'invalid-package', CONFIG)


if __name__ == '__main__':
    unittest.main()
