"""A small Google Gemini client, standard library only.

The key is read from the GEMINI_API_KEY environment variable and is never
written to a file in this repository or sent anywhere but Google's API. The
model is GEMINI_MODEL when set; otherwise the first of DEFAULT_MODELS that
answers. A model that is busy (429/503) or retired (404) is skipped in favour
of the next one, so a single overloaded model does not take the feature down.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODELS = (
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
)
TIMEOUT_SECONDS = 60
_SKIP_STATUSES = {404, 429, 500, 503, 504}


class GeminiUnavailable(RuntimeError):
    """No key is configured, or no model answered."""


def api_key():
    return (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()


def is_configured():
    return bool(api_key())


def models():
    chosen = (os.environ.get("GEMINI_MODEL") or "").strip()
    ordered = [chosen] if chosen else []
    ordered += [m for m in DEFAULT_MODELS if m != chosen]
    return ordered


def _post(model, body, key):
    request = urllib.request.Request(
        f"{API_ROOT}/{model}:generateContent",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def _text_of(payload):
    candidates = payload.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    # Thought parts (when a model returns them) are not the answer.
    return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()


def generate(prompt, system=None, schema=None, temperature=0.2, max_output_tokens=4096, thinking="low"):
    """Return (text, model_used). Raises GeminiUnavailable when nothing answers.

    With `schema`, the model is asked for JSON matching it and the text returned
    is that JSON (callers parse it).
    """
    key = api_key()
    if not key:
        raise GeminiUnavailable("GEMINI_API_KEY is not set on the server.")

    config = {"temperature": temperature, "maxOutputTokens": max_output_tokens}
    if thinking:
        config["thinkingConfig"] = {"thinkingLevel": thinking}
    if schema is not None:
        config["responseMimeType"] = "application/json"
        config["responseSchema"] = schema
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": config,
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}

    errors = []
    for model in models():
        for attempt in range(2):
            try:
                payload = _post(model, body, key)
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = json.loads(exc.read().decode("utf-8")).get("error", {}).get("message", "")
                except Exception:  # noqa: BLE001 -- the status is enough
                    pass
                errors.append(f"{model}: HTTP {exc.code} {detail[:200]}")
                print(f"gemini {model}: HTTP {exc.code} {detail[:300]}", file=sys.stderr, flush=True)
                if exc.code == 400 and "thinkingConfig" in config:
                    # An older model that does not take a thinking level.
                    config.pop("thinkingConfig")
                    continue
                if exc.code in _SKIP_STATUSES:
                    if exc.code in (503, 500) and attempt == 0:
                        time.sleep(1.5)
                        continue
                    break
                raise GeminiUnavailable(
                    f"Gemini rejected the request ({exc.code}): {detail[:200]}"
                ) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                errors.append(f"{model}: {exc}")
                break
            text = _text_of(payload)
            if text:
                return text, model
            errors.append(f"{model}: empty answer")
            break
    raise GeminiUnavailable("No Gemini model answered: " + "; ".join(errors[-4:]))
