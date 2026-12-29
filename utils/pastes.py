import asyncio

import requests


__all__ = ["paste"]

PASTE_URL = "https://paste.rimmirk.dev"
UPLOAD_URL = f"{PASTE_URL}/upload"


def _extract_paste_id(data):
    """Extract the paste ID or URL from the upload response."""
    if isinstance(data, str):
        return data.strip() or None

    if isinstance(data, dict):
        for key in ("paste_id", "id", "key", "paste"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

        for key in ("url", "link"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip().rstrip("/").rsplit("/", 1)[-1]

    return None


def _upload(code, lang):
    extension = (lang or "txt").strip().lower().lstrip(".") or "txt"

    response = requests.post(
        UPLOAD_URL,
        data={
            "content": code,
            "ext": extension,
        },
        timeout=30,
    )
    response.raise_for_status()

    try:
        result = response.json()
    except ValueError:
        result = response.text.strip()

    paste_id = _extract_paste_id(result)
    if not paste_id:
        raise ValueError(f"Unexpected Paste API response: {result!r}")

    if paste_id.startswith(("http://", "https://")):
        return paste_id

    return f"{PASTE_URL}/{paste_id}"


async def paste(code: str, lang: str = "python") -> str:
    """
    Upload text or code to paste.rimmirk.dev.

    Args:
        code: Text or source code to upload.
        lang: File extension, for example: python, py, txt, md, json.

    Returns:
        Public paste URL, or an error message.
    """
    try:
        # requests is synchronous, so run it in a worker thread.
        return await asyncio.to_thread(_upload, code, lang)
    except Exception as e:
        return f"Pasting failed: {e}"
