"""The one LLM client: an open-weight model behind an OpenAI-compatible server.

On the Mac that is Ollama (`ollama serve`, default http://localhost:11434) with Qwen3-VL-8B; on a GPU host, vLLM.
Set LLM_ENDPOINT, LLM_MODEL and (if the server needs one) LLM_API_KEY to point elsewhere. A JSON Schema, when given,
forces the answer's shape, so the judge never gets broken or cut-off JSON back.
"""

import base64
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from nonsensical_studio.config import LLM_ENDPOINT, LLM_MODEL


def model() -> str:
    return os.environ.get("LLM_MODEL", LLM_MODEL)


def ask_json(
    prompt: str,
    images: list[Path] | tuple[Path, ...] = (),
    kind: str = "",
    schema: dict[str, Any] | None = None,
    timeout: int = 900,
) -> Any:
    """One request; the images are attached in order ("attached image 1", "2", ...). Traced (adapters/llm/trace.py)."""
    from nonsensical_studio.adapters.llm.trace import traced

    files = list(images)
    return traced(kind, f"llm:{model()}", prompt, files, lambda: _ask(prompt, files, timeout, schema))


def chat_payload(name: str, prompt: str, images: list[bytes], schema: dict[str, Any] | None) -> dict[str, Any]:
    """An OpenAI-style chat request: the images first, then the prompt; a schema forces the JSON shape."""
    content: list[dict[str, Any]] = [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(b).decode()}}
        for b in images
    ]
    content.append({"type": "text", "text": prompt})
    payload: dict[str, Any] = {
        "model": name,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.0,
        "max_tokens": 3000,
    }
    if schema is not None:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": schema, "strict": True},
        }
    return payload


def _ask(prompt: str, images: list[Path], timeout: int, schema: dict[str, Any] | None) -> Any:
    payload = chat_payload(model(), prompt, [p.read_bytes() for p in images], schema)
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("LLM_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    url = os.environ.get("LLM_ENDPOINT", LLM_ENDPOINT).rstrip("/") + "/v1/chat/completions"
    req = urllib.request.Request(url, json.dumps(payload).encode(), headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = json.load(r)["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:  # the server answered with an error (unknown model, bad request)
        raise RuntimeError(f"LLM server {url} refused the request ({e.code}): {e.read()[:300]!r}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"no LLM server at {url} ({e}); start it with `ollama serve`") from e
    match = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
    if not match:
        raise ValueError(f"no JSON in the model's answer: {text[:300]}")
    return loads_lenient(match.group(1))


def loads_lenient(raw: str) -> Any:
    """Qwen sometimes drops the comma between two fields (Stubby, 2026-12-14: the still-judge eval crashed on
    'Expecting , delimiter'). Add missing commas between a value and the next key, then parse."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return json.loads(re.sub(r'(["\d\]}]|true|false|null)\s*\n(\s*")', r"\1,\n\2", raw))
