
"""Ollama client wrapper for local LLM generation."""

import os
import time

import httpx

from config import (
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OLLAMA_NUM_CTX,
    OLLAMA_TIMEOUT,
)

OLLAMA_THINK = os.getenv("OLLAMA_THINK", "false").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}


def _normalize_prompt(contents) -> str:
    """Convert prompt inputs into a plain text string for Ollama /api/chat."""

    if isinstance(contents, str):
        return contents

    if isinstance(contents, list):
        parts = []

        for item in contents:
            if isinstance(item, str):
                parts.append(item)
            elif hasattr(item, "text") and item.text:
                parts.append(str(item.text))
            else:
                parts.append(str(item))

        return "\n".join(parts)

    return str(contents)


def generate(contents, **config) -> str:
    """Generate a response using the local Ollama model."""

    prompt = _normalize_prompt(contents).strip()

    if not prompt:
        raise ValueError("Prompt contents cannot be empty.")

    url = f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat"

    print("\n========== OLLAMA REQUEST ==========")
    print(f"URL: {url}")
    print(f"Model: {OLLAMA_MODEL}")
    print(f"Prompt characters: {len(prompt)}")
    print(f"Estimated tokens: {len(prompt) // 4}")
    print(f"Context window: {OLLAMA_NUM_CTX}")
    print(f"Timeout: {OLLAMA_TIMEOUT}s")
    print(f"Thinking enabled: {OLLAMA_THINK}")
    print("===================================\n")

    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {
                "role": "user",
                "content": prompt,
            }
        ],
        "stream": False,
        "think": OLLAMA_THINK,
    }

    # Request structured JSON output when required.
    if config.get("response_mime_type") == "application/json":
        payload["format"] = "json"

    # Model generation options.
    options = {
        "num_ctx": OLLAMA_NUM_CTX,
    }

    if config.get("temperature") is not None:
        options["temperature"] = config["temperature"]

    payload["options"] = options

    start_time = time.time()

    try:
        timeout = httpx.Timeout(
            timeout=OLLAMA_TIMEOUT,
            connect=30.0,
        )

        with httpx.Client(timeout=timeout) as client:

            response = client.post(
                url,
                json=payload,
            )

            elapsed = time.time() - start_time

            print(f"Ollama response received in {elapsed:.2f} seconds")

            response.raise_for_status()

            data = response.json()

    except httpx.TimeoutException:
        elapsed = time.time() - start_time

        print(f"\nOLLAMA TIMEOUT after {elapsed:.2f} seconds")
        print(f"Configured timeout: {OLLAMA_TIMEOUT}s")
        print("Check model loading, CPU/RAM usage and prompt size.")

        raise

    except httpx.HTTPStatusError as exc:
        print(f"\nOllama HTTP Error: {exc.response.status_code}")
        print(f"Response: {exc.response.text}")

        raise

    except httpx.RequestError as exc:
        print(f"\nOllama connection error: {exc}")

        raise

    message = data.get("message") or {}
    content = message.get("content") or ""

    if not content.strip():
        raise RuntimeError("Ollama returned an empty response.")

    print(f"Ollama generation completed successfully.")
    print(f"Total duration: {time.time() - start_time:.2f} seconds")
    print("===================================\n")

    return content.strip()
