"""Server-side Responses API calls shared by the two public guides."""

import logging
import os

import httpx

from .offer_repository import Record

TIMEOUT = httpx.Timeout(8.0, connect=3.0)


def request_output(client: httpx.Client, key: str, payload: Record) -> list[Record]:
    response = client.post(
        "https://api.openai.com/v1/responses",
        headers={"Authorization": f"Bearer {key}"},
        json={**payload, "model": os.environ.get("OPENAI_MODEL") or "gpt-4.1-mini", "store": False},
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or data.get("status") != "completed":
        raise ValueError("Incomplete model response")
    output = data.get("output")
    if not isinstance(output, list) or not all(isinstance(item, dict) for item in output):
        raise ValueError("Invalid model response")
    return output


def answer_text(output: list[Record]) -> str:
    for item in output:
        if item.get("type") == "message" and isinstance(item.get("content"), list):
            for part in item["content"]:
                if isinstance(part, dict) and part.get("type") == "output_text":
                    text = part.get("text")
                    if isinstance(text, str):
                        return text
    raise ValueError("Missing answer")


def log_fallback(error: Exception) -> None:
    status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
    logging.getLogger(__name__).warning(
        "Guide fallback (%s, status=%s)", type(error).__name__, status
    )
