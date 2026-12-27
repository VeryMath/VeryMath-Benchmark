from __future__ import annotations

import hashlib
from importlib.metadata import version
import os
from pathlib import Path
import platform
import time

from .suite import digest


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class MLXEngine:
    def __init__(self, directory: Path, model_id: str, revision: str):
        from mlx import core as mx
        from mlx_lm import load, stream_generate
        from mlx_lm.sample_utils import make_sampler

        directory = directory.resolve(strict=True)
        files = {p.name:file_digest(p) for p in sorted(directory.iterdir())
                 if p.is_file() and p.suffix in {".safetensors", ".json", ".txt", ".jinja", ".model"}}
        if not any(name.endswith(".safetensors") for name in files) or "config.json" not in files:
            raise ValueError("Expected a local MLX model and tokenizer")
        self.mx = mx
        self.model, self.tokenizer = load(str(directory), trust_remote_code=False)
        self.stream = stream_generate
        self.sampler = make_sampler(temp=0.0)
        self.identity = {"backend":"mlx", "model":model_id, "revision":revision,
                         "model_files":files, "device":str(mx.default_device()),
                         "runtime":{p:version(p) for p in ("mlx", "mlx-lm", "transformers", "tokenizers")},
                         "platform":platform.system()+"-"+platform.machine(),
                         "python":platform.python_version(), "temperature":0}

    def encode(self, messages):
        text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        return self.tokenizer.encode(text, add_special_tokens=False)

    def complete(self, messages, max_tokens):
        tokens = self.encode(messages)
        start = time.monotonic()
        pieces = []
        last = None
        for part in self.stream(self.model, self.tokenizer, tokens, max_tokens=max_tokens, sampler=self.sampler,
                                prefill_step_size=512):
            pieces.append(part.text)
            last = part
        if last is None or not last.finish_reason:
            raise RuntimeError("Missing final inference response")
        self.mx.synchronize()
        elapsed = time.monotonic()-start
        return {"text":"".join(pieces), "elapsed":round(elapsed, 6), "input_tokens":last.prompt_tokens,
                "output_tokens":last.generation_tokens, "finish":last.finish_reason,
                "token_ids_sha256":digest(tokens)}


class HTTPEngine:
    def __init__(self, base_url, model_id, revision, timeout):
        import httpx
        from urllib.parse import urlsplit

        parsed = urlsplit(base_url)
        if (parsed.scheme not in {"http","https"} or parsed.username or parsed.password
                or not parsed.hostname or parsed.query or parsed.fragment):
            raise ValueError("Specify a clean OpenAI-compatible base URL without credentials")
        if parsed.scheme != "https" and parsed.hostname not in {"localhost","127.0.0.1","::1"}:
            raise ValueError("Use TLS for remote endpoints")
        key = os.environ.get("VMBENCH_API_KEY")
        self.client = httpx.Client(base_url=base_url.rstrip("/") + "/", timeout=timeout,
                                   headers={"Authorization":f"Bearer {key}"} if key else {})
        self.identity = {"backend":"chat-completions", "model":model_id, "revision":revision,
                         "endpoint_id":digest(base_url.rstrip("/")), "temperature":0,
                         "runtime":{"httpx":version("httpx")}}

    def complete(self, messages, max_tokens):
        start = time.monotonic()
        response = self.client.post("chat/completions", json={
            "model":self.identity["model"], "messages":messages, "max_tokens":max_tokens,
            "temperature":0,"stream":False})
        response.raise_for_status()
        item = response.json()
        choice, = item["choices"]
        content = choice["message"]["content"]
        if not isinstance(content, str):
            raise ValueError("Expected assistant text")
        return {"text":content,"elapsed":round(time.monotonic()-start,6),
                "input_tokens":item["usage"]["prompt_tokens"], "output_tokens":item["usage"]["completion_tokens"],
                "finish":choice["finish_reason"], "reported_model":item["model"]}
