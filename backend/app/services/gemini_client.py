import requests
from requests.adapters import HTTPAdapter
import json
import hashlib
from time import monotonic
from collections import OrderedDict
from threading import Lock
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_not_exception_type
from app.config import settings

# Reusable HTTP session with connection pooling to avoid repeated TCP/TLS handshakes
_http_session = requests.Session()
_adapter = HTTPAdapter(pool_connections=10, pool_maxsize=20)
_http_session.mount("https://", _adapter)
_http_session.mount("http://", _adapter)

# Lightweight in-memory LRU cache for identical prompts (e.g., repeated queries/insights)
_RESPONSE_CACHE: OrderedDict[str, str] = OrderedDict()
_CACHE_LOCK = Lock()
_CACHE_MAX_SIZE = 128
_CHAT_COOLDOWN: dict[tuple[str, str], float] = {}


@retry(
    retry=retry_if_not_exception_type(RuntimeError),
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=0.5, min=0.5, max=2)
)
def _generate_text_with_retry(url: str, headers: dict, payload: dict) -> str:
    response = _http_session.post(
        url=url,
        headers=headers,
        json=payload,
        stream=True,
        timeout=(5, 20)
    )
    if response.status_code != 200:
        try:
            error_data = response.json()
            error_msg = error_data.get("error", {}).get("message", response.text)
        except Exception:
            error_msg = response.text
        from loguru import logger
        logger.error(f"AI API failed with status {response.status_code}: {error_msg}")
        raise RuntimeError(f"HTTP {response.status_code}: {error_msg}")

    full_text = ""
    for line in response.iter_lines():
        if line:
            decoded_line = line.decode('utf-8').strip()
            if decoded_line.startswith(":"):
                continue
            if decoded_line.startswith("data: "):
                data_str = decoded_line[6:]
                if data_str == "[DONE]":
                    break
                try:
                    chunk_json = json.loads(data_str)
                    if "error" in chunk_json:
                        raise RuntimeError(f"AI API Stream Error: {chunk_json['error']}")
                    choices = chunk_json.get('choices', [])
                    if choices:
                        delta = choices[0].get('delta', {})
                        content = delta.get('content')
                        if content:
                            full_text += content
                except Exception as e:
                    if isinstance(e, RuntimeError):
                        raise
            else:
                try:
                    raw_json = json.loads(decoded_line)
                    if "error" in raw_json:
                        raise RuntimeError(f"AI API Raw Error: {raw_json['error']}")
                except Exception as e:
                    if isinstance(e, RuntimeError):
                        raise

    full_text_stripped = full_text.strip()
    if not full_text_stripped:
        raise RuntimeError("AI API returned an empty response text.")
    return full_text_stripped


def generate_text(
    prompt: str,
    system_instruction: str | None = None,
    max_tokens: int | None = None,
    temperature: float = 0.2,
    use_cache: bool = True,
) -> str:
    api_key = settings.openrouter_api_key or settings.gemini_api_key
    if not api_key:
        raise RuntimeError(
            "API key not set. Please set OPENROUTER_API_KEY or GEMINI_API_KEY in your .env file."
        )

    if settings.openrouter_api_key:
        url = "https://openrouter.ai/api/v1/chat/completions"
        model = settings.openrouter_model
        headers = {
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "Content-Type": "application/json",
        }
    else:
        url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
        model = settings.gemini_chat_model
        headers = {
            "Authorization": f"Bearer {settings.gemini_api_key}",
            "Content-Type": "application/json",
        }

    cache_key = None
    if use_cache:
        raw_key = f"{model}|{system_instruction or ''}|{prompt}|{max_tokens}|{temperature}"
        cache_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        with _CACHE_LOCK:
            if cache_key in _RESPONSE_CACHE:
                _RESPONSE_CACHE.move_to_end(cache_key)
                return _RESPONSE_CACHE[cache_key]

    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    messages.append({"role": "user", "content": prompt})

    payload: dict = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": True,
        "stream_options": {"include_usage": True}
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens

    result = _generate_text_with_retry(url, headers, payload)

    if use_cache and cache_key is not None:
        with _CACHE_LOCK:
            _RESPONSE_CACHE[cache_key] = result
            if len(_RESPONSE_CACHE) > _CACHE_MAX_SIZE:
                _RESPONSE_CACHE.popitem(last=False)

    return result


def embed_batch_openrouter(texts: list[str]) -> list[list[float]]:
    api_key = settings.openrouter_api_key or settings.gemini_api_key
    if not api_key:
        raise RuntimeError(
            "API key not set. Please set OPENROUTER_API_KEY or GEMINI_API_KEY in your .env file."
        )

    if settings.openrouter_api_key:
        url = "https://openrouter.ai/api/v1/embeddings"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.openrouter_api_key}"
        }

        # Custom structured input payload as requested
        input_data = [
            {
                "content": [
                    {"type": "text", "text": text}
                ]
            }
            for text in texts
        ]

        payload = {
            "model": settings.openrouter_embedding_model,
            "input": input_data,
            "encodingFormat": "float"
        }

        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        response_json = response.json()
        return [item["embedding"] for item in response_json["data"]]
    else:
        url = "https://generativelanguage.googleapis.com/v1beta/openai/embeddings"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.gemini_api_key}"
        }
        payload = {
            "model": "text-embedding-004",
            "input": texts,
        }
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        response_json = response.json()
        return [item["embedding"] for item in response_json["data"]]


def embed_text_openrouter(text: str) -> list[float]:
    return embed_batch_openrouter([text])[0]


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def embed_text(text: str, task_type: str = "retrieval_document") -> list[float]:
    return embed_text_openrouter(text)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def embed_batch(texts: list[str], task_type: str = "retrieval_document") -> list[list[float]]:
    return embed_batch_openrouter(texts)

def stream_chat_text(prompt: str, system_instruction: str, on_delta, *, reasoning: bool) -> str:
    """Stream OpenAI-compatible chat tokens with a bounded, pre-output fallback."""
    from loguru import logger

    models = []
    if settings.openrouter_api_key:
        url = "https://openrouter.ai/api/v1/chat/completions"
        selected = settings.openrouter_reasoning_model if reasoning else settings.openrouter_fast_model
        alternate = settings.openrouter_fast_model if reasoning else settings.openrouter_reasoning_model
        models.extend((url, settings.openrouter_api_key, model) for model in (
            selected or settings.openrouter_model, settings.openrouter_fallback_model or alternate,
        ) if model)
    if settings.gemini_api_key:
        models.append((
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            settings.gemini_api_key, settings.gemini_chat_model,
        ))
    if not models:
        raise RuntimeError("No model is configured")

    models = list(dict.fromkeys(models))
    with _CACHE_LOCK:
        now = monotonic()
        for route, expiry in list(_CHAT_COOLDOWN.items()):
            if expiry <= now:
                del _CHAT_COOLDOWN[route]
        healthy = [route for route in models if (route[0], route[2]) not in _CHAT_COOLDOWN]
    models = healthy or models[:1]
    deadline = monotonic() + settings.chat_model_timeout_seconds
    last_error = None
    for index, (url, key, model) in enumerate(models):
        tokens = []
        attempt_start = monotonic()
        remaining = deadline - attempt_start
        if remaining <= 0:
            break
        has_fallback = index + 1 < len(models)
        first_token_budget = remaining * 0.6 if has_fallback else remaining
        first_token_deadline = monotonic() + first_token_budget
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 320 if reasoning else 200,
            "temperature": 0.1,
            "stream": True,
        }
        if "openrouter.ai" in url:
            payload["provider"] = {"sort": "latency"}
            payload["reasoning"] = {"effort": "low", "exclude": True}
        try:
            with _http_session.post(
                url, headers={"Authorization": "Bearer " + key},
                json=payload, stream=True, timeout=(min(1.0, first_token_budget), first_token_budget),
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines(chunk_size=128):
                    if monotonic() >= (deadline if tokens else first_token_deadline):
                        raise TimeoutError("Chat model deadline exceeded")
                    if line == b"data: [DONE]":
                        break
                    if not line.startswith(b"data: "):
                        continue
                    event = json.loads(line[6:])
                    if event.get("error"):
                        raise RuntimeError("Model provider returned a stream error")
                    choices = event.get("choices") or []
                    token = choices[0].get("delta", {}).get("content") if choices else None
                    if isinstance(token, str) and token:
                        tokens.append(token)
                        if on_delta:
                            on_delta(token)
            text = "".join(tokens).strip()
            if text:
                return text
            raise RuntimeError("Model emitted no answer")
        except (requests.RequestException, ValueError, RuntimeError, TimeoutError) as error:
            last_error = error
            status = getattr(getattr(error, "response", None), "status_code", None)
            logger.bind(
                model=model, elapsed_ms=round((monotonic() - attempt_start) * 1000, 1),
                error_type=type(error).__name__, status_code=status, emitted_tokens=bool(tokens),
            ).debug("Chat model attempt failed")
            if not tokens or status == 429:
                with _CACHE_LOCK:
                    _CHAT_COOLDOWN[(url, model)] = monotonic() + 30.0
            if tokens:
                raise RuntimeError("Model stream interrupted") from error
    raise RuntimeError("No chat model produced an answer") from last_error
