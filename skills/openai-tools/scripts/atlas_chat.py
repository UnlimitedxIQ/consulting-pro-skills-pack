#!/usr/bin/env python3
"""List Atlas Cloud text models or send one OpenAI-compatible chat request."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


DEFAULT_BASE_URL = "https://api.atlascloud.ai"


class AtlasError(RuntimeError):
    """Raised when Atlas rejects a request or returns an invalid response."""


def _origin_url(base_url: str) -> str:
    base = _validated_base_url(base_url)
    return base[:-3] if base.endswith("/v1") else base


def _chat_url(base_url: str) -> str:
    base = _validated_base_url(base_url)
    return f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"


def _validated_base_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    parsed = urllib.parse.urlparse(base)
    if parsed.scheme != "https" or parsed.hostname != "api.atlascloud.ai":
        raise AtlasError("ATLASCLOUD_API_BASE must use https://api.atlascloud.ai")
    if parsed.path not in ("", "/v1") or parsed.params or parsed.query or parsed.fragment:
        raise AtlasError("ATLASCLOUD_API_BASE may only include the optional /v1 path")
    return base


def _request_json(
    url: str,
    *,
    api_key: str | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 60,
) -> dict[str, Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "openai-tools-atlas-chat/1.0",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            value = json.load(response)
    except urllib.error.HTTPError as exc:
        raise AtlasError(f"Atlas returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        detail = exc.reason if hasattr(exc, "reason") else exc
        raise AtlasError(f"Atlas request failed: {detail}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise AtlasError("Atlas returned a non-JSON response") from exc
    if not isinstance(value, dict):
        raise AtlasError("Atlas returned an unexpected response shape")
    return value


def list_text_models(base_url: str = DEFAULT_BASE_URL) -> list[dict[str, str]]:
    response = _request_json(f"{_origin_url(base_url)}/api/v1/models", timeout=30)
    models = response.get("data")
    if not isinstance(models, list):
        raise AtlasError("Atlas model catalog does not contain a data array")
    return [
        {"model": model["model"], "name": model.get("displayName", "")}
        for model in models
        if isinstance(model, dict)
        and model.get("type") == "Text"
        and model.get("display_console") is True
        and isinstance(model.get("model"), str)
    ]


def chat(
    *,
    api_key: str,
    model: str,
    prompt: str,
    max_tokens: int = 512,
    temperature: float = 0.2,
    base_url: str = DEFAULT_BASE_URL,
) -> str:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    # This POST is intentionally attempted once. Do not add automatic retries.
    response = _request_json(
        _chat_url(base_url),
        api_key=api_key,
        payload=payload,
    )
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices:
        raise AtlasError("Atlas returned no completion choices")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise AtlasError("Atlas returned an empty completion")
    return content


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-models", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--prompt")
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--temperature", type=float, default=0.2)
    return parser


def main() -> int:
    args = _parser().parse_args()
    base_url = os.environ.get("ATLASCLOUD_API_BASE", DEFAULT_BASE_URL)
    try:
        if args.list_models:
            print(json.dumps(list_text_models(base_url), indent=2))
            return 0
        if not args.model or not args.prompt:
            raise AtlasError("--model and --prompt are required unless --list-models is used")
        api_key = os.environ.get("ATLASCLOUD_API_KEY")
        if not api_key:
            raise AtlasError("ATLASCLOUD_API_KEY is required")
        print(
            chat(
                api_key=api_key,
                model=args.model,
                prompt=args.prompt,
                max_tokens=args.max_tokens,
                temperature=args.temperature,
                base_url=base_url,
            )
        )
        return 0
    except AtlasError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
