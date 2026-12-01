import json
from typing import Any, Type, TypeVar
import httpx
from pydantic import BaseModel

from core.config import settings

T = TypeVar("T", bound=BaseModel)


async def call_ollama_structured(
    system_prompt: str,
    user_payload: dict[str, Any],
    schema_model: Type[T],
    model_override: str | None = None,
) -> tuple[T | None, str, str | None]:
    """
    Query configurable external LLM API (if LLM_API_URL & LLM_API_KEY are set) or
    local Ollama /api/chat expecting JSON matching schema_model.
    Returns (validated_model_or_None, model_name, error_or_None).
    """
    schema_hint = json.dumps(schema_model.model_json_schema(), indent=2)
    sys_content = (
        f"{system_prompt}\n\n"
        "STRICT RULES:\n"
        "1. Output ONLY valid JSON matching the target schema.\n"
        "2. Do NOT invent observations, casualty counts, road conditions, or resource quantities not present in the input.\n"
        "3. If data is missing or unverified, explicitly state it in uncertainties / missing_information.\n"
        "4. Keep explanations concise and evidence-based; do not output chain-of-thought.\n\n"
        f"Target JSON Schema:\n{schema_hint}"
    )
    user_content = json.dumps(user_payload, indent=2)

    # Path 1: Configurable OpenAI-compatible LLM API via environment variables
    if settings.LLM_API_URL.strip() and settings.LLM_API_KEY.strip():
        ext_model = model_override or settings.LLM_MODEL
        endpoint = f"{settings.LLM_API_URL.rstrip('/')}/chat/completions"
        try:
            async with httpx.AsyncClient(timeout=float(settings.OLLAMA_TIMEOUT_SECONDS)) as client:
                resp = await client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {settings.LLM_API_KEY.strip()}"},
                    json={
                        "model": ext_model,
                        "messages": [
                            {"role": "system", "content": sys_content},
                            {"role": "user", "content": user_content},
                        ],
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                    },
                )
                if resp.status_code != 200:
                    return None, ext_model, f"External LLM HTTP {resp.status_code}"
                raw_content = resp.json()["choices"][0]["message"]["content"]
                validated = schema_model.model_validate(json.loads(raw_content))
                return validated, f"external:{ext_model}", None
        except Exception as exc:
            return None, ext_model, f"External LLM error ({type(exc).__name__}): falling back"

    # Path 2: Local Ollama server
    model_name = model_override or settings.OLLAMA_MODEL
    url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat"
    try:
        async with httpx.AsyncClient(timeout=float(settings.OLLAMA_TIMEOUT_SECONDS)) as client:
            resp = await client.post(
                url,
                json={
                    "model": model_name,
                    "messages": [
                        {"role": "system", "content": sys_content},
                        {"role": "user", "content": user_content},
                    ],
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.1},
                },
            )
            if resp.status_code != 200:
                return None, model_name, f"Ollama HTTP {resp.status_code}"
            raw_content = resp.json().get("message", {}).get("content", "")
            validated = schema_model.model_validate(json.loads(raw_content))
            return validated, model_name, None
    except Exception as exc:
        return None, model_name, f"Local Ollama unavailable ({type(exc).__name__}); deterministic rule-based fallback active."
