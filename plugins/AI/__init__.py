"""RimTUB AI module entry point."""

from utils import Client, Module

from .commands import register_commands


async def main(app: Client, mod: Module):
    register_commands(mod.cmd, mod, mod.path / ".ai-config.json")
