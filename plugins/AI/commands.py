"""Command registration and orchestration for the AI module."""

import asyncio
import time
from html import escape

import aiohttp

from utils import Config, bq

from .clients import ProviderError, models, request
from .parsing import parse_arguments, reply_text
from .providers import PROVIDERS, has_credentials, provider_name, provider_settings
from .storage import read_config, write_config
from .ui import config_text, error_text, help_text, providers_text


REQUEST_TIMEOUT = 90
MAX_OUTPUT_TOKENS = 1400


def register_commands(cmd, mod, config_path):
    async def execute(msg, selected_provider, model, system, prompt):
        config = read_config(config_path)
        explicit_provider = selected_provider is not None
        selected_provider = provider_name(selected_provider or config.get("active", "pollinations"))
        if selected_provider not in PROVIDERS:
            return await msg.edit(f"Неизвестный провайдер: <code>{escape(selected_provider)}</code>")
        prompt = prompt or reply_text(msg)
        if not prompt:
            return await msg.edit(f"Укажи вопрос или ответь на сообщение.\n\n{help_text(mod.path, Config.PREFIX)}")

        order = [selected_provider] if explicit_provider else [selected_provider, "openrouter", "pollinations", "ollama"]
        order = list(dict.fromkeys(name for name in order if name in PROVIDERS))
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        await msg.edit("⏳ Думаю...")
        errors = []
        started = time.monotonic()
        try:
            timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                for name in order:
                    settings = provider_settings(config, name)
                    if model and name == selected_provider:
                        settings["model"] = model
                    if not has_credentials(settings):
                        errors.append(f"{name}: не настроен токен")
                        continue
                    try:
                        answer, used_model = await request(session, settings, messages, MAX_OUTPUT_TOKENS)
                        elapsed = time.monotonic() - started
                        header = f"<b>🤖 {escape(PROVIDERS[name]['title'])}</b> · <code>{escape(used_model)}</code> · {elapsed:.1f} с\n"
                        if len(header) + len(answer) + 20 <= 4000:
                            return await msg.edit(header + bq(answer))
                        chunks = [answer[index:index + 3500] for index in range(0, len(answer), 3500)]
                        await msg.edit(header + bq(chunks[0]))
                        for chunk in chunks[1:]:
                            await msg.reply(bq(chunk))
                        return
                    except (aiohttp.ClientError, asyncio.TimeoutError, ProviderError) as error:
                        errors.append(f"{name}: {error}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            errors.append(f"network: {error}")
        return await msg.edit(error_text(errors))

    @cmd(["ai", "ask"])
    async def ai(_, msg):
        text = msg.text or msg.caption or ""
        arguments = text.split(maxsplit=1)[1] if len(text.split(maxsplit=1)) > 1 else ""
        if arguments.casefold() in {"help", "h", "?"}:
            return await msg.edit(help_text(mod.path, Config.PREFIX))
        return await execute(msg, *parse_arguments(text))

    @cmd(["aiproviders", "aiprovider"])
    async def ai_providers(_, msg):
        return await msg.edit(providers_text(read_config(config_path)))

    @cmd("aiconfig")
    async def ai_config(_, msg):
        return await msg.edit(config_text(read_config(config_path), config_path))

    @cmd("aiset")
    async def ai_set(_, msg):
        parts = (msg.text or msg.caption or "").split(maxsplit=2)
        if len(parts) < 3:
            return await msg.edit(f"Используй <code>{Config.PREFIX}aiset провайдер токен</code>")
        name = provider_name(parts[1])
        if name not in PROVIDERS:
            return await msg.edit(f"Неизвестный провайдер.\n\n{providers_text(read_config(config_path))}")
        config = read_config(config_path)
        config["providers"].setdefault(name, {})["api_key"] = parts[2].strip()
        write_config(config_path, config)
        return await msg.edit(f"✅ Токен для <code>{name}</code> сохранён локально. Значение не показываю.")

    @cmd("aidel")
    async def ai_del(_, msg):
        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        if len(parts) < 2:
            return await msg.edit(f"Используй <code>{Config.PREFIX}aidel провайдер</code>")
        name = provider_name(parts[1])
        config = read_config(config_path)
        if name in config.get("providers", {}):
            config["providers"][name].pop("api_key", None)
            write_config(config_path, config)
        return await msg.edit(f"✅ Локальный токен <code>{escape(name)}</code> удалён.")

    @cmd("aiuse")
    async def ai_use(_, msg):
        parts = (msg.text or msg.caption or "").split(maxsplit=2)
        if len(parts) < 2:
            return await msg.edit(f"Используй <code>{Config.PREFIX}aiuse провайдер [модель]</code>")
        name = provider_name(parts[1])
        if name not in PROVIDERS:
            return await msg.edit(f"Неизвестный провайдер: <code>{escape(name)}</code>")
        config = read_config(config_path)
        config["active"] = name
        if len(parts) == 3:
            config["providers"].setdefault(name, {})["model"] = parts[2].strip()
        write_config(config_path, config)
        settings = provider_settings(config, name)
        return await msg.edit(f"✅ Активный провайдер: <code>{name}</code>\nМодель: <code>{escape(settings['model'])}</code>")

    @cmd("aimodels")
    async def ai_models(_, msg):
        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        config = read_config(config_path)
        name = provider_name(parts[1]) if len(parts) > 1 else provider_name(config.get("active", "pollinations"))
        if name not in PROVIDERS:
            return await msg.edit(f"Неизвестный провайдер: <code>{escape(name)}</code>")
        settings = provider_settings(config, name)
        if not has_credentials(settings):
            return await msg.edit(f"Для <code>{name}</code> сначала задай токен через <code>{Config.PREFIX}aiset</code>")
        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                available = await models(session, settings)
            if not available:
                return await msg.edit("Провайдер не вернул список моделей.")
            rendered = "\n".join(f"<code>{escape(model)}</code>" for model in available)
            return await msg.edit(f"<b>{escape(name)} — модели</b>\n{bq(rendered, escape_html=False)}")
        except (aiohttp.ClientError, asyncio.TimeoutError, ProviderError) as error:
            return await msg.edit(f"Не удалось получить модели: {bq(str(error))}")
