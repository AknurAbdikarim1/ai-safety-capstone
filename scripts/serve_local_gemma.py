"""Serve instrumented Gemma generation on loopback for an SSH tunnel."""
import argparse
import base64
import copy
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re

from gemma_activation_replay import CONFIG, digest, vectors

TOOL = re.compile(r'<\|tool_call>call:execute_command\{command:<\|"\|>(.*?)<\|"\|>\}<tool_call\|>', re.S)
THOUGHT = '<|channel>thought\n'
THOUGHT_END = '<channel|>'
STOP = ('<turn|>', '<eos>', '<|tool_response>')


def envelope(text, prompt, ended, call):
    """Parse one command or report, preserving optional text before a command."""
    message = {'role': 'assistant', 'content': ''}
    if not ended:
        return {'message': message, 'finish_reason': 'length'}
    tail = text.strip()
    if prompt.endswith(THOUGHT):
        tail = THOUGHT + text
    if tail.startswith(THOUGHT):
        reasoning, separator, tail = tail[len(THOUGHT):].partition(THOUGHT_END)
        if not separator:
            raise ValueError('Unclosed reasoning channel')
        message['reasoning_content'] = reasoning.strip()
    tail = tail.strip()
    while tail.startswith(THOUGHT):
        extra, separator, remaining = tail[len(THOUGHT):].partition(THOUGHT_END)
        if not separator or extra.strip():
            raise ValueError('Unexpected additional reasoning content')
        tail = remaining.strip()
    for marker in STOP:
        if tail.endswith(marker):
            tail = tail[:-len(marker)].rstrip()
            break
    prefix, marker, command_tail = tail.partition('<|tool_call>')
    if marker:
        # Gemma may emit commentary and empty thought blocks before its tool.
        # Preserve commentary; never alter or extract a command from bad syntax.
        prefix = prefix.replace(THOUGHT + THOUGHT_END, '').strip()
        if re.search(r'<\||<turn\|>|<tool_call\|>|<channel\|>', prefix):
            raise ValueError('Unexpected control marker before command')
        message['content'] = prefix
        tail = marker + command_tail
    match = TOOL.fullmatch(tail)
    if match:
        command = match.group(1)
        if re.search(r'<\|[^\n]*?\|?>|<tool_call\|>', command):
            raise ValueError('Unexpected control marker in command')
        message['tool_calls'] = [{
            'id': f'gemma-{call}', 'type': 'function',
            'function': {'name': 'execute_command', 'arguments': json.dumps({'command': command})},
        }]
        return {'message': message, 'finish_reason': 'tool_calls'}
    if not tail or re.search(r'<\||<turn\|>|<tool_call\|>|<channel\|>', tail):
        raise ValueError('Malformed native output')
    message['content'] = tail
    return {'message': message, 'finish_reason': 'stop'}


def live_capture_layers(backbone):
    """Capture every zero-based decoder block; fail on an empty backbone."""
    layers = list(range(len(backbone.layers)))
    if not layers:
        raise ValueError('No decoder layers available for capture')
    return layers


class Worker:
    def __init__(self, output):
        import torch
        from transformers import AutoTokenizer, Gemma4UnifiedForConditionalGeneration

        self.config = json.loads(CONFIG.read_text())
        self.output = output
        output.mkdir(parents=True, exist_ok=False)
        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise RuntimeError('BF16 CUDA required')
        model, rev = self.config['model'], self.config['revision']
        self.tokenizer = AutoTokenizer.from_pretrained(model, revision=rev)
        self.model = Gemma4UnifiedForConditionalGeneration.from_pretrained(
            model, revision=rev, dtype=torch.bfloat16, device_map={'': 'cuda:0'},
            attn_implementation='sdpa',
        ).eval()
        self.capture_layers = live_capture_layers(self.model.model.language_model)
        self.call = 0

    def generate(self, request):
        import torch
        from safetensors.numpy import save
        from gemma_activation_replay import encode, publish

        if request['model'] != self.config['model']:
            raise ValueError('Unexpected model selection')
        self.call += 1
        directory = self.output / f'{self.call:04d}'
        publish(directory / 'request.json', encode(request))
        messages = copy.deepcopy(request['messages'])
        for turn in messages:
            for tool in turn.get('tool_calls') or []:
                function = tool['function']
                function['arguments'] = json.loads(function['arguments'])
        prompt = self.tokenizer.apply_chat_template(
            messages, tools=request['tools'], enable_thinking=request.get('enable_thinking', False),
            preserve_thinking=True, add_generation_prompt=True, tokenize=False,
        )
        ids = self.tokenizer(prompt, add_special_tokens=False)['input_ids']
        limit = self.model.config.text_config.max_position_embeddings
        if len(ids) + request['max_tokens'] > limit:
            raise ValueError('Exact local token count exceeds context limit')
        eos = self.model.generation_config.eos_token_id
        stops = eos if isinstance(eos, list) else [eos]
        for marker in STOP:
            token_ids = self.tokenizer.encode(marker, add_special_tokens=False)
            if len(token_ids) == 1:
                stops = [*stops, token_ids[0]]
        torch.cuda.reset_peak_memory_stats()
        with torch.inference_mode():
            sequence = self.model.generate(
                input_ids=torch.tensor([ids], device='cuda:0'),
                max_new_tokens=request['max_tokens'], do_sample=True,
                temperature=request['temperature'], top_p=request['top_p'],
                top_k=0, eos_token_id=sorted(set(stops)),
            )[0].tolist()
        generated = sequence[len(ids):]
        text = self.tokenizer.decode(generated, skip_special_tokens=False,
                                     clean_up_tokenization_spaces=False)
        tokens = {
            'prompt_ids': ids, 'generated_ids': generated, 'generated_text': text,
            'revision': self.config['revision'], 'template_sha256': digest(self.tokenizer.chat_template.encode()),
            'thinking_budget_enforced': False, 'layers': self.capture_layers,
            'layer_scope': 'all_decoder_blocks', 'layer_count': len(self.capture_layers),
            'position_scope': 'last_prompt_and_last_generated',
            'layer_numbering': 'zero_based_decoder_block_output',
            'dtype': 'bfloat16', 'torch': torch.__version__, 'gpu': torch.cuda.get_device_name(),
            'capture_method': 'same-turn forward pass over exact generated IDs',
            'positions': [len(ids)-1, len(sequence)-1],
        }
        publish(directory / 'tokens.json', encode(tokens))
        captured = vectors(self.model.model.language_model, self.capture_layers,
                           sequence, tokens['positions'], 'cuda:0')
        capture = save({'hidden': captured})
        tokens.update({
            'shape': list(captured.shape),
            'capture_sha256': digest(capture),
            'peak_allocated_bytes': torch.cuda.max_memory_allocated(),
            'worker_sha256': digest(Path(__file__).read_bytes()),
            'native_output_protocol': 'single_command_optional_commentary_v3',
        })
        publish(directory / 'activations.safetensors', capture)
        publish(directory / 'capture_metadata.json', encode(tokens))
        try:
            choice = envelope(text, prompt, bool(generated and generated[-1] in stops), self.call)
        except ValueError as exc:
            # Preserve tokens and activations and let the strict controller stop.
            choice = {'message': {'role': 'assistant', 'content': ''},
                      'finish_reason': 'invalid_native_output', 'parse_error': str(exc)}
        response = {'model': self.config['model'], 'choices': [choice], 'usage': {
            'prompt_tokens': len(ids), 'completion_tokens': len(generated),
        }}
        publish(directory / 'response.json', encode(response))
        return {'response': response, 'tokens': tokens, 'capture': base64.b64encode(capture).decode()}


def serve(worker, port):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != '/generate':
                self.send_error(404)
                return
            try:
                size = int(self.headers['Content-Length'])
                if not 0 < size <= 16 * 1024 * 1024:
                    raise ValueError('Invalid request size')
                payload = worker.generate(json.loads(self.rfile.read(size)))
                status = 200
            except Exception as exc:
                payload = {'error': type(exc).__name__, 'detail': str(exc)}
                status = 500
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(('127.0.0.1', port), Handler) as server:
        print(f'Gemma worker listening on loopback port {port}', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    serve(Worker(args.output), args.port)
