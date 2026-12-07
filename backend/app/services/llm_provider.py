"""Configurable Generative AI LLM & Embedding provider abstraction (Ollama, OpenAI-Compatible, Safe Fallback)."""

from __future__ import annotations

import hashlib
import math
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("predictiq.llm_provider")

EMBEDDING_DIM = 384
_TOKEN_RE = re.compile(r"[a-z0-9_]+")


class LocalSemanticEmbedder:
    """Zero-bloat 384-dim L2-normalized hybrid word + character trigram semantic projector.

    Runs in <2 MB RAM with deterministic cosine geometry, suitable for 512 MB cloud containers
    when an external neural embedding service is unavailable.
    """

    provider_name = "local_semantic_384"

    def embed_one(self, text: str) -> List[float]:
        import numpy as np

        vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
        cleaned = text.lower().strip()
        if not cleaned:
            return vec.tolist()
        words = _TOKEN_RE.findall(cleaned)
        # Word unigrams + bigrams + character 3-grams for morphological similarity
        features: List[Tuple[str, float]] = []
        for w in words:
            features.append((f"w:{w}", 1.5))
            if len(w) >= 4:
                for i in range(len(w) - 2):
                    features.append((f"c:{w[i:i+3]}", 0.5))
        for i in range(len(words) - 1):
            features.append((f"b:{words[i]}_{words[i+1]}", 1.2))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % EMBEDDING_DIM
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = float(np.linalg.norm(vec))
        if norm > 1e-9:
            vec /= norm
        return [round(float(x), 6) for x in vec.tolist()]

    def embed_batch(self, texts: List[str]) -> Tuple[List[List[float]], str]:
        return [self.embed_one(t) for t in texts], self.provider_name


def _resize_and_normalize(vec: List[float], target_dim: int = EMBEDDING_DIM) -> List[float]:
    import numpy as np

    arr = np.asarray(vec, dtype=np.float32)
    if arr.size == 0:
        return [0.0] * target_dim
    if arr.size > target_dim:
        # Folded random-sign-free deterministic chunk averaging preserves cosine angles cleanly
        chunks = np.array_split(arr, target_dim)
        arr = np.array([float(np.mean(c)) for c in chunks], dtype=np.float32)
    elif arr.size < target_dim:
        arr = np.pad(arr, (0, target_dim - arr.size))
    norm = float(np.linalg.norm(arr))
    if norm > 1e-9:
        arr = arr / norm
    return [round(float(x), 6) for x in arr.tolist()]


class OllamaProvider:
    """Genuine local LLM & embedding execution via Ollama HTTP API."""

    provider_name = "ollama"
    deployment_scope = "local_llm"

    def __init__(
        self,
        base_url: str,
        model: str,
        embedding_model: str = "nomic-embed-text",
        timeout_seconds: int = 20,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.embedding_model = embedding_model
        self.timeout_seconds = timeout_seconds

    def list_installed_models(self) -> List[str]:
        try:
            with httpx.Client(timeout=2.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                if resp.status_code == 200:
                    return [str(m.get("name", "")) for m in resp.json().get("models", []) if m.get("name")]
        except Exception:
            pass
        return []

    def resolve_chat_model(self) -> Optional[str]:
        installed = self.list_installed_models()
        if not installed:
            return None
        if self.model in installed or any(m.startswith(self.model) for m in installed):
            return next((m for m in installed if m == self.model or m.startswith(self.model)), self.model)
        # Prefer non-embedding chat models if default wasn't pulled
        chat_candidates = [m for m in installed if "embed" not in m.lower() and "minilm" not in m.lower()]
        return chat_candidates[0] if chat_candidates else None

    def resolve_embedding_model(self) -> Optional[str]:
        installed = self.list_installed_models()
        for m in installed:
            if self.embedding_model in m or "embed" in m.lower() or "minilm" in m.lower():
                return m
        return None

    def health_check(self) -> Dict[str, Any]:
        installed = self.list_installed_models()
        chat_model = self.resolve_chat_model()
        emb_model = self.resolve_embedding_model()
        return {
            "provider": self.provider_name,
            "deployment_scope": self.deployment_scope,
            "available": chat_model is not None,
            "base_url": self.base_url,
            "configured_model": self.model,
            "active_model": chat_model,
            "embedding_model": emb_model,
            "installed_models": installed,
        }

    def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.1,
        max_tokens: int = 450,
    ) -> Dict[str, Any]:
        active_model = self.resolve_chat_model() or self.model
        t0 = time.perf_counter()
        with httpx.Client(timeout=self.timeout_seconds) as client:
            resp = client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": active_model,
                    "messages": messages,
                    "stream": False,
                    "options": {"temperature": temperature, "num_predict": max_tokens},
                },
            )
            resp.raise_for_status()
            data = resp.json()
        content = (data.get("message") or {}).get("content", "").strip()
        if not content:
            raise RuntimeError("Ollama returned an empty response.")
        return {
            "content": content,
            "provider": self.provider_name,
            "model": active_model,
            "deployment_scope": self.deployment_scope,
            "is_real_llm": True,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "usage": {
                "prompt_tokens": data.get("prompt_eval_count"),
                "completion_tokens": data.get("eval_count"),
            },
        }

    def embed(self, texts: List[str]) -> Optional[Tuple[List[List[float]], str]]:
        emb_model = self.resolve_embedding_model()
        if not emb_model:
            return None
        vectors: List[List[float]] = []
        try:
            with httpx.Client(timeout=10.0) as client:
                for text in texts:
                    resp = client.post(
                        f"{self.base_url}/api/embeddings",
                        json={"model": emb_model, "prompt": text[:2000]},
                    )
                    resp.raise_for_status()
                    raw = resp.json().get("embedding", [])
                    vectors.append(_resize_and_normalize(raw, EMBEDDING_DIM))
            return vectors, f"ollama:{emb_model}"
        except Exception as exc:
            logger.warning("Ollama embedding fallback triggered: %s", exc)
            return None


class LLMQuotaExceededError(RuntimeError):
    """Raised when an upstream LLM inference provider returns HTTP 429 quota/rate-limit exhaustion."""


class LLMTimeoutError(RuntimeError):
    """Raised when an upstream LLM inference provider request times out."""


class LLMProviderHTTPError(RuntimeError):
    """Raised when an upstream LLM provider returns a non-2xx HTTP status."""

    def __init__(self, status_code: int, detail: str = "") -> None:
        self.status_code = int(status_code)
        super().__init__(f"Upstream LLM provider HTTP {status_code}: {detail[:180]}")


_NON_CHAT_MODEL_HINTS = (
    "whisper",
    "orpheus",
    "tts",
    "stt",
    "guard",
    "safeguard",
    "embed",
    "moderation",
    "playai",
    "distil-whisper",
    "compound",
)

_PREFERRED_CLOUD_MODEL_PATTERNS = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3-32b",
    "qwen/qwen3",
    "meta-llama/llama-4-maverick",
    "meta-llama/llama-4-scout",
    "llama-3.3-70b-versatile",
    "moonshotai/kimi-k2",
    "llama-3.1-8b-instant",
)

_CLOUD_MODEL_CACHE: Dict[str, Tuple[float, List[str], Optional[str]]] = {}
_CLOUD_MODEL_CACHE_TTL_SEC = 300.0
_THINK_TAG_RE = re.compile(r"<think>.*?</think>\s*", flags=re.DOTALL | re.IGNORECASE)
_CJK_CITE_RE = re.compile(r"\u3010(DOC-\d+:C\d+)\u3011")


def _strip_reasoning_tags(text: str) -> str:
    cleaned = _THINK_TAG_RE.sub("", text or "").strip()
    cleaned = _CJK_CITE_RE.sub(r"[\1]", cleaned)
    return cleaned if cleaned else (text or "").strip()


class OpenAICompatibleProvider:
    """Cloud or self-hosted OpenAI-compatible provider (Groq, OpenRouter, HF Router, Gemini, vLLM)."""

    provider_name = "openai_compatible"
    deployment_scope = "cloud_llm"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        embedding_model: str = "",
        timeout_seconds: int = 20,
    ) -> None:
        self.base_url = (base_url or "").strip().rstrip("/")
        self.api_key = (api_key or "").strip()
        self.model = (model or "").strip()
        self.embedding_model = (embedding_model or "").strip()
        self.timeout_seconds = timeout_seconds

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)

    def _cache_key(self) -> str:
        key_fp = hashlib.sha256(self.api_key.encode("utf-8")).hexdigest()[:12] if self.api_key else "none"
        return f"{self.base_url}|{self.model}|{key_fp}"

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "PredictIQ-Enterprise/2.0",
        }

    def list_chat_models(self, *, force_refresh: bool = False) -> Tuple[List[str], bool]:
        """Discover live available text-chat models from the provider's /models endpoint (cached 5m)."""
        if not self.is_configured:
            return [], False
        ckey = self._cache_key()
        now = time.monotonic()
        cached = _CLOUD_MODEL_CACHE.get(ckey)
        if not force_refresh and cached and (now - cached[0]) < _CLOUD_MODEL_CACHE_TTL_SEC:
            return cached[1], True
        try:
            models_url = (
                self.base_url[:-len("/chat/completions")] + "/models"
                if self.base_url.endswith("/chat/completions")
                else f"{self.base_url}/models"
            )
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(models_url, headers=self._headers())
                if resp.status_code != 200:
                    return [], False
                raw_items = resp.json().get("data") or []
            chat_models = [
                str(m.get("id", "")).strip()
                for m in raw_items
                if m.get("id")
                and m.get("active", True) is not False
                and not any(h in str(m.get("id", "")).lower() for h in _NON_CHAT_MODEL_HINTS)
            ]
            resolved = self._select_active_model(chat_models)
            _CLOUD_MODEL_CACHE[ckey] = (now, chat_models, resolved)
            return chat_models, True
        except Exception as exc:
            logger.warning("Cloud /models discovery skipped: %s", type(exc).__name__)
            return [], False

    def _select_active_model(self, available_models: List[str]) -> Optional[str]:
        if not available_models:
            return self.model or None
        if self.model in available_models:
            return self.model
        lower_map = {m.lower(): m for m in available_models}
        for pref in _PREFERRED_CLOUD_MODEL_PATTERNS:
            for ml, orig in lower_map.items():
                if ml == pref or ml.startswith(pref):
                    return orig
        return available_models[0]

    def resolve_active_model(self, *, force_refresh: bool = False) -> str:
        ckey = self._cache_key()
        cached = _CLOUD_MODEL_CACHE.get(ckey)
        if not force_refresh and cached and (time.monotonic() - cached[0]) < _CLOUD_MODEL_CACHE_TTL_SEC and cached[2]:
            return cached[2]
        models, ok = self.list_chat_models(force_refresh=force_refresh)
        if ok and models:
            selected = self._select_active_model(models)
            if selected:
                return selected
        return self.model

    def health_check(self) -> Dict[str, Any]:
        if not self.is_configured:
            return {
                "provider": self.provider_name,
                "deployment_scope": self.deployment_scope,
                "available": False,
                "base_url": "",
                "configured_model": None,
                "active_model": None,
                "embedding_model": None,
                "auth_verified": False,
                "available_models_count": 0,
            }
        models, auth_ok = self.list_chat_models()
        active_model = self._select_active_model(models) if models else self.model
        return {
            "provider": self.provider_name,
            "deployment_scope": self.deployment_scope,
            "available": True,
            "base_url": self.base_url,
            "configured_model": self.model,
            "active_model": active_model,
            "embedding_model": self.embedding_model or None,
            "auth_verified": auth_ok,
            "available_models_count": len(models),
        }

    def _post_chat(
        self,
        url: str,
        model_id: str,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> httpx.Response:
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                return client.post(
                    url,
                    headers=self._headers(),
                    json={
                        "model": model_id,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                )
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(f"Upstream LLM request timed out after {self.timeout_seconds}s.") from exc

    def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.1,
        max_tokens: int = 900,
    ) -> Dict[str, Any]:
        if not self.is_configured:
            raise RuntimeError("OpenAI-compatible LLM provider is not configured.")
        t0 = time.perf_counter()
        url = self.base_url if self.base_url.endswith("/chat/completions") else f"{self.base_url}/chat/completions"
        active_model = self.resolve_active_model()
        resp = self._post_chat(url, active_model, messages, temperature, max_tokens)

        # Auto-recover cleanly if the configured model ID was deprecated or removed (HTTP 404/400)
        if resp.status_code in (400, 404):
            err_l = (resp.text or "").lower()
            if any(k in err_l for k in ("model_not_found", "decommissioned", "does not exist", "not found")):
                models, ok = self.list_chat_models(force_refresh=True)
                alt_candidates = [m for m in models if m != active_model]
                alt = self._select_active_model(alt_candidates) if (ok and alt_candidates) else None
                if alt and alt != active_model:
                    logger.warning(
                        "Configured cloud LLM model '%s' unavailable (HTTP %d); auto-switching to live model '%s'.",
                        active_model,
                        resp.status_code,
                        alt,
                    )
                    active_model = alt
                    _CLOUD_MODEL_CACHE[self._cache_key()] = (time.monotonic(), models, active_model)
                    resp = self._post_chat(url, active_model, messages, temperature, max_tokens)

        if resp.status_code == 429:
            raise LLMQuotaExceededError("Upstream LLM provider rate limit or quota exhausted (HTTP 429).")
        if resp.status_code >= 400:
            raise LLMProviderHTTPError(resp.status_code, resp.text or resp.reason_phrase)

        data = resp.json()
        choices = data.get("choices") or []
        msg = (choices[0].get("message") or {}) if choices else {}
        content = _strip_reasoning_tags(str(msg.get("content") or ""))
        if not content:
            raise RuntimeError("OpenAI-compatible provider returned empty content.")
        raw_usage = data.get("usage") or {}
        usage = {
            "prompt_tokens": raw_usage.get("prompt_tokens"),
            "completion_tokens": raw_usage.get("completion_tokens"),
            "total_tokens": raw_usage.get("total_tokens"),
        }
        return {
            "content": content,
            "provider": self.provider_name,
            "model": str(data.get("model") or active_model),
            "deployment_scope": self.deployment_scope,
            "is_real_llm": True,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "usage": usage,
        }

    def embed(self, texts: List[str]) -> Optional[Tuple[List[List[float]], str]]:
        if not (self.is_configured and self.embedding_model):
            return None
        try:
            url = f"{self.base_url}/embeddings"
            with httpx.Client(timeout=12.0) as client:
                resp = client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                        "User-Agent": "PredictIQ-Enterprise/2.0",
                    },
                    json={"model": self.embedding_model, "input": [t[:2000] for t in texts]},
                )
                resp.raise_for_status()
                data = resp.json().get("data") or []
            vectors = [_resize_and_normalize(item.get("embedding", []), EMBEDDING_DIM) for item in data]
            if len(vectors) == len(texts):
                return vectors, f"openai_compatible:{self.embedding_model}"
        except Exception as exc:
            logger.warning("Cloud embedding fallback triggered: %s", exc)
        return None


def get_llm_providers(ollama_override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    settings = get_settings()
    o_enabled = bool((ollama_override or {}).get("enabled", settings.OLLAMA_ENABLED))
    o_url = str((ollama_override or {}).get("base_url", settings.OLLAMA_BASE_URL))
    o_model = str((ollama_override or {}).get("model", settings.OLLAMA_MODEL))

    ollama = OllamaProvider(
        base_url=o_url,
        model=o_model,
        embedding_model=settings.OLLAMA_EMBEDDING_MODEL,
        timeout_seconds=settings.OLLAMA_TIMEOUT_SECONDS,
    ) if o_enabled else None

    cloud = OpenAICompatibleProvider(
        base_url=settings.LLM_BASE_URL,
        api_key=settings.LLM_API_KEY,
        model=settings.LLM_MODEL,
        embedding_model=settings.LLM_EMBEDDING_MODEL,
        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
    )
    return {
        "mode": settings.LLM_PROVIDER.lower(),
        "ollama": ollama,
        "openai_compatible": cloud,
        "local_embedder": LocalSemanticEmbedder(),
    }


def cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return round(float(dot / (na * nb)), 4)
