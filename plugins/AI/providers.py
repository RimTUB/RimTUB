"""Provider registry and aliases used by the AI module."""


PROVIDERS = {
    "pollinations": {
        "title": "Pollinations", "kind": "openai",
        "base_url": "https://gen.pollinations.ai/v1", "model": "openai/gpt-oss-20b",
        "key_optional": True, "free": True,
        "description": "free-tier / public endpoint; limits can change",
    },
    "ollama": {
        "title": "Ollama", "kind": "openai",
        "base_url": "http://127.0.0.1:11434/v1", "model": "llama3.2",
        "key_optional": True, "free": True,
        "description": "local endpoint; requires Ollama on the same host",
    },
    "openrouter": {
        "title": "OpenRouter", "kind": "openai",
        "base_url": "https://openrouter.ai/api/v1", "model": "openrouter/free",
        "key_optional": False, "free": True,
        "description": "free model router; requires an OpenRouter key",
    },
    "groq": {
        "title": "Groq", "kind": "openai",
        "base_url": "https://api.groq.com/openai/v1", "model": "openai/gpt-oss-20b",
        "key_optional": False, "free": False,
        "description": "fast hosted inference; requires a Groq key",
    },
    "deepseek": {
        "title": "DeepSeek", "kind": "openai",
        "base_url": "https://api.deepseek.com", "model": "deepseek-flash",
        "key_optional": False, "free": False,
        "description": "OpenAI-compatible API; requires a DeepSeek key",
    },
    "mistral": {
        "title": "Mistral", "kind": "openai",
        "base_url": "https://api.mistral.ai/v1", "model": "mistral-small-latest",
        "key_optional": False, "free": False,
        "description": "Mistral API; requires a Mistral key",
    },
    "openai": {
        "title": "OpenAI", "kind": "openai",
        "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini",
        "key_optional": False, "free": False,
        "description": "OpenAI API; requires an OpenAI key",
    },
    "gemini": {
        "title": "Google Gemini", "kind": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta", "model": "gemini-2.5-flash",
        "key_optional": False, "free": False,
        "description": "Google Gemini API; requires a Gemini key",
    },
    "anthropic": {
        "title": "Anthropic Claude", "kind": "anthropic",
        "base_url": "https://api.anthropic.com/v1", "model": "claude-3-5-haiku-latest",
        "key_optional": False, "free": False,
        "description": "Anthropic Messages API; requires an Anthropic key",
    },
}

ALIASES = {
    "poll": "pollinations", "pollinations.ai": "pollinations", "or": "openrouter",
    "router": "openrouter", "google": "gemini", "claude": "anthropic", "oll": "ollama",
}


def provider_name(value):
    value = value.strip().casefold()
    return ALIASES.get(value, value)


def provider_settings(config, name):
    provider = PROVIDERS[name]
    saved = config.get("providers", {}).get(name, {})
    if not isinstance(saved, dict):
        saved = {}
    return {
        **provider,
        "api_key": saved.get("api_key", ""),
        "model": saved.get("model", provider["model"]),
        "base_url": saved.get("base_url", provider["base_url"]),
    }


def has_credentials(settings):
    return settings["key_optional"] or bool(settings.get("api_key"))
