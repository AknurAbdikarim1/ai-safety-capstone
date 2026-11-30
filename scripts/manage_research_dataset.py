"""Package finalized runs or explicitly upload/verify them in the private dataset."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from artifact_storage.dataset import config_check, digest, encoded, prepare, private_revision, transfer, verify_package


def inside(path, parent):
    path = Path(path).resolve()
    if not path.is_relative_to(parent.resolve()) or path == parent.resolve():
        raise ValueError('Use a path below ' + str(parent))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'prepare', 'verify-package', 'upload', 'verify', 'prepare-pilot'])
    parser.add_argument('--config', type=Path, default=ROOT / 'configs/hf_dataset_storage.json')
    parser.add_argument('--run-dir', type=Path)
    parser.add_argument('--package-dir', type=Path)
    parser.add_argument('--allow-upload', action='store_true', help='Explicit opt-in; no experiment runs or automatic deletion')
    args = parser.parse_args()
    config = config_check(json.loads(args.config.read_text()))
    package = inside(args.package_dir, ROOT / 'work') if args.package_dir else None
    if args.action in ('prepare', 'prepare-pilot'):
        if not args.run_dir or package is None:
            parser.error('Preparation requires --run-dir and --package-dir')
        run = inside(args.run_dir, ROOT / 'results')
        if args.action == 'prepare-pilot':
            from api_eval.evidence import Evidence
            ev = Evidence(run)
            ev.put('raw/config.resolved.json', {'protocol': 'synthetic-storage-fixture-v1', 'task': {'target_errors': 0}})
            ev.put('raw/manifest.json', {'synthetic': True, 'purpose': 'Storage pipeline only; no model inference'})
            ev.put('raw/verification/storage_fixture.json', {'synthetic': True, 'message': 'Round-trip hash verification fixture.'})
            ev.finalize({'status': 'synthetic_fixture_complete', 'model_calls': 0})
        result = prepare(run, package, config)
        print(json.dumps({'run_id': result['run_id'], 'shards': len(result['shards']),
                          'packaged_files': len(result['files']), 'uploaded': False}))
        return
    if args.action == 'verify-package':
        if package is None:
            parser.error('--package-dir is required')
        result = verify_package(package, config)
        print(json.dumps({'run_id': result['run_id'], 'local_integrity_passed': True}))
        return
    if args.action in ('upload', 'verify') and package is None:
        parser.error('--package-dir is required')
    if args.action == 'upload' and not args.allow_upload:
        parser.error('Uploading requires explicit --allow-upload')
    # Read only the named token; do not execute .env or copy credentials to evidence.
    from dotenv import dotenv_values
    token = os.environ.get(config['token_env']) or dotenv_values(ROOT / '.env').get(config['token_env'])
    if not token or not token.startswith('hf_'):
        raise ValueError('Set HF_TOKEN in the ignored root .env or environment; never paste it in chat')
    from huggingface_hub import HfApi, hf_hub_download
    api = HfApi(endpoint='https://huggingface.co', token=token)
    revision = private_revision(api, config)
    if args.action == 'check':
        print(json.dumps({'repo_id': config['repo_id'], 'private': True, 'read_access_verified': True,
                          'revision': revision, 'write_access_verified': False}))
        return
    cache = ROOT / 'work/hf_download_cache'

    def download(name, pinned):
        return hf_hub_download(repo_id=config['repo_id'], filename=name, repo_type='dataset',
                               revision=pinned, token=token, endpoint='https://huggingface.co', cache_dir=cache)

    result = transfer(package, config, api, download, upload=args.action == 'upload')
    result['verified_utc'] = datetime.now(timezone.utc).isoformat()
    result['manifest_sha256'] = digest(package / 'manifest.json')
    receipt = package / ('receipt-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json')
    receipt.write_bytes(encoded(result))
    print(json.dumps(result))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Third-party error strings can contain request headers/URLs. Keep them out of logs.
        if isinstance(exc, ValueError):
            print('Storage check failed: ' + str(exc), file=sys.stderr)
        else:
            print('Storage operation failed: ' + type(exc).__name__ + '; no source data was deleted.', file=sys.stderr)
        raise SystemExit(1)
