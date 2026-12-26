"""The one LLM client: an open-weight model on a local or hosted server.

On the Mac that is Ollama (`ollama serve`, default http://localhost:11434) with Qwen3-VL-8B, through its own
/api/chat: only that API takes a context size, and Ollama's default of 4,096 tokens cut the judge's answer off
mid-JSON (the prompt alone is about 3,700). On a GPU host it is vLLM's OpenAI-compatible API: set LLM_API=openai,
LLM_ENDPOINT, LLM_MODEL and (if the server needs one) LLM_API_KEY. A JSON Schema, when given, forces the answer's
shape.
"""

import base64
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from nonsensical_studio.config import LLM_API, LLM_CONTEXT, LLM_ENDPOINT, LLM_MODEL
from nonsensical_studio.domain.llm.judge_schema import salvage_issues

MAX_ANSWER = 3000  # tokens


def model() -> str:
    return os.environ.get("LLM_MODEL", LLM_MODEL)


def ask_json(
    prompt: str,
    images: list[Path] | tuple[Path, ...] = (),
    kind: str = "",
    schema: dict[str, Any] | None = None,
    timeout: int = 900,
    answer_tokens: int = MAX_ANSWER,
) -> Any:
    """One request; the images are attached in order ("attached image 1", "2", ...). Traced (adapters/llm/trace.py)."""
    from nonsensical_studio.adapters.llm.trace import traced

    files = list(images)
    return traced(kind, f"llm:{model()}", prompt, files, lambda: _ask(prompt, files, timeout, schema, answer_tokens))


def chat_payload(
    name: str, prompt: str, images: list[bytes], schema: dict[str, Any] | None, answer_tokens: int = MAX_ANSWER
) -> dict[str, Any]:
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
        "max_tokens": answer_tokens,
    }
    if schema is not None:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": schema, "strict": True},
        }
    return payload


def ollama_payload(
    name: str, prompt: str, images: list[bytes], schema: dict[str, Any] | None, answer_tokens: int = MAX_ANSWER
) -> dict[str, Any]:
    """Ollama's own chat request: a context big enough for prompt + answer, no hidden reasoning, schema as format."""
    message: dict[str, Any] = {"role": "user", "content": prompt}
    if images:
        message["images"] = [base64.b64encode(b).decode() for b in images]
    payload: dict[str, Any] = {
        "model": name,
        "messages": [message],
        "stream": False,
        "think": False,
        "keep_alive": os.environ.get("LLM_KEEP_ALIVE", "5m"),  # "0" unloads after the answer (animate needs the memory)
        "options": {"temperature": 0.0, "num_ctx": int(os.environ.get("LLM_CONTEXT", LLM_CONTEXT)),
                    "num_predict": answer_tokens},
    }  # fmt: skip
    if schema is not None:
        payload["format"] = schema
    return payload


def _ask(prompt: str, images: list[Path], timeout: int, schema: dict[str, Any] | None, answer_tokens: int) -> Any:
    files = [p.read_bytes() for p in images]
    base = os.environ.get("LLM_ENDPOINT", LLM_ENDPOINT).rstrip("/")
    ollama = os.environ.get("LLM_API", LLM_API) == "ollama"
    payload = (ollama_payload if ollama else chat_payload)(model(), prompt, files, schema, answer_tokens)
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("LLM_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    url = base + ("/api/chat" if ollama else "/v1/chat/completions")
    req = urllib.request.Request(url, json.dumps(payload).encode(), headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.load(r)
        text = body["message"]["content"] if ollama else body["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:  # the server answered with an error (unknown model, bad request)
        raise RuntimeError(f"LLM server {url} refused the request ({e.code}): {e.read()[:300]!r}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"no LLM server at {url} ({e}); start it with `ollama serve`") from e
    return parse_answer(text)


def parse_answer(text: str) -> Any:
    """The JSON in the model's answer; a judge answer cut off mid-JSON keeps its complete issues."""
    match = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
    try:
        if not match:
            raise ValueError(f"no JSON in the model's answer: {text[:300]}")
        return loads_lenient(match.group(1))
    except ValueError:  # json.JSONDecodeError is a ValueError
        if '"issues"' in text:
            return salvage_issues(text)
        raise


def loads_lenient(raw: str) -> Any:
    """Qwen sometimes drops the comma between two fields (Stubby, 2026-12-14: the still-judge eval crashed on
    'Expecting , delimiter'). Add missing commas between a value and the next key, then parse."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return json.loads(re.sub(r'(["\d\]}]|true|false|null)\s*\n(\s*")', r"\1,\n\2", raw))
