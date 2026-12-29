import asyncio
from html import escape

from utils import *
from .languages import (
    DEEPL_FALLBACK_LANGUAGES,
    GOOGLE_LANGUAGES,
    LANGUAGE_NAMES,
    MYMEMORY_LANGUAGES,
    POPULAR_ALIASES,
)


DEEPL_HOSTS = {
    "free": "https://api-free.deepl.com",
    "pro": "https://api.deepl.com",
}
GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"


def _language(value, source=False):
    value = value.strip().replace("_", "-")
    lowered = value.casefold()
    if source and lowered in {"auto", "авто", "определить", "определение"}:
        return None
    for code, aliases in POPULAR_ALIASES.items():
        if lowered == code.casefold() or lowered in aliases.casefold().split():
            return code
    if lowered == "zh":
        return "zh-CN"
    if lowered in {"zh-cn", "zh-tw", "en-gb", "en-us", "pt-br", "pt-pt"}:
        return lowered
    return value.lower() if len(value) <= 5 else value


def _extract_text(msg, offset):
    raw = msg.text or msg.caption or ""
    parts = raw.split(maxsplit=offset)
    if len(parts) > offset:
        return parts[offset].strip()
    if getattr(msg.quote, "text", None):
        return msg.quote.text
    if msg.reply_to_message and msg.reply_to_message.text:
        return msg.reply_to_message.text
    if msg.reply_to_message and msg.reply_to_message.caption:
        return msg.reply_to_message.caption
    return None


def _deepl_settings(config):
    config = config.get("deepl") or {}
    return config.get("auth_key"), config.get("plan", "free")


async def _deepl(session, text, target, source, config):
    auth_key, plan = _deepl_settings(config)
    if not auth_key:
        raise RuntimeError("DeepL не настроен: используй .trset deepl <токен>")
    base_url = DEEPL_HOSTS.get(plan, DEEPL_HOSTS["free"])
    data = {"text": text, "target_lang": target.upper()}
    if source:
        data["source_lang"] = source.upper()
    headers = {"Authorization": f"DeepL-Auth-Key {auth_key}"}
    async with session.post(f"{base_url}/v2/translate", data=data, headers=headers) as response:
        response.raise_for_status()
        payload = await response.json()
    translation = (payload.get("translations") or [{}])[0]
    return translation.get("text"), translation.get("detected_source_language", source or "?")


async def _google(session, text, target, source, config):
    params = {"client": "gtx", "sl": source or "auto", "tl": target.lower(), "dt": "t", "q": text}
    async with session.get(GOOGLE_URL, params=params) as response:
        response.raise_for_status()
        payload = await response.json(content_type=None)
    translated = "".join(part[0] for part in (payload[0] or []) if part and part[0])
    if not translated:
        raise RuntimeError("Google не вернул перевод")
    return translated, payload[2] if len(payload) > 2 and payload[2] else (source or "?")


async def _mymemory(session, text, target, source, config):
    source_code = source or "autodetect"
    params = {"q": text, "langpair": f"{source_code}|{target}"}
    async with session.get(MYMEMORY_URL, params=params) as response:
        response.raise_for_status()
        payload = await response.json(content_type=None)
    response_data = payload.get("responseData") or {}
    translated = response_data.get("translatedText")
    if not translated:
        raise RuntimeError("MyMemory не вернул перевод")
    return translated, response_data.get("detectedLanguage", source or "?")


PROVIDERS = {"deepl": _deepl, "google": _google, "mymemory": _mymemory}


async def _translate(session, text, target, source, config, provider=None):
    import aiohttp

    names = [provider] if provider else ["deepl", "google", "mymemory"]
    errors = []
    for name in names:
        translator = PROVIDERS.get(name)
        if translator is None:
            errors.append(f"{name}: неизвестный провайдер")
            continue
        try:
            result, detected_source = await translator(session, text, target, source, config)
            if result:
                return result, detected_source, name
        except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError, KeyError) as error:
            errors.append(f"{name}: {error}")
    raise RuntimeError("; ".join(errors) or "нет доступных провайдеров")


async def _deepl_catalog(session, config):
    auth_key, plan = _deepl_settings(config)
    if not auth_key:
        return DEEPL_FALLBACK_LANGUAGES
    base_url = DEEPL_HOSTS.get(plan, DEEPL_HOSTS["free"])
    headers = {"Authorization": f"DeepL-Auth-Key {auth_key}"}
    async with session.get(f"{base_url}/v2/languages?type=target", headers=headers) as response:
        response.raise_for_status()
        payload = await response.json()
    return {item["language"].lower() for item in payload if item.get("language")}


def _catalog_lines(catalog):
    lines = []
    for language in sorted(catalog):
        name = LANGUAGE_NAMES.get(language, language)
        aliases = POPULAR_ALIASES.get(language)
        alias_text = f" · {aliases}" if aliases else ""
        lines.append(f"{code(language)} — {escape(name)}{escape(alias_text)}")
    return "\n".join(lines)


def _catalog_messages(title, catalog, limit=3800):
    chunks = []
    current = []
    for line in _catalog_lines(catalog).splitlines():
        candidate = "\n".join(current + [line])
        rendered = f"<b>{title}</b>\n{bq(candidate, expandable=True, escape_html=False)}"
        if current and len(rendered) > limit:
            chunks.append("\n".join(current))
            current = [line]
        else:
            current.append(line)
    if current:
        chunks.append("\n".join(current))
    if not chunks:
        return [f"<b>{title}</b>\n{bq('Список языков пуст', expandable=True)}"]
    return [
        f"<b>{title}</b>\n{bq(chunk, expandable=True, escape_html=False)}"
        for chunk in chunks
    ]


def _provider_status(config):
    auth_key, plan = _deepl_settings(config)
    return (
        f"DeepL: {'настроен (' + plan + ')' if auth_key else 'не настроен'}\n"
        "Google: доступен без токена\n"
        "MyMemory: доступен без токена"
    )


async def main(app: Client, mod: Module):
    cmd = mod.cmd

    legacy_settings = await mod.db.get("settings", {})
    legacy_deepl = legacy_settings.get("deepl") if isinstance(legacy_settings, dict) else None
    if isinstance(legacy_deepl, dict):
        if legacy_deepl.get("auth_key") and not await mod.db.get("deepl_auth_key"):
            await mod.db.set("deepl_auth_key", legacy_deepl["auth_key"])
        if legacy_deepl.get("plan") and not await mod.db.get("deepl_plan"):
            await mod.db.set("deepl_plan", legacy_deepl["plan"])
        await mod.db.remove("settings")

    async def get_settings():
        return {
            "deepl": {
                "auth_key": await mod.db.get("deepl_auth_key"),
                "plan": await mod.db.get("deepl_plan", "free"),
            }
        }

    async def run_translation(msg, source, target, text, provider=None):
        import aiohttp

        if not text:
            return await msg.edit(f"{emoji(5465665476971471368, '❌')} Укажи текст или ответь на сообщение")
        if not target:
            return await msg.edit(
                f"{emoji(5465665476971471368, '❌')} Укажи целевой язык, например "
                f"{code(f'{Config.PREFIX}tr en текст')}"
            )
        target = _language(target)
        source = _language(source, source=True) if source else None
        await msg.edit(f"{emoji(5821116867309210830, '⏳')} Перевожу...")
        try:
            config = await get_settings()
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
                translated, detected_source, used_provider = await _translate(
                    session, text, target, source, config, provider
                )
            return await msg.edit(
                f"{b(detected_source.upper())}:\n{bq(text, True)}\n"
                f"{b(target.upper())}:\n{bq(translated)}\n"
                f"<i>провайдер: {used_provider}</i>"
            )
        except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError) as error:
            mod.logger.error("Translation failed", exc_info=True)
            return await msg.edit(f"{emoji(5465665476971471368, '❌')} Перевод не удался:\n{bq(str(error))}")

    @cmd(["tr", "translate"])
    async def _tr(_, msg):
        parts = (msg.text or msg.caption or "").split(maxsplit=2)
        await run_translation(msg, None, parts[1] if len(parts) > 1 else None, _extract_text(msg, 2))

    @cmd(["trf", "translatefrom", "trfrom"])
    async def _trf(_, msg):
        parts = (msg.text or msg.caption or "").split(maxsplit=3)
        await run_translation(msg, parts[1] if len(parts) > 1 else None, parts[2] if len(parts) > 2 else None, _extract_text(msg, 3))

    @cmd(["trp", "translateprovider"])
    async def _trp(_, msg):
        parts = (msg.text or msg.caption or "").split(maxsplit=3)
        await run_translation(msg, None, parts[2] if len(parts) > 2 else None, _extract_text(msg, 3), parts[1].lower() if len(parts) > 1 else None)

    @cmd(["trset", "trtoken"])
    async def _trset(_, msg):
        parts = (msg.text or msg.caption or "").split(maxsplit=2)
        if len(parts) < 3 or parts[1].lower() not in {"deepl", "deepl-free", "deepl-pro"}:
            return await msg.edit(f"Используй {code(f'{Config.PREFIX}trset deepl <токен>')}")
        provider, token = parts[1].lower(), parts[2].strip()
        await mod.db.set("deepl_auth_key", token)
        await mod.db.set("deepl_plan", "pro" if provider == "deepl-pro" else "free")
        await msg.edit("✅ Токен DeepL сохранён локально. Сам токен не показываю.")

    @cmd(["trdel", "trcleartoken"])
    async def _trdel(_, msg):
        await mod.db.remove("deepl_auth_key")
        await mod.db.remove("deepl_plan")
        await msg.edit("✅ Локальный токен DeepL удалён.")

    @cmd("trconfig")
    async def _trconfig(_, msg):
        config = await get_settings()
        await msg.edit(f"<b>Настройки Translate</b>\n\n{_provider_status(config)}\n\nХранилище: mod.db")

    @cmd("trlangs")
    async def _trlangs(_, msg):
        import aiohttp

        requested = (msg.text or "").split(maxsplit=1)
        provider = requested[1].lower() if len(requested) > 1 else None
        if provider not in {None, "deepl", "google", "mymemory"}:
            return await msg.edit("Провайдеры: <code>deepl</code>, <code>google</code>, <code>mymemory</code>")
        try:
            config = await get_settings()
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
                catalogs = {"deepl": await _deepl_catalog(session, config)} if provider == "deepl" else {
                    "google": GOOGLE_LANGUAGES, "mymemory": MYMEMORY_LANGUAGES
                } if provider else {
                    "google": GOOGLE_LANGUAGES, "mymemory": MYMEMORY_LANGUAGES,
                    "deepl": await _deepl_catalog(session, config),
                }
            if provider is None:
                summary = "\n".join(
                    f"<b>{name}</b>: <code>{len(catalog)}</code> языков — {code(f'{Config.PREFIX}trlangs {name.lower()}')}"
                    for name, catalog in (("DeepL", catalogs["deepl"]), ("Google", catalogs["google"]), ("MyMemory", catalogs["mymemory"]))
                )
                return await msg.edit(f"<b>Каталоги языков по провайдерам</b>\n\n{summary}")
            messages = _catalog_messages(f"{provider.capitalize()}: языки и алиасы", catalogs[provider])
            await msg.edit(messages[0])
            for message in messages[1:]:
                await msg.reply(message)
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            await msg.edit(f"Не удалось загрузить каталог {provider or 'языков'}: {b(error.__class__.__name__)}")

    @cmd("trproviders")
    async def _trproviders(_, msg):
        config = await get_settings()
        await msg.edit(
            f"<b>Провайдеры перевода</b>\n\n{_provider_status(config)}\n\n"
            f"Настроить DeepL: {code(f'{Config.PREFIX}trset deepl <токен>')}\n"
            f"Каталоги языков: {code(f'{Config.PREFIX}trlangs')}"
        )
