"""Command argument parsing kept independent from provider clients."""

from utils import get_args, parse_args

from .providers import provider_name


def reply_text(msg):
    reply = getattr(msg, "reply_to_message", None)
    return (reply.text or reply.caption or "") if reply else ""


def parse_arguments(text):
    """Use RimTUB's shared parser for AI command arguments.

    Built-in syntax:
    ``.ai question -p groq -m model -s instruction``
    """
    positional, flags, kwargs = parse_args(get_args(text or ""))
    provider = provider_name(kwargs["-p"]) if "-p" in kwargs else None
    model = kwargs.get("-m")
    system = kwargs.get("-s")
    return provider, model, system, " ".join(positional).strip()
