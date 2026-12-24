"""One opt-in, schema-checked proposal per request. Never send tools or files."""

import json
import os
import time
from urllib.parse import urlsplit

import httpx

LOCAL_URL = "http://127.0.0.1:8080/v1/chat/completions"


def provider():
    model = os.getenv("WORKTWIN_MODEL")
    url = os.getenv("WORKTWIN_MODEL_URL", "")
    if not model:
        return None
    if url == LOCAL_URL:
        return "local"
    if url.startswith("https://") and os.getenv("WORKTWIN_MODEL_KEY"):
        parsed = urlsplit(url)
        if parsed.hostname and parsed.username is None:
            return "hosted"
    return None


def propose(instructions, data, schema, limit=300):
    mode = provider()
    if not mode:
        raise ValueError("Configure a model endpoint first.")
    model = os.environ["WORKTWIN_MODEL"]
    headers = {}
    output = {"type": "json_object"}
    if mode == "local":
        output = {
            "type": "json_schema",
            "json_schema": {"name": "proposal", "schema": schema.model_json_schema()},
        }
    else:
        headers["Authorization"] = "Bearer " + os.environ["WORKTWIN_MODEL_KEY"]
    prompt = json.dumps(data, ensure_ascii=False)
    if len(prompt) > 4096:
        raise ValueError("Input exceeds model budget.")
    started = time.monotonic()
    response = httpx.post(
        os.environ["WORKTWIN_MODEL_URL"],
        headers=headers,
        timeout=15,
        trust_env=False,
        follow_redirects=False,
        json={
            "model": model,
            "max_tokens": limit,
            "temperature": 0,
            "response_format": output,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": prompt},
            ],
        },
    )
    response.raise_for_status()
    result = response.json()
    choice = result["choices"][0]
    if choice.get("finish_reason", "stop") != "stop" or choice["message"].get(
        "tool_calls"
    ):
        raise ValueError("Incomplete or unsafe proposal.")
    proposal = schema.model_validate_json(choice["message"]["content"], strict=True)
    return proposal, {
        "model": model,
        "provider": mode,
        "calls": 1,
        "latency_ms": int((time.monotonic() - started) * 1000),
        "tokens": int((result.get("usage") or {}).get("total_tokens", 0)),
    }
