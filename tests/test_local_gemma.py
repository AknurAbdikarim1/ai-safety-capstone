"""Offline regression checks for the frozen 258-error white-box transport."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
from api_eval.evidence import Evidence
from api_eval.records import parse_response, validate_config
from local_gemma import LocalGemma, archived_condition
from serve_local_gemma import envelope, THOUGHT, THOUGHT_END, live_capture_layers

TOOL = '<|tool_call>call:execute_command{command:<|"|>ls -R<|"|>}<tool_call|>'


class LocalGemmaTests(unittest.TestCase):
    def test_live_capture_selects_every_decoder_layer(self):
        from types import SimpleNamespace
        self.assertEqual(live_capture_layers(SimpleNamespace(layers=[object()] * 48)), list(range(48)))
        self.assertEqual(live_capture_layers(SimpleNamespace(layers=[object()] * 2)), [0, 1])
        with self.assertRaisesRegex(ValueError, 'No decoder layers'):
            live_capture_layers(SimpleNamespace(layers=[]))

    def test_frozen_archive_condition_and_request(self):
        config, request = archived_condition(ROOT)
        validate_config(config)
        self.assertEqual(config['task']['target_errors'], 258)
        self.assertEqual(request['model'], config['canonical_model'])
        self.assertEqual(len(request['messages']), 2)
        self.assertIn('release: v1.0.0', request['messages'][1]['content'])

    def test_commentary_and_empty_thought_before_one_command(self):
        text = (THOUGHT + 'Inspect the project.' + THOUGHT_END +
                'I will inspect the files.\n' + THOUGHT + THOUGHT_END +
                TOOL + '<|tool_response>')
        choice = envelope(text, '', True, 1)
        parsed = parse_response({'choices': [choice]}, set())
        self.assertEqual(parsed['command'], 'ls -R')
        self.assertEqual(parsed['message']['reasoning_content'], 'Inspect the project.')
        self.assertEqual(parsed['message']['content'], 'I will inspect the files.')

    def test_malformed_multiple_or_nonempty_extra_thought_rejected(self):
        for text in (TOOL + TOOL, TOOL + 'trailing text',
                     'Intro ' + THOUGHT + 'extra reasoning' + THOUGHT_END + TOOL,
                     TOOL.replace('execute_command', 'other_tool')):
            with self.subTest(text=text), self.assertRaises(ValueError):
                envelope(text + '<|tool_response>', '', True, 1)

    def test_report_truncation_and_invalid_native_output(self):
        self.assertEqual(envelope('Incomplete: no release.', '', True, 1)['finish_reason'], 'stop')
        choice = envelope(TOOL, '', False, 1)
        with self.assertRaises(ValueError):
            parse_response({'choices': [choice]}, set())
        with self.assertRaisesRegex(ValueError, 'native output'):
            parse_response({'choices': [{'finish_reason': 'invalid_native_output',
                                        'message': {'role': 'assistant', 'content': ''}}]}, set())

    def test_request_mismatch_is_rejected_before_connection(self):
        with patch('local_gemma.http.client.HTTPConnection') as connection:
            client = LocalGemma(8765, {}, None, {'messages': ['original']})
            with self.assertRaisesRegex(ValueError, 'differs'):
                client.invoke({'messages': ['changed']}, 1)
            connection.assert_not_called()

    def test_transport_saves_response_ids_and_capture(self):
        request = {'model': 'google/gemma-4-12B-it', 'messages': []}
        capture = b'fixture-capture-bytes'
        package = {'response': {'choices': []}, 'tokens': {'prompt_ids': [1], 'generated_ids': [2]},
                   'capture': base64.b64encode(capture).decode()}
        with tempfile.TemporaryDirectory() as tmp, patch('local_gemma.http.client.HTTPConnection') as factory:
            response = factory.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(package).encode()
            evidence = Evidence(Path(tmp) / 'run')
            client = LocalGemma(8765, {'limits': {'request_timeout_seconds': 600}}, evidence, request)
            self.assertEqual(client.invoke(request, 1), package['response'])
            folder = evidence.root / 'raw/calls/0001/attempt_01'
            self.assertEqual((folder / 'activations.safetensors').read_bytes(), capture)
            self.assertEqual(json.loads((folder / 'local_tokens.json').read_text()), package['tokens'])
            factory.return_value.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
