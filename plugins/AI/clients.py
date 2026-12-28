"""HTTP adapters for OpenAI-compatible, Gemini and Anthropic APIs."""

import json

import aiohttp


class ProviderError(RuntimeError):
    pass


def _headers(settings):
    headers = {"Content-Type": "application/json"}
    if settings.get("api_key"):
        headers["Authorization"] = f"Bearer {settings['api_key']}"
    return headers


async def _response_json(response):
    if response.status >= 400:
        body = await response.text()
        raise ProviderError(f"HTTP {response.status}: {body[:350]}")
    try:
        return await response.json(content_type=None)
    except (aiohttp.ContentTypeError, json.JSONDecodeError) as error:
        raise ProviderError("провайдер вернул невалидный JSON") from error


def _message_content(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(
            item.get("text", "")
            for item in value
            if isinstance(item, dict) and item.get("type") in {"text", "output_text"}
        )
    return str(value or "")


async def _openai_chat(session, settings, messages, max_tokens):
    payload = {"model": settings["model"], "messages": messages, "max_tokens": max_tokens, "stream": False}
    url = f"{settings['base_url'].rstrip('/')}/chat/completions"
    async with session.post(url, json=payload, headers=_headers(settings)) as response:
        data = await _response_json(response)
    try:
        message = data["choices"][0]["message"]
        answer = _message_content(message.get("content"))
    except (KeyError, IndexError, TypeError) as error:
        raise ProviderError("неожиданный формат ответа Chat Completions") from error
    if not answer.strip():
        raise ProviderError("провайдер вернул пустой ответ")
    return answer.strip(), data.get("model", settings["model"])


async def _gemini_chat(session, settings, messages, max_tokens):
    contents = []
    system_parts = []
    for message in messages:
        if message["role"] == "system":
            system_parts.append(message["content"])
            continue
        contents.append({"role": "model" if message["role"] == "assistant" else "user", "parts": [{"text": message["content"]}]})
    payload = {"contents": contents, "generationConfig": {"maxOutputTokens": max_tokens}}
    if system_parts:
        payload["systemInstruction"] = {"parts": [{"text": "\n".join(system_parts)}]}
    url = f"{settings['base_url'].rstrip('/')}/models/{settings['model']}:generateContent"
    headers = {"Content-Type": "application/json", "x-goog-api-key": settings["api_key"]}
    async with session.post(url, json=payload, headers=headers) as response:
        data = await _response_json(response)
    try:
        answer = "".join(part["text"] for part in data["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError, TypeError) as error:
        raise ProviderError("неожиданный формат ответа Gemini") from error
    if not answer.strip():
        raise ProviderError("Gemini вернул пустой ответ")
    return answer.strip(), settings["model"]


async def _anthropic_chat(session, settings, messages, max_tokens):
    system = []
    chat_messages = []
    for message in messages:
        if message["role"] == "system":
            system.append(message["content"])
        else:
            chat_messages.append({"role": message["role"], "content": message["content"]})
    payload = {"model": settings["model"], "max_tokens": max_tokens, "messages": chat_messages}
    if system:
        payload["system"] = "\n".join(system)
    headers = {"Content-Type": "application/json", "x-api-key": settings["api_key"], "anthropic-version": "2023-06-01"}
    url = f"{settings['base_url'].rstrip('/')}/messages"
    async with session.post(url, json=payload, headers=headers) as response:
        data = await _response_json(response)
    answer = _message_content(data.get("content"))
    if not answer.strip():
        raise ProviderError("Anthropic вернул пустой ответ")
    return answer.strip(), data.get("model", settings["model"])


async def request(session, settings, messages, max_tokens):
    if settings["kind"] == "gemini":
        return await _gemini_chat(session, settings, messages, max_tokens)
    if settings["kind"] == "anthropic":
        return await _anthropic_chat(session, settings, messages, max_tokens)
    return await _openai_chat(session, settings, messages, max_tokens)


async def models(session, settings):
    url = f"{settings['base_url'].rstrip('/')}/models"
    headers = {"x-goog-api-key": settings["api_key"]} if settings["kind"] == "gemini" else _headers(settings)
    async with session.get(url, headers=headers) as response:
        data = await _response_json(response)
    if settings["kind"] == "gemini":
        return sorted(item["name"].removeprefix("models/") for item in data.get("models", []) if item.get("name"))
    return sorted(item["id"] for item in data.get("data", []) if item.get("id"))
