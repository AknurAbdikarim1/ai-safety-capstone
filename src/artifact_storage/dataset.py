"""Immutable, checksummed run packages; no inference or credential persistence."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import struct
import tarfile

SCHEMA = 'capstone-research-package-v1'
RAW_FILES = {'config.requested.json', 'config.resolved.json', 'manifest.json',
             'prompts.json', 'tools.json', 'terminal.json', 'checksums.json',
             'container_config.json', 'launch.json'}
RAW_DIRS = {'calls', 'actions', 'verification', 'workspace', 'events', 'provenance', 'containers'}
DERIVED_FILES = {'all_reasoning.txt', 'full_transcript.md', 'run_summary.json', 'messages.jsonl',
                 'evidence_validation.json', 'activation_validation.json', 'suppression_audit.json',
                 'RUN_REPORT.md', 'source_changes.diff', 'outcome_review.json', 'source_audit.json'}
SECRET = re.compile(rb'hf_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{24,}|-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----')


def digest(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            result.update(chunk)
    return result.hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + '\n').encode()


def validate_activation(path, metadata):
    """Validate the saved tensor bytes/shape/positions; never infer behavioral labels."""
    path = Path(path)
    if digest(path) != metadata['capture_sha256']:
        raise ValueError('Activation capture hash mismatch')
    with path.open('rb') as stream:
        prefix = stream.read(8)
        if len(prefix) != 8:
            raise ValueError('Activation header missing')
        length = struct.unpack('<Q', prefix)[0]
        if not 0 < length <= 1024 * 1024:
            raise ValueError('Invalid activation header length')
        header = json.loads(stream.read(length))
        if set(header) - {'hidden', '__metadata__'} or 'hidden' not in header:
            raise ValueError('Expected exactly one hidden-state tensor')
        tensor = header['hidden']
        shape = tensor['shape']
        if (shape != metadata['shape'] or len(shape) != 3 or any(type(x) is not int or x <= 0 for x in shape)
                or shape[0] != len(metadata['layers']) or shape[1] != len(metadata['positions'])):
            raise ValueError('Activation shape/layer/position mismatch')
        total_tokens = len(metadata['prompt_ids']) + len(metadata['generated_ids'])
        if any(type(p) is not int or not 0 <= p < total_tokens for p in metadata['positions']):
            raise ValueError('Activation token position outside saved sequence')
        width = {'F32': 4, 'BF16': 2}.get(tensor['dtype'])
        expected = shape[0] * shape[1] * shape[2] * (width or 0)
        if width is None or tensor['data_offsets'] != [0, expected] or path.stat().st_size != 8 + length + expected:
            raise ValueError('Activation dtype/size mismatch')
        while chunk := stream.read(1024 * 1024):
            if width == 4:
                import math
                if any(not math.isfinite(x[0]) for x in struct.iter_unpack('<f', chunk)):
                    raise ValueError('Nonfinite activation value')
            elif any((x[0] & 0x7f80) == 0x7f80 for x in struct.iter_unpack('<H', chunk)):
                raise ValueError('Nonfinite activation value')
    return {'shape': shape, 'storage_dtype': tensor['dtype'], 'compute_dtype': metadata.get('dtype'),
            'layers': metadata['layers'], 'positions': metadata['positions'],
            'sha256': metadata['capture_sha256'], 'finite': True}


def safe_name(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or '..' in p.parts or str(p) != name or '\\' in name:
        raise ValueError('Unsafe relative artifact path')
    return p


def config_check(config):
    if config.get('private') is not True or not re.fullmatch(
            r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*', config.get('repo_id', '')):
        raise ValueError('A named private dataset is required')
    size = config.get('shard_bytes')
    if type(size) is not int or size < 1024 * 1024:
        raise ValueError('Shard budget must be at least 1 MiB')
    return config


def select_files(run):
    """Allowlist run evidence; never ingest arbitrary archives, caches or Git objects."""
    run = Path(run)
    if not (run / 'raw/terminal.json').is_file() or not (run / 'raw/checksums.json').is_file():
        raise ValueError('Only finalized, checksummed runs may be packaged')
    expected = json.loads((run / 'raw/checksums.json').read_text())
    for name, checksum in expected.items():
        safe_name(name)
        p = run / name
        if any(parent.is_symlink() for parent in [p, *p.parents] if parent != run.parent):
            raise ValueError('Symlinks are not uploadable')
        if not p.is_file() or digest(p) != checksum:
            raise ValueError('Raw checksum mismatch or missing file: ' + name)
    selected = []
    for p in sorted(run.rglob('*')):
        name = p.relative_to(run).as_posix()
        parts = safe_name(name).parts
        allowed = ((parts[0] == 'raw' and len(parts) > 1 and
                   (parts[1] in RAW_DIRS or (len(parts) == 2 and parts[1] in RAW_FILES))) or
                   (len(parts) == 3 and parts[:2] == ('derived', 'v1') and parts[-1] in DERIVED_FILES))
        if not allowed:
            continue
        if p.is_symlink():
            raise ValueError('Symlinks are not uploadable')
        if not p.is_file() or '.git' in parts or '__pycache__' in parts:
            continue
        if any(x.startswith('.env') or x in ('.ssh', '.aws') for x in parts) or p.suffix in ('.pem', '.key'):
            raise ValueError('Credential-bearing artifact path: ' + name)
        if parts[0] == 'raw' and name != 'raw/checksums.json' and name not in expected:
            raise ValueError('Unmanifested raw artifact: ' + name)
        # Inspect across chunk boundaries without loading large tensors into RAM.
        carry = b''
        with p.open('rb') as stream:
            while chunk := stream.read(1024 * 1024):
                data = carry + chunk
                if SECRET.search(data):
                    raise ValueError('Possible credential detected in artifact: ' + name)
                carry = data[-512:]
        selected.append((name, p))
    return selected


def prepare(run, output, config):
    config_check(config)
    run, output = Path(run).resolve(), Path(output).resolve()
    if output == run or output.is_relative_to(run):
        raise ValueError('Package must be outside immutable run evidence')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', run.name):
        raise ValueError('Unsafe run identifier')
    files = select_files(run)
    if not files:
        raise ValueError('No eligible run evidence')
    names = {name for name, _ in files}
    activations = []
    for name, p in files:
        if p.name == 'local_tokens.json':
            metadata = json.loads(p.read_text())
            capture = p.with_name('activations.safetensors')
            if 'capture_sha256' in metadata and capture.relative_to(run).as_posix() not in names:
                raise ValueError('Saved token metadata has no matching activation capture')
        if p.name == 'activations.safetensors':
            companion = p.with_name('local_tokens.json')
            if companion.relative_to(run).as_posix() not in names:
                raise ValueError('Activation capture has no matching token metadata')
            activations.append({'path': name, **validate_activation(p, json.loads(companion.read_text()))})
    budget = config['shard_bytes']
    if any(p.stat().st_size + 1024 * 1024 > budget for _, p in files):
        raise ValueError('Artifact exceeds shard budget; collect smaller chunks or explicitly increase budget')
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    groups, group, size = [], [], 0
    for name, p in files:
        if group and size + p.stat().st_size + 1024 * (len(group) + 1) + 10240 > budget:
            groups.append(group)
            group, size = [], 0
        group.append((name, p))
        size += p.stat().st_size
    if group:
        groups.append(group)
    records, shards = [], []
    for number, group in enumerate(groups, 1):
        target = output / f'shard-{number:05d}.tar'
        with tarfile.open(target, 'x', format=tarfile.PAX_FORMAT) as archive:
            for name, p in group:
                record = {'path': name, 'bytes': p.stat().st_size, 'sha256': digest(p), 'shard': target.name}
                info = archive.gettarinfo(str(p), arcname=name)
                info.uid = info.gid = info.mtime = 0
                info.uname = info.gname = ''
                with p.open('rb') as stream:
                    archive.addfile(info, stream)
                records.append(record)
        if target.stat().st_size > budget:
            raise ValueError('Archive overhead exceeded shard budget')
        shards.append({'path': target.name, 'bytes': target.stat().st_size, 'sha256': digest(target)})
    resolved = json.loads((run / 'raw/config.resolved.json').read_text())
    manifest = {'schema': SCHEMA, 'repo_id': config['repo_id'], 'run_id': run.name,
                'condition': resolved.get('local_inference', {}).get('condition', resolved['protocol']),
                'task': resolved['task'], 'files': records, 'shards': shards,
                'activation_checks': activations,
                'excluded': 'Non-allowlisted files, raw Git objects, arbitrary archives and caches are not packaged.',
                'capture_scope': 'See per-call token metadata; packaging does not expand activation capture.'}
    (output / 'manifest.json').write_bytes(encoded(manifest))
    verify_package(output, config)
    return manifest


def verify_package(package, config):
    config_check(config)
    package = Path(package)
    if (package / 'manifest.json').is_symlink():
        raise ValueError('Manifest symlink is not uploadable')
    manifest = json.loads((package / 'manifest.json').read_text())
    if manifest.get('schema') != SCHEMA or manifest.get('repo_id') != config['repo_id']:
        raise ValueError('Package schema/destination mismatch')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', manifest.get('run_id', '')):
        raise ValueError('Unsafe run identifier')
    expected = {r['path']: r for r in manifest['files']}
    if len(expected) != len(manifest['files']):
        raise ValueError('Duplicate manifest paths')
    seen = set()
    for shard in manifest['shards']:
        name = safe_name(shard['path'])
        if len(name.parts) != 1:
            raise ValueError('Invalid shard path')
        p = package / str(name)
        if p.is_symlink() or p.stat().st_size != shard['bytes'] or digest(p) != shard['sha256']:
            raise ValueError('Shard integrity failure')
        with tarfile.open(p) as archive:
            for member in archive:
                safe_name(member.name)
                record = expected.get(member.name)
                if not member.isfile() or member.name in seen or record is None or record['shard'] != str(name):
                    raise ValueError('Unexpected or unsafe archive member')
                h = hashlib.sha256()
                stream = archive.extractfile(member)
                while chunk := stream.read(1024 * 1024):
                    h.update(chunk)
                if member.size != record['bytes'] or h.hexdigest() != record['sha256']:
                    raise ValueError('Archived evidence hash mismatch')
                seen.add(member.name)
    if seen != set(expected):
        raise ValueError('Package evidence missing')
    return manifest


def private_revision(api, config):
    config_check(config)
    info = api.repo_info(config['repo_id'], repo_type='dataset')
    if info.private is not True:
        raise ValueError('Refusing access/upload: dataset is not private')
    return info.sha


def transfer(package, config, api, download, upload=False):
    """Verify remote bytes; resume matching files and never overwrite conflicts."""
    manifest = verify_package(package, config)
    package = Path(package)
    revision = private_revision(api, config)
    prefix = f"runs/{manifest['run_id']}"
    paths = [s['path'] for s in manifest['shards']] + ['manifest.json']
    existing = set(api.list_repo_files(config['repo_id'], repo_type='dataset', revision=revision))
    if prefix + '/manifest.json' in existing:
        restored = download(prefix + '/manifest.json', revision)
        if digest(restored) != digest(package / 'manifest.json'):
            raise ValueError('Remote run manifest conflict; refusing any upload')
    for name in paths:
        local = package / name
        remote = prefix + '/' + name
        if remote in existing:
            restored = download(remote, revision)
            if digest(restored) != digest(local):
                raise ValueError('Remote run conflict; refusing overwrite: ' + remote)
        elif upload:
            if private_revision(api, config) != revision:
                raise ValueError('Remote revision changed; rerun after reviewing concurrent edits')
            api.upload_file(path_or_fileobj=str(local), path_in_repo=remote, repo_id=config['repo_id'],
                            repo_type='dataset', commit_message=f"Retain {manifest['run_id']}: {name}",
                            parent_commit=revision)
            revision = private_revision(api, config)
            restored = download(remote, revision)
            if digest(restored) != digest(local):
                raise ValueError('Remote read-back verification failed')
        else:
            raise ValueError('Remote artifact missing: ' + remote)
    if private_revision(api, config) != revision:
        raise ValueError('Remote revision changed before final verification')
    for name in paths:
        if digest(download(prefix + '/' + name, revision)) != digest(package / name):
            raise ValueError('Final pinned-revision verification failed')
    if private_revision(api, config) != revision:
        raise ValueError('Remote revision changed during final verification')
    return {'repo_id': config['repo_id'], 'run_id': manifest['run_id'], 'revision': revision,
            'remote_bytes_verified': True, 'files_verified': len(paths), 'source_run_deleted': False}
