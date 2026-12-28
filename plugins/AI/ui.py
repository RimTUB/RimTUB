"""User-facing text builders.  Command help is generated from manifest.yaml."""

from html import escape

from utils import bq, read_yaml

from .providers import PROVIDERS, provider_name, provider_settings


def help_text(module_path, prefix):
    manifest = read_yaml(module_path / "manifest.yaml") or {}
    lines = [f"<b>{escape(manifest.get('module_name', 'AI'))}</b>", escape(manifest.get("description", "").strip())]
    for section in (manifest.get("sections") or {}).values():
        for command in section.get("commands") or []:
            names = command.get("names") or []
            if isinstance(names, str):
                names = [names]
            if not names:
                continue
            arguments = []
            for argument in command.get("arguments") or []:
                required = argument.get("req") in {True, "Yes", "yes", "true"}
                label = argument.get("text", "аргумент")
                arguments.append(f"<{label}>" if required else f"[{label}]")
            syntax = " ".join([f"{prefix}{names[0]}", *arguments])
            aliases = ", ".join(f"{prefix}{name}" for name in names[1:])
            suffix = f" (алиасы: {aliases})" if aliases else ""
            lines.append(f"<code>{escape(syntax)}</code>{suffix} — {escape(command.get('description', ''))}")
    return "\n".join(line for line in lines if line)


def providers_text(config):
    lines = ["<b>Провайдеры AI</b>"]
    active = provider_name(config.get("active", "pollinations"))
    for name, provider in PROVIDERS.items():
        settings = provider_settings(config, name)
        marker = " ✅" if name == active else ""
        auth = "токен сохранён" if settings.get("api_key") else "без токена"
        if not provider["key_optional"] and not settings.get("api_key"):
            auth = "нужен токен"
        lines.append(f"<code>{name}</code>{marker} — {auth}; {escape(provider['description'])}")
    return "\n".join(lines)


def config_text(config, path):
    active = provider_name(config.get("active", "pollinations"))
    lines = [f"<b>Активный провайдер:</b> <code>{escape(active)}</code>"]
    for name in PROVIDERS:
        settings = provider_settings(config, name)
        if settings.get("api_key") or name in {"pollinations", "ollama"}:
            marker = " ✅" if name == active else ""
            lines.append(f"<code>{name}</code>{marker}: модель <code>{escape(settings['model'])}</code>")
    lines.append(f"<i>Локальный конфиг: {escape(str(path))}</i>")
    return "\n".join(lines)


def error_text(errors):
    return "❌ Не удалось получить ответ:\n" + bq("\n".join(errors))
