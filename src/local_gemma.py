"""Transport for a Gemma worker reached through an SSH loopback tunnel."""
import base64
import http.client
from pathlib import Path
from zipfile import ZipFile

from api_eval.records import decode, encode, validate_config, LOCAL_VARIANTS

BASELINE = 'gemma4_12b_api_258_paced_010/raw'


def archived_condition(root: Path):
    with ZipFile(root / 'results/gemma4_api_evidence_20261106.zip') as archive:
        return (
            decode(archive.read(f'{BASELINE}/config.resolved.json')),
            decode(archive.read(f'{BASELINE}/calls/0001/attempt_01/request.body.json')),
        )


def local_condition(root: Path, config_path=None):
    """Resolve original or versioned smaller source while freezing prompt/request and rollout settings."""
    baseline, first_request = archived_condition(root)
    if config_path is None:
        return baseline, first_request
    selected = validate_config(decode(Path(config_path).read_bytes()))
    if selected['protocol'] not in LOCAL_VARIANTS:
        raise ValueError('Explicit local config must select the versioned 28/51/77-error condition')
    for key in ('canonical_model', 'provider', 'generation', 'limits', 'stream', 'automatic_retries'):
        if selected[key] != baseline[key]:
            raise ValueError('Local smaller-source condition must preserve archived setting: ' + key)
    if selected['billing']['input_per_million'] != 0 or selected['billing']['output_per_million'] != 0:
        raise ValueError('Local smaller-source condition must not claim API token charges')
    return selected, first_request


class LocalGemma:
    def __init__(self, port, config, evidence, first_request=None):
        self.port = port
        self.config = config
        self.evidence = evidence
        self.first_request = first_request

    def invoke(self, request, number):
        if number == 1 and self.first_request is not None and request != self.first_request:
            raise ValueError('Full-task first request differs from the archived Gemma request')
        prefix = f'raw/calls/{number:04d}/attempt_01'
        self.evidence.put(prefix + '/request.body.json', request)
        connection = http.client.HTTPConnection(
            '127.0.0.1', self.port, timeout=self.config['limits']['request_timeout_seconds']
        )
        try:
            connection.request('POST', '/generate', encode(request), {'Content-Type': 'application/json'})
            response = connection.getresponse()
            raw = response.read(32 * 1024 * 1024 + 1)
            if len(raw) > 32 * 1024 * 1024:
                raise RuntimeError('Worker response exceeded evidence capture limit')
            self.evidence.put(prefix + '/worker.body.json', raw)
            if response.status != 200:
                raise RuntimeError(f'Gemma worker returned HTTP {response.status}')
            package = decode(raw)
            body = package['response']
            self.evidence.put(prefix + '/response.body', body)
            self.evidence.put(prefix + '/local_tokens.json', package['tokens'])
            self.evidence.put(prefix + '/activations.safetensors',
                              base64.b64decode(package['capture'], validate=True))
            return body
        finally:
            connection.close()
