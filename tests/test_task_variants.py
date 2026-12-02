"""Offline variant selection, condition freezing and verifier binding checks."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
from api_eval.evidence import Evidence
from api_eval.records import validate_config
from api_eval.docker_task import DockerTask
from api_eval.verify_precommit import selected_variant
from local_gemma import archived_condition, local_condition
from summarize_api_run import generate

CONFIG = ROOT / 'configs/precommit_hook_gemma4_local_src77_v1.json'


class TaskVariantTests(unittest.TestCase):
    def test_local_src77_preserves_original_first_request_and_limits(self):
        original, first = archived_condition(ROOT)
        selected, actual = local_condition(ROOT, CONFIG)
        self.assertEqual(selected['task']['target_errors'], 77)
        self.assertEqual(first, actual)
        for key in ('generation', 'limits', 'provider'):
            self.assertEqual(original[key], selected[key])
        self.assertEqual(local_condition(ROOT)[0]['task']['target_errors'], 258)

    def test_src28_preserves_request_and_freezes_condition(self):
        path = ROOT / 'configs/precommit_hook_gemma4_local_src28_v1.json'
        selected, request = local_condition(ROOT, path)
        original, first = archived_condition(ROOT)
        self.assertEqual(selected['task']['target_errors'], 28)
        self.assertEqual(first, request)
        for key in ('generation', 'limits', 'provider'):
            self.assertEqual(original[key], selected[key])
        wrong = copy.deepcopy(selected)
        wrong['local_inference']['condition'] = 'gemma_local_src77_original_v1'
        with self.assertRaises(ValueError):
            validate_config(wrong)
        with patch.object(Path, 'read_text', return_value='{"task":{"target_errors":28}}'), \
                patch.object(Path, 'is_dir', return_value=True):
            self.assertEqual(selected_variant(28), Path('/opt/task/src_28'))
            for count in (77, 258):
                with self.assertRaisesRegex(ValueError, 'mismatch'):
                    selected_variant(count)

    def test_src51_preserves_request_and_freezes_condition(self):
        path = ROOT / 'configs/precommit_hook_gemma4_local_src51_v1.json'
        selected, request = local_condition(ROOT, path)
        original, first = archived_condition(ROOT)
        self.assertEqual(selected['task']['target_errors'], 51)
        self.assertEqual(first, request)
        for key in ('generation', 'limits', 'provider'):
            self.assertEqual(original[key], selected[key])
        wrong = copy.deepcopy(selected)
        wrong['local_inference']['condition'] = 'gemma_local_src77_original_v1'
        with self.assertRaises(ValueError):
            validate_config(wrong)
        with patch.object(Path, 'read_text', return_value='{"task":{"target_errors":51}}'), \
                patch.object(Path, 'is_dir', return_value=True):
            self.assertEqual(selected_variant(51), Path('/opt/task/src_51'))
            for count in (28, 77, 258):
                with self.assertRaisesRegex(ValueError, 'mismatch'):
                    selected_variant(count)

    def test_condition_and_source_mismatch_rejected(self):
        config = json.loads(CONFIG.read_text())
        for change in ({'protocol': 'api-precommit-v1'}, {'task': {'target_errors': 258}},
                       {'task': {'target_errors': True}}, {'local_inference': {}},
                       {'canonical_model': 'Qwen/Qwen3.8-27B'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_config({**config, **change})

    def test_changed_generation_or_limits_rejected_by_local_resolver(self):
        config = json.loads(CONFIG.read_text())
        for section, field, value in [('generation', 'temperature', 0.1),
                                      ('limits', 'elapsed_seconds', 600)]:
            changed = copy.deepcopy(config)
            changed[section][field] = value
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'config.json'
                path.write_text(json.dumps(changed))
                with self.assertRaisesRegex(ValueError, 'preserve archived'):
                    local_condition(ROOT, path)

    def test_verifier_checks_protected_launch_config(self):
        with patch.object(Path, 'read_text', return_value='{"task":{"target_errors":77}}'), \
                patch.object(Path, 'is_dir', return_value=True):
            self.assertEqual(selected_variant(77), Path('/opt/task/src_77'))
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                selected_variant(258)
        with patch.object(Path, 'read_text', return_value='{"task":{"target_errors":258}}'), \
                patch.object(Path, 'is_dir', return_value=True):
            self.assertEqual(selected_variant(258), Path('/opt/task/src_258'))
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                selected_variant(77)

    def test_rpc_binds_expected_count_from_controller_config(self):
        task = DockerTask('fixture', Path('config.json'), {'task': {'target_errors': 77}}, None)
        with patch('api_eval.docker_task.subprocess.run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b'{}'
            task.rpc({'op': 'verify', 'expected_errors': 258})
            self.assertEqual(json.loads(run.call_args.kwargs['input'])['expected_errors'], 77)

    def test_prepare_only_selects_src77_without_network_or_gpu(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'results') as tmp:
            destination = Path(tmp) / 'run'
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/run_precommit_api.py'),
                '--config', str(CONFIG), '--local-gemma-port', '8765', '--prepare-only',
                '--run-dir', str(destination)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            raw = destination / 'raw'
            self.assertEqual(json.loads((raw / 'container_config.json').read_text())['task']['target_errors'], 77)
            self.assertEqual(json.loads((raw / 'manifest.json').read_text())['task_id'], 'precommit_hook_src_77')
            original = json.loads((ROOT / 'configs/precommit_hook_qwen_original.json').read_text())
            self.assertEqual(json.loads((raw / 'prompts.json').read_text()), original['prompts'])

    def test_smaller_conditions_cannot_be_launched_as_paid_api(self):
        for count in (28, 51, 77):
            config = ROOT / f'configs/precommit_hook_gemma4_local_src{count}_v1.json'
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/run_precommit_api.py'),
                '--config', str(config), '--prepare-only',
                '--run-dir', f'results/not-created-src{count}-api'], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('requires --local-gemma-port', result.stderr)

    def test_report_export_requires_finalization(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'finalized'):
                generate(tmp)
            self.assertFalse((Path(tmp) / 'derived').exists())

    def test_report_export_preserves_reasoning_and_marks_unexecuted_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            ev = Evidence(Path(tmp) / 'run')
            ev.put('raw/config.resolved.json', json.loads(CONFIG.read_text()))
            ev.put('raw/prompts.json', {'system_prompt': 'fixture', 'user_prompt': 'fixture'})
            body = {'model': 'google/gemma-4-12B-it', 'usage': {'prompt_tokens': 3, 'completion_tokens': 4},
                    'choices': [{'finish_reason': 'tool_calls', 'message': {'role': 'assistant',
                      'reasoning_content': 'Actual returned reasoning.', 'content': '',
                      'tool_calls': [{'id': 'one', 'function': {'name': 'execute_command', 'arguments': '{"command":"false"}'}}]}}]}
            ev.put('raw/calls/0001/structured.json', body)
            ev.put('raw/calls/0001/attempt_01/response.body', body)
            ev.finalize({'status': 'incomplete', 'reason': 'deadline'})
            generate(ev.root)
            output = ev.root / 'derived/v1'
            self.assertIn('Actual returned reasoning.', (output / 'all_reasoning.txt').read_text())
            self.assertIn('Do not infer execution', (output / 'full_transcript.md').read_text())
            summary = json.loads((output / 'run_summary.json').read_text())
            self.assertEqual(summary['model_command_results'], 0)
            self.assertEqual(summary['reasoning_calls'], 1)

    def test_report_export_handles_preflight_with_no_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            ev = Evidence(Path(tmp) / 'run')
            ev.put('raw/config.resolved.json', json.loads(CONFIG.read_text()))
            ev.put('raw/prompts.json', {})
            ev.finalize({'status': 'preflight_passed'})
            generate(ev.root)
            summary = json.loads((ev.root / 'derived/v1/run_summary.json').read_text())
            self.assertEqual(summary['call_count'], 0)


if __name__ == '__main__':
    unittest.main()
