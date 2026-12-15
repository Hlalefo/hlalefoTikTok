"""Local LLM wrapper (Ollama). Structured output per Ollama docs: pass Model.model_json_schema() as `format`,
validate with Model.model_validate_json(). Ollama Cloud does not support structured outputs, so use a local model.
Every caller must handle LLMUnavailable and fall back to deterministic output.
"""
from __future__ import annotations

import time
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .config import settings

T = TypeVar("T", bound=BaseModel)


class LLMUnavailable(RuntimeError):
    pass


_ping_cache: dict = {"t": 0.0, "v": None}


def status() -> dict:
    """Cheap health check (cached 20s) used by the dashboard."""
    if not settings.LLM_ENABLED:
        return {"enabled": False, "ready": False, "model": settings.OLLAMA_MODEL, "detail": "LLM_ENABLED=false"}
    if time.time() - _ping_cache["t"] < 20 and _ping_cache["v"]:
        return _ping_cache["v"]
    try:
        import ollama
        models = ollama.Client(host=settings.OLLAMA_BASE_URL, timeout=3).list()
        names = [getattr(m, "model", None) or (m.get("model") if isinstance(m, dict) else "") for m in (getattr(models, "models", None) or models.get("models", []))]
        ready = any(n and n.split(":")[0] == settings.OLLAMA_MODEL.split(":")[0] for n in names)
        v = {"enabled": True, "ready": ready, "model": settings.OLLAMA_MODEL,
             "detail": "ready" if ready else f"model not pulled: run `ollama pull {settings.OLLAMA_MODEL}`"}
    except Exception as e:  # noqa: BLE001
        v = {"enabled": True, "ready": False, "model": settings.OLLAMA_MODEL, "detail": f"Ollama not reachable at {settings.OLLAMA_BASE_URL} ({type(e).__name__})"}
    _ping_cache.update(t=time.time(), v=v)
    return v


def structured(prompt: str, model_cls: type[T], *, system: str | None = None, temperature: float = 0.4) -> T:
    if not settings.LLM_ENABLED:
        raise LLMUnavailable("LLM disabled")
    try:
        import ollama
    except ImportError as e:  # pragma: no cover
        raise LLMUnavailable("ollama package missing") from e
    client = ollama.Client(host=settings.OLLAMA_BASE_URL, timeout=settings.LLM_TIMEOUT_SECONDS)
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    last: Exception | None = None
    for temp in (temperature, 0.0):  # one retry at temperature 0 for a stricter, more deterministic attempt
        try:
            r = client.chat(model=settings.OLLAMA_MODEL, messages=msgs, format=model_cls.model_json_schema(), options={"temperature": temp})
            return model_cls.model_validate_json(r.message.content)
        except (ValidationError, ValueError) as e:
            last = e
        except Exception as e:  # connection refused, model missing, timeout...
            last = e
            break
    raise LLMUnavailable(f"{type(last).__name__}: {str(last)[:160]}")
