"""Isolated Grok / Groq API client for SkillGap AI."""

import asyncio
from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
import httpx

# Load .env from backend/ or repo root if present; real process env vars take precedence.
_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_DIR / ".env")
load_dotenv(_BACKEND_DIR.parent / ".env")

DEFAULT_XAI_BASE_URL = "https://api.x.ai/v1"
DEFAULT_XAI_MODEL = "grok-4.3"
DEFAULT_GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_FALLBACK_MODELS = (
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
)


class GrokAPIError(Exception):
    """Safe, recoverable error raised when the AI provider cannot fulfill a request."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


# Backward-compatible alias
LLMProviderError = GrokAPIError


@dataclass(frozen=True)
class GrokConfig:
    """Resolved AI provider configuration."""

    provider_name: str
    api_key: str
    model: str
    model_explicit: bool
    base_url: str
    timeout_seconds: float
    supports_strict_json_schema: bool


def _resolve_config() -> GrokConfig | None:
    """Resolve API credentials and endpoint from environment variables."""
    xai_key = os.getenv("XAI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    llm_key = os.getenv("LLM_API_KEY", "").strip()

    api_key = xai_key or groq_key or llm_key
    if not api_key:
        return None

    is_groq = bool(
        (not xai_key and groq_key)
        or api_key.startswith("gsk_")
        or "groq" in os.getenv("XAI_BASE_URL", "").lower()
        or "groq" in os.getenv("LLM_BASE_URL", "").lower()
    )

    explicit_model = (
        os.getenv("XAI_MODEL", "").strip() or os.getenv("LLM_MODEL", "").strip()
    )
    explicit_base_url = (
        os.getenv("XAI_BASE_URL", "").strip() or os.getenv("LLM_BASE_URL", "").strip()
    ).rstrip("/")

    if is_groq:
        provider_name = "groq"
        base_url = explicit_base_url or DEFAULT_GROQ_BASE_URL
        model = explicit_model or DEFAULT_GROQ_MODEL
        supports_strict_schema = False
    else:
        provider_name = "grok"
        base_url = explicit_base_url or DEFAULT_XAI_BASE_URL
        model = explicit_model or DEFAULT_XAI_MODEL
        supports_strict_schema = True

    raw_timeout = (
        os.getenv("XAI_TIMEOUT_SECONDS", "").strip()
        or os.getenv("LLM_TIMEOUT_SECONDS", "").strip()
        or "45"
    )
    try:
        timeout_seconds = float(raw_timeout)
    except ValueError:
        timeout_seconds = 45.0

    return GrokConfig(
        provider_name=provider_name,
        api_key=api_key,
        model=model,
        model_explicit=bool(explicit_model),
        base_url=base_url,
        timeout_seconds=max(5.0, timeout_seconds),
        supports_strict_json_schema=supports_strict_schema,
    )


def get_provider_status() -> tuple[bool, str | None]:
    """Return whether an API key is configured and the active provider/model label."""
    cfg = _resolve_config()
    if cfg is None:
        return False, None
    return True, f"{cfg.provider_name}:{cfg.model}"


def strip_json_fences(raw_text: str) -> str:
    """Remove optional markdown code fences around JSON output."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


async def _post_completion(
    client: httpx.AsyncClient,
    config: GrokConfig,
    model: str,
    system_prompt: str,
    user_prompt: str,
    json_schema: dict[str, Any] | None,
) -> httpx.Response:
    url = f"{config.base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }

    use_schema = bool(json_schema and config.supports_strict_json_schema)
    response_format: dict[str, Any] = (
        {
            "type": "json_schema",
            "json_schema": {
                "name": "skillgap_analysis",
                "strict": True,
                "schema": json_schema,
            },
        }
        if use_schema
        else {"type": "json_object"}
    )

    payload: dict[str, Any] = {
        "model": model,
        "temperature": 0.1,
        "max_completion_tokens": 2800,
        "response_format": response_format,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if "gpt-oss" in model:
        payload["reasoning_effort"] = "low"

    response = await client.post(url, headers=headers, json=payload)
    if response.status_code == 400 and use_schema:
        payload["response_format"] = {"type": "json_object"}
        response = await client.post(url, headers=headers, json=payload)
    return response


async def generate_structured_json(
    system_prompt: str,
    user_prompt: str,
    json_schema: dict[str, Any] | None = None,
) -> str:
    """Call xAI Grok (or Groq OpenAI-compatible) Chat Completions API and return JSON."""
    config = _resolve_config()
    if config is None:
        raise GrokAPIError(
            "API key (XAI_API_KEY) is not configured on the server. "
            "Add XAI_API_KEY to backend/.env, or click 'Run Demo Mode' to preview offline results.",
            status_code=503,
        )

    if config.provider_name == "groq" and not config.model_explicit:
        candidate_models = list(
            dict.fromkeys([config.model, *GROQ_FALLBACK_MODELS])
        )
    else:
        candidate_models = [config.model]

    last_response: httpx.Response | None = None

    try:
        async with httpx.AsyncClient(timeout=config.timeout_seconds) as client:
            for idx, model in enumerate(candidate_models):
                response = await _post_completion(
                    client, config, model, system_prompt, user_prompt, json_schema
                )
                last_response = response

                # If rate-limited on a single model and retry-after is short, wait once.
                if response.status_code == 429 and idx == len(candidate_models) - 1:
                    retry_after = response.headers.get("retry-after", "")
                    try:
                        wait_s = float(retry_after)
                    except ValueError:
                        wait_s = 0.0
                    if 0 < wait_s <= 6.0:
                        await asyncio.sleep(wait_s + 0.25)
                        response = await _post_completion(
                            client, config, model, system_prompt, user_prompt, json_schema
                        )
                        last_response = response

                # On Groq 429/400 (per-model TPM limit or json_validate_failed), try next live Groq model.
                if (
                    response.status_code in (400, 429)
                    and idx < len(candidate_models) - 1
                ):
                    continue
                break
    except httpx.TimeoutException as exc:
        raise GrokAPIError(
            "AI analysis request timed out. Please try again.",
            status_code=504,
        ) from exc
    except httpx.RequestError as exc:
        raise GrokAPIError(
            "Unable to reach the AI provider. Check your network connection and try again.",
            status_code=502,
        ) from exc

    assert last_response is not None
    _raise_for_provider_status(last_response, config.provider_name)

    try:
        data = last_response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise GrokAPIError(
            "AI provider returned an unexpected response structure.",
            status_code=502,
        ) from exc

    if not isinstance(content, str) or not content.strip():
        raise GrokAPIError(
            "AI provider returned an empty response.",
            status_code=502,
        )

    return strip_json_fences(content)


def _raise_for_provider_status(response: httpx.Response, provider_name: str) -> None:
    label = "Groq" if provider_name == "groq" else "Grok"
    if response.status_code < 400:
        return
    if response.status_code in (401, 403):
        raise GrokAPIError(
            f"{label} API authentication failed. Verify that your API key in backend/.env is valid.",
            status_code=502,
        )
    if response.status_code == 429:
        retry_after = response.headers.get("retry-after", "").strip()
        wait_hint = f" Wait ~{retry_after}s and try again." if retry_after else " Please wait a moment and try again."
        raise GrokAPIError(
            f"{label} API rate limit reached.{wait_hint}",
            status_code=429,
        )
    if response.status_code >= 500:
        raise GrokAPIError(
            f"{label} API service is temporarily unavailable. Please try again shortly.",
            status_code=502,
        )
    raise GrokAPIError(
        f"{label} API rejected the request (HTTP {response.status_code}).",
        status_code=502,
    )
